"""MM-Fit exercise-block sessions and the held-out gating benchmark (eval gating-heldout)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from formcoach.app import gate as gate_mod
from formcoach.data import convert
from formcoach.data import sessions as sessions_mod
from formcoach.data.fixtures import FIXTURE_ROOT
from formcoach.eval import gating_heldout as gh
from formcoach.io.source import SISample

MMFIT_FIXTURE = FIXTURE_ROOT / "mmfit" / "mm-fit"
RECOFIT_FIXTURE = FIXTURE_ROOT / "recofit"


def _sets(rows):
    return pd.DataFrame(rows, columns=["exercise", "t_start", "t_end", "reps", "activity"])


# ---- exercise blocks --------------------------------------------------------------------------
def test_blocks_split_every_gap_at_its_midpoint_and_never_overlap():
    sets = _sets(
        [
            ("other", 0, 10, 10, "pushups"),
            ("curl", 20, 30, 10, "bicep_curls"),
            ("curl", 40, 50, 10, "bicep_curls"),
            ("squat", 60, 70, 10, "squats"),
            ("other", 80, 90, 10, "situps"),
        ]
    )
    blocks = sessions_mod.exercise_blocks(sets, t_min=-5.0, t_max=100.0)
    assert [(b["exercise"], b["index"], b["t0"], b["t1"]) for b in blocks] == [
        ("curl", 0, 15.0, 55.0),
        ("squat", 0, 55.0, 75.0),
    ]
    assert len(blocks[0]["sets"]) == 2 and len(blocks[1]["sets"]) == 1


def test_blocks_at_the_ends_of_a_workout_run_to_the_data_limits_and_repeats_are_numbered():
    sets = _sets(
        [
            ("curl", 10, 20, 10, "bicep_curls"),
            ("other", 30, 40, 10, "pushups"),
            ("curl", 50, 60, 9, "bicep_curls"),
        ]
    )
    blocks = sessions_mod.exercise_blocks(sets, t_min=2.0, t_max=70.0)
    assert [(b["index"], b["t0"], b["t1"]) for b in blocks] == [(0, 2.0, 25.0), (1, 45.0, 70.0)]


def test_build_sessions_writes_replay_layout_at_50_hz(tmp_path):
    out = sessions_mod.build_mmfit_sessions(MMFIT_FIXTURE, tmp_path)
    assert sorted(p.name for p in out) == ["w00_curl0_sw_l", "w00_squat0_sw_l"]
    assert sessions_mod.list_sessions(tmp_path) == sorted(out)
    curl = tmp_path / "w00_curl0_sw_l"
    meta = json.loads((curl / "meta.json").read_text(encoding="utf-8"))
    assert meta["exercise"] == "curl" and meta["expected_reps"] == 10 and len(meta["sets"]) == 1
    assert meta["imu_fs_hz"] == 50.0 and meta["device"] == "sw_l"
    imu = pd.read_parquet(curl / "imu.parquet")
    assert np.allclose(np.diff(imu["t"]), 0.02)  # the gate's 2 s window is 100 samples
    t0, t1 = meta["t_range"]
    assert imu["t"].iloc[0] >= t0 and imu["t"].iloc[-1] <= t1
    pose = pd.read_parquet(curl / "pose.parquet")
    assert pose["t"].between(t0, t1).all() and len(pose) > 100
    # the two blocks share the workout without overlapping
    squat = json.loads((tmp_path / "w00_squat0_sw_l" / "meta.json").read_text(encoding="utf-8"))
    assert squat["t_range"][0] == pytest.approx(t1)


def test_build_sessions_without_the_download_says_what_to_run(tmp_path):
    with pytest.raises(FileNotFoundError, match="make data"):
        sessions_mod.build_mmfit_sessions(tmp_path / "nothing", tmp_path / "out")


# ---- gates ------------------------------------------------------------------------------------
def _sample(t: float) -> SISample:
    return SISample(t, 0.0, 0.0, 9.81, 0.0, 0.0, 0.0, 0, 0)


def test_schedule_gate_is_open_exactly_inside_its_intervals():
    g = gate_mod.make_gate("labels", intervals=[(10.0, 12.0), (2.0, 3.0)])
    assert g.name == "labels"
    states = [g.update(_sample(t)) for t in (1.9, 2.0, 3.0, 3.1, 9.99, 10.0, 12.0, 12.01)]
    assert states == [False, True, True, False, False, True, True, False]


def test_cnn_gate_quantises_like_the_firmware():
    g = gate_mod.CnnGate.__new__(gate_mod.CnnGate)  # no model file or TensorFlow needed
    g.mean = np.zeros(6, np.float32)
    g.std = np.ones(6, np.float32)
    g._in = {"dtype": np.int8, "quantization": (0.5, -3)}
    x = np.zeros((2, 6), np.float32)
    x[0, :4] = [0.25, -0.25, 0.75, 1000.0]  # 0.5, -0.5, 1.5 and far out of range, in steps
    x[1, 0] = -1000.0
    q = g.quantise(x)
    assert q.dtype == np.int8 and q.shape == (1, 2, 6)
    # lroundf rounds halves away from zero (numpy's round would give 0, 0, 2)
    assert q[0, 0, :4].tolist() == [1 - 3, -1 - 3, 2 - 3, 127]
    assert q[0, 1, 0] == -128 and q[0, 1, 1] == -3


def test_cnn_gate_without_a_model_says_how_to_get_one(tmp_path):
    with pytest.raises(FileNotFoundError, match="train gate --model cnn"):
        gate_mod.make_gate("cnn", model_path=tmp_path / "missing.tflite")


def test_cnn_gate_agrees_with_the_export_predictions_of_the_deployed_model():
    pytest.importorskip("tensorflow")
    from formcoach.models import export
    from formcoach.models.cnn import Preprocess

    g = gate_mod.make_gate("cnn")
    pre = Preprocess.load(gate_mod.DEFAULT_CNN_MODEL.with_name("preprocess.json"))
    rng = np.random.default_rng(0)
    still = np.tile(np.array([0, 0, 9.81, 0, 0, 0], np.float32), (100, 1))
    moving = still + rng.normal(0, [4, 4, 4, 2, 2, 2], (20, 100, 6)).astype(np.float32)
    X = np.concatenate([still[None], moving])
    want = export.tflite_predict(gate_mod.DEFAULT_CNN_MODEL, pre.apply(X)) != g.idle
    got = np.array([g.decide(x) for x in X])
    assert (got == want).all()
    assert not got[0]  # a wrist at rest is idle


# ---- comparing runs ---------------------------------------------------------------------------
def test_match_reps_pairs_each_rep_once_by_overlap():
    ref = [(0.0, 2.0), (2.0, 4.0), (4.0, 6.0)]
    got = [(1.2, 2.1), (2.1, 4.0), (10.0, 12.0)]  # a late first rep, a full one, a stray one
    assert gh.match_reps(ref, got) == [(0, 0), (1, 1)]
    assert gh.match_reps(ref, [(1.9, 2.9)]) == [(1, 0)]  # 0.1 s of rep 0, 0.9 s of rep 1
    assert gh.match_reps(ref, []) == []


def _run(reps, t_open: float | None, fps: float = 10.0, dur: float = 30.0) -> dict:
    t = np.arange(0.0, dur, 1.0 / fps)
    return {
        "reps": reps,
        "frame_t": t,
        "processed": np.ones(len(t), bool) if t_open is None else t >= t_open,
    }


def test_session_metrics_counts_missed_first_reps_extras_and_feedback():
    sets = [
        {"t_start": 5.0, "t_end": 11.0, "reps": 3},
        {"t_start": 20.0, "t_end": 26.0, "reps": 3},
    ]
    ref = _run(
        [
            (1.0, 2.0, ()),  # outside every set
            (5.0, 7.0, ()),
            (7.0, 9.0, ("SWING",)),
            (9.0, 11.0, ()),
            (20.0, 22.0, ()),
            (22.0, 24.0, ()),
            (24.0, 26.0, ()),
        ],
        None,
    )
    gated = _run(
        [
            (7.0, 9.0, ()),  # first rep of set 0 lost; this one is judged differently
            (9.0, 11.0, ()),
            (20.0, 22.0, ()),
            (22.0, 24.0, ()),
            (24.0, 26.0, ()),
            (25.4, 25.9, ()),  # a short extra rep inside set 1
        ],
        7.0,
    )
    m = gh.session_metrics(gated, ref, sets)
    assert (m["ref_reps"], m["matched"], m["missed"], m["missed_first"]) == (6, 5, 1, 1)
    assert m["extra"] == 1 and m["same_feedback"] == 4
    assert m["reps_outside"] == 0 and m["reps_in_sets"] == 6
    assert m["count_abs_err"] == 1 + 1 and m["sets_exact"] == 0  # 2 of 3, then 4 of 3
    assert m["frames_total"] == 300 and m["frames_processed"] == 230
    assert m["frames_in_sets"] == 2 * 61 and m["frames_processed_in_sets"] == 41 + 61
    assert m["open_delays"] == pytest.approx([2.0, 0.0]) and m["sets_never_open"] == 0
    same = gh.session_metrics(ref, ref, sets)
    assert (same["missed"], same["extra"], same["same_feedback"]) == (0, 0, 6)
    assert same["reps_outside"] == 1 and same["count_abs_err"] == 0 and same["sets_exact"] == 2


def test_session_metrics_reports_a_set_the_gate_never_opened_for():
    sets = [{"t_start": 5.0, "t_end": 11.0, "reps": 3}]
    m = gh.session_metrics(_run([], 12.0), _run([(5.0, 7.0, ())], None), sets)
    assert m["sets_never_open"] == 1 and m["open_delays"] == [] and m["missed"] == 1


# ---- replay with a frame buffer ---------------------------------------------------------------
@pytest.fixture(scope="module")
def fixture_sessions(tmp_path_factory):
    root = tmp_path_factory.mktemp("sessions")
    sessions_mod.build_mmfit_sessions(MMFIT_FIXTURE, root)
    return root


def test_preroll_processes_the_frames_from_just_before_the_gate_opened(fixture_sessions):
    session = fixture_sessions / "w00_curl0_sw_l"
    meta = json.loads((session / "meta.json").read_text(encoding="utf-8"))
    s = meta["sets"][0]
    late = [(s["t_start"] + 3.0, s["t_end"])]  # a gate that reacts 3 s into the set
    plain = gh.replay(session, gate_mod.ScheduleGate(late), None)
    buffered = gh.replay(session, gate_mod.ScheduleGate(late), None, preroll_s=2.0)
    assert len(plain["frame_t"]) == len(buffered["frame_t"])  # every frame logged once
    assert (np.diff(buffered["frame_t"]) > 0).all()
    first_plain = plain["frame_t"][plain["processed"]][0]
    first_buffered = buffered["frame_t"][buffered["processed"]][0]
    assert first_plain == pytest.approx(s["t_start"] + 3.0, abs=0.05)
    assert first_buffered == pytest.approx(first_plain - 2.0, abs=0.05)
    extra = buffered["processed"].sum() - plain["processed"].sum()
    assert 55 <= extra <= 62  # 2 s at 30 fps
    assert len(buffered["reps"]) >= len(plain["reps"])


def test_replay_without_preroll_is_the_demo_pipeline(fixture_sessions):
    from formcoach.app import pipeline

    session = fixture_sessions / "w00_curl0_sw_l"
    meta = json.loads((session / "meta.json").read_text(encoding="utf-8"))
    sets = [(s["t_start"], s["t_end"]) for s in meta["sets"]]
    run = gh.replay(session, gate_mod.ScheduleGate(sets), None)
    res = pipeline.run_replay(
        session, gate="labels", gate_kwargs={"intervals": sets}, as_recorded=False
    )
    assert len(run["reps"]) == len(res.reps) > 0
    assert int(run["processed"].sum()) == res.frames_processed < res.frames_total
    assert len(run["frame_t"]) == res.frames_total


def test_a_sweep_sharing_window_decisions_gives_what_fresh_gates_give(fixture_sessions):
    session = fixture_sessions / "w00_curl0_sw_l"
    meta = json.loads((session / "meta.json").read_text(encoding="utf-8"))
    imu = pd.read_parquet(session / "imu.parquet")
    amag = np.linalg.norm(imu[["ax", "ay", "az"]].to_numpy(), axis=1)
    var = [amag[i - 100 : i].var() for i in range(100, len(amag), 25)]
    thr = float(np.median(var))  # half the windows active, so the gate opens and closes
    points = [(2, 12, 0.0), (1, 12, 2.0), (2, 4, 0.0), (1, 4, 2.0)]
    specs = [
        {
            "name": "energy", "kind": "energy", "preroll_s": pre,
            "kwargs": {"threshold": thr, "on_windows": on, "off_windows": off},
        }
        for on, off, pre in points
    ]  # fmt: skip
    rows = {
        (r["on_windows"], r["off_windows"], r["preroll_s"]): r
        for r in gh.run_session((str(session), specs, None))
        if r["gate"] == "energy"
    }
    assert len({r["frames_processed"] for r in rows.values()}) > 1  # the points differ
    ref = gh.replay(session, gate_mod.make_gate("always_on"), gh.RuleEngine.from_yaml(None))
    for on, off, pre in points:
        fresh = gate_mod.make_gate("energy", threshold=thr, on_windows=on, off_windows=off)
        run = gh.replay(session, fresh, gh.RuleEngine.from_yaml(None), pre)
        want = gh.session_metrics(run, ref, meta["sets"])
        got = rows[(on, off, pre)]
        assert 0 < want["frames_processed"] < want["frames_total"]
        for k in ("frames_processed", "matched", "missed", "extra", "same_feedback"):
            assert got[k] == want[k], (on, off, pre, k)


def _row(subject, on, pre, matched, processed, gate="cnn_int8"):
    """One session's counts: 100 always-on reps, 1000 frames, ``matched`` reps kept."""
    return {
        "session": f"{subject}_{on}_{pre}", "subject": subject, "exercise": "curl", "gate": gate,
        "on_windows": on, "off_windows": 12, "preroll_s": pre, "default": (on, pre) == (2, 0.0),
        "seconds": 100.0, "frames_total": 1000, "frames_processed": processed,
        "frames_in_sets": 300, "frames_processed_in_sets": min(processed, 300),
        "reps_label": 100, "reps_in_sets": matched, "reps_outside": 0, "ref_reps": 100,
        "matched": matched, "missed": 100 - matched, "missed_first": 0, "extra": 0,
        "same_feedback": matched, "sets": 10, "count_abs_err": 100 - matched,
        "sets_exact": 0, "sets_never_open": 0, "open_delays": [],
    }  # fmt: skip


