"""Local TikTok login import. Never log or include cookie values in errors."""

import json
import re
from pathlib import Path


SESSION_NAMES = ("sessionid_ss", "sessionid", "sid_tt")
MAX_FILE_BYTES = 1024 * 1024


def has_login(cookies):
    return any(isinstance(cookies.get(name), str) and cookies[name].strip()
               for name in SESSION_NAMES)


def _validated_cookie(name, value):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name):
        raise ValueError("L'export contient un nom de cookie invalide. Exportez-le à nouveau depuis Chrome.")
    if not isinstance(value, str) or len(value) > 8192 or not re.fullmatch(
            r"[\x20-\x3A\x3C-\x7E]*", value):
        raise ValueError("L'export contient une valeur de cookie invalide. Exportez-le à nouveau depuis Chrome.")
    return name, value


def _read_json(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("Ce fichier de cookies est trop volumineux. Choisissez un export TikTok uniquement.")
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Ce fichier JSON de cookies n'est pas valide. Exportez-le à nouveau depuis Chrome.") from exc


def load_login_settings(root_dir):
    """Local imports override the upstream cookie template without editing it."""
    folder = Path(root_dir) / "src"
    path = folder / "cookies.local.json"
    if not path.is_file():
        path = folder / "cookies.json"
    if not path.is_file():
        return {}
    data = _read_json(path)
    if not isinstance(data, dict):
        raise ValueError("La connexion TikTok enregistrée est invalide. Réimportez vos cookies.")
    return dict(_validated_cookie(key, value) for key, value in data.items())


def parse_cookie_export(data):
    if isinstance(data, dict):
        if (data.get("format") != "tiktok-recorder-cookies" or data.get("version") != 1
                or data.get("site") != "https://www.tiktok.com"):
            raise ValueError("Choisissez le fichier JSON généré par l'exportateur de connexion TikTok.")
        data = data.get("cookies")
    if not isinstance(data, list) or len(data) > 500:
        raise ValueError("Choisissez un fichier JSON d'export de cookies TikTok uniquement.")
    result, ranks = {}, {}
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("L'export de cookies est invalide. Exportez-le à nouveau depuis Chrome.")
        domain = item.get("domain")
        if not isinstance(domain, str):
            raise ValueError("L'export doit indiquer le domaine TikTok de chaque cookie.")
        domain = domain.lower().lstrip(".")
        if domain != "tiktok.com" and not domain.endswith(".tiktok.com"):
            raise ValueError("Ce fichier contient des cookies d'un autre site. Exportez TikTok uniquement.")
        # Only cookies actually applicable to the TikTok page, not other paths
        # or subdomains that might appear in a general-purpose export.
        if domain not in ("tiktok.com", "www.tiktok.com") or item.get("path", "/") != "/":
            continue
        name, value = _validated_cookie(item.get("name"), item.get("value"))
        rank = 2 if domain == "www.tiktok.com" else 1
        if value and rank > ranks.get(name, 0):
            result[name], ranks[name] = value, rank
    if not has_login(result):
        raise ValueError("Aucune connexion TikTok trouvée. Connectez-vous à TikTok dans Chrome, puis exportez à nouveau.")
    return result


def read_cookie_export(path):
    return parse_cookie_export(_read_json(path))


def save_login_settings(root_dir, cookies):
    validated = dict(_validated_cookie(k, v) for k, v in cookies.items())
    if not has_login(validated):
        raise ValueError("Ajoutez un cookie de session TikTok ou importez votre export Chrome.")
    path = Path(root_dir) / "src" / "cookies.local.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(validated, indent=2), encoding="utf-8")
    temporary.replace(path)
    return path
