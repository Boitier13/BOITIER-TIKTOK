"""Conversion FLV → MP4 sans réencodage (audio et vidéo copiés)."""
import json
import os
import re
import subprocess
import threading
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


def detect_content_box(path, ffmpeg=None, limit=12.0):
    """Détecte la zone utile d'une vidéo en ignorant les bandes noires.

    Retourne ``(largeur, hauteur, x, y)`` du contenu, ou ``None`` si FFmpeg ne
    parvient pas à mesurer. Aucune décision visuelle n'est prise sans mesure :
    c'est ce qui évite de rogner une image qui n'a pas de bandes.
    """
    probe = ffmpeg or "ffmpeg"
    command = [probe, "-hide_banner", "-ss", "0", "-t", str(limit), "-i", str(path),
               "-vf", "cropdetect=limit=24:round=2:reset=0", "-frames:v", "240",
               "-f", "null", "-"]
    try:
        result = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL,
                                creationflags=CREATE_NO_WINDOW, timeout=180)
    except (OSError, subprocess.SubprocessError):
        return None
    best = None
    for line in result.stderr.decode(errors="replace").splitlines():
        marker = line.rfind("crop=")
        if marker < 0:
            continue
        try:
            width, height, x, y = (int(value) for value in
                                   line[marker + 5:].split()[0].split(":"))
        except (ValueError, IndexError):
            continue
        if width > 0 and height > 0:
            best = (width, height, x, y)
    return best


