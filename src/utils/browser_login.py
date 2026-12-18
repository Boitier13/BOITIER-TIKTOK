"""Connexion TikTok lue directement dans Edge ou Chrome, sans export manuel.

L'application n'a besoin que d'un cookie de session TikTok. Plutôt que de
demander à l'utilisateur d'installer une extension, d'exporter un fichier JSON
puis de l'importer, on relit la session déjà ouverte dans son navigateur.

Sur Windows, les navigateurs Chromium protègent leurs cookies en deux temps :

* une clé AES de 32 octets est stockée dans ``Local State`` et scellée par
  DPAPI (protection liée au compte Windows) ;
* chaque valeur de cookie est chiffrée en AES-256-GCM avec cette clé, précédée
  de ``v10``.

DPAPI et AES-GCM sont fournis par Windows (crypt32 et bcrypt) : aucune
dépendance supplémentaire n'est ajoutée au produit. Aucune valeur de cookie
n'est journalisée ni incluse dans un message d'erreur.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from time import time

from utils.login_store import parse_cookie_export

WINDOWS_ONLY = "La connexion automatique est disponible sous Windows uniquement."

#: Contrôlé une fois ; isolé dans une constante pour rester testable.
_IS_WINDOWS = sys.platform == "win32"

#: Dossiers des navigateurs compatibles, dans l'ordre de préférence.
BROWSERS = (
    ("Edge", "Microsoft", "Edge"),
    ("Chrome", "Google", "Chrome"),
)

#: Unité de temps de Chromium : microsecondes depuis le 1er janvier 1601.
_CHROMIUM_EPOCH_OFFSET_US = 11644473600 * 1_000_000

_SESSION_HINT = (
    "ouvrez TikTok dans Edge, connectez-vous, puis cliquez de nouveau sur "
    "« Connexion automatique »."
)


class BrowserLoginError(RuntimeError):
    """Cause lisible par l'utilisateur ; ne contient jamais de cookie."""


# --------------------------------------------------------------------- chiffrement
class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.c_void_p)]


class _AuthInfo(ctypes.Structure):
    """Structure BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO (AES-GCM sous Windows)."""

    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("dwInfoVersion", ctypes.c_uint32),
        ("pbNonce", ctypes.c_void_p),
        ("cbNonce", ctypes.c_uint32),
        ("pbAuthData", ctypes.c_void_p),
        ("cbAuthData", ctypes.c_uint32),
        ("pbTag", ctypes.c_void_p),
        ("cbTag", ctypes.c_uint32),
        ("pbMacContext", ctypes.c_void_p),
        ("cbMacContext", ctypes.c_uint32),
        ("cbAAD", ctypes.c_uint32),
        ("cbData", ctypes.c_uint64),
        ("dwFlags", ctypes.c_uint32),
    ]


def dpapi_unprotect(blob: bytes) -> bytes:
    """Déchiffre un bloc scellé par DPAPI pour le compte Windows courant."""
    if not _IS_WINDOWS:
        raise BrowserLoginError(WINDOWS_ONLY)
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = ctypes.c_int

    buffer = ctypes.create_string_buffer(blob, len(blob))
    source = _DataBlob(len(blob), ctypes.cast(buffer, ctypes.c_void_p))
    target = _DataBlob()
    if not crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None,
                                      None, 0, ctypes.byref(target)):
        # Le code Windows est conservé (utile au journal), jamais le contenu.
        raise BrowserLoginError(
            "Windows a refusé de déchiffrer la connexion du navigateur "
            f"(erreur {ctypes.get_last_error()}). Relancez l'application avec "
            "votre session Windows habituelle.")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        kernel32.LocalFree(target.pbData)


