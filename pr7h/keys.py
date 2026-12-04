"""The user's own API keys (TMDB, Fanart.tv, the Discogs token). PR7-H ships with none: each user gets theirs free from the site.

On Windows they're kept in Credential Manager ("Paragon PR7-H/tmdb"), which Windows protects with the user's login;
the registry, where the other settings live, is plain text any program can read. Elsewhere (tests, Linux) they're in
the settings. Tests never reach Credential Manager: `STORE` is "settings" there."""

from __future__ import annotations

import sys

from . import settings

SERVICES = {"tmdb": "TMDB", "fanart": "Fanart.tv", "discogs": "Discogs"}
TARGET = "Paragon PR7-H/{}"
STORE = "credman" if sys.platform == "win32" else "settings"


def _credman():
    import ctypes
    from ctypes import wintypes

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]

    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
    adv.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wintypes.DWORD]
    adv.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    adv.CredFree.argtypes = [ctypes.c_void_p]
    return ctypes, CREDENTIAL, adv


def _read(service: str) -> str:
    ctypes, CREDENTIAL, adv = _credman()
    p = ctypes.POINTER(CREDENTIAL)()
    if not adv.CredReadW(TARGET.format(service), 1, 0, ctypes.byref(p)):
        return ""
    try:
        c = p.contents
        return bytes(c.CredentialBlob[:c.CredentialBlobSize]).decode("utf-16-le")
    finally:
        adv.CredFree(p)


def _write(service: str, value: str) -> None:
    ctypes, CREDENTIAL, adv = _credman()
    if not value:
        adv.CredDeleteW(TARGET.format(service), 1, 0)
        return
    blob = value.encode("utf-16-le")
    buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
    c = CREDENTIAL(Type=1, TargetName=TARGET.format(service), CredentialBlobSize=len(blob),
                   CredentialBlob=ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)), Persist=2,
                   UserName=SERVICES.get(service, service))
    if not adv.CredWriteW(ctypes.byref(c), 0):
        raise OSError(ctypes.get_last_error(), "Credential Manager refused the key")


def get(service: str) -> str:
    if STORE == "credman":
        try:
            return _read(service)
        except OSError:
            return ""
    return settings.get(f"key_{service}", "")


def put(service: str, value: str) -> None:
    value = (value or "").strip()
    if STORE == "credman":
        _write(service, value)
    else:
        settings.set(f"key_{service}", value)


def tmdb():
    from .scrapers import TMDB
    return TMDB(get("tmdb"))


def fanart():
    from .scrapers import FanartTV
    return FanartTV(get("fanart"))
