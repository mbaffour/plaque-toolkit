"""L12 lane analyze3: the statistics engine draws without pyplot, the desktop ZIP needs no
attribute swapping, and one definition of the journal figure sizes.

Synthetic inputs with a fixed seed and the shipped example only."""
import contextlib
import functools
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import threading
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import matplotlib
import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "plaque_stats"), ROOT, HERE]

# the engine as the Shiny app and its tests import it (by file); the desktop tab accepts either
import plaque_stats as ps  # noqa: E402
if not hasattr(ps, "run"):                                  # the folder was imported first
    from plaque_stats import plaque_stats as ps  # noqa: E402

EXAMPLE = os.path.join(ROOT, "plaque_stats", "example_data_long.csv")


def _web_app():
    """plaque_stats/app_py.py by its path: the agreement app is called app_py.py too, and another test file
    of the same run may have put that folder first."""
    spec = importlib.util.spec_from_file_location("l12_analyze3_stats_app",
                                                  os.path.join(ROOT, "plaque_stats", "app_py.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _wide():
    """The shipped example as group / replicate / diameter_mm."""
    ex = pd.read_csv(EXAMPLE)
    return ex.rename(columns={"value": "diameter_mm"}).drop(columns="metric")


def _grouped():
    rng = np.random.default_rng(3)
    rows = []
    for g, m in (("P1", 1.0), ("P2", 1.5)):
        for sub, k in (("hostA", 0.0), ("hostB", 0.4)):
            for rep in ("1", "2", "3"):
                rows += [(g, sub, rep, round(float(v), 3)) for v in rng.normal(m + k, 0.1, 12)]
    return pd.DataFrame(rows, columns=["group", "subgroup", "replicate", "diameter_mm"])


def _run(df, out, **extra):
    args = dict(data=df.copy(), value="diameter_mm", out=str(out), dpi=80, formats=["png", "svg"])
    args.update(extra)
    with contextlib.redirect_stdout(io.StringIO()):
        return ps.run(args)


def _no_pyplot(monkeypatch):
    import matplotlib.pyplot as plt

    def used(*a, **k):
        raise AssertionError("the engine used pyplot")
    for name in ("figure", "subplots", "close", "gcf", "gca"):
        monkeypatch.setattr(plt, name, used)
    return plt


# --------------------------------------------------------------------------- 1: no pyplot
@pytest.mark.parametrize("grouped", [False, True])
def test_the_engine_draws_without_pyplot(monkeypatch, tmp_path, grouped):
    plt = _no_pyplot(monkeypatch)
    before = plt.get_fignums()
    extra = dict(subgroup="subgroup", control="hostA") if grouped else {}
    _run(_grouped() if grouped else _wide(), tmp_path, **extra)
    assert plt.get_fignums() == before
    stem = "grouped_diameter_mm" if grouped else "violin_diameter_mm"
    names = os.listdir(tmp_path)
    assert {stem + ".png", stem + ".svg", stem + "_legend_key.png"} <= set(names)
    if not grouped:                                                     # the two table images too
        assert {"stats_table_diameter_mm.png", "pairwise_table_diameter_mm.png"} <= set(names)


def test_a_figure_drawn_off_the_main_thread_is_the_same(monkeypatch, tmp_path):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    monkeypatch.setitem(matplotlib.rcParams, "svg.hashsalt", "x")
    df = _wide()
    order = list(dict.fromkeys(df["group"]))
    _, posthoc, _, _ = ps.run_stats(df.rename(columns={"diameter_mm": "value"}), order, "auto", "auto")
    tidy = df.rename(columns={"diameter_mm": "value"})

    def png():
        fig = ps.plot_violin(tidy, order, dict(ps.DEFAULTS), "diameter_mm", posthoc)
        assert type(fig.canvas).__name__ == "FigureCanvasAgg" and fig.canvas.manager is None
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=80)
        return buf.getvalue()
    alone = png()
    made = []
    threads = [threading.Thread(target=lambda: made.append(png())) for _ in range(2)]
    # one after the other: rc_context is process-wide, so drawing at the same moment is not claimed
    for t in threads:
        t.start()
        t.join()
    assert made == [alone, alone]


# --------------------------------------------------------------------------- 2: no swapping
def test_importing_and_running_the_engine_never_imports_pyplot(tmp_path):
    code = ("import sys; sys.path.insert(0, %r); import plaque_stats as ps; "
            "ps.run(dict(data=%r, value='diameter_mm', group='group', out=%r, dpi=60, formats=['png','pdf','svg'])); "
            "print('pyplot' if 'matplotlib.pyplot' in sys.modules else 'no pyplot')"
            % (os.path.join(ROOT, "plaque_stats"), EXAMPLE, str(tmp_path)))
    out = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip().splitlines()[-1] == "no pyplot"


@pytest.mark.parametrize("grouped", [False, True])
def test_run_takes_computed_statistics_a_figure_and_a_save_rule(monkeypatch, tmp_path, grouped):
    df = (_grouped() if grouped else _wide()).rename(columns={"diameter_mm": "value"})
    name = "grouped_stats" if grouped else "run_stats"
    real, calls = getattr(ps, name), []
    monkeypatch.setattr(ps, name, functools.wraps(real)(lambda *a, **k: (calls.append(1), real(*a, **k))[1]))
    order = list(dict.fromkeys(df["group"]))
    if grouped:
        computed = ps.Computed(ps.grouped_stats, df, order, ["hostA", "hostB"], "hostA", "auto",
                               unit="auto", return_info=True)
        args = dict(value="value", subgroup="subgroup", control="hostA")
    else:
        computed = ps.Computed(ps.run_stats, df, order, "auto", "auto")
        args = dict(value="value")
    calls.clear()
    drawn, saved = [], []

    def draw():
        fig, ax = ps._new_figure((2.0, 2.0))
        drawn.append(fig)
        return fig

    def save(fig, base, a):
        saved.append(fig)
        fig.savefig(base + ".png", dpi=a["dpi"])

    def go(out, **kw):
        with contextlib.redirect_stdout(io.StringIO()):
            return ps.run(dict(args, data=df.copy(), out=str(out), dpi=50, formats=["png"],
                               legend_key=False), **kw)
    res = go(tmp_path / "a", computed=computed, draw=draw, save_figure=save)
    assert calls == [] and saved == drawn and len(drawn) == 1
    assert res["figure_size_in_final"] == [2.0, 2.0]                     # the hook's file was read
    go(tmp_path / "b", computed=computed)
    assert calls == []
    # the same tables as computed afresh
    go(tmp_path / "c")
    assert calls == [1]
    for n in os.listdir(tmp_path / "c"):
        if n.endswith(".csv"):
            assert (tmp_path / "c" / n).read_bytes() == (tmp_path / "b" / n).read_bytes(), n
    # other data than the statistics were made for: they are computed again, not reused
    df.loc[0, "value"] += 0.5
    go(tmp_path / "d", computed=computed)
    assert calls == [1, 1]
    with pytest.raises(TypeError):
        ps.run(dict(args, data=df, out=str(tmp_path / "e")), computed)   # keyword only


def test_the_desktop_zip_swaps_no_engine_attribute():
    from app import study_jobs
    for gone in ("off_pyplot", "replaced", "_ThreadPlt", "Computed"):
        assert not hasattr(study_jobs, gone), gone
    src = open(os.path.join(ROOT, "app", "study_tab.py"), encoding="utf-8").read()
    assert "setattr(ps" not in src and "study_jobs.replaced" not in src


# --------------------------------------------------------------------------- 3: one preset table
def _svg_size_and_smallest(data):
    """(width mm, height mm, smallest text pt) of an SVG with editable text."""
    svg = data.decode("utf-8")
    sizes = [float(x) for x in re.findall(r'font(?:-size)?:[^;"]*?([\d.]+)px', svg)]
    assert len(sizes) == svg.count("<text") > 3
    w, h = re.search(r'<svg[^>]*?width="([\d.]+)pt" height="([\d.]+)pt"', svg).groups()
    return float(w) / 72 * 25.4, float(h) / 72 * 25.4, min(sizes)


@pytest.fixture
def tab(qtbot, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    import app.ui as appui
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    win = appui.MainWindow()
    qtbot.addWidget(win)
    t = win.study_tab
    t._load_frame(pd.read_csv(EXAMPLE))
    t.analyse_btn.click()
    assert t.err.text() == ""
    return t


def _save_as(monkeypatch, path):
    from PySide6.QtWidgets import QFileDialog
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(path), "")))


