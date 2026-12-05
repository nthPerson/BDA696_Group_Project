"""The live session's frame buffer (``gate.preroll_s``, ADR-0046): frames from just before the
gate opened are processed too. Synthetic detectors and a fake board; no camera, no model."""

from __future__ import annotations

import numpy as np
import pytest

from formcoach.app import tuning
from formcoach.app.session import (
    PREROLL_KEY,
    PREROLL_MAX_BYTES,
    PREROLL_MAX_FRAMES,
    LiveSession,
)
from formcoach.pose.synthetic import FakeScene
from formcoach.rules.engine import WEBCAM_RULES, RuleEngine

from .session_fakes import BLANK, FakeBoard, must_not_be_called, synthetic_detect

FPS = 30.0
OPEN_AT = 8.0  # the wearable's gate opens this late; the synthetic person curls from 0 s
BUFFER = 4.0


class Late:
    """The second detector: ``synthetic_detect`` that notes every ``t_ms`` it is asked for."""

    def __init__(self):
        self.asked: list[int] = []

    def __call__(self, frame, t_ms):
        assert frame is not None  # a buffered frame keeps its picture until pose has run
        self.asked.append(t_ms)
        return synthetic_detect(frame, t_ms)


def make(*, preroll: float = 0.0, second: bool = True, **kw) -> tuple[LiveSession, FakeBoard, Late]:
    board = FakeBoard(gate=False)
    late = Late()
    s = LiveSession(
        exercise="curl", detect=synthetic_detect, rules=RuleEngine.from_yaml(WEBCAM_RULES),
        board=board, detect_preroll=late if second else None, **kw,
    )  # fmt: skip
    if preroll:
        s.set_param(PREROLL_KEY, preroll)
    return s, board, late


def run(s, board, *, seconds, start=0.0, opened=lambda t: t >= OPEN_AT, each=None) -> list:
    """Step ``s`` from ``start`` s for ``seconds`` at 30 frames/s with the board's gate following
    ``opened(t)``; ``each(snapshot)`` after every step. Returns the snapshots."""
    snaps = []
    first = round(start * FPS)
    for i in range(first, first + round(seconds * FPS)):
        board.gate = opened(i / FPS)
        snaps.append(s.step(i, i / FPS, BLANK))
        if each is not None:
            each(snaps[-1])
    return snaps


def frame_log(s: LiveSession) -> np.ndarray:
    """The session's frame log as rows ``(t, gate, processed)``."""
    return np.asarray(s.log.frames, dtype=float).reshape(-1, 3)


def test_the_buffer_is_a_tuning_parameter_and_off_by_default():
    setting = tuning.SETTINGS[PREROLL_KEY]
    assert (setting.min, setting.max, setting.step, setting.fallback) == (0.0, 6.0, 0.5, 0.0)
    s, _, _ = make()
    assert s.preroll_s == 0.0
    param = {p.key: p for p in s.overrides.params("curl")}[PREROLL_KEY]
    assert (param.group, param.unit, param.default) == ("buffer", "s", 0.0)

    seen = []
    s.subscribe(on_event=seen.append)
    s.set_param(PREROLL_KEY, 99.0)  # clamped to the slider's range
    assert s.preroll_s == 6.0 and s.overrides.values == {PREROLL_KEY: 6.0}
    assert seen[-1].kind == "params_changed" and seen[-1].payload["value"] == 6.0
    assert s.overrides.document()["gate"]["preroll_s"] == 6.0  # saved with a take's rules
    s.reset_params()
    assert s.preroll_s == 0.0 and s.overrides.values == {}

    # a session without rules has nothing to tune and no buffer
    plain = LiveSession(exercise="curl", detect=synthetic_detect)
    assert plain.preroll_s == 0.0
    with pytest.raises(RuntimeError):
        plain.set_param(PREROLL_KEY, 2.0)


def test_a_rules_file_can_switch_the_buffer_on(tmp_path):
    import yaml

    doc = yaml.safe_load(WEBCAM_RULES.read_text(encoding="utf-8"))
    doc.setdefault("gate", {})["preroll_s"] = 2.5
    path = tmp_path / "buffered.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    s = LiveSession(exercise="curl", detect=synthetic_detect, rules=RuleEngine.from_yaml(path))
    assert s.preroll_s == 2.5
    s.set_param(PREROLL_KEY, 0.0)
    assert s.preroll_s == 0.0
    s.reset_params()  # back to the file's value, not to "off"
    assert s.preroll_s == 2.5


