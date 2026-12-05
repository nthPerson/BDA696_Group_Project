"""eval rules on MM-Fit pose (fixture), eval gating on replay sessions, train gate --model rf."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from formcoach.data import convert
from formcoach.data.fixtures import FIXTURE_ROOT
from formcoach.eval import gating, rules_eval
from formcoach.io.replay import FIXTURE_SESSION

MMFIT_FIXTURE = FIXTURE_ROOT / "mmfit" / "mm-fit"


def test_eval_rules_writes_pass_rates_and_perturbation_table(tmp_path):
    out = tmp_path / "reports" / "rules_validation.md"
    result = rules_eval.evaluate(MMFIT_FIXTURE, out)
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Rules validation")
    for section in (
        "## Rep segmentation",
        "## Pass rate per rule",
        "## Perturbation detection",
        "## Metric distributions",
    ):
        assert section in text, section
    assert "CURL_PARTIAL_ROM" in text and "SQUAT_SHALLOW" in text
    assert result["reps"]["curl"] >= 8 and result["reps"]["squat"] >= 6
    pert = result["perturbation"]
    assert pert[("curl", "speed_x2", "CURL_TOO_FAST")] >= 0.9
    assert pert[("squat", "squat_speed_x2", "SQUAT_TOO_FAST")] >= 0.9
    # +25° trunk lean only crosses the 45° design threshold when the base lean is > 20°:
    # the detection rate is a finding the report shows, not a pass condition
    assert 0.0 <= pert[("squat", "trunk_lean_25", "SQUAT_FORWARD_LEAN")] <= 1.0
    assert pert[("curl", "rom_x0.7", "CURL_PARTIAL_ROM")] >= 0.9
    assert (tmp_path / "reports" / "figures").exists()


def test_eval_rules_calibrate_writes_percentile_thresholds(tmp_path):
    out = tmp_path / "rules_validation.md"
    cal = tmp_path / "rules.calibrated.yaml"
    rules_eval.evaluate(MMFIT_FIXTURE, out, calibrate_out=cal)
    import yaml

    doc = yaml.safe_load(cal.read_text(encoding="utf-8"))
    assert doc["calibrated_from"]["pose_source"] == "mmfit-pose3d"
    curl = {r["code"]: r for r in doc["exercises"]["curl"]["rules"]}
    assert curl["CURL_PARTIAL_ROM"]["when"][0]["threshold"] != 75.0  # moved to the 95th percentile


def test_the_report_is_named_after_the_rules_file_it_grades(tmp_path):
    reports = tmp_path / "reports"
    assert rules_eval.default_out(None, reports) == reports / "rules_validation.md"
    packaged = rules_eval.default_out(Path("src/formcoach/rules/rules.yaml"), reports)
    assert packaged == reports / "rules_validation.md"
    calibrated = rules_eval.default_out(Path("rules/rules.mmfit-pose3d.yaml"), reports)
    assert calibrated == reports / "rules_validation_mmfit-pose3d.md"
    assert rules_eval.default_out(Path("my-cal.yml"), reports) == reports / (
        "rules_validation_my-cal.md"
    )


def test_grading_calibrated_rules_leaves_the_default_report_and_figure_alone(tmp_path):
    """The paper cites the default report (Table 7) and needs the calibrated one beside it."""
    reports = tmp_path / "reports"
    default = rules_eval.default_out(None, reports)
    cal = tmp_path / "rules.mmfit-pose3d.yaml"
    rules_eval.evaluate(MMFIT_FIXTURE, default, calibrate_out=cal)
    default_text = default.read_text(encoding="utf-8")
    default_fig = reports / "figures" / "rules_validation_metrics.png"
    default_fig_bytes = default_fig.read_bytes()

    graded = rules_eval.default_out(cal, reports)
    rules_eval.evaluate(MMFIT_FIXTURE, graded, rules_path=cal)

    assert graded != default
    assert default.read_text(encoding="utf-8") == default_text
    assert default_fig.read_bytes() == default_fig_bytes
    text = graded.read_text(encoding="utf-8")
    assert text.startswith("# Rules validation (rules.mmfit-pose3d.yaml on MM-Fit 3-D pose)")
    assert "rules_validation_mmfit-pose3d_metrics.png" in text
    assert (reports / "figures" / "rules_validation_mmfit-pose3d_metrics.png").exists()
    assert "--rules" in text.splitlines()[2]  # the provenance line names the rules it graded
    # thresholds tuned on these same reps: the report must not pass for a held-out result
    assert "in-sample" in text and "not a held-out result" in text
    assert "in-sample" not in default_text


def test_cli_eval_rules_writes_out_where_asked(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from formcoach.cli import app
    from formcoach.data import mmfit

    monkeypatch.setattr(mmfit, "DEFAULT_ROOT", MMFIT_FIXTURE)
    out = tmp_path / "elsewhere" / "rules_check.md"
    result = CliRunner().invoke(app, ["eval", "rules", "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert out.read_text(encoding="utf-8").startswith("# Rules validation")
    assert (out.parent / "figures" / "rules_check_metrics.png").exists()
    assert "rules_check.md" in result.output.replace("\n", "")


def test_train_gate_rf_writes_joblib_and_laptop_gate_loads_it(tmp_path):
    from formcoach.app.gate import LaptopGate
    from formcoach.models import train
    from formcoach.signal import build

    processed = tmp_path / "processed"
    convert.convert_dataset("mmfit", MMFIT_FIXTURE, processed)
    build.build_features(processed)
    path = train.train_rf_gate(processed, datasets=("mmfit",), out=tmp_path / "gate_rf.joblib")
    assert path.exists()
    g = LaptopGate(model_path=path)
    assert g.name == "laptop"


def test_eval_gating_compares_gates_on_replay_sessions(tmp_path):
    out = tmp_path / "reports" / "gating.md"
    table = gating.evaluate([FIXTURE_SESSION], gates=("always_on", "energy"), out=out)
    assert set(table["gate"]) == {"always_on", "energy"}
    on = table[table["gate"] == "always_on"].iloc[0]
    en = table[table["gate"] == "energy"].iloc[0]
    assert on["frames_processed_pct"] == 100.0 or on["frames_processed_pct"] > 99
    assert en["frames_processed_pct"] < on["frames_processed_pct"]
    assert en["reps_match"] and en["faults_match"]
    assert en["reps_same"] == on["reps"] == on["reps_same"] and en["feedback_same"] == on["reps"]
    assert en["reps_missed"] == 0 and en["reps_extra"] == 0
    text = out.read_text(encoding="utf-8")
    assert "# Gating benchmark" in text and "| energy |" in text
    assert isinstance(table, pd.DataFrame) and Path(out).exists()


def test_compare_reps_pairs_by_time_within_an_arm():
    ref = [(0.0, 2.0, (), "l"), (0.1, 2.1, ("A",), "r"), (3.0, 5.0, (), "l"), (6.0, 8.0, (), "l")]
    got = [(0.1, 2.1, ("A",), "r"), (3.2, 5.1, ("B",), "l"), (20.0, 22.0, (), "l")]
    assert gating.compare_reps(ref, got) == {
        "reps_same": 2, "reps_missed": 2, "reps_extra": 1, "feedback_same": 1,
    }  # fmt: skip
    assert gating.compare_reps([], []) == {
        "reps_same": 0, "reps_missed": 0, "reps_extra": 0, "feedback_same": 0,
    }  # fmt: skip


def _two_subject_mmfit(tmp_path) -> Path:
    """The MM-Fit fixture twice: workout w00 (subject P2) and a copy as w03 (subject P0)."""
    import shutil

    root = tmp_path / "mm-fit"
    shutil.copytree(MMFIT_FIXTURE / "w00", root / "w00")
    (root / "w03").mkdir()
    for f in (MMFIT_FIXTURE / "w00").iterdir():
        shutil.copy(f, root / "w03" / f.name.replace("w00", "w03"))
    return root


def test_eval_rules_heldout_judges_every_rep_with_thresholds_from_other_subjects(tmp_path):
    root = _two_subject_mmfit(tmp_path)
    out = tmp_path / "reports" / "rules_heldout.md"
    res = rules_eval.evaluate_heldout(root, out, folds=5)
    assert sorted(f["held_out"] for f in res["folds"]) == ["P0", "P2"]  # one subject per group
    faults = res["faults"].set_index("fault")
    rules = res["rules"].set_index("rule")
    n = sum(f["reps"] for f in res["folds"])
    assert rules.loc["CURL_PARTIAL_ROM", "reps"] + rules.loc["SQUAT_SHALLOW", "reps"] == n > 0
    # +25 deg of trunk lean does not reach the 45 deg design threshold on the fixture's
    # upright squats; a threshold calibrated on the other subject's squats catches it
    lean = faults.loc["trunk_lean_25"]
    assert lean["detect_design"] == 0.0 and not lean["works_design"]
    assert lean["detect_heldout"] == 1.0 and lean["pass_heldout"] == 1.0 and lean["works_heldout"]
    assert rules.loc["SQUAT_SHALLOW", "calibrated_max"] < 110.0  # moved off the design value
    assert rules.loc["SQUAT_SHALLOW", "first_condition"] == "knee_min gt 110"
    assert np.isnan(faults.loc["raise_partial", "detect_heldout"])  # no raises in the fixture
    for kind in ("design", "insample", "heldout"):
        assert {f"pass_{kind}", f"detect_{kind}", f"works_{kind}"} <= set(res["faults"].columns)
        assert res["works"][kind] == int(res["faults"][f"works_{kind}"].sum())
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Form rules: thresholds calibrated on some subjects")
    assert "taken* as correct form" in text and "synthetic" in text
    assert "## Synthetic faults" in text and "## Every rule" in text


def test_eval_rules_heldout_thresholds_never_see_the_judged_subject(tmp_path, monkeypatch):
    """Scale one subject's reps so its percentiles differ: the thresholds each subject is
    judged with must be the other subject's."""
    root = _two_subject_mmfit(tmp_path)
    seen: list[set[str]] = []
    real = rules_eval.metric_percentiles
    subjects_of: dict[int, str] = {}
    collect = rules_eval.collect_reps_by_subject

    def tagged_collect(*a, **k):
        reps, seg, subj = collect(*a, **k)
        subjects_of.update({id(r): s for r, s in zip(reps, subj, strict=True)})
        return reps, seg, subj

    def spy(reps):
        seen.append({subjects_of[id(r)] for r in reps})
        return real(reps)

    monkeypatch.setattr(rules_eval, "collect_reps_by_subject", tagged_collect)
    monkeypatch.setattr(rules_eval, "metric_percentiles", spy)
    res = rules_eval.evaluate_heldout(root, tmp_path / "r.md", folds=2)
    assert seen[0] == {"P0", "P2"}  # the in-sample comparison uses everyone
    calibrated_on = seen[1:]
    held = [set(f["held_out"].split(", ")) for f in res["folds"]]
    assert len(calibrated_on) == len(held) == 2
    for cal, h in zip(calibrated_on, held, strict=True):
        assert cal and not (cal & h)


