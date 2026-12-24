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

from l12_small_standin import SmallPass, alive                      # noqa: E402
from app import engine_api, small_check, style                                  # noqa: E402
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
    # one plate at a time, in this process: the gate above cannot reach plates measured in the
    # process pool that folders of three or more images otherwise use (L12 SP-4)
    monkeypatch.setattr(appui.batch_measure, "MIN_POOL_IMAGES", 10 ** 9)
    tab.folder.setText(str(folder))
    tab._run()
    qtbot.waitUntil(lambda: len(calls) == 2 and tab.progress.value() == 1, timeout=TIMEOUT)
    yield tab, gate, calls, folder
    gate.set()
    window.pool.waitForDone()


def test_u8_batch_shows_plate_k_of_n_and_can_be_cancelled(window, qtbot, gated_batch):
    tab, gate, calls, folder = gated_batch
    assert tab.status.text() == "Measuring…   1 of 3 plates done   (latest: P1: 5 plaques)"
    assert (tab.progress.maximum(), tab.progress.value()) == (3, 1)
    assert tab.cancel_btn.isVisible() and tab.cancel_btn.isEnabled()
    tab.cancel_btn.click()
    assert not tab.cancel_btn.isEnabled() and tab.status.text().startswith("Stopping: no new plate is started")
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


# =========================================================================== ACC-3
SMALL_LINE = ("Standard found 5; the Small pass finds 42. If this plate has small plaques, choose Small "
              "or Auto and detect again (on large haloed plaques the Small pass also outlines dark "
              "centres, so more is not always better).")


@pytest.fixture
def small_pass(monkeypatch, tmp_path_factory):
    """The check's process replaced by one that waits for its gate (since V-desktop-1 it is a
    process of its own, so a stand-in function in this process would never be called)."""
    p = SmallPass(tmp_path_factory.mktemp("small"))
    monkeypatch.delenv("PLAQUE_NO_SMALL_CHECK", raising=False)     # the suite runs with it off
    monkeypatch.setattr(small_check, "command", p.command)
    yield p
    p.open_gate()


def test_acc3_the_small_pass_runs_behind_a_standard_result(window, qtbot, dialogs, tmp_path,
                                                           neutral_plate_tif, small_pass):
    tab = _open(window, qtbot, dialogs, neutral_plate_tif, scale="standard")
    # the result is on screen and the tab is free while the check still runs
    assert tab.model.rowCount() == 5 and tab.open_btn.isEnabled()
    qtbot.waitUntil(lambda: small_pass.calls == [("neutral_plate.tif", False)], timeout=TIMEOUT)
    assert small_pass.pids != [os.getpid()] and "Small pass" not in tab.flag_label.text()
    small_pass.open_gate()
    qtbot.waitUntil(lambda: SMALL_LINE in tab.flag_label.text(), timeout=TIMEOUT)
    assert "⚠ Standard found" not in tab.flag_label.text()              # information, not a warning
    ed = tab.editor
    ed.select_uids([ed.plaques[0]["_uid"]]); ed._remove_selected()      # an edit keeps the line
    assert SMALL_LINE in tab.flag_label.text() and tab.det["n_plaques"] == 5


def test_acc3_the_answer_for_an_earlier_image_is_dropped(window, qtbot, dialogs, tmp_path,
                                                         neutral_plate_tif, small_pass):
    tab = _open(window, qtbot, dialogs, _copy(neutral_plate_tif, tmp_path / "a", "first.tif"), scale="standard")
    qtbot.waitUntil(lambda: len(small_pass.calls) == 1, timeout=TIMEOUT)
    first, (pid,) = tab._small_job, small_pass.pids
    small_pass.n = 5                                                    # for the second image
    dialogs.open_path = str(_copy(neutral_plate_tif, tmp_path / "b", "second.tif"))
    tab.open_btn.click()
    qtbot.waitUntil(lambda: not alive(pid), timeout=2000)               # ended, not waited for
    small_pass.open_gate()
    qtbot.waitUntil(lambda: len(small_pass.calls) == 2 and tab._small_done, timeout=TIMEOUT)
    assert tab.image_path.endswith("second.tif") and "Small pass" not in tab.flag_label.text()
    tab._small_counted(first, "SMALL_PASS_COUNT 42")                    # even if it arrives late
    assert "Small pass" not in tab.flag_label.text()


@pytest.mark.parametrize("mode,scale,called", [("current", "small", False), ("current", "auto", False),
                                               ("published", "standard", True)])
