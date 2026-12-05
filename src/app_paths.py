"""Fichiers de l'application et données portables, indépendants de la machine."""
import os
import sys
from pathlib import Path


def application_dir():
    return (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[1])


def data_dir():
    override = os.environ.get("TIKTOK_RECORDER_DATA_DIR")
    return Path(override).expanduser().resolve() if override else application_dir() / "data"


def default_recordings_dir():
    """Dossier Vidéos de l'utilisateur : facile à retrouver depuis l'Explorateur.

    Si ce dossier n'existe pas (compte sans profil complet), on retombe sur le
    dossier de l'application afin de ne jamais viser un chemin invalide.
    """
    home = Path.home()
    for name in ("Videos", "Vidéos", "Videos"):
        candidate = home / name
        if candidate.is_dir():
            return candidate / "BOITIER TIKTOK LIVE"
    return application_dir() / "recordings"


def worker_command():
    if getattr(sys, "frozen", False):
        return [str(application_dir() / "recorder-worker.exe"), "--worker"]
    return [sys.executable, "-u", str(Path(__file__).with_name("recorder_worker.py"))]


def icon_path():
    """Icône de la fenêtre : fichier livré ou ressource embarquée par PyInstaller."""
    bundled = Path(getattr(sys, "_MEIPASS", application_dir())) / "assets" / "btl-icon.png"
    if bundled.exists():
        return bundled
    candidate = Path(__file__).resolve().parents[1] / "assets" / "btl-icon.png"
    return candidate if candidate.exists() else None
