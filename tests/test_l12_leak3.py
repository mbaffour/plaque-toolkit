"""L12 (December 2026 loop), lane leak3: the desktop app lets go of what it no longer shows.

An editor used to stay alive for ever after the next photo was opened (12 photos: 12 editors).
Real widgets on the offscreen platform; every modal dialog is replaced."""
import gc
import json
import os
import shutil
import subprocess
import sys
import threading

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import shiboken6                                                   # noqa: E402
from PySide6.QtCore import QEventLoop, QPointF, QTimer             # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox   # noqa: E402

from l12_small_standin import SmallPass, alive                     # noqa: E402
from app import engine_api, fiji_dialog, plaque_canvas, small_check   # noqa: E402
from app import ui as appui                                        # noqa: E402
from app.workers import Worker                                     # noqa: E402

TIMEOUT = 120_000
NEW = {"source": "region", "kind": "circle", "radius": 12.0, "center": (60.0, 60.0), "area_pxl": 452.4}


@pytest.fixture(autouse=True)
def _legend_key_as_package():
    """As in test_l12_ui3.py: other test files put plaque_stats/ itself on sys.path, which hides
    the package the app imports legend_key from. Undone for these tests."""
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


@pytest.fixture
def window(qtbot, monkeypatch):
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Discard))
    win = appui.MainWindow()
    qtbot.addWidget(win)
    win.resize(1320, 880)
    win.show()
    qtbot.wait(50)
    yield win
    win.measure_tab.stop_small_check(wait=True)
    win.pool.waitForDone()


@pytest.fixture
def photos(neutral_plate_tif, tmp_path):
    folder = tmp_path / "plates"
    folder.mkdir()
    return [shutil.copy(neutral_plate_tif, str(folder / ("%s.tif" % n))) for n in "ABC"]


@pytest.fixture
def open_photo(window, qtbot, monkeypatch):
    def go(path):
        tab = window.measure_tab
        monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (path, "")))
        tab.open_btn.click()
        qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
        assert tab.image_path == path
        return tab
    return go


def _gone(qtbot, *widgets):
    qtbot.waitUntil(lambda: not any(shiboken6.isValid(w) for w in widgets), timeout=10_000)


# =========================================================================== item 2: the editors
# The whole journey in a program of its own, so that its memory is only its own.
_JOURNEY = r'''
import ctypes, gc, json, os, shutil, sys
root, folder, count = sys.argv[1:]
sys.path.insert(0, root)
from PySide6.QtCore import QEventLoop, QPointF, QTimer, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
said = []
qInstallMessageHandler(lambda _t, _c, text: said.append(text))
app = QApplication([])
from app import main_gc, plaque_canvas, ui
main_gc.install(app)
for k in ("warning", "information", "critical"):
    setattr(QMessageBox, k, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)

def spin(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()

def memory():
    """MB in use, with what was freed handed back first; None where it cannot be read. On a Mac
    the resident size also counts freed pages the system has not taken back yet (it moved by
    150 MB between identical runs), so there it is the "Memory" of Activity Monitor."""
    try:
        c = ctypes.CDLL(None)
        if sys.platform == "darwin":
            c.malloc_zone_pressure_relief(None, ctypes.c_size_t(0))
            info = (ctypes.c_uint64 * 64)()
            if c.proc_pid_rusage(os.getpid(), 0, info):
                return None
            return info[2 + 7] / 2.0 ** 20                # ri_phys_footprint, after a 16-byte uuid
        c.malloc_trim(0)
        with open("/proc/self/status") as fh:
            return [int(ln.split()[1]) for ln in fh if ln.startswith("VmRSS")][0] / 1024.0
    except Exception:
        return None

win = ui.MainWindow(); win.show(); spin(50)
tab = win.measure_tab
tab.mode.setCurrentIndex([k for _l, k, _h in ui.MODES].index("current"))
tab.scale_box.set_scale("standard")

def wait():
    while tab.busy: spin(20)
    spin(150)

out = {"alive": [], "memory": []}
for i in range(int(count)):
    name = ("Plate_10.tif", "Plate_12.tif", "Plate_14.tif")[i % 3]
    path = os.path.join(folder, "%02d.tif" % i)
    shutil.copy(os.path.join(root, "Test_plates", "large", name), path)
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, ""))
    tab.open_btn.click(); wait()
    assert tab.image_path == path
    gc.collect()                                          # (the GUI thread)
    out["alive"].append(sum(type(o) is plaque_canvas.PlaqueCanvas for o in gc.get_objects()))
    out["memory"].append(memory())

# the photo opened last works like any other
ed = tab.editor
n = len(ed.plaques)
x, y = ed.plaques[0]["center"]
ed._erase_at(QPointF(x, y))
out["erased"] = [n - len(ed.plaques), ed.dirty, tab.model.rowCount() == len(ed.plaques)]
ed._detect_region((x - 60, y - 60, 120, 120))
while ed._area_job: spin(20)
out["area"] = [any(p["source"] == "region" for p in ed.plaques), tab.model.rowCount() == len(ed.plaques)]
ed._undo_last(); ed._undo_last()
out["undone"] = len(ed.plaques) == n and tab.model.rowCount() == n
out["saved"] = [tab._save_results(), os.path.isdir(os.path.join(folder, "out")), ed.dirty]
tab.redetect_btn.click(); wait()
out["again"] = [tab.editor is not ed, len(tab.editor.plaques) == n, tab.model.rowCount() == n]
out["said"] = [t for t in said if "font" not in t.lower()]
print("RESULT " + json.dumps(out)); sys.stdout.flush()
win.pool.waitForDone()
os._exit(0)
'''


