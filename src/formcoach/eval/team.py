"""Evaluations on the team's own recordings: ``formcoach eval latency`` and ``eval transfer``.

Both read FormCoach Bench takes (``data/team/<S#>/<id>/``, written by the Bench's Keep; see
``docs/howto/bench.md`` §5 and ``docs/howto/pilot-recording.md``).

**Latency** (docs/01 success criterion 5): every cue the coach page showed while a take was
recorded carries the delay from the camera frame that completed the rep to the cue being on
screen (ms, one laptop clock). The report gives the distribution per take and overall and the
share under the 500 ms target.

**Transfer** (docs/04 §6): how gates trained on public data behave on our sensor. The takes
have no hand-made per-second labels, so the label comes from the camera: the wrist is *active*
inside the reps that always-on vision counted (reps closer than :data:`MERGE_GAP_S` are one
set), *idle* further than :data:`MARGIN_S` from any rep, and unlabelled in between (picking up
the weights is neither). An ``idle`` take is idle throughout. Each gate then decides every 2 s
window (100 samples, a new one every 25, as on the wearable) and is scored on the windows whose
samples are at least :data:`MIN_PURITY` active or entirely idle. Gates: ``energy`` (threshold
on acceleration variance), ``rf`` (the forest from ``train gate --model rf``), ``cnn`` (the
wearable's int8 model run on the laptop). The wearable's own gate bit, which includes the
open/close delays, is compared sample by sample with the laptop model given the same delays.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from formcoach.app import gate as gate_mod
from formcoach.app import replay_recorded
from formcoach.eval import report
from formcoach.io.protocol import Flag
from formcoach.io.source import SISample

LATENCY_OUT = report.REPORTS_DIR / "latency.md"
TRANSFER_OUT = report.REPORTS_DIR / "transfer.md"
LATENCY_TARGET_MS = 500.0  # docs/01 success criterion 5
MERGE_GAP_S = 3.0  # reps closer than this belong to one set
MARGIN_S = 3.0  # samples within this of a set are neither active nor idle
MIN_PURITY = 0.8  # share of a window's samples that must be active to label it active
WINDOW_GATES = ("energy", "rf", "cnn")
_SIGNALS = ["ax", "ay", "az", "gx", "gy", "gz"]
_HOWTO = "docs/howto/pilot-recording.md"


def team_root() -> Path:
    from formcoach.io.recorder import TEAM_ROOT

    return TEAM_ROOT


def list_takes(root: Path | None = None) -> list[Path]:
    """Bench take folders under ``root`` (default ``data/team``), ``<subject>/<id>``, sorted."""
    root = Path(root) if root is not None else team_root()
    return sorted(p for p in root.glob("*/*") if replay_recorded.is_bench_session(p))


def _meta(take: Path) -> dict:
    return json.loads((take / "meta.json").read_text(encoding="utf-8"))


def _need_takes(takes: list[Path], root: Path | None) -> None:
    if not takes:
        raise FileNotFoundError(
            f"no Bench takes under {root or team_root()}: record them first ({_HOWTO})"
        )


# ---- latency ----------------------------------------------------------------------------------
def _latency_row(name: str, values: list[float], **extra) -> dict:
    v = np.asarray(values, dtype=float)
    stats = (
        {
            "median_ms": float(np.median(v)),
            "p90_ms": float(np.percentile(v, 90)),
            "max_ms": float(v.max()),
            "under_target_pct": round(100.0 * float((v < LATENCY_TARGET_MS).mean()), 1),
        }
        if len(v)
        else {"median_ms": np.nan, "p90_ms": np.nan, "max_ms": np.nan, "under_target_pct": np.nan}
    )
    return {"take": name, **extra, "cues": len(v), **stats}


def latency(root: Path | None = None, out: Path = LATENCY_OUT) -> pd.DataFrame:
    """Write the cue-latency report for every take under ``root`` and return its table: one
    row per take (``cues`` measured, ``median_ms``, ``p90_ms``, ``max_ms``,
    ``under_target_pct``) and a last row ``all`` over every cue. A take recorded with the
    coach page hidden has ``cues`` 0.

    Raises:
        FileNotFoundError: no takes under ``root``.
    """
    takes = list_takes(root)
    _need_takes(takes, root)
    rows, pooled, residuals = [], [], []
    for take in takes:
        m = _meta(take)
        values = [float(x["latency_ms"]) for x in m.get("latency", [])]
        pooled += values
        clock = m.get("clock") or {}
        if clock.get("residual_ms") is not None:
            residuals.append(float(clock["residual_ms"]))
        rows.append(
            _latency_row(
                f"{take.parent.name}/{take.name}",
                values,
                exercise=m.get("exercise", ""),
                gate=m.get("gate_source", ""),
                model=m.get("model") or "",
            )
        )
    rows.append(_latency_row("all", pooled, exercise="", gate="", model=""))
    table = pd.DataFrame(rows)
    metas = [_meta(t) for t in takes]
    parts = [
        report.header(
            "Feedback latency on team recordings (rep end to cue on screen)",
            "formcoach eval latency",
            seed=None,
            extra={
                "takes": f"{len(takes)} ({sum(r['cues'] > 0 for r in rows[:-1])} with cues)",
                "what is measured": "milliseconds from the camera frame that completed a rep "
                "to the coach page reporting that it drew the cue, on one laptop clock; it "
                "includes pose estimation, counting, rules, the local socket and the browser, "
                "and not the camera's own exposure and readout delay",
                "target": f"under {LATENCY_TARGET_MS:.0f} ms (docs/01 success criterion 5)",
                "recorded on": ", ".join(sorted({_laptop(m) for m in metas})),
                "watch clock fit residual (ms), median over takes": (
                    f"{float(np.median(residuals)):.1f}" if residuals else "no watch"
                ),
            },
        ),
        report.md_table(table, floatfmt=".1f"),
        "",
    ]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    return table


def _laptop(meta: dict) -> str:
    """The recording laptop's operating system (``meta["os"]``). The take also stores the host
    name (``laptop``); it stays out of the report, which is committed."""
    return str(meta.get("os") or "unknown")


# ---- transfer ---------------------------------------------------------------------------------
def active_intervals(reps: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Merge rep spans ``(t_start, t_end)`` (seconds) into sets: spans that overlap or lie
    closer than :data:`MERGE_GAP_S` become one interval. Returned sorted."""
    out: list[list[float]] = []
    for a, b in sorted(reps):
        if out and a - out[-1][1] <= MERGE_GAP_S:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def sample_labels(t: np.ndarray, sets: list[tuple[float, float]]) -> np.ndarray:
    """Label every sample time ``t`` (seconds): 1 inside a set, 0 further than
    :data:`MARGIN_S` from every set, -1 in between."""
    lab = np.zeros(len(t), dtype=np.int8)
    for a, b in sets:
        lab[(t >= a - MARGIN_S) & (t <= b + MARGIN_S)] = -1
    for a, b in sets:
        lab[(t >= a) & (t <= b)] = 1
    return lab


