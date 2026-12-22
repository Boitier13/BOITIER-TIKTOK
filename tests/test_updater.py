"""Mise à jour automatique : comparaison, téléchargement vérifié, remplacement.

Le remplacement de fichiers est testé pour de vrai : une fausse installation
est créée, une archive est appliquée, et le dossier `data` de l'utilisateur doit
en ressortir intact.
"""

import hashlib
import importlib.util
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import updater
from version import __version__

SPEC = importlib.util.spec_from_file_location("update_helper", ROOT / "packaging" / "update_helper.py")
update_helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(update_helper)


class FakeResponse:
    def __init__(self, chunks, headers=None):
        self._chunks = list(chunks)
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, _size=-1):
        return self._chunks.pop(0) if self._chunks else b""


def manifest_payload(version="1.4.7", url=None, sha256="0" * 64):
    return {"version": version,
            "url": url or f"https://github.com/Boitier13/BOITIER-TIKTOK/releases/download/"
                          f"v{version}/BOITIER-TIKTOK-LIVE-{version}-Windows-x64.zip",
            "sha256": sha256, "notes": "Nouveautés."}


# ------------------------------------------------------------------- versions
@pytest.mark.parametrize("candidate,current,expected", [
    ("1.4.10", "1.4.9", True),    # comparaison numérique, pas alphabétique
    ("1.5", "1.4.9", True),
    ("2.0.0", "1.99.99", True),
    ("1.4.6", "1.4.6", False),
    ("1.4.6.0", "1.4.6", False),  # même version, écriture différente
    ("1.4.5", "1.4.6", False),
])
def test_version_comparison_is_numeric(candidate, current, expected):
    assert updater.is_newer(candidate, current) is expected


@pytest.mark.parametrize("text", ["", "v1.4", "1", "1.4.x", "../1.4.6", "1.4.6.7.8"])
def test_invalid_versions_are_rejected(text):
    with pytest.raises(updater.UpdateError):
        updater.parse_version(text)


# ----------------------------------------------------------------- manifeste
def test_manifest_is_accepted_and_normalised():
    result = updater.normalise_manifest(manifest_payload())
    assert result["version"] == "1.4.7"
    assert result["sha256"] == "0" * 64
    assert result["notes"] == "Nouveautés."


@pytest.mark.parametrize("change", [
    {"version": "pas-une-version"},
    {"url": "http://github.com/x/BOITIER-TIKTOK-LIVE-1.4.7-Windows-x64.zip"},
    {"url": "https://exemple.invalid/BOITIER-TIKTOK-LIVE-1.4.7-Windows-x64.zip"},
    {"url": "https://github.com/x/archive.tar.gz"},
    {"sha256": ""},
    {"sha256": "abc"},
])
def test_hostile_manifests_are_refused(change):
    payload = manifest_payload()
    payload.update(change)
    with pytest.raises(updater.UpdateError):
        updater.normalise_manifest(payload)


def test_manifest_not_a_json_object_is_refused():
    with pytest.raises(updater.UpdateError):
        updater.normalise_manifest(["version"])


def test_same_version_offers_no_update():
    body = json.dumps(manifest_payload(version=__version__)).encode()
    assert updater.fetch_manifest(open_url=lambda *a, **k: FakeResponse([body])) is None


def test_newer_version_is_detected():
    body = json.dumps(manifest_payload(version="99.0.0")).encode()
    result = updater.fetch_manifest(open_url=lambda *a, **k: FakeResponse([body]))
    assert result["version"] == "99.0.0"


def test_network_failure_is_explained():
    def refuse(*_args, **_kwargs):
        raise OSError("réseau indisponible")

    with pytest.raises(updater.UpdateError) as error:
        updater.fetch_manifest(open_url=refuse)
    assert "GitHub" in str(error.value)


# -------------------------------------------------------------- téléchargement
def test_download_verifies_the_checksum(tmp_path):
    content = b"archive factice" * 1000
    manifest = {"version": "1.4.7", "url": "https://github.com/x.zip",
                "sha256": hashlib.sha256(content).hexdigest()}
    chunks = [content[i:i + 100] for i in range(0, len(content), 100)]
    opener = lambda *a, **k: FakeResponse(chunks, {"Content-Length": str(len(content))})  # noqa: E731
    seen = []
    path = updater.download(manifest, tmp_path, on_progress=seen.append, open_url=opener)
    assert path.is_file() and path.read_bytes() == content
    assert seen and seen[-1] == 1.0  # progression rapportée jusqu'au bout


