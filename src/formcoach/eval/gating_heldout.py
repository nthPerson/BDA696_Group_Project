"""``formcoach eval gating-heldout``: gated vs always-on vision on whole exercise blocks.

The claim under test (docs/01): a wrist-sensor gate gives the same per-rep feedback as
always-on vision while processing a fraction of the frames. ``eval gating`` checks it on one
30 s clip. This module checks it on every MM-Fit exercise block (``data/sessions.py``:
several sets of one exercise with the rest around and between them), with every learned gate
judged on subjects it never saw:

1. The MM-Fit subjects are dealt into ``folds`` groups. For each group a random-forest gate
   and a CNN gate (quantised to int8, the form the wearable runs) are trained on RecoFit plus
   the *other* MM-Fit subjects, with the training recipes of ``train gate``.
2. Every session of a held-out subject is replayed once per gate through the same pipeline as
   the demo (gate, then angles, rep counter and rules on the frames the gate lets through).
3. Each gated run is compared with the always-on run of the same session, rep by rep.

Reference gates: ``always_on`` (the baseline), ``labels`` (open exactly during the labelled
sets: the fewest frames any gate could process), ``energy`` (the threshold baseline, which has
no training subjects) and ``cnn_deployed`` (the model flashed on the wearables, which *was*
trained on most of these subjects, so it is context, not a held-out result).

What the numbers mean (all per gate, summed over sessions):

- ``frames_pct``: frames handed to the vision pipeline, % of all frames.
- ``set_coverage_pct`` / ``rest_frames_pct``: the same, inside / outside the labelled sets.
- ``rep_recall_pct``: of the reps always-on vision counted inside the sets, the share the
  gated run also counted (a gated rep matches the always-on rep it overlaps by at least half
  of the shorter one's duration). ``missed`` and ``missed_first`` (the first rep of a set) are
  the counts behind it; ``extra`` are gated reps inside sets that match no always-on rep.
- ``feedback_agree_pct``: of the matched reps, the share with exactly the same fault codes.
- ``identical_sessions_pct``: sessions with no missed, no extra and no differing rep.
- ``count_mae``: mean absolute error of the per-set rep count against MM-Fit's labels.
- ``reps_outside``: reps counted outside every labelled set (feedback nobody asked for).
- ``open_delay_s``: seconds from a set's first frame to the first frame of that set the
  pipeline processed. Without a frame buffer this is the gate's reaction time; with one, the
  buffered frames are processed too, so it is no longer the gate's delay and the tables for
  settings with a buffer leave it out. ``sets_never_open``: sets with no processed frame.

Operating points: the main tables use the firmware's constants. With ``sweep`` every window
gate is also run at other settings of ``on_windows`` (active windows before opening),
``off_windows`` (idle windows before closing) and ``preroll_s`` (a frame buffer: frames from
the last seconds before the gate opened are processed when it opens). The report lists every
combination, and :func:`select_points` then reports each gate at the setting chosen on the
*other* folds' subjects, so the quoted operating point was not picked on its test subjects.
The frame buffer exists only in this replay; the live app does not have one.

MM-Fit ships pose, not video, so no pose model runs here and CPU time is not measured: the
cost axis is frames. Per-frame pose cost comes from the live system (``eval pose-cost``).

Memory: a held-out forest is about 2.5 GB once loaded. It is loaded once per fold in the
parent process (:func:`forest_decisions`) and never in the replay workers, which use about
1 GB each; the full run with 8 workers peaks near 11 GB.
"""

from __future__ import annotations

import json
import os
from collections import deque
from pathlib import Path

import numpy as np
import pandas as pd

from formcoach.app import gate as gate_mod
from formcoach.app import pipeline
from formcoach.app.events import EventLog
from formcoach.data import convert
from formcoach.data import sessions as sessions_mod
from formcoach.eval import loso, report
from formcoach.io.protocol import (
    GATE_OFF_WINDOWS,
    GATE_ON_WINDOWS,
    SAMPLE_RATE_HZ,
    WINDOW_STRIDE_SAMPLES,
)
from formcoach.io.replay import PoseReplay, ReplaySource
from formcoach.rules.engine import RuleEngine

DEFAULT_OUT = report.REPORTS_DIR / "gating_heldout.md"
DEFAULT_MODELS = report.REPO_ROOT / "models" / "gating_folds"
# thresholds calibrated on this pose source, so faults are neither absent nor on every rep
DEFAULT_RULES = Path(__file__).resolve().parents[1] / "rules" / "rules.mmfit-pose3d.yaml"
REFERENCE = "always_on"
RECALL_TARGET = 98.0  # % of always-on's reps a chosen operating point must keep (select_points)
RECALL_TARGETS = (95.0, 97.0, 98.0, 99.0)  # the targets the report shows side by side
# what each learned gate leaves in its fold directory; a fold missing one is trained again
_FOLD_FILES = {"rf": ("gate_rf.joblib",), "cnn_int8": ("gate_model.tflite", "preprocess.json")}
# who a gate's model was trained on, relative to the subjects it is scored on
SUBJECTS = {"rf": "held out", "cnn_int8": "held out", "cnn_deployed": "seen"}
MATCH_OVERLAP = 0.5  # of the shorter rep's duration
SET_TOLERANCE_S = 0.5  # a rep belongs to a set if its midpoint is this close to it
LEARNED = ("rf", "cnn_int8")
GATE_ORDER = ("always_on", "labels", "energy", "rf", "cnn_int8", "cnn_deployed")


