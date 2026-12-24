"""L12 (December 2026 loop), lane ui3: what the desktop verifier found (V-desktop-1 to 8).

Real widgets on the offscreen platform; every modal dialog is replaced and no test reads or writes
the user's settings. The background check runs only in the tests about it, with a stand-in process."""
import os
import shutil
import subprocess
import sys
import threading
import time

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


# =========================================================================== V-desktop-1
@pytest.fixture
def small_pass(monkeypatch, tmp_path_factory):
    """The background check switched on, its process a stand-in that never answers by itself."""
    p = SmallPass(tmp_path_factory.mktemp("small"))
    monkeypatch.delenv("PLAQUE_NO_SMALL_CHECK", raising=False)
    monkeypatch.setattr(small_check, "command", p.command)
    yield p
    p.open_gate()


def _checking(window, qtbot, dialogs, path, small_pass):
    """The Measure tab with `path` open and its check in progress; the check's process id."""
    tab = _open(window, qtbot, dialogs, path, scale="standard")
    qtbot.waitUntil(lambda: len(small_pass.pids) == 1, timeout=TIMEOUT)
    return tab, small_pass.pids[0]


@pytest.mark.parametrize("work", ["open", "redetect", "batch", "compare", "validate"])
def test_v1_work_the_user_starts_does_not_wait_for_the_check(window, qtbot, dialogs, tmp_path, monkeypatch,
                                                             neutral_plate_tif, small_pass, work):
    """From the click to the first line of the work itself. The stand-in check takes 90 s: before,
    each of these waited for all of it. (0.3 s is the aim, measured on an idle machine; the limit
    here leaves room for a busy one.)"""
    folder = tmp_path / "in"
    _copy(neutral_plate_tif, folder)
    tab, pid = _checking(window, qtbot, dialogs, neutral_plate_tif, small_pass)
    began = []

    def begins(*a, **k):
        began.append(time.perf_counter())
        raise SystemExit("far enough")
    monkeypatch.setattr(engine_api, "detect_single", begins)
    monkeypatch.setattr(appui.batch_measure, "batch_measure", begins)
    monkeypatch.setattr(appui, "_compare_job", begins)
    monkeypatch.setattr(appui.validate, "validate", begins)
    monkeypatch.setattr(appui.validate, "collect_label_files", lambda d: (["labels_x.json"], []))
    window.batch_tab.folder.setText(str(folder))
    window.compare_tab.folder["edit"].setText(str(folder))
    window.validate_tab.labels.setText(str(folder))
    button = {"open": tab.open_btn, "redetect": tab.redetect_btn, "batch": window.batch_tab.run_btn,
              "compare": window.compare_tab.run_btn, "validate": window.validate_tab.run_btn}[work]
    clicked = time.perf_counter()
    button.click()
    qtbot.waitUntil(lambda: bool(began), timeout=20_000)
    print("V1 delay %s %.3f s" % (work, began[0] - clicked))
    assert began[0] - clicked < 1.0
    qtbot.waitUntil(lambda: not alive(pid), timeout=5000)
    window.pool.waitForDone()


def test_v1_no_check_while_a_batch_runs_and_one_answer_per_result(window, qtbot, dialogs, tmp_path,
                                                                  neutral_plate_tif, small_pass):
    tab, pid = _checking(window, qtbot, dialogs, neutral_plate_tif, small_pass)
    _copy(neutral_plate_tif, tmp_path / "in")
    window.batch_tab.folder.setText(str(tmp_path / "in"))
    window.batch_tab._run()
    assert tab._small_job is None
    tab._start_small_check()                             # as when a detection ends during the run
    assert tab._small_job is None
    qtbot.waitUntil(lambda: not window.batch_tab.busy, timeout=TIMEOUT)
    # made again for the plate still on screen, now that nothing else runs
    small_pass.open_gate()
    qtbot.waitUntil(lambda: "the Small pass finds 42" in tab.flag_label.text(), timeout=TIMEOUT)
    assert len(small_pass.pids) == 2 and tab.det["n_plaques"] == 5
    window.batch_tab._run()
    qtbot.waitUntil(lambda: not window.batch_tab.busy, timeout=TIMEOUT)
    qtbot.wait(300)
    assert len(small_pass.pids) == 2 and tab._small_job is None         # answered: not asked twice


