"""Release decision: the app's default Plaque size for Current / Sensitive is Standard.

The default lives in ONE place, ``engine_api.DEFAULT_PLAQUE_SIZE``. These tests pin what follows
from it: every tab starts on it and every table resolves to it (and follow it when it changes),
Standard through the app is the command line's default detection, and a plate of small plaques
that Standard finds nothing on says so, plainly and in the same words on every tab.

No detection or measurement logic is tested for change here; the hint is text only.
"""
import json
import math
import os
import shutil
import subprocess
import sys

import pandas as pd
import pytest

try:
    import PySide6  # noqa: F401
    import pytestqt  # noqa: F401
    HAVE_QT = True
except ImportError:                                   # the CI image has neither
    HAVE_QT = False
needs_qt = pytest.mark.skipif(not HAVE_QT, reason="PySide6 / pytest-qt not installed")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import plaque_qc                                                   # noqa: E402
from app import batch_measure, engine_api                          # noqa: E402
from app import validate as V                                      # noqa: E402

if HAVE_QT:
    from PySide6.QtCore import Qt                                  # noqa: E402
    from PySide6.QtWidgets import QFileDialog, QMessageBox         # noqa: E402
    from app import ui as appui                                    # noqa: E402

TIMEOUT = 240_000
TEST_PLATES = os.path.join(ROOT, "Test_plates")
PLATE_11 = os.path.join(TEST_PLATES, "small", "Plate_11.tif")     # 55 mm: 0 Standard, 38 Small / Auto
NO_PLAQUES = ("No plaques found with Plaque size: Standard. If the plate has small plaques, "
              "choose Small or Auto and detect again.")


def _mode_index(key):
    return [k for _l, k, _h in appui.MODES].index(key)




def _batch_tab(win):
    return win.tabs.widget(1).widget()


def _compare_tab(win):
    return win.tabs.widget(2).widget()


@pytest.fixture
def dialogs(monkeypatch):
    if not HAVE_QT:
        pytest.skip("PySide6 not installed")
    seen = []
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, _n=name, **k: seen.append((_n, a[1] if len(a) > 1 else "")) or QMessageBox.Ok))
    return seen


@pytest.fixture
def window(qtbot, dialogs):
    win = appui.MainWindow()
    qtbot.addWidget(win)
    win.show()
    win.resize(1320, 880)
    qtbot.wait(50)
    return win


def _tabs_on_current(win):
    """The three Plaque size boxes with the Current engine selected."""
    boxes = []
    for tab in (win.measure_tab, _batch_tab(win), _compare_tab(win)):
        if hasattr(tab, "mode"):
            tab.mode.setCurrentIndex(_mode_index("current"))
        boxes.append(tab.scale_box)
    return boxes


# =========================================================================== the default
def test_the_release_default_is_standard():
    assert engine_api.DEFAULT_PLAQUE_SIZE == "standard"


@needs_qt
def test_untouched_tabs_start_on_the_default_for_current_and_sensitive(window):
    dflt = engine_api.DEFAULT_PLAQUE_SIZE
    for box in _tabs_on_current(window):
        assert box.isEnabled() and box.scale() == dflt == "standard"
        assert [box.itemData(i) for i in range(box.count())] == ["auto", "standard", "small"]
    for tab in (window.measure_tab, _batch_tab(window)):
        tab.mode.setCurrentIndex(_mode_index("sensitive"))
        assert tab.scale_box.scale() == dflt
        tab.mode.setCurrentIndex(_mode_index("published"))        # Published: Standard, never Auto
        assert tab.scale_box.scale() == "standard"


@needs_qt
def test_the_tooltips_say_default_only_for_the_default(window):
    box = window.measure_tab.scale_box
    window.measure_tab.mode.setCurrentIndex(_mode_index("current"))
    tips = {box.itemData(i): box.itemData(i, Qt.ToolTipRole) for i in range(box.count())}
    assert "This is the default." in tips["standard"]
    assert "default" not in tips["auto"].replace("command line's default", "")
    assert "default" not in tips["small"].replace("command line's default", "")
    assert "Recommended" not in " ".join(tips.values())
    assert "same as the command line's default (the path validated against manual tracing)" in tips["standard"].replace(
        "the same as", "same as")
    assert "found from about 0.3 mm" in tips["small"] and "dark centre" in tips["small"]
    assert "Both passes merged" in tips["auto"] and "sizes only where they are reliable" in tips["auto"]
    assert "provisional" in tips["auto"]


