"""Lane "perf5" of the 2026-12 loop: memory of a measurement, how many plates Batch measures at
once, and what still froze the window (first use of SciPy, loading a large study, large tables).
Synthetic inputs with fixed seeds and bundled plates only."""
import os
import subprocess
import sys
import tracemalloc

import cv2
import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import plaque_size_tool as pst  # noqa: E402


def _files(folder, but=("run_metadata.json",)):
    out = {}
    for r, _d, fs in os.walk(str(folder)):
        for f in fs:
            if f not in but:
                with open(os.path.join(r, f), "rb") as fh:
                    out[os.path.relpath(os.path.join(r, f), str(folder))] = fh.read()
    return out


# ------------------------------------------------------------------ perf-1 memory per plaque
W, H, DRAWN = 3333, 2500, 300                       # 8.3 megapixels, inside the tuned dish size
FULL_MASKS_MB = W * H * DRAWN / 1048576.0           # what one mask per plaque takes: 2384 MB


def _photo():
    rng = np.random.default_rng(7)
    radius, cx, cy = int(.45 * H), W // 2, H // 2
    im = np.full((H, W), 20, np.uint8)
    cv2.circle(im, (cx, cy), radius, 150, -1)
    cv2.circle(im, (cx, cy), int(radius * .97), 95, -1)
    spots = []
    while len(spots) < DRAWN:
        a, q = rng.uniform(0, 2 * np.pi), np.sqrt(rng.uniform(0, .85 ** 2)) * radius
        r = rng.uniform(.014, .020) * radius
        x, y = cx + q * np.cos(a), cy + q * np.sin(a)
        if all((x - u) ** 2 + (y - v) ** 2 > (1.6 * (r + s)) ** 2 for u, v, s in spots):
            spots.append((x, y, r))
    for i, (x, y, r) in enumerate(spots):           # not all equally clear: the means differ
        cv2.circle(im, (int(x), int(y)), int(r), 35 + i % 20, -1)
    im = cv2.GaussianBlur(im, (0, 0), H / 1500.0).astype(np.float32)
    im += np.random.default_rng(8).normal(0, 2, im.shape).astype(np.float32)
    return cv2.cvtColor(np.clip(im, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


@pytest.fixture(scope="module")
def big_photo(tmp_path_factory):
    path = tmp_path_factory.mktemp("perf5") / "big.tif"
    cv2.imwrite(str(path), _photo())
    return str(path)


# The code before perf-1 (fb08e94), with one full-photo mask alive at a time so that the
# reference itself does not need 2.5 GB.
OLD_PATH = '''
import cv2, numpy as np
def full_mask(shape, c):
    mask = np.zeros(shape[:2], dtype="uint8")
    cv2.drawContours(mask, [np.asarray(c, dtype=np.int32)], -1, 255, -1)
    return mask
def old_mean(img, contour):
    return cv2.mean(img, full_mask(img.shape, contour))[0]
def old_numbers(gray, dish, hulls):
    """(lawn, [mean per plaque]) not rounded"""
    region = np.full(gray.shape[:2], 255, np.uint8) if dish is None else full_mask(gray.shape, dish)
    for h in hulls:
        region[full_mask(gray.shape, h) > 0] = 0
    vals = gray[region > 0]
    return float(np.median(vals if vals.size else gray.ravel())), [old_mean(gray, h) for h in hulls]
def old_add_turbidity(orig_bgr, plate_df, green_df):
    green_df = green_df.copy()
    gray = cv2.cvtColor(orig_bgr, cv2.COLOR_BGR2GRAY)
    dish = plate_df.loc[plate_df['ENCL_DIAMETER_PXL'].idxmax(), 'HULL'] if len(plate_df) else None
    lawn, means = old_numbers(gray, dish, list(green_df['HULL']))
    green_df['MEAN_GRAY'] = [round(v, 2) for v in means]
    green_df['TURBIDITY_REL'] = [round(v, 3) for v in pst.turbidity_indices(means, lawn)]
    return green_df
'''


def _old():
    ns = {"pst": pst}
    exec(OLD_PATH, ns)
    return ns


def _run_tool(cwd, photo, old=False):
    """The size tool in its own process; returns its peak resident memory in MB."""
    code = ("import sys\nsys.path.insert(0, %r)\nimport plaque_size_tool as pst\n" % ROOT
            + (OLD_PATH + "pst.add_turbidity = old_add_turbidity\n"
               "pst.get_mean_grey_colour = old_mean\n" if old else "")
            + "sys.argv = ['plaque_size_tool.py', '-i', %r, '-p', '90', '-o', 'out', '--qc', "
              "'--key-on-figure', '-debug']\npst.main()\n" % photo
            + "import resource\nr = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss\n"
              "print('PEAK', r / (1048576.0 if sys.platform == 'darwin' else 1024.0))\n")
    os.makedirs(str(cwd))
    r = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(cwd), capture_output=True,
                       text=True, timeout=600)
    assert r.returncode == 0, r.stderr
    assert "plaques were found" in r.stdout
    return float(r.stdout.rsplit("PEAK", 1)[1])


@pytest.mark.skipif(sys.platform == "win32", reason="the resource module is POSIX only")
def test_perf1_peak_memory_and_the_same_files(big_photo, tmp_path):
    """Measured on fb08e94: 2.5-2.7 GB footprint; now about 0.2 GB. Bound: 800 MB resident."""
    peak = _run_tool(tmp_path / "new", big_photo)
    assert peak < 800, "peak %.0f MB" % peak
    _run_tool(tmp_path / "old", big_photo, old=True)
    new, old = _files(tmp_path / "new"), _files(tmp_path / "old")
    csv = os.path.join("out", "data-green-big.csv")
    assert new[csv].count(b"\n") > 250                      # the plaques really are there
    assert sorted(new) == sorted(old) and len(new) >= 12    # CSV, overlay, key, text, debug
    assert [f for f in new if new[f] != old[f]] == []


def test_perf1_turbidity_does_not_hold_a_mask_per_plaque():
    """What numpy (OpenCV's arrays included) allocates in add_turbidity: a few photos, not 300."""
    im = np.full((H, W, 3), 90, np.uint8)
    hulls = [cv2.convexHull(cv2.ellipse2Poly((60 + 90 * (i % 35), 60 + 90 * (i // 35)), (20, 15),
                                             i, 0, 360, 10)) for i in range(DRAWN)]
    green = pd.DataFrame({"HULL": hulls})
    pst.add_turbidity(im[:200, :200], pd.DataFrame(), green[:1])        # imports are not counted
    tracemalloc.start()
    try:
        pst.add_turbidity(im, pd.DataFrame(), green)
        peak = tracemalloc.get_traced_memory()[1] / 1048576.0
    finally:
        tracemalloc.stop()
    assert peak < 200 < FULL_MASKS_MB / 10


def test_perf1_means_and_lawn_are_exactly_the_old_numbers():
    """Unrounded, on noise, for outlines inside, on and across every border of the image."""
    rng = np.random.default_rng(3)
    gray = rng.integers(0, 256, (300, 400), dtype=np.uint8)
    colour = rng.integers(0, 256, (300, 400, 3), dtype=np.uint8)
    old, hulls = _old(), []
    for _ in range(300):
        c = np.array([rng.uniform(-15, 415), rng.uniform(-15, 315)])
        pts = c + rng.normal(0, rng.uniform(1, 18), (int(rng.integers(1, 14)), 2))
        hulls.append(cv2.convexHull(pts.astype(np.int32)))
    ragged = [np.array(h[::-1]) for h in hulls] + [
        (c + rng.normal(0, 12, (9, 2))).astype(np.int32).reshape(-1, 1, 2)      # self-crossing
        for c in rng.uniform(30, 270, (100, 2))]
    for img in (gray, colour):
        assert [pst.get_mean_grey_colour(img, h) for h in hulls + ragged] == \
               [old["old_mean"](img, h) for h in hulls + ragged]
    dish = cv2.convexHull(cv2.ellipse2Poly((200, 150), (170, 140), 0, 0, 360, 5))
    for d in (None, dish):
        lawn, _ = old["old_numbers"](gray, d, hulls[:40])
        mask = None if d is None else pst._mask_from_contour(gray.shape, d)
        assert pst.estimate_lawn_gray(gray, mask, exclude_contours=hulls[:40]) == lawn
        # the callers that still pass masks get the same number
        assert pst.estimate_lawn_gray(
            gray, mask, [pst._mask_from_contour(gray.shape, h) for h in hulls[:40]]) == lawn
    everything = [np.array([[0, 0], [399, 0], [399, 299], [0, 299]])]         # no lawn left
    assert pst.estimate_lawn_gray(gray, None, exclude_contours=everything) == float(np.median(gray))


# ------------------------------------------------------------------ perf-2 Batch workers and memory
from app import batch_measure  # noqa: E402


def _headers(tmp_path, **sizes):
    """Photos of the given size (width, height): valid files of a few KB (1-bit, compressed)."""
    from PIL import Image
    paths = []
    for name, size in sizes.items():
        paths.append(str(tmp_path / (name + ".png")))
        Image.new("1", size).save(paths[-1])
    return paths


def test_perf2_large_photos_get_fewer_workers(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 11)
    small = _headers(tmp_path, **{"s%d" % i: (1600, 1195) for i in range(6)})     # 0.25 GB each
    mid = _headers(tmp_path, **{"m%d" % i: (3333, 2500) for i in range(4)})       # 0.41 GB each
    large = _headers(tmp_path, **{"l%d" % i: (5656, 4242) for i in range(4)})     # 0.85 GB each
    huge = _headers(tmp_path, **{"h%d" % i: (10000, 6000) for i in range(4)})     # 1.8 GB each
    giant = _headers(tmp_path, **{"g%d" % i: (12500, 8000) for i in range(4)})    # 2.9 GB each; 2.6 measured

    def n(images, gb, workers=None, mode="current"):
        monkeypatch.setattr(batch_measure, "machine_memory_mb",
                            lambda: None if gb is None else gb * 1024.0)
        return batch_measure.pool_workers(workers, len(images), mode, images)
    assert [n(small, gb) for gb in (0.5, 1, 2)] == [1, 2, 4]
    assert [n(mid, gb) for gb in (1, 2, 3, 4)] == [1, 2, 3, 4]
    assert [n(large, gb) for gb in (3, 4, 6, 8)] == [1, 2, 3, 4]
    assert [n(huge, gb) for gb in (4, 8, 12, 16)] == [1, 2, 3, 4]
    assert [n(giant, gb) for gb in (11, 16, 22, 24)] == [1, 2, 3, 4]      # 2, 3, 4, 4 with the old 25
    # the largest photos may run at the same time, wherever they are in the folder
    assert n(small + large[:1], 3) == 3 and n(small[:3] + large[:2] + small[3:], 3) == 1
    # in doubt: one at a time
    assert n(small, None) == 1
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"x")
    assert n(small + [str(bad)], 64) == 1
    # asked-for workers, Precise and small folders are as before
    assert [n(large, 3, workers=3), n(small, 64, mode="precise"), n(small[:2], 64)] == [3, 1, 1]


def test_perf2_the_computers_memory_is_known_here():
    mb = batch_measure.machine_memory_mb()
    assert mb is not None and 500 < mb < 1e8


def test_perf2_batch_asks_with_the_photos_and_writes_the_same_tables(tmp_path, monkeypatch):
    import shutil
    folder = tmp_path / "plates"
    folder.mkdir()
    for name in "abcd":
        shutil.copy(os.path.join(ROOT, "app", "resources", "sample.tif"), str(folder / (name + ".tif")))
    pools, real = [], batch_measure._new_pool
    monkeypatch.setattr(batch_measure, "_new_pool", lambda n: pools.append(n) or real(n))
    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    out = {}
    for gb in (0, 1, 64):                   # nothing to spare (one), for two (0.25 GB each), for all
        monkeypatch.setattr(batch_measure, "machine_memory_mb", lambda gb=gb: gb * 1024.0)
        r = batch_measure.batch_measure(str(folder), out_dir=str(tmp_path / ("o%d" % gb)))
        assert r["errors"] == [] and len(r["summary_df"]) == 4
        out[gb] = _files(tmp_path / ("o%d" % gb))
    assert pools == [2, 3]
    assert out[0] == out[1] == out[64] and "all_plaques.csv" in out[0]


# ------------------------------------------------------------------ perf-3 + perf-9 first use of SciPy
GUI = r'''
import sys, threading, time
sys.path.insert(0, %r)
WHERE = {}                                  # module -> did the UI thread import it?
class Spy:
    def find_spec(self, name, path=None, target=None):
        WHERE.setdefault(name, threading.current_thread() is threading.main_thread())
sys.meta_path.insert(0, Spy())
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication
from app import main_gc, ui, study_tab, warm_imports
app = QApplication([])
main_gc.install(app)                        # as ui.launch() does
win = ui.MainWindow()
win.show()
app.processEvents()
assert "scipy.stats" not in sys.modules     # the window itself needs none of it
last, longest = [time.perf_counter()], [0.0]
def tick():
    now = time.perf_counter()
    longest[0] = max(longest[0], now - last[0])
    last[0] = now
timer = QTimer(); timer.setInterval(20); timer.timeout.connect(tick); timer.start()
def pump(until, seconds=60):
    end = time.perf_counter() + seconds
    while not until():
        assert time.perf_counter() < end, "timed out"
        app.processEvents()
        time.sleep(.002)
study, agree = win.study_tab, win.agreement_tab
def analyse():
    if not study._plates:
        study._try_example()
    pump(lambda: time.perf_counter() - t0 > .1)
    last[0] = time.perf_counter(); longest[0] = 0.0
    study._analyse()
    tick()
    assert study._last is not None and study._chips["test"].text() != "\u2014", study.err.text()
t0 = time.perf_counter()
''' % ROOT


def _gui(body, tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PLAQUE_NO_SMALL_CHECK="1", HOME=str(tmp_path))
    r = subprocess.run([sys.executable, "-B", "-c", GUI + body], cwd=str(tmp_path), env=env,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def test_perf3_scipy_is_loaded_in_the_background_after_the_window_is_shown(tmp_path):
    """Before: 2.4 s frozen at the first Analyze, 2.1 s at the first Fiji-agreement result."""
    out = _gui('''
pump(warm_imports.ready)
assert WHERE["scipy.stats"] is False and WHERE["matplotlib.figure"] is False
print("GAP warm-up", longest[0])
assert longest[0] < 1.0
analyse()
print("GAP analyze", longest[0])
assert longest[0] < 1.0
last[0] = time.perf_counter(); longest[0] = 0.0
agree._example(); tick()
print("GAP agreement", longest[0])
assert longest[0] < 1.0 and "limits of agreement" in agree.report.toPlainText()
print("FINE")
''', tmp_path)
    assert "FINE" in out


# The real start: ui.launch() with its splash screen, not a window the test shows itself (repair round:
# the warm-up's timer fired inside splash.finish(), before win.show(), and never again).
LAUNCH = GUI.split("app = QApplication([])")[0] + r'''
import traceback
from PySide6.QtWidgets import QSplashScreen
ini, LOOKS, FINISHED = sys.argv[1], [], []
# matplotlib's Qt canvas defines Qt classes: small, and only ever loaded on the UI thread
QT_CANVAS = ("matplotlib.backends.backend_qt", "matplotlib.backends.qt_")
ui.QSettings = lambda *a: QSettings(ini, QSettings.IniFormat)       # never the real preferences
ui.engine_api.warmup_precise = lambda: None         # its models are not what is measured here
look, finish = study_tab.StudyTab._warm_up, QSplashScreen.finish
def looked(self):
    LOOKS.append(self.window().isVisible()); look(self)
def finished(self, w):
    finish(self, w); FINISHED.append(True)
study_tab.StudyTab._warm_up, QSplashScreen.finish = looked, finished
app = QApplication([])
last, longest = [time.perf_counter()], [0.0]
def tick():
    now = time.perf_counter()
    longest[0] = max(longest[0], now - last[0])
    last[0] = now
timer = QTimer(); timer.setInterval(20); timer.timeout.connect(tick)
def pump(until, seconds=60):
    end = time.perf_counter() + seconds
    while not until():
        assert time.perf_counter() < end, "timed out"
        app.processEvents()
        time.sleep(.002)
def watched(fn):
    """The longest time the window did not answer during fn, and the packages the UI thread loaded."""
    before = set(sys.modules)
    last[0] = time.perf_counter(); longest[0] = 0.0
    fn(); tick()
    return longest[0], sorted(m for m in set(sys.modules) - before
                              if WHERE.get(m) and m.split(".")[0] in ("scipy", "matplotlib")
                              and not m.startswith(QT_CANVAS))
def when_shown():
    wins = [w for w in app.topLevelWidgets() if isinstance(w, ui.MainWindow) and w.isVisible()]
    if not wins:
        QTimer.singleShot(5, when_shown); return
    assert "scipy.stats" not in sys.modules
    timer.start(); tick(); longest[0] = 0.0
    try:
        body(wins[0])
    except BaseException:
        traceback.print_exc(); print("LOOKS", LOOKS); sys.stdout.flush(); sys.stderr.flush()
        import os; os._exit(3)
    app.quit()
QTimer.singleShot(0, when_shown)
'''


def _launch(body, tmp_path, first=""):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PLAQUE_NO_SMALL_CHECK="1", HOME=str(tmp_path))
    code = LAUNCH + first + "\ndef body(win):\n    " + body.strip().replace("\n", "\n    ") + (
        "\nrc = ui.launch()\nassert FINISHED == [True]            # the splash screen was there\n"
        "print('LAUNCH RETURNED', rc, warm_imports._thread is not None, warm_imports.ready(), flush=True)\n")
    r = subprocess.run([sys.executable, "-B", "-c", code, str(tmp_path / "s.ini")], cwd=str(tmp_path),
                       env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "LAUNCH RETURNED 0" in r.stdout, r.stdout + r.stderr
    noise = ("qt.qpa.", "This plugin does not support propagateSizeHints()", "Matplotlib is building the font cache")
    left = [ln for ln in r.stderr.splitlines() if ln.strip() and not ln.startswith(noise)]
    assert left == []
    return r.stdout


def test_perf3_through_launch_the_first_results_do_not_load_scipy_on_the_ui_thread(tmp_path):
    """Before (4e1e548): the thread was never started; first Fiji-agreement result 1.3 s frozen."""
    out = _launch('''
pump(warm_imports.ready, 30)
assert warm_imports._thread is not None and LOOKS[-1] is True and LOOKS.count(True) == 1
assert WHERE["scipy.stats"] is False and WHERE["matplotlib.figure"] is False
print("GAP warm-up", longest[0])
study = win.study_tab
study._try_example()
for name, fn in (("analyze", study._analyse), ("agreement", win.agreement_tab._example)):
    gap, loaded = watched(fn)
    print("GAP", name, gap, "loaded on the UI thread:", loaded)
    assert loaded == [] and gap < 1.0
assert study._chips["test"].text() != "\\u2014", study.err.text()
assert "limits of agreement" in win.agreement_tab.report.toPlainText()
study._dirty = False
''', tmp_path)
    assert "LAUNCH RETURNED 0 True True" in out


def test_perf3_through_launch_quitting_around_the_warm_up_ends_cleanly(tmp_path):
    out = _launch("pass", tmp_path, "study_tab.WARM_UP_AFTER_MS = 600000")     # still waiting to look
    assert "LAUNCH RETURNED 0 False False" in out
    begun = "pump(lambda: warm_imports._thread is not None, 30)\n"
    assert "LAUNCH RETURNED 0 True False" in _launch(begun, tmp_path)           # the import is running
    for wait in (.1, .4):
        assert "LAUNCH RETURNED 0 True" in _launch(begun + "time.sleep(%s)" % wait, tmp_path)


def test_perf3_the_warm_up_waits_for_a_window_that_is_shown_late(tmp_path):
    out = _gui('''
win.hide()                                  # shown again long after the first look
pump(lambda: time.perf_counter() - t0 > 1.3)
assert warm_imports._thread is None and "scipy.stats" not in sys.modules
win.show()
pump(warm_imports.ready)
assert warm_imports._thread is not None and WHERE["scipy.stats"] is False
print("FINE")
''', tmp_path)
    assert "FINE" in out


def test_perf3_the_warm_up_stops_looking_for_a_window_that_never_comes(qtbot, monkeypatch):
    from app import study_tab
    looks = []
    real = study_tab.StudyTab._warm_up
    monkeypatch.setattr(study_tab, "WARM_UP_AFTER_MS", 5)
    monkeypatch.setattr(study_tab, "WARM_UP_TRIES", 3)
    monkeypatch.setattr(study_tab.StudyTab, "_warm_up", lambda self: (looks.append(1), real(self)))
    t = study_tab.StudyTab()
    qtbot.addWidget(t)
    qtbot.wait(200)
    assert len(looks) == 3


def test_perf3_analyze_before_the_warm_up_loads_scipy_off_the_ui_thread(tmp_path):
    out = _gui('''
warm_imports.start = lambda: None           # as if the timer had not fired yet
analyse()
assert WHERE["scipy.stats"] is False and warm_imports.ready() and warm_imports._thread is None
print("GAP", longest[0])
assert longest[0] < 1.0
print("FINE")
''', tmp_path)
    assert "FINE" in out


def test_perf3_analyze_and_agreement_while_the_warm_up_is_running(tmp_path):
    """The import is not started twice and the results are those of a session that waited."""
    body = '''
%s
analyse()
agree._example()
print("RESULT", study._chips["test"].text(), study._chips["p"].text(), agree.report.toPlainText())
'''
    during = _gui(body % ('warm_imports.start()\nassert not warm_imports.ready()\n'
                          'first = warm_imports._thread\nwarm_imports.start()\n'
                          'assert warm_imports._thread is first'), tmp_path)
    after = _gui(body % "warm_imports.load()", tmp_path)
    assert during.split("RESULT")[1] == after.split("RESULT")[1]


def test_perf3_the_warm_up_never_holds_up_closing(tmp_path):
    for wait in (0.0, 0.05, 0.3, 0.8):
        out = _gui('''
warm_imports.start()
assert warm_imports._thread.daemon
time.sleep(%r)
QTimer.singleShot(0, app.quit)
app.exec()
print("ENDED", warm_imports.ready(), flush=True)
''' % wait, tmp_path)
        assert "ENDED" in out


def test_perf3_no_background_thread_where_the_collector_is_on():
    """Tests and scripts keep Python's own collector, which could then run on that thread."""
    code = ("import gc, sys\nsys.path.insert(0, %r)\nfrom app import warm_imports as w\n"
            "assert gc.isenabled(); w.start(); assert w._thread is None and not w.ready()\n"
            "gc.disable(); w.MODULES = ('no_such_module_l12', 'json')\n"
            "w.start(); w._thread.join(); assert w.ready()\nprint('FINE')" % ROOT)
    r = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True)
    assert "FINE" in r.stdout, r.stderr


# ------------------------------------------------------------------ perf-10 loading a large study
def _old_bad_sizes(raw, num, mask, col):            # fb08e94, app/study_tab.py:1955
    out = []
    txt = raw.astype(str).str.strip()
    for i in range(len(raw)):
        if mask is not None and not bool(mask.iloc[i]):
            continue
        cell = txt.iloc[i]
        if not cell or pd.isna(raw.iloc[i]):
            continue
        v = num.iloc[i]
        if v != v:
            out.append((i, col, cell, "not a number"))
        elif v <= 0:
            out.append((i, col, cell, "zero or negative"))
    return out


def _old_rows(df, scol, rcol, dcol, acol):          # fb08e94, app/study_tab.py:1908
    samples, plates, index = [], [], {}
    for _, r in df.iterrows():
        g = str(r["group"]).strip()
        if not g:
            continue
        sg = str(r[scol]).strip() if scol else ""
        rep = str(r[rcol]).strip() if rcol else "plate1"
        d = r[dcol] if dcol else np.nan
        a = r[acol] if acol else np.nan
        if not any(x["group"] == g and x["subgroup"] == sg for x in samples):
            samples.append({"group": g, "subgroup": sg})
        if rcol and not rep:
            if d == d or a == a:
                rep = "plate1"
            else:
                continue
        key = (g, sg, rep)
        if key not in index:
            index[key] = {"group": g, "subgroup": sg, "replicate": rep, "diam": [], "area": [],
                          "source": str(r["source"]).strip() if "source" in df.columns else "",
                          "left_out": 0, "left_out_why": ""}
            plates.append(index[key])
        lo = str(r["left_out_plaques"]).strip() if "left_out_plaques" in df.columns else ""
        if lo and not index[key]["left_out"]:
            try:
                index[key]["left_out"] = int(float(lo))
            except ValueError:
                pass
        why = str(r["left_out_why"]).strip() if "left_out_why" in df.columns else ""
        if why and not index[key]["left_out_why"]:
            index[key]["left_out_why"] = why
        if d == d:
            index[key]["diam"].append(float(d))
        if a == a:
            index[key]["area"].append(float(a))
    return samples, plates


def _tables():
    """Awkward study tables: as text (what a file gives) and with typed columns."""
    from app import study_tab as T
    rng = np.random.default_rng(11)

    def pick(values, n):
        return [values[i] for i in rng.integers(0, len(values), n)]
    for case in range(24):
        n = 60
        d = {"group": pick(["WT", " WT ", "None", "007", "1.0", "", "  ", "mut"], n),
             "diameter_mm": pick(["1.25", "2,5", "", " 0.7 ", "3"], n) if case % 2 else
             pick(["1.25", "2.5", "", "1e-1"], n)}
        if case % 3:
            d["replicate"] = pick(["plate1", "p2", "", " ", "3", "NA"], n)
        if case % 4 > 1:
            d["subgroup"] = pick(["", "drug", "None", " drug"], n)
        if case % 5 > 1:
            d["area_mm2"] = pick(["", "4.5", "0.25"], n)
        if case % 5 > 2:
            d["source"] = pick(["a.csv", "", " b.csv"], n)
            d["left_out_plaques"] = pick(["", "0", "x", "2.0", "3", "nan"], n)
            d["left_out_why"] = pick(["", "CORE?", " flagged "], n)
        yield pd.DataFrame(d), T
    # typed columns: a whole-number group beside float sizes was read as "1.0" by the row loop
    num = {"group": rng.integers(1, 4, 40), "replicate": rng.integers(1, 3, 40),
           "diameter_mm": np.where(rng.random(40) < .2, np.nan, rng.uniform(.5, 3, 40))}
    yield pd.DataFrame(num), T
    yield pd.DataFrame(dict(num, source="x.csv")), T
    yield pd.DataFrame(dict(num, left_out_plaques=np.where(rng.random(40) < .5, np.nan, 2.0))), T
    # the tab's Long export
    yield pd.DataFrame({"group": pick(["A", "B"], 40), "replicate": pick(["p1", "p2", ""], 40),
                        "metric": pick(["Diameter (mm)", "Area (mm2)", "turbidity"], 40),
                        "value": pick(["1.5", "2", "", "0.3"], 40)}), T


@pytest.fixture
def tab(qtbot):
    from app import study_tab
    t = study_tab.StudyTab()
    qtbot.addWidget(t)
    yield t
    t._dirty = False


def test_perf10_the_loaded_study_is_the_same(tab, monkeypatch):
    calls = []
    real = pd.DataFrame.iterrows
    seen = 0
    for df, T in _tables():
        want = df.copy()
        want.columns = [c.strip().lower() for c in want.columns]
        for c in want.columns:
            if want[c].dtype == object:
                want[c] = want[c].fillna("").astype(str).str.strip()
        if "metric" in want.columns:
            is_d = want["metric"].str.lower().str.contains("diam")
            is_a = want["metric"].str.lower().str.contains("area")
            vals = T._numbers(want["value"].where(is_d | is_a, ""))[0]
            want = want.assign(_d=vals.where(is_d), _a=vals.where(is_a))
            dcol, acol = "_d", "_a"
        else:
            dcol, acol = "diameter_mm", "area_mm2" if "area_mm2" in want.columns else None
            for c in filter(None, (dcol, acol)):
                want[c] = T._numbers(want[c])[0]
        samples, plates = _old_rows(want, "subgroup" if "subgroup" in want.columns else None,
                                    "replicate" if "replicate" in want.columns else None, dcol, acol)
        monkeypatch.setattr(pd.DataFrame, "iterrows", lambda *a: calls.append(1) or real(*a))
        tab._samples, tab._plates = [], []
        tab._load_frame(df, "case")
        monkeypatch.setattr(pd.DataFrame, "iterrows", real)
        seen += 1
        assert repr(tab._samples) == repr(samples) and repr(tab._plates) == repr(plates)
    assert seen == 28 and calls == []               # and no row object per plaque any more


def test_perf10_the_refused_cells_are_the_same(tab):
    from app import study_tab as T
    rng = np.random.default_rng(5)
    cells = np.array(["1.5", "0", "-2", "", " ", "abc", "nan", "2,5", "1e3", "-0.0", "0.4"], object)
    for n in (0, 1, 80):
        raw = pd.Series(cells[rng.integers(0, len(cells), n)], dtype=object)
        typed = pd.Series(rng.choice([1.5, 0.0, -1.0, np.nan], n), dtype=float)
        for s in (raw, typed):
            num = T._numbers(s)[0]
            for mask in (None, pd.Series(rng.random(n) < .5, dtype=bool)):
                assert tab._bad_sizes(s, num, mask, "c") == _old_bad_sizes(s, num, mask, "c")


def test_perf10_the_message_still_names_the_line_of_the_file(tab, tmp_path):
    """The line numbers travel with the table that was read, not with the working copy."""
    from app import study_tab as T
    p = tmp_path / "s.csv"
    p.write_text("# note\ngroup,replicate,diameter_mm\n\nA,p1,1.5\nA,p1,oops\nB,p1,0\n")
    df = T._read_text_table(str(p))
    tab._load_frame(df, "s.csv")
    assert "s.csv has 2 cell(s)" in tab.err.text()
    assert "line 5: diameter_mm 'oops' (not a number)" in tab.err.text()
    assert "line 6: diameter_mm '0' (zero or negative)" in tab.err.text()
    assert df.attrs["line_numbers"] == [4, 5, 6]


# ------------------------------------------------------------------ perf-3 the table of many pairs
def _pairs(n, seed=1):
    """A comparisons table as the Comparisons tab shows it; the longest cells sit far down."""
    rng = np.random.default_rng(seed)

    def num():
        return rng.normal(0, 3, n).round(4)
    d = pd.DataFrame({
        "sample A": ["S%02d" % i for i in rng.integers(0, 40, n)],
        "sample B": ["phage WiW %d" % i for i in rng.integers(0, 40, n)],
        "mean A": num(), "difference": num(),
        "95% CI": ["[%.3g, %.3g]" % (a, b) for a, b in zip(num(), num())],
        "p (adjusted)": rng.choice(["< 0.001", "0.123", "n/a"], n),
        "signif": rng.choice(["***", "ns", ""], n)})
    if n > 60:
        d.loc[n - 40, "sample A"] = "WWWiii \u2014 \u00c5ngstr\u00f6m \u0394fliC"
        d.loc[n - 50, "mean A"] = np.nan
        d.loc[n - 45, "95% CI"] = "[-0.000123, 1.23e+04]"
    return d


@pytest.mark.parametrize("sheet", [False, True])
def test_perf3_table_columns_have_the_widths_qt_would_give(qtbot, sheet):
    """Hidden tables (the Comparisons tab is behind the first one while Analyze runs)."""
    from PySide6.QtWidgets import QApplication
    from app import study_tab, style
    app = QApplication.instance()
    before = app.styleSheet()
    app.setStyleSheet(style.get_stylesheet("light") if sheet else "")
    try:
        new, qt = study_tab.StudyTab(), study_tab.StudyTab()
        qtbot.addWidget(new); qtbot.addWidget(qt)
        for n in (0, 1, 3, 780, 66, 0, 200):
            d = _pairs(n, seed=n)
            new._set_table(new.tbl_cmp, d)
            qt.tbl_cmp.model().set_dataframe(d)
            qt.tbl_cmp.resizeColumnsToContents()
            assert ([new.tbl_cmp.columnWidth(c) for c in range(d.shape[1])]
                    == [qt.tbl_cmp.columnWidth(c) for c in range(d.shape[1])]), n
            # the whole table is there: same cells, same order, same text
            m, q = new.tbl_cmp.model(), qt.tbl_cmp.model()
            assert m.rowCount() == n and m.dataframe().equals(d)
            for r in range(0, n, 37):
                assert [m.index(r, c).data() for c in range(7)] == [q.index(r, c).data() for c in range(7)]
        new._set_table(new.tbl_cmp, None)
        assert new.tbl_cmp.model().rowCount() == 0
    finally:
        app.setStyleSheet(before)


def test_perf3_qt_is_not_asked_for_every_cell(tab, monkeypatch):
    from app.widgets import PandasTableModel
    asked, real = [], PandasTableModel.data
    monkeypatch.setattr(PandasTableModel, "data", lambda self, i, role=0: asked.append(1) or real(self, i, role))
    d = _pairs(780)
    tab.tbl_cmp.model().set_dataframe(d)
    tab.tbl_cmp.resizeColumnsToContents()
    whole = len(asked)
    asked.clear()
    tab._set_table(tab.tbl_cmp, d)
    assert whole > 780 * 7 and len(asked) < whole / 20, (whole, len(asked))