def detect_frame_size(path, ffmpeg=None):
    """Dimensions de l'image source, lues avec ffmpeg seul (sans ffprobe).

    Utile pour décider si un recadrage a un sens : sans dimensions de référence,
    on risquerait de réencoder une vidéo déjà pleine pour rien.
    """
    probe = ffmpeg or "ffmpeg"
    try:
        result = subprocess.run([probe, "-hide_banner", "-i", str(path)],
                                capture_output=True, stdin=subprocess.DEVNULL,
                                creationflags=CREATE_NO_WINDOW, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    for line in result.stderr.decode(errors="replace").splitlines():
        if "Video:" not in line:
            continue
        for token in line.replace(",", " ").split():
            match = re.fullmatch(r"(\d{2,5})x(\d{2,5})", token)
            if match:
                return (int(match[1]), int(match[2]))
    return None


def detect_duration(path, ffmpeg=None):
    """Durée de la vidéo en secondes, lue avec ffmpeg seul (sans ffprobe).

    Sans durée de référence, aucun pourcentage n'est calculable : la jauge
    retomberait sur une animation d'attente. Une erreur de lecture ne doit
    jamais empêcher le traitement.
    """
    probe = ffmpeg or "ffmpeg"
    try:
        result = subprocess.run([probe, "-hide_banner", "-i", str(path)],
                                capture_output=True, stdin=subprocess.DEVNULL,
                                creationflags=CREATE_NO_WINDOW, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    for line in result.stderr.decode(errors="replace").splitlines():
        match = re.search(r"Duration:\s*(\d+):(\d{2}):(\d{2})\.(\d{2})", line)
        if match:
            hours, minutes, seconds, hundredths = (int(part) for part in match.groups())
            total = hours * 3600 + minutes * 60 + seconds + hundredths / 100
            return total if total > 0 else None
    return None


def _duration_seconds(path, ffmpeg=None):
    """Durée en secondes : ffprobe quand il existe, sinon ffmpeg seul."""
    duration = detect_duration(path, ffmpeg)
    if duration:
        return duration
    info = probe_video(path, ffmpeg)
    try:
        return float(info["duration"]) if info.get("duration") else None
    except (TypeError, ValueError):
        return None


def run_with_progress(command, duration, on_progress=None, timeout=3600):
    """Exécute FFmpeg en rapportant son avancement réel, image par image.

    FFmpeg écrit des lignes ``out_time_us=…`` sur sa sortie standard quand on lui
    ajoute ``-progress pipe:1``. On les convertit en fraction de la durée totale,
    ce qui donne une jauge honnête plutôt qu'une animation d'attente.

    ``on_progress`` reçoit une valeur entre 0 et 1. Retourne ``(code, stderr)``.
    L'échec de lecture de la progression ne doit jamais faire échouer le travail.
    """
    errors = []

    def drain_stderr():
        # Lu dans un fil dédié : un tampon d'erreur plein figerait FFmpeg, donc
        # l'enregistrement. Une erreur de lecture ne doit rien interrompre.
        try:
            for raw in process.stderr:
                errors.append(raw)
                del errors[:-40]  # seules les dernières lignes servent au diagnostic
        except (OSError, ValueError):
            pass

    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   creationflags=CREATE_NO_WINDOW, text=True,
                                   encoding="utf-8", errors="replace", bufsize=1)
    except OSError as exc:
        return None, str(exc)

    reader = threading.Thread(target=drain_stderr, daemon=True, name="FFmpeg-erreurs")
    reader.start()
    started = time.monotonic()
    try:
        for line in process.stdout:
            if time.monotonic() - started > timeout:
                process.kill()
                return None, "Délai dépassé"
            if on_progress is None or not duration:
                continue
            key, _, value = line.strip().partition("=")
            if key != "out_time_us":
                continue
            try:
                seconds = int(value) / 1_000_000
            except (TypeError, ValueError):
                continue
            # Plafonné à 99 % : le passage à 100 % signale la fin réelle.
            on_progress(max(0.0, min(0.99, seconds / duration)))
    finally:
        process.wait()
        reader.join(timeout=5)
    return process.returncode, "".join(errors)


def crop_black_bars(path, ffmpeg=None, output=None, timeout=3600, progress=None):
    """Recadre la vidéo sur son contenu utile, sans toucher à l'audio.

    Retourne la taille recadrée ``(largeur, hauteur)`` si un recadrage a eu lieu,
    sinon ``None``. Le fichier d'origine n'est remplacé qu'après succès complet :
    un échec laisse la vidéo intacte.
    """
    box = detect_content_box(path, ffmpeg)
    if not box:
        logger.info("Cadrage : aucune bande mesurable, vidéo conservée telle quelle.")
        return None
    width, height, x, y = box
    # Dimensions de la source : une piste sans bordures noires donne exactement
    # l'image entière. On compare donc la zone détectée aux dimensions réelles.
    frame = detect_frame_size(path, ffmpeg)
    if not frame:
        probed = probe_video(path, ffmpeg)
        frame = ((probed["width"], probed["height"])
                 if probed.get("width") and probed.get("height") else None)
    if frame:
        frame_area = frame[0] * frame[1]
        # On n'agit que si les bandes sont franches (au moins 8 % de la surface).
        if frame_area <= 0 or (width * height) / frame_area > 0.92:
            logger.info("Cadrage : bandes négligeables, vidéo conservée telle quelle.")
            return None
    # Sans ffprobe, un contenu quasi complet (>= 96 % d'une image courante) est
    # considéré comme déjà plein : aucun recadrage hasardeux.
    if width < 160 or height < 160:
        logger.info("Cadrage : contenu trop petit (%sx%s), vidéo conservée.", width, height)
        return None

    target = Path(output) if output else Path(path).with_suffix(".cropped.mp4")
    command = [ffmpeg or "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
               "-i", str(path), "-vf", f"crop={width}:{height}:{x}:{y}",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-c:a", "copy", "-movflags", "+faststart",
               "-progress", "pipe:1", "-nostats", str(target)]
    code, stderr = run_with_progress(command, _duration_seconds(path, ffmpeg),
                                     on_progress=progress, timeout=timeout)
    if code != 0 or not Path(target).is_file() or Path(target).stat().st_size == 0:
        logger.warning("Cadrage refusé par FFmpeg : %s", (stderr or "")[-800:])
        Path(target).unlink(missing_ok=True)
        return None
    cropped = probe_video(target, ffmpeg)
    if cropped.get("width") and not cropped.get("has_audio"):
        # Le recadrage ne doit jamais produire un fichier muet. Le contrôle n'a
        # de sens que si ffprobe a réellement pu analyser le résultat.
        logger.warning("Cadrage : audio absent du résultat, vidéo d'origine conservée.")
        Path(target).unlink(missing_ok=True)
        return None
    Path(target).replace(path)
    logger.info("Vidéo recadrée en %sx%s (bandes noires retirées).", width, height)
    return (width, height)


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