@needs_qt
@pytest.mark.parametrize("chosen", ["auto", "small"])
def test_changing_the_constant_changes_every_tab_table_and_text(qtbot, dialogs, monkeypatch,
                                                                neutral_plate_tif, tmp_path, chosen):
    monkeypatch.setattr(engine_api, "DEFAULT_PLAQUE_SIZE", chosen)
    win = appui.MainWindow()
    qtbot.addWidget(win)
    for box in _tabs_on_current(win):
        assert box.scale() == chosen
    box = win.measure_tab.scale_box
    tips = {box.itemData(i): box.itemData(i, Qt.ToolTipRole) for i in range(box.count())}
    assert [k for k, t in tips.items() if "This is the default." in t] == [chosen]
    # the Published box follows it where it can (it never runs Auto)
    win.measure_tab.mode.setCurrentIndex(_mode_index("published"))
    assert win.measure_tab.scale_box.scale() == ("small" if chosen == "small" else "standard")
    # the mode tables of app/batch_measure.py and app/validate.py resolve to it
    assert V.plaque_size_of("current") == V.plaque_size_of("sensitive") == chosen
    assert V.plaque_size_of("published") == "standard"
    seen = []
    real = engine_api.detect_single
    monkeypatch.setattr(engine_api, "detect_single",
                        lambda *a, **k: seen.append(k.get("scale")) or real(*a, **k))
    folder = tmp_path / "p"
    folder.mkdir()
    shutil.copy(neutral_plate_tif, folder / "neutral_plate.tif")
    r = batch_measure.batch_measure(str(folder), plate_mm=90, mode="current", out_dir=str(tmp_path / "o"))
    assert seen[-1] == chosen
    assert json.load(open(os.path.join(r["out_dir"], "run_metadata.json")))["settings"]["plaque_size"] == chosen
    assert r["plaque_size"] == chosen
    lab = tmp_path / "labels_neutral_plate.json"
    lab.write_text(json.dumps({"meta": {"image_path": str(folder / "neutral_plate.tif")},
                               "plaques": [{"x_px": 380, "y_px": 380, "r_px": 26}]}))
    seen.clear()
    V.score_label_file(str(lab), mode="current")
    assert seen == [chosen]
    assert V.score_label_file(str(lab), mode="current")["engine"] == "Current, " + chosen.capitalize()


def test_the_mode_tables_carry_no_plaque_size_of_their_own():
    assert batch_measure.MODE_KWARGS["current"] == {} and "scale" not in batch_measure.MODE_KWARGS["sensitive"]
    assert V._MODE_KWARGS["current"] == {} and "scale" not in V._MODE_KWARGS["sensitive"]


# =========================================================================== Validate says so
def _label(path, img_name, img_path):
    mmpp = 90.0 / 760.0
    plaques = [(380, 380), (520, 400), (430, 540), (560, 550), (350, 500)]
    recs = [{"index": i + 1, "x_px": float(x), "y_px": float(y), "r_px": 26.0,
             "area_px": math.pi * 26 ** 2, "diam_mm": round(52 * mmpp, 3), "source": "auto",
             "kind": "plaque"} for i, (x, y) in enumerate(plaques)]
    meta = {"image": img_name, "image_path": img_path, "mm_per_px": mmpp, "dish_diam_px": 760,
            "schema": "plaque-groundtruth-v1"}
    with open(str(path), "w") as fh:
        json.dump({"meta": meta, "plaques": recs}, fh)


@needs_qt
def test_validate_scores_with_the_default_and_says_so(qtbot, neutral_plate_tif, tmp_path):
    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QMainWindow
    d = tmp_path / "labels"
    d.mkdir()
    shutil.copy(neutral_plate_tif, str(d / "plate0.tif"))
    _label(d / "labels_plate0.json", "plate0.tif", str(d / "plate0.tif"))
    res = V.validate(str(d), modes=("current", "published"))
    pp = res["per_plate_df"]
    assert list(pp["engine"]) == ["Current, Standard", "Published, Standard"]
    assert list(pp["plaque_size"]) == ["standard", "standard"]
    sent = V.report_sentence(res, {"current": "Current (corrected)", "published": "Published (validated)"}, "9.9")
    assert "the Current (corrected) engine (plaque size Standard) of Plaque Toolkit 9.9" in sent
    win = QMainWindow()
    tab = appui.ValidateTab(QThreadPool())
    win.setCentralWidget(tab)
    qtbot.addWidget(win)
    tab._done(res)
    assert "Current, Standard" in tab.sentence.text() or "plaque size Standard" in tab.sentence.text()


