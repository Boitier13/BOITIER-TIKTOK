"""Utilitaires partagés (Termux, système, cookies)."""


def read_cookies(root_dir):
    """Retourne la connexion TikTok enregistrée localement."""
    from utils.login_store import load_login_settings
    return load_login_settings(root_dir)


def is_termux() -> bool:
    """True si l'application tourne dans Termux (sans curl_cffi TLS)."""
    import distro
    import platform

    return platform.system().lower() == "linux" and distro.like() == ""


def is_windows() -> bool:
    import platform

    return platform.system().lower() == "windows"


def is_linux() -> bool:
    import platform

    return platform.system().lower() == "linux"
