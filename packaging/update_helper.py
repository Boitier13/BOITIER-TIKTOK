"""Remplace les fichiers de l'application après sa fermeture, puis la relance.

Programme autonome, compilé séparément en un seul exécutable : il est copié
dans le dossier temporaire avant d'être lancé, car il ne peut pas tourner
depuis le dossier qu'il va remplacer — sous Windows, un exécutable en cours
n'est pas écrasable.

Déroulé :

1. attendre la fin du processus principal ;
2. décompresser la nouvelle version à côté ;
3. y déplacer le dossier ``data`` **intact** (aucune écriture dedans) ;
4. renommer l'ancienne version en ``.old``, installer la neuve ;
5. lancer la nouvelle version et attendre son signal de démarrage réussi ;
6. en cas d'échec, restaurer l'ancienne version et la relancer.

Aucune connexion réseau : l'archive est déjà téléchargée et vérifiée.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

WAIT_FOR_CLOSE_SECONDS = 300
WAIT_FOR_START_SECONDS = 180
PENDING_MARKER = ".update-pending"
CONFIRMED_MARKER = ".update-ok"


def _logger(path: Path):
    def log(message: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} - {message}\n"
        try:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass
    return log


def wait_for_process(pid: int, timeout: float = WAIT_FOR_CLOSE_SECONDS) -> None:
    """Attend la fermeture de l'application principale."""
    if os.name != "nt" or pid <= 0:
        return
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    synchronize = 0x00100000
    handle = kernel32.OpenProcess(synchronize, False, pid)
    if not handle:
        return  # processus déjà terminé
    try:
        kernel32.WaitForSingleObject(ctypes.c_void_p(handle), int(timeout * 1000))
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def extract(archive: Path, destination: Path) -> Path:
    """Décompresse l'archive et retourne le dossier racine qu'elle contient."""
    destination.mkdir(parents=True, exist_ok=True)
    base = destination.resolve()
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            resolved = (destination / entry.filename).resolve()
            if base != resolved and base not in resolved.parents:
                raise RuntimeError("archive suspecte : chemin hors du dossier cible")
        bundle.extractall(destination)
    roots = [item for item in destination.iterdir() if item.is_dir()]
    files = [item for item in destination.iterdir() if item.is_file()]
    if len(roots) == 1 and not files:
        return roots[0]
    return destination


def _unique(path: Path) -> Path:
    """Nom libre pour ne jamais écraser une sauvegarde existante."""
    if not path.exists():
        return path
    for index in range(1, 100):
        candidate = path.with_name(f"{path.name}-{index}")
        if not candidate.exists():
            return candidate
    return path.with_name(f"{path.name}-{int(time.time())}")


def apply(archive: Path, install: Path, executable: str, log) -> Path:
    """Remplace l'installation et retourne le dossier de l'ancienne version."""
    staging = Path(_unique(install.with_name(install.name + ".new")))
    log(f"Décompression de {archive.name} vers {staging.name}")
    root = extract(archive, staging)

    old_data = install / "data"
    if old_data.is_dir():
        # Déplacement, jamais copie ni réécriture : les données restent intactes.
        shutil.move(str(old_data), str(root / "data"))
        log("Dossier data déplacé intact vers la nouvelle version.")

    old = Path(_unique(install.with_name(install.name + ".old")))
    install.rename(old)
    log(f"Ancienne version conservée dans {old.name}")
    root.rename(install)
    shutil.rmtree(staging, ignore_errors=True)
    return old


def launch(install: Path, executable: str) -> subprocess.Popen:
    target = install / executable
    if not target.is_file():
        raise RuntimeError(f"{executable} est absent de la nouvelle version")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    return subprocess.Popen([str(target)], cwd=str(install), creationflags=flags,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


def wait_for_confirmation(install: Path, process, timeout: float = WAIT_FOR_START_SECONDS) -> bool:
    """La nouvelle version écrit un marqueur dès que son interface est prête."""
    marker = install / CONFIRMED_MARKER
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if marker.is_file():
            return True
        if process.poll() is not None:
            return marker.is_file()
        time.sleep(0.5)
    return False


def rollback(install: Path, old: Path, executable: str, log) -> None:
    broken = Path(_unique(install.with_name(install.name + "-installation-ratee")))
    # Les données ont suivi la nouvelle version : elles doivent revenir avec
    # l'ancienne, sinon un retour arrière les perdrait.
    data = install / "data"
    if data.is_dir():
        try:
            shutil.move(str(data), str(old / "data"))
            log("Données replacées dans l'ancienne version.")
        except OSError as exc:
            log(f"Données non replacées : {exc}")
    try:
        install.rename(broken)
        log("Nouvelle version déplacée dans " + broken.name)
    except OSError as exc:
        log(f"Déplacement impossible : {exc}")
    old.rename(install)
    log("Ancienne version restaurée.")
    try:
        launch(install, executable)
        log("Ancienne version relancée.")
    except OSError as exc:
        log(f"Relance de l'ancienne version impossible : {exc}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Remplacement différé d'une application portable")
    parser.add_argument("--archive", required=True)
    parser.add_argument("--install", required=True)
    parser.add_argument("--executable", required=True)
    parser.add_argument("--wait-pid", type=int, default=0)
    parser.add_argument("--log", default="")
    options = parser.parse_args(argv)

    archive = Path(options.archive)
    install = Path(options.install)
    log_file = Path(options.log) if options.log else Path(os.environ.get("TEMP", ".")) / "btl-update.log"
    log = _logger(log_file)

    log(f"Mise à jour vers {archive.name} ; application à remplacer : {install}")
    wait_for_process(options.wait_pid)
    log("Application fermée, remplacement en cours.")

    try:
        old = apply(archive, install, options.executable, log)
    except Exception as exc:  # noqa: BLE001 - le helper ne doit jamais rester bloqué
        log(f"Échec du remplacement : {exc}")
        try:
            if install.is_dir() and not (install / options.executable).is_file():
                launch(install, options.executable)
        except OSError:
            pass
        return 1

    (install / PENDING_MARKER).write_text("1", encoding="utf-8")
    try:
        process = launch(install, options.executable)
    except OSError as exc:
        log(f"Lancement impossible : {exc}")
        rollback(install, old, options.executable, log)
        return 1

    if wait_for_confirmation(install, process):
        (install / CONFIRMED_MARKER).unlink(missing_ok=True)
        (install / PENDING_MARKER).unlink(missing_ok=True)
        shutil.rmtree(old, ignore_errors=True)
        log("Nouvelle version démarrée : ancienne version supprimée.")
    else:
        log("La nouvelle version n'a pas démarré : retour à l'ancienne.")
        try:
            process.kill()
        except OSError:
            pass
        rollback(install, old, options.executable, log)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
