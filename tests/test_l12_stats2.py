"""L12 lane "stats2": speed with identical outputs (SP-2, SP-5, SP-6), the installed app's guide
(DOC-D13) and the journal figure-size presets (UXA-2)."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATS = os.path.join(ROOT, "plaque_stats")
sys.path.insert(0, STATS)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import app_py as A  # noqa: E402
ps = A.ps        # the engine module the app itself uses (`import plaque_stats` can give the package
                 # folder instead when a test that ran earlier imported it from the repo root)

EXAMPLE = os.path.join(STATS, "example_data_wide.csv")


def _frame(seed=1, groups=("A", "B", "C"), plates=4, host=False):
    rng = np.random.default_rng(seed)
    rows = []
    for i, g in enumerate(groups):
        for h in (("K12", "B") if host else (None,)):
            for p in range(plates):
                for _ in range(6):
                    r = {"group": g, "replicate": "p%d" % p,
                         "diameter_mm": round(float(rng.normal(2 + .2 * i, .25)), 3),
                         "area_mm2": round(float(rng.normal(3 + .3 * i, .4)), 3)}
                    if h:
                        r["host"] = h
                    rows.append(r)
    return pd.DataFrame(rows)


def _sel(df, **kw):
    d = A.picker_defaults(df)
    s = dict(group=d["group"], value=d["value"], replicate=d["replicate"], subgroup=A.NONE,
             control=None, order=A.group_levels(df, d["group"]), compare="all", unit="auto",
             parametric="auto", equal_var="auto", center="mean", error="auto", violin_fill="auto",
             brackets="auto", palette_name="", palette_custom="", show_points=True, show_n=True,
             show_value=True, frame=False, log_y=False, log_drop=False, title="", ylabel="",
             width=8.0, height=5.2, place_key=True)
    s.update(kw)
    return s


def _count(monkeypatch, name):
    calls = []
    real = getattr(ps, name)

    def counted(*a, **kw):
        calls.append(1)
        return real(*a, **kw)
    counted.__name__ = name
    monkeypatch.setattr(ps, name, counted)
    return calls


def _plain(a):
    """An analysis as comparable text."""
    return repr({k: (v.to_dict("split") if isinstance(v, pd.DataFrame) else
                     (getattr(v, "name", None), sorted(v.items())) if k == "posthoc" else v)
                 for k, v in a.items()})


# ------------------------------------------------------------------------- SP-2
COSMETIC = [dict(title="A title"), dict(ylabel="Size"), dict(show_points=False), dict(show_n=False),
            dict(show_value=False), dict(frame=True), dict(width=12.0), dict(height=7.0),
            dict(place_key=False), dict(violin_fill="group"), dict(palette_name="tab10"),
            dict(palette_custom="#112233,#445566,#778899"), dict(brackets="letters"), dict(log_y=True),
            dict(center="median"), dict(error="sd"), dict(size_preset="single"), dict(size_preset="double")]
STATISTICAL = [dict(unit="plaque"), dict(parametric="nonparametric"), dict(equal_var="no"),
               dict(compare="B"), dict(detect=0.3), dict(value="area_mm2"), dict(order=["C", "B", "A"]),
               dict(order=["A", "B"])]


def test_sp2_cosmetic_inputs_reuse_the_statistics_and_give_the_uncached_analysis(monkeypatch):
    calls = _count(monkeypatch, "run_stats")
    df, cache = _frame(), {}
    A.compute(df, _sel(df), None, cache)
    assert len(calls) == 1
    for change in COSMETIC:
        cached = A.compute(df, _sel(df, **change), None, cache)
        assert len(calls) == 1, change
        fresh = A.compute(df, _sel(df, **change))
        assert _plain(cached) == _plain(fresh), change
        del calls[1:]


@pytest.mark.parametrize("change", STATISTICAL, ids=lambda c: "%s-%s" % next(iter(c.items())))
def test_sp2_every_statistical_input_computes_again_exactly_once(monkeypatch, change):
    calls = _count(monkeypatch, "run_stats")
    df, cache = _frame(), {}
    A.compute(df, _sel(df), None, cache)
    a = A.compute(df, _sel(df, **change), None, cache)
    assert len(calls) == 2
    A.compute(df, _sel(df, title="x", **change), None, cache)
    assert len(calls) == 2
    assert _plain(a) == _plain(A.compute(df, _sel(df, **change)))


def test_sp2_changed_data_computes_again(monkeypatch):
    calls = _count(monkeypatch, "run_stats")
    df, cache = _frame(), {}
    A.compute(df, _sel(df), None, cache)
    one_cell = df.copy()
    one_cell.loc[5, "diameter_mm"] += 0.001
    a = A.compute(one_cell, _sel(one_cell), None, cache)
    assert len(calls) == 2
    assert _plain(a) == _plain(A.compute(one_cell, _sel(one_cell)))
    del calls[2:]
    other_plate = one_cell.copy()
    other_plate.loc[5, "replicate"] = "p1"               # same numbers, another plate
    A.compute(other_plate, _sel(other_plate), None, cache)
    assert len(calls) == 3


def test_sp2_a_log_axis_hiding_values_keeps_the_statistics(monkeypatch):
    calls = _count(monkeypatch, "run_stats")
    df, cache = _frame(), {}
    df.loc[0, "diameter_mm"] = 0.0
    a = A.compute(df, _sel(df), None, cache)
    b = A.compute(df, _sel(df, log_y=True, log_drop=True), None, cache)
    assert len(calls) == 1 and b["omni"]["p"] == a["omni"]["p"] and b["notes"] != a["notes"]


def test_sp2_a_caller_cannot_change_the_cached_result():
    df, cache = _frame(), {}
    a = A.compute(df, _sel(df), None, cache)
    name, p = a["posthoc"].name, a["omni"]["p"]
    assert name                                          # the key's text starter reads it
    a["omni"]["p"] = 0.5; a["omni"]["warnings"].append("junk"); a["posthoc"].clear()
    b = A.compute(df, _sel(df), None, cache)
    assert b["omni"]["p"] == p and "junk" not in b["warnings"] and len(b["posthoc"]) == 3
    assert b["posthoc"].name == name
    b["omni"]["pairwise"][0]["p_adj"] = -1
    assert A.compute(df, _sel(df), None, cache)["omni"]["pairwise"][0]["p_adj"] != -1


def test_sp2_grouped_mode(monkeypatch):
    calls = _count(monkeypatch, "grouped_stats")
    df, cache = _frame(host=True), {}
    base = dict(subgroup="host", control="K12")
    A.compute(df, _sel(df, **base), None, cache)
    b = A.compute(df, _sel(df, title="t", width=11.0, **base), None, cache)
    assert len(calls) == 1
    assert _plain(b) == _plain(A.compute(df, _sel(df, title="t", width=11.0, **base)))
    del calls[1:]
    for n, change in enumerate((dict(control="B"), dict(unit="plaque"), dict(parametric="nonparametric"),
                                dict(order=["B", "A"]), dict(value="area_mm2")), start=2):
        A.compute(df, _sel(df, **dict(base, **change)), None, cache)
        assert len(calls) == n, change


# ------------------------------------------------------------------------- SP-5
def _units_frame(sds, plates=6, seed=5):
    rng = np.random.default_rng(seed)
    return pd.DataFrame([{"group": g, "replicate": "p%d" % p, "value": float(rng.normal(2 + .2 * i, sd))}
                         for i, (g, sd) in enumerate(zip("ABC", sds)) for p in range(plates)
                         for _ in range(4)])


@pytest.mark.parametrize("kw", [dict(equal_var="yes"), dict(equal_var="no")], ids=["tukey", "welch"])
def test_sp5_each_post_hoc_test_runs_once(monkeypatch, kw):
    df = _units_frame((.1, .3, .6))
    before = ps.run_stats(df, list("ABC"), "auto", "parametric", **kw)
    t, gh = _count(monkeypatch, "tukey"), _count(monkeypatch, "games_howell")
    omni, posthoc, _u, _r = ps.run_stats(df, list("ABC"), "auto", "parametric", **kw)
    assert (len(t), len(gh)) == (1, 1)
    assert repr(omni) == repr(before[0]) and dict(posthoc) == dict(before[1])
    assert omni["sensitivity"]["text"].startswith("omnibus p")


def test_sp5_a_one_plate_sample_gets_its_own_sensitivity_computation(monkeypatch):
    """The main test is handed every sample, the sensitivity check only the testable ones: other
    bytes, so nothing is reused."""
    df = _units_frame((.2, .2, .2), plates=4)
    df = df[~((df["group"] == "C") & (df["replicate"] != "p0"))]
    df = pd.concat([df, _units_frame((.2,), plates=4, seed=9).assign(group="D")])
    t = _count(monkeypatch, "tukey")
    omni = ps.run_stats(df, list("ABCD"), "auto", "parametric", equal_var="yes")[0]
    assert len(t) == 2 and "C cannot" in omni["sensitivity"]["text"]


# ------------------------------------------------------------------------- SP-6
def _count_saves(monkeypatch):
    from matplotlib.figure import Figure
    saves = []
    real = Figure.savefig

    def savefig(self, target, *a, **kw):
        saves.append(str(target) if isinstance(target, str) else "memory")
        return real(self, target, *a, **kw)
    monkeypatch.setattr(Figure, "savefig", savefig)
    return saves


def test_sp6_drawing_saves_nothing_and_the_size_is_measured_once_when_asked(monkeypatch):
    df = _frame()
    a = A.compute(df, _sel(df))
    saves = _count_saves(monkeypatch)
    fig = A.make_figure(a)
    assert saves == []
    size = fig.final_size_in
    assert fig.final_size_in == size and saves == ["memory"]
    assert size == ps._final_size(fig)
    plt.close(fig)


@pytest.mark.parametrize("mode", ["single", "grouped"])
def test_sp6_run_reads_the_size_from_the_png_it_wrote(monkeypatch, tmp_path, mode):
    import struct
    df = _frame(host=mode == "grouped")
    kw = dict(subgroup="host", control="K12") if mode == "grouped" else {}
    saves = _count_saves(monkeypatch)
    for dpi in (300, 90):
        del saves[:]
        res = ps.run(dict(data=df, value="diameter_mm", out=str(tmp_path / str(dpi)), dpi=dpi,
                          formats=["png", "svg"], stats_table=False, legend_key=False, **kw))
        assert "memory" not in saves, saves
        stem = "grouped_diameter_mm.png" if mode == "grouped" else "violin_diameter_mm.png"
        with open(os.path.join(res["out"], stem), "rb") as fh:
            w, h = struct.unpack(">II", fh.read(24)[16:24])
        assert res["figure_size_in_final"] == [round(w / dpi, 2), round(h / dpi, 2)]
    # no PNG among the formats: one save in memory gives the same number
    del saves[:]
    res2 = ps.run(dict(data=df, value="diameter_mm", out=str(tmp_path / "svg"), dpi=90, formats=["svg"],
                       stats_table=False, legend_key=False, **kw))
    assert saves.count("memory") == 1 and res2["figure_size_in_final"] == res["figure_size_in_final"]


# ----------------------------------------------------------------------- DOC-D13
def _serve(tmp_path, folder, prefix):
    """The app imported from `folder` with sys.prefix = `prefix`, served on a port of this lane."""
    code = ("import sys; sys.path.insert(0, %r); sys.prefix = %r\n"
            "import app_py, uvicorn; assert app_py.HERE == %r\n"
            "uvicorn.run(app_py.app, host='127.0.0.1', port=int(sys.argv[1]), log_level='error')\n"
            % (str(folder), str(prefix), os.path.realpath(str(folder))))
    for port in range(9360, 9380):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                break
    log = open(str(tmp_path / "server.log"), "w")
    proc = subprocess.Popen([sys.executable, "-B", "-c", code, str(port)], cwd=str(tmp_path),
                            stdout=log, stderr=log)

    def get(path):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/%s" % (port, path), timeout=30) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b""
    end = time.time() + 240
    while True:
        try:
            get("guide/GUIDE.html")
            return proc, get
        except OSError:
            if proc.poll() is not None or time.time() > end:
                proc.kill()
                raise AssertionError(open(str(tmp_path / "server.log")).read())
            time.sleep(0.5)


@pytest.mark.parametrize("layout", ["repo", "installed"])
def test_docd13_the_guide_is_served_and_nothing_else_of_its_folder(tmp_path, layout):
    site = tmp_path / ("plaque_stats" if layout == "repo" else "site-packages")
    prefix = tmp_path / "prefix"
    site.mkdir()
    for f in ("app_py.py", "plaque_stats.py", "legend_key.py"):
        shutil.copy(os.path.join(STATS, f), str(site / f))
    guide_at = site if layout == "repo" else prefix / "share" / "plaque_stats"
    guide_at.mkdir(parents=True, exist_ok=True)
    shutil.copy(os.path.join(STATS, "GUIDE.html"), str(guide_at / "GUIDE.html"))
    (site / "other_package_secret.txt").write_text("not for the web")
    proc, get = _serve(tmp_path, os.path.realpath(str(site)), prefix)
    try:
        status, body = get("guide/GUIDE.html")
        with open(os.path.join(STATS, "GUIDE.html"), "rb") as fh:
            assert status == 200 and body == fh.read()
        for other in ("app_py.py", "other_package_secret.txt", "plaque_stats.py"):
            assert get("guide/" + other)[0] == 404, other
    finally:
        proc.terminate()
        proc.wait(timeout=30)


# ------------------------------------------------------------------------- UXA-2
def _svg_font_sizes(svg):
    sizes = [float(x) for x in re.findall(r"font(?:-size)?:\s*(?:[a-z0-9 ]*?\s)?([\d.]+)px", svg)]
    assert len(sizes) > 5
    return sizes


def _preset_cases():
    ex = A.read_upload(EXAMPLE)[0]
    long12 = _frame(groups=["MG1655 + phage variant %02d (long name for test)" % i for i in range(12)],
                    plates=3)
    return {"example": (ex, {}), "long": (long12, dict(palette_name="okabe", violin_fill="group")),
            "grouped": (_frame(host=True), dict(subgroup="host", control="K12", title="Two hosts"))}


@pytest.mark.parametrize("preset,column_mm", [("single", 85), ("double", 174)])
@pytest.mark.parametrize("case", ["example", "long", "grouped"])
def test_uxa2_a_preset_figure_fits_the_column_with_6_pt_text_and_its_key(case, preset, column_mm):
    df, kw = _preset_cases()[case]
    a = A.compute(df, _sel(df, size_preset=preset, **kw))
    fig = A.make_figure(a)
    try:
        w, h = A.figure_size_in(fig, A.fig_bytes(fig, "png"))
        assert 0.94 * column_mm <= w * 25.4 <= column_mm + 0.2, (w * 25.4, h * 25.4)
        assert min(_svg_font_sizes(A.fig_bytes(fig, "svg").decode())) >= 6.0
        key = A.legend_key.from_figure(fig)
        assert 6.0 <= key["fontsize"] < 9.0
        legend = fig.axes[0].get_legend()                       # the placed key: same font and names
        assert {t.get_fontsize() for t in legend.get_texts()} == {key["fontsize"]}
        alone = A.legend_key.key_figure(key).legends[0]
        # (the stand-alone key may hold empty rows that keep a section under its heading)
        assert [t.get_text() for t in alone.get_texts() if t.get_text()] == [t.get_text() for t in legend.get_texts()]
        assert {t.get_fontsize() for t in alone.get_texts()} == {key["fontsize"]}
    finally:
        plt.close(fig)


def test_uxa2_custom_is_the_default_figure_unchanged(monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    monkeypatch.setitem(matplotlib.rcParams, "svg.hashsalt", "x")
    df = A.read_upload(EXAMPLE)[0]
    out = []
    for kw in ({}, dict(size_preset="custom")):
        a = A.compute(df, _sel(df, **kw))
        assert "size_scale" not in a["opts"]
        fig = A.make_figure(a)
        out.append(re.sub(rb"<dc:date>.*?</dc:date>", b"", A.fig_bytes(fig, "svg")))
        plt.close(fig)
    assert out[0] == out[1]
    assert sorted(set(_svg_font_sizes(out[0].decode()))) == [9.0, 9.5, 11.0, 13.0]
    assert "size_scale" not in ps.DEFAULTS


def test_uxa2_the_preset_wins_over_the_sliders_and_the_size_line_says_mm():
    df = _frame()
    sel = _sel(df, size_preset="single", width=12.0, height=9.0)
    opts = A.build_opts(sel, 3)[0]
    assert opts["width"] * 25.4 == pytest.approx(83) and opts["height"] * 25.4 == pytest.approx(80)
    line = A.size_line((84 / 25.4, 81 / 25.4), sel)
    assert line == "figure: 84 x 81 mm (3.3 x 3.2 in), Single column (85 mm)"
    assert "wider than the column" in A.size_line((95 / 25.4, 81 / 25.4), sel)
    assert "the key is below the plot" in A.size_line((84 / 25.4, 200 / 25.4), sel)
    html = str(A.app_ui)
    assert "Single column (85 mm)" in html and "Double column (174 mm)" in html


def test_uxa2_the_engine_and_the_command_line_take_an_85_mm_width(tmp_path):
    out = tmp_path / "o"
    ps.main([EXAMPLE, "--value", "diameter_mm", "--width", "3.35", "--height", "3.0", "--out", str(out)])
    from PIL import Image
    assert Image.open(str(out / "violin_diameter_mm.png")).size[0] / 300.0 < 3.5


def _r_eval(code):
    """Source app.R (cwd = plaque_stats/, nothing written there), run `code`, return its JSON."""
    exe = shutil.which("Rscript")
    if not exe:
        pytest.skip("R not installed")
    pre = ('Sys.setenv(CFU_PAPER_STYLE = file.path(tempdir(), "no_paper_style.json")); '
           'suppressMessages(suppressWarnings(source("app.R", chdir = TRUE)))\n'
           'library(shiny)\napp <- shinyApp(ui, server)\n')
    r = subprocess.run([exe, "-e", "for (x in parse(file('stdin'))) eval(x, globalenv())"],
                       input=pre + code, cwd=STATS, capture_output=True, text=True, timeout=900)
    if r.returncode != 0 and "there is no package called" in r.stderr:
        pytest.skip(r.stderr[-300:])
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_uxa2_r_presets_size_the_figure_text_and_key_and_custom_is_unchanged():
    got = _r_eval(
        'ui_in <- list(group = "group", replicate = "replicate", value = "diameter_mm", order = "", unit = "auto",'
        ' param = "auto", equal_var = "auto", show_points = TRUE, vfill = "auto", center = "mean", error = "auto",'
        ' show_n = TRUE, frame = FALSE, show_sig = TRUE, annotate = "auto", log_y = FALSE, title = "", ylab = "",'
        ' xlab = "", palette_name = "", palette = "", width = 8, height = 5.2, dpi = 300, place_key = TRUE,'
        ' font_family = "sans", font_family_custom = "", base_size = 14, axis_color = "#33413c",'
        ' axis_line_width = 0.6)\n'
        'out <- list()\n'
        'svg_of <- function(p, fs) { f <- tempfile(fileext = ".svg")\n'
        '  suppressWarnings(ggplot2::ggsave(f, p, width = fs$w, height = fs$h, device = svglite::svglite))\n'
        '  paste(readLines(f), collapse = "\\n") }\n'
        'testServer(app, {\n'
        '  raw(read_plaque_table("example_data_wide.csv")$df); do.call(session$setInputs, ui_in)\n'
        '  before <- svg_of(build_plot(), fig_out())\n'
        '  session$setInputs(size_preset = "custom")\n'
        '  out$custom_same <<- identical(before, svg_of(build_plot(), fig_out()))\n'
        '  for (p in c("single", "double")) {\n'
        '    session$setInputs(size_preset = p)\n'
        '    f <- file.path(tempdir(), p); write_key_files(key(), f, 300, look()$base_size, look()$family, msc = look()$msc)\n'
        '    out[[p]] <<- list(w = fig_out()$w, base = look()$base_size, n_pt = n_plan()$pt, svg = svg_of(build_plot(), fig_out()),\n'
        '                      key = paste(readLines(paste0(f, "_legend_key.svg")), collapse = "\\n"), where = key_place()$where)\n'
        '  }\n'
        '})\n'
        'cat(jsonlite::toJSON(out, auto_unbox = TRUE, digits = NA), "\\n")\n')
    assert got["custom_same"] is True
    for name, mm, base in (("single", 85, 9), ("double", 174, 10)):
        g = got[name]
        assert g["w"] * 25.4 == pytest.approx(mm) and g["base"] == base and g["n_pt"] >= 6
        for svg in (g["svg"], g["key"]):
            sizes = [float(x) for x in re.findall(r"font-size: ([\d.]+)px", svg)]
            assert sizes and min(sizes) >= 6.0, (name, sorted(set(sizes)))
        assert "%.2fpx" % (0.8 * base) in g["key"]           # the key in the figure's font size
        assert g["where"] in ("beside", "below")


def test_uxa2_r_long_names_stand_upright_and_the_figure_grows():
    got = _r_eval(
        'ui_in <- list(group = "group", replicate = "replicate", value = "diameter_mm", order = "", unit = "auto",'
        ' param = "auto", equal_var = "auto", show_points = TRUE, vfill = "auto", center = "mean", error = "auto",'
        ' show_n = TRUE, frame = FALSE, show_sig = TRUE, annotate = "auto", log_y = FALSE, title = "", ylab = "",'
        ' xlab = "", palette_name = "", palette = "", width = 8, height = 5.2, dpi = 300, place_key = TRUE,'
        ' font_family = "sans", font_family_custom = "", base_size = 14, axis_color = "#33413c",'
        ' axis_line_width = 0.6, size_preset = "single")\n'
        'set.seed(1); d <- expand.grid(k = 1:6, p = paste0("p", 1:3), g = sprintf("MG1655 + phage variant %02d (long name)", 1:12))\n'
        'out <- NULL\n'
        'testServer(app, {\n'
        '  raw(data.frame(group = d$g, replicate = d$p, diameter_mm = round(rnorm(nrow(d), 2, .25), 3))); do.call(session$setInputs, ui_in)\n'
        '  g <- make_main()\n'
        '  notes <- figure_notes()\n'
        '  out <<- list(angle = g$theme$axis.text.x$angle, h = fig_size()$h, names = fig_size()$names_in, w = fig_size()$w)\n'
        '  out$notes <<- notes\n'
        '  session$setInputs(size_preset = "custom")\n'
        '  out$custom_angle <<- make_main()$theme$axis.text.x$angle; out$custom_h <<- fig_size()$h\n'
        '})\n'
        'cat(jsonlite::toJSON(out, auto_unbox = TRUE, digits = NA), "\\n")\n')
    assert got["angle"] == 90 and got["w"] * 25.4 == pytest.approx(85)
    assert got["names"] > 1 and got["h"] * 25.4 == pytest.approx(80 + got["names"] * 25.4)
    assert got["custom_angle"] == 45 and got["custom_h"] == 5.2
    said = " ".join(got["notes"])
    assert "Single column (85 mm) sets width, height, base font size (9 pt)" in said and "stood upright" in said


def test_uxa2_the_zip_of_a_preset_has_the_column_figure_and_its_key():
    import io
    import zipfile
    from PIL import Image
    df = A.read_upload(EXAMPLE)[0]
    sel = _sel(df, size_preset="single")
    z = zipfile.ZipFile(io.BytesIO(A.zip_bytes(df, A.compute(df, sel), sel, "d.csv", b"x")))
    names = z.namelist()
    assert Image.open(io.BytesIO(z.read("violin_diameter_mm.png"))).size[0] / 300.0 * 25.4 <= 85
    for f in ("violin_diameter_mm_legend_key.png", "violin_diameter_mm_legend_key.svg",
              "violin_diameter_mm_legend_text.txt"):
        assert f in names, names
    assert json.loads(z.read("run_config_diameter_mm.json"))["size_scale"] == 0.65
    assert min(_svg_font_sizes(z.read("violin_diameter_mm_legend_key.svg").decode() * 2)) >= 6.0
