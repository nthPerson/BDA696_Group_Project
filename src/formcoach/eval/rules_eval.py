"""``formcoach eval rules`` (docs/02 §8): validate rules.yaml on MM-Fit 3-D pose.

For every MM-Fit set of the four v1 exercises the pose_3d segment is run through the same
angle → adaptive rep segmentation → metrics path as the live pipeline. MM-Fit reps are taken
as correct form, so the **pass rate** of each rule (fraction of reps it does *not* flag) is
its false-alarm complement. The **perturbation table** applies each synthetic fault to every
rep's 30-step angle series (ROM × 0.7, +25° trunk lean, speed × 2, elbow shifted 0.2 torso,
bent elbow at the peak, knee valgus) and reports the detection rate of the intended rule.
``--calibrate-out`` writes a rules.yaml copy whose thresholds sit at the 5th/95th percentile
of the correct-form distribution for this pose source (docs/02 §7).

The report is named after the rules file it grades (:func:`default_out`), so grading a
calibrated file (``--rules rules.mmfit-pose3d.yaml``) writes ``rules_validation_mmfit-pose3d.md``
beside the design-default ``rules_validation.md`` instead of over it; ``--out`` overrides the
name. The figure follows the report's name (``figures/<report stem>_metrics.png``).

``formcoach eval rules-heldout`` (:func:`evaluate_heldout`) is the honest test of that
calibration: thresholds are set on some subjects and judged on the others, rule by rule.
"""

from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from formcoach.app.pipeline import REP_STEPS, RepMetrics, metrics_from_angles, resample_rep_angles
from formcoach.data import mmfit
from formcoach.eval import report
from formcoach.pose import angles as angles_mod
from formcoach.pose import normalize
from formcoach.pose.reps import RepSegmenter
from formcoach.rules.engine import RuleEngine

DEFAULT_OUT = report.REPORTS_DIR / "rules_validation.md"
PACKAGED_RULES = "rules.yaml"  # the design-default file in src/formcoach/rules/
DEFAULT_HELDOUT_OUT = report.REPORTS_DIR / "rules_heldout.md"
# a rule "works" in the held-out report when it leaves at least this share of unmodified reps
# alone and catches at least this share of the reps given its synthetic fault
WORKS_PASS, WORKS_DETECT = 0.90, 0.90
METRIC_KEYS = (
    "duration_s",
    "elbow_min",
    "elbow_max",
    "upper_arm_trunk_drift",
    "elbow_drift_max",
    "trunk_incl_max",
    "abd_peak",
    "elbow_at_abd_peak",
    "knee_min",
    "trunk_incl_at_bottom",
    "knee_track_at_bottom",
    "elbow_top_asymmetry",
    "hip_knee_height_at_bottom",
    "elbow_asymmetry",
)
PRIMARY = {"curl": "elbow", "press": "elbow", "raise": "shoulder_abd", "squat": "knee"}
MMFIT_CONTEXT = frozenset({"two_arm", "frontal_view"})  # MM-Fit: both arms, frontal camera
# perturbation name -> (exercise, expected code, function(angles, duration) -> (angles, duration))
PERTURBATIONS: dict[str, tuple[str, str]] = {
    "rom_x0.7": ("curl", "CURL_PARTIAL_ROM"),
    "elbow_shift_0.2": ("curl", "CURL_SWING"),
    "speed_x2": ("curl", "CURL_TOO_FAST"),
    "press_no_lockout": ("press", "PRESS_NO_LOCKOUT"),
    "press_trunk_lean_25": ("press", "PRESS_TRUNK_LEAN"),
    "raise_bent_elbow": ("raise", "RAISE_BENT_ELBOW"),
    "raise_partial": ("raise", "RAISE_PARTIAL"),
    "squat_shallow": ("squat", "SQUAT_SHALLOW"),
    "trunk_lean_25": ("squat", "SQUAT_FORWARD_LEAN"),
    "knee_valgus": ("squat", "SQUAT_KNEE_VALGUS"),
    "squat_speed_x2": ("squat", "SQUAT_TOO_FAST"),
}


