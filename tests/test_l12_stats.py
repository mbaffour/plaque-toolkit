"""L12 (2026-12 loop), lane "stats": the statistics engine, its web app and the R app.
"""
import contextlib
import csv
import importlib.util
import io
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import zipfile

import pandas as pd
import pytest
from scipy import stats as st

import matplotlib
import numpy as np
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "plaque_stats")
sys.path.insert(0, APP)

import plaque_stats as ps  # noqa: E402


# --------------------------------------------------------------------------- SCI-S2: power
# Recorded on SciPy 1.13 BEFORE the change (nct route): no value may move by more than 1e-9.
POWER_BEFORE = [
    (2, 0.0, 0.050000000001147876), (2, 0.05, 0.050115774196017024), (2, 0.3, 0.05415899453520438),
    (2, 0.8, 0.07918238751960711), (2, 1.5, 0.14869157915336434), (2, 3.0, 0.3874001285327233),
    (2, 5.0, 0.7191805363994934), (2, 10.0, 0.9927466604928827), (2, 20.0, 0.9999999967716455),
    (2, 50.0, 1.0), (2, 200.0, 1.0), (2, 10000.0, 1.0),
    (3, 0.0, 0.04999999999999977), (3, 0.05, 0.05026636327492452), (3, 0.3, 0.059618366790866344),
    (3, 0.8, 0.11932928311866405), (3, 1.5, 0.29319470030559697), (3, 3.0, 0.782554387058116),
    (3, 5.0, 0.9927759136279907), (3, 10.0, 0.9999999998908728), (3, 20.0, 1.0),
    (3, 50.0, 1.0), (3, 200.0, 1.0), (3, 10000.0, 1.0),
    (4, 0.0, 0.050000000000000065), (4, 0.05, 0.05041549746564739), (4, 0.3, 0.06506051881611372),
    (4, 0.8, 0.16011344094763214), (4, 1.5, 0.4299975561800336), (4, 3.0, 0.9389357455090219),
    (4, 5.0, 0.9999172954012734), (4, 10.0, 1.0), (4, 20.0, 1.0),
    (4, 50.0, 1.0), (4, 200.0, 1.0), (4, 10000.0, 1.0),
    (6, 0.0, 0.05000000000180864), (6, 0.05, 0.05070858404340171), (6, 0.3, 0.07584215751460013),
    (6, 0.8, 0.2410184275028963), (6, 1.5, 0.6495814802369018), (6, 3.0, 0.9964460963737413),
    (6, 5.0, 0.9999999946522112), (6, 10.0, 1.0), (6, 20.0, 1.0),
    (6, 50.0, 1.0), (6, 200.0, 1.0), (6, 10000.0, 1.0),
    (8, 0.0, 0.0500000000000816), (8, 0.05, 0.05099860884299522), (8, 0.3, 0.08661214888811972),
    (8, 0.8, 0.3197992737593643), (8, 1.5, 0.7965450101338422), (8, 3.0, 0.9998363527430565),
    (8, 5.0, 0.9999999999997771), (8, 10.0, 1.0), (8, 20.0, 1.0),
    (8, 50.0, 1.0), (8, 200.0, 1.0), (8, 10000.0, 1.0),
    (12, 0.0, 0.0500000000000012), (12, 0.05, 0.05157561639062206), (12, 0.3, 0.10829259243893205),
    (12, 0.8, 0.46575928830210167), (12, 1.5, 0.9393885629852997), (12, 3.0, 0.9999997707333483),
    (12, 5.0, 1.0), (12, 10.0, 1.0), (12, 20.0, 1.0),
    (12, 50.0, 1.0), (12, 200.0, 1.0), (12, 10000.0, 1.0),
    (15, 0.0, 0.050000000000000114), (15, 0.05, 0.05200745296956445), (15, 0.3, 0.1246978431422212),
    (15, 0.8, 0.5617848517410409), (15, 1.5, 0.977431889912583), (15, 3.0, 0.9999999986908902),
    (15, 5.0, 1.0), (15, 10.0, 1.0), (15, 20.0, 1.0),
    (15, 50.0, 1.0), (15, 200.0, 1.0), (15, 10000.0, 1.0),
    (30, 0.0, 0.050000000000000044), (30, 0.05, 0.05416591904029569), (30, 0.3, 0.2078517717755501),
    (30, 0.8, 0.8614225160229566), (30, 1.5, 0.9999119865087325), (30, 3.0, 1.0),
    (30, 5.0, 1.0), (30, 10.0, 1.0), (30, 20.0, 1.0),
    (30, 50.0, 1.0), (30, 200.0, 1.0), (30, 10000.0, 1.0),
    (60, 0.0, 0.050000000003672884), (60, 0.05, 0.05849506454806455), (60, 0.3, 0.37080224565565734),
    (60, 0.8, 0.9914811397005735), (60, 1.5, 0.9999999996949787), (60, 3.0, 1.0),
    (60, 5.0, 1.0), (60, 10.0, 1.0), (60, 20.0, 1.0),
    (60, 50.0, 1.0), (60, 200.0, 1.0), (60, 10000.0, 1.0),
    (200, 0.0, 0.050000000000008545), (200, 0.05, 0.07895538929265353), (200, 0.3, 0.8491491166340878),
    (200, 0.8, 0.9999999991313159), (200, 1.5, 1.0), (200, 3.0, 1.0),
    (200, 5.0, 1.0), (200, 10.0, 1.0), (200, 20.0, 1.0),
    (200, 50.0, 1.0), (200, 200.0, 1.0), (200, 10000.0, 1.0),
    (6000, 0.0, 0.05000000000000003), (6000, 0.05, 0.7818434105536554), (6000, 0.3, 1.0),
    (6000, 0.8, 1.0), (6000, 1.5, 1.0), (6000, 3.0, 1.0),
    (6000, 5.0, 1.0), (6000, 10.0, 1.0), (6000, 20.0, 1.0),
    (6000, 50.0, 1.0), (6000, 200.0, 1.0), (6000, 10000.0, 1.0),
]
NEEDED_BEFORE = [
    (0.05, None), (0.1, None), (0.13, 930), (0.2, 394), (0.3, 176), (0.5, 64),
    (0.8, 26), (1, 17), (1.5, 9), (2, 6), (3, 4), (5, 3),
    (8, 2), (40, 2),
]
DETECT_BEFORE = [
    (2, 5.65348926613171), (3, 3.0708922663636935), (4, 2.380754213271196),
    (6, 1.7955409206039807), (8, 1.506634227876229), (12, 1.1968119137532263),
    (15, 1.0597995839073995), (30, 0.7356210695976689), (60, 0.5157065593864604),
    (200, 0.28083645028758264), (6000, 0.051153746042725),
]