@pytest.mark.parametrize("preset", ["single", "double"])
def test_a_preset_gives_the_same_size_and_text_in_the_desktop_web_and_run(tab, monkeypatch, tmp_path,
                                                                          preset):
    web = _web_app()
    import test_l12_stats2 as web_case
    tab.size_sel.setCurrentIndex(tab.size_sel.findData(preset))
    p = ps.SIZE_PRESETS[preset]
    opts = tab._opts("diam")
    assert (opts["width"], opts["height"], opts["size_scale"]) == (p["width"], p["height"], p["size_scale"])
    _save_as(monkeypatch, tmp_path / "desk.svg")
    tab.savefig_btn.click()
    desk = _svg_size_and_smallest((tmp_path / "desk.svg").read_bytes())
    said = re.search(r"will be (\d+) × (\d+) mm", tab.size_lbl.text()).groups()
    assert [int(x) for x in said] == pytest.approx(desk[:2], abs=1) and p["label"] in tab.size_lbl.text()
    df = web.read_upload(EXAMPLE)[0]
    a = web.compute(df, web_case._sel(df, size_preset=preset))
    webbed = _svg_size_and_smallest(web.fig_bytes(web.make_figure(a), "svg"))
    with contextlib.redirect_stdout(io.StringIO()):
        ps.run(dict({k: p[k] for k in ("width", "height", "size_scale")}, data=_wide(), value="diameter_mm",
                    out=str(tmp_path / "cli"), formats=["svg"], dpi=80))
    cli = _svg_size_and_smallest((tmp_path / "cli" / "violin_diameter_mm.svg").read_bytes())
    print(preset, "desktop/web/run (mm, mm, smallest pt):", desk, webbed, cli)
    assert webbed == pytest.approx(desk, abs=0.01), (desk, webbed)     # the same file, in effect
    assert cli == pytest.approx(desk, abs=0.2), (desk, cli)
    assert desk[0] <= p["column_mm"] + 0.2 and desk[2] >= 6.0
    # the ZIP holds the same figure, and says which size it is
    _save_as(monkeypatch, tmp_path / "all.zip")
    tab.zip_btn.click()
    z = zipfile.ZipFile(tmp_path / "all.zip")
    assert _svg_size_and_smallest(z.read("violin_diameter_mm.svg")) == pytest.approx(desk, abs=0.01)
    cfg = json.loads(z.read("run_config_diameter_mm.json"))
    assert cfg["size_scale"] == p["size_scale"]
    assert [x * 25.4 for x in cfg["figure_size_in"]] == pytest.approx(desk[:2], abs=0.3)
    # the key is in the figure's font at the figure's sizes
    _save_as(monkeypatch, tmp_path / "key.svg")
    tab._save_key()
    key_svg = (tmp_path / "key.svg").read_text()
    from plaque_stats import legend_key
    key = legend_key.from_figure(tab._build_fig(tab._opts("diam")))
    assert 6.0 <= key["fontsize"] < 9.0 and "DejaVu Sans" in key_svg
    assert min(float(x) for x in re.findall(r'font(?:-size)?:[^;"]*?([\d.]+)px', key_svg)) >= 6.0


