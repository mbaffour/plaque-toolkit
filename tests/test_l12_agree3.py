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
import importlib.util                      # noqa: E402
# The agreement web app under a name of its own: both web apps are files called app_py.py, and a
# plain `import app_py` here left THIS one in sys.modules for the statistics tests collected later
# (the whole suite then failed to collect; each file passed alone).
_spec = importlib.util.spec_from_file_location("agreement_app_py", os.path.join(AG_DIR, "app_py.py"))
B = importlib.util.module_from_spec(_spec)
sys.modules["agreement_app_py"] = B
_spec.loader.exec_module(B)                # the web app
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


# =========================================================================== 2. V-web-2
REV6 = ([6, 5, 4, 3, 2, 1], [1, 2, 3, 4, 5, 6])                                    # means exactly equal
REV01 = ([0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1], [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7])  # equal but for noise
OUTSIDE = "ANOVA-based values can fall outside -1 to 1"
SAME_MEAN = "no interval could be estimated: every plaque has the same mean of the two methods"


@BOTH
@pytest.mark.parametrize("data,icc", [(REV6, "-1.500"), (REV01, "-1.400")], ids=["1..6", "0.1..0.7"])
@pytest.mark.parametrize("scale", [1.0, 1e-6, 1e6])
def test_v2_reversed_data_exact_or_noisy_is_handled_alike(mod, data, icc, scale):
    s = mod.full_stats([v * scale for v in data[0]], [v * scale for v in data[1]])
    assert math.isnan(s["icc_lo"]) and math.isnan(s["icc_hi"])
    assert math.isnan(s["ba_slope"]) and math.isnan(s["ba_slope_p"])
    sent = mod.report_sentence(s)
    assert "ICC(A,1) = %s (%s, so the F interval is undefined; %s), and Lin's" % (icc, SAME_MEAN, OUTSIDE) in sent
    assert sent.count(OUTSIDE) == 1
    assert "95% CI " not in sent.split("Bland-Altman")[0] and "graded on the interval" not in sent
    assert "A proportional bias could not be tested: every plaque has the same mean of the two methods." in sent
    for wrong in ("Bland-Altman slope", "narrow range", "no evidence of a proportional bias", "nan"):
        assert wrong not in sent


def test_v2_web_and_command_line_say_the_same(tmp_path, capsys):
    s = ag.full_stats(*REV01)
    cell = B.icc_cell(s)
    assert SAME_MEAN in cell and OUTSIDE in cell and "-1.400 to" not in cell and "n/a (" in cell
    rows = dict(B.report_rows(s, "mm"))
    assert rows["proportional bias (difference ~ mean)"] == "slope n/a, p not testable"
    p = tmp_path / "rev.csv"
    p.write_text("toolkit_mm,fiji_mm\n" + "".join("%r,%r\n" % r for r in zip(*REV01)))
    ag.main([str(p), "--out", str(tmp_path / "out"), "--formats", "png"])
    md = (tmp_path / "out" / "agreement_report_diameters.md").read_text(encoding="utf-8")
    assert "| ICC(A,1) | -1.400 (%s" % SAME_MEAN in md and "CI undefined" not in md
    assert SAME_MEAN in capsys.readouterr().out


@BOTH
def test_v2_a_constant_offset_says_why_there_is_no_interval(mod):
    s = mod.full_stats(OFF_T, OFF_M)
    assert math.isnan(s["icc_lo"])
    sent = mod.report_sentence(s)
    assert "(no interval could be estimated: the methods differ by a constant only" in sent
    assert OUTSIDE not in sent and "could not be tested" not in sent


@BOTH
def test_v2_float_noise_is_identical_or_constant_columns(mod):
    a = [0.1 + 0.2, 0.7, 1.1]
    with pytest.raises(ValueError, match="identical"):
        mod.full_stats(a, [0.3, 0.7, 1.1])
    with pytest.raises(ValueError, match="Every tool value is the same"):
        mod.full_stats([0.3, 0.1 + 0.2, 0.3], [1.0, 2.0, 3.0])


@BOTH
def test_v2_a_tiny_real_spread_of_the_means_is_still_tested(mod):
    f = np.linspace(0.1, 0.7, 7)
    t = 0.8 - f + np.linspace(0, 1e-5, 7)            # the means differ, by very little
    s = mod.full_stats(list(t), list(f))
    assert math.isfinite(s["ba_slope"]) and math.isfinite(s["icc_lo"])
    assert "Bland-Altman slope" in mod.report_sentence(s)