# =========================================================================== app == command line
def _cli_areas(plate, mm, tmp_path):
    """The command line's default detection (no --published, no -small): its AREA_PXL values."""
    out = tmp_path / ("cli_" + os.path.basename(plate))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "plaque_size_tool.py"), "-i", plate,
                        "-p", str(mm), "-o", str(out)], cwd=str(tmp_path), capture_output=True,
                       text=True, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    csv = [f for f in os.listdir(out) if f.startswith("data-green-") and f.endswith(".csv")]
    assert len(csv) == 1
    return pd.read_csv(out / csv[0])["AREA_PXL"].to_numpy()


@pytest.mark.parametrize("rel,mm", [("large/Plate_8.tif", 90), ("small/Plate_9.tif", 55)])
def test_app_current_standard_is_the_command_lines_default(rel, mm, tmp_path):
    plate = os.path.join(TEST_PLATES, *rel.split("/"))
    det = engine_api.detect_single(plate, plate_mm=mm, scale=engine_api.DEFAULT_PLAQUE_SIZE)
    assert det["scale"] == "standard"
    app_areas = sorted(round(float(p["area_pxl"]), 2) for p in det["plaques"])
    cli = sorted(round(float(a), 2) for a in _cli_areas(plate, mm, tmp_path))
    assert det["n_plaques"] == len(cli) > 0
    assert app_areas == pytest.approx(cli, abs=0.01)         # as sets: same areas in pixels


# =========================================================================== the empty-plate hint
def test_the_one_sentence_for_a_plate_with_no_plaques():
    z = plaque_qc.zero_plaque_sentence
    assert z("standard") == NO_PLAQUES
    assert z("standard", ["Plate_11.tif"]) == (
        "No plaques found on Plate_11.tif with Plaque size: Standard. If the plate has small "
        "plaques, choose Small or Auto and detect again.")
    assert z("auto") == ("No plaques found with Plaque size: Auto. If the plate has plaques, choose "
                         "Small and detect again.")
    assert z("small") == ("No plaques found with Plaque size: Small. If the plate has plaques, choose "
                          "Auto or Standard and detect again.")
    assert z(None) == "" and z("nonsense") == ""            # Precise has no Plaque size
    # Published offers only Standard and Small: Auto is never named
    assert z("standard", published=True) == (
        "No plaques found with Plaque size: Standard. If the plate has small plaques, choose Small "
        "and detect again.")
    assert "Auto" not in z("small", published=True).split("Plaque size: Small.")[1]


def test_plate_11_has_zero_plaques_on_standard_and_many_on_small_and_auto():
    counts = {s: engine_api.detect_single(PLATE_11, plate_mm=55, scale=s)["n_plaques"]
              for s in ("standard", "small", "auto")}
    assert counts == {"standard": 0, "small": 38, "auto": 38}


def _open_on_measure(win, qtbot, monkeypatch, path, dish, scale=None):
    tab = win.measure_tab
    tab.mode.setCurrentIndex(_mode_index("current"))
    if scale:
        tab.scale_box.set_scale(scale)
    tab.plate.setValue(dish)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(path), "")))
    tab.det = None
    tab.open_btn.click()
    qtbot.waitUntil(lambda: tab.det is not None and not tab.busy, timeout=TIMEOUT)
    qtbot.wait(30)
    return tab


@needs_qt
def test_measure_tab_says_what_to_do_when_standard_finds_no_plaque(window, qtbot, monkeypatch, tmp_path):
    tab = _open_on_measure(window, qtbot, monkeypatch, PLATE_11, 55)        # the app's default
    assert tab.det["scale"] == engine_api.DEFAULT_PLAQUE_SIZE == "standard"
    assert tab.det["n_plaques"] == 0 and tab.model.rowCount() == 0
    assert NO_PLAQUES in tab.flag_label.text()
    window.grab().save(str(os.environ.get("PT_SHOT", tmp_path / "measure_plate_11_standard.png")))
    # the same plate on Small: plaques are found, so no hint
    tab.scale_box.set_scale("small")
    tab.det = None
    tab.redetect()
    qtbot.waitUntil(lambda: tab.det is not None and not tab.busy, timeout=TIMEOUT)
    assert tab.det["n_plaques"] == 38 and "No plaques found" not in tab.flag_label.text()