def default_out(rules_path: Path | None, reports_dir: Path = report.REPORTS_DIR) -> Path:
    """Report path for grading ``rules_path``: ``rules_validation.md`` for the packaged
    ``rules.yaml`` (or none given), else ``rules_validation_<name>.md``, where ``<name>`` is the
    file's stem without a leading ``rules.`` (``rules.mmfit-pose3d.yaml`` → ``mmfit-pose3d``)."""
    if rules_path is None or Path(rules_path).name == PACKAGED_RULES:
        return reports_dir / DEFAULT_OUT.name
    stem = Path(rules_path).stem
    name = stem.removeprefix("rules.") or stem
    return reports_dir / f"rules_validation_{name}.md"


def _calibrated_on_mmfit(rules_path: Path | None) -> bool:
    """True when ``rules_path`` was written by ``--calibrate-out`` (its ``calibrated_from`` names
    the MM-Fit pose source), i.e. its thresholds were tuned on the reps this command grades."""
    if rules_path is None:
        return False
    doc = yaml.safe_load(Path(rules_path).read_text(encoding="utf-8")) or {}
    origin = doc.get("calibrated_from") or {}
    return origin.get("pose_source") == "mmfit-pose3d"


def _perturb(
    name: str, a: dict[str, np.ndarray], duration: float
) -> tuple[dict[str, np.ndarray], float]:
    a = {k: v.copy() for k, v in a.items()}
    if name in ("rom_x0.7", "press_no_lockout", "squat_shallow"):
        key = {"rom_x0.7": "elbow", "press_no_lockout": "elbow", "squat_shallow": "knee"}[name]
        for s in ("l", "r"):
            v = a[f"{key}_{s}"]
            rest = np.nanmax(v) if name != "press_no_lockout" else np.nanmin(v)
            a[f"{key}_{s}"] = rest + (v - rest) * 0.7
        if name == "squat_shallow":
            for s in ("l", "r"):
                a[f"hip_knee_height_{s}"] = a[f"hip_knee_height_{s}"] + 0.3
    elif name == "elbow_shift_0.2":
        for s in ("l", "r"):
            a[f"elbow_drift_{s}"] = a[f"elbow_drift_{s}"] + np.linspace(0, 0.25, REP_STEPS)
            a[f"upper_arm_trunk_{s}"] = a[f"upper_arm_trunk_{s}"] + np.linspace(0, 25, REP_STEPS)
    elif name in ("speed_x2", "squat_speed_x2"):
        duration = duration / 2.0
    elif name in ("press_trunk_lean_25", "trunk_lean_25"):
        a["trunk_incl"] = a["trunk_incl"] + 25.0
    elif name == "raise_bent_elbow":
        for s in ("l", "r"):
            a[f"elbow_{s}"] = np.minimum(a[f"elbow_{s}"], 120.0)
    elif name == "raise_partial":
        # a half-hearted raise: the whole abduction curve scaled toward zero (peak x 0.55)
        for side in ("l", "r"):
            a[f"shoulder_abd_{side}"] = a[f"shoulder_abd_{side}"] * 0.55
    elif name == "knee_valgus":
        for s in ("l", "r"):
            a[f"knee_track_{s}"] = a[f"knee_track_{s}"] - 0.15
    else:
        raise KeyError(name)
    return a, duration


