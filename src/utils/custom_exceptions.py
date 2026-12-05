"""Exceptions applicatives."""


class BoitierError(Exception):
    """Base de toutes les erreurs de BOITIER TIKTOK LIVE."""

    def __init__(self, message):
        super().__init__(message)


class UserLiveError(BoitierError):
    """Erreur liée au statut du créateur (hors ligne, privé, etc.)."""


class LiveNotFound(BoitierError):
    """Aucun flux exploitable n'a pu être trouvé."""