def test_S2_power_values_do_not_move():
    bad = [(n, d, ps._power_two_sample(d, n), want) for n, d, want in POWER_BEFORE
           if not abs(ps._power_two_sample(d, n) - want) <= 1e-9]
    assert not bad, bad
    assert [(d, ps.plates_needed(d)) for d, _ in NEEDED_BEFORE] == NEEDED_BEFORE
    for n, want in DETECT_BEFORE:
        assert ps.detectable_effect(n) == pytest.approx(want, rel=1e-9), n


def test_S2_a_finite_but_wrong_nct_is_not_believed(monkeypatch):
    """A SciPy whose nct returns a finite wrong number used to pass the guard."""
    monkeypatch.setattr(st.nct, "sf", lambda *a, **k: 0.3)
    monkeypatch.setattr(st.nct, "cdf", lambda *a, **k: 0.0)
    for n, d, want in POWER_BEFORE:
        assert ps._power_two_sample(d, n) == pytest.approx(want, abs=1e-9), (n, d)


# --------------------------------------------------------------------------- SCI-S1: the name of the interval
@pytest.mark.parametrize("plates,approx", [(8, True), (10, True), (12, True), (19, True), (20, False), (30, False)])
def test_S1_median_bootstrap_is_approximate_below_20_plates(plates, approx):
    o = ps._plot_opts(dict(ps.DEFAULTS, center="median", error="ci95"))
    fs = ps.figure_sentence(o, True, [plates, plates + 3])
    what = ps._what_values("median", "ci95", True, "replicate", plates)
    assert ("approximate (too narrow with fewer than about 20 plates" in fs) is approx, fs
    assert ("95 % CI of the median (plates resampled" in fs) is not approx, fs
    assert ("approximate, too narrow with fewer than about 20 plates" in what) is approx, what