def _reps_for_set(xyz, t, sk, exercise: str, engine: RuleEngine) -> list[RepMetrics]:
    up = normalize.estimate_up_vector(xyz, sk)
    a = angles_mod.joint_angles(xyz.astype(np.float64), sk, up)
    key = PRIMARY[exercise]
    primary = normalize.smooth_angles(0.5 * (a[f"{key}_l"] + a[f"{key}_r"]))
    cfg = engine.rep_config(exercise)
    seg = RepSegmenter(
        enter=cfg["enter"],
        exit=cfg["exit"],
        mode=cfg["mode"],
        adaptive=cfg["adaptive"],
        window_s=cfg["window_s"],
        min_range=cfg["min_range"],
        frac=cfg["frac"],
    )
    series = {k: np.asarray(v) for k, v in a.items()}
    out = []
    for i in range(len(t)):
        rep = seg.push(float(t[i]), float(primary[i]))
        if rep is not None:
            res = resample_rep_angles(rep, t, series)
            out.append(
                RepMetrics(
                    exercise,
                    rep.rep_id,
                    rep.t_start,
                    rep.t_end,
                    rep.duration_s,
                    "pose",
                    res,
                    metrics_from_angles(res, rep.duration_s),
                )
            )
    return out


def collect_reps(
    raw_root: Path, engine: RuleEngine, workouts: list[str] | None = None
) -> tuple[list[RepMetrics], pd.DataFrame]:
    """All correct-form reps from MM-Fit sets of the four exercises + per-set segmentation table."""
    reps, seg, _ = collect_reps_by_subject(raw_root, engine, workouts)
    return reps, seg


def collect_reps_by_subject(
    raw_root: Path, engine: RuleEngine, workouts: list[str] | None = None
) -> tuple[list[RepMetrics], pd.DataFrame, list[str]]:
    """:func:`collect_reps` plus, as a third value, the MM-Fit subject id of every rep."""
    from formcoach.pose.skeletons import H36M17

    reps: list[RepMetrics] = []
    subjects: list[str] = []
    rows = []
    for w in workouts or mmfit.list_workouts(raw_root):
        try:
            _frames, xyz, t = mmfit.load_pose3d(raw_root, w)
        except FileNotFoundError:
            continue
        sets = mmfit.load_sets(raw_root, w)
        for s in sets.itertuples(index=False):
            if s.exercise not in PRIMARY:
                continue
            m = (t >= s.t_start) & (t <= s.t_end)
            if m.sum() < 30:
                continue
            found = _reps_for_set(xyz[m], t[m], H36M17, s.exercise, engine)
            rows.append(
                {
                    "workout": w,
                    "subject": s.subject,
                    "set_id": s.set_id,
                    "exercise": s.exercise,
                    "reps_true": int(s.reps),
                    "reps_pose": len(found),
                }
            )
            reps.extend(found)
            subjects.extend([str(s.subject)] * len(found))
    return reps, pd.DataFrame(rows), subjects


def metric_percentiles(reps: list[RepMetrics]) -> dict[tuple[str, str], tuple[float, float, float]]:
    """``{(exercise, metric): (5th, 50th, 95th percentile)}`` over ``reps``, for every metric
    in :data:`METRIC_KEYS` that has at least one finite value for that exercise."""
    by_ex: dict[str, list[RepMetrics]] = {}
    for r in reps:
        by_ex.setdefault(r.exercise, []).append(r)
    pct: dict[tuple[str, str], tuple[float, float, float]] = {}
    for ex, g in by_ex.items():
        for k in METRIC_KEYS:
            v = np.array([r.metrics[k] for r in g], dtype=float)
            v = v[np.isfinite(v)]
            if len(v) == 0:
                continue
            p5, p50, p95 = np.percentile(v, [5, 50, 95])
            pct[(ex, k)] = (float(p5), float(p50), float(p95))
    return pct


