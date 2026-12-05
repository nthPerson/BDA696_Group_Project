"""eval latency and eval transfer on Bench takes recorded with the synthetic scene and watch."""

from __future__ import annotations

import json

import numpy as np
import pytest
from typer.testing import CliRunner

from formcoach.app import gate as gate_mod
from formcoach.cli import app
from formcoach.eval import team
from tests.test_replay_recorded import record_take


def _set_latency(take_dir, values) -> None:
    path = take_dir / "meta.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    meta["latency"] = [{"arm": "l", "rep_id": i, "latency_ms": v} for i, v in enumerate(values)]
    path.write_text(json.dumps(meta), encoding="utf-8")


@pytest.fixture(scope="module")
def takes(tmp_path_factory):
    """A team root with one curl take (curling 2-34 s of 40 s) and one idle take."""
    root = tmp_path_factory.mktemp("team")
    curl = record_take(root, true_reps=10)
    from datetime import datetime

    idle = record_take(
        root, exercise="idle", seconds=20.0, scene_schedule=lambda t: False,
        watch_schedule=lambda t: False, now=datetime(2026, 11, 18, 16, 0, 0),
    )  # fmt: skip
    return root, curl.dir, idle.dir


# ---- latency ----------------------------------------------------------------------------------
def test_latency_reports_each_take_and_the_pooled_distribution(takes, tmp_path):
    root, curl, idle = takes
    _set_latency(curl, [100.0, 200.0, 300.0, 700.0])
    out = tmp_path / "latency.md"
    table = team.latency(root, out).set_index("take")
    row = table.loc[f"S1/{curl.name}"]
    assert row["cues"] == 4 and row["median_ms"] == 250.0 and row["max_ms"] == 700.0
    assert row["under_target_pct"] == 75.0 and row["gate"] == "device"
    assert table.loc[f"S1/{idle.name}", "cues"] == 0
    assert np.isnan(table.loc[f"S1/{idle.name}", "median_ms"])
    assert table.loc["all", "cues"] == 4 and table.index[-1] == "all"
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Feedback latency") and "500 ms" in text and curl.name in text
    import platform

    assert "recorded on" in text  # the operating system, never the host name
    assert platform.node() not in text or platform.node() in platform.platform()


def test_latency_without_takes_points_at_the_recording_guide(tmp_path):
    with pytest.raises(FileNotFoundError, match="pilot-recording"):
        team.latency(tmp_path, tmp_path / "latency.md")
    res = CliRunner().invoke(app, ["eval", "latency", "--root", str(tmp_path)])
    assert res.exit_code == 1 and "pilot-recording" in res.output.replace("\n", "")


# ---- transfer: labels -------------------------------------------------------------------------
def test_reps_close_together_are_one_set():
    reps = [(10.0, 12.0), (12.5, 14.0), (16.9, 18.0), (30.0, 31.0), (5.0, 6.0)]
    assert team.active_intervals(reps) == [(5.0, 6.0), (10.0, 18.0), (30.0, 31.0)]
    assert team.active_intervals([]) == []


def test_samples_near_a_set_are_unlabelled():
    t = np.array([0.0, 6.9, 7.0, 9.9, 10.0, 15.0, 20.0, 20.1, 23.0, 23.1])
    lab = team.sample_labels(t, [(10.0, 20.0)])
    assert lab.tolist() == [0, 0, -1, -1, 1, 1, 1, -1, -1, 0]


def test_window_labels_need_mostly_active_or_entirely_idle_samples():
    lab = np.array([0] * 10 + [-1] * 2 + [1] * 10, dtype=np.int8)
    w = team.window_labels(lab, window=10)
    assert (w[:9] == -1).all()  # no full window yet
    assert w[9] == 0 and w[10] == -1  # all idle, then one unlabelled sample in the window
    assert w[19] == 1 and w[18] == -1  # 8 of 10 active, then 7 of 10
    assert w[21] == 1
    assert (team.window_labels(lab[:5], window=10) == -1).all()


def test_gate_trace_records_decisions_and_the_delayed_state():
    still = np.tile(np.array([0, 0, 9.81, 0, 0, 0], np.float32), (300, 1))
    rng = np.random.default_rng(0)
    moving = still + rng.normal(0, 5.0, still.shape).astype(np.float32)
    x = np.concatenate([still, moving])
    g = gate_mod.make_gate("energy")
    raw, state = team.gate_trace(g, x)
    decided = np.flatnonzero(raw >= 0)
    assert decided[0] == 99 and (np.diff(decided) == 25).all()  # every 25 samples from the 100th
    assert raw[decided[decided < 300]].sum() == 0 and raw[decided[decided >= 400]].all()
    assert not state[:300].any() and state[-1]
    first_open = int(np.flatnonzero(state)[0])
    first_active = int(decided[raw[decided] == 1][0])
    assert first_open == first_active + 25  # opens on the second active window in a row
    assert "decide" not in vars(g)  # the gate is left as it was
    g.reset()
    assert not g.state and len(g.buf) == 0


# ---- transfer: the report ---------------------------------------------------------------------
def test_transfer_scores_the_gates_against_camera_labels(takes, tmp_path, monkeypatch):
    root, _curl, _idle = takes
    real = gate_mod.make_gate

    def no_models(name, **kw):  # as on a machine without the forest and without TensorFlow
        if name == "laptop":
            raise FileNotFoundError("models/gate_rf.joblib not found: run `formcoach train gate`")
        if name == "cnn":
            raise ImportError("the CNN gate needs TensorFlow: `uv sync --extra train`")
        return real(name, **kw)

    monkeypatch.setattr(gate_mod, "make_gate", no_models)
    out = tmp_path / "transfer.md"
    res = team.transfer(root, out)
    assert res["windows"]["gate"].tolist() == ["energy"]
    assert res["states"]["gate"].tolist() == ["energy", "device"]
    assert res["agreement"] is None and len(res["notes"]) == 2
    win = res["windows"].set_index("gate").loc["energy"]
    assert win["n_active"] > 20 and win["n_idle"] > 20
    assert win["active_recall"] >= 0.95 and win["idle_false_open"] <= 0.05
    dev = res["states"].set_index("gate").loc["device"]
    assert dev["active_recall"] >= 0.9  # the fake watch's gate bit follows its motion
    text = out.read_text(encoding="utf-8")
    assert "from the camera, not by hand" in text and "`rf` skipped" in text
    assert "## Window decisions" in text and "## Gate state per sample" in text


def test_transfer_with_the_deployed_cnn_reports_agreement_with_the_watch(takes, tmp_path):
    pytest.importorskip("tensorflow")
    root, _curl, _idle = takes
    res = team.transfer(root, tmp_path / "transfer.md")
    assert "cnn" in res["windows"]["gate"].tolist()
    assert res["agreement"] is not None and 0.0 <= res["agreement"] <= 1.0


def test_transfer_without_takes_points_at_the_recording_guide(tmp_path):
    with pytest.raises(FileNotFoundError, match="pilot-recording"):
        team.transfer(tmp_path, tmp_path / "transfer.md")
    res = CliRunner().invoke(app, ["eval", "transfer", "--root", str(tmp_path)])
    assert res.exit_code == 1
