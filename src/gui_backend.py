"""Contrôleur d'un enregistrement, exécuté dans un processus isolé.

Les rappels transportent des dictionnaires simples. Ils peuvent provenir de
threads réseau : l'interface doit les mettre en file avant de toucher ses
widgets. Aucun cookie ne traverse jamais la sortie standard du worker.
"""

import re
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from core.tiktok_recorder import TikTokRecorder
from utils.logger_manager import logger
from utils.recorder_config import RecorderConfig
from utils.login_store import load_login_settings
from video_engine import find_ffmpeg, ensure_ffmpeg

QUALITIES = ("original", "480p")


def parse_target(target):
    """Valide un pseudo ou un lien LIVE et retourne ``(pseudo, url)``."""
    target = str(target).strip()
    if target.startswith("https://"):
        parts = urlsplit(target)
        if parts.hostname not in ("tiktok.com", "www.tiktok.com"):
            raise ValueError("Saisissez un pseudo TikTok ou un lien LIVE complet.")
        match = re.fullmatch(r"/@([A-Za-z0-9._]+)/live/?", parts.path)
        if not match or parts.username or parts.password or parts.port not in (None, 443):
            raise ValueError(
                "Utilisez un lien LIVE du type https://www.tiktok.com/@createur/live."
            )
        return match.group(1), "https://www.tiktok.com/@%s/live" % match.group(1)
    match = re.fullmatch(r"@?([A-Za-z0-9._]+)", target)
    if not match:
        raise ValueError("Saisissez un seul pseudo TikTok, par exemple @mon_createur.")
    return match.group(1), None


def safe_message(value):
    """Conserve un message utile sans jamais exposer cookies ni URL signées."""
    message = str(value).replace("\r", " ").strip()

    def clean_url(match):
        try:
            parts = urlsplit(match.group(0))
            return urlunsplit((parts.scheme, parts.netloc.split("@")[-1],
                               parts.path, "", ""))
        except ValueError:
            return "[URL]"

    message = re.sub(r"https?://[^\s]+", clean_url, message)
    message = re.sub(
        r"(?i)(sessionid(?:_ss)?|authorization|access[_-]?key|token|cookie)\s*[:=]\s*[^\s,;]+",
        r"\1=[masqué]", message)
    return message[:1200]


class RecorderJob:
    def __init__(self, root_dir, on_event):
        self.root_dir = Path(root_dir).resolve()
        self.on_event = on_event
        self._thread = None
        self._stop_event = threading.Event()
        self._state = "finished"
        self._lock = threading.RLock()

    @property
    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def _emit(self, event):
        if event.get("type") == "state":
            self._state = event.get("state", self._state)
        if "message" in event:
            event = dict(event, message=safe_message(event["message"]))
        try:
            self.on_event(event)
        except Exception:
            logger.debug("Consommateur d'événements défaillant", exc_info=True)

    def start(self, target, output, duration=0, quality="480p", crop_black_bars=False):
        with self._lock:
            if self.is_running:
                raise RuntimeError("Un enregistrement est déjà en cours.")
            username, url = parse_target(target)
            try:
                duration = int(duration)
            except (TypeError, ValueError) as exc:
                raise ValueError("La durée doit être un nombre entier de secondes.") from exc
            if duration < 0:
                raise ValueError("La durée ne peut pas être négative.")
            if quality not in QUALITIES:
                raise ValueError("Choisissez une qualité : Originale ou 480p.")
            if not str(output).strip():
                raise ValueError("Choisissez un dossier pour les enregistrements.")
            folder = Path(output).expanduser().resolve()
            folder.mkdir(parents=True, exist_ok=True)
            if not folder.is_dir():
                raise ValueError("Choisissez un dossier, pas un fichier.")
            ffmpeg = find_ffmpeg(self.root_dir)
            self._stop_event = threading.Event()
            config = RecorderConfig(
                user=None if url else username, url=url, output=str(folder),
                duration=duration or None, quality=quality, ffmpeg_path=ffmpeg,
                crop_black_bars=bool(crop_black_bars),
                stop_event=self._stop_event, event_callback=self._emit,
            )
            self._state = "connecting"
            self._thread = threading.Thread(target=self._run, args=(config,),
                                            daemon=True, name="Enregistrement")
            self._thread.start()

    def _run(self, config):
        result = {"type": "state", "state": "finished",
                  "message": "Enregistrement terminé."}
        try:
            self._emit({"type": "state", "state": "connecting",
                        "message": "Connexion à TikTok…"})
            config.cookies = load_login_settings(self.root_dir)
            if not config.ffmpeg_path:
                config.ffmpeg_path = ensure_ffmpeg(
                    self.root_dir,
                    progress=lambda message: self._emit(
                        {"type": "state", "state": "connecting", "message": message}),
                    stop_event=self._stop_event)
            TikTokRecorder(config).run()
            if self._stop_event.is_set():
                result["message"] = "Arrêté. La vidéo capturée a été sauvegardée."
        except Exception as exc:
            result = {"type": "state", "state": "error",
                      "message": safe_message(exc)}
        finally:
            self._emit(result)

    def stop(self):
        if not self.is_running:
            return
        self._stop_event.set()
        if self._state == "finalizing":
            self._emit({"type": "log",
                        "message": "Sauvegarde en cours, merci de patienter…"})
        else:
            self._emit({"type": "state", "state": "stopping",
                        "message": "Arrêt et sauvegarde de l'enregistrement…"})