def _journey(tmp_path, count):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PLAQUE_NO_SMALL_CHECK="1")
    run = subprocess.run([sys.executable, "-c", _JOURNEY, ROOT, str(tmp_path), str(count)], env=env, timeout=900,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    assert run.returncode == 0, run.stderr[-3000:]
    assert "Traceback" not in run.stderr and "already deleted" not in run.stderr, run.stderr[-3000:]
    return json.loads([ln for ln in run.stdout.splitlines() if ln.startswith("RESULT ")][0][7:])


@pytest.mark.parametrize("repetition", [1, 2, 3])
def test_twelve_photos_leave_one_editor(tmp_path, repetition):
    out = _journey(tmp_path, 12)
    assert max(out["alive"]) <= 2, out["alive"]           # the current one, one awaiting deletion
    assert out["said"] == []                              # nothing about destroyed objects, timers
    assert out["erased"] == [1, True, True] and out["area"] == [True, True] and out["undone"]
    assert out["saved"] == [True, True, False] and out["again"] == [True, True, True]
    if None not in out["memory"]:
        assert out["memory"][11] - out["memory"][2] < 150, out["memory"]


def test_memory_does_not_grow_with_the_number_of_photos(tmp_path):
    """36 photos: the editors that stayed alive took 470 MB more; over 12 the growth can hide in
    memory the engine had used and freed before."""
    memory = _journey(tmp_path, 36)["memory"]
    if None in memory:
        pytest.skip("the memory in use cannot be read here")
    assert memory[35] - memory[2] < 150, memory


def test_the_old_editor_is_destroyed_with_its_photo_and_edits(open_photo, qtbot, photos):
    tab = open_photo(photos[0])
    first = tab.editor
    first._erase_at(QPointF(*first.plaques[0]["center"]))
    assert first.dirty and first._undo
    open_photo(photos[1])
    second = tab.editor
    open_photo(photos[2])
    _gone(qtbot, first, second)
    for old in (first, second):                           # at once, not at the next collection
        assert old.orig_bgr is None and old._undo == [] and old.det == {} and old.plaques == []
    assert shiboken6.isValid(tab.editor) and tab.model.rowCount() == len(tab.editor.plaques) > 0


@pytest.fixture
def slow_area(monkeypatch):
    gate, started = threading.Event(), []

    def fake(orig, roi, **kw):
        started.append(roi)
        assert gate.wait(60)
        return [dict(NEW)]
    monkeypatch.setattr(engine_api, "detect_region", fake)
    yield gate, started
    gate.set()
    plaque_canvas._area_pool().waitForDone()
    QApplication.processEvents()


def test_a_late_detect_area_result_reaches_nobody(open_photo, qtbot, photos, slow_area, capfd):
    gate, started = slow_area
    tab = open_photo(photos[0])
    first = tab.editor
    first._detect_region((30, 30, 70, 70))
    qtbot.waitUntil(lambda: len(started) == 1, timeout=10_000)
    open_photo(photos[1])
    second = tab.editor
    second._detect_region((31, 31, 70, 70))               # waits behind the first one
    open_photo(photos[2])
    n = len(tab.editor.plaques)
    _gone(qtbot, first, second)
    gate.set()
    plaque_canvas._area_pool().waitForDone()
    qtbot.wait(150)
    assert started == [(30, 30, 70, 70)]                  # the second photo's box was never scanned
    assert len(tab.editor.plaques) == n == tab.model.rowCount() and not tab.editor.dirty
    first._area_found([dict(NEW)]); first._area_failed("late")      # and a call that is later still
    err = capfd.readouterr().err
    assert "Traceback" not in err and "deleted" not in err


def test_an_editor_with_a_dialog_open_is_destroyed_after_it_closes(open_photo, qtbot, photos, tmp_path,
                                                                   monkeypatch):
    """Re-detect ends while the old editor's "Data table (CSV)…" dialog is open: the export finishes."""
    tab = open_photo(photos[0])
    old, n, during = tab.editor, len(tab.editor.plaques), []
    target = str(tmp_path / "table.csv")

    def dialog(*a, **k):
        tab.redetect()
        loop = QEventLoop()
        t = QTimer(); t.timeout.connect(lambda: None if tab.busy else loop.quit()); t.start(50)
        loop.exec()
        t.stop()
        QTimer.singleShot(500, loop.quit); loop.exec()
        during.append((tab.editor is not old, shiboken6.isValid(old)))
        return target, ""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(dialog))
    done = []
    QTimer.singleShot(0, lambda: done.append(old.export_csv()))       # from the main loop, as a click
    qtbot.waitUntil(lambda: bool(done), timeout=TIMEOUT)
    assert during == [(True, True)]
    with open(target, encoding="utf-8-sig") as fh:
        assert len([ln for ln in fh if ln.strip()]) >= n + 1
    _gone(qtbot, old)


