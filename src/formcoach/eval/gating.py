"""``formcoach eval gating`` (docs/02 §8): gated vs always-on on identical recorded sessions.

Every session directory is replayed once per gate. The report lists frames processed %, wall
time, CPU % (psutil when installed, else process time / wall time), rep and fault counts, and
whether the rep/fault events match the always-on run of the same session (the correctness
side of the efficiency claim). Because one missed rep makes a whole session "not matching",
the report also pairs each gated rep with the always-on rep it overlaps in time (per arm) and
counts ``reps_same`` (found by both), ``reps_missed`` (always-on only), ``reps_extra`` (gated
only) and ``feedback_same`` (found by both and given the same fault codes).

``prerolls`` (``--preroll``, seconds) adds a frame buffer in front of the pipeline
(:func:`formcoach.app.pipeline.run_pipeline`): every gate but always-on is replayed once per
value and the table gains a ``preroll_s`` column. It asks what a recorded session would have
given with that buffer, at the setting the held-out benchmark chose; a Bench take is replayed
with the values given here (default 0), not with the buffer its live session ran with.

The benchmark on whole public workouts with held-out subjects is
:mod:`formcoach.eval.gating_heldout`; this command is for the fixture and the team's takes."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pandas as pd

from formcoach.app import pipeline, replay_recorded
from formcoach.eval import report
from formcoach.rules.engine import RuleEngine

DEFAULT_OUT = report.REPORTS_DIR / "gating.md"
GATES = ("always_on", "energy", "laptop", "device")


def _cpu_percent_start():
    try:
        import psutil

        p = psutil.Process(os.getpid())
        p.cpu_percent(None)
        return p
    except ImportError:
        return None


def run_session(session: Path, gate: str, rules: RuleEngine | None, preroll_s: float = 0.0) -> dict:
    """One replay of ``session`` with ``gate`` and a frame buffer of ``preroll_s`` seconds."""
    proc = _cpu_percent_start()
    t_cpu0 = time.process_time()
    t0 = time.perf_counter()
    res = pipeline.run_replay(session, gate=gate, headless=True, rules=rules, preroll_s=preroll_s)
    wall = time.perf_counter() - t0
    cpu_pct = (
        proc.cpu_percent(None) if proc else 100.0 * (time.process_time() - t_cpu0) / max(wall, 1e-9)
    )
    reps = [e for e in res.events if e.kind == "rep"]
    faults = sorted(e.payload.get("code", "") for e in res.events if e.kind == "fault")
    return {
        "session": session.name,
        "gate": gate,
        "preroll_s": float(preroll_s),
        "frames_total": res.frames_total,
        "frames_processed": res.frames_processed,
        "frames_processed_pct": round(100.0 * res.frames_processed / max(res.frames_total, 1), 1),
        "gated_s": res.summary["gated_seconds"],
        "imu_s": res.summary["imu_seconds"],
        "wall_s": round(wall, 3),
        "cpu_pct": round(float(cpu_pct), 1),
        "reps": len(reps),
        "faults": len(faults),
        "_faults": faults,
        "_reps": [
            (float(r.t_start), float(r.t_end), tuple(sorted(f["code"] for f in r.faults)), r.arm)
            for r in res.reps
        ],
    }


def compare_reps(ref: list[tuple], got: list[tuple]) -> dict:
    """Pair the reps of a gated run with the always-on run's, arm by arm.

    Reps are ``(t_start, t_end, fault_codes, arm)``, times in seconds. Returns counts:
    ``reps_same`` (paired), ``reps_missed`` (always-on only), ``reps_extra`` (gated only),
    ``feedback_same`` (paired and with the same fault codes). The pairing is
    :func:`formcoach.eval.gating_heldout.match_reps` (at least half of the shorter rep overlaps).
    """
    from formcoach.eval.gating_heldout import match_reps

    same = feedback = 0
    for arm in {r[3] for r in ref} | {r[3] for r in got}:
        a = [r for r in ref if r[3] == arm]
        b = [r for r in got if r[3] == arm]
        pairs = match_reps(a, b)
        same += len(pairs)
        feedback += sum(1 for i, j in pairs if a[i][2] == b[j][2])
    return {
        "reps_same": same,
        "reps_missed": len(ref) - same,
        "reps_extra": len(got) - same,
        "feedback_same": feedback,
    }


def totals(table: pd.DataFrame) -> pd.DataFrame:
    """Sum an :func:`evaluate` table over its sessions: one row per gate (and ``preroll_s`` when
    the table has it), in the order the gates first appear.

    Counts only rows that ran and were compared with always-on. Columns: ``sessions``,
    ``frames_processed_pct`` (of all frames of those sessions), ``always_on_reps``,
    ``reps_same``, ``reps_same_pct`` (of always-on's reps), ``reps_missed``, ``reps_extra`` and
    ``feedback_same_pct`` (of the reps found by both). Empty when no row was compared.
    """
    if "reps_same" not in table.columns:
        return pd.DataFrame()
    ok = table[table["reps_same"].notna()]
    by = ["gate"] + (["preroll_s"] if "preroll_s" in ok.columns else [])
    rows = []
    for key, g in ok.groupby(by, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        same, missed = int(g["reps_same"].sum()), int(g["reps_missed"].sum())
        frames = int(g["frames_total"].sum())
        rows.append(
            {
                **dict(zip(by, key, strict=True)),
                "sessions": len(g),
                "frames_processed_pct": round(
                    100.0 * g["frames_processed"].sum() / max(frames, 1), 1
                ),
                "always_on_reps": same + missed,
                "reps_same": same,
                "reps_same_pct": round(100.0 * same / (same + missed), 1)
                if same + missed
                else None,
                "reps_missed": missed,
                "reps_extra": int(g["reps_extra"].sum()),
                "feedback_same_pct": (
                    round(100.0 * int(g["feedback_same"].sum()) / same, 1) if same else None
                ),
            }
        )
    return pd.DataFrame(rows)


def _without_imu(session: Path) -> bool:
    """Whether ``session``'s ``imu.parquet`` has no rows (a take recorded without a watch)."""
    try:
        return len(pd.read_parquet(session / "imu.parquet", columns=["t"])) == 0
    except (OSError, ValueError):
        return False  # the replay reports the file itself


def evaluate(
    sessions: list[Path],
    gates: tuple[str, ...] = ("always_on", "energy"),
    out: Path = DEFAULT_OUT,
    rules_path: Path | None = None,
    prerolls: tuple[float, ...] = (0.0,),
) -> pd.DataFrame:
    """Replay every session once per gate and write the Markdown table to ``out``; returns it.

    ``prerolls``: frame-buffer lengths in seconds; every gate but ``always_on`` (which a buffer
    cannot change) is replayed once per value. The ``preroll_s`` column is in the table only
    when a value above 0 was asked for.

    Rules: ``rules_path`` (``--rules``) judges every session. Without it a Bench take is judged
    with its own rules and overrides (as recorded) and any other session with the default
    ``rules.yaml``. A gate that cannot run on a session is a row with an ``error`` instead of
    numbers: a Bench take without IMU samples skips every gate that needs them, and a replay
    that fails on a missing file (e.g. the laptop gate's model) or bad input is reported.
    """
    rules = RuleEngine.from_yaml(rules_path)
    prerolls = tuple(dict.fromkeys(max(float(p), 0.0) for p in prerolls)) or (0.0,)
    buffered = any(p > 0 for p in prerolls)
    # always-on first when asked for, once: it is the reference and a buffer cannot change it
    runs = [(g, p) for g in gates for p in ((0.0,) if g == "always_on" else prerolls)]
    rows = []
    for s in sessions:
        s = Path(s)
        bench = replay_recorded.is_bench_session(s)
        session_rules = None if bench and rules_path is None else rules
        no_imu = bench and _without_imu(s)
        base = None
        for g, pre in runs:
            row = {"session": s.name, "gate": g, "preroll_s": pre}
            if no_imu and g not in replay_recorded.NO_IMU_GATES:
                rows.append({**row, "error": "skipped: the take has no IMU samples"})
                continue
            try:
                r = run_session(s, g, session_rules, pre)
            except (FileNotFoundError, ValueError) as exc:  # e.g. laptop gate without a model
                rows.append({**row, "error": str(exc)})
                continue
            if g == "always_on":
                base = r
            ref = base
            r["reps_match"] = bool(ref is not None and r["reps"] == ref["reps"])
            r["faults_match"] = bool(ref is not None and r["_faults"] == ref["_faults"])
            if ref is not None:
                r.update(compare_reps(ref["_reps"], r["_reps"]))
            rows.append(r)
    table = pd.DataFrame(rows).drop(columns=["_faults", "_reps"], errors="ignore")
    if not buffered:
        table = table.drop(columns=["preroll_s"], errors="ignore")
    if "reps_match" in table.columns:
        for c in ("reps_match", "faults_match"):
            table[c] = table[c].astype("boolean")
    for c in ("reps_same", "reps_missed", "reps_extra", "feedback_same"):
        if c in table.columns:
            table[c] = table[c].astype("Int64")
    parts = [
        report.header(
            "Gating benchmark (replayed sessions)",
            "formcoach eval gating",
            extra={
                "sessions": len(sessions),
                "gates": ", ".join(gates),
                **(
                    {
                        "frame buffer": "`preroll_s` seconds of frames from before the gate "
                        "opened are processed too (each row is replayed with its `preroll_s`, "
                        "not with the buffer a take's live session ran with); "
                        "values: " + ", ".join(f"{p:g}" for p in prerolls)
                    }
                    if buffered
                    else {}
                ),
                "note": "identical events vs always_on are the strict correctness check; "
                "reps_same/missed/extra and feedback_same pair each rep with the always-on "
                "rep it overlaps (per arm); CPU % is process CPU during the replay (psutil "
                "when installed)",
            },
        ),
        report.md_table(table, floatfmt=".1f"),
        "",
    ]
    pooled = totals(table)
    if table["session"].nunique() > 1 and len(pooled):
        parts += [
            "## All sessions together",
            "",
            "Sums over the sessions above that ran and were compared with always-on. "
            "`reps_same_pct` is of always-on's reps, `feedback_same_pct` of the reps found by "
            "both.",
            "",
            report.md_table(pooled, floatfmt=".1f"),
            "",
        ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    return table
