"""Enregistrements simultanés sans plafond logiciel, et arrêt indépendant."""

import io
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from multi_backend import MultiRecorder, ProcessRecorderJob
from recorder_worker import run_worker, sanitize_event


class FakeJob:
    def __init__(self, root, callback):
        self.callback = callback
        self.is_running = False
        self.started = False
        self.stops = 0

    def start(self, **options):
        self.options = options
        self.is_running = self.started = True
        self.callback({"type": "state", "state": "recording", "message": "Enregistrement"})

    def stop(self):
        self.stops += 1
        self.callback({"type": "state", "state": "finalizing", "message": "Sauvegarde"})

    def finish(self, state="finished", exit=True):
        self.callback({"type": "state", "state": state, "message": "Résultat"})
        if exit:
            self.is_running = False


def manager(tmp_path, consumer=None):
    jobs, events = [], []

    def factory(root, callback):
        job = FakeJob(root, callback)
        jobs.append(job)
        return job

    def callback(event):
        events.append(event)
        if consumer:
            consumer(event)

    return MultiRecorder(tmp_path, callback, factory), jobs, events


def test_no_software_limit_allows_many_simultaneous_recordings(tmp_path):
    multi, jobs, _ = manager(tmp_path)
    for index in range(12):
        multi.start(f"createur{index}", tmp_path)
    assert multi.active_count == 12 and len(jobs) == 12
    assert all(job.started for job in jobs)


def test_duplicate_creator_is_rejected_while_recording(tmp_path):
    multi, jobs, _ = manager(tmp_path)
    assert multi.start("@Alice", tmp_path) == "alice"
    with pytest.raises(ValueError, match="déjà"):
        multi.start("https://www.tiktok.com/@ALICE/live", tmp_path)


def test_stopping_one_recording_never_touches_the_others(tmp_path):
    multi, jobs, _ = manager(tmp_path)
    multi.start("alice", tmp_path)
    multi.start("bob", tmp_path)
    multi.start("carol", tmp_path)
    assert multi.stop("bob")
    assert jobs[1].stops == 1
    assert jobs[0].stops == jobs[2].stops == 0
    assert multi.active_count == 3, "un arrêt ne libère le créneau qu'à la fin réelle"
    jobs[1].is_running = False
    multi.poll()
    assert multi.active_count == 2
    assert multi.snapshot()[0]["state"] == "recording"
    assert multi.snapshot()[2]["state"] == "recording"


def test_stop_all_stops_every_recording_once(tmp_path):
    multi, jobs, _ = manager(tmp_path)
    for name in ("alice", "bob", "carol"):
        multi.start(name, tmp_path)
    multi.stop_all()
    assert [job.stops for job in jobs] == [1, 1, 1]


def test_queue_slot_is_only_released_when_the_process_really_exits(tmp_path):
    multi, jobs, _ = manager(tmp_path)
    multi.start("alice", tmp_path)
    jobs[0].finish(exit=False)  # résultat reçu mais processus encore vivant
    multi.poll()
    assert multi.active_count == 1
    jobs[0].is_running = False
    multi.poll()
    assert multi.active_count == 0


def test_failed_start_is_reported_and_releases_the_slot(tmp_path):
    def factory(root, callback):
        class Broken:
            is_running = False
            def start(self, **options):
                raise RuntimeError("impossible de démarrer")
            def stop(self):
                pass
        return Broken()

    events = []
    multi = MultiRecorder(tmp_path, events.append, factory)
    multi.start("alice", tmp_path)
    multi.poll()
    assert multi.active_count == 0
    assert any(e.get("state") == "error" for e in events)


def test_duration_and_quality_reach_the_worker(tmp_path):
    multi, jobs, _ = manager(tmp_path)
    multi.start("alice", tmp_path, duration=90, quality="480p")
    assert jobs[0].options["duration"] == 90
    assert jobs[0].options["quality"] == "480p"


@pytest.mark.parametrize("bad", [-1, "abc", None])
def test_invalid_duration_is_rejected(tmp_path, bad):
    multi, jobs, _ = manager(tmp_path)
    with pytest.raises((ValueError, TypeError)):
        multi.start("alice", tmp_path, duration=bad)
    assert jobs == []


def test_events_are_tagged_for_the_right_creator(tmp_path):
    multi, jobs, events = manager(tmp_path)
    multi.start("alice", tmp_path)
    multi.start("bob", tmp_path)
    assert {e.get("creator") for e in events} == {"alice", "bob"}
    assert all("session_id" in e for e in events)


# ------------------------------------------------------------------ worker IPC
def test_worker_sanitizes_events_and_rejects_unknown_options():
    assert sanitize_event({"type": "state", "state": "inconnu", "message": "x"}) is None
    assert sanitize_event({"type": "state", "state": "recording",
                           "message": "sessionid=secret"})["message"].endswith("[masqué]")
    clean = sanitize_event({"type": "state", "state": "finalizing", "message": "ok",
                            "progress": 0.5})
    assert clean["progress"] == 0.5


def test_worker_runs_a_job_written_by_options_and_stops_cleanly():
    received = []

    class Job:
        def __init__(self, root, emit):
            self.emit, self.is_running = emit, False
            received.append((root, self))

        def start(self, **options):
            received.append(options)
            self.is_running = True
            self.emit({"type": "state", "state": "recording", "message": "Enregistrement"})

        def stop(self):
            self.is_running = False
            self.emit({"type": "state", "state": "finished", "message": "Arrêté."})

    stdin = io.StringIO(json.dumps({"root_dir": "/tmp", "target": "alice",
                                   "output": "/tmp", "duration": 0,
                                   "quality": "480p"}) + "\n")
    stdout = io.StringIO()
    code = run_worker(stdin, stdout, Job, poll_interval=0.01)
    lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert code == 0
    assert lines[0]["state"] == "recording" and lines[-1]["state"] == "finished"
    assert received[1]["quality"] == "480p"


def test_worker_reports_error_on_unsupported_options():
    stdout = io.StringIO()
    stdin = io.StringIO(json.dumps({"root_dir": "/tmp", "mode": "automatic"}) + "\n")
    code = run_worker(stdin, stdout, lambda *a: None, poll_interval=0.01)
    events = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert code == 1 and events[0]["state"] == "error"