# --------------------------------------------------------------------------- SEC-S8: no exec of _version.py
def test_S8_a_planted_version_file_is_not_run(tmp_path):
    """The layout of a synced copy: <folder>/_version.py + plaque_size_tool.py, <folder>/plaque_stats/."""
    pkg = tmp_path / "plaque_stats"
    pkg.mkdir()
    for n in ("plaque_stats.py", "legend_key.py"):
        shutil.copy(os.path.join(APP, n), str(pkg / n))
    marker = tmp_path / "ran.txt"
    (tmp_path / "plaque_size_tool.py").write_text("")
    (tmp_path / "_version.py").write_text("open(%r, 'w').write('ran')\n__version__ = \"9.8.7\"\n" % str(marker))
    r = subprocess.run([sys.executable, "-B", "-c", "import plaque_stats as p; print(p._toolkit_version())"],
                       cwd=str(pkg), capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, PYTHONPATH=""))
    assert r.returncode == 0, r.stderr
    assert not marker.exists()
    assert r.stdout.strip() == "Plaque Toolkit 9.8.7"


def test_S8_version_in_the_toolkit_is_unchanged():
    with open(os.path.join(ROOT, "_version.py"), encoding="utf-8") as fh:
        want = fh.read().split('__version__ = "')[1].split('"')[0]
    assert ps._toolkit_version() == "Plaque Toolkit " + want


