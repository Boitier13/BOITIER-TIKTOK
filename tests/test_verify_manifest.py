"""Le garde-fou de publication doit refuser un manifeste incohérent.

C'est lui qui empêche une release sans fichier de comparaison, ou avec une
empreinte qui ne correspond pas à l'archive : il doit échouer, pas avertir.
"""

import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("verify_manifest", ROOT / "tools" / "verify_manifest.py")
verify_manifest = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify_manifest)
VERSION = verify_manifest.VERSION


def make_release(tmp_path, **overrides):
    archive = tmp_path / f"BOITIER-TIKTOK-LIVE-{VERSION}-Windows-x64.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("BOITIER-TIKTOK-LIVE/BOITIER TIKTOK LIVE.exe", "binaire")
    manifest = {
        "version": VERSION,
        "url": ("https://github.com/Boitier13/BOITIER-TIKTOK/releases/download/"
                f"v{VERSION}/{archive.name}"),
        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "notes": "Nouveautés.",
    }
    manifest.update(overrides)
    path = tmp_path / "latest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path, archive


def test_coherent_manifest_is_accepted(tmp_path):
    path, archive = make_release(tmp_path)
    assert verify_manifest.verify(path, archive)["version"] == VERSION


def test_manifest_describing_another_archive_is_refused(tmp_path):
    path, archive = make_release(tmp_path, sha256="0" * 64)
    with pytest.raises(SystemExit) as error:
        verify_manifest.verify(path, archive)
    assert "empreinte" in str(error.value)


def test_manifest_with_wrong_version_is_refused(tmp_path):
    path, archive = make_release(tmp_path, version="0.0.1")
    with pytest.raises(SystemExit):
        verify_manifest.verify(path, archive)


def test_manifest_pointing_elsewhere_is_refused(tmp_path):
    path, archive = make_release(tmp_path, url="https://exemple.invalid/autre.zip")
    with pytest.raises(SystemExit):
        verify_manifest.verify(path, archive)


def test_missing_manifest_blocks_the_release(tmp_path):
    with pytest.raises(SystemExit) as error:
        verify_manifest.verify(tmp_path / "latest.json", tmp_path / "x.zip")
    assert "latest.json" in str(error.value)


def test_readable_message_without_traceback(tmp_path):
    path, archive = make_release(tmp_path, sha256="a" * 64)
    with pytest.raises(SystemExit) as error:
        verify_manifest.verify(path, archive)
    assert "manifeste de mise à jour invalide" in str(error.value)