def test_v1_closing_the_window_ends_the_check(window, qtbot, dialogs, neutral_plate_tif, small_pass):
    tab, pid = _checking(window, qtbot, dialogs, neutral_plate_tif, small_pass)
    assert alive(pid)
    t0 = time.perf_counter()
    assert window.close() is True
    assert not alive(pid) and time.perf_counter() - t0 < 1.5
    tab._start_small_check()                             # a run that ends after the window closed
    assert tab._small_job is None


@pytest.mark.skipif(os.name != "posix", reason="Windows does not tell a process its parent is gone")
def test_v1_the_check_ends_when_the_app_is_killed(tmp_path):
    """The real check on a real plate, its parent gone at once: it stops, it does not finish."""
    parent = ("import os, subprocess, sys; sys.path.insert(0, sys.argv[1]); from app import small_check; "
              "prog, args = small_check.command(sys.argv[2]); "
              "print(subprocess.Popen([prog] + args, stdout=subprocess.DEVNULL).pid, flush=True); os._exit(9)")
    out = subprocess.run([sys.executable, "-c", parent, ROOT, PLATE_6], stdout=subprocess.PIPE, timeout=60)
    pid = int(out.stdout)
    end = time.time() + 6
    while alive(pid) and time.time() < end:
        time.sleep(0.05)
    assert not alive(pid)


def test_v1_when_no_check_is_made(window, qtbot, dialogs, neutral_plate_tif, small_pass, monkeypatch):
    for value in ("1", "0", "off"):                      # any non-empty value
        monkeypatch.setenv("PLAQUE_NO_SMALL_CHECK", value)
        assert small_check.enabled() is False
    monkeypatch.setenv("PLAQUE_NO_SMALL_CHECK", "")
    assert small_check.enabled() is True
    monkeypatch.setattr(sys, "frozen", True, raising=False)     # a packaged app would open itself
    assert small_check.enabled() is False
    monkeypatch.delattr(sys, "frozen")
    monkeypatch.setattr(small_check, "enabled", lambda: False)
    tab = _open(window, qtbot, dialogs, neutral_plate_tif, scale="standard")
    assert tab._small_job is None and small_pass.pids == []


@pytest.mark.parametrize("command", [
    ("/no/such/program", []), (sys.executable, ["-c", "print('SMALL_PASS_COUNT 42'); raise SystemExit(3)"]),
    (sys.executable, ["-c", "print('something else')"])])
def test_v1_a_check_that_fails_says_nothing(window, qtbot, dialogs, neutral_plate_tif, monkeypatch, command):
    monkeypatch.delenv("PLAQUE_NO_SMALL_CHECK", raising=False)
    monkeypatch.setattr(small_check, "command", lambda *a, **k: command)
    tab = _open(window, qtbot, dialogs, neutral_plate_tif, scale="standard")
    qtbot.waitUntil(lambda: tab._small_done, timeout=TIMEOUT)
    assert tab._small_job is None and "Small pass" not in tab.flag_label.text() and dialogs.seen == []
    tab.stop_small_check()
    assert window.close() is True


def test_v1_reading_the_answer():
    assert small_check.read_answer("engine line\n\nSMALL_PASS_COUNT 42\n") == 42
    assert small_check.read_answer("SMALL_PASS_COUNT\nSMALL_PASS_COUNT x\n") is None
    assert small_check.read_answer("") is None