# ---- one replay -------------------------------------------------------------------------------
def replay(
    session: Path, gate: gate_mod.GateBase, rules: RuleEngine | None, preroll_s: float = 0.0
) -> dict:
    """Replay ``session`` through the pipeline with ``gate``.

    ``preroll_s`` > 0 models a frame buffer in front of the pipeline: frames that arrive while
    the gate is closed are held for that many seconds, and when the gate opens the held ones
    are processed first, so the start of a set is not lost to the gate's reaction time. Held
    frames that age out are skipped. ``0`` is the pipeline as the demo runs it.

    Returns ``{"reps": [(t_start, t_end, codes)], "frame_t": (n,) s, "processed": (n,) bool}``
    where ``codes`` is the sorted tuple of the rep's fault codes.
    """
    src = ReplaySource(session)
    log = EventLog()
    frames = PoseReplay(Path(session) / "pose.parquet")
    exercise = src.meta["exercise"]
    if preroll_s <= 0:
        res = pipeline.run_pipeline(src, frames, exercise=exercise, gate=gate, rules=rules, log=log)
    else:
        pipe = pipeline.Pipeline(exercise=exercise, gate=gate, rules=rules, log=log)
        held: deque = deque()
        it = iter(frames)
        pending = next(it, None)
        for sample in src.iter_samples():
            was_open = pipe.gate_open
            pipe.on_imu(sample)
            if pipe.gate_open and not was_open:
                while held:
                    pipe.on_frame(held.popleft())
            while pending is not None and pending.t <= sample.t:
                if pipe.gate_open:
                    pipe.on_frame(pending)
                else:
                    held.append(pending)
                    while held[0].t < pending.t - preroll_s:
                        pipe.skip_frame(held.popleft().t)
                pending = next(it, None)
        while held:
            pipe.skip_frame(held.popleft().t)
        while pending is not None:
            pipe.skip_frame(pending.t)
            pending = next(it, None)
        res = pipe.finish()
    rows = np.asarray(log.frames, dtype=np.float64).reshape(-1, 3)
    return {
        "reps": [
            (float(r.t_start), float(r.t_end), tuple(sorted(f["code"] for f in r.faults)))
            for r in res.reps
        ],
        "frame_t": rows[:, 0],
        "processed": rows[:, 1].astype(bool),
    }


# ---- comparing a gated run with the always-on run ---------------------------------------------
def match_reps(ref: list[tuple], got: list[tuple]) -> list[tuple[int, int]]:
    """Pair reps of two runs of one session: ``[(i_ref, i_got), ...]``, each rep used once.

    Reps are ``(t_start, t_end, ...)`` in seconds. Going through ``ref`` in time order, a
    reference rep takes the unused rep of ``got`` it overlaps longest, provided the overlap is
    at least :data:`MATCH_OVERLAP` of the shorter of the two.
    """
    used: set[int] = set()
    pairs = []
    for i, r in sorted(enumerate(ref), key=lambda p: p[1][0]):
        best, best_ov = None, 0.0
        for j, g in enumerate(got):
            if j in used:
                continue
            ov = min(r[1], g[1]) - max(r[0], g[0])
            shorter = min(r[1] - r[0], g[1] - g[0])
            if ov > best_ov and ov >= MATCH_OVERLAP * max(shorter, 1e-9):
                best, best_ov = j, ov
        if best is not None:
            used.add(best)
            pairs.append((i, best))
    return pairs


def _set_of(rep: tuple, sets: list[dict]) -> int | None:
    """Index of the labelled set ``rep``'s midpoint lies in (within the tolerance), else None."""
    mid = 0.5 * (rep[0] + rep[1])
    for k, s in enumerate(sets):
        if s["t_start"] - SET_TOLERANCE_S <= mid <= s["t_end"] + SET_TOLERANCE_S:
            return k
    return None


def session_metrics(run: dict, ref: dict, sets: list[dict]) -> dict:
    """Counts for one gated ``run`` of a session against the always-on run ``ref``.

    ``sets`` are the session's labelled sets (``t_start``, ``t_end`` in seconds, ``reps``).
    See the module docstring for what each count means; sums over sessions give the report.
    """
    t, proc = run["frame_t"], run["processed"]
    in_set = np.zeros(len(t), dtype=bool)
    delays: list[float] = []
    for s in sets:
        m = (t >= s["t_start"]) & (t <= s["t_end"])
        in_set |= m
        opened = np.flatnonzero(m & proc)
        delays.append(float(t[opened[0]] - t[m][0]) if len(opened) else float("nan"))

    run_set = [_set_of(r, sets) for r in run["reps"]]
    ref_set = [_set_of(r, sets) for r in ref["reps"]]
    ref_in = [i for i, k in enumerate(ref_set) if k is not None]
    run_in = [j for j, k in enumerate(run_set) if k is not None]
    pairs = match_reps([ref["reps"][i] for i in ref_in], [run["reps"][j] for j in run_in])
    matched_ref = {ref_in[i] for i, _ in pairs}
    first_of_set: set[int] = set()
    for k in range(len(sets)):
        members = [i for i in ref_in if ref_set[i] == k]
        if members:
            first_of_set.add(min(members, key=lambda i: ref["reps"][i][0]))
    missed = [i for i in ref_in if i not in matched_ref]
    same = sum(ref["reps"][ref_in[i]][2] == run["reps"][run_in[j]][2] for i, j in pairs)
    count_err = [
        abs(sum(1 for k2 in run_set if k2 == k) - int(s["reps"])) for k, s in enumerate(sets)
    ]
    return {
        "frames_total": len(t),
        "frames_processed": int(proc.sum()),
        "frames_in_sets": int(in_set.sum()),
        "frames_processed_in_sets": int((proc & in_set).sum()),
        "seconds": float(t[-1] - t[0]) if len(t) > 1 else 0.0,
        "sets": len(sets),
        "reps_label": int(sum(s["reps"] for s in sets)),
        "reps_in_sets": len(run_in),
        "reps_outside": len(run["reps"]) - len(run_in),
        "ref_reps": len(ref_in),
        "matched": len(pairs),
        "missed": len(missed),
        "missed_first": sum(1 for i in missed if i in first_of_set),
        "extra": len(run_in) - len(pairs),
        "same_feedback": int(same),
        "count_abs_err": int(sum(count_err)),
        "sets_exact": sum(1 for e in count_err if e == 0),
        "sets_never_open": int(np.isnan(delays).sum()) if delays else 0,
        "open_delays": [d for d in delays if d == d],
    }


