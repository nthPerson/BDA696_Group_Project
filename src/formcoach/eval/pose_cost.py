"""``formcoach eval pose-cost``: what one frame of pose estimation costs on this laptop.

The gating benchmarks (:mod:`formcoach.eval.gating`, :mod:`formcoach.eval.gating_heldout`) count
the *frames* a gate lets through. This turns frames into CPU: it reads the webcam (or a video
file) for a few seconds without pose estimation, then for the same time with the pose model on
every frame, and reports for each phase the frames per second, the time one detection takes
(ms) and the process CPU (CPU-seconds per wall second, as % of one core: MediaPipe runs its
threads inside this process, so they are counted).

With ``idle`` the camera-only phase and ``pose`` the pose phase, a gate that processes a
fraction ``f`` of the frames costs about ``idle + f * (pose - idle)``. The report gives the
measured phases only; the paper applies ``f`` from the gating reports.

Stand in front of the camera for the measurement: with nobody in the frame MediaPipe runs its
person detector on every frame, which costs differently from tracking a person. The report
gives the share of frames with a person found so a bad measurement is visible. Nothing is
recorded: frames are read, measured and dropped.
"""

from __future__ import annotations

import platform
import time
from collections.abc import Callable, Iterable, Iterator
from itertools import islice
from pathlib import Path

import numpy as np
import pandas as pd

from formcoach.eval import report

DEFAULT_OUT = report.REPORTS_DIR / "pose_cost.md"
WARMUP_FRAMES = 10  # the first detections load the model and are not typical


def measure_phase(
    frames: Iterator[tuple[int, float, np.ndarray]],
    detect: Callable[[np.ndarray, int], tuple] | None,
    seconds: float,
    *,
    warmup: int = WARMUP_FRAMES,
    clock: Callable[[], float] = time.perf_counter,
    cpu_clock: Callable[[], float] = time.process_time,
) -> dict:
    """Read ``frames`` for ``seconds`` (wall clock, after ``warmup`` frames) and time them.

    ``frames`` yields ``(index, t, frame_bgr)``; ``detect(frame_bgr, t_ms)`` returns
    ``(image_landmarks, world_landmarks)`` or ``(None, None)``; ``None`` for ``detect`` measures
    reading the camera alone. Returns ``frames``, ``seconds``, ``fps``, ``cpu_pct`` (process CPU
    seconds per wall second x 100, so 100 is one core), ``detect_ms_median``/``detect_ms_p90``
    (NaN without ``detect``) and ``person_pct`` (frames with a person found, NaN without
    ``detect``). The phase ends early if ``frames`` runs out.
    """
    t_ms = 0
    for _i, _t, frame in islice(frames, warmup):
        if detect is not None:
            t_ms += 33
            detect(frame, t_ms)
    times: list[float] = []
    found = 0
    count = 0
    t0, c0 = clock(), cpu_clock()
    for _i, _t, frame in frames:
        if detect is not None:
            t_ms += 33
            a = clock()
            img, _world = detect(frame, t_ms)
            times.append(1000.0 * (clock() - a))
            found += img is not None
        count += 1
        if clock() - t0 >= seconds:
            break
    wall, cpu = clock() - t0, cpu_clock() - c0
    return {
        "frames": count,
        "seconds": round(wall, 2),
        "fps": round(count / wall, 1) if wall > 0 else float("nan"),
        "cpu_pct": round(100.0 * cpu / wall, 1) if wall > 0 else float("nan"),
        "detect_ms_median": round(float(np.median(times)), 1) if times else float("nan"),
        "detect_ms_p90": round(float(np.percentile(times, 90)), 1) if times else float("nan"),
        "person_pct": round(100.0 * found / count, 1) if times and count else float("nan"),
    }


def machine() -> str:
    """One line naming the machine the numbers belong to (no host or user name)."""
    import os

    cpu = platform.processor() or platform.machine()
    return f"{platform.system()} {platform.release()}, {cpu}, {os.cpu_count()} logical CPUs"


def evaluate(
    open_frames: Callable[[], Iterator[tuple[int, float, np.ndarray]]],
    make_detector: Callable[[str], object],
    out: Path = DEFAULT_OUT,
    *,
    variants: Iterable[str] = ("lite",),
    seconds: float = 20.0,
    source: str = "camera",
    paced: bool = True,
    command: str = "formcoach eval pose-cost",
) -> pd.DataFrame:
    """Measure the camera alone, then each pose model variant, and write the table to ``out``.

    ``open_frames()`` opens the frame source anew for every phase (a camera, or a video file
    from its start); ``make_detector(variant)`` returns a detector with ``__call__(frame, t_ms)``
    and ``close()`` (``formcoach.pose.landmarker.make_landmarker``). Returns one row per phase:
    ``phase`` (``camera only`` or ``pose <variant>``) and the columns of :func:`measure_phase`.
    ``paced`` says the source delivers frames in real time (a camera); for a video file, read
    as fast as it decodes, ``fps`` and ``cpu_pct`` say nothing about live use and the report
    leaves the cost formula out.
    """
    rows = []
    frames = open_frames()
    try:
        rows.append({"phase": "camera only", **measure_phase(frames, None, seconds)})
    finally:
        _close(frames)
    for v in variants:
        detector = make_detector(v)
        frames = open_frames()
        try:
            rows.append({"phase": f"pose {v}", **measure_phase(frames, detector, seconds)})
        finally:
            _close(frames)
            detector.close()
    table = pd.DataFrame(rows)
    base = float(table.loc[0, "cpu_pct"])
    notes = [
        "`cpu_pct` is process CPU per wall second (100 = one core); `detect_ms` is one call of "
        "the pose model; `person_pct` is the share of frames with a person found.",
    ]
    if paced:
        notes.append(
            f"A gate that processes a fraction f of the frames costs about "
            f"{base:.1f} + f x (pose cpu_pct - {base:.1f}) on this machine."
        )
    else:
        notes.append(
            "The source is a file read as fast as it decodes: use `detect_ms` only; `fps` and "
            "`cpu_pct` are not what a live camera gives."
        )
    low = table[(table["phase"] != "camera only") & (table["person_pct"] < 90.0)]
    if len(low):
        notes.append(
            "**A person was found in fewer than 90 % of the frames in: "
            + ", ".join(low["phase"])
            + ".** Stand fully in frame and measure again; the cost with nobody in frame is "
            "not the cost while exercising."
        )
    parts = [
        report.header(
            "Cost of pose estimation per frame",
            command,
            seed=None,
            extra={
                "machine": machine(),
                "source": source,
                "phase length": f"{seconds:g} s after {WARMUP_FRAMES} warm-up frames",
            },
        ),
        report.md_table(table, floatfmt=".1f"),
        "",
        *[f"- {n}" for n in notes],
        "",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    return table


def _close(frames) -> None:
    close = getattr(frames, "close", None)
    if close is not None:
        close()  # a generator: runs its finally block, which releases the camera
