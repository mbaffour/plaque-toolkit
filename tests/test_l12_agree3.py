"""Improvement loop 2026-12, lane "agree3": the agreement tools' degenerate inputs, missing-value
texts, the figure's key and what the web app serves (findings of the web verifier, V-web-*)."""
import math
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AG_DIR = os.path.join(ROOT, "plaque_stats", "agreement")
sys.path.insert(0, ROOT)
sys.path.insert(0, AG_DIR)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import agreement as ag                     # noqa: E402  command line + web core
import app_py as B                         # noqa: E402  the web app
from app import agreement as dag           # noqa: E402  desktop core
from matplotlib import colors as mcolors   # noqa: E402
from matplotlib.markers import MarkerStyle  # noqa: E402

BOTH = pytest.mark.parametrize("mod", [ag, dag], ids=["cli", "desktop"])
WHICH = pytest.mark.parametrize("which", ["both", "scatter", "bland"])

OFF_M = [1.1, 1.4, 1.7, 2.2, 2.9, 1.3, 1.9, 2.4, 0.8, 3.1]
OFF_T = [v + 0.1 for v in OFF_M]           # a constant offset, with float noise in the differences


def _hex(c):
    return mcolors.to_hex(c, keep_alpha=False).upper()


def _marker_of(path):
    for m in ("o", "^"):
        st = MarkerStyle(m)
        want = st.get_path().transformed(st.get_transform())
        if path.vertices.shape == want.vertices.shape and np.allclose(path.vertices, want.vertices):
            return m
    return "?"


def _drawn(fig):
    """What the axes actually show: the (kind, colour, marker or line type) of every data artist."""
    out = set()
    for ax in fig.axes:
        for ln in ax.lines:
            out.add(("line", _hex(ln.get_color()), ln.get_linestyle()))
        for c in ax.collections:
            if len(c.get_offsets()):
                out.add(("marker", _hex(c.get_facecolor()[0]), _marker_of(c.get_paths()[0])))
    return out


def _keyed(key):
    return {(e["kind"], e["colour"], e["marker"] if e["kind"] == "marker" else e["linestyle"])
            for e in key["entries"]}


def _figure(mod, s, which, show_key=True):
    if which == "both":
        return mod.make_figure(s, show_key=show_key)
    return mod.make_panel(s, which, show_key=show_key)


def _assert_key_is_what_is_drawn(mod, fig, show_key):
    key = mod._lk.from_figure(fig)
    assert _keyed(key) == _drawn(fig), (_keyed(key), _drawn(fig))
    alone = mod._lk.key_figure(key).legends[0]
    labels = [t.get_text() for t in alone.get_texts()]
    assert labels == [e["label"] for e in key["entries"]]
    if show_key:                            # embedded = stand-alone
        emb = fig.legends[0]
        assert [t.get_text() for t in emb.get_texts()] == labels
        for a, b in zip(emb.legend_handles, alone.legend_handles):
            assert (a.get_marker(), a.get_linestyle(), _hex(a.get_color()), _hex(a.get_markerfacecolor())) == \
                   (b.get_marker(), b.get_linestyle(), _hex(b.get_color()), _hex(b.get_markerfacecolor()))
    else:
        assert not fig.legends
    return key


# =========================================================================== 1. V-web-1
def _offset_sets():
    rng = np.random.default_rng(1)          # the verifier's generator (verify-web/tri.py)
    for _ in range(200):
        m = np.round(rng.uniform(0.5, 3, 10), 2)
        yield list(np.round(m + 0.1, 2)), list(m)


@BOTH
def test_v1_no_point_is_outside_limits_of_zero_width(mod):
    for t, m in _offset_sets():
        s = mod.full_stats(t, m)
        assert mod._out_split(s)[2] == 0
        assert mod.key_entries(s) == ["within", "identity", "fit", "zero", "bias_loa"]


@BOTH
@WHICH
@pytest.mark.parametrize("show_key", [True, False], ids=["key", "nokey"])
def test_v1_the_key_lists_exactly_what_is_drawn_for_a_constant_offset(mod, which, show_key):
    fig = _figure(mod, mod.full_stats(OFF_T, OFF_M), which, show_key)
    key = _assert_key_is_what_is_drawn(mod, fig, show_key)
    assert not any(e["marker"] == "^" for e in key["entries"])
    text = mod._lk.text_starter(key)
    assert "outside" not in text
    if which != "scatter":
        assert "mean bias = both 95% limits of agreement" in text
        ax = fig.axes[-1]
        assert len(ax.lines) == 2                                     # zero + the one line
        assert [t.get_text() for t in ax.texts] == ["bias = limits  +0.100"]
    else:
        assert "bias" not in text


