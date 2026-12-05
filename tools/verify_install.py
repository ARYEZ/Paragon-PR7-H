"""Check a real install of PR7-H-Setup.exe (CI, Windows): python tools/verify_install.py installed|uninstalled

`installed` runs the installed PR7-H.exe offscreen on a folder of files (--selftest): it renames them (upper case
and a number) and undoes it, which shows the frozen program has Qt, the Inter fonts, mutagen and Pillow. It also checks
"Rename with PR7-H" and "Tag with PR7-H" on Explorer's menu. `uninstalled` checks all of it is gone."""
import json
import os
import subprocess
import sys
import tempfile
import time
import winreg
from pathlib import Path

HKCU = winreg.HKEY_CURRENT_USER
APP = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "PR7-H"
SHORTCUT = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Paragon PR7-H.lnk"
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{3FA27636-2A77-4815-B2CF-00BABAAF7502}_is1"
MENUS = (r"Software\Classes\*\shell\PR7H", r"Software\Classes\Directory\shell\PR7H",
         r"Software\Classes\Directory\Background\shell\PR7H")
# "Tag with PR7-H" (PR7-L's entry, 0.8.0): folders and music files, opening them in TAGS
TAG_MENUS = (r"Software\Classes\Directory\shell\PR7HTags", r"Software\Classes\SystemFileAssociations\.mp3\shell\PR7HTags",
             r"Software\Classes\SystemFileAssociations\.flac\shell\PR7HTags")


def value(path, name=""):
    try:
        with winreg.OpenKey(HKCU, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def check(ok, what, p):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        p.append(what)


def installed():
    p = []
    exe = APP / "PR7-H.exe"
    for f in (exe, APP / "unins000.exe", APP / "_internal" / "pr7h" / "fonts" / "Inter-Regular.ttf",
              APP / "_internal" / "pr7h" / "fonts" / "BebasNeue-Regular.ttf",
              APP / "_internal" / "pr7h" / "icons" / "app.ico"):
        check(f.is_file(), f"file {f}", p)
    check(SHORTCUT.is_file(), "Start menu shortcut", p)
    check(value(UNINSTALL, "DisplayName") == "Paragon PR7-H", "Installed apps entry", p)
    for key in MENUS:
        cmd = value(key + r"\command") or ""
        check(value(key) == "Rename with PR7-H" and str(exe).lower() in cmd.lower(), f"Explorer menu {key}: {cmd}", p)
    for key in TAG_MENUS:
        cmd = value(key + r"\command") or ""
        check(value(key) == "Tag with PR7-H" and "--tags" in cmd and str(exe).lower() in cmd.lower(),
              f"Explorer menu {key}: {cmd}", p)
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d) / "Files"
        folder.mkdir()
        for name in ("alpha.txt", "beta.txt", "gamma.txt"):
            (folder / name).write_text(name)
        out = Path(d) / "out.json"
        subprocess.run([str(exe), "--selftest", str(folder), str(out)], timeout=180, check=False)
        got = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
        check(got.get("renamed") == ["ALPHA_01.txt", "BETA_02.txt", "GAMMA_03.txt"],
              f"PR7-H.exe renames files ({got})", p)
        check(got.get("after") == ["alpha.txt", "beta.txt", "gamma.txt"], "and undoes it", p)
        check(got.get("fonts") is True, "Inter and Bebas Neue fonts", p)
        check(got.get("libraries") is True, "mutagen and Pillow are in the build", p)
        check(got.get("tags") == "PR7-H selftest", f"TAGS' engine writes and reads a tag ({got.get('tags')})", p)
        check(got.get("tag_formats_missing") == [], f"every mutagen format is in the build ({got.get('tag_formats_missing')})", p)
    return p


def uninstalled():
    deadline = time.time() + 60
    while True:
        p = []
        check(not (APP / "PR7-H.exe").exists(), "program files removed", p)
        check(not SHORTCUT.exists(), "Start menu shortcut removed", p)
        check(value(UNINSTALL, "DisplayName") is None, "Installed apps entry removed", p)
        for key in MENUS + TAG_MENUS:
            check(value(key) is None, f"Explorer menu removed: {key}", p)
        if not p or time.time() > deadline:
            return p
        print("... waiting for the uninstaller to finish")
        time.sleep(3)


if __name__ == "__main__":
    problems = {"installed": installed, "uninstalled": uninstalled}[sys.argv[1]]()
    print("\nALL OK" if not problems else f"\n{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)