def test_the_small_plaque_check_of_a_replaced_photo_is_stopped(window, open_photo, qtbot, photos,
                                                               monkeypatch, tmp_path):
    small = SmallPass(tmp_path)
    monkeypatch.setenv("PLAQUE_NO_SMALL_CHECK", "")
    monkeypatch.setattr(small_check, "command", small.command)
    window.measure_tab.scale_box.set_scale("standard")
    tab = open_photo(photos[0])
    qtbot.waitUntil(lambda: len(small.pids) == 1, timeout=TIMEOUT)
    first, pid = tab.editor, small.pids[0]
    tab.on_detected(dict(tab.det))                        # replaced without going through Open
    qtbot.waitUntil(lambda: not alive(pid), timeout=10_000)
    _gone(qtbot, first)
    assert tab._small_job is None and tab._small_msg == ""


def test_an_editor_that_cannot_be_built_leaves_a_live_one(open_photo, qtbot, photos, monkeypatch):
    tab = open_photo(photos[0])
    first = tab.editor

    def broken(*a, **k):
        raise ValueError("editor failed")
    with monkeypatch.context() as m:
        m.setattr(appui, "PlaqueCanvas", broken)
        with pytest.raises(ValueError):
            tab.on_detected(dict(tab.det))
    qtbot.wait(300)
    assert tab.editor is first and shiboken6.isValid(first) and not tab.busy
    open_photo(photos[1])                                 # and the next photo opens
    assert tab.editor is not first
    _gone(qtbot, first)


def test_a_cancelled_worker_says_nothing():
    ran, said = [], []

    def job(w, fail):
        ran.append(1)
        w[0].cancel()
        if fail:
            raise ValueError("x")
    for when in ("before", "during", "during, failing"):
        box = []
        w = Worker(job, box, when.endswith("failing"))
        box.append(w)
        w.signals.finished.connect(said.append); w.signals.error.connect(said.append)
        if when == "before":
            w.cancel()
        w.run()
    assert ran == [1, 1] and said == []