def test_acc3_only_after_standard(window, qtbot, dialogs, neutral_plate_tif, small_pass, mode, scale, called):
    tab = window.measure_tab
    small_pass.open_gate()
    tab.mode.setCurrentIndex(_mode_index(mode)); tab.scale_box.set_scale(scale)
    dialogs.open_path = str(neutral_plate_tif)
    tab.open_btn.click()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert (tab._small_job is not None) is called
    qtbot.waitUntil(lambda: tab._small_job is None, timeout=TIMEOUT)
    assert small_pass.calls == ([("neutral_plate.tif", True)] if called else [])
    assert ("choose Small and detect again" in tab.flag_label.text()) is called


def test_acc3_on_the_bundled_sample(window, qtbot, dialogs, monkeypatch):
    monkeypatch.delenv("PLAQUE_NO_SMALL_CHECK", raising=False)     # the real check, real detector
    sample = os.path.join(ROOT, "app", "resources", "sample.tif")
    tab = _open(window, qtbot, dialogs, sample, scale="standard")
    qtbot.waitUntil(lambda: "Standard found 16; the Small pass finds 42." in tab.flag_label.text(), timeout=TIMEOUT)
    assert tab._metrics["count"].text() == "16"
    assert tab._small_job is None                                  # nothing left running behind


# =========================================================================== UX-U18
@pytest.fixture
def ini(tmp_path):
    """A settings file in the test's own folder; the user's real settings are never touched."""
    from PySide6.QtCore import QSettings
    return lambda: QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)


def _new_window(qtbot, settings):
    win = appui.MainWindow(settings=settings)
    qtbot.addWidget(win)
    win.show()
    return win


def test_u18_choices_come_back_at_the_next_launch(qtbot, dialogs, ini, tmp_path, monkeypatch):
    first = _new_window(qtbot, ini())
    default = first._prefs()
    first.resize(770, 600)
    m, b, c = first.measure_tab, first.batch_tab, first.compare_tab
    m.mode.setCurrentIndex(_mode_index("sensitive")); m.scale_box.set_scale("auto"); m.plate.setValue(85)
    b.mode.setCurrentIndex(_mode_index("published")); b.scale_box.set_scale("small"); b.key_cb.setChecked(True)
    c.plate.setValue(60.5); c.key_cb.setChecked(False)
    dialogs.folder = str(tmp_path)
    b._pick()
    want = first._prefs()
    assert want != default and first.close() is True

    starts = []
    second = _new_window(qtbot, ini())
    assert second._prefs() == want
    assert (second.width(), second.height()) == (770, 600)          # the offscreen screen is 800 x 800
    assert second.measure_tab._mode_key() == "sensitive" and second.measure_tab.scale_box.scale() == "auto"
    assert second.batch_tab.scale_box.scale() == "small" and second.batch_tab.folder.text() == ""
    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        staticmethod(lambda *a, **k: starts.append(a[2]) or ""))
    second.batch_tab._pick()
    assert starts == [str(tmp_path)]

    dialogs.question = QMessageBox.Yes
    second.reset_to_defaults()
    assert second._prefs() == default and ini().allKeys() == []
    assert dialogs.of("question")[-1][1] == "Reset to defaults"


def test_u18_the_measure_key_switch_is_remembered(qtbot, dialogs, ini, neutral_plate_tif):
    win = _new_window(qtbot, ini())
    tab = _open(win, qtbot, dialogs, neutral_plate_tif)
    assert not tab.editor.key_cb.isChecked()                             # the default is unchanged
    tab.editor.key_cb.setChecked(True)
    assert win.close() is True
    tab = _open(_new_window(qtbot, ini()), qtbot, dialogs, neutral_plate_tif)
    assert tab.editor.key_cb.isChecked()


def test_u18_unusable_stored_values_fall_back(qtbot, ini):
    s = ini()
    for k, v in {"measure/dish_mm": "wide", "batch/dish_mm": "-3", "measure/engine": "magic",
                 "measure/size_other": "huge", "compare/key_on_figure": "maybe", "window/width": "x"}.items():
        s.setValue(k, v)
    s.sync()
    win = _new_window(qtbot, ini())
    assert win._prefs() == win._defaults


def test_u18_a_window_without_a_store_remembers_nothing(window, monkeypatch):
    monkeypatch.setattr(appui, "QSettings", None)                        # any use would raise
    assert window.settings is None and window.close() is True