def gate_trace(gate: gate_mod.GateBase, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Run a window gate over samples ``x`` ``(n, 6)`` (m/s², rad/s) as the pipeline would.

    Returns ``(raw, state)``: ``raw[i]`` is the gate's decision for the window ending at
    sample ``i`` (1 active, 0 idle, -1 where no window was decided) and ``state[i]`` the gate
    after sample ``i``, with its open/close delays applied.
    """
    n = len(x)
    raw = np.full(n, -1, dtype=np.int8)
    state = np.zeros(n, dtype=bool)
    at = {"i": 0}
    decide = gate.decide

    def spy(window: np.ndarray) -> bool:
        d = bool(decide(window))
        raw[at["i"]] = int(d)
        return d

    gate.decide = spy  # type: ignore[method-assign]
    try:
        for i in range(n):
            at["i"] = i
            state[i] = gate.update(SISample(0.02 * i, *x[i].tolist(), 0, i))
    finally:
        del gate.decide
    return raw, state


def window_labels(lab: np.ndarray, window: int) -> np.ndarray:
    """Label of the window ending at each sample from the sample labels ``lab``: 1 if at
    least :data:`MIN_PURITY` of its samples are active, 0 if all are idle, else -1 (also for
    the first ``window - 1`` samples, which end no full window)."""
    n = len(lab)
    out = np.full(n, -1, dtype=np.int8)
    if n < window:
        return out
    act = np.concatenate([[0], np.cumsum(lab == 1)])
    idle = np.concatenate([[0], np.cumsum(lab == 0)])
    ends = np.arange(window - 1, n)
    n_act = act[ends + 1] - act[ends + 1 - window]
    n_idle = idle[ends + 1] - idle[ends + 1 - window]
    out[ends] = np.where(n_act >= MIN_PURITY * window, 1, np.where(n_idle == window, 0, -1))
    return out


def _make_window_gates(notes: list[str]) -> dict[str, gate_mod.GateBase]:
    gates: dict[str, gate_mod.GateBase] = {}
    for name, kind in (("energy", "energy"), ("rf", "laptop"), ("cnn", "cnn")):
        try:
            gates[name] = gate_mod.make_gate(kind)
        except (FileNotFoundError, ImportError) as exc:
            notes.append(f"`{name}` skipped: {exc}")
    if "rf" in gates:
        gates["rf"].model.n_jobs = 1
    return gates


def _rates(pred: np.ndarray, truth: np.ndarray) -> dict:
    """Accuracy, share of active caught and share of idle wrongly active, over the entries of
    ``truth`` that are 0 or 1 (``pred`` aligned, 0/1)."""
    m = truth >= 0
    p, y = pred[m].astype(bool), truth[m].astype(bool)
    return {
        "n": int(m.sum()),
        "n_active": int(y.sum()),
        "n_idle": int((~y).sum()),
        "accuracy": float((p == y).mean()) if len(y) else np.nan,
        "active_recall": float(p[y].mean()) if y.any() else np.nan,
        "idle_false_open": float(p[~y].mean()) if (~y).any() else np.nan,
    }


def transfer(root: Path | None = None, out: Path = TRANSFER_OUT) -> dict:
    """Write the sensor-transfer report for every take with IMU samples under ``root``.

    Returns ``{"windows": DataFrame, "states": DataFrame, "agreement": float | None,
    "notes": [...]}``: per-gate window decisions scored against the camera-derived labels
    (``accuracy``, ``active_recall``, ``idle_false_open``), the same for each gate's state
    sample by sample with the open/close delays (including ``device``, the wearable's own gate
    bit), and the share of samples on which the wearable's bit and the laptop CNN's state
    agree (``None`` without the CNN).

    Raises:
        FileNotFoundError: no takes under ``root``, or none with IMU samples.
    """
    takes = list_takes(root)
    _need_takes(takes, root)
    notes: list[str] = []
    gates = _make_window_gates(notes)
    window = gate_mod.WINDOW_SAMPLES
    raw_all: dict[str, list[np.ndarray]] = {g: [] for g in gates}
    state_all: dict[str, list[np.ndarray]] = {g: [] for g in [*gates, "device"]}
    wlab_all, slab_all, used = [], [], []
    for take in takes:
        imu = pd.read_parquet(take / "imu.parquet")
        if len(imu) < window:
            continue
        meta = _meta(take)
        t = imu["t"].to_numpy(dtype=np.float64)
        if meta.get("exercise") == "idle":
            sets: list[tuple[float, float]] = []
        else:
            res = replay_recorded.replay_as_recorded(take, gate="always_on")
            sets = active_intervals([(r.t_start, r.t_end) for r in res.reps])
            if not sets:
                notes.append(f"{take.parent.name}/{take.name}: no reps counted, left out")
                continue
        lab = sample_labels(t, sets)
        x = imu[_SIGNALS].to_numpy(dtype=np.float32)
        slab_all.append(lab)
        wlab_all.append(window_labels(lab, window))
        state_all["device"].append(
            (imu["flags"].to_numpy(dtype=np.int64) & int(Flag.GATE_STATE)) != 0
        )
        for name, g in gates.items():
            g.reset()
            raw, state = gate_trace(g, x)
            raw_all[name].append(raw)
            state_all[name].append(state)
        used.append((take, meta, len(sets)))
    if not used:
        raise FileNotFoundError(f"no take with IMU samples under {root or team_root()} ({_HOWTO})")

    wlab, slab = np.concatenate(wlab_all), np.concatenate(slab_all)
    win_rows = []
    for name in gates:
        raw = np.concatenate(raw_all[name])
        decided = raw >= 0
        win_rows.append({"gate": name, **_rates(raw[decided], wlab[decided])})
    state_rows = [
        {"gate": name, **_rates(np.concatenate(state_all[name]).astype(np.int8), slab)}
        for name in [*gates, "device"]
    ]
    windows, states = pd.DataFrame(win_rows), pd.DataFrame(state_rows)
    agreement = None
    if "cnn" in gates:
        dev, cnn = np.concatenate(state_all["device"]), np.concatenate(state_all["cnn"])
        agreement = float((dev == cnn).mean())

    metas = [m for _, m, _ in used]
    parts = [
        report.header(
            "Public-trained gates on the team's own sensor",
            "formcoach eval transfer",
            seed=None,
            extra={
                "takes": f"{len(used)} ({sum(m.get('exercise') == 'idle' for m in metas)} idle), "
                f"subjects {', '.join(sorted({t.parent.name for t, _, _ in used}))}, "
                f"{sum(len(a) for a in slab_all) / 50.0 / 60.0:.1f} min of IMU",
                "kits / firmware": ", ".join(
                    sorted({f"{m.get('kit') or '?'} fw {m.get('firmware') or '?'}" for m in metas})
                ),
                "labels": f"from the camera, not by hand: active inside the reps always-on "
                f"vision counted (gaps under {MERGE_GAP_S:g} s merged), idle more than "
                f"{MARGIN_S:g} s from any rep, unlabelled in between",
                "windows": f"{window} samples every {gate_mod.WINDOW_STRIDE_SAMPLES}, as on "
                f"the wearable; active needs {MIN_PURITY:.0%} active samples, idle all idle",
                "wearable vs laptop CNN, samples with the same gate state": (
                    f"{100.0 * agreement:.1f} %" if agreement is not None else "CNN not run"
                ),
            },
        ),
        "## Window decisions (no open/close delay)",
        "",
        report.md_table(windows, floatfmt=".3f"),
        "",
        "## Gate state per sample (with the open/close delays; `device` is the wearable's bit)",
        "",
        report.md_table(states, floatfmt=".3f"),
        "",
    ]
    if notes:
        parts += ["## Notes", "", *[f"- {n}" for n in notes], ""]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    return {"windows": windows, "states": states, "agreement": agreement, "notes": notes}