# =========================================================================== 3. V-web-3, V-web-8
MISSING = ["NA", "N/A", "NaN", "na", "n/a", "null", "NULL", "-", ""]
GOOD_T = [1.1, 1.5, 2.2, 2.6, 3.0]
GOOD_F = [1.0, 1.6, 2.0, 2.4, 3.3]


def _write(tmp_path, rows, header="toolkit_mm,fiji_mm", name="m.csv"):
    p = tmp_path / name
    p.write_text(header + "\n" + "".join(r + "\n" for r in rows))
    return str(p)


def _rows(bad):
    rows = ["%s,%s" % p for p in zip(GOOD_T, GOOD_F)]
    return ["%s,1.2" % bad] + rows + ["1.3,%s" % bad]       # first and last line too


@pytest.mark.parametrize("bad", MISSING)
def test_v3_a_missing_value_text_is_dropped_and_counted_in_files(tmp_path, capsys, bad):
    p = _write(tmp_path, _rows(bad))
    df, _note = B.read_paired(p)
    t, m, n_rows, n_drop = ag.pair_values(df, "toolkit_mm", "fiji_mm")
    assert (t, m, n_rows, n_drop) == (GOOD_T, GOOD_F, 7, 2)
    ag.main([p, "--out", str(tmp_path / "out"), "--formats", "png"])
    assert "2 of 7 rows dropped: a value missing or not a number." in capsys.readouterr().out
    s = B.compute(df, "toolkit_mm", "fiji_mm")
    assert (s["n"], s["_dropped"]) == (5, 2)


def test_v3_decimal_commas_with_missing_texts(tmp_path):
    p = _write(tmp_path, ["1,1;1,0", "NA;1,2", "1,5;1,6", "2,2;-", "2,6;2,4", "-1,0;2,0"],
               header="toolkit_mm;fiji_mm")
    df, _ = ag.read_paired(p)
    assert ag.pair_values(df, "toolkit_mm", "fiji_mm")[0] == [1.1, 1.5, 2.6, -1.0]   # -1,0 is a number


@pytest.mark.parametrize("cells", [["1.1", "abc", "2.2", "2.6", "3.0"],          # mostly numbers
                                   ["1.1", "abc", "high", "low", "none"]],        # mostly text
                         ids=["one-word", "mostly-text"])
def test_v3_a_column_with_words_is_refused_naming_the_first_line(tmp_path, cells):
    p = tmp_path / "w.csv"
    p.write_text("# a comment\ntoolkit_mm,fiji_mm\n\n" + "".join("%s,%s\n" % r for r in zip(cells, GOOD_F)))
    named = 'line 5 ("abc") is not a number'
    df, note = ag.read_paired(str(p))
    with pytest.raises(ag.ColumnError) as e:
        ag.pair_values(df, "toolkit_mm", "fiji_mm")
    assert "'toolkit_mm' is not a numeric column" in str(e.value) and named in str(e.value)
    for extra in ([], ["--tool", "toolkit_mm", "--manual", "fiji_mm"]):
        with pytest.raises(SystemExit) as x:
            ag.main([str(p), "--out", str(tmp_path / "out")] + extra)
        said = str(x.value.code)
        if not extra:
            assert named in said
    assert (named in note) == (cells[2] == "2.2")           # the web app's file line
    assert named in ag.not_numbers_text(df, every=True)


def test_v3_the_command_line_names_the_line_for_a_named_column(tmp_path, capsys):
    p = _write(tmp_path, ["1.1,1.0", "abc,1.6", "2.2,2.0", "2.6,2.4"])
    with pytest.raises(SystemExit):
        ag.main([p, "--tool", "toolkit_mm", "--manual", "fiji_mm", "--out", str(tmp_path / "o")])
    assert 'line 3 ("abc") is not a number' in capsys.readouterr().err


@pytest.mark.parametrize("text", ["toolkit_mm,fiji_mm\n", "# c\ntoolkit_mm,fiji_mm\n\n"])
def test_v8_a_header_only_file_says_no_data_rows(tmp_path, text):
    p = tmp_path / "h.csv"
    p.write_text(text)
    with pytest.raises(SystemExit, match="h.csv has a header line but no data rows"):
        ag.main([str(p), "--out", str(tmp_path / "out")])
    with pytest.raises(ValueError, match="no data rows"):
        B.read_paired(str(p), "h.csv")
    with pytest.raises(ValueError, match="no data rows"):
        B.read_pasted("tool\treference\n")