@BOTH
@WHICH
def test_v1_the_key_of_ordinary_data_is_still_what_is_drawn(mod, which):
    rng = np.random.default_rng(1)
    f = rng.uniform(0.5, 2.5, 30)
    t = f + rng.normal(0, .03, 30)
    t[3] += .25
    fig = _figure(mod, mod.full_stats(list(t), list(f)), which)
    key = _assert_key_is_what_is_drawn(mod, fig, True)
    assert any(e["marker"] == "^" for e in key["entries"])


@BOTH
@pytest.mark.parametrize("scale", [1.0, 1e-6, 1e6])
def test_v1_a_tiny_real_spread_keeps_its_limits_and_outside_points(mod, scale):
    m = np.linspace(1.0, 3.0, 20)
    noise = np.tile([1.0, -1.0], 10) * 1e-6          # SD of the differences ~1e-6 of the values
    noise[7] = 9e-6
    s = mod.full_stats(list((m + 0.1 + noise) * scale), list(m * scale))
    assert not s["constant_difference"] and s["sd"] > 0
    assert mod._out_split(s)[2] == 1
    assert mod.key_entries(s) == ["within", "outside", "identity", "fit", "zero", "bias", "loa"]
    assert len(mod.make_panel(s, "bland").axes[0].lines) == 4


@BOTH
@pytest.mark.parametrize("scale", [1e-6, 1.0, 1e6])
def test_v1_a_constant_offset_is_constant_at_any_scale(mod, scale):
    s = mod.full_stats([v * scale for v in OFF_T], [v * scale for v in OFF_M])
    assert s["constant_difference"] and s["sd"] == 0.0 and mod._out_split(s)[2] == 0
    assert "every difference was the same" in mod.report_sentence(s)


def test_v1_command_line_files(tmp_path, capsys):
    p = tmp_path / "off.csv"
    p.write_text("toolkit_mm,fiji_mm\n" + "".join("%r,%r\n" % r for r in zip(OFF_T, OFF_M)))
    ag.main([str(p), "--out", str(tmp_path / "out")])
    for name in ("agreement_diameters", "agreement_diameters_B_bland_altman",
                 "agreement_diameters_A_method_comparison"):
        text = (tmp_path / "out" / (name + "_legend_text.txt")).read_text()
        assert "outside" not in text and "within the limits of agreement" in text
    both = (tmp_path / "out" / "agreement_diameters_legend_text.txt").read_text()
    assert "mean bias = both 95% limits of agreement" in both and "95% limits of agreement (" not in both.split("mean bias = ")[0]
    assert "outside" not in (tmp_path / "out" / "agreement_diameters.svg").read_text()


def test_v1_web_app_figures_and_key_text():
    import pandas as pd
    s = B.compute(pd.DataFrame({"toolkit_mm": OFF_T, "fiji_mm": OFF_M}), "toolkit_mm", "fiji_mm")
    for which in ("both", "scatter", "bland"):
        text = B.key_text(B.make_fig(s, which))
        assert "outside" not in text
        assert ("mean bias = both" in text) == (which != "scatter")


@pytest.fixture
def tab(request, monkeypatch):
    pytest.importorskip("PySide6")
    qtbot = request.getfixturevalue("qtbot")
    from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox
    from app import ui as appui
    seen = []
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: seen.append(a[1:]) or QMessageBox.Ok))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    win = QMainWindow()
    t = appui.AgreementTab()
    win.setCentralWidget(t)
    qtbot.addWidget(win)
    t._test_window, t._messages = win, seen
    yield t
    win.close()


def _paste(t, tool, fiji):
    t.tool_in.setPlainText("\n".join(str(v) for v in tool))
    t.fiji_in.setPlainText("\n".join(str(v) for v in fiji))
    t._compute()


def test_v1_desktop_tab_key(tab, tmp_path):
    _paste(tab, OFF_T, OFF_M)
    for on in (True, False):
        tab.key_cb.setChecked(on)
        fig = tab.canvas.figure
        key = _assert_key_is_what_is_drawn(dag, fig, on)
        assert tab.key_text.toPlainText() == dag._lk.text_starter(key)
        assert "outside" not in tab.key_text.toPlainText()
        assert "mean bias = both" in tab.key_text.toPlainText()
    out = tab._save_key(str(tmp_path / "k.svg"))
    svg = open(out, encoding="utf-8").read()
    assert "outside" not in svg and "mean bias = both 95% limits of agreement" in svg