# =========================================================================== V-desktop-3
@pytest.fixture
def ask_folder(monkeypatch):
    """The "Choose another folder…" question: `answer` = the user's choice, `asked` = what was said."""
    class Ask:
        answer, asked = True, []
    a = Ask()
    a.asked = []
    monkeypatch.setattr(appui, "_ask_other_folder", lambda parent, text: a.asked.append(text) or a.answer)
    return a


@pytest.fixture
def read_only(tmp_path):
    """Folders made read-only for a test and writable again after it, whatever happens."""
    if os.name != "posix" or os.geteuid() == 0:
        pytest.skip("needs folder permissions that apply to this user")
    done = []

    def lock(folder):
        os.chmod(folder, 0o555)
        done.append(folder)
    yield lock
    for folder in done:
        os.chmod(folder, 0o755)


def _error_box(tab):
    boxes = [b for b in tab.findChildren(QMessageBox) if b.isVisible()]
    assert len(boxes) == 1
    return boxes[0]


def _button(box, text):
    return next(b for b in box.buttons() if b.text().replace("&", "") == text)


@pytest.mark.parametrize("what,title,csv", [("save", "Save failed", "data-green-neutral_plate.csv"),
                                            ("export_all", "Export failed", "data_neutral_plate.csv")])
def test_v3_a_failed_save_is_one_sentence_and_another_folder(window, qtbot, dialogs, tmp_path, neutral_plate_tif,
                                                             read_only, what, title, csv):
    """The table is open in Excel / write-protected: "[Errno 13] ... '/Users/...'" was all it said."""
    tab = _open(window, qtbot, dialogs, _copy(neutral_plate_tif, tmp_path / "a"))
    getattr(tab, what)()
    out = tmp_path / "a" / "out"
    os.chmod(out / csv, 0o444)
    dialogs.seen.clear()
    tab.editor._mark_dirty()
    getattr(tab, what)()
    box = _error_box(tab)
    assert box.windowTitle() in (title, "") and box.text() == (          # no title on macOS
        "Could not save the results of neutral_plate.tif in the folder “out”: the app may not write there, "
        "or the file is open in another program (%s). Close that program or choose another folder, then "
        "save it again." % csv)
    assert "PermissionError" in box.detailedText() and "Errno 13" in box.detailedText()
    assert tab.editor.dirty and dialogs.seen == []
    other = tmp_path / "other"
    other.mkdir()
    dialogs.folder = str(other)
    _button(box, "Choose another folder…").click()
    assert (other / csv).is_file() and not tab.editor.dirty and tab.editor.out_dir == str(other)
    assert "→ 'other' folder" in tab.editor.hint.text()


@pytest.mark.parametrize("what", ["save", "export_all"])
def test_v3_a_read_only_photo_folder_asks_for_another_one_first(window, qtbot, dialogs, tmp_path, neutral_plate_tif,
                                                                ask_folder, read_only, what):
    photo = _copy(neutral_plate_tif, tmp_path / "stick")
    read_only(tmp_path / "stick")
    tab = _open(window, qtbot, dialogs, photo)
    tab.editor._mark_dirty()
    ask_folder.answer = False                                    # Cancel: nothing written, nothing lost
    getattr(tab, what)()
    assert ask_folder.asked == ["Results cannot be saved in %s: you do not have permission to write there. "
                                "Choose another output folder." % (tmp_path / "stick" / "out")]
    assert tab.editor.dirty and dialogs.seen == [] and tab._save_results() is False
    ask_folder.answer, dialogs.folder = True, str(tmp_path / "mine")
    (tmp_path / "mine").mkdir()
    getattr(tab, what)()
    csv = {"save": "data-green-neutral_plate.csv", "export_all": "data_neutral_plate.csv"}[what]
    assert (tmp_path / "mine" / csv).is_file() and not tab.editor.dirty
    assert "→ 'mine' folder" in tab.editor.hint.text()
    # remembered for that photo folder: a fresh detection does not ask again
    n = len(ask_folder.asked)
    tab.redetect_btn.click()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert tab.editor.out_dir == str(tmp_path / "mine") and tab._save_results() is True
    assert len(ask_folder.asked) == n


