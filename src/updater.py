"""Mise à jour automatique d'une application portable.

Recette B : l'archive ZIP complète de la nouvelle version est téléchargée en
arrière-plan, vérifiée, puis un petit programme auxiliaire prend le relais à la
fermeture. Un exécutable en cours ne peut pas être écrasé sous Windows : le
helper attend la fin du processus, remplace les fichiers, relance l'application
et restaure l'ancienne version si le nouveau démarrage échoue.

Ce module ne fait que comparer, télécharger et préparer. Le remplacement des
fichiers appartient à `update-helper.exe`, qui doit vivre hors du dossier
remplacé : il est donc copié dans le dossier temporaire avant exécution.

Aucune donnée utilisateur n'est lue ni modifiée ici. Le dossier `data` est
déplacé intact par le helper, jamais réécrit.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from app_paths import application_dir, data_dir
from version import __version__

REPOSITORY = "Boitier13/BOITIER-TIKTOK"
#: Fichier que le client lit pour comparer les versions. Toute release doit le
#: contenir : sans lui, aucune mise à jour n'est possible.
MANIFEST_URL = f"https://github.com/{REPOSITORY}/releases/latest/download/latest.json"
ARCHIVE_URL = ("https://github.com/" + REPOSITORY
               + "/releases/download/v{version}/BOITIER-TIKTOK-LIVE-{version}-Windows-x64.zip")

#: GitHub redirige les téléchargements vers son stockage d'objets.
TRUSTED_HOSTS = frozenset({
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "github-releases.githubusercontent.com",
})
MAX_MANIFEST_BYTES = 256 * 1024
MAX_ARCHIVE_BYTES = 800 * 1024 * 1024
VERSION_PATTERN = re.compile(r"\d{1,4}(?:\.\d{1,4}){1,3}")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")

PENDING_MARKER = ".update-pending"
CONFIRMED_MARKER = ".update-ok"


class UpdateError(RuntimeError):
    """Cause compréhensible par l'utilisateur ; jamais d'URL signée ni de secret."""


# ------------------------------------------------------------------- versions
def parse_version(text: str) -> tuple[int, ...]:
    """``1.4.10`` devient ``(1, 4, 10)`` : la comparaison reste numérique."""
    if not isinstance(text, str) or not VERSION_PATTERN.fullmatch(text.strip()):
        raise UpdateError(f"Version illisible : {text!r}")
    return tuple(int(part) for part in text.strip().split("."))


def is_newer(candidate: str, current: str = __version__) -> bool:
    """Vrai seulement si ``candidate`` est strictement postérieure."""
    left, right = parse_version(candidate), parse_version(current)
    width = max(len(left), len(right))
    return left + (0,) * (width - len(left)) > right + (0,) * (width - len(right))


def current_version() -> str:
    return __version__


# ------------------------------------------------------------------- manifeste
def _trusted(url: str) -> bool:
    match = re.match(r"^https://([^/:]+)", url or "")
    return bool(match) and match[1].lower() in TRUSTED_HOSTS


def normalise_manifest(data) -> dict:
    """Valide le manifeste publié avant d'en faire quoi que ce soit."""
    if not isinstance(data, dict):
        raise UpdateError("Le manifeste de mise à jour n'est pas un objet JSON.")
    version = str(data.get("version", "")).strip()
    parse_version(version)  # lève une erreur explicite si le format est faux
    url = str(data.get("url", "")).strip()
    if not _trusted(url):
        raise UpdateError("L'adresse de l'archive ne vient pas de GitHub.")
    if not url.lower().endswith(".zip"):
        raise UpdateError("L'archive annoncée n'est pas un fichier ZIP.")
    checksum = str(data.get("sha256", "")).strip().lower()
    if not SHA256_PATTERN.fullmatch(checksum):
        raise UpdateError("L'empreinte de l'archive est absente ou invalide.")
    notes = data.get("notes")
    return {"version": version, "url": url, "sha256": checksum,
            "notes": notes.strip() if isinstance(notes, str) else ""}


def fetch_manifest(open_url=None, timeout: int = 20) -> dict | None:
    """Lit ``latest.json``. Retourne ``None`` si aucune version plus récente."""
    opener = open_url or urllib.request.urlopen
    request = urllib.request.Request(MANIFEST_URL, headers={
        "User-Agent": f"BOITIER-TIKTOK-LIVE/{__version__}",
        "Accept": "application/json",
    })
    try:
        with opener(request, timeout=timeout) as response:
            raw = response.read(MAX_MANIFEST_BYTES + 1)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise UpdateError("Impossible de contacter GitHub pour les mises à jour.") from exc
    if len(raw) > MAX_MANIFEST_BYTES:
        raise UpdateError("Le manifeste de mise à jour est anormalement volumineux.")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise UpdateError("Le manifeste de mise à jour est illisible.") from exc
    manifest = normalise_manifest(data)
    return manifest if is_newer(manifest["version"]) else None


