"""Enregistrements simultanés : un processus Windows indépendant par créateur.

Aucune limite n'est imposée par le logiciel. Chaque session possède son propre
processus : un incident sur l'une n'interrompt ni ne ralentit les autres.
"""

import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from gui_backend import parse_target, safe_message
from app_paths import worker_command

TERMINAL_STATES = {"finished", "error"}
STATES = {"connecting", "recording", "finalizing", "finished", "error", "stopping"}


class ProcessRecorderJob:
    """Adaptateur processus d'un enregistrement ; aucune donnée de connexion dans les tubes."""

    def __init__(self, root_dir, on_event):
        self.root_dir = Path(root_dir).resolve()
        self.on_event = on_event
        self.process = None
        self.reader = None
        self._terminal = False
        self._write_lock = threading.Lock()

    @property
    def is_running(self):
        return self.process is not None and (
            self.process.poll() is None or
            (self.reader is not None and self.reader.is_alive()))

    def _emit(self, event):
        if self._terminal:
            return
        if event.get("type") == "state" and event.get("state") in TERMINAL_STATES:
            self._terminal = True
        self.on_event(event)

    def _read(self):
        try:
            for line in self.process.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue  # Jamais de texte brut renvoyé à l'interface.
                if isinstance(event, dict):
                    self._emit(event)
            code = self.process.wait()
            if not self._terminal:
                self._emit({"type": "state", "state": "error",
                            "message": f"Le processus d'enregistrement s'est arrêté (code {code})."})
        except Exception:
            self._emit({"type": "state", "state": "error",
                        "message": "La communication avec l'enregistrement a été interrompue."})
        finally:
            for stream in (self.process.stdin, self.process.stdout):
                if stream:
                    try:
                        stream.close()
                    except OSError:
                        pass

    def start(self, target, output, duration=0, quality="480p", crop_black_bars=False):
        environment = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1")
        self.process = subprocess.Popen(
            worker_command(), cwd=str(self.root_dir),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", bufsize=1, env=environment,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        self.reader = threading.Thread(target=self._read, name="Événements enregistrement",
                                       daemon=True)
        options = {"root_dir": str(self.root_dir), "target": target,
                   "output": str(output), "duration": duration, "quality": quality,
                   "crop_black_bars": bool(crop_black_bars)}
        try:
            self.reader.start()
            with self._write_lock:
                self.process.stdin.write(json.dumps(options, ensure_ascii=True) + "\n")
                self.process.stdin.flush()
        except Exception:
            with self._write_lock:
                try:
                    self.process.stdin.close()
                except (OSError, ValueError):
                    pass
            raise

    def stop(self):
        if self.process is None:
            return
        with self._write_lock:
            try:
                self.process.stdin.write('{"command":"stop"}\n')
                self.process.stdin.flush()
            except (OSError, ValueError):
                pass


