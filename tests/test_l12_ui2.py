"""L12 (December 2026 loop), lane ui2: the second batch of work on the main window.

Real widgets on the offscreen platform; every modal dialog is replaced and no test reads or writes
the user's settings. Finding keys are those of the loop's reviewer reports (UX-U8, ROB-F13, ...)."""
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


def _run_batch(tab, qtbot, folder):
    tab.folder.setText(str(folder))
    tab._run()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)


# =========================================================================== UX-U8 + ROB-F13
@pytest.fixture
def read_only_folder(tmp_path, neutral_plate_tif):
    folder = tmp_path / "stick"
    _copy(neutral_plate_tif, folder, "T4_1.tif")
    folder.chmod(0o555)
    if os.access(str(folder), os.W_OK):
        folder.chmod(0o755)
        pytest.skip("this account can write to a read-only folder")
    yield folder
    folder.chmod(0o755)


@pytest.mark.parametrize("cls,made", [(appui.BatchTab, "per_plate.csv"), (appui.CompareTab, "qc.csv")])
def test_f13_a_read_only_folder_is_measured_into_a_folder_the_user_picks(
        window, qtbot, dialogs, tmp_path, read_only_folder, monkeypatch, cls, made):
    tab, asked = _tab(window, cls), []
    edit = tab.folder if cls is appui.BatchTab else tab.folder["edit"]
    run = tab._run if cls is appui.BatchTab else tab.run
    monkeypatch.setattr(appui, "_ask_other_folder", lambda _p, text: asked.append(text) or bool(dialogs.folder))
    edit.setText(str(read_only_folder))
    run()                                                    # "Cancel": nothing starts
    assert not tab.busy and window.pool.activeThreadCount() == 0
    out = tmp_path / "results"
    out.mkdir()
    dialogs.folder = str(out)
    run()
    assert tab.busy
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert len(asked) == 2 and asked[0].startswith("Results cannot be saved in %s" % read_only_folder)
    assert "you do not have permission to write there" in asked[0]
    assert (out / made).exists() and tab.last_out == str(out)
    assert os.listdir(read_only_folder) == ["T4_1.tif"] and dialogs.of("critical") == []


@pytest.mark.parametrize("label,answer", [("Choose another folder…", True), ("Cancel", False)])
def test_f13_the_question_has_the_two_buttons(window, qtbot, label, answer):
    seen = []

    def click():
        box = QApplication.activeModalWidget()
        seen.append(box.text())
        next(b for b in box.buttons() if b.text().replace("&", "") == label).click()
    QTimer.singleShot(100, click)
    assert appui._ask_other_folder(window, "Results cannot be saved in <b>x</b>.") is answer
    assert seen == ["Results cannot be saved in <b>x</b>."]


@pytest.fixture
def gated_batch(window, qtbot, dialogs, tmp_path, neutral_plate_tif, monkeypatch):
    """A 3-plate batch whose second plate waits until the test opens the gate."""
    tab, gate, calls = _tab(window, appui.BatchTab), threading.Event(), []
    window.tabs.setCurrentIndex(1)
    folder = tmp_path / "plates"
    for i in (1, 2, 3):
        _copy(neutral_plate_tif, folder, "P%d.tif" % i)
    (folder / "old.bmp").write_bytes(b"x")
    real = engine_api.detect_single

    def slow(path, **kw):
        calls.append(os.path.basename(path))
        if len(calls) == 2:
            assert gate.wait(60)
        return real(path, **kw)
    monkeypatch.setattr(engine_api, "detect_single", slow)
    tab.folder.setText(str(folder))
    tab._run()
    qtbot.waitUntil(lambda: len(calls) == 2 and tab.progress.value() == 1, timeout=TIMEOUT)
    yield tab, gate, calls, folder
    gate.set()
    window.pool.waitForDone()