# ---------------------------------------------------------------- téléchargement
def verify_sha256(path: Path, expected: str) -> bool:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == expected.lower()


def download(manifest: dict, folder: Path, on_progress=None, open_url=None,
             timeout: int = 60) -> Path:
    """Télécharge l'archive dans ``folder`` et vérifie son empreinte.

    L'archive n'est jamais utilisée avant d'avoir été entièrement vérifiée : un
    fichier corrompu est supprimé au lieu d'être installé.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"BOITIER-TIKTOK-LIVE-{manifest['version']}.zip"
    partial = target.with_suffix(".zip.part")
    opener = open_url or urllib.request.urlopen
    request = urllib.request.Request(manifest["url"], headers={
        "User-Agent": f"BOITIER-TIKTOK-LIVE/{__version__}"})
    received = 0
    try:
        with opener(request, timeout=timeout) as response, partial.open("wb") as handle:
            total = int(response.headers.get("Content-Length") or 0)
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                received += len(chunk)
                if received > MAX_ARCHIVE_BYTES:
                    raise UpdateError("L'archive annoncée est anormalement volumineuse.")
                handle.write(chunk)
                if on_progress and total > 0:
                    try:
                        on_progress(received / total)
                    except Exception:  # noqa: BLE001 - un affichage ne doit rien casser
                        pass
    except (urllib.error.URLError, OSError, ValueError) as exc:
        partial.unlink(missing_ok=True)
        raise UpdateError("Le téléchargement de la mise à jour a échoué.") from exc
    if not verify_sha256(partial, manifest["sha256"]):
        partial.unlink(missing_ok=True)
        raise UpdateError("L'archive téléchargée est corrompue : mise à jour annulée. "
                          "Réessayez plus tard.")
    partial.replace(target)
    return target


# ------------------------------------------------------------------- installation
def helper_path() -> Path:
    return application_dir() / "update-helper.exe"


def enabled() -> bool:
    """Désactivée depuis les sources : seules les versions livrées se mettent à jour."""
    if os.environ.get("BTL_NO_UPDATE"):
        return False
    return bool(getattr(sys, "frozen", False))


def markers(install_dir: Path | None = None) -> tuple[Path, Path]:
    folder = Path(install_dir) if install_dir else application_dir()
    return folder / PENDING_MARKER, folder / CONFIRMED_MARKER


def announce_success(install_dir: Path | None = None) -> str | None:
    """Confirme au helper que ce démarrage est réussi.

    Sans ce signal, le helper considère la nouvelle version comme défaillante et
    restaure l'ancienne. Retourne le message « relancé après mise à jour » à
    afficher une seule fois, ou ``None`` lors d'un démarrage ordinaire.
    """
    pending, confirmed = markers(install_dir)
    if not pending.exists():
        return None
    try:
        confirmed.write_text(__version__, encoding="utf-8")
        pending.unlink(missing_ok=True)
    except OSError:
        return None  # un dossier en lecture seule ne doit pas empêcher le démarrage
    return f"Application relancée après mise à jour · version {__version__}."


def launch_helper(archive: Path, install_dir: Path | None = None,
                  executable: str | None = None) -> None:
    """Copie le helper hors du dossier remplacé, puis l'exécute détaché.

    Le helper ne peut pas tourner depuis le dossier qu'il va remplacer : sous
    Windows, un fichier en cours d'exécution n'est pas écrasable.
    """
    source = helper_path()
    if not source.is_file():
        raise UpdateError("Le programme de mise à jour est absent de cette installation.")
    install = Path(install_dir) if install_dir else application_dir()
    executable = executable or Path(sys.executable).name
    staging = Path(tempfile.mkdtemp(prefix="btl-update-"))
    copy = staging / source.name
    shutil.copy2(source, copy)
    command = [str(copy), "--archive", str(archive), "--install", str(install),
               "--executable", executable, "--wait-pid", str(os.getpid()),
               "--log", str(staging / "mise-a-jour.log")]
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(command, close_fds=True, creationflags=flags,
                     cwd=str(staging), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def updates_folder() -> Path:
    return data_dir() / "updates"
