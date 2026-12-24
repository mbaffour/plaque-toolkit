"""L12 misc3: the photo web app, the Analyze tab and the label store (verification findings)."""
import importlib.util
import os
import re

import cv2
import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------ V-web-4: the dish colour in the key
@pytest.fixture(scope="module")
def web():
    pytest.importorskip("shiny")
    spec = importlib.util.spec_from_file_location("l12_misc3_webapp",
                                                  os.path.join(ROOT, "webapp", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_dish_colour_word_is_no_outline_class_s_word(web):
    from plaque_stats import legend_key
    pgui = web._engine().pgui
    words = [legend_key.colour_name("#%02X%02X%02X" % rgb) for _n, rgb, _s in pgui.PLAQUE_CLASSES.values()]
    assert legend_key.colour_name("#%02X%02X%02X" % web.DISH_RGB) == "red"
    assert len(set(words + ["red"])) == len(words) + 1


@pytest.mark.parametrize("lawn", [45, 200])
def test_the_key_colour_words_differ_pairwise_and_the_dish_is_drawn(web, tmp_path, monkeypatch, lawn):
    from plaque_stats import legend_key
    pgui = web._engine().pgui
    rows = [(200, 250, 60, "plaqseg"), (600, 250, 60, "pst"), (350, 550, 70, "plaqseg"),
            (390, 550, 70, "plaqseg")]
    df = pd.DataFrame([[x, y, 0.0, s, d] for x, y, d, s in rows],
                      columns=["X", "Y", "DIAMETER_MM", "SOURCE", "DIAMETER_PXL"])
    written, real = [], pgui.write_figure
    monkeypatch.setattr(pgui, "write_figure", lambda a, p: written.append(a) or real(a, p))
    _path, key = web._plate_figure(np.full((900, 900, 3), lawn, np.uint8), df, None,
                                   {"center": (450.0, 450.0), "radius": 400.0}, str(tmp_path))
    words = legend_key._colour_words(key["entries"])
    assert len(words) == 4 and len(set(words)) == 4
    assert words[-1] == "red" and key["entries"][-1]["label"] == web.DISH_NAME
    assert np.all(written[0] == np.array(web.DISH_RGB[::-1], np.uint8), axis=-1).sum() > 500
    assert "%s (red, dashed line)" % web.DISH_NAME in web._key_text(key)


# ------------------------------------------------------------ V-web-6: nothing sideways at 390 px
def test_the_page_title_may_wrap_on_a_narrow_screen(web):
    # measured in Chrome at 390 px: the one element wider than the page was the title (19 px)
    from htmltools import TagList
    page = TagList(web.app_ui).render()
    head = "".join(str(d.head) for d in page["dependencies"] if d.head is not None) + page["html"]
    assert ".bslib-page-title{white-space:normal" in head
    assert "bslib-page-title" in page["html"]


# ------------------------------------------------------------ the Analyze tab, driven offscreen
@pytest.fixture
def dialogs(monkeypatch):
    """Every modal and file dialog answered without a window; what each said is recorded."""
    pytest.importorskip("pytestqt")
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
    q = {"save": "", "open": "", "openN": [], "said": []}
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (q["save"], "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (q["open"], "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: (list(q["openN"]), "")))
    for name in ("question", "warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, **k: q["said"].append(a[2]) or QMessageBox.No))
    monkeypatch.setattr(QInputDialog, "getText",
                        staticmethod(lambda *a, **k: q["said"].append(a[2]) or ("", False)))
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: q["said"].append(a[2]) or ("", False)))
    return q


@pytest.fixture
def tab(qtbot):
    from app.study_tab import StudyTab
    t = StudyTab()
    qtbot.addWidget(t)
    return t


# ------------------------------------------------------------ V-security-6: names are text
def _shows_as_text(shown, name):
    """True when `shown` (a tooltip / box text, where Qt guesses the format) holds `name` only
    as escaped characters inside our own rich-text wrapper (app.messages.plain)."""
    from html import escape
    return shown.startswith("<p ") and escape(name) in shown and name not in shown


