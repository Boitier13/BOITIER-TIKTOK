"""Connexion automatique lue dans Edge/Chrome : sélection et déchiffrement.

Les tests de chiffrement réel (DPAPI + AES-GCM) ne s'exécutent que sous
Windows : ce sont les seuls appels qui ne peuvent pas être simulés, et ils
valident le code ctypes livré dans l'application.
"""

import ctypes
import sqlite3
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from utils import browser_login
from utils.browser_login import (BrowserLoginError, _session_cookies, decrypt_cookie_value,
                                 profiles, read_browser_login)


def make_database(path: Path, rows):
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE cookies (host_key TEXT, name TEXT, value TEXT, "
                       "encrypted_value BLOB, path TEXT, expires_utc INTEGER)")
    connection.executemany("INSERT INTO cookies VALUES (?, ?, ?, ?, ?, ?)", rows)
    connection.commit()
    connection.close()
    return path


def test_reads_only_tiktok_cookies_and_skips_expired_ones(tmp_path):
    base = make_database(tmp_path / "Cookies", [
        (".tiktok.com", "sessionid_ss", "SESSION", b"", "/", 0),
        (".tiktok.com", "tt-target-idc", "eu-test", b"", "/", 0),
        (".tiktok.com", "perime", "vieux", b"", "/", 1),
        (".example.com", "sessionid_ss", "AUTRE_SITE", b"", "/", 0),
    ])
    cookies = _session_cookies(base, key=None)
    assert {row["name"] for row in cookies} == {"sessionid_ss", "tt-target-idc"}
    assert all(row["domain"].endswith("tiktok.com") for row in cookies)


def test_locked_database_is_still_readable(tmp_path, monkeypatch):
    base = make_database(tmp_path / "Cookies", [
        (".tiktok.com", "sessionid_ss", "SESSION", b"", "/", 0)])
    original = Path.read_bytes

    def refuse(self):
        if self.name == "Cookies":
            raise PermissionError("fichier verrouillé par le navigateur")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", refuse)
    cookies = _session_cookies(base, key=None)
    assert cookies[0]["name"] == "sessionid_ss"


def test_profiles_puts_default_first(tmp_path):
    for name in ("Profile 2", "Profile 1", "Default", "Crashpad"):
        folder = tmp_path / name
        (folder / "Network").mkdir(parents=True)
        if name != "Crashpad":
            (folder / "Network" / "Cookies").write_bytes(b"")
    assert [p.name for p in profiles(tmp_path)] == ["Default", "Profile 1", "Profile 2"]


def test_v20_cookies_are_refused_with_a_useful_message():
    with pytest.raises(BrowserLoginError) as error:
        decrypt_cookie_value(b"v20" + b"\0" * 40, b"k" * 32)
    assert "Edge" in str(error.value)


def test_missing_browser_is_explained_without_technical_detail(tmp_path, monkeypatch):
    monkeypatch.setattr(browser_login, "_IS_WINDOWS", True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    with pytest.raises(BrowserLoginError) as error:
        read_browser_login()
    message = str(error.value)
    assert "Edge" in message and "Local State" not in message


def test_browser_login_selects_edge_session(tmp_path, monkeypatch):
    monkeypatch.setattr(browser_login, "_IS_WINDOWS", True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    edge = tmp_path / "Microsoft" / "Edge" / "User Data"
    (edge / "Default" / "Network").mkdir(parents=True)
    (edge / "Local State").write_text("{}", encoding="utf-8")
    make_database(edge / "Default" / "Network" / "Cookies", [
        (".tiktok.com", "sessionid_ss", "SESSION", b"", "/", 0)])
    monkeypatch.setattr(browser_login, "aes_key_from_local_state", lambda path: b"k" * 32)
    cookies, label = read_browser_login()
    assert label == "Edge"
    assert cookies == {"sessionid_ss": "SESSION"}


def test_profile_without_tiktok_login_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(browser_login, "_IS_WINDOWS", True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    edge = tmp_path / "Microsoft" / "Edge" / "User Data"
    (edge / "Default" / "Network").mkdir(parents=True)
    (edge / "Local State").write_text("{}", encoding="utf-8")
    make_database(edge / "Default" / "Network" / "Cookies", [
        (".tiktok.com", "tt-target-idc", "eu-test", b"", "/", 0)])
    monkeypatch.setattr(browser_login, "aes_key_from_local_state", lambda path: b"k" * 32)
    with pytest.raises(BrowserLoginError) as error:
        read_browser_login()
    assert "Connexion automatique" in str(error.value)


# --------------------------------------------------------- chiffrement réel Windows
def _dpapi_protect(blob: bytes) -> bytes:
    class Blob(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.c_void_p)]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(Blob), ctypes.c_wchar_p, ctypes.POINTER(Blob),
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Blob)]
    crypt32.CryptProtectData.restype = ctypes.c_int
    source_buffer = ctypes.create_string_buffer(blob, len(blob))
    source = Blob(len(blob), ctypes.cast(source_buffer, ctypes.c_void_p))
    target = Blob()
    assert crypt32.CryptProtectData(ctypes.byref(source), "test", None, None, None,
                                    0, ctypes.byref(target))
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        kernel32.LocalFree(target.pbData)


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI et CNG propres à Windows")
def test_dpapi_roundtrip_returns_the_same_key():
    secret = b"cle-de-session-32-octets-abcdefgh"
    assert browser_login.dpapi_unprotect(_dpapi_protect(secret)) == secret


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI et CNG propres à Windows")
def test_gcm_cookie_roundtrip_matches_chromium_format():
    key = bytes(range(32))
    nonce = bytes(range(12))
    plain = "SESSION-TIKTOK-TEST".encode()
    sealed = browser_login._gcm(key, nonce, plain, encrypt=True)
    assert len(sealed) == len(plain) + 16  # le sceau d'authentification fait 16 octets
    assert decrypt_cookie_value(b"v10" + nonce + sealed, key) == plain.decode()
