"""eval pose-cost: timing the pose model per frame, with a fake camera and a fake detector."""

from __future__ import annotations

import numpy as np
import pytest
from typer.testing import CliRunner

from formcoach.cli import app
from formcoach.eval import pose_cost


class Clock:
    """A clock the fakes advance: reading a frame takes 20 ms, a detection 30 ms."""

    def __init__(self):
        self.t = 0.0
        self.cpu = 0.0

    def now(self) -> float:
        return self.t

    def cpu_now(self) -> float:
        return self.cpu


def _frames(clock: Clock, n: int = 10_000):
    blank = np.zeros((4, 4, 3), np.uint8)
    for i in range(n):
        clock.t += 0.020
        clock.cpu += 0.002
        yield i, clock.t, blank


def _detector(clock: Clock, calls: list, person_every: int = 1):
    def detect(frame, t_ms):
        calls.append(t_ms)
        clock.t += 0.030
        clock.cpu += 0.060  # two threads busy
        found = len(calls) % person_every == 0
        return (np.zeros((33, 4), np.float32), None) if found else (None, None)

    return detect


def test_camera_only_phase_reports_rate_and_cpu_but_no_detection_time():
    clock = Clock()
    res = pose_cost.measure_phase(
        _frames(clock), None, 2.0, clock=clock.now, cpu_clock=clock.cpu_now
    )
    assert res["fps"] == pytest.approx(50.0, abs=1.0) and res["cpu_pct"] == pytest.approx(10.0)
    assert res["seconds"] == pytest.approx(2.0, abs=0.05)
    assert np.isnan(res["detect_ms_median"]) and np.isnan(res["person_pct"])


def test_pose_phase_times_each_detection_after_the_warm_up():
    clock, calls = Clock(), []
    res = pose_cost.measure_phase(
        _frames(clock), _detector(clock, calls), 3.0, warmup=5,
        clock=clock.now, cpu_clock=clock.cpu_now,
    )  # fmt: skip
    assert res["frames"] == len(calls) - 5  # the warm-up detections are not measured
    assert res["detect_ms_median"] == pytest.approx(30.0, abs=0.1)
    assert res["detect_ms_p90"] == pytest.approx(30.0, abs=0.1)
    assert res["fps"] == pytest.approx(20.0, abs=0.5)  # 20 ms read + 30 ms detect
    assert res["cpu_pct"] == pytest.approx(124.0, abs=1.0) and res["person_pct"] == 100.0
    assert calls == sorted(set(calls))  # timestamps strictly increase, as VIDEO mode needs


def test_a_source_that_runs_out_ends_the_phase_early():
    clock = Clock()
    res = pose_cost.measure_phase(
        _frames(clock, n=40), None, 60.0, warmup=10, clock=clock.now, cpu_clock=clock.cpu_now
    )
    assert res["frames"] == 30 and res["seconds"] < 1.0


def test_evaluate_writes_one_row_per_phase_and_closes_what_it_opened(tmp_path, monkeypatch):
    clock = Clock()
    opened, closed = [], []

    class Detector:
        def __init__(self, variant):
            self.variant = variant
            self._detect = _detector(clock, [], person_every=2 if variant == "full" else 1)

        def __call__(self, frame, t_ms):
            return self._detect(frame, t_ms)

        def close(self):
            closed.append(self.variant)

    def open_frames():
        opened.append(1)
        return _frames(clock)

    out = tmp_path / "pose_cost.md"
    # measure_phase binds the real clocks as defaults; give evaluate's calls the fake ones
    monkeypatch.setattr(
        pose_cost, "measure_phase",
        lambda f, d, s, _m=pose_cost.measure_phase: _m(
            f, d, s, clock=clock.now, cpu_clock=clock.cpu_now
        ),
    )  # fmt: skip
    table = pose_cost.evaluate(
        open_frames, Detector, out, variants=("lite", "full"), seconds=2.0, source="fake"
    )
    assert table["phase"].tolist() == ["camera only", "pose lite", "pose full"]
    assert len(opened) == 3 and closed == ["lite", "full"]
    assert table.loc[1, "cpu_pct"] > table.loc[0, "cpu_pct"]
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Cost of pose estimation per frame") and "pose lite" in text
    assert "fewer than 90 %" in text and "pose full" in text.split("fewer than 90 %")[1]
    assert "10.0 + f x" in text  # the camera-only CPU as the idle term
    pose_cost.evaluate(open_frames, Detector, out, seconds=1.0, source="a file", paced=False)
    text = out.read_text(encoding="utf-8")
    assert "+ f x" not in text and "use `detect_ms` only" in text


def test_cli_needs_exactly_one_source():
    res = CliRunner().invoke(app, ["eval", "pose-cost"])
    assert res.exit_code == 2 and "--camera" in res.output
    res = CliRunner().invoke(app, ["eval", "pose-cost", "--camera", "0", "--video", "x.mp4"])
    assert res.exit_code == 2


def test_cli_names_the_download_command_when_the_model_is_missing(tmp_path, monkeypatch):
    from formcoach.pose import landmarker

    monkeypatch.setattr(landmarker, "model_path", lambda v="lite": tmp_path / f"{v}.task")
    res = CliRunner().invoke(app, ["eval", "pose-cost", "--camera", "0"])
    assert res.exit_code == 1 and "fetch-model" in res.output.replace("\n", " ")
