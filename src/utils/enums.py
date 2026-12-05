"""Messages et statuts partagés par l'application.

Tous les textes destinés à l'utilisateur sont en français. Les exceptions
techniques restent en anglais pour faciliter le diagnostic dans les journaux.
"""
from enum import Enum, IntEnum


class StatusCode(IntEnum):
    OK = 200
    REDIRECT = 302
    MOVED = 301


class TikTokError(Enum):
    """Messages d'erreur affichés dans l'interface et le journal."""

    def __str__(self):
        return str(self.value)

    COUNTRY_BLACKLISTED = (
        "TikTok restreint cette requête (connexion ou pays requis). "
        "Ouvrez la connexion TikTok dans l'application, importez vos cookies, "
        "puis réessayez."
    )

    ACCOUNT_PRIVATE = (
        "Ce compte est privé : une connexion TikTok est requise. "
        "Importez vos cookies depuis l'application, puis réessayez."
    )

    ACCOUNT_PRIVATE_FOLLOW = (
        "Ce compte est privé. Suivez le créateur pour accéder à son LIVE."
    )

    LIVE_RESTRICTION = (
        "TikTok a restreint l'accès à ce LIVE. Ouvrez le LIVE dans votre navigateur, "
        "validez une éventuelle connexion ou vérification, puis réimportez votre "
        "connexion TikTok et réessayez."
    )

    USERNAME_ERROR = "Pseudo ou identifiant de LIVE introuvable."

    ROOM_ID_ERROR = "Impossible de déterminer l'identifiant du LIVE."

    USER_NOT_CURRENTLY_LIVE = "Ce créateur n'est pas en direct actuellement."

    RETRIEVE_LIVE_URL = (
        "Impossible de récupérer l'adresse du flux vidéo. Réessayez plus tard."
    )

    INVALID_TIKTOK_LIVE_URL = "Ce lien n'est pas un lien LIVE TikTok valide."

    WAF_BLOCKED = (
        "Votre adresse IP est bloquée par TikTok. Changez de réseau ou de connexion."
    )
