import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import gui_backend
from gui_backend import RecorderJob, parse_target, safe_message


@pytest.mark.parametrize("target", ["example_creator", "@example_creator",
                                    " https://www.tiktok.com/@example_creator/live?lang=en "])
def test_target_normalizes_username_and_live_url(target):
    assert parse_target(target)[0] == "example_creator"


@pytest.mark.parametrize("target", ["", "one,two", "https://evil.example/@user/live",
                                    "https://www.tiktok.com@evil.example/@user/live",
                                    "https://www.tiktok.com/@user", "user & command"])
def test_invalid_targets_rejected(target):
    with pytest.raises(ValueError):
        parse_target(target)


def test_safe_message_redacts_cookies_and_query_strings():
    message = safe_message("sessionid=abc123 https://cdn.example/stream.flv?sign=secret")
    assert "abc123" not in message and "sign=secret" not in message
    assert "[masqué]" in message


@pytest.fixture
def ffmpeg_available(monkeypatch):
    monkeypatch.setattr(gui_backend, "find_ffmpeg", lambda root: "ffmpeg")


def test_job_stops_worker_and_reports_terminal_state(tmp_path, monkeypatch, ffmpeg_available):
    recording = threading.Event()
    received = []

    class Recorder:
        def __init__(self, config):
            self.config = config

        def run(self):
            self.config.event_callback({"type": "state", "state": "recording",
                                        "message": "Enregistrement"})
            recording.set()
            self.config.stop_event.wait(3)

    monkeypatch.setattr(gui_backend, "TikTokRecorder", Recorder)
    job = RecorderJob(tmp_path, received.append)
    job.start("@example_creator", tmp_path / "videos", duration=0, quality="480p")
    assert recording.wait(1)
    assert job.is_running
    with pytest.raises(RuntimeError):
        job.start("other", tmp_path / "videos")
    job.stop()
    job._thread.join(1)
    assert not job.is_running
    assert received[-1]["state"] == "finished"
    assert any(event.get("state") == "stopping" for event in received)


def test_stop_does_not_interrupt_finalization(tmp_path, monkeypatch, ffmpeg_available):
    saving, release = threading.Event(), threading.Event()
    received = []

    class Recorder:
        def __init__(self, config):
            self.config = config

        def run(self):
            self.config.event_callback({"type": "state", "state": "finalizing",
                                        "message": "Sauvegarde"})
            saving.set()
            release.wait(3)

    monkeypatch.setattr(gui_backend, "TikTokRecorder", Recorder)
    job = RecorderJob(tmp_path, received.append)
    job.start("alice", tmp_path / "videos")
    assert saving.wait(1)
    job.stop()
    assert job.is_running, "un arrêt ne doit pas couper la sauvegarde"
    assert any("Sauvegarde" in e.get("message", "") for e in received)
    release.set()
    job._thread.join(1)


@pytest.mark.parametrize("quality", ["original", "480p"])
def test_valid_qualities_are_accepted(tmp_path, monkeypatch, ffmpeg_available, quality):
    seen = {}

    class Recorder:
        def __init__(self, config):
            seen.update(config.__dict__)

        def run(self):
            self.config_finished = True

    monkeypatch.setattr(gui_backend, "TikTokRecorder", lambda config: seen.update(
        config.__dict__) or Recorder(config))
    job = RecorderJob(tmp_path, lambda event: None)
    job.start("alice", tmp_path, quality=quality)
    job._thread.join(2)
    assert seen["quality"] == quality


@pytest.mark.parametrize("quality", ["8k", "360p"])
def test_invalid_quality_is_rejected(tmp_path, monkeypatch, ffmpeg_available, quality):
    job = RecorderJob(tmp_path, lambda event: None)
    with pytest.raises(ValueError, match="qualité"):
        job.start("alice", tmp_path, quality=quality)


def test_duration_zero_means_no_limit(tmp_path, monkeypatch, ffmpeg_available):
    seen = {}

    class Recorder:
        def __init__(self, config):
            seen.update(config.__dict__)

        def run(self):
            pass

    monkeypatch.setattr(gui_backend, "TikTokRecorder", Recorder)
    job = RecorderJob(tmp_path, lambda event: None)
    job.start("alice", tmp_path, duration=0)
    job._thread.join(2)
    assert seen["duration"] is None