def test_eval_rules_heldout_needs_two_subjects(tmp_path):
    import pytest

    with pytest.raises(ValueError, match="at least two subjects"):
        rules_eval.evaluate_heldout(MMFIT_FIXTURE, tmp_path / "r.md")


def test_collect_reps_keeps_its_two_value_form():
    from formcoach.rules.engine import RuleEngine

    engine = RuleEngine.from_yaml(None)
    reps, seg = rules_eval.collect_reps(MMFIT_FIXTURE, engine)
    reps3, seg3, subjects = rules_eval.collect_reps_by_subject(MMFIT_FIXTURE, engine)
    assert len(reps) == len(reps3) == len(subjects) > 0 and set(subjects) == {"P2"}
    assert seg.equals(seg3)


def test_eval_gating_frame_buffer_adds_frames_on_the_fixture(tmp_path):
    out = tmp_path / "gating.md"
    table = gating.evaluate(
        [FIXTURE_SESSION], gates=("always_on", "energy"), out=out, prerolls=(0.0, 2.0, 2.0)
    )
    assert list(table["gate"]) == ["always_on", "energy", "energy"]  # 2.0 once, always-on once
    assert list(table["preroll_s"]) == [0.0, 0.0, 2.0]
    plain, buffered = table.iloc[1], table.iloc[2]
    assert plain["frames_processed"] < buffered["frames_processed"] <= table.iloc[0]["frames_total"]
    extra = buffered["frames_processed"] - plain["frames_processed"]
    assert extra <= 2.0 * 30 * (1 + buffered["reps"])  # at most 2 s of frames per gate opening