@needs_qt
def test_measure_tab_gives_no_hint_when_standard_finds_plaques(window, qtbot, monkeypatch,
                                                               neutral_plate_tif):
    tab = _open_on_measure(window, qtbot, monkeypatch, neutral_plate_tif, 90)
    assert tab.det["n_plaques"] > 0 and "No plaques found" not in tab.flag_label.text()


@needs_qt
def test_batch_tab_says_what_to_do_for_a_plate_with_no_plaques(window, qtbot, tmp_path, neutral_plate_tif):
    folder = tmp_path / "plates"
    folder.mkdir()
    shutil.copy(PLATE_11, folder / "Plate_11.tif")
    tab = _batch_tab(window)
    tab.mode.setCurrentIndex(_mode_index("current"))
    tab.folder.setText(str(folder))
    tab.plate.setValue(55)
    tab._run()
    qtbot.waitUntil(lambda: tab.last_out is not None, timeout=TIMEOUT)
    assert tab.scale_box.scale() == "standard"
    assert plaque_qc.zero_plaque_sentence("standard", ["Plate_11.tif"]) in tab.status.text()
    assert tab.model.rowCount() == 1
    # a folder where every plate has plaques says nothing of the kind
    good = tmp_path / "good"
    good.mkdir()
    shutil.copy(neutral_plate_tif, good / "neutral_plate.tif")
    tab.last_out = None
    tab.folder.setText(str(good))
    tab.plate.setValue(90)
    tab._run()
    qtbot.waitUntil(lambda: tab.last_out is not None, timeout=TIMEOUT)
    assert "No plaques found" not in tab.status.text()


@needs_qt
def test_compare_tab_says_what_to_do_for_a_plate_with_no_plaques(window, qtbot, tmp_path):
    folder = tmp_path / "cmp"
    folder.mkdir()
    shutil.copy(PLATE_11, folder / "Plate_11.tif")
    tab = _compare_tab(window)
    tab.folder["edit"].setText(str(folder))
    tab.plate.setValue(55)
    assert tab.scale_box.scale() == "standard"
    tab.run()
    qtbot.waitUntil(lambda: tab.run_btn.isEnabled(), timeout=TIMEOUT)
    text = tab.qc.text()
    assert "0 plaques: Plate_11." in text
    assert NO_PLAQUES in text and "Also check the Dish size." in text


@needs_qt
def test_every_tab_uses_the_same_helper_for_the_sentence():
    """One helper: the app's own source builds the sentence nowhere else."""
    src = open(os.path.join(ROOT, "app", "ui.py"), encoding="utf-8").read()
    assert src.count("zero_plaque_sentence(") == 3            # Measure, Batch, Compare
    assert "No plaques found" not in src


@needs_qt
def test_published_engine_hint_never_offers_auto(window, qtbot, monkeypatch, tmp_path):
    """Published has no Auto in its Plaque size box, so its hint must not send the user there."""
    tab = window.measure_tab
    tab.mode.setCurrentIndex(_mode_index("published"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (PLATE_11, "")))
    tab.plate.setValue(55)
    tab.det = None
    tab.open_btn.click()
    qtbot.waitUntil(lambda: tab.det is not None and not tab.busy, timeout=TIMEOUT)
    assert tab.det["published"] is True and tab.det["n_plaques"] == 0
    want = plaque_qc.zero_plaque_sentence("standard", published=True)
    assert want in tab.flag_label.text() and "Auto" not in want
    folder = tmp_path / "pub"
    folder.mkdir()
    shutil.copy(PLATE_11, folder / "Plate_11.tif")
    b = _batch_tab(window)
    b.mode.setCurrentIndex(_mode_index("published"))
    b.folder.setText(str(folder))
    b.plate.setValue(55)
    b._run()
    qtbot.waitUntil(lambda: b.last_out is not None, timeout=TIMEOUT)
    assert plaque_qc.zero_plaque_sentence("standard", ["Plate_11.tif"], published=True) in b.status.text()
    assert "or Auto" not in b.status.text()