def test_a_file_named_like_html_is_shown_as_text(tab, dialogs, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    from app.study_tab import _AssignDialog
    name = "<img src=x>.csv"
    f = tmp_path / name
    f.write_text("area_um2\n3\n4\n")
    dialogs["openN"] = [str(f)]
    tab._samples.append({"group": "<b>WT</b>", "subgroup": ""})
    tab._refresh_tree()
    tab._add_csvs()                                             # no diameter column: refused
    assert name in tab.err.text() and tab.err.textFormat() == Qt.PlainText
    (tmp_path / name).write_text("mm\n1\n2\n")                  # asks which column
    tab._add_csvs()
    assert _shows_as_text(dialogs["said"][-1], name)
    (tmp_path / name).write_text("diameter_mm\n1\n2\n")
    tab._add_csvs()
    top = tab.tree.topLevelItem(0)
    assert top.text(0) == "<b>WT</b>"
    assert _shows_as_text(top.child(0).toolTip(0), name)
    tab.tree.setCurrentItem(top.child(0))
    tab._edit_sample()                                          # rename-plate box names the sample
    assert _shows_as_text(dialogs["said"][-1], "<b>WT</b>")
    tab._ask_unsized("some " + name, {"left_out": {"n": 0}})
    assert _shows_as_text(dialogs["said"][-1], name)
    dlg = _AssignDialog(tab, [{"stem": name[:-4], "path": str(f), "n": 2, "diam": [1, 2],
                               "area": [], "label": None}], [])
    assert _shows_as_text(dlg.table.item(0, 0).toolTip(), name)
    assert _shows_as_text(dlg.table.item(0, 4).toolTip(), name[:-4])
    for lab in (tab.err, tab.warn_lbl, tab.caution_lbl, tab.count_lbl, tab.fig_caption, tab.cmp_cap,
                tab._chips["effect"]):
        assert isinstance(lab, QLabel) and lab.textFormat() == Qt.PlainText


# ------------------------------------------------------------ V-security-3: formula-like names
NAMES = ["=WT", "+phage", "-80C stock", "@x", "'WT", "'=WT", "-5", "'-5", "''@y", "# 3", "plain"]
STARTS = ("=", "+", "-", "@", "\t", "\r")


def test_the_cell_and_name_helpers_are_exact_inverses():
    import label_store as ls
    for v in NAMES + ["\tq", "\rq", "'", "''", "", 3, -2.5, None]:
        assert ls.csv_name(ls.csv_cell(v)) == v
    assert [ls.csv_cell(v) for v in ("=WT", "'=WT", "'WT", "-5", -5)] == [
        "'=WT", "''=WT", "'WT", "-5", -5]       # L12 r4: a signed number is not a formula


def _fill(tab):
    for i, n in enumerate(NAMES):
        tab._samples.append({"group": n, "subgroup": n})
        tab._add_plate(i, [1.0 + i, 2.0], [3.0, 4.0], rep=n, source=n + ".csv")
    tab._refresh_tree()


def _state(tab):
    return ([(s["group"], s["subgroup"]) for s in tab._samples],
            [(p["group"], p["subgroup"], p["replicate"], p["diam"], p["area"], p["source"])
             for p in tab._plates])


def _raw_names(path):
    import csv
    with open(path, newline="", encoding="utf-8") as fh:
        return [c for row in csv.reader(fh) for c in row]


@pytest.mark.parametrize("save", ["_save_study", "_save_data_wide", "_save_data_long"])
def test_names_survive_save_and_load(tab, dialogs, tmp_path, save):
    _fill(tab)
    want = _state(tab)
    path = str(tmp_path / "s.csv")
    dialogs["save"] = dialogs["open"] = path
    getattr(tab, save)()
    cells = _raw_names(path)
    assert not [c for c in cells if c.startswith(STARTS)        # nothing a spreadsheet would run
                and not re.fullmatch(r"[+-][\d.]+", c)]           # (a signed number is just a number)
    assert "'=WT" in cells and "''=WT" in cells and "'WT" in cells
    tab._samples, tab._plates, tab._dirty = [], [], False
    tab._load_study()
    got = _state(tab)
    if save == "_save_data_long":                                # that format keeps no source
        want = (want[0], [p[:5] + ("",) for p in want[1]])
    assert got == want


@pytest.mark.parametrize("route", ["_add_csvs", "_import_assign"])
def test_names_survive_add_csv_and_import(tab, dialogs, tmp_path, monkeypatch, route):
    from PySide6.QtWidgets import QDialog
    from app import study_tab as ST
    _fill(tab)
    want = _state(tab)
    path = str(tmp_path / "s.csv")
    dialogs["save"], dialogs["openN"] = path, [path]
    tab._save_study()
    tab._samples, tab._plates = [], []
    monkeypatch.setattr(ST._AssignDialog, "exec", lambda self: QDialog.Accepted)
    getattr(tab, route)()
    assert _state(tab)[0] == want[0]
    assert [p[:5] for p in _state(tab)[1]] == [p[:5] for p in want[1]]


@pytest.mark.parametrize("route", ["_add_csvs", "_import_assign"])
def test_a_batch_table_reads_back_with_the_real_names(tab, dialogs, tmp_path, monkeypatch, route):
    """Batch writes its name cells with summarize_plates._safe_cell (its own lane)."""
    from PySide6.QtWidgets import QDialog
    from app import study_tab as ST
    from summarize_plates import _safe_cell
    names = ["=p1.tif", "-80C_2.tif", "@c.tif"]
    path = tmp_path / "all_plaques.csv"
    pd.DataFrame({"IMAGE": [_safe_cell(n) for n in names], "DIAMETER_MM": [1.0, 2.0, 3.0],
                  "QC_FLAG": ["OK"] * 3}).to_csv(path, index=False)
    dialogs["openN"] = [str(path)]
    tab._samples.append({"group": "WT", "subgroup": ""})
    tab._refresh_tree()
    monkeypatch.setattr(ST._AssignDialog, "exec", lambda self: QDialog.Accepted)
    monkeypatch.setattr(ST, "_sample_guess", lambda stem: "WT")
    getattr(tab, route)()
    assert [p["source"] for p in tab._plates] == ["all_plaques.csv · %s" % n for n in names]


def test_the_shipped_example_is_written_as_before(tmp_path):
    from app import study_tab as ST
    df = pd.read_csv(os.path.join(ROOT, "plaque_stats", "example_data_wide.csv"))
    ST._write_csv(df, str(tmp_path / "out.csv"))
    assert (tmp_path / "out.csv").read_bytes() == df.to_csv(index=False).encode("utf-8")


def test_the_saved_summary_tables_hold_no_formula(tab, dialogs, tmp_path):
    pytest.importorskip("scipy")
    for i, n in enumerate(["=WT", "-80C stock"]):
        tab._samples.append({"group": n, "subgroup": ""})
        for k in range(3):
            tab._add_plate(i, [1.0 + i + k / 10, 1.5 + i], [1.0, 2.0])
    tab._refresh_tree()
    tab.analyse_btn.click()
    path = str(tmp_path / "sum.csv")
    dialogs["save"] = path
    tab._save_summary()
    cells = _raw_names(path) + _raw_names(str(tmp_path / "sum_pairwise.csv"))
    assert "'=WT" in cells and "'-80C stock" in cells
    assert not [c for c in cells if c[:1] in ("=", "@") or c.startswith("-80C")]


# ------------------------------------------------------------ V-security-3 / 5: the label store
def test_the_label_store_marks_formula_cells_and_reads_them_back(tmp_path):
    import csv
    import json
    import label_store as ls
    root = str(tmp_path / "store")
    meta = {"image": "=1+1.tif", "mm_per_px": 0.05}
    plaques = [{"=3+3": "=4+4", "source": "auto", "x_px": -2.5}]
    paths = [ls.file_into_store(meta, plaques, root=root, engine="=2+2", app_version="@x",
                                notes="'=kept", source="app"),
             ls.file_into_store(dict(meta, image="-80C_2.tif"), plaques, root=root, notes="-"),
             ls.file_into_store(dict(meta, image="'+q.tif"), plaques, root=root)]
    cat = os.path.join(root, "catalog.csv")
    with open(cat, newline="", encoding="utf-8") as fh:
        raw = list(csv.reader(fh))
    assert not [c for r in raw for c in r if c[:1] in ("=", "+", "-", "@")]
    _header, rows = ls._read_catalog(cat)          # after two rewrites the first row is as filed
    assert [r["image"] for r in rows] == ["=1+1.tif", "-80C_2.tif", "'+q.tif"]
    assert [r["sample"] for r in rows] == ["=1+1", "-80C", "'+q"]
    assert (rows[0]["engine"], rows[0]["app_version"], rows[0]["notes"]) == ("=2+2", "@x", "'=kept")
    assert ls.catalog_summary(root) == (3, 3, {"=1+1": 1, "-80C": 1, "'+q": 1})
    with open(os.path.splitext(paths[0])[0] + ".csv", newline="", encoding="utf-8") as fh:
        assert list(csv.reader(fh)) == [["'=3+3", "source", "x_px"], ["'=4+4", "auto", "-2.5"]]
    with open(paths[0], encoding="utf-8") as fh:                  # the JSON keeps the real names
        assert json.load(fh)["meta"]["image"] == "=1+1.tif"


@pytest.mark.parametrize("path", ["//server/share/p.png", "\\\\server\\share\\p.png",
                                  "\\/server/share/p.png", "/\\server\\share\\p.png"])
def test_a_network_path_is_never_looked_at(tmp_path, monkeypatch, path):
    import label_store as ls
    assert ls.is_network_path(path)
    looked = []
    monkeypatch.setattr(ls.os.path, "isabs", lambda p: True)       # as Windows would answer
    monkeypatch.setattr(ls.os.path, "isfile", lambda p: looked.append(p) or False)
    assert ls.find_image(str(tmp_path / "labels_x.json"), {"image_path": path}) == (None, None)
    assert path not in looked


def test_ordinary_paths_are_not_network_paths():
    import label_store as ls
    for p in ("/Users/a/p.png", "C:\\a\\p.png", "p.png", "", "/a//b.png"):
        assert not ls.is_network_path(p)


def test_importing_the_label_store_still_loads_no_pandas():
    import subprocess
    import sys
    code = "import sys; import label_store; print('pandas' in sys.modules)"
    out = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.stdout.strip() == "False", out.stderr


# ------------------------------------------------------------ the width box (analyze3's report)
def test_the_width_box_steps_like_the_height_box(tab):
    from PySide6.QtCore import Qt
    assert (tab.width_in.decimals(), tab.width_in.singleStep()) == (2, 0.2)
    assert tab.width_in.value() == 8.0
    tab.width_in.stepUp()
    assert tab.width_in.value() == pytest.approx(8.2)
    tab.width_in.stepDown(); tab.width_in.stepDown()
    assert tab.width_in.value() == pytest.approx(7.8)
    assert tab._opts("diam")["width"] == pytest.approx(7.8)
    assert tab.width_in.text() == "7.80"
    for key, preset in (("single", 83 / 25.4), ("double", 174 / 25.4)):
        tab.size_sel.setCurrentIndex(tab.size_sel.findData(key))
        assert tab.width_in.value() == pytest.approx(preset, abs=0.01)     # kept to 2 decimals
        assert tab._opts("diam")["width"] == preset                        # used exactly
    tab.size_sel.setCurrentIndex(0)
    assert tab.width_in.value() == pytest.approx(7.8)                      # the user's own, back
