"""Un enregistrement : capture du flux, sauvegarde progressive, conversion MP4.

Aucun panneau, commentaire ou invité ici. Le flux est écrit tel que TikTok
l'envoie ; la conversion finale copie les pistes audio et vidéo sans réencodage.
"""

import json
import shutil
import tempfile
import time
from http.client import HTTPException
from pathlib import Path

from requests import RequestException

from core.tiktok_api import TikTokAPI
from utils.custom_exceptions import LiveNotFound, UserLiveError, BoitierError
from utils.enums import TikTokError
from utils.logger_manager import logger
from utils.recorder_config import RecorderConfig
from utils.video_management import VideoManagement, crop_black_bars, probe_video


class TikTokRecorder:
    def __init__(self, config: RecorderConfig):
        self.config = config
        self.tiktok = TikTokAPI(proxy=config.proxy, cookies=config.cookies)

        self.url = config.url
        self.user = config.user
        self.room_id = config.room_id
        self.duration = config.duration
        self.output = config.output
        self.quality = config.quality or "480p"
        self.ffmpeg_path = config.ffmpeg_path
        self._proxy = config.proxy
        self._cookies = config.cookies
        self.stop_event = config.stop_event
        self.event_callback = config.event_callback

    # ------------------------------------------------------------------ outils
    def _stopped(self):
        return self.stop_event is not None and self.stop_event.is_set()

    def _wait(self, seconds):
        if self.stop_event is not None:
            return self.stop_event.wait(seconds)
        time.sleep(seconds)
        return False

    def _state(self, state, message, **details):
        if self.event_callback:
            try:
                self.event_callback({"type": "state", "state": state,
                                     "message": message, **details})
            except Exception:
                logger.debug("Rappel d'état ignoré", exc_info=True)

    # ------------------------------------------------------------------ setup
    def _setup(self):
        """Résout le pseudo et la salle, puis vérifie les prérequis réseau."""
        if self.url:
            self.user, self.room_id = self.tiktok.get_room_and_user_from_url(self.url)
        if not self.user:
            self.user = self.tiktok.get_user_from_room_id(self.room_id)
        if not self.room_id:
            self.room_id = self.tiktok.get_room_id_from_user(self.user)
        self._check_region()
        logger.info("Créateur : %s", self.user)

        # Le téléchargement passe ensuite en direct pour éviter le proxy.
        if self._proxy:
            self.tiktok = TikTokAPI(proxy=None, cookies=self._cookies)

    def _check_region(self):
        """Refuse explicitement un LIVE inaccessible sans connexion."""
        cookies = self._cookies or {}
        if any(isinstance(cookies.get(name), str) and cookies[name].strip()
               for name in ("sessionid_ss", "sessionid", "sid_tt")):
            # Une session enregistrée ne prouve pas l'accès : les appels à
            # TikTok restent nécessaires et échoueront proprement si besoin.
            return False
        if not self.tiktok.is_country_blacklisted():
            return False
        if self.room_id is not None:
            # Une salle résolue permet de poursuivre : l'accès réel sera
            # vérifié par la requête de statut, qui échouera clairement.
            return True
        raise BoitierError(TikTokError.COUNTRY_BLACKLISTED)

    # --------------------------------------------------------------- exécution
    def run(self):
        if self._stopped():
            return
        self._state("connecting", "Connexion à TikTok…")
        self._setup()
        if self._stopped():
            return
        self.manual_mode()

    def manual_mode(self):
        if self._stopped():
            return
        if not self.tiktok.is_room_alive(self.room_id):
            raise UserLiveError(f"@{self.user} : {TikTokError.USER_NOT_CURRENTLY_LIVE}")
        self.start_recording(self.user, self.room_id)

    def _build_output_path(self, user: str) -> str:
        stamp = time.strftime("%Y.%m.%d_%H-%M-%S", time.localtime())
        filename = f"BTL_{user}_{stamp}_flv.mp4"
        return str(Path(self.output) / filename) if self.output else filename

    # ------------------------------------------------------------- enregistrement
    def start_recording(self, user, room_id):
        """Capture un LIVE puis publie le fichier final, ou conserve la récupération."""
        if self._stopped():
            return
        live_urls = self.tiktok.get_live_url_candidates(room_id, user=user,
                                                       quality=self.quality)
        if self._stopped():
            return
        if not live_urls:
            raise LiveNotFound(TikTokError.RETRIEVE_LIVE_URL)

        final_path = Path(self._build_output_path(user)).resolve()
        final_path.parent.mkdir(parents=True, exist_ok=True)
        workspace = Path(tempfile.mkdtemp(prefix=".recording-", dir=final_path.parent))
        output = str(workspace / final_path.name)
        try:
            self._record_live_urls(user, room_id, live_urls, output)
            converted = Path(output.replace("_flv.mp4", ".mp4"))
            if not converted.is_file():
                if self._stopped() and not Path(output).exists():
                    shutil.rmtree(workspace)
                    return
                raise RuntimeError("La capture n'a pas pu être convertie en MP4.")
            self._state("finalizing", "Vérification de la vidéo et de l'audio…")
            info = probe_video(converted, self.ffmpeg_path)
            if not info["has_audio"]:
                raise RuntimeError("Le fichier capturé ne contient aucune piste audio.")
            if self.config.crop_black_bars:
                self._crop_if_needed(converted)
                info = probe_video(converted, self.ffmpeg_path)
            destination = final_path.with_name(final_path.name.replace("_flv.mp4", ".mp4"))
            converted.replace(destination)
            self._state("finalizing", "Enregistrement terminé.", path=str(destination),
                        duration=info["duration"], width=info["width"],
                        height=info["height"], has_audio=info["has_audio"])
        except Exception as exc:
            # Ne jamais supprimer l'unique copie : la capture reste récupérable.
            raise RuntimeError(
                f"Enregistrement interrompu, fichier conservé dans {workspace} : {exc}"
            ) from exc
        else:
            if (workspace.resolve().parent != final_path.parent
                    or not workspace.name.startswith(".recording-")):
                raise RuntimeError("Dossier temporaire d'enregistrement inattendu.")
            shutil.rmtree(workspace, ignore_errors=True)

    def _crop_if_needed(self, path):
        """Retire les bandes noires si l'option est active ; jamais bloquant.

        Le recadrage est un confort : si FFmpeg échoue ou produit un fichier
        douteux, la vidéo d'origine reste intacte et l'enregistrement continue.
        """
        try:
            self._crop_progress("Analyse du cadrage…", 0.0)

            def follow(fraction):
                # Jauge réelle : FFmpeg donne l'image courante, on rapporte sa part.
                self._crop_progress(
                    f"Cadrage de la vidéo… {fraction:.0%}", fraction * 0.95)

            size = crop_black_bars(path, self.ffmpeg_path, progress=follow)
            if size:
                logger.info("Cadrage appliqué : %sx%s", size[0], size[1])
                self._crop_progress(f"Bandes noires retirées ({size[0]}×{size[1]}).", 0.97)
            else:
                logger.info("Cadrage : aucune bande noire significative.")
                self._crop_progress("Aucune bande noire à retirer.", 0.97)
        except Exception as exc:  # noqa: BLE001 - le cadrage ne doit rien casser
            logger.warning("Cadrage ignoré, vidéo d'origine conservée : %s", exc)

    def _crop_progress(self, message, progress):
        if self.config.event_callback:
            self.config.event_callback({"type": "state", "creator": self.user,
                                        "state": "finalizing", "message": message,
                                        "progress": progress})

    def _record_live_urls(self, user, room_id, live_urls, output):
        min_stream_bytes = 4096
        for index, live_url in enumerate(live_urls, start=1):
            if self._stopped():
                return
            logger.info("Capture %s/%s…", index, len(live_urls))
            buffer_size = 512 * 1024
            buffer = bytearray()
            bytes_written = 0
            announced = False

            with open(output, "wb") as out_file:
                stop_recording = False
                stream_ended = False
                while not stop_recording and not self._stopped():
                    try:
                        if not self.tiktok.is_room_alive(room_id):
                            logger.info("Le créateur n'est plus en direct : arrêt.")
                            break
                        start_time = time.time()
                        for chunk in self.tiktok.download_live_stream(live_url):
                            if not announced:
                                self._state("recording", f"Enregistrement de @{user}",
                                            path=str(output), quality=self.quality)
                                announced = True
                            buffer.extend(chunk)
                            bytes_written += len(chunk)
                            if len(buffer) >= buffer_size:
                                out_file.write(buffer)
                                out_file.flush()
                                buffer.clear()
                            elapsed = time.time() - start_time
                            if self.duration and elapsed >= self.duration:
                                stop_recording = True
                                break
                            if self._stopped():
                                stop_recording = True
                                break
                        else:
                            stream_ended = True
                        if stream_ended and bytes_written < min_stream_bytes:
                            break
                    except ConnectionError:
                        logger.warning("Connexion interrompue, nouvelle tentative…")
                        self._wait(2)
                    except (RequestException, HTTPException) as exc:
                        logger.warning("Incident réseau, nouvelle tentative : %s", exc)
                        self._wait(2)
                    except Exception as exc:  # noqa: BLE001 - arrêt propre
                        logger.error("Erreur inattendue pendant la capture : %s", exc,
                                     exc_info=True)
                        stop_recording = True
                    finally:
                        if buffer:
                            out_file.write(buffer)
                            out_file.flush()
                            buffer.clear()

            if self._stopped() and bytes_written == 0:
                Path(output).unlink(missing_ok=True)
                return
            if bytes_written >= min_stream_bytes or (self._stopped() and bytes_written):
                break
            logger.warning("Flux %s/%s vide (%s octets) : essai d'une autre source.",
                           index, len(live_urls), bytes_written)
        else:
            Path(output).unlink(missing_ok=True)
            raise LiveNotFound(TikTokError.RETRIEVE_LIVE_URL)

        logger.info("Capture terminée : %s", output)
        self._state("finalizing", "Conversion en MP4…")
        VideoManagement.convert_flv_to_mp4(output, self.ffmpeg_path)
