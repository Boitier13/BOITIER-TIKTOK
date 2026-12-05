"""Un enregistrement isolé, piloté par du JSON ligne par ligne sur stdin.

La première ligne contient les options et la racine d'installation. Les cookies
sont chargés dans ce processus, jamais envoyés par IPC. Les lignes suivantes
``{"command": "stop"}`` (ou la fin de stdin) demandent un arrêt propre.
"""

import contextlib
import json
import logging
import math
import sys
import threading
import time
from pathlib import Path


TERMINAL_STATES = {"finished", "error"}
STATES = {"connecting", "recording", "finalizing", "finished", "error", "stopping"}
OPTION_KEYS = {"root_dir", "target", "output", "duration", "quality",
               "crop_black_bars"}


def sanitize_event(event):
    """Ne laisse passer que des événements d'affichage neutres."""
    from gui_backend import safe_message

    if not isinstance(event, dict) or event.get("type") not in ("state", "log"):
        return None
    result = {"type": event["type"], "message": safe_message(event.get("message", ""))}
    if event["type"] == "state":
        state = event.get("state")
        if state not in STATES:
            return None
        result["state"] = state
        if state == "finalizing" and "progress" in event:
            value = event["progress"]
            result["progress"] = (float(value) if isinstance(value, (int, float))
                                  and not isinstance(value, bool)
                                  and math.isfinite(value) and 0 <= value <= 1 else None)
    if isinstance(event.get("path"), str):
        result["path"] = event["path"]
    return result


def run_worker(stdin, stdout, job_factory=None, poll_interval=0.05):
    """Cycle de vie IPC ; flux et fabrique injectables pour les tests hors réseau."""
    if job_factory is None:
        from gui_backend import RecorderJob
        job_factory = RecorderJob
    lock = threading.RLock()
    terminal = None
    channel_broken = False
    stopped = False
    job = None

    def request_stop():
        nonlocal stopped
        with lock:
            if stopped:
                return
            stopped = True
            current = job
        if current is not None:
            current.stop()

    def send(event):
        nonlocal terminal, channel_broken
        clean = sanitize_event(event)
        if clean is None:
            return
        broken = False
        with lock:
            if channel_broken or terminal is not None:
                return
            if clean.get("state") in TERMINAL_STATES:
                terminal = clean["state"]
            try:
                stdout.write(json.dumps(clean, ensure_ascii=True) + "\n")
                stdout.flush()
            except (OSError, ValueError):
                channel_broken = broken = True
        if broken:
            request_stop()

    def commands():
        try:
            while True:
                line = stdin.readline(4097)
                if not line:
                    break
                if len(line) > 4096:
                    continue
                try:
                    value = json.loads(line)
                except ValueError:
                    continue
                if isinstance(value, dict) and value.get("command") == "stop":
                    request_stop()
        finally:
            request_stop()

    try:
        line = stdin.readline(32769)
        if not line or len(line) > 32768:
            raise ValueError("Le processus d'enregistrement n'a reçu aucune option.")
        options = json.loads(line)
        if not isinstance(options, dict) or set(options) - OPTION_KEYS:
            raise ValueError("Le processus d'enregistrement a reçu des options invalides.")
        root = options.pop("root_dir", str(Path(__file__).resolve().parents[1]))
        job = job_factory(root, send)
        job.start(**options)
        threading.Thread(target=commands, name="Commandes enregistrement",
                         daemon=True).start()
        while job.is_running:
            time.sleep(poll_interval)
        if terminal is None:
            send({"type": "state", "state": "finished" if stopped else "error",
                  "message": "Arrêté. La vidéo a été sauvegardée." if stopped
                  else "Le processus d'enregistrement s'est terminé sans résultat."})
    except Exception as exc:
        send({"type": "state", "state": "error", "message": str(exc)})
        request_stop()
        while job is not None and job.is_running:
            time.sleep(poll_interval)
    return 0 if terminal == "finished" else 1


def main():
    wire = sys.stdout
    # Seul le JSON nettoyé utilise stdout : les journaux concurrents ne doivent
    # pas se mélanger entre plusieurs processus.
    with contextlib.redirect_stdout(sys.stderr):
        from gui_backend import RecorderJob
        logger = logging.getLogger("logger")
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        return run_worker(sys.stdin, wire, RecorderJob)


if __name__ == "__main__":
    raise SystemExit(main())
