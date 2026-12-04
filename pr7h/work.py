"""Work off the window's thread: TMDB requests, downloads, library scans, ffprobe. `run(fn, done, failed)` runs
`fn()` on Qt's thread pool and calls `done(result)` or `failed(message)` back on the window's thread, so the window
never freezes and widgets are only touched where Qt allows it (the original used threads plus Tk's `after`)."""

from __future__ import annotations

import traceback

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from .scrapers import ScrapeError

_alive: set = set()          # the signal carriers of jobs still running (kept from the garbage collector)


class _Carrier(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Job(QRunnable):
    def __init__(self, fn, carrier):
        super().__init__()
        self.fn, self.carrier = fn, carrier

    def run(self):
        try:
            result = self.fn()
        except ScrapeError as e:
            self.carrier.failed.emit(str(e))
        except Exception as e:  # noqa: BLE001 - every failure becomes a message, never a dead thread
            traceback.print_exc()
            self.carrier.failed.emit(f"{type(e).__name__}: {e}")
        else:
            self.carrier.done.emit(result)


def run(fn, done=None, failed=None, owner: QObject | None = None):
    """`owner`: a widget; when it's gone before the job ends, the answer is dropped instead of reaching a deleted
    widget."""
    c = _Carrier()
    _alive.add(c)

    def finish(slot, value):
        _alive.discard(c)
        if owner is not None:
            try:
                owner.objectName()                     # raises once the C++ widget is deleted
            except RuntimeError:
                return
        if slot:
            slot(value)

    c.done.connect(lambda r: finish(done, r))
    c.failed.connect(lambda m: finish(failed, m))
    QThreadPool.globalInstance().start(_Job(fn, c))
    return c
