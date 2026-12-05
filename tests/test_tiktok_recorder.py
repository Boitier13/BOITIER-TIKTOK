import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core.tiktok_recorder import TikTokRecorder  # noqa: E402
from utils.custom_exceptions import BoitierError, UserLiveError  # noqa: E402
from utils.enums import TikTokError  # noqa: E402
from utils.recorder_config import RecorderConfig  # noqa: E402


class FakeTikTokAPI:
    def __init__(self, blacklisted=True):
        self.blacklisted = blacklisted
        self.calls = []

    def is_country_blacklisted(self):
        self.calls.append("is_country_blacklisted")
        return self.blacklisted

    def get_room_id_from_user(self, user):
        self.calls.append(f"get_room_id_from_user:{user}")
        return "1234567890"

    def get_user_from_room_id(self, room_id):
        self.calls.append(f"get_user_from_room_id:{room_id}")
        return "creator"

    def is_room_alive(self, room_id):
        self.calls.append(f"is_room_alive:{room_id}")
        return True


def test_setup_resolves_room_id_before_country_check():
    recorder = TikTokRecorder(RecorderConfig(user="creator", cookies={}))
    fake_api = FakeTikTokAPI(blacklisted=True)
    recorder.tiktok = fake_api

    recorder._setup()

    assert recorder.room_id == "1234567890"
    assert fake_api.calls == [
        "get_room_id_from_user:creator",
        "is_country_blacklisted",
    ]


def test_manual_room_id_allowed_even_when_country_check_is_blocked():
    recorder = TikTokRecorder(RecorderConfig(room_id="1234567890", cookies={}))
    fake_api = FakeTikTokAPI(blacklisted=True)
    recorder.tiktok = fake_api

    recorder._setup()

    assert recorder.room_id == "1234567890"
    assert fake_api.calls == ["get_user_from_room_id:1234567890", "is_country_blacklisted"]


@pytest.mark.parametrize("cookie_name", ["sessionid_ss", "sessionid", "sid_tt"])
def test_saved_session_skips_the_generic_redirect_guard(cookie_name):
    recorder = TikTokRecorder(RecorderConfig(user="creator", cookies={cookie_name: "sentinel"}))
    fake_api = FakeTikTokAPI(blacklisted=True)
    recorder.tiktok = fake_api
    started = []
    recorder.start_recording = lambda user, room_id: started.append((user, room_id))

    recorder._setup()
    recorder.manual_mode()

    assert "is_country_blacklisted" not in fake_api.calls
    assert started == [("creator", "1234567890")]


@pytest.mark.parametrize("cookies", [None, {}, {"sessionid_ss": ""}, {"sessionid": "  "}])
def test_empty_saved_login_keeps_the_country_guard(cookies):
    """Sans session valide, le contrôle pays est bien effectué."""
    recorder = TikTokRecorder(RecorderConfig(user="creator", cookies=cookies))
    fake_api = FakeTikTokAPI(blacklisted=True)
    recorder.tiktok = fake_api

    recorder._setup()  # la salle a pu être résolue : la capture reste possible
    assert "is_country_blacklisted" in fake_api.calls


@pytest.mark.parametrize("cookies", [None, {}])
def test_unresolved_room_with_blocked_country_is_an_explicit_error(cookies):
    recorder = TikTokRecorder(RecorderConfig(user="creator", cookies=cookies))
    fake_api = FakeTikTokAPI(blacklisted=True)
    fake_api.get_room_id_from_user = lambda user: None  # salle introuvable
    recorder.tiktok = fake_api

    with pytest.raises(BoitierError, match="restreint"):
        recorder._setup()


def test_user_live_error_keeps_the_requested_error_object():
    recorder = TikTokRecorder(RecorderConfig(room_id="123", cookies={"sessionid_ss": "x"}))
    failure = UserLiveError(TikTokError.LIVE_RESTRICTION)
    fake_api = SimpleNamespace(
        is_country_blacklisted=lambda: False,
        get_user_from_room_id=lambda room_id: "creator",
        is_room_alive=lambda room_id: (_ for _ in ()).throw(failure),
    )
    recorder.tiktok = fake_api
    recorder._setup()

    with pytest.raises(UserLiveError) as caught:
        recorder.manual_mode()
    assert caught.value is failure


def test_default_quality_is_480p():
    assert RecorderConfig().quality == "480p"
    recorder = TikTokRecorder(RecorderConfig(user="alice"))
    assert recorder.quality == "480p"


def test_quality_is_passed_to_the_api():
    recorder = TikTokRecorder(RecorderConfig(user="alice", output=".", quality="480p",
                                             ffmpeg_path="ffmpeg"))
    captured = {}
    recorder.tiktok = SimpleNamespace(
        get_live_url_candidates=lambda room_id, user=None, quality=None:
            captured.update(room=room_id, quality=quality) or [],
    )
    with pytest.raises(Exception):
        recorder.start_recording("alice", "123")
    assert captured == {"room": "123", "quality": "480p"}