def test_v3_closing_with_save_goes_on_only_when_the_files_are_written(window, qtbot, dialogs, tmp_path,
                                                                      neutral_plate_tif, ask_folder, read_only):
    photo = _copy(neutral_plate_tif, tmp_path / "stick")
    read_only(tmp_path / "stick")
    tab = _open(window, qtbot, dialogs, photo)
    tab.editor._mark_dirty()
    dialogs.question, ask_folder.answer = QMessageBox.Save, False
    assert window.close() is False and window.isVisible() and tab.editor.dirty
    assert "the 'out' folder next to the image" in dialogs.of("question")[0][2]
    ask_folder.answer, dialogs.folder = True, str(tmp_path)
    assert window.close() is True and (tmp_path / "data-green-neutral_plate.csv").is_file()


def test_v3_turning_a_plate_from_a_read_only_folder(window, qtbot, dialogs, tmp_path, neutral_plate_tif,
                                                    ask_folder, read_only):
    photo = _copy(neutral_plate_tif, tmp_path / "stick")
    read_only(tmp_path / "stick")
    tab = _open(window, qtbot, dialogs, photo)
    dialogs.folder = str(tmp_path)
    tab._orient("cw")
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert (tmp_path / "neutral_plate_oriented.png").is_file() and tab._orient_ops == ["cw"]


def test_v3_legend_keys_that_cannot_be_written(window, qtbot, dialogs, tmp_path, neutral_plate_tif, read_only):
    _copy(neutral_plate_tif, tmp_path / "in")
    tab = _run_batch(window, qtbot, tmp_path / "in")
    dest = tmp_path / "keys"
    dest.mkdir()
    read_only(dest)
    dialogs.folder = str(dest)
    tab.key_btn.click()
    box = _error_box(tab)
    assert box.text().startswith("Could not save the legend keys in the folder “keys”: the app may not write there")
    assert "Errno" not in box.text() and "Errno 13" in box.detailedText()


# =========================================================================== V-desktop-5
LINE = ("Standard found 16; the Small pass finds 42. If this plate has small plaques, choose Small or "
        "Auto and detect again.")


def test_v5_what_the_small_check_found_is_seen_without_a_click(themed, window, qtbot, dialogs, small_pass):
    """The bundled sample: another message leads, and the check's line was behind "1 more"."""
    small_pass.open_gate()
    tab = _open(window, qtbot, dialogs, os.path.join(ROOT, "app", "resources", "sample.tif"), scale="standard")
    alone, more = tab.flag_head.text(), tab.flag_more.text()
    assert alone and not tab.flag_small.isVisible()
    qtbot.waitUntil(lambda: tab._small_done, timeout=TIMEOUT)
    assert tab.flag_head.text() == alone and tab.flag_more.text() == more       # they stay as they were
    assert tab.flag_small.isVisible() and tab.flag_small.text() == LINE
    assert tab.flag_small.height() >= tab.flag_small.heightForWidth(tab.flag_small.width())    # not cut
    tab.flag_more.click()                                      # the details have the full sentence, once
    assert "more is not always better" in tab.flag_label.text() and not tab.flag_small.isVisible()
    tab.flag_more.click()
    assert tab.flag_small.isVisible()
    # a small window folds the results column away: its one line has the number
    tab._set_results_collapsed(True)
    assert tab._params_summary_full.startswith("16 plaques (Small finds 42) ⚠ · median")
    tab._set_results_collapsed(False)
    # the next result starts without it
    small_pass.n = 16
    tab.redetect_btn.click()
    qtbot.waitUntil(lambda: not tab.busy and tab._small_done, timeout=TIMEOUT)
    assert not tab.flag_small.isVisible() and "Small pass" not in tab.flag_label.text()