def _gcm(key: bytes, nonce: bytes, payload: bytes, tag: bytes = b"",
         encrypt: bool = False) -> bytes:
    """AES-256-GCM par le fournisseur cryptographique de Windows (bcrypt)."""
    if not _IS_WINDOWS:
        raise BrowserLoginError(WINDOWS_ONLY)
    bcrypt = ctypes.WinDLL("bcrypt", use_last_error=True)
    bcrypt.BCryptOpenAlgorithmProvider.argtypes = [
        ctypes.POINTER(ctypes.c_void_p), ctypes.c_wchar_p, ctypes.c_wchar_p,
        ctypes.c_uint32]
    bcrypt.BCryptSetProperty.argtypes = [
        ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint32,
        ctypes.c_uint32]
    bcrypt.BCryptGenerateSymmetricKey.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
        ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    bcrypt.BCryptDestroyKey.argtypes = [ctypes.c_void_p]
    bcrypt.BCryptCloseAlgorithmProvider.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    for name in ("BCryptOpenAlgorithmProvider", "BCryptSetProperty",
                 "BCryptGenerateSymmetricKey"):
        getattr(bcrypt, name).restype = ctypes.c_int32
    buffer_type = ctypes.c_void_p
    for name in ("BCryptEncrypt", "BCryptDecrypt"):
        function = getattr(bcrypt, name)
        function.argtypes = [buffer_type, buffer_type, ctypes.c_uint32,
                             ctypes.c_void_p, buffer_type, ctypes.c_uint32,
                             buffer_type, ctypes.c_uint32,
                             ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32]
        function.restype = ctypes.c_int32

    algorithm = ctypes.c_void_p()
    if bcrypt.BCryptOpenAlgorithmProvider(
            ctypes.byref(algorithm), "AES", None, 0) != 0:
        raise BrowserLoginError("Le chiffrement AES de Windows est indisponible.")
    key_handle = ctypes.c_void_p()
    try:
        mode = ctypes.create_unicode_buffer("ChainingModeGCM")
        if bcrypt.BCryptSetProperty(
                algorithm, "ChainingMode", ctypes.cast(mode, ctypes.c_void_p),
                ctypes.sizeof(mode), 0) != 0:
            raise BrowserLoginError("Windows ne prend pas en charge AES-GCM.")
        key_buffer = ctypes.create_string_buffer(key, len(key))
        if bcrypt.BCryptGenerateSymmetricKey(
                algorithm, ctypes.byref(key_handle), None, 0,
                ctypes.cast(key_buffer, ctypes.c_void_p), len(key), 0) != 0:
            raise BrowserLoginError("La clé de session du navigateur est invalide.")

        nonce_buffer = ctypes.create_string_buffer(nonce, len(nonce))
        tag_buffer = ctypes.create_string_buffer(tag or b"\0" * 16, 16)
        data_buffer = ctypes.create_string_buffer(payload, len(payload))
        info = _AuthInfo()
        info.cbSize = ctypes.sizeof(_AuthInfo)
        info.dwInfoVersion = 1
        info.pbNonce = ctypes.cast(nonce_buffer, ctypes.c_void_p)
        info.cbNonce = len(nonce)
        info.pbTag = ctypes.cast(tag_buffer, ctypes.c_void_p)
        info.cbTag = 16

        output = ctypes.create_string_buffer(len(payload))
        written = ctypes.c_uint32(0)
        function = bcrypt.BCryptEncrypt if encrypt else bcrypt.BCryptDecrypt
        status = function(key_handle, ctypes.cast(data_buffer, ctypes.c_void_p),
                          len(payload), ctypes.byref(info), None, 0,
                          ctypes.cast(output, ctypes.c_void_p), len(payload),
                          ctypes.byref(written), 0)
        if status != 0:
            raise BrowserLoginError(
                "La session enregistrée dans le navigateur n'a pas pu être "
                f"déchiffrée (erreur Windows {status:#x}).")
        return output.raw[:written.value] + (tag_buffer.raw[:16] if encrypt else b"")
    finally:
        if key_handle:
            bcrypt.BCryptDestroyKey(key_handle)
        bcrypt.BCryptCloseAlgorithmProvider(algorithm, 0)


# ------------------------------------------------------------------- déchiffrement
def aes_key_from_local_state(path: Path) -> bytes:
    """Extrait la clé AES des cookies depuis le fichier ``Local State``."""
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
        encoded = state["os_crypt"]["encrypted_key"]
        blob = base64.b64decode(encoded)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BrowserLoginError(
            "La configuration du navigateur est illisible. Rouvrez le "
            "navigateur, puis réessayez.") from exc
    if blob.startswith(b"DPAPI"):
        blob = blob[5:]
    elif blob.startswith(b"APPB"):
        raise BrowserLoginError(
            "Chrome protège ses cookies avec un chiffrement que l'application "
            "ne peut pas lire. Utilisez Edge, qui reste compatible.")
    return dpapi_unprotect(blob)


def decrypt_cookie_value(encrypted: bytes, key: bytes) -> str:
    """Déchiffre la valeur d'un cookie Chromium (format ``v10``)."""
    if not encrypted:
        return ""
    prefix, payload = encrypted[:3], encrypted[3:]
    if prefix in (b"v10", b"v11"):
        if len(payload) < 28:  # 12 octets de nonce + 16 octets d'authentification
            return ""
        plain = _gcm(key, payload[:12], payload[12:-16], payload[-16:])
        return plain.decode("utf-8", errors="replace")
    if prefix == b"v20":
        raise BrowserLoginError(
            "Chrome protège ses cookies avec un chiffrement que l'application "
            "ne peut pas lire. Utilisez Edge, qui reste compatible.")
    # Format antérieur, non chiffré : la valeur est déjà en clair.
    return encrypted.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------- lecture
