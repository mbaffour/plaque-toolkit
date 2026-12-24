"""L12 (December 2026 loop), lane ui3: what the desktop verifier found (V-desktop-1 to 8).

Real widgets on the offscreen platform; every modal dialog is replaced and no test reads or writes
the user's settings. The background check runs only in the tests about it, with a stand-in process."""
import os
import shutil
import sys
import threading

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import Qt, QTimer                                      # noqa: E402
from PySide6.QtTest import QTest                                   # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox   # noqa: E402

from app import engine_api, style                                  # noqa: E402
from app import ui as appui                                        # noqa: E402

TIMEOUT = 120_000
PLATE_6 = os.path.join(ROOT, "Test_plates", "large", "Plate_6.tif")


@pytest.fixture(autouse=True)
def _legend_key_as_package():
    """As in test_ct_r1_measure.py: other test files put plaque_stats/ itself on sys.path, which
    hides the package the app imports legend_key from. Undone for these tests."""
    def ours(k):
        return k == "plaque_stats" or k.startswith("plaque_stats.") or k == "legend_key"
    path, mods = list(sys.path), {k: v for k, v in sys.modules.items() if ours(k)}
    for k in mods:
        del sys.modules[k]
    sys.path[:] = [ROOT] + [p for p in sys.path if os.path.abspath(p) not in (
        ROOT, os.path.join(ROOT, "plaque_stats"), os.path.join(ROOT, "plaque_stats", "agreement"))]
    yield
    for k in [k for k in sys.modules if ours(k)]:
        del sys.modules[k]
    sys.modules.update(mods)
    sys.path[:] = path


class Dialogs:
    def __init__(self):
        self.seen = []                          # (kind, title, text)
        self.question = QMessageBox.Discard
        self.buttons = None
        self.open_path = ""
        self.folder = ""

    def of(self, kind):
        return [d for d in self.seen if d[0] == kind]


@pytest.fixture
def dialogs(monkeypatch):
    d = Dialogs()
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, _n=name, **k: d.seen.append((_n, a[1], a[2])) or QMessageBox.Ok))

    def question(*a, **k):
        d.seen.append(("question", a[1], a[2]))
        d.buttons = a[3]
        return d.question
    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (d.open_path, "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: d.folder))
    return d


@pytest.fixture
def window(qtbot, dialogs):
    win = appui.MainWindow()
    qtbot.addWidget(win)
    win.show()
    win.resize(1320, 880)
    qtbot.wait(50)
    return win


@pytest.fixture
def themed(qapp):
    """The app's real stylesheet (launch() applies it), so what is drawn is what users see."""
    old = qapp.styleSheet()
    qapp.setStyleSheet(style.get_stylesheet("light"))
    yield
    qapp.setStyleSheet(old)


def _tab(window, cls):
    return window.findChild(cls)


def _copy(src, folder, name=None):
    folder.mkdir(parents=True, exist_ok=True)
    return shutil.copy(str(src), str(folder / (name or os.path.basename(str(src)))))


def _mode_index(key):
    return [k for _l, k, _h in appui.MODES].index(key)


def _open(window, qtbot, dialogs, path, scale=None):
    tab = window.measure_tab
    tab.mode.setCurrentIndex(_mode_index("current"))
    if scale:
        tab.scale_box.set_scale(scale)
    dialogs.open_path = str(path)
    tab.open_btn.click()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    return tab


def _run_batch(window, qtbot, folder, scale="standard"):
    tab = window.batch_tab
    tab.folder.setText(str(folder))
    tab.scale_box.set_scale(scale)
    tab._run()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    return tab


# =========================================================================== V-desktop-2
def test_v2_batch_legend_keys_have_the_names_the_run_used(window, qtbot, dialogs, tmp_path,
                                                          neutral_plate_tif):
    """x.tif and x.png: each plate keeps its own key and text, and the status counts real files."""
    import cv2
    src = tmp_path / "in"
    _copy(PLATE_6, src, "x.tif")
    cv2.imwrite(str(src / "x.png"), cv2.imread(neutral_plate_tif))
    tab = _run_batch(window, qtbot, src, scale="auto")
    dest = tmp_path / "keys"
    dest.mkdir()
    dialogs.folder = str(dest)
    tab.key_btn.click()
    per_plate = {"x_tif": ["key.png", "key.tif", "text.txt"], "x_png": ["key.png", "text.txt"]}
    for name, ends in per_plate.items():
        for end in ends:
            f = "out_%s_legend_%s" % (name, end)
            assert (dest / f).read_bytes() == (src / "out_batch" / name / f).read_bytes()
    texts = {n: (dest / ("out_%s_legend_text.txt" % n)).read_text(encoding="utf-8") for n in per_plate}
    assert texts["x_tif"] != texts["x_png"]                      # one replaced the other before
    saved = sorted(os.listdir(dest))
    assert saved == sorted(["out_%s_legend_%s" % (n, e) for n, ends in per_plate.items() for e in ends]
                           + ["batch_legend_" + e for e in ("key.png", "key.svg", "key.pdf", "text.txt")])
    assert "Legend keys saved (%d files)" % len(saved) in window.statusBar().currentMessage()
    assert dialogs.seen == []
    # one plate selected keeps its run name; without the run's names the same rule is applied
    from app import batch_key
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir(); two.mkdir()
    batch_key.save_keys(tab._all_df, ["x.png"], str(one), names=tab._out_names)
    batch_key.save_keys(tab._all_df, ["x.png"], str(two))
    assert sorted(os.listdir(one)) == sorted(os.listdir(two)) == [
        "out_x_png_legend_key.png", "out_x_png_legend_text.txt"]