class MultiRecorder:
    def __init__(self, root_dir, on_event, job_factory=None):
        self.root_dir = Path(root_dir).resolve()
        self.on_event = on_event
        self.job_factory = job_factory or ProcessRecorderJob
        self._lock = threading.RLock()
        self._jobs = {}
        self._stopping_all = False

    @property
    def active_count(self):
        with self._lock:
            return sum(bool(r["slot"]) for r in self._jobs.values())

    @property
    def is_running(self):
        with self._lock:
            return any(r["slot"] for r in self._jobs.values())

    def _emit(self, record, event):
        tagged = dict(event, creator=record["creator"], session_id=record["session_id"])
        if "message" in tagged:
            tagged["message"] = safe_message(tagged["message"])
        try:
            self.on_event(tagged)
        except Exception:
            pass  # Une erreur d'affichage n'interrompt jamais un enregistrement.

    def _receive(self, creator, session_id, event):
        with self._lock:
            record = self._jobs.get(creator)
            if record is None or record["session_id"] != session_id or record["terminal"]:
                return
            if not isinstance(event, dict) or event.get("type") not in ("state", "log"):
                return
            if event["type"] == "state":
                state = event.get("state")
                if state not in STATES:
                    return
                if state == "recording" and record["state"] != "recording":
                    record["started_at"] = time.monotonic()
                    record["ended_at"] = None
                elif state == "connecting":
                    record["started_at"] = None
                    record["ended_at"] = None
                elif state in ("finalizing", "stopping", "finished", "error"):
                    if record["started_at"] is not None and record["ended_at"] is None:
                        record["ended_at"] = time.monotonic()
                record["progress"] = event.get("progress") if state == "finalizing" else None
                record["state"] = state
                record["message"] = safe_message(event.get("message", ""))
                if state in TERMINAL_STATES:
                    record["terminal"] = True
            self._emit(record, event)

    def start(self, target, output, duration=0, quality="480p", crop_black_bars=False):
        creator = parse_target(target)[0].lower()
        try:
            duration = int(duration)
        except (TypeError, ValueError) as exc:
            raise ValueError("La durée doit être un nombre entier de secondes.") from exc
        if duration < 0:
            raise ValueError("La durée doit être zéro ou plus.")
        if not str(output).strip():
            raise ValueError("Choisissez un dossier pour les enregistrements.")
        folder = Path(output).expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        with self._lock:
            old = self._jobs.get(creator)
            if old and old["slot"]:
                raise ValueError(f"@{creator} est déjà en cours d'enregistrement.")
            record = {"creator": creator, "session_id": uuid.uuid4().hex,
                      "state": "connecting", "started_at": None, "ended_at": None,
                      "slot": False, "job": None, "terminal": False,
                      "stop_requested": False, "progress": None, "message": "",
                      "options": {"target": creator, "output": str(folder),
                                  "duration": duration, "quality": quality,
                                  "crop_black_bars": bool(crop_black_bars)}}
            self._jobs[creator] = record
            self._launch(record)
        return creator

    def _launch(self, record):
        record["slot"] = True
        creator, session_id = record["creator"], record["session_id"]
        callback = lambda event, c=creator, s=session_id: self._receive(c, s, event)
        try:
            job = self.job_factory(self.root_dir, callback)
            record["job"] = job
            if record["stop_requested"]:
                record.update(slot=False, job=None)
                return
            job.start(**record["options"])
            if record["stop_requested"]:
                job.stop()
        except Exception as exc:
            self._receive(creator, session_id,
                          {"type": "state", "state": "error", "message": str(exc)})
            if record["job"] is None or not record["job"].is_running:
                record.update(slot=False, job=None)

    def stop(self, creator):
        creator = parse_target(creator)[0].lower()
        with self._lock:
            record = self._jobs.get(creator)
            if not record or not record["slot"]:
                return False
            record["stop_requested"] = True
            if record["job"] is not None:
                if record["state"] not in TERMINAL_STATES and record["state"] != "finalizing":
                    self._receive(creator, record["session_id"],
                                  {"type": "state", "state": "stopping",
                                   "message": "Arrêt et sauvegarde de l'enregistrement…"})
                try:
                    record["job"].stop()
                except Exception as exc:
                    self._emit(record, {"type": "log",
                                        "message": f"Demande d'arrêt impossible : {safe_message(exc)}"})
            return True

    def stop_all(self):
        with self._lock:
            self._stopping_all = True
            try:
                for record in list(self._jobs.values()):
                    if record["slot"]:
                        self.stop(record["creator"])
            finally:
                self._stopping_all = False

    def poll(self):
        with self._lock:
            for record in list(self._jobs.values()):
                job = record["job"]
                if not record["slot"] or job is None:
                    continue
                if not job.is_running:
                    if not record["terminal"]:
                        self._receive(record["creator"], record["session_id"], {
                            "type": "state",
                            "state": "finished" if record["stop_requested"] else "error",
                            "message": "Arrêté." if record["stop_requested"]
                            else "L'enregistrement s'est arrêté sans résultat.",
                        })
                    record.update(slot=False, job=None)

    def snapshot(self):
        with self._lock:
            return [{key: record[key] for key in
                     ("creator", "session_id", "state", "started_at", "ended_at",
                      "message", "progress")}
                    for record in self._jobs.values()]
