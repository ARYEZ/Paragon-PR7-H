import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PARAGON_FAMILY_FILE"] = os.path.join(tempfile.mkdtemp(prefix="family-"), "finish")  # never the real choice
os.environ["PR7H_DATA"] = tempfile.mkdtemp(prefix="pr7h-data-")


@pytest.fixture(scope="session")
def qapp(tmp_path_factory):
    # Tests never write the real settings: QSettings goes to INI files in a temp folder.
    from PySide6.QtCore import QSettings, QThreadPool
    from PySide6.QtWidgets import QApplication
    from pr7h import theme
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("settings")))
    app = QApplication.instance() or QApplication([])
    theme.load_fonts()
    from pr7h.main_window import apply_look
    apply_look(app)
    yield app
    QThreadPool.globalInstance().waitForDone(15000)
    for w in app.topLevelWidgets():
        w.close()
    app.processEvents()


@pytest.fixture(autouse=True)
def own_data(tmp_path, monkeypatch):
    """Each test its own data folder (history, presets) and no PyRenamer presets but the ones it makes."""
    monkeypatch.setenv("PR7H_DATA", str(tmp_path / "_data"))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "_home"))
    yield


@pytest.fixture(autouse=True)
def free_windows():
    """After each test, every window and dialog it left is closed and really deleted. deleteLater() alone waits for an
    event loop pytest never runs, so they piled up (57,000 widgets by the end), and every finish switch restyled all
    of them: minutes on CI's Windows runner once each window carried the TAGS section. Work still on the thread pool
    finishes first, so nothing answers into a deleted widget."""
    yield
    from PySide6.QtCore import QCoreApplication, QEvent, QThreadPool
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    QThreadPool.globalInstance().waitForDone(15000)
    app.processEvents()
    for w in app.topLevelWidgets():
        w.close()
        w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


@pytest.fixture
def clean_settings(qapp):
    from PySide6.QtCore import QSettings
    s = QSettings(QSettings.defaultFormat(), QSettings.Scope.UserScope, "Paragon", "PR7-H")
    s.clear(); s.sync()
    yield
    s.clear(); s.sync()


def wait_until(qapp, cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


@pytest.fixture
def wait(qapp):
    return lambda cond, timeout=10.0: wait_until(qapp, cond, timeout)


@pytest.fixture
def folder(tmp_path):
    """A folder of files to rename: three episodes, notes, a subfolder with one more file."""
    d = tmp_path / "Show"
    d.mkdir()
    for n in ("show.s01e02.mkv", "show.s01e10.mkv", "show.s01e01.mkv", "notes.txt"):
        (d / n).write_text(n)
    (d / "Extras").mkdir()
    (d / "Extras" / "trailer.mp4").write_text("trailer")
    return d


def names(d):
    return sorted(p.name for p in Path(d).iterdir())


@pytest.fixture
def window(qapp, clean_settings):
    from pr7h.main_window import MainWindow
    w = MainWindow()
    w.answers["error"] = lambda text: pytest.fail(f"PR7-H showed an error: {text}")
    w.answers["confirm"] = True
    w.answers["info"] = None
    w.resize(1300, 800)
    w.show()
    qapp.processEvents()
    yield w
    w.close()
    w.deleteLater()
    qapp.processEvents()


@pytest.fixture
def web(monkeypatch):
    """Recorded TMDB / Fanart.tv answers instead of the internet, and keys to ask with."""
    from pr7h import keys, scrapers
    from tmdb_fake import FakeWeb
    fake = FakeWeb()
    monkeypatch.setattr(scrapers, "fetch", fake)
    monkeypatch.setattr(keys, "STORE", "settings")
    return fake


@pytest.fixture
def no_ffprobe(monkeypatch):
    from pr7h import nfo
    monkeypatch.setattr(nfo, "probe", lambda video, run=None: None)


# ------------------------------------------------------------------------------------------------ TAGS (from PR7-L)
def open_tags(paths=None, client=None):
    """A PR7-H window showing TAGS, with `paths` loaded (as PR7-L's MainWindow(paths) did); returns the section.
    Questions are answered as PR7-L's tests answered its message boxes (unsaved edits: discard; confirm: yes), and
    errors are kept in page.errors. page.close() closes the whole window (the cache closes with it)."""
    from PySide6.QtWidgets import QApplication
    from pr7h import settings
    from pr7h.main_window import MainWindow
    settings.set("section", "renamer")      # not TAGS: it would bring back the folders open last time at once
    w = MainWindow()
    page = w.tags
    page.errors = []
    w.answers.update({"save_tags": False, "confirm": True, "info": None, "error": page.errors.append})
    if client is not None:
        page.client = client
    if paths:
        page._restored = True
    w.resize(1300, 800)
    w.show()
    w.show_section("tags")
    if paths:
        page.load([str(p) for p in paths])
    QApplication.processEvents()

    def close():
        w.close()
        w.deleteLater()
        QApplication.processEvents()
        return True
    page.close = close
    return page