def test_corrupted_download_is_deleted(tmp_path):
    manifest = {"version": "1.4.7", "url": "https://github.com/x.zip", "sha256": "0" * 64}
    opener = lambda *a, **k: FakeResponse([b"mauvais contenu"])  # noqa: E731
    with pytest.raises(updater.UpdateError) as error:
        updater.download(manifest, tmp_path, open_url=opener)
    assert "corrompue" in str(error.value)
    assert not list(Path(tmp_path).glob("*.zip*"))  # rien n'est laissé derrière


def test_progress_callback_failure_does_not_break_download(tmp_path):
    content = b"x" * 500
    manifest = {"version": "1.4.7", "url": "https://github.com/x.zip",
                "sha256": hashlib.sha256(content).hexdigest()}

    def broken(_value):
        raise RuntimeError("affichage cassé")

    opener = lambda *a, **k: FakeResponse([content])  # noqa: E731
    path = updater.download(manifest, tmp_path, on_progress=broken, open_url=opener)
    assert path.is_file()


# ------------------------------------------------------------------- activation
def test_updates_are_disabled_outside_a_built_application(monkeypatch):
    monkeypatch.delenv("BTL_NO_UPDATE", raising=False)
    monkeypatch.setattr(updater.sys, "frozen", False, raising=False)
    assert updater.enabled() is False


def test_updates_can_be_disabled_explicitly(monkeypatch):
    monkeypatch.setenv("BTL_NO_UPDATE", "1")
    monkeypatch.setattr(updater.sys, "frozen", True, raising=False)
    assert updater.enabled() is False


def test_updates_are_enabled_in_a_built_application(monkeypatch):
    monkeypatch.delenv("BTL_NO_UPDATE", raising=False)
    monkeypatch.setattr(updater.sys, "frozen", True, raising=False)
    assert updater.enabled() is True


# ------------------------------------------------------------------ confirmation
def test_startup_confirms_only_after_a_real_update(tmp_path):
    assert updater.announce_success(tmp_path) is None  # démarrage ordinaire
    (tmp_path / updater.PENDING_MARKER).write_text("1", encoding="utf-8")
    message = updater.announce_success(tmp_path)
    assert message and __version__ in message
    assert (tmp_path / updater.CONFIRMED_MARKER).is_file()
    assert not (tmp_path / updater.PENDING_MARKER).exists()


# --------------------------------------------------------- remplacement réel
def make_installation(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "BOITIER TIKTOK LIVE.exe").write_bytes(b"ancienne version")
    recordings = folder / "data" / "recordings"
    recordings.mkdir(parents=True)
    (recordings / "video.mp4").write_bytes(b"VIDEO IMPORTANTE")
    (folder / "data" / "cookies.local.json").write_text('{"sessionid_ss": "x"}', encoding="utf-8")
    return folder


def make_archive(path: Path, version="1.4.7"):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("BOITIER-TIKTOK-LIVE/BOITIER TIKTOK LIVE.exe", f"nouvelle {version}")
        bundle.writestr("BOITIER-TIKTOK-LIVE/update-helper.exe", "helper")
        bundle.writestr("BOITIER-TIKTOK-LIVE/_internal/base_library.zip", "peu importe")
    return path


def test_apply_keeps_user_data_intact(tmp_path):
    install = make_installation(tmp_path / "BOITIER-TIKTOK-LIVE")
    archive = make_archive(tmp_path / "maj.zip")
    log = []
    old = update_helper.apply(archive, install, "BOITIER TIKTOK LIVE.exe", log.append)

    assert (install / "BOITIER TIKTOK LIVE.exe").read_text() == "nouvelle 1.4.7"
    assert (install / "data" / "recordings" / "video.mp4").read_bytes() == b"VIDEO IMPORTANTE"
    assert (install / "data" / "cookies.local.json").is_file()
    assert old.is_dir() and (old / "BOITIER TIKTOK LIVE.exe").read_bytes() == b"ancienne version"
    assert not (old / "data").exists()  # les données ont suivi, pas dupliquées
    assert any("data" in line for line in log)