def test_v5_as_the_only_message_it_is_the_flag_line(window, qtbot, dialogs, neutral_plate_tif):
    tab = _open(window, qtbot, dialogs, neutral_plate_tif, scale="standard")
    import plaque_qc
    tab._small_msg, tab._small_head, tab._small_n = plaque_qc.small_check_sentence(16, 42), LINE, 42
    tab._set_flags([(tab._INFO, tab._small_msg, tab._small_head)])
    assert tab.flag_head.text() == LINE and tab.flag_head.isVisible() and not tab.flag_small.isVisible()
    assert tab.flag_more.text() == "Details ▾"


# =========================================================================== V-desktop-6
@pytest.fixture
def second_launch(qtbot, dialogs, tmp_path):
    """A window opened with values left by an earlier session, in a settings file of the test."""
    from PySide6.QtCore import QSettings
    s = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    for k, v in {"measure/dish_mm": 85.0, "measure/engine": "published", "measure/size_published": "small",
                 "batch/dish_mm": 90.5, "batch/size_other": "auto", "compare/dish_mm": 60.0,
                 "window/width": 780, "window/height": 700}.items():
        s.setValue(k, v)
    win = appui.MainWindow(settings=s)
    qtbot.addWidget(win)
    win.show()
    qtbot.wait(50)
    return win


def test_v6_each_tab_names_its_own_remembered_values(themed, second_launch, qtbot):
    win = second_launch
    said = {"measure": "dish 85 mm, engine Published, plaque size Small with the Published engine",
            "batch": "dish 90.5 mm, plaque size Auto", "compare": "dish 60 mm"}
    for _round in range(2):                              # going to another tab and back loses nothing
        for i, (name, values) in enumerate(said.items()):
            win.tabs.setCurrentIndex(i)
            qtbot.wait(50)
            line = getattr(win, name + "_tab").remembered
            assert line.isVisible() and line.text.text() == (
                "Using your settings from last time: %s. View > Reset to defaults puts them back." % values)
            # all of it is drawn in a window 780 px wide, and inside the tab
            assert line.text.height() >= line.text.heightForWidth(line.text.width())
            assert line.geometry().right() <= line.parentWidget().width()
    assert "last time" not in win.statusBar().currentMessage()


def test_v6_the_line_goes_when_a_value_changes_it_is_dismissed_or_something_runs(
        second_launch, qtbot, dialogs, tmp_path, neutral_plate_tif):
    win = second_launch
    win.measure_tab.plate.setValue(86)
    assert not win.measure_tab.remembered.isVisibleTo(win.measure_tab)
    win.compare_tab.remembered.close_btn.click()
    assert not win.compare_tab.remembered.isVisibleTo(win.compare_tab) and win.compare_tab.plate.value() == 60
    assert win.batch_tab.remembered.isVisibleTo(win.batch_tab)              # its own tab's only
    _copy(neutral_plate_tif, tmp_path / "in")
    win.batch_tab.folder.setText(str(tmp_path / "in"))
    win.batch_tab._run()
    assert not win.batch_tab.remembered.isVisibleTo(win.batch_tab)
    qtbot.waitUntil(lambda: not win.batch_tab.busy, timeout=TIMEOUT)
    assert not win.batch_tab.remembered.isVisibleTo(win.batch_tab)


def test_v6_opening_an_image_and_reset_hide_the_line(second_launch, qtbot, dialogs, neutral_plate_tif):
    win = second_launch
    dialogs.open_path = str(neutral_plate_tif)
    win.measure_tab.open_btn.click()
    assert not win.measure_tab.remembered.isVisibleTo(win.measure_tab)
    qtbot.waitUntil(lambda: not win.measure_tab.busy, timeout=TIMEOUT)
    dialogs.question = QMessageBox.Yes
    win.reset_to_defaults()
    assert not any(t.remembered.isVisibleTo(t) for t in (win.measure_tab, win.batch_tab, win.compare_tab))