def test_the_operating_point_is_chosen_on_the_other_subjects():
    # the cheap setting keeps 99 % of the reps for subject B but only 90 % for subject A;
    # the frame buffer keeps 99 % for both at more frames
    rows = pd.DataFrame(
        [
            _row("A", 2, 0.0, matched=90, processed=400),
            _row("A", 2, 4.0, matched=99, processed=600),
            _row("B", 2, 0.0, matched=99, processed=400),
            _row("B", 2, 4.0, matched=99, processed=600),
            _row("A", 0, 0.0, matched=100, processed=1000, gate="always_on"),
            _row("B", 0, 0.0, matched=100, processed=1000, gate="always_on"),
        ]
    )
    pooled, choices, by_ex = gh.select_points(rows, [["A"], ["B"]], min_recall=98.0)
    assert by_ex[["exercise", "gate"]].to_numpy().tolist() == [["curl", "cnn_int8"]]
    assert pooled["gate"].tolist() == ["cnn_int8"]  # always-on has one setting: nothing to choose
    by_fold = choices.set_index("held_out")
    # A is scored at what B's sessions chose (cheap), B at what A's sessions chose (buffer)
    assert by_fold.loc["A", "preroll_s"] == 0.0 and by_fold.loc["B", "preroll_s"] == 4.0
    assert by_fold["reached_target"].all() and by_fold.loc["A", "hold_s"] == 6.0
    row = pooled.iloc[0]
    assert row["ref_reps"] == 200 and row["missed"] == 11  # 10 for A, 1 for B
    assert row["frames_pct"] == 50.0  # (400 + 600) of 2000
    # the best-looking setting on all subjects would have reported 1 % missed
    assert gh.operating_points(rows).query("preroll_s == 4.0")["missed"].iloc[0] == 2