@pytest.mark.parametrize("bad", ["NA", "n/a", "-", "null", "NaN"])
def test_v3_web_paste_box(bad):
    text = "\n".join(["%s\t1.2" % bad] + ["%s\t%s" % p for p in zip(GOOD_T, GOOD_F)] + ["%s\t%s" % (bad, bad)])
    df, note = B.read_pasted(text)
    s = B.compute(df, "tool", "reference")
    assert (s["tool"], s["fiji"], s["_dropped"], s["_rows"]) == (GOOD_T, GOOD_F, 2, 7)
    assert "No header line" in note
    spaced = "\n".join(["1.3 %s" % bad] + ["%s %s" % p for p in zip(GOOD_T, GOOD_F)])
    assert B.compute(B.read_pasted(spaced)[0], "tool", "reference")["n"] == 5


@pytest.mark.parametrize("bad", ["NA", "N/A", "NaN", "na", "null", "-"])
def test_v3_desktop_parser_keeps_the_position(bad):
    vals, notes = dag.parse_values("\n".join([bad, "1.1", "1.5", bad, "2.2", bad]))
    assert vals == [None, 1.1, 1.5, None, 2.2, None]
    assert any("read as missing" in n for n in notes) and not any("header" in n for n in notes)
    assert dag.parse_values("Area\n%s\n1.5" % bad)[0] == [None, 1.5]
    assert dag.parse_values("7\t%s\n8\t1.5\n9\t2.0" % bad)[0] == [None, 1.5, 2.0]
    assert dag.parse_values("1.1 %s 2.0" % bad)[0] == [1.1, None, 2.0]
    assert dag.parse_values("Area\n-1.5\n2")[0] == [-1.5, 2.0]


def test_v3_desktop_tab_drops_and_counts(tab):
    _paste(tab, ["NA"] + GOOD_T + [1.3], [1.2] + GOOD_F + ["-"])
    s = tab._last[0]
    assert (s["tool"], s["fiji"], tab._dropped) == (GOOD_T, GOOD_F, 2)
    assert "2 pairs dropped: a value missing" in tab.report.toPlainText()
    _paste(tab, ["1.1", "abc", "2.2"], GOOD_F[:3])
    assert 'Line 2 ("abc") is not a number' in tab.err.text()


# =========================================================================== 4. V-security-2
def _serve(tmp_path, app=os.path.join(AG_DIR, "app_py.py")):
    """The web app on one of this lane's ports; (port, stop)."""
    import socket
    import subprocess
    import time
    import urllib.request
    for port in range(9420, 9440):
        with socket.socket() as so:
            if so.connect_ex(("127.0.0.1", port)):
                break
    else:
        pytest.skip("no free port in 9420-9439")
    log = open(str(tmp_path / "server.log"), "w")
    proc = subprocess.Popen([sys.executable, "-B", "-m", "shiny", "run", "--port", str(port),
                             app], stdout=log, stderr=log, cwd=str(tmp_path))

    def stop():
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=20)
        log.close()
    for _ in range(300):
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=2).read()
            return port, stop
        except Exception:                                     # noqa: BLE001
            time.sleep(0.2)
    stop()
    raise RuntimeError("the server did not start")


def _status(port, path):
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def test_sec2_only_the_guide_is_served(tmp_path):
    import shutil
    copy = tmp_path / "agreement"                  # a copy of the app, so results/ is a test file
    (copy / "results").mkdir(parents=True)
    for name in ("app_py.py", "agreement.py", "GUIDE.html", "example_output.png", "example_agreement.csv",
                 "README.md"):
        shutil.copy(os.path.join(AG_DIR, name), str(copy / name))
    shutil.copy(os.path.join(ROOT, "plaque_stats", "legend_key.py"), str(tmp_path / "legend_key.py"))
    (copy / "results" / "probe.csv").write_text("private\n")
    port, stop = _serve(tmp_path, str(copy / "app_py.py"))
    try:
        status, body = _status(port, "/guide/GUIDE.html")
        assert status == 200 and b'src="data:image/png;base64,' in body
        assert b'src="example_output.png"' not in body          # the picture travels inside it
        for path in ("/guide/app_py.py", "/guide/agreement.py", "/guide/results/probe.csv",
                     "/guide/example_agreement.csv", "/guide/README.md", "/guide/"):
            assert _status(port, path)[0] == 404, path
    finally:
        stop()
    assert B._guide_static() != AG_DIR and os.listdir(B._guide_static()) == ["GUIDE.html"]