def test_u18_reset_waits_for_a_running_job(window, dialogs):
    window.batch_tab._set_busy(True)
    window.reset_to_defaults()
    assert dialogs.seen == [] and "Wait until the running job" in window.statusBar().currentMessage()
    window.batch_tab._set_busy(False)
    names = [a.text() for m in window.menuBar().findChildren(appui.QMenu) for a in m.actions()]
    assert "Reset to defaults…" in names


# =========================================================================== UX-U4
def test_u4_the_plate_gets_more_of_the_window(window, qtbot, dialogs, tmp_path, themed):
    tab = _open(window, qtbot, dialogs, _copy(PLATE_6, tmp_path / "a"))
    window.resize(1320, 880)
    qtbot.wait(300)
    vp = tab.editor.view.viewport()
    share = 100.0 * vp.width() * vp.height() / (1320 * 880)
    assert share > 26 and vp.height() > 400                   # it was 21.3 % and 326 px
    assert tab.img_info.isVisible() and "Plate_6.tif" in tab.img_info.text()
    assert not tab.mode_help.isVisible() and "maintained engine" in tab.mode.toolTip()
    page = window.tabs.widget(0)
    assert page.verticalScrollBar().maximum() == 0


def test_u4_what_left_the_toolbar_is_in_the_more_menu(window, qtbot, dialogs, neutral_plate_tif, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    ed = _open(window, qtbot, dialogs, neutral_plate_tif).editor
    acts = {a.text(): a for a in ed.more_menu.actions()}
    acts["Select all plaques"].trigger()
    assert len(ed.selected) == len(ed.plaques) == 5
    acts["Deselect all"].trigger()
    assert not ed.selected

    def sub(name):
        m = acts[name].menu()
        m.aboutToShow.emit()
        return {a.text(): a for a in m.actions()}
    assert sub("Labels on the plaques")["numbers"].isChecked()
    sub("Labels on the plaques")["none"].trigger()
    assert ed.label_mode == "none" and sub("Labels on the plaques")["none"].isChecked()
    assert sub("Scale bar length")["Auto"].isChecked()
    sub("Scale bar length")["5 mm"].trigger()
    assert ed._scalebar_mm == 5.0 and ed.scale_combo.currentText() == "5 mm"
    for mm in (7.0, 8.0):                                      # "Custom…" asks every time
        monkeypatch.setattr(QInputDialog, "getDouble", staticmethod(lambda *a, **k: (mm, True)))
        sub("Scale bar length")["Custom…"].trigger()
        assert ed._scalebar_mm == mm
    picked = []
    monkeypatch.setattr("app.plaque_canvas.QColorDialog.getColor",
                        staticmethod(lambda *a, **k: picked.append(1) or a[0]))
    acts["Scale bar colour…"].trigger()
    assert picked == [1]
    # every tool and the everyday buttons are still in the row
    qtbot.wait(100)
    assert all(b.isVisible() for b in ed._btns.values())
    assert ed.rm_btn.isVisible() and ed.undo_btn.isVisible() and ed.trace_tol.isVisible()


# =========================================================================== UX-U12, Help, labels
def test_u12_results_are_cleared_by_a_new_run_and_marked_when_the_settings_change(
        window, qtbot, tmp_path, neutral_plate_tif, monkeypatch):
    window.tabs.setCurrentIndex(1)
    tab, folder = _tab(window, appui.BatchTab), tmp_path / "plates"
    _copy(neutral_plate_tif, folder)
    _run_batch(tab, qtbot, folder)
    assert tab.model.rowCount() == 1 and not tab.old_label.isVisible()
    tab.plate.setValue(85)
    assert tab.old_label.isVisible() and tab.old_label.text() == (
        "⚠ These results are from an earlier run: %s (Current, Standard, dish 100 mm). Press Run "
        "batch to measure with the settings above." % folder)
    tab.plate.setValue(100)
    assert not tab.old_label.isVisible()                       # back to what the table was made with
    for change, undo in ((lambda: tab.scale_box.set_scale("small"), lambda: tab.scale_box.set_scale("standard")),
                         (lambda: tab.mode.setCurrentIndex(0), lambda: tab.mode.setCurrentIndex(1)),
                         (lambda: tab.watershed.setChecked(True), lambda: tab.watershed.setChecked(False)),
                         (lambda: tab.folder.setText(str(tmp_path)), lambda: tab.folder.setText(str(folder) + os.sep))):
        change()
        assert tab.old_label.isVisible()
        undo()
        assert not tab.old_label.isVisible()
    # a new run: nothing of the old one is on screen while it works, or after it fails
    monkeypatch.setattr(appui.messages, "show_error", lambda *a: None)
    monkeypatch.setattr(engine_api, "detect_single", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(appui.batch_measure, "batch_measure", lambda *a, **k: 1 / 0)
    tab._run()
    assert tab.model.rowCount() == 0 and tab.last_out is None and not tab.open_btn.isEnabled()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert tab.status.text() == "The batch did not finish." and not tab.old_label.isVisible()


def test_u12_the_folder_changed_during_the_run(window, qtbot, gated_batch, tmp_path):
    tab, gate, _calls, folder = gated_batch
    tab.folder.setText(str(tmp_path))
    gate.set()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert tab.old_label.isVisible() and str(folder) in tab.old_label.text()


def test_help_starts_with_start_here(window, monkeypatch):
    opened = []
    monkeypatch.setattr(appui, "_open_doc", lambda name, *a: opened.append(name))
    menu = next(m for m in window.menuBar().findChildren(appui.QMenu) if m.title() == "&Help")
    first = menu.actions()[0]
    first.trigger()
    assert first.text() == "Start here" and opened == ["START_HERE.md"]
    assert os.path.exists(appui._resolve_doc("START_HERE.md")[0])


def test_the_app_calls_the_editor_menu_by_its_label(window, qtbot, dialogs, neutral_plate_tif):
    tab = _open(window, qtbot, dialogs, neutral_plate_tif)
    label = next(b.text() for b in tab.editor.findChildren(appui.QPushButton) if b.menu() is tab.editor.more_menu)
    assert label == "More ▾"
    with open(appui.__file__, encoding="utf-8") as fh:
        src = fh.read()
    assert "Export ▾" not in src and "Export →" not in src
    with open(os.path.join(ROOT, "docs", "USER_GUIDE.md"), encoding="utf-8") as fh:
        assert "**More ▾**" in fh.read()


# =========================================================================== SP-3
def _written(folder):
    """{file: bytes} of an 'out' folder; the run record without its time and random id."""
    import json
    out = {}
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name), "rb") as fh:
            out[name] = fh.read()
    meta = json.loads(out["run_metadata.json"])
    out["run_metadata.json"] = {k: v for k, v in meta.items()
                                if k not in ("timestamp_utc", "run_id", "previous_runs")}
    return out


