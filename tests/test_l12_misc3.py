"""L12 misc3: the photo web app, the Analyze tab and the label store (verification findings)."""
import importlib.util
import os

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