# =========================================================================== 5. the layout
@pytest.mark.parametrize("width", [1280, 390])
def test_layout_the_sentence_and_downloads_sit_above_the_figure(tmp_path, width):
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    port, stop = _serve(tmp_path)
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome", headless=True)
            except Exception as e:                            # noqa: BLE001
                pytest.skip("no Chrome: %s" % e)
            page = browser.new_page(viewport={"width": width, "height": 900})
            page.goto("http://127.0.0.1:%d/" % port)
            page.wait_for_function("() => window.Shiny && Shiny.shinyapp && Shiny.shinyapp.isConnected()")
            page.click("#load_example")
            page.wait_for_selector("#fig img", timeout=60000)
            page.wait_for_function("() => document.getElementById('fig_sentence').innerText.length > 100"
                                   " && (document.getElementById('dl_zip').getAttribute('href') || '').length > 1",
                                   timeout=60000)
            page.wait_for_timeout(1500)

            def top(sel):
                return page.locator(sel).bounding_box()["y"]
            figure = top("#fig img")
            for sel in ("#fig_sentence", "#dl_zip", "#dl_png", "#dl_svg", "#dl_pdf", "#dl_key_both"):
                box = page.locator(sel).bounding_box()
                assert box["y"] + box["height"] <= figure, (sel, box["y"], figure)
            assert page.evaluate("document.documentElement.scrollWidth") <= width
            href = page.get_attribute("#dl_zip", "href")
            body = page.request.get("http://127.0.0.1:%d/%s" % (port, href.lstrip("/")), timeout=120000).body()
            assert body[:2] == b"PK"
            assert "measured with Plaque Toolkit" in page.inner_text("#fig_sentence")
            browser.close()
    finally:
        stop()


# =========================================================================== 6. V-web-7
def test_v7_the_example_picture_and_guide_are_the_validation_data_as_drawn_now(tmp_path):
    cv2 = pytest.importorskip("cv2")
    df, _ = ag.read_paired(os.path.join(ROOT, "validation", "paired_toolkit_vs_fiji.csv"))
    t, m, _n, _d = ag.pair_values(df, "diam_tool_mm", "diam_fiji_mm")
    s = ag.full_stats(t, m)
    fresh = str(tmp_path / "f.png")
    ag.save_figure(ag.make_figure(s), fresh)
    small = [cv2.resize(cv2.imread(p), (480, 250), interpolation=cv2.INTER_AREA).astype(float)
             for p in (fresh, os.path.join(AG_DIR, "example_output.png"))]
    # 0.0 with the matplotlib the picture was drawn with, 5.0 with matplotlib 3.11.2 on CI
    # (text a little wider); the picture this test was written against (stale) is at 14.7
    assert np.abs(small[0] - small[1]).mean() < 8.0
    guide = open(os.path.join(AG_DIR, "GUIDE.html"), encoding="utf-8").read()
    assert "<tr><td>%d</td>" % s["n"] in guide
    for value in (s["r"], s["icc"], s["ccc"], s["slope"]):
        assert "%.3f" % value in guide
    assert "−%.3f to +%.3f mm" % (-s["loa_lo"], s["loa_hi"]) in guide


# =========================================================================== items 1 + 3 in a browser
def test_web_paste_box_offset_key_missing_values_and_a_word(tmp_path):
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    port, stop = _serve(tmp_path)
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome", headless=True)
            except Exception as e:                            # noqa: BLE001
                pytest.skip("no Chrome: %s" % e)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto("http://127.0.0.1:%d/" % port)
            page.wait_for_function("() => window.Shiny && Shiny.shinyapp && Shiny.shinyapp.isConnected()")

            def paste(rows, expect):
                page.fill("#paste", "tool\treference\n" + "".join("%s\t%s\n" % r for r in rows))
                page.wait_for_timeout(800)
                page.click("#load_paste")
                page.wait_for_function("(s) => document.body.innerText.includes(s)", arg=expect, timeout=60000)

            paste(list(zip(OFF_T, OFF_M)), "10 pairs used")
            page.wait_for_function("() => (document.getElementById('key_text_both') || {}).innerText"
                                   ".includes('mean bias = both')", timeout=60000)
            assert "outside" not in page.inner_text("#key_text_both")
            paste([("NA", 1.2)] + list(zip(GOOD_T, GOOD_F)) + [(1.3, "-")], "2 of 7 rows dropped")
            paste([(1.1, 1.0), ("abc", 1.6), (2.2, 2.0), (2.6, 2.4)], 'line 3 ("abc") is not a number')
            browser.close()
    finally:
        stop()