# =========================================================================== item 3: the dialogs
# These pin what already holds: PySide takes a dialog from its parent when exec() returns, so it goes
# with its last reference. (The nine dialogs reported as left behind came from a script that had put
# its own function in the place of QDialog.exec.)
def _close_when_open(press=None):
    """Closes the modal dialog that opens next, as a user would."""
    def close():
        d = QApplication.activeModalWidget()
        if d is None:
            QTimer.singleShot(20, close)
        elif press is None:
            d.accept()
        else:
            next(b for b in d.buttons() if press in b.text()).click()
    QTimer.singleShot(20, close)


def _alive(cls):
    gc.collect()                                          # (this is the GUI thread)
    return [o for o in gc.get_objects() if type(o) is cls and shiboken6.isValid(o)]


def test_nine_fiji_comparisons_leave_no_dialog_behind(open_photo, qtbot, photos, monkeypatch):
    tab = open_photo(photos[0])
    before = len(_alive(fiji_dialog.PandasTableModel))
    opened, real = [], fiji_dialog.FijiCompareDialog.showEvent
    monkeypatch.setattr(fiji_dialog.FijiCompareDialog, "showEvent",
                        lambda self, e: (opened.append(1), real(self, e))[1])
    for _ in range(9):
        _close_when_open()
        tab.fiji_btn.click()
    assert len(opened) == 9
    qtbot.wait(50)
    assert _alive(fiji_dialog.FijiCompareDialog) == []
    assert len(_alive(fiji_dialog.PandasTableModel)) <= before + 1      # nor their tables


def test_the_other_folder_question_and_help_pages_are_gone_once_closed(window, qtbot):
    tab = window.measure_tab
    for press, answer in (("Choose another folder", True), ("Cancel", False)) * 2:
        _close_when_open(press)
        assert appui._ask_other_folder(tab, "Results cannot be saved there.") is answer
    for _ in range(3):
        appui._open_doc("README.md", window)
        appui._DOC_VIEWERS[-1].close()
    qtbot.wait(50)
    assert tab.findChildren(QMessageBox) == []
    assert _alive(appui.DocViewer) == [] and appui._DOC_VIEWERS == []


# =========================================================================== item 4: runs
def test_batch_and_compare_runs_do_not_pile_up(window, qtbot, photos):
    """Three runs of each tab: the third leaves as many widgets, models and figures as the second."""
    batch, compare = window.batch_tab, window.compare_tab
    folder = os.path.dirname(photos[0])
    batch.folder.setText(folder)
    compare.folder["edit"].setText(folder)

    def census():
        qtbot.wait(100)
        gc.collect()
        kinds = ("PandasTableModel", "SummaryTableModel", "NaturalSortProxy", "FigureCanvasQTAgg",
                 "Figure", "QPixmap", "Worker", "WorkerSignals")
        names = [type(o).__name__ for o in gc.get_objects()]
        return len(QApplication.allWidgets()), [names.count(k) for k in kinds]
    for tab, run in ((batch, batch._run), (compare, compare.run)):
        seen = []
        for _ in range(3):
            run()
            qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
            seen.append(census())
        assert seen[2] == seen[1]
    assert len(compare._figures) > 0 and batch.model.rowCount() == 3


# =========================================================================== item 5: the exit
def test_the_program_ends_without_a_timer_message():
    code = ("import sys; sys.path.insert(0, sys.argv[1])\n"
            "from PySide6.QtCore import QEventLoop, QTimer\n"
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication([])\n"
            "from app import main_gc\n"
            "ran, real = [], main_gc.step\n"
            "main_gc.step = lambda: ran.append(1) or real()\n"
            "main_gc.install(app, 20)\n"
            "loop = QEventLoop(); QTimer.singleShot(300, loop.quit); loop.exec()\n"
            "print('collector ran', len(ran) > 0)\n")
    run = subprocess.run([sys.executable, "-c", code, ROOT], timeout=120, universal_newlines=True,
                         env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert run.returncode == 0 and "collector ran True" in run.stdout
    assert "QObject" not in run.stderr and "QBasicTimer" not in run.stderr, run.stderr
