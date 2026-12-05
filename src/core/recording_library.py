"""Historique et métadonnées des enregistrements.

Le dossier choisi par l'utilisateur reste la source de vérité : tout fichier
``BTL_<pseudo>_<date>_flv.mp4`` peut être réimporté dans l'historique. Les
informations coûteuses (durée, résolution) sont mises en cache dans un petit
index JSON et recalculées uniquement pour les fichiers nouveaux ou modifiés.
"""
import json
import re
from pathlib import Path

from utils.video_management import probe_video

# Le fichier publié ne garde pas le suffixe _flv de la capture brute.
NAME_PATTERN = re.compile(r"BTL_(?P<creator>[A-Za-z0-9._-]+)_(?P<date>\d{4}\.\d{2}\.\d{2})_(?P<time>\d{2}-\d{2}-\d{2})\.mp4$")
INDEX_NAME = "enregistrements.json"


def parse_name(path: Path):
    """Extrait le pseudo et la date du nom de fichier, sans dépendre de l'index."""
    match = NAME_PATTERN.search(path.name)
    if not match:
        return path.stem, None
    stamp = f"{match['date']} {match['time'].replace('-', ':')}"
    return match["creator"], stamp


class RecordingIndex:
    """Cache local des métadonnées vidéo, tolérant aux erreurs d'écriture."""

    def __init__(self, root_dir):
        self.path = Path(root_dir) / INDEX_NAME
        self.entries = {}
        self._load()

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self.entries = {str(k): v for k, v in data.items() if isinstance(v, dict)}
        except (OSError, ValueError):
            self.entries = {}

    def _save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".json.tmp")
            temporary.write_text(json.dumps(self.entries, indent=1), encoding="utf-8")
            temporary.replace(self.path)
        except OSError:
            pass  # Un index non enregistré ne doit jamais bloquer un enregistrement.

    def metadata(self, path: Path, ffmpeg=None, force=False):
        """Retourne les métadonnées connues, en analysant seulement si nécessaire."""
        key = str(path.resolve())
        try:
            stat = path.stat()
        except OSError:
            return None
        signature = [stat.st_size, int(stat.st_mtime)]
        cached = self.entries.get(key)
        if not force and cached and cached.get("signature") == signature:
            return cached
        info = probe_video(path, ffmpeg)
        entry = {"signature": signature, **info}
        self.entries[key] = entry
        self._save()
        return entry

    def forget(self, path: Path):
        key = str(Path(path).resolve())
        if self.entries.pop(key, None) is not None:
            self._save()


def scan_recordings(folder, index=None, limit=500):
    """Liste les enregistrements terminés, du plus récent au plus ancien.

    Chaque élément expose : ``path``, ``creator``, ``started`` (texte), ``size``,
    ``duration``, ``width``, ``height``, ``has_audio``.
    """
    folder = Path(folder)
    try:
        candidates = list(folder.glob("*.mp4")) + list(folder.glob("BTL_*/*.mp4"))
    except OSError:
        return []
    found = []
    for path in candidates:
        try:
            stat = path.stat()
        except OSError:
            continue
        if not path.is_file() or path.stem.endswith("_flv"):
            continue  # Captures non finalisées ou fichiers de travail.
        creator, stamp = parse_name(path)
        found.append({"path": path, "creator": creator, "started": stamp,
                      "size": stat.st_size, "mtime": stat.st_mtime})
    found.sort(key=lambda item: item["mtime"], reverse=True)
    found = found[:limit]
    for item in found:
        info = (index.metadata(item["path"]) if index else None) or {}
        item.update(duration=info.get("duration"), width=info.get("width"),
                    height=info.get("height"), has_audio=bool(info.get("has_audio")))
    return found


def format_size(size):
    if size is None:
        return "—"
    if size >= 1024 ** 3:
        return f"{size / 1024 ** 3:.2f} Go"
    if size >= 1024 ** 2:
        return f"{size / 1024 ** 2:.1f} Mo"
    return f"{max(1, round(size / 1024))} Ko"


def format_duration(seconds):
    if not seconds or seconds < 0:
        return "—"
    total = int(round(seconds))
    return f"{total // 3600:02}:{total // 60 % 60:02}:{total % 60:02}"


def format_quality(width, height):
    if not width or not height:
        return "—"
    return f"{min(width, height)}p · {width}×{height}"
