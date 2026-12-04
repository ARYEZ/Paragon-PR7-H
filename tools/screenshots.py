"""Screenshots of the real window (offscreen) renaming stand-in files: python tools/screenshots.py OUT_DIR"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

_cfg = Path(tempfile.gettempdir()) / "pr7h_offscreen.json"
_cfg.write_text(json.dumps({"screens": [{"name": "s", "x": 0, "y": 0, "width": 3200, "height": 2200,
                                          "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
os.environ.setdefault("QT_QPA_PLATFORM", f"offscreen:configfile={_cfg}")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
work = Path(tempfile.mkdtemp())
os.environ["PR7H_DATA"] = str(work / "data")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(work / "settings"))
from pr7h import theme  # noqa: E402
from pr7h.main_window import MainWindow, apply_look  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/screenshots")
out.mkdir(parents=True, exist_ok=True)
app = QApplication([])
theme.load_fonts()
apply_look(app)
show = work / "The Northern Line" / "Season 1"
show.mkdir(parents=True)
for i, title in enumerate(["pilot", "the.night.shift", "signal.failure", "end.of.the.line", "terminus",
                           "mind.the.gap", "last.train", "northbound"], 1):
    (show / f"the.northern.line.s01e{i:02d}.{title}.720p.WEB-DL.mkv").write_text("x")
(show / "the.northern.line.s01e01.pilot.nfo").write_text("<episodedetails/>")


def settle(sec=0.5):
    end = time.time() + sec
    while time.time() < end:
        app.processEvents(); time.sleep(.02)


def shot(w, name):
    settle(.3)
    w.grab().save(str(out / f"{name}.png"))
    print(out / f"{name}.png")


w = MainWindow()
w.answers.update({"error": lambda t: print("error:", t), "info": None, "confirm": True})
w.resize(1440, 860)
w.show()
w.open_paths([str(show)])
w.filter.setText(".mkv")
rm = w.add_method("replace")
rm.find, rm.replace, rm.regex = r"\.(720p|1080p).*$", "", True
rp = w.add_method("replace")
rp.find, rp.replace = ".", " "
w.add_method("case")
tv = w.add_method("tv")
tv.show_name, tv.position, tv.separator = "The Northern Line", "prefix", " - "
cut = w.add_method("replace")
cut.find, cut.replace, cut.regex = r"The Northern Line S01e\d+ ", "", True
w.methods_changed(select=3)
w.refresh()
shot(w, "main_window")
w.set_finish("aurora")
shot(w, "main_window_aurora")
w.set_finish("obsidian")
w.close()