def user_data_folder(browser: tuple[str, str, str]) -> Path:
    _, vendor, product = browser
    local = os.environ.get("LOCALAPPDATA", "")
    return Path(local) / vendor / product / "User Data"


def profiles(user_data: Path) -> list[Path]:
    """Profils réellement utilisés (``Default``, ``Profile 1``, …)."""
    try:
        candidates = sorted(p for p in Path(user_data).iterdir() if p.is_dir())
    except OSError:
        return []
    found = [p for p in candidates if _cookie_db(p) is not None]
    # « Default » d'abord : c'est le profil de la grande majorité des postes.
    return sorted(found, key=lambda p: (p.name != "Default", p.name))


def _cookie_db(profile: Path) -> Path | None:
    for relative in (Path("Network") / "Cookies", Path("Cookies")):
        candidate = profile / relative
        if candidate.is_file():
            return candidate
    return None


def _session_cookies(database: Path, key: bytes | None) -> list[dict]:
    """Copie la base (le navigateur la verrouille) puis lit les cookies TikTok."""
    temporary = None
    try:
        # Copie plutôt que lecture directe : un navigateur ouvert garde un
        # verrou exclusif sur sa base. Le descripteur est refermé aussitôt.
        handle = tempfile.NamedTemporaryFile(suffix=".cookies", delete=False)
        temporary = Path(handle.name)
        handle.close()
        try:
            temporary.write_bytes(database.read_bytes())
        except OSError:
            # Copie refusée : lecture immuable sans verrou, directement.
            temporary.unlink(missing_ok=True)
            temporary = None
        source = temporary or database
        uri = f"file:{source.as_posix()}?mode=ro"
        if temporary is None:
            uri += "&immutable=1"
        connection = sqlite3.connect(uri, uri=True, timeout=2)
        try:
            rows = connection.execute(
                "SELECT host_key, name, value, encrypted_value, path, "
                "expires_utc FROM cookies "
                "WHERE host_key LIKE '%tiktok.com'").fetchall()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise BrowserLoginError(
            "Le navigateur bloque la lecture de ses cookies. Fermez-le, puis "
            "cliquez de nouveau sur « Connexion automatique ».") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    now_us = int(time() * 1_000_000) + _CHROMIUM_EPOCH_OFFSET_US
    result = []
    for host_key, name, value, encrypted, path, expires_utc in rows:
        if expires_utc and expires_utc < now_us:
            continue  # cookie expiré : inutile de le présenter à TikTok
        if not value:
            value = decrypt_cookie_value(encrypted or b"", key or b"")
        result.append({"domain": host_key, "path": path or "/",
                       "name": name, "value": value, "secure": True})
    return result


def read_browser_login(preferred: str | None = None) -> tuple[dict, str]:
    """Cookies TikTok lus dans le navigateur.

    Retourne ``(cookies, nom_du_navigateur)``. Lève ``BrowserLoginError`` avec
    une explication utilisable quand aucune session n'est trouvée.
    """
    if not _IS_WINDOWS:
        raise BrowserLoginError(WINDOWS_ONLY)
    ordered = list(BROWSERS)
    if preferred:
        ordered.sort(key=lambda b: b[0].lower() != str(preferred).lower())
    problems = []
    for browser in ordered:
        root = user_data_folder(browser)
        for profile in profiles(root):
            database = _cookie_db(profile)
            if database is None:
                continue
            try:
                key = aes_key_from_local_state(root / "Local State")
                rows = _session_cookies(database, key)
            except BrowserLoginError as exc:
                problems.append(f"{browser[0]} : {exc}")
                continue
            if not rows:
                continue
            try:
                return parse_cookie_export(rows), browser[0]
            except ValueError:
                # Cookies TikTok présents mais pas de session connectée.
                problems.append(
                    f"{browser[0]} : aucune session TikTok ouverte dans ce profil.")
    if problems:
        raise BrowserLoginError(f"{problems[0]} Ensuite, {_SESSION_HINT}")
    raise BrowserLoginError(
        "Aucun navigateur compatible n'a été trouvé. Installez Edge ou Chrome, "
        f"puis {_SESSION_HINT}")
