"""Conversion FLV → MP4 sans réencodage (audio et vidéo copiés)."""
import json
import os
import subprocess
import time
from pathlib import Path

import ffmpeg

from utils.logger_manager import logger

CREATE_NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def find_ffprobe(ffmpeg_path):
    """ffprobe accompagne toujours ffmpeg dans le moteur téléchargé."""
    folder = Path(ffmpeg_path or "ffmpeg")
    if folder.suffix.lower() == ".exe":
        candidate = folder.with_name("ffprobe.exe")
    else:
        candidate = folder.with_name("ffprobe")
    return str(candidate)


def probe_video(path, ffmpeg=None):
    """Lit la durée, la résolution et la présence d'audio d'un fichier.

    Retourne ``{"duration", "width", "height", "has_audio"}`` avec des valeurs
    neutres si l'analyse échoue : l'historique doit rester affichable.
    """
    result = {"duration": None, "width": None, "height": None, "has_audio": False}
    try:
        output = subprocess.check_output(
            [find_ffprobe(ffmpeg), "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,width,height", "-of", "json", str(path)],
            creationflags=CREATE_NO_WINDOW, timeout=60,
        )
        data = json.loads(output or b"{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return result
    fmt = data.get("format") or {}
    try:
        result["duration"] = float(fmt["duration"])
    except (KeyError, TypeError, ValueError):
        pass
    for stream in data.get("streams") or []:
        kind = stream.get("codec_type")
        if kind == "video" and not result["width"]:
            result["width"] = stream.get("width")
            result["height"] = stream.get("height")
        elif kind == "audio":
            result["has_audio"] = True
    return result


class VideoManagement:
    @staticmethod
    def wait_for_file_release(file, timeout=10):
        """Attend que le fichier ne soit plus verrouillé par le système."""
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                with open(file, "ab"):
                    return True
            except PermissionError:
                time.sleep(0.5)
        return False

    @staticmethod
    def convert_flv_to_mp4(file, ffmpeg_path=None):
        """Copie les pistes du FLV dans un MP4 standard, sans réencodage."""
        logger.info("Conversion de %s en MP4…", file)
        if not VideoManagement.wait_for_file_release(file):
            raise RuntimeError(
                "Le fichier capturé est encore verrouillé : conversion impossible."
            )
        output_file = file.replace("_flv.mp4", ".mp4")
        try:
            command = (ffmpeg.input(file)
                       .output(output_file, c="copy", y="-y")
                       .compile(cmd=ffmpeg_path or "ffmpeg"))
            result = subprocess.run(command, capture_output=True,
                                    stdin=subprocess.DEVNULL,
                                    creationflags=CREATE_NO_WINDOW)
            if result.returncode:
                raise ffmpeg.Error("ffmpeg", result.stdout, result.stderr)
        except ffmpeg.Error as exc:
            detail = exc.stderr.decode(errors="replace") if getattr(exc, "stderr", None) else str(exc)
            logger.error("Échec de la conversion : %s", detail[-1500:])
            raise RuntimeError(
                "FFmpeg n'a pas pu convertir la capture ; le fichier source est conservé."
            ) from exc
        os.remove(file)
        logger.info("Fichier prêt : %s", Path(output_file).resolve())