def test_a_setting_just_under_the_target_has_not_reached_it():
    # 9796 of 10000 reps is 97.96 %: it rounds to 98.0 but is under a 98 % target
    def row(sub, pre, matched, processed):
        r = _row(sub, 2, pre, matched=0, processed=processed)
        return {**r, "ref_reps": 10000, "matched": matched, "missed": 10000 - matched}

    rows = pd.DataFrame(
        [
            row(sub, pre, m, f)
            for sub in ("A", "B")
            for pre, m, f in ((2.0, 9796, 500), (4.0, 9900, 600))
        ]
    )
    _, choices, _ = gh.select_points(rows, [["A"], ["B"]], min_recall=98.0)
    assert (choices["preroll_s"] == 4.0).all() and choices["reached_target"].all()
    sens = gh.selection_sensitivity(rows, [["A"], ["B"]], targets=(97.0, 98.0))
    assert sens["target_pct"].tolist() == [97.0, 98.0]
    assert sens["frames_pct"].tolist() == [50.0, 60.0]  # a lower target accepts fewer frames
    assert sens["folds_reaching_target"].tolist() == [2, 2]
    assert gh._with_subjects(sens).columns[1] == "subjects"
    assert gh._with_subjects(sens)["subjects"].tolist() == ["held out", "held out"]


