"""Camera gate implementations (docs/02 §4.2): ``always_on``, ``energy``, ``laptop``, ``device``,
and two used by the evaluation harness: ``cnn`` (the firmware's int8 model run on the laptop)
and ``labels`` (open exactly during given intervals: the ideal gate).

All gates consume :class:`SISample` one at a time via ``update`` and return the current gate
state. Window-based gates decide every ``stride`` samples over the last ``window`` samples and
pass the decision through :class:`Hysteresis` (open after ``GATE_ON_WINDOWS`` consecutive
active windows, close after ``GATE_OFF_WINDOWS`` idle ones — the same constants as the firmware).
"""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Iterable
from pathlib import Path

import numpy as np

from formcoach.io.protocol import (
    GATE_ENERGY_THRESHOLD_MS2SQ,
    GATE_OFF_WINDOWS,
    GATE_ON_WINDOWS,
    WINDOW_SAMPLES,
    WINDOW_STRIDE_SAMPLES,
)
from formcoach.io.source import SISample

# var(|a|) in (m/s²)², balanced-accuracy fit on RecoFit windows; one constant shared with the
# firmware through protocol.py / protocol.h (ADR-0019)
DEFAULT_ENERGY_THRESHOLD = GATE_ENERGY_THRESHOLD_MS2SQ
DEFAULT_LAPTOP_MODEL = Path(__file__).resolve().parents[3] / "models" / "gate_rf.joblib"
_FIRMWARE_MODEL_DIR = Path(__file__).resolve().parents[3] / "firmware" / "model"
DEFAULT_CNN_MODEL = _FIRMWARE_MODEL_DIR / "gate_model.tflite"  # the model the wearable runs
GATE_NAMES = ("always_on", "energy", "laptop", "device", "cnn", "labels")


class Hysteresis:
    def __init__(self, on_windows: int = GATE_ON_WINDOWS, off_windows: int = GATE_OFF_WINDOWS):
        self.on_windows, self.off_windows = on_windows, off_windows
        self.state = False
        self._run = 0

    def update(self, active: bool) -> bool:
        if active == self.state:
            self._run = 0
            return self.state
        self._run += 1
        need = self.on_windows if active else self.off_windows
        if self._run >= need:
            self.state = active
            self._run = 0
        return self.state


class GateBase:
    name = "base"

    def __init__(self) -> None:
        self.state = False

    def update(self, sample: SISample) -> bool:  # pragma: no cover - interface
        raise NotImplementedError


class AlwaysOnGate(GateBase):
    name = "always_on"

    def update(self, sample: SISample) -> bool:
        self.state = True
        return True


class DeviceGate(GateBase):
    """Trust ``flags.gate_state`` from the wearable (hysteresis already applied on-device)."""

    name = "device"

    def update(self, sample: SISample) -> bool:
        self.state = sample.gate_state
        return self.state


class _WindowGate(GateBase):
    def __init__(
        self,
        window: int = WINDOW_SAMPLES,
        stride: int = WINDOW_STRIDE_SAMPLES,
        on_windows: int = GATE_ON_WINDOWS,
        off_windows: int = GATE_OFF_WINDOWS,
    ):
        super().__init__()
        self.buf: deque[tuple[float, float, float, float, float, float]] = deque(maxlen=window)
        self.window, self.stride = window, stride
        self.hyst = Hysteresis(on_windows, off_windows)
        self._n = 0

    def decide(self, x: np.ndarray) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    def reset(self) -> None:
        """Forget every sample and close the gate, as if newly made (the model stays loaded)."""
        self.buf.clear()
        self.hyst = Hysteresis(self.hyst.on_windows, self.hyst.off_windows)
        self._n = 0
        self.state = False

    def update(self, sample: SISample) -> bool:
        self.buf.append((sample.ax, sample.ay, sample.az, sample.gx, sample.gy, sample.gz))
        self._n += 1
        if len(self.buf) == self.window and self._n % self.stride == 0:
            self.state = self.hyst.update(self.decide(np.asarray(self.buf, dtype=np.float32)))
        return self.state


class EnergyGate(_WindowGate):
    """``var(|a|) > threshold`` over the window (the simplest baseline). ``last_value`` is the
    most recent window's ``var(|a|)`` in (m/s²)², ``None`` until the first window is decided."""

    name = "energy"

    def __init__(self, threshold: float = DEFAULT_ENERGY_THRESHOLD, **kw):
        super().__init__(**kw)
        self.threshold = threshold
        self.last_value: float | None = None

    def decide(self, x: np.ndarray) -> bool:
        amag = np.linalg.norm(x[:, :3], axis=1)
        var = amag.var()
        self.last_value = float(var)
        return bool(var > self.threshold)  # float32 compare, as before: decisions are unchanged