# ---- sessions and gates -----------------------------------------------------------------------
WINDOWED = ("energy", "laptop", "cnn", "precomputed")
_HYSTERESIS = ("on_windows", "off_windows")


class PrecomputedGate(gate_mod._WindowGate):
    """A window gate that looks its decisions up instead of running a model: ``decisions``
    maps the number of samples seen when a window is complete to that window's decision
    (:func:`forest_decisions`). Hysteresis is applied as in every window gate."""

    name = "precomputed"

    def __init__(self, decisions: dict[int, bool], **kw):
        super().__init__(**kw)
        self.decisions = decisions

    def decide(self, x: np.ndarray) -> bool:
        return self.decisions[self._n]


def session_windows(session: Path) -> tuple[list[int], list[np.ndarray]]:
    """The windows a gate decides on when ``session`` is replayed: for each, the number of
    samples seen when it is complete and its samples ``(WINDOW_SAMPLES, 6)`` float32 (m/s²,
    rad/s). Collected by a window gate fed the replay's own samples, so they are exactly what
    a model gate would be given."""
    g = gate_mod._WindowGate()
    counts: list[int] = []
    xs: list[np.ndarray] = []

    def collect(x: np.ndarray) -> bool:
        counts.append(g._n)
        xs.append(x.copy())
        return False

    g.decide = collect  # type: ignore[method-assign]
    for sample in ReplaySource(session).iter_samples():
        g.update(sample)
    return counts, xs


def forest_decisions(
    model_path: Path, sessions: list[Path], n_jobs: int = 1
) -> dict[str, dict[int, bool]]:
    """Every window decision of the forest gate at ``model_path`` on ``sessions``:
    ``{str(session): {samples_seen: active}}``, the same decisions
    :class:`formcoach.app.gate.LaptopGate` makes one window at a time.

    The forest is loaded once here and predicts each session's windows in one batch on
    ``n_jobs`` threads. A held-out forest is about 650 MB on disk and 2.5 GB in memory; loading
    it in every replay worker is what this function exists to avoid.
    """
    import gc

    import joblib

    from formcoach.signal.features import window_features

    model = joblib.load(model_path)
    model.n_jobs = n_jobs
    out: dict[str, dict[int, bool]] = {}
    for session in sessions:
        counts, xs = session_windows(session)
        if not xs:
            out[str(session)] = {}
            continue
        f = np.array([list(window_features(x, 50.0).values()) for x in xs], dtype=np.float32)
        pred = model.predict(f)
        out[str(session)] = {int(n): bool(int(p) == 1) for n, p in zip(counts, pred, strict=True)}
    del model
    gc.collect()
    return out


def _make_gate(spec: dict, sets: list[dict], cache: dict | None = None) -> gate_mod.GateBase:
    """The gate a spec describes, ready for one replay of one session.

    ``cache`` (one dict per session) lets the specs of a sweep share work: a windowed gate's
    model is loaded once, and its window decisions are remembered by sample count. They depend
    only on the samples, not on the hysteresis or the pre-roll, and a session is always
    replayed sample for sample in the same order, so every operating point of one gate reuses
    the first one's decisions.
    """
    kwargs = dict(spec.get("kwargs", {}))
    if spec["kind"] == "labels":
        kwargs["intervals"] = [(s["t_start"], s["t_end"]) for s in sets]
        return gate_mod.make_gate("labels", **kwargs)
    if spec["kind"] == "precomputed":
        kwargs.pop("model_path", None)
        return PrecomputedGate(spec["decisions"], **kwargs)
    if cache is None or spec["kind"] not in WINDOWED:
        g = gate_mod.make_gate(spec["kind"], **kwargs)
        if spec["kind"] == "laptop":
            g.model.n_jobs = 1  # one window at a time: thread start-up would dominate
        return g
    model_kw = {k: v for k, v in kwargs.items() if k not in _HYSTERESIS}
    key = (spec["kind"], tuple(sorted(model_kw.items())))
    if key not in cache:
        g = gate_mod.make_gate(spec["kind"], **model_kw)
        if spec["kind"] == "laptop":
            g.model.n_jobs = 1
        decisions: dict[int, bool] = {}
        inner = g.decide

        def decide(x: np.ndarray, g=g, inner=inner, decisions=decisions) -> bool:
            n = g._n  # samples seen so far: names the window within this session
            if n not in decisions:
                decisions[n] = bool(inner(x))
            return decisions[n]

        g.decide = decide
        cache[key] = g
    g = cache[key]
    g.reset()
    g.hyst = type(g.hyst)(
        kwargs.get("on_windows", GATE_ON_WINDOWS), kwargs.get("off_windows", GATE_OFF_WINDOWS)
    )
    return g


