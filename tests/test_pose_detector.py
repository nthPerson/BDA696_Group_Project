"""The pose detector is closed by whoever made it, not left to the garbage collector.

MediaPipe's ``PoseLandmarker.__del__`` calls ``close()``, which waits on MediaPipe's own
dispatcher; run by garbage collection in the middle of unrelated code it can wait forever
(seen 2026-11-29 on Linux and 2026-12-01 on macOS: `make test` hung in
``test_cli_end_to_end_on_a_video``). These tests use a fake landmarker, so they need neither
MediaPipe nor the model file.
"""

from __future__ import annotations

import threading
from types import SimpleNamespace

import numpy as np
import pytest

from formcoach.pose import landmarker


class FakeLandmarker:
    """Stands in for ``mediapipe...PoseLandmarker``: ``detect_for_video`` and ``close``."""

    def __init__(self, *, block: threading.Event | None = None):
        self.closed = 0
        self.calls = 0
        self.block = block
        self.entered = threading.Event()

    def detect_for_video(self, image, t_ms):
        self.calls += 1
        self.entered.set()
        if self.block is not None:
            self.block.wait(5.0)
        p = SimpleNamespace(x=0.5, y=0.25, z=0.0, visibility=0.9)
        w = SimpleNamespace(x=0.1, y=0.2, z=0.3)
        return SimpleNamespace(pose_landmarks=[[p] * 33], pose_world_landmarks=[[w] * 33])

    def close(self):
        self.closed += 1


class FakeDetector:
    """What ``make_landmarker`` returns, with a close counter: finds nobody in any frame."""

    def __init__(self):
        self.closed = 0
        self.timeouts: list[float | None] = []

    def __call__(self, frame_bgr, t_ms):
        return None, None

    def close(self, timeout: float | None = None) -> bool:
        self.closed += 1
        self.timeouts.append(timeout)
        return True


@pytest.fixture
def made(monkeypatch) -> list[FakeDetector]:
    """Every detector ``make_landmarker`` hands out during the test, in order."""
    out: list[FakeDetector] = []

    def make(*_a, **_k) -> FakeDetector:
        out.append(FakeDetector())
        return out[-1]

    monkeypatch.setattr(landmarker, "make_landmarker", make)
    return out


def _detector(lm: FakeLandmarker) -> landmarker.PoseDetector:
    return landmarker.PoseDetector(lm, to_image=lambda frame: frame)


def test_detector_returns_image_and_world_arrays():
    img, world = _detector(FakeLandmarker())(np.zeros((4, 4, 3), np.uint8), 0)
    assert img.shape == (33, 4) and world.shape == (33, 3)
    assert img.dtype == np.float32 and img[0].tolist() == pytest.approx([0.5, 0.25, 0.0, 0.9])


def test_close_is_idempotent_and_a_closed_detector_refuses_frames():
    lm = FakeLandmarker()
    det = _detector(lm)
    det.close()
    det.close()
    assert lm.closed == 1
    with pytest.raises(RuntimeError, match="closed"):
        det(np.zeros((4, 4, 3), np.uint8), 0)


def test_context_manager_closes():
    lm = FakeLandmarker()
    with _detector(lm) as det:
        det(np.zeros((4, 4, 3), np.uint8), 0)
    assert lm.closed == 1


def test_close_waits_for_a_frame_in_flight_on_another_thread():
    # The Bench closes after waiting at most JOIN_S for its session thread, so a slow frame can
    # still be inside detect(); closing MediaPipe under it must wait for that frame.
    release = threading.Event()
    lm = FakeLandmarker(block=release)
    det = _detector(lm)
    worker = threading.Thread(target=det, args=(np.zeros((4, 4, 3), np.uint8), 0))
    worker.start()
    assert lm.entered.wait(2.0)
    closer = threading.Thread(target=det.close)
    closer.start()
    closer.join(0.2)
    assert closer.is_alive() and lm.closed == 0  # still waiting for the frame
    release.set()
    closer.join(2.0)
    worker.join(2.0)
    assert not closer.is_alive() and lm.closed == 1


def test_close_with_a_timeout_gives_up_on_a_stuck_frame():
    # Bench shutdown waits JOIN_S for the session thread; a frame stuck in MediaPipe must not
    # turn that into an endless wait. close(timeout) returns False and leaves the landmarker.
    release = threading.Event()
    lm = FakeLandmarker(block=release)
    det = _detector(lm)
    worker = threading.Thread(target=det, args=(np.zeros((4, 4, 3), np.uint8), 0))
    worker.start()
    assert lm.entered.wait(2.0)
    assert det.close(timeout=0.1) is False and lm.closed == 0
    release.set()
    worker.join(2.0)
    assert det.close(timeout=1.0) is True and lm.closed == 1


def _frames(n: int = 3):
    for i in range(n):
        yield i, i / 30.0, np.zeros((120, 160, 3), np.uint8)


