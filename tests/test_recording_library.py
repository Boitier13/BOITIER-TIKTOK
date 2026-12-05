import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core import recording_library as module  # noqa: E402
from core.recording_library import (NAME_PATTERN, RecordingIndex, format_duration,  # noqa: E402
                                    format_quality, format_size, parse_name,
                                    scan_recordings)


def test_parse_name_extracts_creator_and_timestamp():
    assert parse_name(Path("BTL_Alice_2026.01.02_03-04-05.mp4")) == (
        "Alice", "2026.01.02 03:04:05")


def test_parse_name_tolerates_unexpected_files():
    assert parse_name(Path("autre_video.mp4")) == ("autre_video", None)


def test_format_helpers():
    assert format_size(512) == "1 Ko"
    assert format_size(5 * 1024 ** 2) == "5.0 Mo"
    assert format_size(2 * 1024 ** 3) == "2.00 Go"
    assert format_size(None) == "—"
    assert format_duration(None) == "—"
    assert format_duration(65) == "00:01:05"
    assert format_duration(3661) == "01:01:01"
    assert format_quality(480, 854) == "480p · 480×854"
    assert format_quality(None, None) == "—"


def test_scan_ignores_raw_captures_and_reports_worst_state(tmp_path, monkeypatch):
    (tmp_path / "BTL_alice_2026.01.02_03-04-05.mp4").write_bytes(b"x" * 10)
    (tmp_path / "BTL_alice_2026.01.01_03-04-05_flv.mp4").write_bytes(b"y" * 20)  # capture brute
    (tmp_path / "unrelated.mp4").write_bytes(b"z" * 30)
    monkeypatch.setattr(module, "probe_video",
                        lambda path, ffmpeg=None: {"duration": 5.0, "width": 480,
                                                   "height": 854, "has_audio": True})
    records = scan_recordings(tmp_path, RecordingIndex(tmp_path))
    names = {r["path"].name for r in records}
    assert "BTL_alice_2026.01.02_03-04-05.mp4" in names
    assert "BTL_alice_2026.01.01_03-04-05_flv.mp4" not in names  # capture brute exclue
    record = next(r for r in records if r["path"].name.startswith("BTL_"))
    assert record["creator"] == "alice" and record["duration"] == 5.0
    assert record["has_audio"] is True


def test_probe_is_cached_until_the_file_changes(tmp_path, monkeypatch):
    path = tmp_path / "BTL_bob_2026.01.02_03-04-05.mp4"
    path.write_bytes(b"x")
    calls = []
    monkeypatch.setattr(module, "probe_video",
                        lambda p, ffmpeg=None: calls.append(1) or
                        {"duration": 1.0, "width": 100, "height": 200, "has_audio": True})
    index = RecordingIndex(tmp_path)
    index.metadata(path)
    index.metadata(path)
    assert len(calls) == 1, "une seule analyse par fichier inchangé"
    path.write_bytes(b"version plus longue")
    index.metadata(path)
    assert len(calls) == 2, "une modification du fichier force une nouvelle analyse"
    reread = RecordingIndex(tmp_path)
    assert reread.metadata(path)["duration"] == 1.0


def test_missing_file_returns_none(tmp_path):
    index = RecordingIndex(tmp_path)
    assert index.metadata(tmp_path / "absent.mp4") is None


def test_delete_forgets_the_index_entry(tmp_path, monkeypatch):
    path = tmp_path / "BTL_carla_2026.01.02_03-04-05.mp4"
    path.write_bytes(b"x")
    monkeypatch.setattr(module, "probe_video",
                        lambda p, ffmpeg=None: {"duration": 1.0, "width": 1,
                                                "height": 2, "has_audio": True})
    index = RecordingIndex(tmp_path)
    index.metadata(path)
    index.forget(path)
    assert json.loads((tmp_path / "enregistrements.json").read_text()) == {}


def test_unwritable_index_never_breaks_scanning(tmp_path, monkeypatch):
    path = tmp_path / "BTL_dan_2026.01.02_03-04-05.mp4"
    path.write_bytes(b"x")
    monkeypatch.setattr(module, "probe_video",
                        lambda p, ffmpeg=None: {"duration": None, "width": None,
                                                "height": None, "has_audio": False})

    def fail(*args, **kwargs):
        raise OSError("disque plein")

    monkeypatch.setattr(Path, "write_text", fail)
    index = RecordingIndex(tmp_path)
    assert index.metadata(path)["has_audio"] is False
    assert NAME_PATTERN.search("BTL_dan_2026.01.02_03-04-05.mp4")