def evaluate(
    raw_root: Path | None = None,
    out: Path | None = None,
    *,
    rules_path: Path | None = None,
    calibrate_out: Path | None = None,
    workouts: list[str] | None = None,
) -> dict:
    """Grade ``rules_path`` (default: the packaged rules.yaml) on MM-Fit 3-D pose and write the
    report to ``out`` (default :func:`default_out`, so one rules file's report never replaces
    another's). Returns rep counts, pass rates and perturbation detection rates."""
    raw_root = raw_root or mmfit.DEFAULT_ROOT
    out = out or default_out(rules_path)
    engine = RuleEngine.from_yaml(rules_path)
    reps, seg = collect_reps(raw_root, engine, workouts)
    result: dict = {"reps": {}, "pass_rate": {}, "perturbation": {}}
    by_ex: dict[str, list[RepMetrics]] = {}
    for r in reps:
        by_ex.setdefault(r.exercise, []).append(r)
    # rep segmentation agreement
    seg_rows = []
    for ex, g in seg.groupby("exercise"):
        err = g["reps_pose"] - g["reps_true"]
        seg_rows.append(
            {
                "exercise": ex,
                "sets": len(g),
                "reps_true": int(g["reps_true"].sum()),
                "reps_pose": int(g["reps_pose"].sum()),
                "mae": float(err.abs().mean()),
                "exact_pct": float((err == 0).mean() * 100),
            }
        )
        result["reps"][ex] = int(g["reps_pose"].sum())
    seg_table = pd.DataFrame(seg_rows)
    # pass rates
    pass_rows = []
    for ex in PRIMARY:
        g = by_ex.get(ex, [])
        for rule in engine.rules_for(ex):
            flagged = sum(
                any(f.code == rule.code for f in engine.evaluate(r, context=MMFIT_CONTEXT))
                for r in g
            )
            rate = 1 - flagged / len(g) if g else float("nan")
            result["pass_rate"][(ex, rule.code)] = rate
            thr = " or ".join(f"{c.metric} {c.op} {c.threshold:g}" for c in rule.when)
            pass_rows.append(
                {
                    "exercise": ex,
                    "rule": rule.code,
                    "reps": len(g),
                    "flagged": flagged,
                    "pass_rate": rate,
                    "condition": thr,
                }
            )
    pass_table = pd.DataFrame(pass_rows)
    # perturbations
    pert_rows = []
    for name, (ex, code) in PERTURBATIONS.items():
        g = by_ex.get(ex, [])
        hits = 0
        for r in g:
            a2, d2 = _perturb(name, r.angles, r.duration_s)
            m2 = metrics_from_angles(a2, d2)
            hits += any(
                f.code == code
                for f in engine.evaluate(
                    RepMetrics(ex, 0, 0, d2, d2, "pose", a2, m2), context=MMFIT_CONTEXT
                )
            )
        rate = hits / len(g) if g else float("nan")
        result["perturbation"][(ex, name, code)] = rate
        pert_rows.append(
            {
                "exercise": ex,
                "perturbation": name,
                "expected": code,
                "reps": len(g),
                "detected": hits,
                "detection_rate": rate,
            }
        )
    pert_table = pd.DataFrame(pert_rows)
    # metric distributions (for calibration)
    pct = metric_percentiles(reps)
    dist_rows = [
        {
            "exercise": ex,
            "metric": k,
            "n": int(np.isfinite([r.metrics[k] for r in by_ex[ex]]).sum()),
            "p5": pct[(ex, k)][0],
            "median": pct[(ex, k)][1],
            "p95": pct[(ex, k)][2],
        }
        for ex in by_ex
        for k in METRIC_KEYS
        if (ex, k) in pct
    ]
    dist_table = pd.DataFrame(dist_rows)
    fig = out.parent / "figures" / f"{out.stem}_metrics.png"
    _fig_metrics(by_ex, fig)
    rules_name = Path(rules_path).name if rules_path else PACKAGED_RULES
    command = "formcoach eval rules" + (
        f" --rules {report.repo_relative(rules_path)}" if rules_path else ""
    )
    extra = {
        "rules": str(rules_path or "src/formcoach/rules/rules.yaml"),
        "pose source": "mmfit-pose3d (Human3.6M 17 joints, lifted from video)",
        "reps": sum(len(g) for g in by_ex.values()),
        "sets": len(seg),
    }
    if _calibrated_on_mmfit(rules_path):
        extra["calibrated on"] = (
            "these MM-Fit reps (in-sample: pass rates near 0.95 follow from the 5th/95th "
            "percentile method; this is not a held-out result)"
        )
    parts = [
        report.header(
            f"Rules validation ({rules_name} on MM-Fit 3-D pose)",
            command,
            extra=extra,
        ),
        "## Rep segmentation (adaptive pose thresholds vs MM-Fit set counts)",
        "",
        report.md_table(seg_table, floatfmt=".2f"),
        "",
        "## Pass rate per rule (MM-Fit reps taken as correct form; low = fires on normal reps)",
        "",
        report.md_table(pass_table, floatfmt=".3f"),
        "",
        "## Perturbation detection (synthetic faults applied to the same reps)",
        "",
        report.md_table(pert_table, floatfmt=".3f"),
        "",
        "## Metric distributions on correct-form reps (5th / 50th / 95th percentile)",
        "",
        report.md_table(dist_table, floatfmt=".2f"),
        "",
        report.relative_figure(fig, out),
        "",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    if calibrate_out is not None:
        write_calibrated(engine, pct, calibrate_out)
    return result


def calibrated_doc(engine: RuleEngine, pct: dict) -> dict:
    """``engine``'s rules document with each threshold moved to the 5th/95th percentile in
    ``pct`` (:func:`metric_percentiles`): ``gt`` conditions take the 95th percentile, ``lt``
    conditions the 5th (docs/02 §7 procedure). A condition whose metric is not in ``pct``
    keeps its threshold."""
    doc = copy.deepcopy(engine.to_doc())
    for ex, spec in doc["exercises"].items():
        for rule in spec["rules"]:
            for cond in rule["when"]:
                key = (ex, cond["metric"])
                if key not in pct:
                    continue
                p5, _, p95 = pct[key]
                if cond["op"] in ("gt", "ge"):
                    cond["threshold"] = round(p95, 3)
                elif cond["op"] in ("lt", "le"):
                    cond["threshold"] = round(p5, 3)
    return doc


def write_calibrated(engine: RuleEngine, pct: dict, path: Path) -> Path:
    """rules.yaml copy with each threshold at the 5th/95th percentile of correct-form reps
    (:func:`calibrated_doc`)."""
    doc = calibrated_doc(engine, pct)
    doc["pose_source"] = "mmfit-pose3d"
    doc["calibrated_from"] = {
        "pose_source": "mmfit-pose3d",
        "method": "5th/95th percentile of MM-Fit reps",
        "command": "formcoach eval rules --calibrate-out",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return path


def _codes(engine: RuleEngine, rep: RepMetrics) -> set[str]:
    return {f.code for f in engine.evaluate(rep, context=MMFIT_CONTEXT)}


def _perturbed(name: str, rep: RepMetrics) -> RepMetrics:
    a2, d2 = _perturb(name, rep.angles, rep.duration_s)
    return RepMetrics(rep.exercise, 0, 0, d2, d2, "pose", a2, metrics_from_angles(a2, d2))


def evaluate_heldout(
    raw_root: Path | None = None,
    out: Path = DEFAULT_HELDOUT_OUT,
    *,
    rules_path: Path | None = None,
    folds: int = 5,
    workouts: list[str] | None = None,
    seed: int = report.SEED,
) -> dict:
    """Calibrate the rule thresholds on some MM-Fit subjects and judge them on the others.

    The subjects are dealt into ``folds`` groups (:func:`formcoach.eval.loso.subject_folds`,
    the groups of ``eval gating-heldout``). For each group the thresholds of ``rules_path``
    (default: the packaged ``rules.yaml``) are moved to the 5th/95th percentile of the *other*
    subjects' reps, and the group's own reps are judged with them: unmodified (a flagged rep
    is a false alarm, since MM-Fit reps are taken as correct form) and with each synthetic
    fault applied (a flagged rep is a detection). Counts are pooled over the groups, so every
    rep is judged exactly once by thresholds that never saw its subject. The same reps are
    also judged with the uncalibrated thresholds and with thresholds calibrated on all
    subjects (in-sample), for comparison.

    Writes ``out`` and returns ``{"rules": DataFrame, "faults": DataFrame, "folds": [...]}``.

    Raises:
        ValueError: fewer than two subjects have reps (nothing to hold out).
    """
    from formcoach.eval import loso

    raw_root = raw_root or mmfit.DEFAULT_ROOT
    design = RuleEngine.from_yaml(rules_path)
    reps, seg, subjects = collect_reps_by_subject(raw_root, design, workouts)
    names = sorted(set(subjects))
    if len(names) < 2:
        raise ValueError(f"held-out calibration needs at least two subjects, found {names}")
    subj = np.asarray(subjects)
    held_groups = loso.subject_folds(names, min(folds, len(names)), seed)
    insample = RuleEngine(calibrated_doc(design, metric_percentiles(reps)))

    # per rep: the codes each threshold set raises, unmodified and with each fault
    kinds = ("design", "insample", "heldout")
    plain: dict[str, list[set[str]]] = {k: [set()] * len(reps) for k in kinds}
    faulty: dict[str, dict[str, list[set[str] | None]]] = {
        k: {name: [None] * len(reps) for name in PERTURBATIONS} for k in kinds
    }
    fold_of = np.zeros(len(reps), dtype=int)
    thresholds: dict[tuple[str, str], list[float]] = {}
    fold_rows = []
    for k, held in enumerate(held_groups):
        test = np.isin(subj, held)
        fold_of[test] = k
        cal = RuleEngine(
            calibrated_doc(
                design, metric_percentiles([r for r, m in zip(reps, test, strict=True) if not m])
            )
        )
        for ex in PRIMARY:
            for rule in cal.rules_for(ex):
                thresholds.setdefault((ex, rule.code), []).append(rule.when[0].threshold)
        engines = {"design": design, "insample": insample, "heldout": cal}
        for i in np.flatnonzero(test):
            for kind, eng in engines.items():
                plain[kind][i] = _codes(eng, reps[i])
            for name, (ex, _code) in PERTURBATIONS.items():
                if reps[i].exercise != ex:
                    continue
                bad = _perturbed(name, reps[i])
                for kind, eng in engines.items():
                    faulty[kind][name][i] = _codes(eng, bad)
        fold_rows.append({"fold": k, "held_out": ", ".join(held), "reps": int(test.sum())})

    ex_of = np.asarray([r.exercise for r in reps])
    rule_rows = []
    for ex in PRIMARY:
        idx = np.flatnonzero(ex_of == ex)
        for rule in design.rules_for(ex):
            row = {"exercise": ex, "rule": rule.code, "reps": len(idx)}
            for kind in kinds:
                hit = np.array([rule.code in plain[kind][i] for i in idx], dtype=bool)
                row[f"pass_{kind}"] = float(1 - hit.mean()) if len(idx) else float("nan")
                if kind == "heldout" and len(idx):
                    per_fold = [
                        1 - hit[fold_of[idx] == k].mean()
                        for k in range(len(held_groups))
                        if (fold_of[idx] == k).any()
                    ]
                    row["pass_heldout_worst_fold"] = float(min(per_fold))
            thr = thresholds.get((ex, rule.code), [])
            first = rule.when[0]
            row["first_condition"] = f"{first.metric} {first.op} {first.threshold:g}"
            row["calibrated_min"] = float(min(thr)) if thr else float("nan")
            row["calibrated_max"] = float(max(thr)) if thr else float("nan")
            rule_rows.append(row)
    rules_table = pd.DataFrame(rule_rows)

    fault_rows = []
    for name, (ex, code) in PERTURBATIONS.items():
        idx = np.flatnonzero(ex_of == ex)
        row = {"exercise": ex, "fault": name, "rule": code, "reps": len(idx)}
        for kind in kinds:
            det = np.array([code in (faulty[kind][name][i] or set()) for i in idx], dtype=bool)
            row[f"detect_{kind}"] = float(det.mean()) if len(idx) else float("nan")
        match = rules_table[(rules_table["exercise"] == ex) & (rules_table["rule"] == code)]
        for kind in kinds:
            row[f"pass_{kind}"] = float(match[f"pass_{kind}"].iloc[0]) if len(match) else np.nan
            row[f"works_{kind}"] = bool(
                row[f"pass_{kind}"] >= WORKS_PASS and row[f"detect_{kind}"] >= WORKS_DETECT
            )
        fault_rows.append(row)
    faults_table = pd.DataFrame(fault_rows)
    cols = ["exercise", "fault", "rule", "reps"]
    for kind in kinds:
        cols += [f"pass_{kind}", f"detect_{kind}", f"works_{kind}"]
    faults_table = faults_table[cols]

    works = {kind: int(faults_table[f"works_{kind}"].sum()) for kind in kinds}
    parts = [
        report.header(
            "Form rules: thresholds calibrated on some subjects, judged on the others",
            "formcoach eval rules-heldout",
            seed=seed,
            extra={
                "rules": report.repo_relative(rules_path) if rules_path else "packaged rules.yaml",
                "pose source": "mmfit-pose3d (Human3.6M 17 joints, lifted from video)",
                "reps": f"{len(reps)} from {len(seg)} sets, {len(names)} subjects",
                "folds": "; ".join(f"{r['held_out']} ({r['reps']} reps)" for r in fold_rows),
                "calibration": "each threshold at the 5th (`lt`) or 95th (`gt`) percentile of "
                "the calibration subjects' reps",
                "what a pass means": "MM-Fit has no form labels. Its reps are *taken* as "
                "correct form, so a flagged unmodified rep counts as a false alarm; some of "
                "those reps may really be poor form",
                "what a detection means": "the fault is synthetic (the rep's angle series is "
                "altered), so a detection shows the rule responds to that change, not that "
                "it catches faults as people actually make them",
                "works": f"pass >= {WORKS_PASS:.2f} on unmodified reps and detection >= "
                f"{WORKS_DETECT:.2f} with the fault: {works['design']} of {len(faults_table)} "
                f"with design thresholds, {works['heldout']} of {len(faults_table)} "
                f"calibrated and held out ({works['insample']} in-sample)",
            },
        ),
        "## Synthetic faults: false alarms and detection per rule",
        "",
        "`design`: the thresholds as written. `insample`: calibrated on all subjects and "
        "judged on the same reps. `heldout`: calibrated without the judged subject.",
        "",
        report.md_table(faults_table, floatfmt=".3f"),
        "",
        "## Every rule: share of unmodified reps not flagged",
        "",
        "`calibrated_min`/`calibrated_max`: the range of the rule's first threshold over the "
        "folds (a wide range means the threshold depends on who was calibrated on).",
        "",
        report.md_table(rules_table, floatfmt=".3f"),
        "",
    ]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    return {"rules": rules_table, "faults": faults_table, "folds": fold_rows, "works": works}


def _fig_metrics(by_ex: dict[str, list[RepMetrics]], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    panels = [
        ("curl", "elbow_min"),
        ("press", "elbow_max"),
        ("raise", "abd_peak"),
        ("squat", "knee_min"),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(11, 2.8))
    for ax, (ex, k) in zip(axes, panels, strict=True):
        v = np.array([r.metrics[k] for r in by_ex.get(ex, [])], dtype=float)
        v = v[np.isfinite(v)]
        if len(v) > 1 and np.ptp(v) > 1e-6:
            ax.hist(v, bins=min(20, len(v)), color="tab:blue")
        ax.set_title(f"{ex}: {k} (n={len(v)})", fontsize=8)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