def run_session(task: tuple[str, list[dict], str | None]) -> list[dict]:
    """Replay one session with always-on vision and with every gate in ``specs``; one row of
    :func:`session_metrics` per gate, tagged with the session's name, subject and exercise.
    ``task`` is ``(session_dir, specs, rules_path)`` (plain values: this runs in a worker)."""
    session_dir, specs, rules_path = task
    session = Path(session_dir)
    meta = json.loads((session / "meta.json").read_text(encoding="utf-8"))
    sets = meta["sets"]
    rules = RuleEngine.from_yaml(Path(rules_path) if rules_path else None)
    ref = replay(session, gate_mod.make_gate(REFERENCE), rules)
    rows = []
    cache: dict = {}
    for spec in [{"name": REFERENCE, "kind": REFERENCE}, *specs]:
        if spec["kind"] == REFERENCE:
            run = ref
        else:
            gate = _make_gate(spec, sets, cache)
            run = replay(session, gate, rules, spec.get("preroll_s", 0.0))
        kw = spec.get("kwargs", {})
        windowed = spec["kind"] in WINDOWED
        rows.append(
            {
                "session": session.name,
                "subject": meta.get("subject", ""),
                "exercise": meta["exercise"],
                "gate": spec["name"],
                "on_windows": kw.get("on_windows", GATE_ON_WINDOWS) if windowed else 0,
                "off_windows": kw.get("off_windows", GATE_OFF_WINDOWS) if windowed else 0,
                "preroll_s": float(spec.get("preroll_s", 0.0)),
                "default": bool(spec.get("default", True)),
                **session_metrics(run, ref, sets),
            }
        )
    return rows


def _worker_init() -> None:
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"  # TensorFlow Lite on the CPU; leave the GPU alone
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")


subject_folds = loso.subject_folds  # the same groups as `eval rules-heldout`


