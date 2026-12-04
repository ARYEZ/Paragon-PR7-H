"""Windows: "Rename with PR7-H" on Explorer's right-click menu for files and folders, as Advanced Renamer adds its
own entry, and "Tag with PR7-H" on folders and music files (PR7-L's entry, as Mp3tag adds its own), which opens them
in TAGS. Per user (HKEY_CURRENT_USER): no administrator rights. unregister() removes exactly what register() wrote.

Explorer starts the program once per selected item; app.py gathers them all into one window."""

from __future__ import annotations

import os
import sys
from pathlib import Path

VERB = "PR7H"
TITLE = "Rename with PR7-H"
# Files (every type), folders, and the empty space inside a folder (its contents: %V is the folder).
KEYS = {rf"Software\Classes\*\shell\{VERB}": "%1", rf"Software\Classes\Directory\shell\{VERB}": "%1",
        rf"Software\Classes\Directory\Background\shell\{VERB}": "%V"}
TAG_VERB = "PR7HTags"
TAG_TITLE = "Tag with PR7-H"


def tag_keys() -> list[str]:
    """Folders, and every music file type the TAGS section reads (as PR7-L registered its "PR7-L")."""
    from .tagger.tags import AUDIO_EXTENSIONS
    return [rf"Software\Classes\Directory\shell\{TAG_VERB}"] + [
        rf"Software\Classes\SystemFileAssociations\{ext}\shell\{TAG_VERB}" for ext in sorted(AUDIO_EXTENSIONS)]


def available() -> bool:
    return os.name == "nt"


def launcher() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    return [str(pyw if pyw.exists() else py), "-m", "pr7h"]


def command(arg: str = "%1", tags: bool = False) -> str:
    exe = " ".join(f'"{p}"' if (" " in p or p.lower().endswith(".exe")) else p for p in launcher())
    return exe + (" --tags" if tags else "") + f' "{arg}"'


def icon() -> str:
    return f"{sys.executable},0" if getattr(sys, "frozen", False) else str(Path(__file__).parent / "icons" / "app.ico")


def _set(path: str, values: dict):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_WRITE) as k:
        for name, val in values.items():
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)


def _get(path: str, name: str = ""):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _delete_tree(path: str):
    import winreg
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS)
    except OSError:
        return
    while True:
        try:
            sub = winreg.EnumKey(k, 0)
        except OSError:
            break
        _delete_tree(f"{path}\\{sub}")
    winreg.CloseKey(k)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


def register() -> None:
    for key, arg in KEYS.items():
        # MultiSelectModel=Player: Windows 11 shows the entry however many items are selected (the default stops at 15)
        _set(key, {"": TITLE, "Icon": icon(), "MultiSelectModel": "Player"})
        _set(key + r"\command", {"": command(arg)})
    for key in tag_keys():
        _set(key, {"": TAG_TITLE, "Icon": icon(), "MultiSelectModel": "Player"})
        _set(key + r"\command", {"": command("%1", tags=True)})
    _notify()


def unregister() -> None:
    for key in list(KEYS) + tag_keys():
        _delete_tree(key)
    _notify()


def _notify():
    """Explorer reads the menu again (SHCNE_ASSOCCHANGED), as PR7-L did after registering."""
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:  # noqa: BLE001 - only a refresh
        pass


def registered() -> bool:
    return available() and all(_get(k) == TITLE for k in KEYS) and all(_get(k) == TAG_TITLE for k in tag_keys())


def run(action: str) -> int:
    """The installer's and the command line's --register / --unregister."""
    if not available():
        print("Explorer integration is for Windows.")
        return 1
    try:
        {"--register": register, "--unregister": unregister}[action]()
    except OSError as e:
        print(f"{action} failed: {e}")
        return 2
    return 0
