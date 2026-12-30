"""Start PR7-H.

    PR7-H.exe [files and folders ...]     add them to the list (in the PR7-H window that's open already: Explorer's
                                          "Rename with PR7-H" on 20 selected files starts PR7-H 20 times, and they all
                                          end up in one window)
    PR7-H.exe --tags [folders and files]  open them in TAGS (Explorer's "Tag with PR7-H"), in the open window too
    PR7-H.exe -new-window ...             a window of its own
    PR7-H.exe --register / --unregister   "Rename with PR7-H" on Explorer's menu for files and folders (the installer
                                          runs these)
    PR7-H.exe --version
    PR7-H.exe --selftest FOLDER OUT.json  rename the folder's files offscreen and back, and write what happened (CI
                                          checks the installed program with it; settings go to a temp folder)
"""

from __future__ import annotations

import getpass
import hashlib
import json
import os
import sys

TIMEOUT_MS = 1500


def server_name() -> str:
    """One window per user: a local socket named after the user (hashed: names must be plain)."""
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001 - no user name: one name for all
        user = "user"
    return "Paragon-PR7-H-" + hashlib.sha1(user.encode()).hexdigest()[:12]


def parse(argv: list[str]) -> tuple[list[str], bool]:
    """(files and folders, new window) from the command line."""
    paths, new = [], False
    for a in argv:
        low = a.lower().lstrip("-")
        if low in ("new-window", "newwindow"):
            new = True
        elif not a.startswith("-"):
            paths.append(os.path.abspath(a.strip('"')))
    return paths, new


def wants_tags(argv: list[str]) -> bool:
    """--tags: the files are for the TAGS section (Explorer's "Tag with PR7-H")."""
    return any(a.startswith("-") and a.lower().lstrip("-") == "tags" for a in argv)


def hand_over(paths: list[str], section: str | None = None) -> bool:
    """If a PR7-H window is open, give it the files (for `section`: "tags", or the renamer) and return True."""
    from PySide6.QtNetwork import QLocalSocket
    s = QLocalSocket()
    s.connectToServer(server_name())
    if not s.waitForConnected(TIMEOUT_MS):
        return False
    s.write(json.dumps({"paths": paths, "section": section}).encode() + b"\n")
    s.flush()
    s.waitForBytesWritten(TIMEOUT_MS)
    # The window closes the connection once it has the message: wait for that, so this process doesn't end before
    # it's delivered (a named pipe on Windows); then close our end if it hasn't.
    if not s.waitForDisconnected(TIMEOUT_MS):
        s.disconnectFromServer()
    return True


def listen(window):
    """Take files from later launches (hand_over) into this window. None if another PR7-H holds the name."""
    from PySide6.QtNetwork import QAbstractSocket, QLocalServer
    server = QLocalServer(window)
    if not server.listen(server_name()):
        # On Linux a PR7-H that crashed leaves its socket file behind: clear it, unless a live window answers there.
        if server.serverError() == QAbstractSocket.SocketError.AddressInUseError and not _answers():
            QLocalServer.removeServer(server_name())
            if server.listen(server_name()):
                return _serve(window, server)
        return None
    return _serve(window, server)


def _answers() -> bool:
    from PySide6.QtNetwork import QLocalSocket
    s = QLocalSocket()
    s.connectToServer(server_name())
    ok = s.waitForConnected(300)
    s.abort()
    return ok


def _serve(window, server):
    def connection():
        sock = server.nextPendingConnection()
        if sock is None:
            return
        buf = bytearray()
        done = []

        def read():
            buf.extend(bytes(sock.readAll()))
            if buf.endswith(b"\n") and not done:
                done.append(True)
                try:
                    msg = json.loads(buf.decode())
                except ValueError:
                    return
                if msg.get("section") == "tags":
                    window.open_tags(list(msg.get("paths") or []))
                elif msg.get("paths"):
                    window.open_paths(list(msg["paths"]))
                if window.isMinimized():
                    window.showNormal()
                window.raise_()
                window.activateWindow()
                sock.disconnectFromServer()
        sock.readyRead.connect(read)
        sock.disconnected.connect(read)
        if sock.bytesAvailable():      # on Windows the message can be here before readyRead is connected
            read()
    server.newConnection.connect(connection)
    window.instance_server = server
    return server


