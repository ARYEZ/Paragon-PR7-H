"""The TAGS section's settings: PR7-H's own (HKCU\\Software\\Paragon\\PR7-H), in a group of their own ("tagger/..."),
so PR7-L's keys (last_dir, column_widths, open_paths ...) never collide with the renamer's. The code that came from
PR7-L calls these exactly as it called PR7-L's settings."""

from __future__ import annotations

from .. import settings as _app

GROUP = "tagger/"


def get(key: str, default: str = "") -> str:
    return _app.get(GROUP + key, default)


def get_bool(key: str, default: bool = False) -> bool:
    return _app.get_bool(GROUP + key, default)


def get_int(key: str, default: int = 0) -> int:
    return _app.get_int(GROUP + key, default)


def get_list(key: str) -> list:
    return _app.get_list(GROUP + key)


def set(key: str, value) -> None:  # noqa: A001 - settings.set reads naturally
    _app.set(GROUP + key, value)


# ------------------------------------------------------------------------------------------------ from PR7-L
NOT_CARRIED = {"finish", "geometry", "discogs_token"}   # the finish and window are PR7-H's; the token goes to keys


def migrate_from_pr7l() -> list[str]:
    """Once, the first time PR7-H 0.8 starts: PR7-L's settings (HKCU\\Software\\Paragon\\PR7-L) become the TAGS
    section's: saved actions, export templates, the filter history, ID3 options, the folders that were open, the
    columns ... and the Discogs token goes to Credential Manager with the other keys. PR7-L's own settings are left
    as they are (it still works until it's uninstalled). Returns the keys brought over."""
    from PySide6.QtCore import QSettings
    if _app.get_bool(GROUP + "migrated", False):
        return []
    old = QSettings(QSettings.defaultFormat(), QSettings.UserScope, "Paragon", "PR7-L")
    new = _app._s()
    done = []
    for key in old.allKeys():
        if key in NOT_CARRIED or new.contains(GROUP + key):
            continue
        new.setValue(GROUP + key, old.value(key))
        done.append(key)
    token = old.value("discogs_token")
    if token:
        from .. import keys
        if not keys.get("discogs"):
            keys.put("discogs", str(token))
            done.append("discogs_token")
    new.setValue(GROUP + "migrated", True)
    new.sync()
    return done