def test_without_a_setting_that_reaches_the_target_the_highest_recall_is_chosen():
    rows = pd.DataFrame(
        [
            _row(sub, on, 0.0, matched=m, processed=f)
            for sub in ("A", "B")
            for on, m, f in ((2, 80, 300), (1, 90, 500))
        ]
    )
    pooled, choices, _ = gh.select_points(rows, [["A"], ["B"]], min_recall=98.0)
    assert not choices["reached_target"].any() and (choices["on_windows"] == 1).all()
    assert pooled.iloc[0]["rep_recall_pct"] == 90.0
    empty, none, neither = gh.select_points(rows, [["A", "B"]])  # nobody left to choose on
    assert empty.empty and none.empty and neither.empty


# ---- the whole evaluation ---------------------------------------------------------------------
def test_fold_specs_list_every_operating_point_once(tmp_path):
    specs = gh._fold_specs(tmp_path, ("rf", "cnn_int8"), True, gh.DEFAULT_SWEEP)
    keys = [
        (
            s["name"],
            s.get("kwargs", {}).get("on_windows"),
            s.get("kwargs", {}).get("off_windows"),
            s.get("preroll_s", 0.0),
        )
        for s in specs
    ]
    assert len(keys) == len(set(keys))
    defaults = [s["name"] for s in specs if s["default"]]
    assert defaults == ["labels", "energy", "rf", "cnn_int8", "cnn_deployed"]
    n = 2 * 2 * 3  # on x off x preroll
    assert sum(s["name"] == "cnn_int8" for s in specs) == n
    assert sum(s["name"] == "labels" for s in specs) == 3
    assert gh._fold_specs(tmp_path, (), False)[1:] == [
        {"name": "energy", "kind": "energy", "kwargs": {}, "default": True}
    ]