class LaptopGate(_WindowGate):
    """The RF window model (``train gate --model rf``) run on the laptop from the raw stream."""

    name = "laptop"

    def __init__(self, model_path: Path = DEFAULT_LAPTOP_MODEL, **kw):
        super().__init__(**kw)
        import joblib

        if not Path(model_path).exists():
            raise FileNotFoundError(
                f"{model_path} not found: run `formcoach train gate --model rf` first, or use "
                "--gate energy"
            )
        self.model = joblib.load(model_path)
        from formcoach.signal.features import window_features

        self._features = window_features

    def decide(self, x: np.ndarray) -> bool:
        f = np.array([list(self._features(x, 50.0).values())], dtype=np.float32)
        return bool(int(self.model.predict(f)[0]) == 1)


class CnnGate(_WindowGate):
    """The CNN gate model (``train gate --model cnn``) run on the laptop from the raw stream,
    the way the firmware runs it (``firmware/src/app/gate.cpp`` ``decideModel``): each window
    of SI samples (m/s², rad/s) is standardised with the constants in ``preprocess.json``,
    quantised with the model's input scale and zero point (int8 models), and the gate is
    active when the top class is not ``idle``. Needs the ``train`` extra (TensorFlow Lite).

    ``model_path`` defaults to ``firmware/model/gate_model.tflite``, the model flashed on the
    wearables; ``preprocess_path`` defaults to ``preprocess.json`` next to the model. The
    samples here are floats, not the wearable's 16-bit sensor counts, so a decision can differ
    from the device's where a value sits on a quantisation boundary.
    """

    name = "cnn"

    def __init__(
        self,
        model_path: Path = DEFAULT_CNN_MODEL,
        preprocess_path: Path | None = None,
        **kw,
    ):
        super().__init__(**kw)
        model_path = Path(model_path)
        pre_path = (
            Path(preprocess_path) if preprocess_path else model_path.with_name("preprocess.json")
        )
        for p in (model_path, pre_path):
            if not p.exists():
                raise FileNotFoundError(
                    f"{p} not found: run `formcoach train gate --model cnn` first, or use "
                    "--gate energy"
                )
        doc = json.loads(pre_path.read_text(encoding="utf-8"))
        self.mean = np.asarray(doc["mean"], dtype=np.float32)
        self.std = np.asarray(doc["std"], dtype=np.float32)
        self.idle = list(doc["classes"]).index("idle")
        from formcoach.models import export  # lazy: TensorFlow

        self._interp = export.load_interpreter(model_path)
        self._in = self._interp.get_input_details()[0]
        self._out = self._interp.get_output_details()[0]
        self.last_class: int | None = None

    def quantise(self, x: np.ndarray) -> np.ndarray:
        """Standardise one ``(window, 6)`` SI window and convert it to the model's input type,
        shape ``(1, window, 6)``. int8: ``round(z / scale) + zero_point`` clipped to
        [-128, 127], rounding halves away from zero as the firmware's ``lroundf`` does."""
        z = (np.asarray(x, dtype=np.float32) - self.mean) / self.std
        if self._in["dtype"] == np.int8:
            scale, zero = self._in["quantization"]
            v = z / np.float32(scale)
            q = np.sign(v) * np.floor(np.abs(v) + 0.5) + zero
            return np.clip(q, -128, 127).astype(np.int8)[None]
        return z[None]

    def decide(self, x: np.ndarray) -> bool:
        self._interp.set_tensor(self._in["index"], self.quantise(x))
        self._interp.invoke()
        self.last_class = int(np.argmax(self._interp.get_tensor(self._out["index"])[0]))
        return self.last_class != self.idle


class ScheduleGate(GateBase):
    """Open exactly during the given ``(start, end)`` intervals (seconds, on the samples' own
    clock, both ends included). With a session's labelled sets this is the ideal gate: the
    fewest frames a gate could process without cutting into a set."""

    name = "labels"

    def __init__(self, intervals: Iterable[tuple[float, float]] = ()):
        super().__init__()
        self.intervals = sorted((float(a), float(b)) for a, b in intervals)

    def update(self, sample: SISample) -> bool:
        t = sample.t
        self.state = any(a <= t <= b for a, b in self.intervals)
        return self.state


def make_gate(name: str, **kw) -> GateBase:
    if name == "always_on":
        return AlwaysOnGate()
    if name == "energy":
        return EnergyGate(**kw)
    if name == "laptop":
        return LaptopGate(**kw)
    if name == "device":
        return DeviceGate()
    if name == "cnn":
        return CnnGate(**kw)
    if name == "labels":
        return ScheduleGate(**kw)
    raise ValueError(f"unknown gate {name!r}; choose from {GATE_NAMES}")