def test_u8_batch_shows_plate_k_of_n_and_can_be_cancelled(window, qtbot, gated_batch):
    tab, gate, calls, folder = gated_batch
    assert tab.status.text() == "Measuring plate 2 of 3…   (plate 1 of 3 done: P1: 5 plaques)"
    assert (tab.progress.maximum(), tab.progress.value()) == (3, 1)
    assert tab.cancel_btn.isVisible() and tab.cancel_btn.isEnabled()
    tab.cancel_btn.click()
    assert not tab.cancel_btn.isEnabled() and tab.status.text().startswith("Stopping after the plate")
    gate.set()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert calls == ["P1.tif", "P2.tif"]
    assert tab.status.text().startswith(
        "Stopped: 2 of 3 images measured; the combined tables were not written")
    assert not (folder / "out_batch" / "per_plate.csv").exists()
    assert (folder / "out_batch" / "P2" / "data-green-P2.csv").exists()
    assert tab.model.rowCount() == 2 and not tab.cancel_btn.isVisible() and tab.run_btn.isEnabled()
    # the next run is not cancelled by the old click, and names the picture it did not measure
    tab._run()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert tab.status.text().startswith("3 images measured") and tab.model.rowCount() == 3
    assert "1 file was not measured: old.bmp (.bmp is not read" in tab.status.text()


def test_u8_closing_during_a_batch_asks_first(window, qtbot, dialogs, gated_batch):
    tab, gate, calls, _folder = gated_batch
    dialogs.question = QMessageBox.No
    assert window.close() is False and window.isVisible() and not tab._stop.is_set()
    (_k, title, text), = dialogs.of("question")
    assert title == "Still running" and text.startswith("A batch is still running.")
    dialogs.question = QMessageBox.Yes
    assert window.close() is True
    gate.set()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert calls == ["P1.tif", "P2.tif"]                      # it stopped after the plate at hand


def test_u8_closing_during_a_comparison_asks_first(window, dialogs):
    tab = _tab(window, appui.CompareTab)
    tab._set_busy(True)
    dialogs.question = QMessageBox.No
    assert window.close() is False
    assert dialogs.of("question")[0][2].startswith("A comparison is still running and cannot be stopped")
    tab._set_busy(False)
    assert window.close() is True and len(dialogs.of("question")) == 1


# =========================================================================== ROB-F16
HINT = "choose Small or Auto"


@pytest.fixture
def dark_folder(tmp_path):
    """dark = nearly black with a dish, flat = one grey level and no dish, empty = a good photo of
    a plate without plaques."""
    import cv2
    import numpy as np
    folder = tmp_path / "exposure"
    folder.mkdir()
    for name, lawn in (("dark", 20), ("empty", 150)):
        img = np.zeros((900, 900, 3), np.uint8)
        cv2.circle(img, (450, 450), 380, (lawn,) * 3, -1)
        cv2.imwrite(str(folder / (name + ".png")), img)
    cv2.imwrite(str(folder / "flat.png"), np.full((900, 900, 3), 120, np.uint8))
    return folder


@pytest.mark.parametrize("name,head,hint", [
    ("dark", "⚠ The image is nearly black: plaques may be missed and counts cannot be trusted.", False),
    ("flat", "⚠ The image has very little contrast: plaques may be missed and counts cannot be trusted.", False),
    ("empty", "⚠ No plaques found with Plaque size: Standard.", True)])
def test_f16_measure_names_the_exposure_not_the_plaque_size(window, qtbot, dialogs, dark_folder, name, head, hint):
    tab = _open(window, qtbot, dialogs, dark_folder / (name + ".png"))
    assert tab.flag_head.text().startswith(head)
    assert (HINT in tab.flag_label.text()) is hint
    assert tab.flag_label.text().count("nearly black") == (name == "dark")      # said once


def test_f16_batch_names_the_exposure_not_the_plaque_size(window, qtbot, dark_folder):
    tab = _tab(window, appui.BatchTab)
    _run_batch(tab, qtbot, dark_folder)
    msg = tab.status.text()
    assert "No plaques found on empty.png with Plaque size: Standard" in msg
    assert "too little contrast to trust the count: dark.png, flat.png (see the Notes column)" in msg


def test_f16_compare_shows_the_warnings_about_the_photos(window, qtbot, dark_folder):
    tab = _tab(window, appui.CompareTab)
    tab.folder["edit"].setText(str(dark_folder))
    tab.run()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    note = tab.qc.text()
    assert "⚠ dark: The image is nearly black (grey levels" in note
    assert "⚠ flat: The image has very little contrast (grey levels" in note
    assert "⚠ flat: No dish found (the image has very little contrast)" in note
    assert "⚠ 0 plaques: dark, flat.  " in note
    assert "⚠ 0 plaques: empty. No plaques found with Plaque size: Standard." in note
    assert note.count(HINT) == 1 and "QC passed" not in note