def test_subject_folds_hold_every_subject_out_exactly_once():
    subjects = [f"P{i}" for i in range(10)]
    folds = gh.subject_folds(subjects, 5)
    assert len(folds) == 5 and sorted(s for f in folds for s in f) == subjects
    assert folds == gh.subject_folds(subjects, 5)  # seeded


def test_evaluate_writes_the_report_on_the_fixture(tmp_path, fixture_sessions):
    from formcoach.signal import build

    processed = tmp_path / "processed"
    convert.convert_dataset("mmfit", MMFIT_FIXTURE, processed)
    convert.convert_dataset("recofit", RECOFIT_FIXTURE, processed)
    build.build_features(processed)
    out = tmp_path / "reports" / "gating_heldout.md"
    res = gh.evaluate(
        fixture_sessions,
        out,
        processed_root=processed,
        folds=1,  # the fixture's one MM-Fit subject is held out; training is RecoFit only
        learned=("rf",),
        deployed=False,
        sweep={"on_windows": (2,), "off_windows": (12,), "preroll_s": (0.0, 2.0)},
        models_dir=tmp_path / "models",
        log=lambda *_: None,
    )
    overall = res["overall"].set_index("gate")
    assert list(overall.index) == ["always_on", "labels", "energy", "rf"]
    assert overall.loc["always_on", "rep_recall_pct"] == 100.0
    assert overall.loc["always_on", "frames_pct"] > 99.0  # frames before the first sample
    assert overall.loc["labels", "frames_pct"] < 80.0
    assert overall.loc["labels", "rest_frames_pct"] == 0.0
    assert overall["sessions"].eq(2).all()
    # the held-out subject is not in the fold's training windows
    fold = res["folds"][0]
    assert fold["held"] == ["P2"] and fold["datasets"] == ["mmfit", "recofit"]
    w = pd.concat([build.load_windows(processed, ds, with_x=False) for ds in ("mmfit", "recofit")])
    assert fold["train_windows"] == int((w["subject"] != "P2").sum()) < len(w)
    assert (tmp_path / "models" / "fold0" / "gate_rf.joblib").exists()
    points = res["points"]
    assert set(points["preroll_s"]) == {0.0, 2.0}
    assert points[points["default"]]["gate"].tolist() == ["always_on", "labels", "energy", "rf"]
    text = out.read_text(encoding="utf-8")
    for section in ("## All sessions", "## Per exercise", "## Operating points", "## Window-level"):
        assert section in text, section
    assert "held-out" in text and "| rf |" in text
    csv = pd.read_csv(out.with_name("gating_heldout_sessions.csv"))
    assert len(csv) == len(res["sessions"]) and "open_delay_s_median" in csv.columns
    assert (out.parent / "figures" / "gating_heldout_tradeoff.png").exists()
    # the forest's decisions, computed once per fold in a batch, are the ones the forest gate
    # makes one window at a time, so the replay workers need no forest
    model = tmp_path / "models" / "fold0" / "gate_rf.joblib"
    session = fixture_sessions / "w00_curl0_sw_l"
    batch = gh.forest_decisions(model, [session])[str(session)]
    live = gate_mod.make_gate("laptop", model_path=model)
    seen: dict[int, bool] = {}
    decide = live.decide
    live.decide = lambda x: seen.setdefault(live._n, decide(x))
    for sample in gh.ReplaySource(session).iter_samples():
        live.update(sample)
    assert batch == seen and len(batch) > 20
    spec = {"name": "rf", "kind": "laptop", "kwargs": {"model_path": str(model)}}
    direct = gh.run_session((str(session), [spec], None))[-1]
    looked_up = gh.run_session((str(session), gh._with_decisions([spec], batch), None))[-1]
    assert direct == looked_up and looked_up["gate"] == "rf" and looked_up["on_windows"] == 2
    row = res["sessions"].query("session == 'w00_curl0_sw_l' and gate == 'rf' and preroll_s == 0")
    assert int(row["frames_processed"].iloc[0]) == direct["frames_processed"]
    # a second run reuses the saved fold
    stamp = (tmp_path / "models" / "fold0" / "gate_rf.joblib").stat().st_mtime_ns
    gh.evaluate(
        fixture_sessions, out, processed_root=processed, folds=1, learned=("rf",),
        deployed=False, models_dir=tmp_path / "models", log=lambda *_: None,
    )  # fmt: skip
    assert (tmp_path / "models" / "fold0" / "gate_rf.joblib").stat().st_mtime_ns == stamp
    # a fold whose model file is gone is trained again, not reused
    (tmp_path / "models" / "fold0" / "gate_rf.joblib").unlink()
    gh.evaluate(
        fixture_sessions, out, processed_root=processed, folds=1, learned=("rf",),
        deployed=False, models_dir=tmp_path / "models", log=lambda *_: None,
    )  # fmt: skip
    assert (tmp_path / "models" / "fold0" / "gate_rf.joblib").exists()


def test_evaluate_without_sessions_says_what_to_run(tmp_path):
    with pytest.raises(FileNotFoundError, match="make-sessions"):
        gh.evaluate(tmp_path / "none", tmp_path / "r.md", learned=(), deployed=False)


def test_cli_gating_heldout_without_sessions_exits_with_the_hint(tmp_path):
    from typer.testing import CliRunner

    from formcoach.cli import app

    res = CliRunner().invoke(
        app, ["eval", "gating-heldout", "--sessions-root", str(tmp_path), "--jobs", "1"]
    )
    assert res.exit_code == 2 and "make-sessions" in res.output