@pytest.mark.parametrize("what", ["save", "export_all"])
def test_sp3_the_files_are_the_same_and_written_off_the_ui_thread(window, qtbot, dialogs, tmp_path,
                                                                  monkeypatch, what):
    tab = _open(window, qtbot, dialogs, _copy(PLATE_6, tmp_path / "a"))
    window.pool.waitForDone(); qtbot.wait(50)
    ed = tab.editor
    ed.select_uids([ed.plaques[3]["_uid"]]); ed._remove_selected()        # an edited plate, with
    ed.key_cb.setChecked(True)                                            # the key on the figure
    ed.scale_combo.setCurrentIndex(3); ed.label_combo.setCurrentIndex(1)
    out = tmp_path / "a" / "out"
    getattr(ed, what)()                                                   # the editor's own code
    want, hint = _written(out), ed.hint.text()
    shutil.rmtree(out)

    ed._mark_dirty()
    ui_thread, table_on, marked_on = threading.get_ident(), [], []
    real_table, real_mark = engine_api.measure_table, ed.mark_saved
    monkeypatch.setattr(engine_api, "measure_table",
                        lambda *a, **k: table_on.append((threading.get_ident(),
                                                         QApplication.overrideCursor() is not None)) or real_table(*a, **k))
    monkeypatch.setattr(ed, "mark_saved", lambda: marked_on.append(threading.get_ident()) or real_mark())
    if what == "save":
        tab.save_btn.click()
        assert [d[1] for d in dialogs.of("information")] == ["Saved"]
    else:
        next(b for b in ed.findChildren(appui.QPushButton) if "Export all" in b.text()).click()
        assert ed.hint.text() == hint
    assert table_on and all(t != ui_thread and waiting for t, waiting in table_on)
    assert marked_on == [ui_thread] and not ed.dirty and not tab.saving
    assert QApplication.overrideCursor() is None
    got = _written(out)
    assert sorted(got) == sorted(want) and got == want