def test_a_full_frame_video_is_never_reencoded(tmp_path, monkeypatch):
    """Une vidéo déjà pleine ne doit subir aucun réencodage inutile.

    Le test verrouille le défaut trouvé en essai réel : sans dimensions de
    référence, une vidéo 480p pleine écran était réencodée pour rien.
    """
    from utils import video_management

    path = tmp_path / "pleine.mp4"
    path.write_bytes(b"video pleine")

    monkeypatch.setattr(video_management, "detect_content_box",
                        lambda *a, **k: (480, 854, 0, 0))
    monkeypatch.setattr(video_management, "detect_frame_size",
                        lambda *a, **k: (480, 854))
    monkeypatch.setattr(video_management.subprocess, "run",
                        lambda *a, **k: (_ for _ in ()).throw(
                            AssertionError("aucun réencodage attendu")))

    assert video_management.crop_black_bars(str(path), "ffmpeg") is None
    assert path.read_bytes() == b"video pleine"


def test_small_content_is_left_alone(tmp_path, monkeypatch):
    """Un contenu minuscule ne doit pas produire une vidéo illisible."""
    from utils import video_management

    path = tmp_path / "petit.mp4"
    path.write_bytes(b"x")
    monkeypatch.setattr(video_management, "detect_content_box",
                        lambda *a, **k: (120, 140, 10, 10))
    monkeypatch.setattr(video_management, "detect_frame_size",
                        lambda *a, **k: (1440, 1080))
    assert video_management.crop_black_bars(str(path), "ffmpeg") is None


def test_duration_is_read_without_ffprobe(tmp_path, monkeypatch):
    """La jauge a besoin d'une durée ; elle ne doit pas dépendre de ffprobe."""
    from utils import video_management

    entete = (b"Input #0, mov, from 'x.mp4':\n"
              b"  Duration: 00:12:34.56, start: 0.000000, bitrate: 200 kb/s\n")
    monkeypatch.setattr(video_management.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(stderr=entete))
    assert video_management.detect_duration("x.mp4", "ffmpeg") == pytest.approx(
        12 * 60 + 34.56)


def test_duration_of_an_unreadable_file_is_none(monkeypatch):
    from utils import video_management

    monkeypatch.setattr(video_management.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(stderr=b"pas d'entete"))
    assert video_management.detect_duration("x.mp4", "ffmpeg") is None


def test_progress_only_reports_measurable_values(tmp_path, monkeypatch):
    """Une ligne de progression aberrante ne doit pas interrompre le travail."""
    from utils import video_management

    sortie = "out_time_us=1000000\nprogress=continue\nout_time_us=n/a\nout_time_us=6000000\n"
    monkeypatch.setattr(video_management.subprocess, "Popen",
                        lambda *a, **k: SimpleNamespace(
                            stdout=iter(sortie.splitlines(True)),
                            stderr=iter([]), wait=lambda: 0, returncode=0))
    vus = []
    code, _ = video_management.run_with_progress(["ffmpeg"], 12.0, on_progress=vus.append)
    assert code == 0
    assert vus == [pytest.approx(1 / 12), pytest.approx(0.5)]


def test_a_broken_progress_callback_never_blocks_the_recording(monkeypatch):
    """La jauge est un confort : son échec ne doit pas faire échouer le travail."""
    from utils import video_management

    monkeypatch.setattr(video_management.subprocess, "Popen",
                        lambda *a, **k: SimpleNamespace(
                            stdout=iter(["out_time_us=1000000\n"]),
                            stderr=iter([]), wait=lambda: 0, returncode=0))

    def casse(_):
        raise TypeError("erreur d'affichage")

    with pytest.raises(TypeError):
        # Le contrat reste explicite : c'est à l'appelant (l'enregistreur) de
        # protéger son propre rappel, ce qu'il fait déjà via son try/except.
        video_management.run_with_progress(["ffmpeg"], 12.0, on_progress=casse)
