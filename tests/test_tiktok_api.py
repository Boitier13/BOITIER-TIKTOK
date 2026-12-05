import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core.tiktok_api import (QUALITIES, TikTokAPI, _sdk_resolution,  # noqa: E402
                            _short_side)
from utils.custom_exceptions import UserLiveError  # noqa: E402


class FakeResponse:
    def __init__(self, data):
        self._data = data
        self.status_code = 200
        self.text = json.dumps(data)

    def json(self):
        return self._data

    def raise_for_status(self):
        return None


class FakeHttpClient:
    def __init__(self, responses):
        self.responses = responses
        self.urls = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        return FakeResponse(self.responses.pop(0))


def build_api(*responses):
    api = TikTokAPI.__new__(TikTokAPI)
    api.WEBCAST_URL = "https://webcast.tiktok.com"
    api.BASE_URL = "https://www.tiktok.com"
    api.http_client = FakeHttpClient(list(responses))
    return api


def stream_room(stream_url):
    return {"data": {"status": 2, "stream_url": stream_url}, "status_code": 0}


# ------------------------------------------------------------------ statut LIVE
def test_is_room_alive_rejects_fake_check_alive_positive():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        {"data": {"message": "Request params error"}, "status_code": 10011},
    )
    assert api.is_room_alive("123") is False


def test_is_room_alive_accepts_confirmed_stream_room():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        stream_room({"live_core_sdk_data": {"pull_data": {"stream_data": '{"data": {}}'}}}),
    )
    assert api.is_room_alive("123") is True


def test_is_room_alive_keeps_restricted_live_as_alive():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        {"status_code": 4003110},
    )
    assert api.is_room_alive("123") is True


def test_is_room_alive_skips_room_info_when_check_alive_is_false():
    client = FakeHttpClient([{"data": [{"alive": False}], "status_code": 0}])
    tiktok = TikTokAPI.__new__(TikTokAPI)
    tiktok.WEBCAST_URL = "https://webcast.tiktok.com"
    tiktok.http_client = client
    assert tiktok.is_room_alive("123") is False
    assert len(client.urls) == 1


def test_is_room_alive_rejects_null_check_alive_data():
    api = build_api({"data": None, "status_code": 0})
    assert api.is_room_alive("123") is False


def test_is_room_alive_rejects_null_room_info_data():
    api = build_api({"data": [{"alive": True}], "status_code": 0},
                    {"data": None, "status_code": 0})
    assert api.is_room_alive("123") is False


def test_is_room_alive_rejects_ended_room_with_stale_stream_urls():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        {"data": {"status": 4, "finish_time": 1784118433,
                  "stream_url": {"live_core_sdk_data": {"pull_data": {"stream_data": '{"data": {}}'}},
                                 "flv_pull_url": {"HD1": "https://example.com/stale.flv"}}},
         "status_code": 0},
    )
    assert api.is_room_alive("123") is False


def test_missing_room_id_is_reported_as_user_live_error():
    api = build_api()
    with pytest.raises(UserLiveError, match="pas en direct"):
        api.is_room_alive("")


# --------------------------------------------------------------- sources / qualité
def test_collect_streams_rejects_ended_room_with_stale_stream_urls():
    api = build_api({"data": {"status": 4, "stream_url": {"flv_pull_url": {"HD1": "https://x/y.flv"}}},
                     "status_code": 0})
    with pytest.raises(UserLiveError, match="pas en direct"):
        api.get_live_url_candidates("123", user="creator")


def test_candidates_keep_every_available_quality():
    api = build_api(stream_room({
        "live_core_sdk_data": {"pull_data": {
            "stream_data": '{"data": {"hd": {"main": {"flv": "https://cdn/hd.flv"}},'
                           ' "ld": {"main": {"flv": "https://cdn/ld.flv"}},'
                           ' "ao": {"main": {"flv": "https://cdn/audio.flv"}}}}',
            "options": {"qualities": [{"sdk_key": "hd", "level": 3},
                                      {"sdk_key": "ld", "level": 1}]}}},
        "flv_pull_url": {"HD1": "https://cdn/hd.flv", "SD1": "https://cdn/sd.flv"},
    }))
    urls = api.get_live_url_candidates("123", user="creator", quality="original")
    assert urls[0] == "https://cdn/hd.flv"
    assert set(urls) == {"https://cdn/hd.flv", "https://cdn/ld.flv",
                         "https://cdn/audio.flv", "https://cdn/sd.flv"}
    assert len(urls) == 4  # aucune adresse dupliquée


