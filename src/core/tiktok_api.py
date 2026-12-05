"""Accès aux services TikTok : état du LIVE, URL des flux et téléchargement.

Le module ne fabrique aucune adresse : il lit celles que TikTok renvoie et se
contente de choisir la variante de qualité demandée. Aucun cookie n'est
journalisé.
"""

import html
import json
import re

from http_utils.http_client import HttpClient
from utils.enums import StatusCode, TikTokError
from utils.logger_manager import logger
from utils.custom_exceptions import UserLiveError, BoitierError, LiveNotFound

# Hauteur approximative (côté court) de chaque clé de qualité TikTok.
# Utilisée uniquement lorsque TikTok n'envoie pas la résolution exacte.
# TikTok ne sert pas de variante 360p fiable : les clés basses valent ~480p.
QUALITY_HINTS = {
    "origin": 1080, "origion": 1080, "or4": 1080,
    "uhd": 720, "full_hd1": 720,
    "hd": 540, "hd1": 540,
    "sd": 480, "sd2": 480,
    "ld": 480, "sd1": 480,
}

# Seuil de sécurité : une requête qui bloque plus longtemps est abandonnée.
QUALITIES = ("original", "480p")


def _short_side(resolution) -> int | None:
    """Retourne le côté court d'une résolution TikTok du type ``720x1280``."""
    if not isinstance(resolution, str):
        return None
    match = re.search(r"(\d+)\s*[x×]\s*(\d+)", resolution)
    if not match:
        return None
    width, height = int(match.group(1)), int(match.group(2))
    if width <= 0 or height <= 0:
        return None
    return min(width, height)


def _sdk_resolution(params) -> int | None:
    """Lit ``sdk_params`` (chaîne JSON) et en extrait le côté court."""
    if not isinstance(params, str) or not params.strip():
        return None
    try:
        data = json.loads(html.unescape(params))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    if "resolution" not in data and isinstance(data.get("sdk_params"), str):
        data = _sdk_resolution(data["sdk_params"])  # JSON imbriqué
        return data
    return _short_side(data.get("resolution"))