# mutagen.File chooses one of these at run time, so PyInstaller can't see them: the build must collect them all
TAG_FORMAT_MODULES = ("mp3", "flac", "oggvorbis", "oggopus", "oggspeex", "oggflac", "mp4", "asf", "wavpack",
                      "monkeysaudio", "musepack", "wave", "aiff", "trueaudio", "dsf", "apev2", "id3")


def _missing_tag_formats() -> list[str]:
    import importlib
    missing = []
    for name in TAG_FORMAT_MODULES:
        try:
            importlib.import_module("mutagen." + name)
        except ImportError:
            missing.append(name)
    return missing


def _tag_selftest() -> str:
    """TAGS' engine writes a title into a WAV made here and reads it back: the tag engine works in the build."""
    import tempfile
    import wave

    from .tagger import tags as engine
    path = os.path.join(tempfile.mkdtemp(), "selftest.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * 800)
    try:
        engine.save(path, {"TITLE": ["PR7-H selftest"]})
        return (engine.read(path).fields.get("TITLE") or [""])[0]
    except Exception as e:  # noqa: BLE001 - reported in the output
        return f"{type(e).__name__}: {e}"


def selftest(folder: str, out: str) -> int:
    """Rename every file in `folder` (upper case and a number), then undo, offscreen, and write the names seen at each
    step. CI runs it with the installed exe, so Qt, the fonts, mutagen and Pillow are shown to be in the build."""
    import tempfile
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["PR7H_DATA"] = tempfile.mkdtemp()
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
    result: dict = {}
    try:
        from PySide6.QtGui import QFontDatabase

        from . import __version__, theme
        from .main_window import MainWindow, apply_look
        app = QApplication.instance() or QApplication(sys.argv[:1])
        theme.load_fonts()
        apply_look(app)
        w = MainWindow()
        w.answers.update({"confirm": True, "error": lambda text: result.setdefault("errors", []).append(text)})
        w.show()
        w.open_paths([folder])
        before = sorted(os.listdir(folder))
        w.add_method("case").case = "upper"
        w.add_method("number")
        w.refresh()
        w.start_batch()
        renamed = sorted(os.listdir(folder))
        w.undo_batch()
        after = sorted(os.listdir(folder))
        w.close()
        try:
            import mutagen  # noqa: F401
            import PIL  # noqa: F401
            libs = True
        except ImportError:
            libs = False
        result.update({"version": __version__, "before": before, "renamed": renamed, "after": after,
                       "fonts": all(f in QFontDatabase.families() for f in ("Inter", "Bebas Neue")), "libraries": libs,
                       "tags": _tag_selftest(), "tag_formats_missing": _missing_tag_formats()})
    except Exception as e:  # noqa: BLE001 - reported in the output
        result = {"error": f"{type(e).__name__}: {e}"}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(result, fh)
    return 0 if "renamed" in result else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--version"]:
        from . import __version__
        print(__version__)
        return 0
    if argv[:1] == ["--selftest"] and len(argv) == 3:
        return selftest(argv[1], argv[2])
    if argv[:1] and argv[0] in ("--register", "--unregister"):
        from . import shell
        return shell.run(argv[0])
    paths, new = parse(argv)
    section = "tags" if wants_tags(argv) else None
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from . import settings, theme
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setOrganizationName("Paragon")
    app.setApplicationName("PR7-H")
    if not new and hand_over(paths, section):
        return 0
    from . import finish, harvester
    harvester.tools_on_path()  # FFmpeg / ffprobe / Deno the YT-DLP button fetched: found by every part of PR7-H
    theme.set_finish(finish.start(settings.get("finish", "obsidian")))
    theme.load_fonts()
    from .main_window import MainWindow, apply_look
    apply_look(app)
    icon = os.path.join(os.path.dirname(__file__), "icons", "app.ico")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    w = MainWindow()
    # Explorer starts one PR7-H per selected file, all at once: if another of them took the name first, hand over to
    # it instead of opening a second window.
    if not new and listen(w) is None and hand_over(paths, section):
        w.deleteLater()
        return 0
    if section == "tags":
        w.open_tags(paths)
    elif paths:
        w.open_paths(paths)
    # one finish for the family: follow a switch made in another family app (finish.py)
    from PySide6.QtCore import QTimer
    _follow = QTimer(w)
    _follow.timeout.connect(lambda: finish.follow(theme.FINISH, w.set_finish))
    _follow.start(2000)
    w.show()
    from . import update_ui
    update_ui.start(w)  # a check for updates, once a day
    from . import harvester_ui
    harvester_ui.startup_ytdlp_check(w)  # and for yt-dlp, the original's check
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