# ---- per-fold models --------------------------------------------------------------------------
def _window_scores(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    y_true, y_pred = np.asarray(y_true).astype(bool), np.asarray(y_pred).astype(bool)
    return {
        "windows": len(y_true),
        "accuracy": float((y_true == y_pred).mean()) if len(y_true) else float("nan"),
        "active_recall": float(y_pred[y_true].mean()) if y_true.any() else float("nan"),
        "idle_false_open": float(y_pred[~y_true].mean()) if (~y_true).any() else float("nan"),
    }


def train_fold(
    fold_dir: Path,
    w: pd.DataFrame,
    held: list[str],
    *,
    learned: tuple[str, ...] = LEARNED,
    epochs: int = 10,
    seed: int = report.SEED,
    retrain: bool = False,
    log=print,
) -> dict:
    """Train this fold's gates on every window of ``w`` whose subject is not in ``held`` and
    save them under ``fold_dir``: ``gate_rf.joblib`` (random forest on the window features,
    active vs idle) and ``gate_model.tflite`` + ``preprocess.json`` (the six-class CNN,
    int8). Returns the fold's ``meta.json`` content, which also holds each model's
    window-level scores on the held-out subjects. A fold already trained with the same
    subjects, seed, epochs and window count is reused unless ``retrain``.
    """
    import joblib

    from formcoach.models.rf import make_rf
    from formcoach.signal.windows import windows_to_array

    fold_dir = Path(fold_dir)
    test = w["subject"].isin(held).to_numpy()
    key = {
        "held": sorted(held),
        "seed": seed,
        "epochs": epochs,
        "train_windows": int((~test).sum()),
        "datasets": sorted(w["dataset"].unique().tolist()),
        "learned": list(learned),
    }
    meta_path = fold_dir / "meta.json"
    if meta_path.exists() and not retrain:
        old = json.loads(meta_path.read_text(encoding="utf-8"))
        files = [n for g, ns in _FOLD_FILES.items() if g in learned for n in ns]
        complete = all((fold_dir / n).exists() for n in files)
        if complete and all(old.get(k) == v for k, v in key.items()):
            log(f"  reusing {fold_dir}")
            return old
    fold_dir.mkdir(parents=True, exist_ok=True)
    meta = {**key, "scores": {}}
    y_active = w["label_active"].to_numpy().astype(int)
    if "rf" in learned:
        model = make_rf(seed=seed)
        model.fit(loso.feature_matrix(w[~test]), y_active[~test])
        joblib.dump(model, fold_dir / "gate_rf.joblib")
        if test.any():
            meta["scores"]["rf"] = _window_scores(
                y_active[test], model.predict(loso.feature_matrix(w[test]))
            )
    if "cnn_int8" in learned:
        from formcoach.models import cnn, export

        X = windows_to_array(w[~test])
        y = w["label_exercise"].to_numpy()[~test]
        groups = w["subject"].to_numpy()[~test]
        res = cnn.train(X, y, groups, classes=cnn.CLASSES6, seed=seed, epochs=epochs, verbose=0)
        res.preprocess.save(fold_dir / "preprocess.json", cnn.CLASSES6)
        rng = np.random.default_rng(seed)
        rep = rng.choice(len(X), size=min(500, len(X)), replace=False)
        tfl = export.to_tflite_int8(
            res.model, res.preprocess.apply(X[rep]), fold_dir / "gate_model.tflite"
        )
        meta["epochs_run"] = len(res.history.get("loss", []))
        if test.any():
            pred = export.tflite_predict(tfl, res.preprocess.apply(windows_to_array(w[test])))
            meta["scores"]["cnn_int8"] = _window_scores(
                y_active[test], pred != cnn.CLASSES6.index("idle")
            )
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


# operating points tried on top of the firmware's constants (2 windows to open, 12 to close,
# no frame buffer): how fast the gate opens, how long it holds, how many seconds of frames are
# kept back for when it opens
DEFAULT_SWEEP = {"on_windows": (1, 2), "off_windows": (12, 40), "preroll_s": (0.0, 2.0, 4.0)}


def _fold_specs(
    fold_dir: Path, learned: tuple[str, ...], deployed: bool, sweep: dict | None = None
) -> list[dict]:
    """Gate specs for one fold: every gate at the firmware's constants (``default``), plus,
    with ``sweep``, each windowed gate at every other combination of ``on_windows``,
    ``off_windows`` and ``preroll_s`` and the ideal gate at every ``preroll_s``."""
    base = [{"name": "energy", "kind": "energy", "kwargs": {}}]
    if "rf" in learned:
        base.append(
            {
                "name": "rf",
                "kind": "laptop",
                "kwargs": {"model_path": str(fold_dir / "gate_rf.joblib")},
            }
        )
    if "cnn_int8" in learned:
        base.append(
            {
                "name": "cnn_int8",
                "kind": "cnn",
                "kwargs": {"model_path": str(fold_dir / "gate_model.tflite")},
            }
        )
    if deployed:
        base.append({"name": "cnn_deployed", "kind": "cnn", "kwargs": {}})
    specs = [{"name": "labels", "kind": "labels", "default": True}]
    specs += [{**b, "default": True} for b in base]
    if sweep:
        prerolls = tuple(sweep.get("preroll_s", (0.0,)))
        specs += [
            {"name": "labels", "kind": "labels", "preroll_s": pre, "default": False}
            for pre in prerolls
            if pre > 0
        ]
        for b in base:
            for on in sweep.get("on_windows", (GATE_ON_WINDOWS,)):
                for off in sweep.get("off_windows", (GATE_OFF_WINDOWS,)):
                    for pre in prerolls:
                        if (on, off, pre) == (GATE_ON_WINDOWS, GATE_OFF_WINDOWS, 0.0):
                            continue  # the default, already listed
                        specs.append(
                            {
                                **b,
                                "kwargs": {**b["kwargs"], "on_windows": on, "off_windows": off},
                                "preroll_s": pre,
                                "default": False,
                            }
                        )
    return specs


# ---- tables -----------------------------------------------------------------------------------
def _pct(a: float, b: float) -> float:
    return round(100.0 * a / b, 1) if b else float("nan")


CONFIG = ["on_windows", "off_windows", "preroll_s"]


def _with_decisions(specs: list[dict], decisions: dict[int, bool] | None) -> list[dict]:
    """``specs`` with every forest gate replaced by a lookup of ``decisions`` (one session's
    entry of :func:`forest_decisions`); unchanged without them."""
    if decisions is None:
        return specs
    return [
        {**sp, "kind": "precomputed", "decisions": decisions} if sp["kind"] == "laptop" else sp
        for sp in specs
    ]


def summarise(rows: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Sum the per-session counts of ``rows`` over each group of ``by`` and derive the report's
    rates (see the module docstring). Gates come out in :data:`GATE_ORDER`."""
    out = []
    for key, g in rows.groupby(by, sort=True):
        key = key if isinstance(key, tuple) else (key,)
        delays = [d for ds in g["open_delays"] for d in ds]
        s = g.sum(numeric_only=True)
        identical = (g["missed"] == 0) & (g["extra"] == 0) & (g["same_feedback"] == g["matched"])
        rest = s["frames_total"] - s["frames_in_sets"]
        out.append(
            {
                **dict(zip(by, key, strict=True)),
                "sessions": len(g),
                "hours": round(s["seconds"] / 3600.0, 2),
                "frames_pct": _pct(s["frames_processed"], s["frames_total"]),
                "set_coverage_pct": _pct(s["frames_processed_in_sets"], s["frames_in_sets"]),
                "rest_frames_pct": _pct(
                    s["frames_processed"] - s["frames_processed_in_sets"], rest
                ),
                "ref_reps": int(s["ref_reps"]),
                "rep_recall_pct": _pct(s["matched"], s["ref_reps"]),
                "missed": int(s["missed"]),
                "missed_first": int(s["missed_first"]),
                "extra": int(s["extra"]),
                "feedback_agree_pct": _pct(s["same_feedback"], s["matched"]),
                "identical_sessions_pct": _pct(int(identical.sum()), len(g)),
                "count_mae": round(s["count_abs_err"] / s["sets"], 2) if s["sets"] else np.nan,
                "sets_exact_pct": _pct(s["sets_exact"], s["sets"]),
                "reps_outside": int(s["reps_outside"]),
                "open_delay_s_median": round(float(np.median(delays)), 2) if delays else np.nan,
                "open_delay_s_p90": (
                    round(float(np.percentile(delays, 90)), 2) if delays else np.nan
                ),
                "sets_never_open": int(s["sets_never_open"]),
            }
        )
    table = pd.DataFrame(out)
    if "gate" in table.columns:
        order = {g: i for i, g in enumerate(GATE_ORDER)}
        table = table.assign(_o=table["gate"].map(lambda g: order.get(g, len(order))))
        keys = (
            [c for c in by if c not in ("gate", *CONFIG)] + ["_o"] + [c for c in by if c in CONFIG]
        )
        table = table.sort_values(keys).drop(columns="_o")
    return table.reset_index(drop=True)


def operating_points(rows: pd.DataFrame) -> pd.DataFrame:
    """One row per gate and operating point (``on_windows``, ``off_windows``, ``preroll_s``),
    with ``hold_s`` (seconds of idle windows before the gate closes) and the columns that
    carry the trade-off. ``default`` marks the firmware's constants."""
    t = summarise(rows, ["gate", *CONFIG])
    stride_s = WINDOW_STRIDE_SAMPLES / SAMPLE_RATE_HZ
    t.insert(3, "hold_s", t["off_windows"] * stride_s)
    is_default = rows.groupby(["gate", *CONFIG])["default"].first().reset_index()
    t = t.merge(is_default, on=["gate", *CONFIG])
    keep = [
        "gate", "on_windows", "off_windows", "hold_s", "preroll_s", "default", "frames_pct",
        "set_coverage_pct", "rep_recall_pct", "missed", "missed_first", "extra",
        "feedback_agree_pct", "count_mae", "sets_exact_pct", "reps_outside",
    ]  # fmt: skip
    return t[keep]


def select_points(
    rows: pd.DataFrame, held_groups: list[list[str]], min_recall: float = RECALL_TARGET
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Choose each gate's operating point without the subjects it is then scored on.

    For every fold and gate, the operating points are ranked on the sessions of the *other*
    folds' subjects: the one that processes the fewest frames while keeping at least
    ``min_recall`` % of always-on's reps is chosen (if none reaches it, the one with the
    highest recall, then the fewest frames). The fold's own sessions are then scored at that
    point, and the folds are pooled.

    Returns ``(pooled, choices, by_exercise)``: ``pooled`` has one row per gate in the columns
    of :func:`summarise`; ``choices`` one row per gate and fold with the chosen ``on_windows``,
    ``hold_s``, ``preroll_s`` and the recall and frames it had on the selection subjects;
    ``by_exercise`` is ``pooled`` split by exercise. All three are empty with a single fold.
    A learned gate's sessions are always scored by the model that never saw their subject, in
    selection as in test.
    """
    stride_s = WINDOW_STRIDE_SAMPLES / SAMPLE_RATE_HZ
    picked, choices = [], []
    for gate, g in rows.groupby("gate", sort=False):
        if g.groupby(CONFIG).ngroups < 2:
            continue
        for k, held in enumerate(held_groups):
            test = g[g["subject"].isin(held)]
            select = g[~g["subject"].isin(held)]
            if test.empty or select.empty:
                continue
            sums = select.groupby(CONFIG)[
                ["matched", "ref_reps", "frames_processed", "frames_total"]
            ].sum()
            cand = pd.DataFrame(
                {
                    "rep_recall_pct": 100.0 * sums["matched"] / sums["ref_reps"],
                    "frames_pct": 100.0 * sums["frames_processed"] / sums["frames_total"],
                }
            ).reset_index()  # unrounded: a setting at 97.96 % has not reached 98 %
            ok = cand[cand["rep_recall_pct"] >= min_recall]
            best = (
                ok.sort_values(["frames_pct", "rep_recall_pct"], ascending=[True, False])
                if len(ok)
                else cand.sort_values(["rep_recall_pct", "frames_pct"], ascending=[False, True])
            ).iloc[0]
            at = (test[CONFIG] == best[CONFIG].to_numpy()).all(axis=1)
            picked.append(test[at])
            choices.append(
                {
                    "gate": gate,
                    "fold": k,
                    "held_out": ", ".join(held),
                    "on_windows": int(best["on_windows"]),
                    "hold_s": float(best["off_windows"]) * stride_s,
                    "preroll_s": float(best["preroll_s"]),
                    "reached_target": bool(len(ok)),
                    "selection_recall_pct": round(float(best["rep_recall_pct"]), 1),
                    "selection_frames_pct": round(float(best["frames_pct"]), 1),
                }
            )
    if not picked:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    scored = pd.concat(picked)
    return (
        summarise(scored, ["gate"]),
        pd.DataFrame(choices),
        summarise(scored, ["exercise", "gate"]),
    )


def selection_sensitivity(
    rows: pd.DataFrame, held_groups: list[list[str]], targets: tuple[float, ...] = RECALL_TARGETS
) -> pd.DataFrame:
    """:func:`select_points` for several recall targets side by side: one row per gate and
    target with the pooled frames, reps kept, feedback agreement and count error, and the
    number of folds in which some setting reached the target on the selection subjects. Shows
    how much the quoted result depends on the target that was picked."""
    out = []
    for target in targets:
        pooled, choices, _ = select_points(rows, held_groups, min_recall=target)
        if pooled.empty:
            continue
        reached = choices.groupby("gate")["reached_target"].sum()
        for r in pooled.itertuples(index=False):
            out.append(
                {
                    "gate": r.gate,
                    "target_pct": target,
                    "folds_reaching_target": int(reached[r.gate]),
                    "frames_pct": r.frames_pct,
                    "rep_recall_pct": r.rep_recall_pct,
                    "missed": r.missed,
                    "feedback_agree_pct": r.feedback_agree_pct,
                    "count_mae": r.count_mae,
                    "reps_outside": r.reps_outside,
                }
            )
    table = pd.DataFrame(out)
    if table.empty:
        return table
    order = {g: i for i, g in enumerate(GATE_ORDER)}
    table = table.assign(_o=table["gate"].map(lambda g: order.get(g, len(order))))
    return table.sort_values(["_o", "target_pct"]).drop(columns="_o").reset_index(drop=True)


def _with_subjects(table: pd.DataFrame) -> pd.DataFrame:
    """``table`` with a ``subjects`` column after ``gate``: whether the gate's model was
    trained without the subjects it is scored on (``held out``), with them (``seen``), or has
    no training subjects at all (empty)."""
    out = table.copy()
    out.insert(
        list(out.columns).index("gate") + 1, "subjects", out["gate"].map(SUBJECTS).fillna("")
    )
    return out


def _fig_tradeoff(points: pd.DataFrame, path: Path) -> None:
    """Frames processed (x) against reps kept (y): one marker per gate and operating point,
    the firmware's constants drawn larger with a black edge."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    markers = {"always_on": "*", "labels": "D", "energy": "s", "rf": "^", "cnn_int8": "o",
               "cnn_deployed": "P"}  # fmt: skip
    for k, (gate, g) in enumerate(points.groupby("gate", sort=False)):
        colour = f"C{k}"
        other = g[~g["default"]]
        ax.scatter(other["frames_pct"], other["rep_recall_pct"], s=22, alpha=0.55,
                   marker=markers.get(gate, "o"), color=colour)  # fmt: skip
        base = g[g["default"]]
        ax.scatter(base["frames_pct"], base["rep_recall_pct"], s=90, label=gate, zorder=3,
                   marker=markers.get(gate, "o"), color=colour, edgecolor="black",
                   linewidth=0.9)  # fmt: skip
    ax.set_xlabel("frames processed (% of all frames)")
    ax.set_ylabel("reps kept (% of always-on reps inside sets)")
    ax.set_xlim(0, 105)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="lower right", title="large marker: firmware constants",
              title_fontsize=7)  # fmt: skip
    ax.set_title("Gated vs always-on vision, MM-Fit exercise blocks", fontsize=10)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)