def test_pose_extract_closes_its_detector(tmp_path, monkeypatch, made):
    pytest.importorskip("pyarrow")
    monkeypatch.setattr(landmarker, "open_video", lambda _p: _frames())
    video = tmp_path / "v.mp4"
    video.write_bytes(b"")
    landmarker.extract_video(video, tmp_path / "pose.parquet")
    assert [d.closed for d in made] == [1]


def test_pose_extract_closes_its_detector_when_the_video_fails(tmp_path, monkeypatch, made):

    def broken(_p):
        raise OSError("cannot decode")
        yield  # pragma: no cover

    monkeypatch.setattr(landmarker, "open_video", broken)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"")
    with pytest.raises(OSError, match="decode"):
        landmarker.extract_video(video, tmp_path / "pose.parquet")
    assert [d.closed for d in made] == [1]


def _run_demo(tmp_path, **kw):
    from formcoach.app import live

    (tmp_path / "v.mp4").write_bytes(b"")  # the builder checks the file exists
    return live.run_live_demo(
        camera=None, video=tmp_path / "v.mp4", board=None, port=None, exercise="curl",
        headless=True, out_dir=tmp_path / "run", say=lambda _s: None, **kw,
    )  # fmt: skip


def test_live_demo_closes_the_detector_it_made(tmp_path, monkeypatch, made):
    monkeypatch.setattr(landmarker, "open_video", lambda _p: _frames())
    _run_demo(tmp_path)
    assert [d.closed for d in made] == [1]


def test_live_demo_closes_the_detector_when_the_source_fails(tmp_path, monkeypatch, made):

    def broken(_p):
        raise FileNotFoundError("no such video")

    monkeypatch.setattr(landmarker, "open_video", broken)
    with pytest.raises(FileNotFoundError):
        _run_demo(tmp_path)
    assert [d.closed for d in made] == [1]


def test_live_demo_leaves_an_injected_detector_open(tmp_path, monkeypatch):
    monkeypatch.setattr(landmarker, "open_video", lambda _p: _frames())
    det = FakeDetector()
    _run_demo(tmp_path, detect=det)
    assert det.closed == 0  # the caller made it, the caller closes it


def _bench(tmp_path, **kw):
    pytest.importorskip("starlette")
    from formcoach.bench import runner

    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "v.mp4").write_bytes(b"")  # the builder checks the file exists
    return runner.build(
        camera=None, video=tmp_path / "v.mp4", fake=False, exercise="curl",
        team_root=tmp_path / "team", kits_file=tmp_path / "kits.json", **kw,
    )  # fmt: skip


def test_bench_cleanup_closes_the_detector(tmp_path, monkeypatch, made):
    monkeypatch.setattr(landmarker, "open_video", lambda _p: _frames())
    from formcoach.bench import runner

    bench = _bench(tmp_path)
    assert [d.closed for d in made] == [0]
    bench.cleanup()
    assert [d.closed for d in made] == [1]
    assert made[0].timeouts == [runner.JOIN_S]  # a stuck frame cannot stall shutdown for ever


def test_bench_builds_the_frame_buffers_detector_only_when_the_buffer_goes_on(
    tmp_path, monkeypatch, made
):
    monkeypatch.setattr(landmarker, "open_video", lambda _p: _frames())
    from formcoach.app.session import PREROLL_KEY
    from formcoach.bench import runner

    # off: one MediaPipe graph, as before the buffer existed
    bench = _bench(tmp_path / "off")
    second = bench.session.detect_preroll
    assert len(made) == 1 and bench.session.detect is made[0] and second is not None
    bench.session.set_param(PREROLL_KEY, 4.0)  # the slider: the second graph is built now
    assert len(made) == 2
    bench.session.set_param(PREROLL_KEY, 2.0)
    assert second(None, 1) == made[1](None, 1) and len(made) == 2  # one graph, reused
    bench.cleanup()
    assert [d.closed for d in made] == [1, 1]
    assert [d.timeouts for d in made] == [[runner.JOIN_S], [runner.JOIN_S]]
    assert second(None, 2) == (None, None) and len(made) == 2  # nothing is built after close

    # on from the start: both are there before the first frame
    made.clear()
    bench = _bench(tmp_path / "on", preroll=4.0)
    assert len(made) == 2 and bench.session.preroll_s == 4.0
    bench.cleanup()
    assert [d.closed for d in made] == [1, 1]

    # never switched on: cleanup has nothing to close but the live detector
    made.clear()
    bench = _bench(tmp_path / "never")
    bench.cleanup()
    assert [d.closed for d in made] == [1]


def test_bench_build_failure_closes_the_detector(tmp_path, monkeypatch, made):

    def broken(_p):
        raise FileNotFoundError("no such video")

    monkeypatch.setattr(landmarker, "open_video", broken)
    with pytest.raises(FileNotFoundError):
        _bench(tmp_path)
    assert [d.closed for d in made] == [1]
    made.clear()
    with pytest.raises(FileNotFoundError):
        _bench(tmp_path, preroll=4.0)
    assert [d.closed for d in made] == [1, 1]  # the live detector and the frame buffer's