def test_v6_a_first_launch_has_no_line(window):
    assert not any(t.remembered.isVisibleTo(t) for t in (window.measure_tab, window.batch_tab, window.compare_tab))


# =========================================================================== V-desktop-8
def _compared(window, qtbot, folder):
    tab = window.compare_tab
    tab.folder["edit"].setText(str(folder))
    tab.scale_box.set_scale("standard")
    tab.run()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    return tab


def _nothing_shown(tab):
    return (tab.model.rowCount(), tab.plate_model.rowCount(), tab._figures, tab._fig_labels, tab.qc.text(),
            tab.last_out, tab.open_btn.isEnabled(), tab.key_btn.isEnabled()) == (0, 0, [], [], "—", None, False, False)


def test_v8_compare_marks_old_results_and_clears_them_for_a_new_run(window, qtbot, dialogs, tmp_path,
                                                                    neutral_plate_tif, monkeypatch):
    window.tabs.setCurrentIndex(2)
    folder = tmp_path / "in"
    _copy(neutral_plate_tif, folder, "T4_1.tif")
    tab = _compared(window, qtbot, folder)
    assert tab.plate_model.rowCount() == 1 and tab._figures and not tab.old_label.isVisible()
    tab.plate.setValue(50)
    assert tab.old_label.isVisible() and tab.old_label.text() == (
        "⚠ These results are from an earlier run: %s (Standard, dish 100 mm). Press Run comparison to "
        "measure with the settings above." % folder)
    tab.plate.setValue(100)
    assert not tab.old_label.isVisible()                       # back to what they were made with
    for change, back in (
            (lambda: tab.folder["edit"].setText(str(tmp_path)), lambda: tab.folder["edit"].setText(str(folder))),
            (lambda: tab.scale_box.set_scale("small"), lambda: tab.scale_box.set_scale("standard")),
            (lambda: tab.core.setValue(0.8), lambda: tab.core.setValue(1.0)),
            (lambda: tab.watershed.setChecked(True), lambda: tab.watershed.setChecked(False)),
            (lambda: tab.group.setChecked(False), lambda: tab.group.setChecked(True)),
            (lambda: tab.dilution.setText("1e6"), lambda: tab.dilution.clear()),
            (lambda: tab.blank["edit"].setText("/x/blank.tif"), lambda: tab.blank["edit"].clear())):
        change()
        assert tab.old_label.isVisible()
        back()
        assert not tab.old_label.isVisible()
    # the key switch re-draws this run's figures: still this run's results
    tab.key_cb.setChecked(False)
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert tab._figures and not tab.old_label.isVisible()

    tab.plate.setValue(50)
    during = []
    real = appui._compare_job
    gate = threading.Event()
    monkeypatch.setattr(appui, "_compare_job", lambda *a, **k: gate.wait(60) and real(*a, **k))
    tab.run()
    during.append((_nothing_shown(tab), tab.old_label.isVisible(), tab.figs_placeholder.text()))
    gate.set()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert during == [(True, False, "The figures of this run will appear here.")]
    assert tab.plate_model.rowCount() == 1 and tab._figures and not tab.old_label.isVisible()

    # a run that fails leaves nothing of the one before it
    def fails(*a, **k):
        raise SystemExit("no")
    monkeypatch.setattr(appui, "_compare_job", fails)
    tab.run()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert _nothing_shown(tab) and "did not finish" in tab.figs_placeholder.text()
    tab.plate.setValue(60)
    assert not tab.old_label.isVisible()


