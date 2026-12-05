"""Liste des créateurs et vérification ponctuelle du statut LIVE."""

import json
import queue
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import creator_monitor as module
from creator_monitor import CreatorHistory, CreatorStatusChecker


def test_history_add_deduplicates_case_and_rejoin_appends(tmp_path):
    history = CreatorHistory(tmp_path)
    assert history.add("@First") == "first"
    assert history.add("https://www.tiktok.com/@FIRST/live") == "first"
    history.add("second")
    history.remove("FIRST")
    history.add("first")
    assert CreatorHistory(tmp_path).creators == ["second", "first"]


@pytest.mark.parametrize("target", ["", "@", "bad name", "https://example.com/@user/live",
                                    "user,other"])
def test_invalid_targets_are_never_saved(tmp_path, target):
    history = CreatorHistory(tmp_path)
    with pytest.raises(ValueError):
        history.add(target)
    assert history.creators == []


def test_unreadable_history_is_reported(tmp_path):
    (tmp_path / "creators.json").write_text(json.dumps({"creators": "pas une liste"}))
    with pytest.raises(ValueError, match="illisible"):
        CreatorHistory(tmp_path)


def test_saved_history_is_persisted_atomically(tmp_path):
    history = CreatorHistory(tmp_path)
    history.add("alice")
    data = json.loads((tmp_path / "creators.json").read_text())
    assert data["creators"] == ["alice"]
    assert data["version"] == 1


def test_status_checker_emits_live_and_offline_states(tmp_path):
    results = {"alice": True, "bob": False}
    events = queue.Queue()
    checker = CreatorStatusChecker(tmp_path, events.put,
                                   probe=lambda creator: results[creator], delay=0)
    checker.check(["alice", "bob"])
    checker._thread.join(2)
    received = []
    while not events.empty():
        received.append(events.get())
    states = {(e["creator"], e["state"]) for e in received}
    assert ("alice", "checking") in states and ("alice", "live") in states
    assert ("bob", "offline") in states
    assert all(e["type"] == "presence" for e in received)


def test_status_checker_survives_a_probe_error(tmp_path):
    events = queue.Queue()

    def probe(creator):
        if creator == "bob":
            raise RuntimeError("réseau indisponible")
        return True

    checker = CreatorStatusChecker(tmp_path, events.put, probe=probe, delay=0)
    checker.check(["alice", "bob"])
    checker._thread.join(2)
    received = []
    while not events.empty():
        received.append(events.get())
    error = next(e for e in received if e["creator"] == "bob" and e["state"] == "error")
    assert "réseau" in error["message"]


def test_a_new_check_abandons_the_previous_one(tmp_path):
    events = queue.Queue()
    release = []

    def probe(creator):
        release.append(creator)
        time.sleep(0.05)
        return True

    checker = CreatorStatusChecker(tmp_path, events.put, probe=probe, delay=0)
    checker.check(["alice", "bob"])
    checker.check(["carol"])
    checker._thread.join(2)
    # La première passe est abandonnée : "carol" est le dernier état émis.
    received = []
    while not events.empty():
        received.append(events.get())
    assert received[-1]["creator"] == "carol"
    assert received[-1]["state"] == "live"


def test_stop_prevents_new_live_results(tmp_path):
    events = queue.Queue()
    started = []

    def probe(creator):
        started.append(creator)
        time.sleep(0.1)
        return True

    checker = CreatorStatusChecker(tmp_path, events.put, probe=probe, delay=0)
    checker.check(["alice", "bob"])
    checker.stop()
    checker._thread.join(2)
    received = []
    while not events.empty():
        received.append(events.get())
    assert not any(e["state"] == "live" for e in received)