class TikTokAPI:
    def __init__(self, proxy, cookies):
        self.BASE_URL = "https://www.tiktok.com"
        self.WEBCAST_URL = "https://webcast.tiktok.com"
        self.TIKREC_API = "https://tikrec.com"

        self.http_client = HttpClient(proxy, cookies).req
        self._http_client_stream = HttpClient(proxy, cookies).req_stream

    def is_country_blacklisted(self) -> bool:
        """TikTok redirige /live quand une connexion est exigée."""
        response = self.http_client.get(
            f"{self.BASE_URL}/live", allow_redirects=False
        )
        return response.status_code == StatusCode.REDIRECT

    def is_room_alive(self, room_id: str) -> bool:
        """Indique si le créateur diffuse en direct en ce moment."""
        if not room_id:
            raise UserLiveError(TikTokError.USER_NOT_CURRENTLY_LIVE)

        # La requête d'état reste en HTTP simple pour être testable hors ligne.
        alive_data = self._get_json(
            f"{self.WEBCAST_URL}/webcast/room/check_alive/"
            f"?aid=1988&region=CH&room_ids={room_id}&user_is_login=true"
        )
        data_list = (alive_data or {}).get("data")
        if (
            not isinstance(data_list, list)
            or not data_list
            or not isinstance(data_list[0], dict)
            or not data_list[0].get("alive", False)
        ):
            return False

        return self._room_has_stream(room_id)

    def _get_json(self, url, **kwargs):
        try:
            response = self.http_client.get(url, **kwargs)
            response.raise_for_status()
            return response.json()
        except ValueError as exc:
            raise BoitierError("TikTok a renvoyé une réponse illisible.") from exc

    def _room_has_stream(self, room_id) -> bool:
        """Vérifie que la salle expose réellement un flux exploitable."""
        info = self._get_json(
            f"{self.WEBCAST_URL}/webcast/room/info/?aid=1988&room_id={room_id}"
        )
        if info.get("status_code") == 4003110:
            return True  # Accès restreint : traité plus loin, pas « hors ligne ».
        if info.get("status_code", 0) != 0:
            return False
        room = info.get("data") or {}
        status = room.get("status")
        if status is not None and str(status) != "2":
            return False
        stream_url = room.get("stream_url") or {}
        sdk = ((stream_url.get("live_core_sdk_data") or {}).get("pull_data") or {})
        return bool(
            sdk.get("stream_data")
            or stream_url.get("flv_pull_url")
            or stream_url.get("hls_pull_url")
            or stream_url.get("hls_pull_url_map")
            or stream_url.get("rtmp_pull_url")
        )

    def get_user_from_room_id(self, room_id) -> str:
        """Retrouve le pseudo à partir de l'identifiant de salle."""
        data = self._get_json(
            f"{self.WEBCAST_URL}/webcast/room/info/?aid=1988&room_id={room_id}"
        )
        if "Follow the creator to watch their LIVE" in json.dumps(data):
            raise UserLiveError(TikTokError.ACCOUNT_PRIVATE_FOLLOW)
        if "This account is private" in json.dumps(data):
            raise UserLiveError(TikTokError.ACCOUNT_PRIVATE)
        display_id = (data.get("data") or {}).get("owner", {}).get("display_id")
        if not display_id:
            raise BoitierError(TikTokError.USERNAME_ERROR)
        return display_id

    def get_room_and_user_from_url(self, live_url: str):
        """Extrait le pseudo d'un lien ``/@pseudo/live`` fourni par l'utilisateur."""
        response = self.http_client.get(live_url, allow_redirects=False)
        content = response.text
        if response.status_code == StatusCode.REDIRECT:
            raise UserLiveError(TikTokError.COUNTRY_BLACKLISTED)
        user = None
        if response.status_code == StatusCode.MOVED:  # ancien lien mobile
            matches = re.findall(r"com/@(.*?)/live", content)
            if not matches:
                raise LiveNotFound(TikTokError.INVALID_TIKTOK_LIVE_URL)
            user = matches[0]
        match = re.match(r"https?://(?:www\.)?tiktok\.com/@([^/]+)/live", live_url)
        if match:
            user = match.group(1)
        if not user:
            raise LiveNotFound(TikTokError.INVALID_TIKTOK_LIVE_URL)
        room_id = self.get_room_id_from_user(user)
        return user, room_id

    def _tikrec_signed_url(self, user: str) -> str:
        try:
            response = self.http_client.get(
                f"{self.TIKREC_API}/tiktok/room/api/sign",
                params={"unique_id": user},
            )
            response.raise_for_status()
        except Exception as exc:  # noqa: BLE001 - message utilisateur explicite
            raise BoitierError(
                "Le service de signature TikTok est injoignable. Réessayez plus tard."
            ) from exc
        try:
            data = response.json()
        except ValueError as exc:
            raise BoitierError(
                "Le service de signature TikTok a répondu de façon illisible."
            ) from exc
        signed_path = data.get("signed_path")
        if not signed_path:
            raise BoitierError(
                "Le service de signature TikTok n'a pas renvoyé d'adresse valide."
            )
        return f"{self.BASE_URL}{signed_path}"

    def get_room_id_from_user(self, user: str) -> str | None:
        """Retourne l'identifiant de salle d'un créateur (None s'il n'est pas en direct)."""
        response = self.http_client.get(self._tikrec_signed_url(user))
        content = response.text
        if not content or "Please wait" in content:
            raise UserLiveError(TikTokError.WAF_BLOCKED)
        data = response.json()
        return (data.get("data") or {}).get("user", {}).get("roomId")

    def _fallback_url_from_page(self, user: str) -> str | None:
        """Dernier recours : lire l'adresse du flux dans la page du LIVE."""
        try:
            response = self.http_client.get(f"{self.BASE_URL}/@{user}/live")
            content = response.text
            flv = re.findall(r'https?://[^\s"\'<>]+\.flv[^\s"\'<>]*', content)
            if flv:
                for url in flv:
                    url = html.unescape(url.rstrip("\\"))
                    if "_or4" in url or "_sd" in url:
                        return url
                return html.unescape(flv[0].rstrip("\\"))
            hls = re.findall(r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*', content)
            return html.unescape(hls[0].rstrip("\\")) if hls else None
        except Exception as exc:  # noqa: BLE001 - jamais bloquant
            logger.warning("Lecture du flux dans la page impossible : %s", exc)
            return None

    def _collect_streams(self, room_id: str, user: str | None = None):
        """Retourne toutes les variantes disponibles, sans choisir encore.

        Chaque entrée : ``{"url", "key", "height"}``. ``height`` est le côté
        court estimé, ou ``None`` si TikTok ne le précise pas.
        """
        data = self._get_json(
            f"{self.WEBCAST_URL}/webcast/room/info/?aid=1988&room_id={room_id}"
        )
        if "This account is private" in json.dumps(data):
            raise UserLiveError(TikTokError.ACCOUNT_PRIVATE)

        status_code = data.get("status_code", 0)
        if status_code == 4003110:
            if user:
                logger.info("Accès restreint (4003110) : lecture du flux dans la page.")
                fallback = self._fallback_url_from_page(user)
                if fallback:
                    return [{"url": fallback, "key": "page", "height": None}]
            raise UserLiveError(TikTokError.LIVE_RESTRICTION)

        room = data.get("data") or {}
        status = room.get("status")
        if status is not None and str(status) != "2":
            raise UserLiveError(TikTokError.USER_NOT_CURRENTLY_LIVE)

        stream_url = room.get("stream_url") or {}
        sdk_raw = ((stream_url.get("live_core_sdk_data") or {})
                   .get("pull_data", {}).get("stream_data"))
        streams = []

        def add(url, key, height=None):
            if isinstance(url, str) and url and all(item["url"] != url for item in streams):
                streams.append({"url": url, "key": key, "height": height})

        if sdk_raw:
            try:
                sdk = json.loads(sdk_raw).get("data") or {}
            except (TypeError, ValueError):
                sdk = {}
            options = ((stream_url.get("live_core_sdk_data") or {})
                       .get("pull_data", {}).get("options", {}))
            levels = {q.get("sdk_key"): q.get("level") for q in
                      (options.get("qualities") or []) if isinstance(q, dict)}
            for key in sorted(sdk, key=lambda k: levels.get(k, -1), reverse=True):
                entry = sdk.get(key) or {}
                main = entry.get("main") or {}
                height = (_short_side(entry.get("res"))
                          or _sdk_resolution(main.get("sdk_params"))
                          or _sdk_resolution(entry.get("sdk_params"))
                          or QUALITY_HINTS.get(str(key).lower()))
                add(main.get("flv"), key, height)
                add(main.get("hls") or main.get("m3u8"), key, height)

        params = stream_url.get("flv_pull_url_params") or {}
        for key in ("FULL_HD1", "HD1", "SD2", "SD1"):
            url = (stream_url.get("flv_pull_url") or {}).get(key)
            height = _sdk_resolution(params.get(key)) or QUALITY_HINTS.get(key.lower())
            add(url, key, height)

        add(stream_url.get("hls_pull_url"), "hls", None)
        add(stream_url.get("rtmp_pull_url"), "rtmp", None)

        if not streams:
            logger.warning("TikTok n'a fourni aucune adresse de flux.")
        return streams

    def get_live_url_candidates(self, room_id: str, user: str = None,
                                quality: str = "original") -> list[str]:
        """URL à essayer, la variante demandée en premier.

        Les autres variantes restent en secours : si un CDN répond vide, le
        moteur tente la suivante sans interrompre les autres enregistrements.
        """
        target = quality if quality in QUALITIES else "480p"
        streams = self._collect_streams(room_id, user)
        if not streams:
            return []
        if target == "original":
            ordered = list(streams)
        else:
            wanted = 480
            known = [item for item in streams if item["height"]]
            fitting = [item for item in known if item["height"] <= wanted]
            if fitting:
                best = max(fitting, key=lambda item: item["height"])
            elif known:
                # Aucune variante assez basse : la plus basse disponible.
                best = min(known, key=lambda item: item["height"])
            else:
                best = streams[0]
            ordered = [best] + [item for item in streams if item is not best]
            logger.info("Qualité demandée %s : %s (%s)", target, best["key"],
                        f"{best['height']}p" if best["height"] else "résolution inconnue")
        # Les variantes connues les plus proches de la cible passent avant.
        reference = None if target == "original" else 480

        def distance(indexed):
            index, item = indexed
            if index == 0 or reference is None or not item["height"]:
                return (index, 0)
            return (1, abs(item["height"] - reference))

        ordered = [item for _, item in sorted(enumerate(ordered), key=distance)]
        return [item["url"] for item in ordered]

    def download_live_stream(self, live_url: str):
        """Générateur : renvoie les octets du flux au fur et à mesure."""
        stream = self._http_client_stream.get(live_url, stream=True)
        for chunk in stream.iter_content(chunk_size=4096):
            if chunk:
                yield chunk