def test_apply_never_overwrites_an_existing_backup(tmp_path):
    install = make_installation(tmp_path / "BOITIER-TIKTOK-LIVE")
    backup = tmp_path / "BOITIER-TIKTOK-LIVE.old"
    backup.mkdir()
    (backup / "temoignage.txt").write_text("sauvegarde précédente", encoding="utf-8")
    archive = make_archive(tmp_path / "maj.zip")
    old = update_helper.apply(archive, install, "BOITIER TIKTOK LIVE.exe", lambda _m: None)
    assert old != backup
    assert (backup / "temoignage.txt").read_text(encoding="utf-8") == "sauvegarde précédente"


def test_extract_refuses_paths_outside_the_folder(tmp_path):
    archive = tmp_path / "piege.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("../../evil.txt", "x")
    with pytest.raises(RuntimeError):
        update_helper.extract(archive, tmp_path / "sortie")


def test_rollback_restores_the_previous_version(tmp_path, monkeypatch):
    install = make_installation(tmp_path / "BOITIER-TIKTOK-LIVE")
    archive = make_archive(tmp_path / "maj.zip")
    old = update_helper.apply(archive, install, "BOITIER TIKTOK LIVE.exe", lambda _m: None)
    launched = []
    monkeypatch.setattr(update_helper, "launch", lambda folder, exe: launched.append(folder))
    update_helper.rollback(install, old, "BOITIER TIKTOK LIVE.exe", lambda _m: None)
    assert (install / "BOITIER TIKTOK LIVE.exe").read_bytes() == b"ancienne version"
    assert launched == [install]
    # Un retour arrière ne doit jamais faire disparaître les données utilisateur.
    assert (install / "data" / "recordings" / "video.mp4").read_bytes() == b"VIDEO IMPORTANTE"
    assert (install / "data" / "cookies.local.json").is_file()


# ------------------------------------------------- orchestration complète du helper
class FakeProcess:
    def __init__(self, alive=True):
        self.alive = alive

    def poll(self):
        return None if self.alive else 0

    def kill(self):
        self.alive = False


def run_helper(tmp_path, monkeypatch, confirm):
    install = make_installation(tmp_path / "BOITIER-TIKTOK-LIVE")
    archive = make_archive(tmp_path / "maj.zip")
    launched = []

    def fake_launch(folder, executable):
        launched.append(folder)
        if confirm:
            (folder / update_helper.CONFIRMED_MARKER).write_text("1", encoding="utf-8")
        return FakeProcess(alive=confirm)

    monkeypatch.setattr(update_helper, "launch", fake_launch)
    code = update_helper.main(["--archive", str(archive), "--install", str(install),
                               "--executable", "BOITIER TIKTOK LIVE.exe",
                               "--wait-pid", "0", "--log", str(tmp_path / "journal.txt")])
    return code, install, launched, tmp_path / "journal.txt"


def test_helper_finishes_by_removing_the_old_version(tmp_path, monkeypatch):
    code, install, launched, journal = run_helper(tmp_path, monkeypatch, confirm=True)
    assert code == 0
    assert (install / "BOITIER TIKTOK LIVE.exe").read_text() == "nouvelle 1.4.7"
    assert (install / "data" / "recordings" / "video.mp4").is_file()
    assert not list(tmp_path.glob("BOITIER-TIKTOK-LIVE.old"))  # ancienne version effacée
    assert launched == [install]


def test_helper_restores_everything_when_the_new_version_does_not_start(tmp_path, monkeypatch):
    code, install, launched, journal = run_helper(tmp_path, monkeypatch, confirm=False)
    assert code == 1
    assert (install / "BOITIER TIKTOK LIVE.exe").read_bytes() == b"ancienne version"
    assert (install / "data" / "recordings" / "video.mp4").read_bytes() == b"VIDEO IMPORTANTE"
    assert "retour" in journal.read_text(encoding="utf-8").lower()
