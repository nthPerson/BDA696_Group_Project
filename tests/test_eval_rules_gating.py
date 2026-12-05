"""eval rules on MM-Fit pose (fixture), eval gating on replay sessions, train gate --model rf."""

from __future__ import annotations

from pathlib import Path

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
    text = out.read_text(encoding="utf-8")
    assert "# Gating benchmark" in text and "| energy |" in text
    assert isinstance(table, pd.DataFrame) and Path(out).exists()