def test_off_means_the_loop_is_as_it_was_and_the_second_detector_never_runs():
    s = LiveSession(
        exercise="curl", detect=synthetic_detect, rules=RuleEngine.from_yaml(WEBCAM_RULES),
        board=(board := FakeBoard(gate=False)), detect_preroll=must_not_be_called,
    )  # fmt: skip
    run(s, board, seconds=20.0)
    assert not s._held and not s._work
    res = s.finish()
    assert res.frames_processed == round((20.0 - OPEN_AT) * FPS)
    assert min(r.t_start for r in res.reps) >= OPEN_AT


def test_the_buffer_counts_the_reps_from_before_the_gate_opened():
    plain, board, _ = make()
    run(plain, board, seconds=30.0)
    base = plain.finish()

    s, board, late = make(preroll=BUFFER)
    per_step, backlog = [], []

    def each(_snap):
        per_step.append(len(late.asked) - sum(per_step))
        backlog.append(len(s._work))

    run(s, board, seconds=30.0, each=each)
    res = s.finish()

    # the 4 s before the gate opened were processed, by the second detector only
    extra = res.frames_processed - base.frames_processed
    assert BUFFER * FPS - 2 <= extra <= BUFFER * FPS + 2
    assert len(late.asked) == extra
    assert res.frames_total == base.frames_total == round(30.0 * FPS)
    assert res.summary["arms"]["l"]["reps"] > base.summary["arms"]["l"]["reps"]
    first = min(r.t_start for r in res.reps)
    assert OPEN_AT - BUFFER - 0.1 <= first < OPEN_AT <= min(r.t_start for r in base.reps)

    # never more than the budget per step, in time order, with rising timestamps
    assert max(per_step) == s.preroll_catchup == 2
    assert all(b > a for a, b in zip(late.asked, late.asked[1:], strict=False))
    assert late.asked[0] == pytest.approx((OPEN_AT - BUFFER) * 1000, abs=2000 / FPS)
    assert late.asked[-1] < OPEN_AT * 1000
    # the backlog is gone after (frames held / budget) steps and stays gone
    busy = [i for i, b in enumerate(backlog) if b]
    assert busy[0] == round(OPEN_AT * FPS) and len(busy) == pytest.approx(extra / 2, abs=2)
    assert not s._work and not s._held

    # one row per frame, in time order; processed exactly from "gate open minus the buffer" on
    log = frame_log(s)
    assert len(log) == res.frames_total and (np.diff(log[:, 0]) > 0).all()
    assert log[log[:, 2] > 0, 0].min() == pytest.approx(OPEN_AT - BUFFER, abs=2 / FPS)
    gates = [(e.kind, e.t) for e in res.events if e.kind in ("gate_open", "gate_close")]
    assert gates == [("gate_open", OPEN_AT)]  # the gate itself is not moved


def test_a_smaller_budget_takes_longer_but_counts_the_same():
    counts = []
    for budget in (1, 2, 8):
        s, board, late = make(preroll=BUFFER, preroll_catchup=budget)
        steps = []
        run(s, board, seconds=30.0, each=lambda _s, s=s, steps=steps: steps.append(bool(s._work)))
        res = s.finish()
        counts.append((res.summary["arms"], res.frames_processed, len(late.asked)))
        assert sum(steps) == pytest.approx(BUFFER * FPS / budget, abs=2)
    assert counts[0] == counts[1] == counts[2]


def test_without_a_second_detector_the_held_frames_are_logged_as_skipped():
    plain, board, _ = make()
    run(plain, board, seconds=30.0)
    base = plain.finish()

    s, board, _ = make(preroll=BUFFER, second=False)
    run(s, board, seconds=30.0)
    assert not s._work
    res = s.finish()
    assert res.summary["arms"] == base.summary["arms"]
    assert (res.frames_processed, res.frames_total) == (base.frames_processed, base.frames_total)
    log = frame_log(s)
    assert len(log) == res.frames_total and (np.diff(log[:, 0]) > 0).all()


