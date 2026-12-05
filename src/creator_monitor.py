"""Liste des créateurs et vérification ponctuelle du statut LIVE.

Aucune surveillance permanente : le statut n'est actualisé que lorsque
l'utilisateur clique sur « Vérifier si en direct » ou juste avant un
enregistrement. Un seul thread pour toute la liste, arrêté dès qu'on le demande.
"""

import json
import os
import threading
import tempfile
import time
from pathlib import Path

from core.tiktok_api import TikTokAPI
from gui_backend import parse_target, safe_message
from utils.login_store import load_login_settings


def normalize_target(target):
    creator, _ = parse_target(target)
    return creator.lower()


def _creators(values):
    seen, result = set(), []
    for index, target in enumerate(values):
        if not isinstance(target, str) or len(target) > 80:
            continue
        try:
            creator = normalize_target(target)
        except ValueError:
            continue
        if creator not in seen:
            seen.add(creator)
            result.append(creator)
    return result


class CreatorHistory:
    """Enregistre explicitement les créateurs ajoutés dans ``creators.json``."""

    def __init__(self, root_dir):
        self.root_dir = Path(root_dir)
        self.path = self.root_dir / "creators.json"
        self._creators = []
        self._migrated = False
        self._lock = threading.RLock()
        if self.path.is_file():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8-sig"))
                if not isinstance(data, dict) or not isinstance(data.get("creators"), list):
                    raise ValueError
                self._creators = _creators(data["creators"])
                self._migrated = data.get("migrated") is True
            except (OSError, ValueError, TypeError) as exc:
                raise ValueError("La liste des créateurs enregistrée est illisible.") from exc

    @property
    def creators(self):
        with self._lock:
            return list(self._creators)

    def add(self, target):
        creator = normalize_target(target)
        with self._lock:
            if creator not in self._creators:
                self._commit(self._creators + [creator])
        return creator

    def remove(self, creator):
        creator = normalize_target(creator)
        with self._lock:
            if creator in self._creators:
                self._commit([name for name in self._creators if name != creator])

    def _commit(self, creators, migrated=None):
        previous = self._creators, self._migrated
        self._creators = creators
        if migrated is not None:
            self._migrated = migrated
        try:
            self.save()
        except Exception:
            self._creators, self._migrated = previous
            raise

    def save(self):
        with self._lock:
            self.root_dir.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "migrated": self._migrated,
                       "creators": self._creators}
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(
                        mode="w", encoding="utf-8", dir=self.root_dir,
                        prefix=".creators-", suffix=".tmp", delete=False) as file:
                    temporary = Path(file.name)
                    json.dump(payload, file, indent=2)
                    file.flush()
                    os.fsync(file.fileno())
                os.replace(temporary, self.path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        return self.path


class CreatorStatusChecker:
    """Vérifie l'état LIVE de plusieurs créateurs, sans surveillance permanente."""

    def __init__(self, root_dir, on_event, probe=None, delay=0.4):
        self.root_dir = Path(root_dir)
        self.on_event = on_event
        self.probe = probe
        self.delay = delay
        self._thread = None
        self._generation = 0
        self._lock = threading.RLock()

    @property
    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def _emit(self, creator, state, live=None, message=""):
        try:
            self.on_event({"type": "presence", "creator": creator, "state": state,
                           "live": live, "checked_at": time.time(),
                           "message": message})
        except Exception:
            pass

    def check(self, creators, cookies=None):
        """Lance une vérification ; une demande précédente est abandonnée."""
        creators = [name for name in creators if name]
        with self._lock:
            self._generation += 1
            generation = self._generation
        for creator in creators:
            self._emit(creator, "checking")
        self._thread = threading.Thread(target=self._run, args=(creators, generation, cookies),
                                        name="Vérification LIVE", daemon=True)
        self._thread.start()
        return generation

    def _run(self, creators, generation, cookies):
        cookies = load_login_settings(self.root_dir) if cookies is None else cookies
        api = None
        try:
            for creator in creators:
                if generation != self._generation:
                    return
                try:
                    if self.probe:
                        live = self.probe(creator)
                    else:
                        if api is None:
                            api = TikTokAPI(proxy=None, cookies=cookies)
                        live = self._check_one(api, creator)
                    if generation != self._generation:
                        return
                    self._emit(creator, "live" if live else "offline", live)
                except Exception as exc:  # noqa: BLE001 - affiché, jamais fatal
                    if generation != self._generation:
                        return
                    self._emit(creator, "error", None, safe_message(exc))
                time.sleep(self.delay)
        finally:
            _close_api(api)

    @staticmethod
    def _check_one(api, creator):
        room_id = api.get_room_id_from_user(creator)
        if not room_id:
            return False
        return bool(api.is_room_alive(room_id))

    def stop(self):
        with self._lock:
            self._generation += 1


def _close_api(api):
    if api is None:
        return
    for session in (getattr(api, "http_client", None), getattr(api, "_http_client_stream", None)):
        try:
            if session is not None:
                session.close()
        except Exception:
            pass
