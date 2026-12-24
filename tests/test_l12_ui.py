"""L12 (December 2026 loop), lane ui: the main window's Measure, Batch and Compare tabs.

Real widgets on the offscreen platform; every modal dialog is replaced. Finding keys are those of
the loop's reviewer reports (UX-U1, ROB-F7, ...)."""
import os
import shutil
import sys

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import Qt                                      # noqa: E402
from PySide6.QtTest import QTest                                   # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox   # noqa: E402

from app import engine_api, style                                  # noqa: E402
from app import ui as appui                                        # noqa: E402

TIMEOUT = 120_000
PLATE_6 = os.path.join(ROOT, "Test_plates", "large", "Plate_6.tif")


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


# =========================================================================== UX-U1
def _edited(window, qtbot, dialogs, tmp_path, plate):
    tab = _open(window, qtbot, dialogs, _copy(plate, tmp_path / "a"))
    ed = tab.editor
    ed.select_uids([ed.plaques[0]["_uid"]])
    ed._remove_selected()
    assert ed.dirty
    dialogs.seen.clear()
    return tab


def _saved_csv(tmp_path):
    return tmp_path / "a" / "out" / "data-green-neutral_plate.csv"


def test_u1_close_cancel_keeps_the_window_and_the_edits(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    n = len(tab.editor.plaques)
    dialogs.question = QMessageBox.Cancel
    assert window.close() is False and window.isVisible()
    assert [d[1] for d in dialogs.of("question")] == ["Unsaved edits"]
    assert dialogs.of("question")[0][2].startswith("neutral_plate.tif has unsaved edits")
    assert dialogs.buttons == QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
    assert len(tab.editor.plaques) == n and tab.editor.dirty
    assert not _saved_csv(tmp_path).exists()


def test_u1_close_save_writes_the_edited_plate_then_closes(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    n = len(tab.editor.plaques)
    dialogs.question = QMessageBox.Save
    assert window.close() is True and not window.isVisible()
    assert len(_saved_csv(tmp_path).read_text().strip().splitlines()) == n + 1


def test_u1_close_discard_closes_without_writing(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    dialogs.question = QMessageBox.Discard
    assert window.close() is True
    assert not _saved_csv(tmp_path).exists()


def test_u1_a_failed_save_keeps_the_window_open(window, qtbot, dialogs, tmp_path, neutral_plate_tif, monkeypatch):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)

    def boom():
        raise OSError("disk full")
    monkeypatch.setattr(tab.editor, "save", boom)
    dialogs.question = QMessageBox.Save
    assert window.close() is False and window.isVisible() and tab.editor.dirty
    assert dialogs.of("critical") == [("critical", "Save failed", "disk full")]


def test_u1_nothing_unsaved_closes_without_a_question(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    tab.save()
    assert ("information", "Saved") in [d[:2] for d in dialogs.seen]
    dialogs.seen.clear()
    assert window.close() is True and dialogs.seen == []


def test_u1_opening_another_image_offers_save_too(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    ed = tab.editor
    other = _copy(neutral_plate_tif, tmp_path / "b", "other.tif")
    dialogs.question = QMessageBox.Cancel
    _open(window, qtbot, dialogs, other)
    assert tab.editor is ed and ed.dirty
    dialogs.question = QMessageBox.Save
    _open(window, qtbot, dialogs, other)
    assert _saved_csv(tmp_path).exists() and tab.image_path == other and not tab.editor.dirty