def test_the_picture_stays_live_while_the_counters_catch_up():
    now = [100.0]
    s, board, _ = make(preroll=BUFFER, clock=lambda: now[0])
    snaps = []
    backlog = []

    def each(snap):
        snaps.append(snap)
        backlog.append(len(s._work))
        now[0] += 1 / FPS

    run(s, board, seconds=14.0, each=each)
    opening = round(OPEN_AT * FPS)
    first = snaps[opening]
    assert first.gate and first.pose_ran and backlog[opening] > 100
    # this frame's landmarks and angles are shown although the pipeline is seconds behind
    assert first.image_landmarks is not None and first.angles
    assert first.totals["l"]["reps"] == 0
    behind = [sn for sn, b in zip(snaps, backlog, strict=True) if b]
    assert all(sn.image_landmarks is not None and sn.angles for sn in behind)
    # reps found in the backlog are published on the step that worked them off
    early = [(sn, r) for sn in behind for r in sn.completed]
    assert early and all(r.t_end < sn.t for sn, r in early)
    assert all(r.t_end < OPEN_AT for _, r in early)

    # the cue delay of such a rep counts from the arrival of the frame that completed it
    _, rep = early[0]
    seen = []
    s.subscribe(on_event=seen.append)
    s.note_cue_shown(rep.arm, rep.rep_id, now[0])
    cue = next(e for e in seen if e.kind == "cue_shown")
    waited_ms = (now[0] - (100.0 + rep.t_end)) * 1000
    assert cue.payload["latency_ms"] == pytest.approx(waited_ms, abs=1000 / FPS + 1)
    assert cue.payload["latency_ms"] > (OPEN_AT - rep.t_end) * 1000


def test_a_gate_that_closes_during_the_catch_up_keeps_everything_in_order():
    s, board, late = make(preroll=BUFFER)
    run(s, board, seconds=20.0, opened=lambda t: OPEN_AT <= t < OPEN_AT + 0.5)
    res = s.finish()
    gates = [(e.kind, e.t) for e in res.events if e.kind in ("gate_open", "gate_close")]
    assert gates == [("gate_open", OPEN_AT), ("gate_close", pytest.approx(OPEN_AT + 0.5))]
    log = frame_log(s)
    assert len(log) == res.frames_total == round(20.0 * FPS)
    assert (np.diff(log[:, 0]) > 0).all()
    processed = log[log[:, 2] > 0, 0]
    assert processed.min() == pytest.approx(OPEN_AT - BUFFER, abs=2 / FPS)
    assert processed.max() == pytest.approx(OPEN_AT + 0.5 - 1 / FPS, abs=1e-6)
    assert len(processed) == pytest.approx((BUFFER + 0.5) * FPS, abs=2)
    # as in a replay with a buffer, a frame the pipeline processed is logged with the gate open
    assert (log[:, 1] == log[:, 2]).all()
    assert len(late.asked) == pytest.approx(BUFFER * FPS, abs=2)


def test_switching_the_buffer_off_logs_what_it_held_as_skipped():
    s, board, late = make(preroll=BUFFER)
    run(s, board, seconds=3.0)
    assert len(s._held) == round(3.0 * FPS)
    s.set_param(PREROLL_KEY, 0.0)
    assert not s._held
    run(s, board, seconds=17.0, start=3.0)
    res = s.finish()
    assert late.asked == []
    assert res.frames_processed == round((20.0 - OPEN_AT) * FPS)
    log = frame_log(s)
    assert len(log) == res.frames_total == round(20.0 * FPS) and (np.diff(log[:, 0]) > 0).all()


def test_a_shorter_buffer_lets_go_of_the_frames_it_no_longer_covers():
    s, board, late = make(preroll=BUFFER)
    run(s, board, seconds=6.0)
    s.set_param(PREROLL_KEY, 1.0)
    run(s, board, seconds=14.0, start=6.0)
    res = s.finish()
    assert len(late.asked) == pytest.approx(1.0 * FPS, abs=2)
    assert late.asked[0] == pytest.approx((OPEN_AT - 1.0) * 1000, abs=2000 / FPS)
    log = frame_log(s)
    assert len(log) == res.frames_total and (np.diff(log[:, 0]) > 0).all()


def test_resetting_the_counters_or_changing_exercise_empties_the_buffer():
    for change in (LiveSession.reset_counters, lambda s: s.set_exercise("press")):
        s, board, late = make(preroll=BUFFER)
        run(s, board, seconds=OPEN_AT + 0.2)  # the gate opened: a backlog is waiting
        assert s._work
        change(s)
        assert not s._work and not s._held
        asked = len(late.asked)
        run(s, board, seconds=4.0, start=OPEN_AT + 0.2)
        assert len(late.asked) == asked  # nothing from before the reset is looked at again
        res = s.finish()
        assert res.frames_total == round((OPEN_AT + 4.2) * FPS)  # still one row per frame
        assert all(r.t_start >= OPEN_AT + 0.2 for r in res.reps)