def _web_app():
    """plaque_stats/app_py.py under its own module name (the agreement app is also app_py.py)."""
    spec = importlib.util.spec_from_file_location("l12_stats_app", os.path.join(APP, "app_py.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- SEC-S2 / S16 / S4
EVIL = ["=1+1", "+SUM(A1)", "@SUM(1)", "-2+3"]


def _evil_frame():
    rows = [{"group": g, "replicate": "=p%d" % p, "value": -1.5 - 0.1 * p - 0.02 * k - i}
            for i, g in enumerate(EVIL) for p in range(3) for k in range(4)]
    return pd.DataFrame(rows)


def _formula_cells(text):
    bad = []
    for row in csv.reader(io.StringIO(text)):
        for cell in row:
            if cell[:1] in ("=", "+", "-", "@", "\t", "\r"):
                try:
                    float(cell)
                except ValueError:
                    bad.append(cell)
    return bad


@pytest.mark.parametrize("subgroup", [False, True])
def test_S2_csvs_written_by_the_engine_carry_no_formula(tmp_path, subgroup):
    df = _evil_frame()
    a = dict(ps.DEFAULTS, data=df, group="group", value="value", replicate="replicate",
             out=str(tmp_path), formats=["png"], _stamp="", dpi=40, legend_key=False)
    if subgroup:
        df["strain"] = ["=ctl", "@mut"] * (len(df) // 2)
        a.update(subgroup="strain", control="=ctl")
    with contextlib.redirect_stdout(io.StringIO()):
        res = ps.run(a)
    files = [f for f in os.listdir(str(tmp_path)) if f.endswith(".csv")]
    assert files
    seen = ""
    for f in files:
        with open(os.path.join(str(tmp_path), f), newline="", encoding="utf-8") as fh:
            text = fh.read()
        assert _formula_cells(text) == [], f
        seen += text
    assert "'=1+1" in seen and "'@SUM(1)" in seen
    assert not subgroup or "'@mut" in seen
    # numbers keep their sign, the figure and the sentence keep the names as typed
    assert ",-" in seen and "'-1.5" not in seen
    assert "=1+1" in res["paste_sentence"] and "'=1+1" not in res["paste_sentence"]


def test_S2_csv_safe_leaves_the_caller_and_numbers_alone():
    df = pd.DataFrame({"group": pd.Categorical(["=a", "b"]), "=name": ["-3.5", None], "v": [-1.0, 2.0]})
    out = ps.csv_safe(df)
    assert list(out["group"]) == ["'=a", "b"] and list(out.columns) == ["group", "'=name", "v"]
    assert list(out["'=name"]) == ["-3.5", None] and list(out["v"]) == [-1.0, 2.0]
    assert list(df["group"]) == ["=a", "b"] and "=name" in df.columns


def test_S2_web_downloads_and_zip(tmp_path):
    app_py = _web_app()
    text = ps.csv_text(app_py_frame())
    assert _formula_cells(text) == [] and "'=1+1" in text
    src = open(os.path.join(APP, "app_py.py"), encoding="utf-8").read()
    assert ".to_csv(" not in src                     # every CSV download goes through ps.csv_text


def app_py_frame():
    return pd.DataFrame({"group_a": ["=1+1"], "p": [0.5]})


def test_S16_zip_entry_name_has_no_path_parts():
    app_py = _web_app()
    assert app_py.input_entry_name("..\\..\\evil\\a b.csv") == "input_a b.csv"
    assert app_py.input_entry_name("/x/y/d.csv") == "input_d.csv"
    assert app_py.input_entry_name(None) == "input_data.csv"


def test_S4_a_large_upload_is_refused_in_plain_words(tmp_path):
    app_py = _web_app()
    big = tmp_path / "big.csv"
    with open(str(big), "w") as fh:
        fh.write("group,diameter_mm\n" + "T4,1.0\n" * (21 * 1024 * 1024 // 7))
    with pytest.raises(ps.StatsError) as e:
        app_py.read_upload(str(big), "big.csv")
    assert "big.csv is 21 MB" in e.value.message and "20 MB" in e.value.message
    small = tmp_path / "small.csv"
    small.write_text("group,diameter_mm\nT4,1.0\nT4,1.2\n")
    assert len(app_py.read_upload(str(small), "small.csv")[0]) == 2


# --------------------------------------------------------------------------- the R app
def r_eval(code):
    """Source app.R (cwd = plaque_stats/, nothing written there), run `code`, return the JSON it prints."""
    exe = shutil.which("Rscript")
    if not exe:
        pytest.skip("R not installed")
    pre = ('Sys.setenv(CFU_PAPER_STYLE = file.path(tempdir(), "no_paper_style.json")); '
           'suppressMessages(suppressWarnings(source("app.R", chdir = TRUE)))\n')
    r = subprocess.run([exe, "-e", "exprs <- parse(file('stdin')); for (x in exprs) eval(x, globalenv())"],
                       input=pre + code, cwd=APP, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_S2_r_csv_downloads_carry_no_formula():
    got = r_eval(
        'd <- data.frame(group = factor(c("=1+1", "@b", "ok")), t = c("-3.5", "+x", NA), v = c(-1, 2, 3))\n'
        'o <- csv_safe(d)\n'
        'cat(jsonlite::toJSON(list(g = as.character(o$group), t = o$t, v = o$v, orig = as.character(d$group)),'
        ' na = "null", digits = NA), "\\n")\n')
    assert got["g"] == ["'=1+1", "'@b", "ok"] and got["t"] == ["-3.5", "'+x", None]
    assert got["v"] == [-1, 2, 3] and got["orig"] == ["=1+1", "@b", "ok"]
    src = open(os.path.join(APP, "app.R"), encoding="utf-8").read()
    assert "utils::write.csv(csv_safe(df), con" in src
    assert "write_csv(csv_safe(summ_group_full()), f)" in src and "write_csv(csv_safe(" in src


# --------------------------------------------------------------------------- UXA-5: display names
def _two_samples(metric):
    r = np.random.default_rng(5)
    return pd.DataFrame([{"group": g, "replicate": "p%d" % p, metric: round(float(v), 4)}
                         for g, mu in (("T4", 2.0), ("T7", 2.6)) for p in range(3)
                         for v in r.normal(mu, 0.2, 5)])


@pytest.mark.parametrize("metric,axis,word,unit", [
    ("diameter_mm", "Diameter (mm)", "Diameter", " mm"), ("AREA_MM2", "Area (mm²)", "Area", " mm²"),
    ("plaque_score", "plaque_score", "plaque_score", "")])
@pytest.mark.parametrize("center", ["mean", "median"])
def test_UXA5_axis_and_sentence_use_the_display_name(tmp_path, metric, axis, word, unit, center):
    a = dict(ps.DEFAULTS, data=_two_samples(metric), value=metric, out=str(tmp_path), formats=["svg"],
             _stamp="", legend_key=False, center=center, error="auto")
    with contextlib.redirect_stdout(io.StringIO()):
        res = ps.run(a)
    s = res["paste_sentence"]
    assert s.startswith(word + " in T4 was "), s
    assert len(re.findall(r"\d\)?%s[ ;.]" % unit, s)) == 2 if unit else " mm" not in s, s
    if word != metric:
        assert metric not in s
    fig = ps.plot_violin(ps.normalize(_two_samples(metric), "group", metric, "replicate", "metric")[0],
                         ["T4", "T7"], dict(ps.DEFAULTS), metric, {})
    assert fig.axes[0].get_ylabel() == axis
    fig2 = ps.plot_violin(ps.normalize(_two_samples(metric), "group", metric, "replicate", "metric")[0],
                          ["T4", "T7"], dict(ps.DEFAULTS, ylabel="Typed by me"), metric, {})
    assert fig2.axes[0].get_ylabel() == "Typed by me"
    plt.close("all")
    # file names keep the column name
    assert any(f == "summary_by_group_%s.csv" % metric for f in os.listdir(str(tmp_path)))


def test_UXA5_many_samples_and_grouped():
    d = ps.normalize(_two_samples("diameter_mm"), "group", "diameter_mm", "replicate", "metric")[0]
    d3 = pd.concat([d, d[d["group"] == "T4"].assign(group="L", value=lambda x: x["value"] + 1)])
    omni, _, unit, hr = ps.run_stats(d3, ["T4", "T7", "L"], "auto", "auto")
    s = ps.paste_sentence("diameter_mm", ps.group_summary(d3, ["T4", "T7", "L"], unit=unit), omni, unit, hr, {})
    assert s.startswith("Diameter ") and s.count(" mm;") + s.count(" mm.") >= 3 and "diameter_mm" not in s, s
    comp = pd.DataFrame([{"group": "T4", "subgroup": "mut", "control": "wt", "mean_subgroup": 2.0,
                          "mean_control": 1.5, "p": 0.01, "test": "Dunnett", "n_subgroup": 3, "n_control": 3}])
    g = ps.paste_sentence("diameter_mm", comp=comp, unit="replicate", control="wt")
    assert "In T4, diameter was 2.00 mm on mut vs 1.50 mm on wt" in g.replace("2 mm", "2.00 mm"), g


def test_UXA5_r_uses_the_same_names():
    got = r_eval(
        'd <- read_plaque_table("example_data_wide.csv")$df\n'
        'd <- tidy_plaque_data(d, "group", "replicate", "diameter_mm", NULL, "")\n'
        'st <- plaque_run_stats(d)\n'
        'd2 <- d[d$group %in% levels(d$group)[1:2], ]; d2$group <- droplevels(d2$group)\n'
        'st2 <- plaque_run_stats(d2)\n'
        'sm <- function(x, s) dplyr::summarise(dplyr::group_by(x, group), n = dplyr::n(), n_plates = 3L,'
        ' mean = mean(value), sd = sd(value))\n'
        'ct <- center_table(d2, st2$rm, "median", "iqr")\n'
        'cat(jsonlite::toJSON(list(axis = c(axis_label("diameter_mm"), axis_label("AREA_MM2"), axis_label("x_y")),'
        ' two = stats_sentence("diameter_mm", sm(d2), st2), all = stats_sentence("diameter_mm", sm(d), st),'
        ' med = stats_sentence("diameter_mm", sm(d2), st2, ct, "median", "iqr")), auto_unbox = TRUE), "\\n")\n')
    assert got["axis"] == ["Diameter (mm)", "Area (mm²)", "x_y"]
    for k, n in (("two", 2), ("all", 3), ("med", 2)):
        s = got[k]
        assert s.startswith("Diameter ") and "diameter_mm" not in s and len(re.findall(r"\d\)? mm[ ;.]", s)) == n, (k, s)
    src = open(os.path.join(APP, "app.R"), encoding="utf-8").read()
    assert "else axis_label(metric_name())" in src


# --------------------------------------------------------------------------- UXA-6 / 13 / 17 (R)
_R_APP = (
    'library(shiny)\n'
    'app <- shinyApp(ui, server)\n'
    'ui_in <- list(group = "group", replicate = "replicate", value = "diameter_mm", order = "", unit = "auto",'
    ' param = "auto", equal_var = "auto", show_points = TRUE, vfill = "auto", center = "mean", error = "auto",'
    ' show_n = TRUE, frame = FALSE, show_sig = TRUE, annotate = "auto", log_y = FALSE, title = "", ylab = "",'
    ' xlab = "", palette_name = "", palette = "", width = 8, height = 5.2, dpi = 300, place_key = TRUE,'
    ' font_family = "sans", font_family_custom = "", base_size = 14, axis_color = "#33413c",'
    ' axis_line_width = 0.6)\n')


def test_UXA6_r_plate_means_are_side_by_side_and_UXA13_text_explains_brackets():
    got = r_eval(_R_APP + (
        'out <- NULL\n'
        'testServer(app, {\n'
        '  raw(read_plaque_table("example_data_wide.csv")$df); do.call(session$setInputs, ui_in)\n'
        '  b <- ggplot2::ggplot_build(make_main())\n'
        '  pts <- Filter(function(d) nrow(d) == 9 && all(c("x", "shape", "fill") %in% names(d)) && all(d$size == 4.2), b$data)\n'
        '  auto <- annotation_text(); starter <- output$key_text\n'
        '  session$setInputs(annotate = "all"); every <- annotation_text()\n'
        '  session$setInputs(annotate = "auto", show_sig = FALSE); off <- annotation_text()\n'
        '  out <<- list(x = as.numeric(pts[[1]]$x), auto = auto, starter = starter, every = every, off = off)\n'
        '})\n'
        'cat(jsonlite::toJSON(out, auto_unbox = TRUE, digits = NA), "\\n")\n'))
    want = [g + d for g in (1, 2, 3) for d in (-0.05, 0.0, 0.05)]
    assert sorted(got["x"]) == pytest.approx(want, abs=1e-9)
    stars = " Stars: * p < 0.05, ** p < 0.01, *** p < 0.001, ns = not significant (Tukey HSD)."
    assert got["auto"] == "Brackets: the significant pairs." + stars
    assert got["every"] == "Brackets: every pair." + stars and got["off"] == ""
    assert got["starter"].rstrip().endswith(got["auto"]), got["starter"]


def test_UXA17_r_shows_no_server_path(monkeypatch):
    got = r_eval(_R_APP + (
        'out <- NULL\n'
        'testServer(app, { load_paper_style(); session$flushReact(); out <<- output$paper_style_status })\n'
        'cat(jsonlite::toJSON(list(s = paste(out, collapse = " ")), auto_unbox = TRUE), "\\n")\n'))
    assert got["s"].startswith("No paper style (looked for no_paper_style.json, named by CFU_PAPER_STYLE)"), got
    assert os.sep not in got["s"]


# --------------------------------------------------------------------------- UXA-9 / 8: the web apps
def _free_port():
    for port in range(9320, 9340):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    pytest.fail("no free port in 9320-9339")


def _serve(make_cmd, cwd, tmp):
    """Start a server on a free port, wait until it answers, stop it (and only it) afterwards."""
    port = _free_port()
    log = open(os.path.join(str(tmp), "server_%d.log" % port), "w")
    proc = subprocess.Popen(make_cmd(port), cwd=cwd, stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(600):
            assert proc.poll() is None, open(log.name).read()[-2000:]
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=2)
                break
            except Exception:                                  # noqa: BLE001
                time.sleep(0.2)
        yield "http://127.0.0.1:%d/" % port
    finally:
        proc.terminate()
        proc.wait(timeout=30)
        log.close()


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    pytest.importorskip("shiny")
    yield from _serve(lambda port: [sys.executable, "-B", "-m", "shiny", "run", "--host", "127.0.0.1",
                                    "--port", str(port), os.path.join(APP, "app_py.py")],
                      APP, tmp_path_factory.mktemp("web"))


@pytest.fixture(scope="module")
def rweb(tmp_path_factory):
    exe = shutil.which("Rscript")
    if not exe:
        pytest.skip("R not installed")
    tmp = tmp_path_factory.mktemp("rweb")
    copy = os.path.join(str(tmp), "app")
    os.makedirs(copy)
    for n in ("app.R", "example_data_wide.csv", "example_data_long.csv"):
        shutil.copy(os.path.join(APP, n), copy)
    yield from _serve(lambda port: [exe, "-e", "shiny::runApp('.', port = %d, host = '127.0.0.1', "
                                    "launch.browser = FALSE)" % port], copy, tmp)


@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        yield b
        b.close()


def _open(browser, url, fig_selector):
    page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page.goto(url)
    page.click("#load_example")
    page.wait_for_selector(fig_selector, timeout=90000)
    page.wait_for_timeout(2500)
    return page


def _renders_while_typing(page, output, box, text):
    page.evaluate("name => { window.n = 0; $(document).on('shiny:value', e => { if (e.name === name) window.n++; }); }",
                  output)
    page.click(box)
    page.keyboard.type(text, delay=400)             # slower than Shiny's 250 ms, faster than 800 ms
    page.wait_for_timeout(5000)
    return page.evaluate("window.n")


def test_UXA9_web_title_redraws_once_typing_stops_and_downloads_are_current(web, browser):
    page = _open(browser, web, "#fig_preview img")
    assert _renders_while_typing(page, "fig_preview", "#title", "Plaques") <= 2
    page.keyboard.type(" now", delay=50)
    with page.expect_download() as dl:              # at once: leaving the box sends the text
        page.click("#dl_svg")
    with open(dl.value.path(), encoding="utf-8") as fh:
        assert "Plaques now" in fh.read()
    page.close()


def test_UXA8_web_result_and_downloads_are_above_the_figure(web, browser):
    page = _open(browser, web, "#fig_preview img")
    fig_y = page.locator("#fig_preview img").bounding_box()["y"]
    for sel in ("#result_line", "#dl_png", "#dl_svg", "#dl_pdf", "#dl_key", "#dl_zip", "#place_key"):
        box = page.locator(sel).bounding_box()
        assert box and box["y"] < fig_y, (sel, box, fig_y)
    line = page.inner_text("#result_line")
    assert line == "one-way ANOVA, p < 0.001 · unit: plate · N = 3 plates per sample", line
    with page.expect_download() as dl:
        page.click("#dl_zip")
    names = zipfile.ZipFile(dl.value.path()).namelist()
    assert any(n.startswith("input_") for n in names) and any("legend_key" in n for n in names), names
    page.close()


def test_UXA9_r_title_redraws_once_typing_stops(rweb, browser):
    page = _open(browser, rweb, "#violin img")
    assert _renders_while_typing(page, "violin", "#title", "Plaques") <= 2
    page.close()


# --------------------------------------------------------------------------- UXA-4 / 12 / 15
def test_UXA4_r_sidebar_scrolls_by_itself(rweb, browser):
    page = _open(browser, rweb, "#violin img")
    page.locator("#title").scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    box, fig = page.locator("#title").bounding_box(), page.locator("#violin img").bounding_box()
    assert 0 <= box["y"] < 900, box
    assert page.evaluate("window.scrollY") < 200, page.evaluate("window.scrollY")
    assert fig["y"] < 700 and fig["y"] + fig["height"] > 200, fig       # the figure is still on screen
    page.close()


def test_UXA12_default_theme_is_named_in_both_web_apps(web, rweb, browser):
    for url, fig in ((web, "#fig_preview img"), (rweb, "#violin img")):
        page = _open(browser, url, fig)
        got = page.evaluate("() => { const s = document.getElementById('palette_name'); "
                            "const o = s.selectize ? s.selectize.getOption(s.selectize.getValue())[0] "
                            ": s.options[s.selectedIndex]; return [s.value, o.textContent.trim()]; }")
        assert got == ["", "Okabe-Ito (default)"], (url, got)
        assert "custom below" not in page.content()
        page.close()


def test_UXA15_web_pairwise_table_has_plain_names_and_fits(web, browser):
    page = _open(browser, web, "#fig_preview img")
    page.get_by_role("tab", name="Statistics").click()
    page.wait_for_selector("#pairwise table", timeout=30000)
    heads = [h.strip() for h in page.locator("#pairwise table th").all_inner_texts()]
    assert heads[:2] == ["Sample A", "Sample B"] and "Adjusted p" in heads and "95 % CI of difference, low" in heads
    assert not [h for h in heads if "_" in h], heads
    over = page.evaluate("() => [...document.querySelectorAll('#pairwise, #pairwise *')]"
                         ".filter(e => e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 0).map(e => e.tagName)")
    assert over == [], over
    page.close()


def test_S2_pairwise_table_escapes_sample_names():
    html = _web_app().pairwise_html(pd.DataFrame([{"group_a": "<img src=x onerror=1>", "group_b": "b&c",
                                                   "p_adj": 0.5}]))
    assert "&lt;img src=x onerror=1&gt;" in html and "<img" not in html and "b&amp;c" in html
    assert "Sample A" in html and "Adjusted p" in html


def _sel(**kw):
    sel = {"group": "group", "value": "diameter_mm", "replicate": "replicate", "subgroup": "(none)",
           "control": None, "order": ["T4", "T7"], "compare": "all", "unit": "auto", "parametric": "auto",
           "equal_var": "auto", "center": "mean", "error": "auto", "violin_fill": "auto", "brackets": "auto",
           "palette_name": "", "palette_custom": "", "show_points": True, "show_n": True, "show_value": True,
           "frame": False, "log_y": False, "log_drop": False, "title": "", "ylabel": "", "width": 8,
           "height": 5.2, "place_key": True, "detect": None}
    sel.update(kw)
    return sel


def test_UXA8_result_line_in_two_factor_mode_and_with_one_plate():
    A = _web_app()
    d = _two_samples("diameter_mm")
    two = pd.concat([d.assign(strain="wt"), d.assign(strain="mut", diameter_mm=d["diameter_mm"] + 0.5)])
    a = A.compute(two, _sel(subgroup="strain", control="wt"), {})
    line = A.result_words(a)
    assert re.fullmatch(r"[0-2] of 2 comparisons with wt have p < 0\.05 · unit: plate · N = 3 plates per cell",
                        line), line
    one = d[d["replicate"] == "p0"]
    a = A.compute(one, _sel(unit="replicate"), {})
    line = A.result_words(a)
    assert "p = n/a" in line and line.endswith("unit: plate · N = 1 plate per sample"), line