def test_missing_audio_fails_explicitly_and_keeps_the_workspace(tmp_path, monkeypatch):
    import core.tiktok_recorder as module

    recorder = TikTokRecorder(RecorderConfig(user="alice", output=str(tmp_path),
                                             ffmpeg_path="ffmpeg"))
    recorder.tiktok = SimpleNamespace(
        get_live_url_candidates=lambda *args, **kwargs: ["stream"],
    )

    def captured(user, room, urls, output):
        Path(output.replace("_flv.mp4", ".mp4")).write_bytes(b"video seule")

    monkeypatch.setattr(recorder, "_record_live_urls", captured)
    monkeypatch.setattr(module, "probe_video",
                        lambda path, ffmpeg=None: {"duration": 1.0, "width": 720,
                                                   "height": 1280, "has_audio": False})
    with pytest.raises(RuntimeError, match="audio"):
        recorder.start_recording("alice", "123")
    workspaces = [p for p in tmp_path.iterdir() if p.name.startswith(".recording-")]
    assert workspaces, "la capture doit rester récupérable"


def test_successful_recording_publishes_a_single_mp4_with_audio(tmp_path, monkeypatch):
    import core.tiktok_recorder as module

    recorder = TikTokRecorder(RecorderConfig(user="alice", output=str(tmp_path),
                                             ffmpeg_path="ffmpeg"))
    recorder.tiktok = SimpleNamespace(
        get_live_url_candidates=lambda *args, **kwargs: ["stream"],
    )

    def captured(user, room, urls, output):
        Path(output.replace("_flv.mp4", ".mp4")).write_bytes(b"video et audio")

    monkeypatch.setattr(recorder, "_record_live_urls", captured)
    monkeypatch.setattr(module, "probe_video",
                        lambda path, ffmpeg=None: {"duration": 12.0, "width": 480,
                                                   "height": 854, "has_audio": True})
    recorder.start_recording("alice", "123")

    files = list(tmp_path.glob("*.mp4"))
    assert len(files) == 1 and files[0].name.startswith("BTL_alice_")
    assert files[0].read_bytes() == b"video et audio"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".recording-")]


def _recorder(tmp_path, **settings):
    recorder = TikTokRecorder(RecorderConfig(user="alice", output=str(tmp_path),
                                             ffmpeg_path="ffmpeg", **settings))
    recorder.tiktok = SimpleNamespace(
        get_live_url_candidates=lambda *args, **kwargs: ["stream"],
    )
    return recorder


def test_cropping_is_off_by_default(tmp_path):
    """Aucun changement de comportement pour qui n'active pas l'option."""
    assert RecorderConfig().crop_black_bars is False
    recorder = _recorder(tmp_path)
    calls = []
    import core.tiktok_recorder as module
    monkey = pytest.MonkeyPatch()
    monkey.setattr(module, "crop_black_bars",
                   lambda *a, **k: calls.append(a))
    try:
        def captured(user, room, urls, output):
            Path(output.replace("_flv.mp4", ".mp4")).write_bytes(b"video et audio")
        monkey.setattr(recorder, "_record_live_urls", captured)
        monkey.setattr(module, "probe_video", lambda path, ffmpeg=None: {
            "duration": 5.0, "width": 1440, "height": 1080, "has_audio": True})
        recorder.start_recording("alice", "123")
    finally:
        monkey.undo()
    assert calls == [], "le cadrage ne doit pas s'exécuter par défaut"


def test_cropping_runs_when_the_option_is_enabled(tmp_path):
    recorder = _recorder(tmp_path, crop_black_bars=True)
    calls = []
    import core.tiktok_recorder as module
    monkey = pytest.MonkeyPatch()
    monkey.setattr(module, "crop_black_bars",
                   lambda path, ffmpeg=None, **k: calls.append(path))
    try:
        def captured(user, room, urls, output):
            Path(output.replace("_flv.mp4", ".mp4")).write_bytes(b"video et audio")
        monkey.setattr(recorder, "_record_live_urls", captured)
        monkey.setattr(module, "probe_video", lambda path, ffmpeg=None: {
            "duration": 5.0, "width": 1440, "height": 1080, "has_audio": True})
        recorder.start_recording("alice", "123")
    finally:
        monkey.undo()
    assert len(calls) == 1, "le cadrage doit être tenté une fois"


def test_a_cropping_failure_never_loses_the_recording(tmp_path):
    """Un recadrage raté ne doit ni supprimer ni corrompre la vidéo."""
    recorder = _recorder(tmp_path, crop_black_bars=True)
    import core.tiktok_recorder as module
    monkey = pytest.MonkeyPatch()

    def boom(*args, **kwargs):
        raise OSError("ffmpeg absent")

    monkey.setattr(module, "crop_black_bars", boom)
    try:
        def captured(user, room, urls, output):
            Path(output.replace("_flv.mp4", ".mp4")).write_bytes(b"video intacte")
        monkey.setattr(recorder, "_record_live_urls", captured)
        monkey.setattr(module, "probe_video", lambda path, ffmpeg=None: {
            "duration": 5.0, "width": 1440, "height": 1080, "has_audio": True})
        recorder.start_recording("alice", "123")
    finally:
        monkey.undo()

    files = list(tmp_path.glob("*.mp4"))
    assert len(files) == 1
    assert files[0].read_bytes() == b"video intacte"