def test_custom_gives_the_users_own_size_back(tab):
    tab.width_in.setValue(6.5)
    tab.height_in.setValue(4.2)
    tab.point_size.setValue(11)
    before = tab._opts("diam")
    for name in ("single", "double"):
        tab.size_sel.setCurrentIndex(tab.size_sel.findData(name))
        assert tab._opts("diam")["width"] == ps.SIZE_PRESETS[name]["width"]
        assert tab._opts("diam")["point_size"] == 11                  # scaled by the preset, as on the web
    tab.size_sel.setCurrentIndex(0)
    assert (tab.width_in.value(), tab.height_in.value(), tab.point_size.value()) == (6.5, 4.2, 11)
    assert tab._opts("diam") == before and "size_scale" not in before
    assert not hasattr(type(tab), "SIZE_PRESETS")                     # no numbers of its own


# --------------------------------------------------------------------------- 4: one sentence
@pytest.mark.parametrize("key,column,unit,name", [("diam", "diameter_mm", "mm", "Diameter"),
                                                  ("area", "area_mm2", "mm²", "Area")])
@pytest.mark.parametrize("grouped", [False, True])
def test_the_screen_sentence_is_the_zip_reports(tab, monkeypatch, tmp_path, grouped, key, column, unit, name):
    df = _grouped() if grouped else _wide()
    df["area_mm2"] = (3.14159 * df["diameter_mm"] ** 2 / 4).round(4)
    tab._load_frame(df)
    tab.metric_sel.setCurrentIndex(tab.metric_sel.findData(key))
    tab.analyse_btn.click()
    assert tab.err.text() == ""
    screen = tab.report.toPlainText()
    _save_as(monkeypatch, tmp_path / "all.zip")
    tab.zip_btn.click()
    z = zipfile.ZipFile(tmp_path / "all.zip")
    stem = "grouped_report_" if grouped else "report_"
    md = z.read(stem + column + ".md").decode()
    paste = re.search(r"## Paste-ready sentence\n+> (.*)", md).group(1).strip()
    assert paste in screen.splitlines(), (paste, screen)
    assert re.search(r"\d %s(?![²\w])" % unit, paste) and name.lower() in paste.lower() and "(%s)" % unit not in paste