def test_v8_compare_with_an_unwritable_folder_and_another_one_accepted(window, qtbot, dialogs, tmp_path,
                                                                       neutral_plate_tif, ask_folder, read_only):
    folder, mine = tmp_path / "stick", tmp_path / "mine"
    _copy(neutral_plate_tif, folder, "T4_1.tif")
    mine.mkdir()
    read_only(folder)
    ask_folder.answer, dialogs.folder = True, str(mine)
    tab = _compared(window, qtbot, folder)
    assert len(ask_folder.asked) == 1 and str(folder / "out_turbidity") in ask_folder.asked[0]
    assert tab.last_out == str(mine) and {"per_phage.csv", "qc.csv"} <= set(os.listdir(mine))
    assert os.listdir(folder) == ["T4_1.tif"]
    assert tab.plate_model.rowCount() == 1 and all(os.path.dirname(f["png"]) == str(mine) for f in tab._figures)
    assert tab._figures and tab.open_btn.isEnabled() and not tab.old_label.isVisible() and dialogs.seen == []


# =========================================================================== task item 7
def test_help_has_what_changed_for_my_results_next_to_start_here(window, monkeypatch):
    opened = []
    monkeypatch.setattr(appui, "_open_doc", lambda doc, parent=None: opened.append(doc))
    from PySide6.QtWidgets import QMenu
    menu = next(m for m in window.menuBar().findChildren(QMenu) if m.title() == "&Help")
    first, second = menu.actions()[:2]
    assert (first.text(), second.text()) == ("Start here", "What changed for my results")
    second.trigger()
    assert opened == ["UPGRADING.md"] and os.path.isfile(appui._resolve_doc("UPGRADING.md")[0])


# =========================================================================== batch3 x ui (supervisor)
def test_batch_tab_dish_0_still_means_pixels_only(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    """batch_measure refuses a dish size of 0 since L12 batch3 (V-cli-4); the tab's "0 = report
    pixels only" is passed on as None, so the run measures and writes its tables."""
    import pandas as pd
    _copy(neutral_plate_tif, tmp_path / "in")
    window.batch_tab.plate.setValue(0)
    tab = _run_batch(window, qtbot, tmp_path / "in")
    assert "failed" not in tab.status.text().lower(), tab.status.text()
    table = pd.read_csv(tmp_path / "in" / "out_batch" / "per_plate.csv")
    assert len(table) == 1 and int(table["n_plaques"].iloc[0]) > 0


# =========================================================================== verify-docs (supervisor)
def test_the_save_buttons_of_fiji_agreement_and_validate_ask_and_save(window, qtbot, dialogs, tmp_path,
                                                                      monkeypatch):
    """V-docs-1 / V-docs-2 (since November): a click hands the handler False as `path`; "is None"
    then skipped the dialog and "not path" returned, so both buttons did nothing."""
    import pandas as pd
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    asked = []

    def ask(_parent, title, *a, **k):
        asked.append(title)
        return str(tmp_path / ("pairs.csv" if "paired" in title else "validation.csv")), "CSV (*.csv)"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(ask))

    ag = window.agreement_tab
    window.tabs.setCurrentWidget(ag)
    ag._example()
    qtbot.waitUntil(lambda: bool(ag._last), timeout=TIMEOUT)
    QTest.mouseClick(ag.savecsv_btn, Qt.LeftButton)
    pairs = pd.read_csv(tmp_path / "pairs.csv")
    assert list(pairs.columns) == ["toolkit", "fiji", "difference"] and len(pairs) == ag._last[0]["n"]

    va = window.validate_tab
    window.tabs.setCurrentWidget(va)
    va._res = {"per_mode_df": pd.DataFrame({"mode": ["current"], "f1": [0.9]}),
               "per_plate_df": pd.DataFrame({"plate": ["P1"], "f1": [0.9]})}
    va.save_btn.setEnabled(True)
    QTest.mouseClick(va.save_btn, Qt.LeftButton)
    assert (tmp_path / "validation_per_engine.csv").exists() and (tmp_path / "validation_per_plate.csv").exists()
    assert asked == ["Save paired data", "Save validation results"]