def test_the_buffer_never_holds_more_than_its_frame_limit():
    s, _, _ = make(preroll=6.0)
    fast = 120.0  # frames/s: 6 s would be 720 frames
    for i in range(round(8.0 * fast)):
        s.step(i, i / fast, BLANK)
    assert len(s._held) == PREROLL_MAX_FRAMES
    assert len(frame_log(s)) + len(s._held) == round(8.0 * fast)


def test_big_camera_pictures_lower_the_frame_limit():
    s, _, _ = make(preroll=6.0)
    # a 4K picture without the memory: a read-only view of one pixel (nbytes is the full size)
    big = np.broadcast_to(np.zeros((1, 1, 3), np.uint8), (2160, 3840, 3))
    limit = PREROLL_MAX_BYTES // big.nbytes
    assert 1 < limit < 6.0 * FPS
    for i in range(round(8.0 * FPS)):
        s.step(i, i / FPS, big)
    assert len(s._held) == limit
    assert len(frame_log(s)) + len(s._held) == round(8.0 * FPS)


def test_switching_the_buffer_on_prepares_a_detector_that_asks_for_it():
    class Lazy(Late):
        prepared = 0

        def prepare(self):
            self.prepared += 1

    board = FakeBoard(gate=False)
    lazy = Lazy()
    s = LiveSession(
        exercise="curl", detect=synthetic_detect, rules=RuleEngine.from_yaml(WEBCAM_RULES),
        board=board, detect_preroll=lazy,
    )  # fmt: skip
    assert lazy.prepared == 0
    s.set_param(PREROLL_KEY, 0.0)
    assert lazy.prepared == 0  # off: nothing to get ready
    s.set_param(PREROLL_KEY, 4.0)
    assert lazy.prepared == 1
    s.reset_params()
    assert lazy.prepared == 1


def test_finish_closes_off_a_backlog_without_running_pose():
    s, board, late = make(preroll=BUFFER)
    run(s, board, seconds=OPEN_AT + 0.2)
    asked = len(late.asked)
    assert s._work
    res = s.finish()
    assert len(late.asked) == asked and not s._work and not s._held
    assert res.frames_total == round((OPEN_AT + 0.2) * FPS)
    log = frame_log(s)
    assert len(log) == res.frames_total and (np.diff(log[:, 0]) > 0).all()


def test_idle_has_no_buffer():
    s = LiveSession(
        exercise="idle", detect=synthetic_detect, rules=RuleEngine.from_yaml(WEBCAM_RULES),
        board=(board := FakeBoard(gate=False)), detect_preroll=must_not_be_called,
    )  # fmt: skip
    s.set_param(PREROLL_KEY, BUFFER)
    run(s, board, seconds=12.0)
    assert not s._held and not s._work
    res = s.finish()
    assert res.frames_processed == round((12.0 - OPEN_AT) * FPS) and res.reps == []


def test_the_fake_scene_has_a_second_detector_that_reads_frames_by_their_own_time():
    now = [50.0]
    scene = FakeScene(
        exercise="curl", schedule=lambda t: 2.02 <= t < 7.02, clock=lambda: now[0],
        sleep=lambda s: now.__setitem__(0, now[0] + max(s, 0.0)), duration_s=9.0,
    )  # fmt: skip
    late = scene.late_detector()
    on_time = []
    for _, t, frame in scene.frames():
        on_time.append((frame, t, scene.detect(frame, int(t * 1000))))
    # looked at afterwards, in order, it sees what the first detector saw on time
    for frame, t, (img, world) in on_time:
        img2, world2 = late(frame, int(t * 1000))
        np.testing.assert_allclose(img2, img)
        np.testing.assert_allclose(world2, world)
    moving = [np.ptp([w[1][15, 1] for _, t, w in on_time if a <= t < b]) for a, b in
              ((0.0, 2.0), (2.1, 7.0), (7.1, 9.0))]  # fmt: skip
    assert moving[0] == 0 and moving[2] == 0 and moving[1] > 0.1  # the wrist moves only in a set