# --------------------------------------------------------------------------- 5: "ref." (pin)
@pytest.mark.parametrize("preset", ["single", "double"])
def test_the_ref_label_never_falls_under_6_pt_in_a_preset_figure(preset):
    rng = np.random.default_rng(1)
    order = ["strain %02d" % i for i in range(12)]
    df = pd.DataFrame([(g, "p%d" % p, float(rng.normal(1 + 0.3 * i, 0.05)))
                       for i, g in enumerate(order) for p in range(3) for _ in range(6)],
                      columns=["group", "replicate", "value"])
    _, posthoc, _, _ = ps.run_stats(df, order, "auto", "auto")
    opts = dict(ps.DEFAULTS, **{k: ps.SIZE_PRESETS[preset][k] for k in ("width", "height", "size_scale")})
    fig = ps.plot_violin(df, order, opts, "diameter_mm", posthoc)
    refs = [t.get_fontsize() for t in fig.axes[0].texts if t.get_text() == "ref."]
    assert len(refs) == 1 and refs[0] >= 6.0


# --------------------------------------------------------------------------- 6: single-column limits
def _many(samples, subs=()):
    rng = np.random.default_rng(5)
    rows = []
    for i in range(samples):
        for sub in subs or (None,):
            for rep in ("1", "2", "3"):
                for v in rng.normal(1 + 0.1 * i, 0.1, 6):
                    r = {"group": "S%02d" % i, "replicate": rep, "diameter_mm": round(float(v), 3)}
                    if sub:
                        r["subgroup"] = sub
                    rows.append(r)
    return pd.DataFrame(rows)


@pytest.mark.parametrize("samples,subs,hint", [
    (12, (), "12 samples do not fit a single column: use the double column."),
    (11, (), ""),
    (6, ("hostA", "hostB"), "12 violins do not fit a single column: use the double column."),
    (3, ("hostA", "hostB"), "In a single column the value labels crowd the neighbouring violin: use "
                            "the double column, or untick 'center value'."),
    (2, ("hostA", "hostB"), "")])
def test_the_tab_says_when_a_single_column_is_too_narrow(tab, samples, subs, hint):
    tab._load_frame(_many(samples, subs))
    tab.analyse_btn.click()
    assert tab.err.text() == ""
    for preset, want in ((None, ""), ("single", hint), ("double", "")):
        tab.size_sel.setCurrentIndex(tab.size_sel.findData(preset) if preset else 0)
        tab._redraw()
        lines = tab.size_lbl.text().split("\n")
        assert lines[0].startswith("Saved figures will be")
        assert lines[1:] == ([want] if want else []), (preset, lines)


def test_the_preset_names_are_the_engines_and_the_zip_job_reads_no_widget_for_them(tab, monkeypatch, tmp_path):
    names = {tab.size_sel.itemData(i): tab.size_sel.itemText(i) for i in range(1, tab.size_sel.count())}
    assert names == {k: v["label"] for k, v in ps.SIZE_PRESETS.items()}
    tab.size_sel.setCurrentIndex(tab.size_sel.findData("single"))
    threads = []
    real = tab.size_sel.currentData
    monkeypatch.setattr(tab.size_sel, "currentData", lambda *a: (
        threads.append(threading.current_thread() is threading.main_thread()), real(*a))[1])
    _save_as(monkeypatch, tmp_path / "all.zip")
    tab.zip_btn.click()
    assert tab.err.text() == "" and threads and all(threads)
    note = json.loads(zipfile.ZipFile(tmp_path / "all.zip").read("run_config_diameter_mm.json"))
    assert "mm (" in note["figure_size_note"] and "Single column (85 mm)" in note["figure_size_note"]


def test_building_the_window_does_not_load_the_engine():
    code = ("import os, sys; os.environ['QT_QPA_PLATFORM']='offscreen'; sys.path.insert(0, %r); "
            "from PySide6.QtWidgets import QApplication; a = QApplication([]); import app.ui as u; "
            "w = u.MainWindow(); print('plaque_stats.plaque_stats' in sys.modules, 'scipy.stats' in sys.modules)" % ROOT)
    out = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip().splitlines()[-1] == "False False"