def test_480p_picks_the_highest_variant_at_or_below_480():
    api = build_api(stream_room({
        "live_core_sdk_data": {"pull_data": {
            "stream_data": '{"data": {"origin": {"main": {"flv": "https://cdn/origin.flv"},'
                           ' "sdk_params": "{\\"resolution\\":\\"720x1280\\"}"},'
                           ' "sd": {"main": {"flv": "https://cdn/sd.flv"},'
                           ' "sdk_params": "{\\"resolution\\":\\"480x853\\"}"},'
                           ' "ld": {"main": {"flv": "https://cdn/ld.flv"},'
                           ' "sdk_params": "{\\"resolution\\":\\"360x640\\"}"}}}',
            "options": {"qualities": []}}},
    }))
    urls = api.get_live_url_candidates("123", user="creator", quality="480p")
    assert urls[0] == "https://cdn/sd.flv"


def test_360p_is_no_longer_offered_and_falls_back_to_480p():
    """Le 360p a été retiré : une valeur héritée ne casse rien et vise 480p."""
    api = build_api(stream_room({
        "live_core_sdk_data": {"pull_data": {
            "stream_data": '{"data": {"origin": {"main": {"flv": "https://cdn/origin.flv"},'
                           ' "sdk_params": "{\\"resolution\\":\\"720x1280\\"}"},'
                           ' "ld": {"main": {"flv": "https://cdn/ld.flv"},'
                           ' "sdk_params": "{\\"resolution\\":\\"360x640\\"}"}}}',
            "options": {"qualities": []}}},
    }))
    assert "360p" not in QUALITIES
    urls = api.get_live_url_candidates("123", user="creator", quality="360p")
    assert urls[0] == "https://cdn/ld.flv"


def test_only_light_and_original_qualities_are_announced():
    assert QUALITIES == ("original", "480p")
    api = build_api(stream_room({
        "flv_pull_url": {"HD1": "https://cdn/hd.flv", "SD2": "https://cdn/sd2.flv"},
        "flv_pull_url_params": {"HD1": '{"resolution":"540x960"}',
                                "SD2": '{"resolution":"480x853"}'},
    }))
    urls = api.get_live_url_candidates("123", user="creator", quality="360p")
    assert urls[0] == "https://cdn/sd2.flv"


def test_unknown_target_quality_defaults_to_480p():
    api = build_api(stream_room({
        "flv_pull_url": {"HD1": "https://cdn/hd.flv", "SD2": "https://cdn/sd2.flv"},
        "flv_pull_url_params": {"HD1": '{"resolution":"540x960"}',
                                "SD2": '{"resolution":"480x853"}'},
    }))
    urls = api.get_live_url_candidates("123", user="creator", quality="n-importe-quoi")
    assert urls[0] == "https://cdn/sd2.flv"


def test_restricted_live_uses_page_fallback(monkeypatch):
    api = build_api({"status_code": 4003110})
    monkeypatch.setattr(api, "_fallback_url_from_page",
                        lambda user: "https://cdn/page.flv")
    urls = api.get_live_url_candidates("123", user="creator")
    assert urls == ["https://cdn/page.flv"]


def test_restricted_live_without_fallback_is_explicit_error():
    api = build_api({"status_code": 4003110})
    with pytest.raises(UserLiveError, match="restreint"):
        api.get_live_url_candidates("123", user=None)


def test_sdk_resolution_helpers():
    assert _short_side("720x1280") == 720
    assert _short_side("1280x720") == 720
    assert _short_side("720p") is None
    assert _sdk_resolution('{"resolution":"540x960"}') == 540
    assert _sdk_resolution("pas du json") is None
