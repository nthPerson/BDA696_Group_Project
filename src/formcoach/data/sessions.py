"""Replay sessions cut from whole MM-Fit workouts (``formcoach data make-sessions``).

The committed replay fixture is 30 s around one set. The gating benchmark needs recordings
with exercise, rest and transitions, so each MM-Fit workout is cut into *exercise blocks*: a
run of consecutive sets of one FormCoach exercise (curl, press, raise, squat) together with
the rest between those sets and half of the gap to the neighbouring sets on either side.
Splitting every gap at its midpoint means the blocks of a workout never overlap, so summed
frame counts count no second of the workout twice.

Each block becomes a session directory in the replay layout (``io/replay.py``):
``imu.parquet`` (one watch, resampled to 50 Hz, the rate the gate and the firmware run at),
``pose.parquet`` (MM-Fit 3-D pose, 30 fps) and ``meta.json`` (exercise, the labelled sets with
their rep counts, subject, time range in seconds on the workout clock). Sessions are derived
data: they are written under ``data/processed/mmfit/sessions/`` (gitignored) and rebuilt by
the command.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from formcoach.data import convert, mmfit
from formcoach.io.protocol import SAMPLE_RATE_HZ
from formcoach.signal.resample import resample_stream

TARGET_EXERCISES = ("curl", "press", "raise", "squat")
DEFAULT_OUT = convert.PROCESSED_ROOT / "mmfit" / "sessions"
PLACEMENT = {"sw_l": "wrist_l", "sw_r": "wrist_r"}


def exercise_blocks(sets: pd.DataFrame, t_min: float, t_max: float) -> list[dict]:
    """Cut one workout's set table into exercise blocks.

    ``sets`` has one row per labelled set with ``t_start``, ``t_end`` (seconds) and
    ``exercise`` (canonical name; anything outside :data:`TARGET_EXERCISES` only bounds the
    blocks). ``t_min``/``t_max`` are the first and last second for which the workout has data.

    Returns one dict per block, in time order: ``exercise``, ``index`` (0 for the workout's
    first block of that exercise, 1 for the next, ...), ``t0``/``t1`` (seconds; the midpoint of
    the gap to the neighbouring set, or ``t_min``/``t_max`` at the ends of the workout) and
    ``sets`` (the rows of ``sets`` inside the block).
    """
    s = sets.sort_values("t_start").reset_index(drop=True)
    blocks: list[dict] = []
    seen: dict[str, int] = {}
    i = 0
    while i < len(s):
        ex = s.loc[i, "exercise"]
        if ex not in TARGET_EXERCISES:
            i += 1
            continue
        j = i
        while j + 1 < len(s) and s.loc[j + 1, "exercise"] == ex:
            j += 1
        t0 = t_min if i == 0 else 0.5 * (float(s.loc[i - 1, "t_end"]) + float(s.loc[i, "t_start"]))
        t1 = (
            t_max
            if j == len(s) - 1
            else 0.5 * (float(s.loc[j, "t_end"]) + float(s.loc[j + 1, "t_start"]))
        )
        blocks.append(
            {
                "exercise": ex,
                "index": seen.get(ex, 0),
                "t0": max(float(t0), float(t_min)),
                "t1": min(float(t1), float(t_max)),
                "sets": s.iloc[i : j + 1].reset_index(drop=True),
            }
        )
        seen[ex] = seen.get(ex, 0) + 1
        i = j + 1
    return blocks


def build_mmfit_sessions(
    mmfit_root: Path | None = None,
    out_root: Path = DEFAULT_OUT,
    *,
    devices: tuple[str, ...] = ("sw_l",),
    workouts: list[str] | None = None,
    fs: float = float(SAMPLE_RATE_HZ),
) -> list[Path]:
    """Write one replay session per exercise block and watch; returns the session directories.

    ``devices`` are MM-Fit watch names (``sw_l``, ``sw_r``); ``workouts`` limits the build to
    some workout ids (default: all on disk). The IMU stream is resampled to ``fs`` Hz. A block
    whose watch stream or pose is missing or empty is skipped.

    Raises:
        FileNotFoundError: the MM-Fit download is not under ``mmfit_root``.
    """
    from formcoach.pose.store import write_pose

    root = Path(mmfit_root) if mmfit_root is not None else mmfit.DEFAULT_ROOT
    if not mmfit.available(root):
        raise FileNotFoundError(f"MM-Fit not found under {root}: run `make data` first")
    written: list[Path] = []
    for w in workouts or mmfit.list_workouts(root):
        sets = mmfit.load_sets(root, w)
        try:
            frames, xyz, t_pose = mmfit.load_pose3d(root, w)
        except FileNotFoundError:
            continue
        for dev in devices:
            try:
                stream = mmfit.load_stream(root, w, dev)
            except (FileNotFoundError, ValueError):
                continue
            if len(stream) < 2 or len(t_pose) < 2:
                continue
            t_min = max(float(stream["t"].iloc[0]), float(t_pose[0]))
            t_max = min(float(stream["t"].iloc[-1]), float(t_pose[-1]))
            for b in exercise_blocks(sets, t_min, t_max):
                seg = stream[(stream["t"] >= b["t0"]) & (stream["t"] <= b["t1"])]
                m = (t_pose >= b["t0"]) & (t_pose <= b["t1"])
                if len(seg) < 2 or not m.any():
                    continue
                name = f"{w}_{b['exercise']}{b['index']}_{dev}"
                out = Path(out_root) / name
                out.mkdir(parents=True, exist_ok=True)
                imu = resample_stream(seg.reset_index(drop=True), fs)
                imu.to_parquet(out / "imu.parquet", index=False)
                write_pose(
                    out / "pose.parquet", session=name, frames=frames[m], t=t_pose[m],
                    world=xyz[m], skeleton="h36m17",
                )  # fmt: skip
                meta = {
                    "dataset": "mmfit",
                    "kind": "mmfit_block",
                    "workout": w,
                    "subject": mmfit.subject_id(w),
                    "device": dev,
                    "placement": PLACEMENT.get(dev, dev),
                    "exercise": b["exercise"],
                    "block": int(b["index"]),
                    "expected_reps": int(b["sets"]["reps"].sum()),
                    "sets": [
                        {
                            "activity": r.activity,
                            "exercise": r.exercise,
                            "t_start": float(r.t_start),
                            "t_end": float(r.t_end),
                            "reps": int(r.reps),
                        }
                        for r in b["sets"].itertuples(index=False)
                    ],
                    "t_range": [b["t0"], b["t1"]],
                    "imu_fs_hz": fs,
                    "skeleton": "h36m17",
                    "pose_units": "mm, camera frame (MM-Fit pose_3d)",
                    "license": "MIT (MM-Fit sensor/pose data; Strömbäck, Huang & Radu, IMWUT 2020)",
                    "source": "https://mmfit.github.io/",
                }
                (out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
                written.append(out)
    return written


def list_sessions(root: Path = DEFAULT_OUT) -> list[Path]:
    """Session directories under ``root`` (those with ``meta.json``, ``imu.parquet`` and
    ``pose.parquet``), sorted by name."""
    return sorted(
        p
        for p in Path(root).glob("*")
        if (p / "meta.json").exists()
        and (p / "imu.parquet").exists()
        and (p / "pose.parquet").exists()
    )