# ---- the evaluation ---------------------------------------------------------------------------
def evaluate(
    sessions_root: Path = sessions_mod.DEFAULT_OUT,
    out: Path = DEFAULT_OUT,
    *,
    processed_root: Path = convert.PROCESSED_ROOT,
    datasets: tuple[str, ...] = ("recofit", "mmfit"),
    folds: int = 5,
    learned: tuple[str, ...] = LEARNED,
    deployed: bool = True,
    sweep: dict | None = None,
    device: str | None = "sw_l",
    epochs: int = 10,
    models_dir: Path = DEFAULT_MODELS,
    rules_path: Path | None = DEFAULT_RULES,
    jobs: int = 1,
    retrain: bool = False,
    seed: int = report.SEED,
    command: str = "formcoach eval gating-heldout",
    log=print,
) -> dict:
    """Run the held-out gating benchmark and write ``out`` (Markdown), a per-session CSV next
    to it and the trade-off figure. Returns ``{"overall", "by_exercise", "points",
    "sessions", "folds"}`` (four DataFrames and the list of fold metadata).

    ``sessions_root`` holds the block sessions (``formcoach data make-sessions``); ``device``
    keeps only that watch's sessions (``None``: all). ``learned`` are the gates trained per
    fold (``rf``, ``cnn_int8``; the CNN needs the ``train`` extra); ``deployed`` adds the
    firmware's model as a reference. ``datasets`` are the training window sets under
    ``processed_root``. ``sweep`` (e.g. :data:`DEFAULT_SWEEP`) also runs every gate at other
    operating points; the main tables stay at the firmware's constants. ``jobs`` replays that
    many sessions at once.

    Raises:
        FileNotFoundError: no sessions under ``sessions_root``, or no training windows.
    """
    from formcoach.signal import build

    all_sessions = sessions_mod.list_sessions(sessions_root)
    metas = {s: json.loads((s / "meta.json").read_text(encoding="utf-8")) for s in all_sessions}
    sessions = [s for s in all_sessions if device is None or metas[s].get("device") == device]
    if not sessions:
        raise FileNotFoundError(
            f"no sessions under {sessions_root}: run `formcoach data make-sessions` first"
        )
    subjects = sorted({metas[s]["subject"] for s in sessions})
    held_groups = subject_folds(subjects, folds, seed)

    w = None
    if learned:
        parts = []
        for ds in datasets:
            p = build.load_windows(processed_root, ds, min_purity=0.8)
            loso.check_units(p)
            parts.append(p)
        w = pd.concat(parts, ignore_index=True)
        loso.check_units(w)

    fold_meta, tasks = [], []
    for k, held in enumerate(held_groups):
        fold_dir = Path(models_dir) / f"fold{k}"
        log(f"fold {k}: held-out subjects {', '.join(held)}")
        meta = {"held": held, "scores": {}}
        if learned:
            meta = train_fold(
                fold_dir, w, held, learned=learned, epochs=epochs, seed=seed, retrain=retrain,
                log=log,
            )  # fmt: skip
        fold_meta.append({"fold": k, **meta})
        specs = _fold_specs(fold_dir, learned, deployed, sweep)
        fold_sessions = [s for s in sessions if metas[s]["subject"] in held]
        decisions = {}
        if "rf" in learned and fold_sessions:
            log(f"fold {k}: forest decisions for {len(fold_sessions)} sessions")
            decisions = forest_decisions(
                fold_dir / "gate_rf.joblib", fold_sessions, n_jobs=max(1, min(jobs, 8))
            )
        for s in fold_sessions:
            tasks.append(
                (
                    str(s),
                    _with_decisions(specs, decisions.get(str(s))),
                    str(rules_path) if rules_path else None,
                )
            )
    del w

    log(f"replaying {len(tasks)} sessions x {len(tasks[0][1]) + 1} gate runs")
    if jobs > 1 and len(tasks) > 1:
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(
            max_workers=jobs, mp_context=mp.get_context("spawn"), initializer=_worker_init
        ) as ex:
            results = list(ex.map(run_session, tasks))
    else:
        results = [run_session(t) for t in tasks]
    rows = pd.DataFrame([r for rs in results for r in rs])
    base = rows[rows["default"]]
    overall = summarise(base, ["gate"])
    by_exercise = summarise(base, ["exercise", "gate"])
    points = operating_points(rows)
    selected, choices, selected_by_exercise = (
        select_points(rows, held_groups) if sweep else (None, None, None)
    )
    sensitivity = selection_sensitivity(rows, held_groups) if sweep else None

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    csv_path = out.with_name(out.stem + "_sessions.csv")
    per_session = rows.drop(columns=["open_delays"]).assign(
        open_delay_s_median=[
            round(float(np.median(d)), 2) if d else np.nan for d in rows["open_delays"]
        ]
    )
    per_session.to_csv(csv_path, index=False, lineterminator="\n")
    fig_dir = report.FIGURES_DIR if out.parent == report.REPORTS_DIR else out.parent / "figures"
    fig_path = fig_dir / f"{out.stem}_tradeoff.png"
    _fig_tradeoff(points, fig_path)

    score_rows = [
        {"fold": m["fold"], "held_out": ", ".join(m["held"]), "gate": name, **sc}
        for m in fold_meta
        for name, sc in m.get("scores", {}).items()
    ]
    ref = base[base["gate"] == REFERENCE]
    set_pct = _pct(ref["frames_in_sets"].sum(), ref["frames_total"].sum())
    parts = [
        report.header(
            "Gated vs always-on vision on held-out subjects (MM-Fit exercise blocks)",
            command,
            seed=seed,
            extra={
                "sessions": f"{len(tasks)} exercise blocks from "
                f"{rows['session'].str.split('_').str[0].nunique()} workouts, "
                f"{len(subjects)} subjects, watch `{device or 'all'}`, "
                f"{ref['seconds'].sum() / 3600.0:.1f} h, {int(ref['sets'].sum())} labelled sets "
                f"with {int(ref['reps_label'].sum())} labelled reps",
                "time inside labelled sets": f"{set_pct} % of all frames (the rest is rest "
                "and transitions)",
                "folds": f"{len(held_groups)} groups of held-out MM-Fit subjects; `rf` and "
                f"`cnn_int8` are trained on {' + '.join(datasets)} without them "
                f"(CNN: {epochs} epochs)",
                "not held out": "`cnn_deployed` is the model on the wearables, trained on "
                "most of these subjects; `energy` and `labels` have no training subjects",
                "rules": report.repo_relative(rules_path) if rules_path else "packaged rules.yaml",
                "pose": "MM-Fit 3-D pose (no pose model runs, so CPU time is not measured)",
            },
        ),
        "## All sessions, firmware constants "
        f"(open after {GATE_ON_WINDOWS} active windows, close after {GATE_OFF_WINDOWS} idle, "
        "no frame buffer)",
        "",
        report.md_table(_with_subjects(overall), floatfmt=".2f"),
        "",
        "## Per exercise, firmware constants",
        "",
        report.md_table(_with_subjects(by_exercise.drop(columns=["hours"])), floatfmt=".2f"),
        "",
    ]
    if sweep:
        parts += [
            "## Operating points",
            "",
            "Each gate at other settings: `on_windows` active windows to open, `hold_s` seconds "
            "of idle windows before closing, and `preroll_s` seconds of frames kept back and "
            "processed when the gate opens. The settings were not chosen on these subjects: "
            "every combination tried is listed.",
            "",
            report.md_table(_with_subjects(points.drop(columns=["off_windows"])), floatfmt=".2f"),
            "",
        ]
    if selected is not None and len(selected):
        no_delay = ["hours", "open_delay_s_median", "open_delay_s_p90"]
        parts += [
            "## Settings chosen without the test subjects",
            "",
            f"For each fold, every gate's operating point is chosen on the other folds' "
            f"subjects (fewest frames processed while keeping at least {RECALL_TARGET:g} % of "
            "always-on's reps; if none does, the highest recall) and then scored on the fold's "
            "own subjects. Pooled over the folds (`subjects` says whether the gate's model was "
            "trained without the subjects it is scored on; `seen` rows are context only):",
            "",
            report.md_table(_with_subjects(selected.drop(columns=no_delay)), floatfmt=".2f"),
            "",
            "The same, per exercise:",
            "",
            report.md_table(
                _with_subjects(selected_by_exercise.drop(columns=no_delay)), floatfmt=".2f"
            ),
            "",
            "The setting chosen for each fold:",
            "",
            report.md_table(choices, floatfmt=".2f"),
            "",
            "### Other targets",
            "",
            f"The {RECALL_TARGET:g} % target is a choice, and it was made after the table of "
            "operating points above had been seen. The same procedure with other targets "
            "(`folds_reaching_target`: folds in which some setting reached the target on the "
            "selection subjects):",
            "",
            report.md_table(_with_subjects(sensitivity), floatfmt=".2f"),
            "",
            "A session of a selection subject is gated by the model of that subject's own "
            "fold, which was trained on data that includes the test fold's subjects. No test "
            "session takes part in the choice, but the choice is not blind to the test "
            "subjects in that indirect sense.",
            "",
        ]
    parts += [report.relative_figure(fig_path, out), ""]
    if score_rows:
        parts += [
            "## Window-level scores of each fold's models on its held-out subjects",
            "",
            report.md_table(pd.DataFrame(score_rows), floatfmt=".3f"),
            "",
        ]
    parts += [
        f"Per-session counts: `{report.repo_relative(csv_path)}`. Column meanings: the "
        "docstring of `src/formcoach/eval/gating_heldout.py`.",
        "",
    ]
    out.write_text("\n".join(parts), encoding="utf-8")
    return {
        "overall": overall,
        "by_exercise": by_exercise,
        "points": points,
        "selected": selected,
        "selected_by_exercise": selected_by_exercise,
        "choices": choices,
        "sensitivity": sensitivity,
        "sessions": rows,
        "folds": fold_meta,
    }