def test_sp3_the_window_is_alive_but_takes_no_input_while_it_saves(window, qtbot, dialogs, tmp_path,
                                                                   neutral_plate_tif, monkeypatch):
    import plaque_gui
    tab = _open(window, qtbot, dialogs, _copy(neutral_plate_tif, tmp_path / "a"))
    gate, seen, real = threading.Event(), [], plaque_gui.save_results
    monkeypatch.setattr(plaque_gui, "save_results", lambda *a, **k: gate.wait(30) and real(*a, **k))

    def during():
        # timers run (the window repaints); a second save, a close and an edit do not get through
        seen.append((tab.saving, tab._save_results(), window.close()))
        gate.set()
    QTimer.singleShot(50, during)
    assert tab._save_results() is True and seen == [(True, False, False)]
    assert window.isVisible() and (tmp_path / "a" / "out" / "data-green-neutral_plate.csv").exists()


@pytest.mark.parametrize("what,title", [("save", "Save failed"), ("export_all", "Export failed")])
def test_sp3_a_failed_write_is_reported_and_the_edits_stay_unsaved(window, qtbot, dialogs, tmp_path,
                                                                   neutral_plate_tif, monkeypatch, what, title):
    import plaque_gui
    tab = _open(window, qtbot, dialogs, _copy(neutral_plate_tif, tmp_path / "a"))

    def full(*a, **k):
        raise OSError("No space left on device")
    monkeypatch.setattr(plaque_gui, "save_results", full)
    monkeypatch.setattr(plaque_gui, "save_figure", full)
    tab.editor._mark_dirty()
    getattr(tab, what)()
    box, = [b for b in tab.findChildren(QMessageBox) if b.isVisible()]          # V-desktop-3
    assert box.windowTitle() in (title, "") and box.text() == (                 # no title on macOS
        "Could not save the results of neutral_plate.tif in the folder “out”: there is no room left there "
        "(disk full). Free some space or choose another folder, then save it again.")
    assert "No space left on device" in box.detailedText()
    assert dialogs.of("information") == [] and tab.editor.dirty and QApplication.overrideCursor() is None


def test_sp3_a_save_does_not_wait_for_a_running_batch(gated_batch, window, qtbot, tmp_path, neutral_plate_tif):
    _tab_b, _gate, _calls, _folder = gated_batch
    tab = window.measure_tab
    tab.image_path = str(_copy(neutral_plate_tif, tmp_path / "m"))
    import cv2
    img = cv2.imread(tab.image_path)
    tab.on_detected({"orig_bgr": img, "display_rgb": img[:, :, ::-1].copy(), "plaques": [], "n_plaques": 0})
    assert tab._save_results() is True                         # the batch is still at its gate
    assert (tmp_path / "m" / "out" / "data-green-neutral_plate.csv").exists()


def test_u18_remembered_measuring_choices_are_named_at_launch(qtbot, ini):
    """Supervisor follow-up: a dish size or plaque size carried over from the last session changes
    every mm value, so the window says which ones it is using; a first launch says nothing."""
    first = _new_window(qtbot, ini())
    assert not first.measure_tab.remembered.isVisibleTo(first.measure_tab)
    first.measure_tab.plate.setValue(60.0)
    first.batch_tab.plate.setValue(55.0)
    assert first.close() is True
    again = _new_window(qtbot, ini())
    # V-desktop-6: each tab names its own, on the tab (the status bar said it once, cut off)
    for tab, mm in ((again.measure_tab, 60), (again.batch_tab, 55)):
        assert tab.remembered.isVisibleTo(tab)
        assert tab.remembered.text.text() == ("Using your settings from last time: dish %d mm. "
                                              "View > Reset to defaults puts them back." % mm)
    assert not again.compare_tab.remembered.isVisibleTo(again.compare_tab)


def test_acc3_the_background_check_can_be_switched_off(window, qtbot, dialogs, neutral_plate_tif,
                                                       small_pass, monkeypatch):
    """Supervisor follow-up (full run of 2026-12-24): PLAQUE_NO_SMALL_CHECK=1 starts no check."""
    monkeypatch.setenv("PLAQUE_NO_SMALL_CHECK", "1")
    tab = _open(window, qtbot, dialogs, neutral_plate_tif, scale="standard")
    assert tab.model.rowCount() == 5
    qtbot.wait(200)
    assert small_pass.calls == [] and tab._small_job is None
