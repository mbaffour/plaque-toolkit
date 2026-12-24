"""L12 lane "stats3": a preset figure is never wider than its column; the legend text names the mark
the key draws; a workbook that expands without limit is refused; the web app holds no pyplot state;
one single-column hint; a figure does not depend on what else the process did."""
import json
import os
import re
import struct
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATS = os.path.join(ROOT, "plaque_stats")
sys.path.insert(0, STATS)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import matplotlib
matplotlib.use("Agg")
import numpy as np
import pandas as pd
from matplotlib.font_manager import FontProperties

import app_py as A  # noqa: E402
ps = A.ps  # the engine module the app uses, whichever `plaque_stats` Python found first
from test_l12_stats2 import _frame, _preset_cases, _sel, _svg_font_sizes  # noqa: E402

LONG = "Mycobacterium smegmatis mc2155 pLAM12 phage BPsDelta33HTH_HRM10 "


# ------------------------------------------------------------- item 1: the column is never exceeded
def _widths_mm(fig, tmp_path, dpi=300):
    """The widths of the files save_figure_file() writes, read from the files."""
    out = {}
    for fmt in ("png", "svg", "pdf"):
        p = str(tmp_path / ("f." + fmt))
        ps.save_figure_file(fig, p, dpi)
        with open(p, "rb") as fh:
            b = fh.read()
        if fmt == "png":
            out[fmt] = struct.unpack(">II", b[16:24])[0] / float(dpi) * 25.4
        elif fmt == "svg":
            out[fmt] = float(re.search(rb'<svg[^>]*width="([\d.]+)pt"', b)[1]) / 72 * 25.4
        else:
            out[fmt] = float(re.search(rb"/MediaBox \[ *0 0 ([\d.]+) ", b)[1]) / 72 * 25.4
    return out


def _with_hosts(names, hosts):
    return pd.concat([_frame(groups=names).assign(host=h) for h in hosts], ignore_index=True)


def _overflow_cases():
    """Each was wider than its column here before the rule (measured: up to 362 mm)."""
    unbroken = ["X" * 120 + c for c in "abc"]
    g = dict(subgroup="host", control="K12")
    return {"one-sample": (_frame(groups=(LONG * 2,)), {}),
            "unbroken": (_frame(groups=unbroken), {}),
            "unbroken-key-off": (_frame(groups=unbroken), dict(place_key=False)),
            "coloured-unbroken": (_frame(groups=unbroken), dict(violin_fill="group")),
            "grouped-long-key": (_with_hosts("ABC", ["K12", LONG * 2]), g)}


def _check(df, kw, preset, tmp_path, dpi=300):
    column = ps.SIZE_PRESETS[preset]["column_mm"]
    a = A.compute(df, _sel(df, size_preset=preset, **kw))
    a["opts"]["dpi"] = dpi
    fig = A.make_figure(a)
    w = _widths_mm(fig, tmp_path, dpi)
    assert max(w.values()) <= column, w
    # not much narrower than the column either. 0.94 with matplotlib 3.9; matplotlib 3.11.2 on CI
    # (2026-12-24) fitted one case at 79.7 of 85 mm, 0.937
    assert min(w.values()) >= 0.92 * column, w
    assert min(_svg_font_sizes((tmp_path / "f.svg").read_text(encoding="utf-8"))) >= 6.0
    # the key on the figure and the stand-alone one name the same things (line breaks aside)
    key, legend = ps._lk.from_figure(fig), fig.axes[0].get_legend()
    if legend is not None:
        alone = ps._lk.key_figure(key).legends[0]
        squash = [re.sub(r"\s", "", t.get_text()) for t in legend.get_texts()]
        # (the stand-alone key may hold empty rows that keep a section under its heading)
        assert squash == [re.sub(r"\s", "", t.get_text()) for t in alone.get_texts() if t.get_text()]
    return fig


@pytest.mark.parametrize("preset", ["single", "double"])
@pytest.mark.parametrize("case", sorted(_overflow_cases()))
def test_a_preset_figure_with_overflowing_names_fits_its_column(case, preset, tmp_path):
    df, kw = _overflow_cases()[case]
    _check(df, kw, preset, tmp_path)


@pytest.mark.parametrize("dpi", [100, 600])
def test_the_column_holds_at_the_export_dpi_asked_for(dpi, tmp_path):
    df, kw = _preset_cases()["long"]
    _check(df, kw, "single", tmp_path, dpi)


def _longer_text(monkeypatch, factor=1.05):
    """Stand-in for another matplotlib: every text 5 % longer in every renderer."""
    real = FontProperties.set_size

    def set_size(self, size):
        real(self, size)
        self._size *= factor
    monkeypatch.setattr(FontProperties, "set_size", set_size)


@pytest.mark.parametrize("preset", ["single", "double"])
@pytest.mark.parametrize("case", ["example", "long", "grouped"])
def test_preset_figures_fit_when_text_is_5_percent_longer(monkeypatch, case, preset, tmp_path):
    _longer_text(monkeypatch)
    df, kw = _preset_cases()[case]
    _check(df, kw, preset, tmp_path)


@pytest.mark.parametrize("preset", ["single", "double"])
@pytest.mark.parametrize("case", sorted(_overflow_cases()))
def test_overflowing_names_fit_when_text_is_5_percent_longer(monkeypatch, case, preset, tmp_path):
    _longer_text(monkeypatch)
    df, kw = _overflow_cases()[case]
    _check(df, kw, preset, tmp_path)


def test_the_ci_case_fits_when_text_is_10_percent_longer(monkeypatch, tmp_path):
    """long-double-174, the case CI failed on: 174.7 mm here with text 10 % longer before the rule."""
    _longer_text(monkeypatch, 1.1)
    df, kw = _preset_cases()["long"]
    _check(df, kw, "double", tmp_path)


def test_the_callers_options_are_not_changed_by_the_fitting():
    d = ps.normalize(_frame(groups=(LONG * 2,)), "group", "diameter_mm", "replicate", "metric")[0]
    p = ps.SIZE_PRESETS["single"]
    o = dict(ps.DEFAULTS, width=p["width"], height=p["height"], size_scale=p["size_scale"])
    before = dict(o)
    ps.plot_violin(d, [LONG * 2], o, "diameter_mm", {})
    assert o == before


@pytest.mark.parametrize("dpi", [72, 100, 150, 600])
@pytest.mark.parametrize("ext", ["png", "tiff"])
def test_saving_at_another_dpi_than_fitted_for_still_holds_the_column(dpi, ext, tmp_path):
    """long-single fits at 300 dpi and came out 85.09 mm at 100 dpi."""
    from PIL import Image
    df, kw = _preset_cases()["long"]
    fig = A.make_figure(A.compute(df, _sel(df, size_preset="single", **kw)))
    p = str(tmp_path / ("f." + ext))
    ps.save_figure_file(fig, p, dpi)
    with Image.open(p) as im:
        assert 0.94 * 85 <= im.size[0] / float(dpi) * 25.4 <= 85


# ------------------------------------------------------------- item 2: text and key name the same mark
def test_the_legend_text_of_a_violin_fill_names_the_rectangle_the_key_draws():
    from matplotlib.patches import Rectangle
    a = A.compute(*(lambda df: (df, _sel(df, violin_fill="group")))(_frame()))
    fig = A.make_figure(a)
    key = ps._lk.from_figure(fig)
    text = ps._lk.text_starter(key)
    assert text.count("filled rectangles") == 3 and "filled violin" not in text, text
    handles = ps._lk.key_figure(key).legends[0].legend_handles
    assert sum(isinstance(h, Rectangle) for h in handles) == 3           # one swatch per sample


def test_the_r_app_says_the_same_mark():
    with open(os.path.join(STATS, "app.R"), encoding="utf-8") as fh:
        r = fh.read()
    assert '", filled rectangles"' in r and '", filled violin"' not in r


# ------------------------------------------------------------- item 3: a workbook that unpacks too far
def _bomb(path, mb=201):
    """A small .xlsx-named zip whose one part declares (and holds) `mb` MB of zeros."""
    import zipfile
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        with z.open("xl/worksheets/sheet1.xml", "w") as fh:
            for _ in range(mb):
                fh.write(b"\0" * (1024 * 1024))
    assert os.path.getsize(path) < 1024 * 1024


def test_a_workbook_that_unpacks_past_200_mb_is_refused_before_it_is_parsed(monkeypatch, tmp_path):
    p = str(tmp_path / "big.xlsx")
    _bomb(p)
    parsed = []
    monkeypatch.setattr(pd, "read_excel", lambda *a, **kw: parsed.append(a))
    want = ("big.xlsx unpacks to 201 MB and workbooks are read up to 200 MB; save the columns you need "
            "as a CSV file and use that.")
    for read in (ps.read_table, A.read_upload):
        with pytest.raises(ps.StatsError) as e:
            read(p)
        assert e.value.message == want
    with pytest.raises(SystemExit, match="unpacks to 201 MB"):
        ps.main([p, "--out", str(tmp_path / "o")])
    assert parsed == [] and not (tmp_path / "o").exists()


def test_an_ordinary_workbook_reads_as_before(tmp_path):
    pytest.importorskip("openpyxl")
    p = str(tmp_path / "ok.xlsx")
    _frame().to_excel(p, index=False)
    got = A.read_upload(p)[0]
    assert len(got) == len(_frame()) and list(got["group"].unique()) == ["A", "B", "C"]


# ------------------------------------------------------------- item 4: the web app without pyplot
def test_the_web_app_holds_no_pyplot_state():
    """A fresh process: drawing, the table images and the ZIP import no pyplot at all."""
    import subprocess
    code = ("import sys; sys.path.insert(0, %r)\n"
            "import pandas as pd, app_py as A\n"
            "df = pd.DataFrame([dict(group=g, host=h, replicate='p%%d' %% p, diameter_mm=1.0 + .1 * p + .01 * k)\n"
            "                   for g in 'AB' for h in ('x', 'y') for p in range(3) for k in range(4)])\n"
            "d = A.picker_defaults(df)\n"
            "sel = dict(group=d['group'], value=d['value'], replicate=d['replicate'], subgroup='host', control='x',\n"
            "           order=['A', 'B'], compare='all', unit='auto', parametric='auto', equal_var='auto',\n"
            "           center='mean', error='auto', violin_fill='auto', brackets='auto', palette_name='',\n"
            "           palette_custom='', show_points=True, show_n=True, show_value=True, frame=False, log_y=False,\n"
            "           log_drop=False, title='', ylabel='', width=8.0, height=5.2, place_key=True)\n"
            "a = A.compute(df, sel)\n"
            "A.fig_bytes(A.make_figure(a), 'png'); A.key_zip_bytes(A.make_figure(a), 'b')\n"
            "A.zip_bytes(df, a, sel, 'd.csv', b'x')\n"
            "print('pyplot' if 'matplotlib.pyplot' in sys.modules else 'clean')\n" % STATS)
    r = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-3000:]
    assert r.stdout.strip().splitlines()[-1] == "clean"


# ------------------------------------------------------------- item 5: one single-column hint
TWELVE = "12 samples do not fit a single column: use the double column."
CROWD = ("In a single column the value labels crowd the neighbouring violin: use the double column, "
         "or untick 'center value'.")


def test_the_single_column_hint_rule_and_words():
    assert ps.single_column_hint("single", 12) == TWELVE
    assert ps.single_column_hint("single", 12, grouped=True) == TWELVE.replace("samples", "violins")
    assert ps.single_column_hint("single", 6, grouped=True) == CROWD
    for quiet in (("double", 30), (None, 30), ("single", 11), ("single", 6)):
        assert ps.single_column_hint(*quiet) == ""
    assert ps.single_column_hint("single", 5, grouped=True) == ""
    assert ps.single_column_hint("single", 6, grouped=True, show_value=False) == ""


def test_the_web_app_shows_the_hint_under_its_size_control():
    df = _frame(groups=["s%02d" % i for i in range(12)])
    sel = _sel(df, size_preset="single")
    assert A.column_hint(A.compute(df, sel), sel) == TWELVE
    assert A.column_hint(A.compute(df, _sel(df)), _sel(df)) == ""
    df = _with_hosts("ABC", ["K12", "B"])
    sel = _sel(df, size_preset="single", subgroup="host", control="K12")
    assert A.column_hint(A.compute(df, sel), sel) == CROWD.replace("center value", "Show value (mean/median)")
    html = str(A.app_ui)
    assert html.index('id="size_preset"') < html.index('id="size_hint"')


# ------------------------------------------------------------- item 6: nothing from the process
def test_a_figure_does_not_depend_on_settings_changed_elsewhere_in_the_process(monkeypatch, tmp_path):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    monkeypatch.setitem(matplotlib.rcParams, "svg.hashsalt", "x")
    df = _frame()

    def files(name):
        out = tmp_path / name
        p = ps.SIZE_PRESETS["double"]
        ps.run(dict(data=df.copy(), value="diameter_mm", out=str(out), formats=["png", "svg"],
                    width=p["width"], height=p["height"], size_scale=p["size_scale"]))
        web = A.make_figure(A.compute(df, _sel(df)))
        got = {f: re.sub(rb"<dc:date>.*?</dc:date>", b"", (out / f).read_bytes())
               for f in sorted(os.listdir(str(out))) if f.endswith((".png", ".svg"))}
        got["web.png"] = A.fig_bytes(web, "png")
        return got
    clean = files("a")
    with matplotlib.rc_context({"figure.dpi": 96, "text.hinting": "none", "text.hinting_factor": 1,
                                "savefig.pad_inches": 0.5, "font.family": ["serif"], "font.size": 20,
                                "axes.linewidth": 3, "axes.facecolor": "0.8", "lines.linewidth": 5}):
        dirty = files("b")
        assert matplotlib.rcParams["figure.dpi"] == 96             # and nothing is left changed
    assert sorted(dirty) == sorted(clean)
    assert [f for f in clean if clean[f] != dirty[f]] == []


# ------------------------------------------------------------- item 7: package or file
def test_the_web_app_finds_the_engine_when_the_folder_was_imported_first():
    import subprocess
    code = ("import sys; sys.path.insert(0, %r)\n"
            "from plaque_stats import legend_key\n"            # caches the FOLDER as `plaque_stats`
            "sys.path.insert(0, %r)\n"
            "import app_py; assert app_py.ps.SIZE_PRESETS\n" % (ROOT, STATS))
    r = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]


# ------------------------------------------------------------- item 8: the apostrophe comes off again
NAMES = ["=WT", "+phage", "-80C stock", "@x", "'=WT", "WT"]


def _saved(tmp_path, name="study.csv"):
    """A study CSV as the writer leaves it, with a numeric column that holds negative numbers."""
    df = pd.DataFrame([{"group": g, "=host": g, "replicate": "p%d" % p, "diameter_mm": 1.0 + .1 * i + .01 * p,
                        "shift": -80 - p} for i, g in enumerate(NAMES) for p in range(3)])
    path = str(tmp_path / name)
    ps.csv_safe(df).to_csv(path, index=False)
    return df, path


def test_saved_names_are_marked_and_read_back_unchanged(tmp_path):
    df, path = _saved(tmp_path)
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    for marked in ("'=WT,", "'+phage,", "'-80C stock,", "'@x,", "''=WT,", "'=host"):
        assert marked in text, marked
    assert "'-80," not in text and "'WT" not in text
    for read in (ps.read_table, lambda p: A.read_upload(p)[0]):
        got = read(path)
        assert list(got.columns) == list(df.columns)
        assert list(got["group"]) == list(df["group"]) and list(got["=host"]) == list(df["group"])
        assert pd.api.types.is_numeric_dtype(got["shift"]) and list(got["shift"]) == list(df["shift"])
    p = str(tmp_path / "s.xlsx")
    pytest.importorskip("openpyxl")
    ps.csv_safe(df).to_excel(p, index=False)
    assert list(ps.read_table(p)["group"]) == list(df["group"])


def test_the_command_line_shows_the_names_as_they_were(tmp_path):
    df, path = _saved(tmp_path)
    res = ps.run(dict(data=path, value="diameter_mm", out=str(tmp_path / "o"), formats=["png"]))
    assert res["order"] == NAMES
    again = ps.read_table(str(tmp_path / "o" / "summary_by_group_diameter_mm.csv"))
    assert list(again["group"]) == NAMES


def test_an_apostrophe_that_marks_nothing_stays():
    for v in ("'hello", "''", "'", "5' end", "'80"):
        assert ps._unmark(v) == v


def test_the_r_app_reads_and_writes_the_same_mark(tmp_path):
    from test_l12_stats2 import _r_eval
    df, path = _saved(tmp_path)
    got = _r_eval(
        'r <- read_plaque_table(%s)$df\n'
        'f <- tempfile(fileext = ".csv"); utils::write.csv(csv_safe(r), f, row.names = FALSE)\n'
        'again <- read_plaque_table(f, "a.csv")$df\n'
        'cat(jsonlite::toJSON(list(group = r$group, names = names(r), again = again$group,\n'
        '                          marked = readLines(f)[c(2, 14)], shift = r$shift), auto_unbox = TRUE), "\\n")\n'
        % json.dumps(path))
    assert got["group"] == list(df["group"]) == got["again"]
    assert got["names"] == list(df.columns)
    assert got["marked"][0].startswith('"\'=WT"') and got["marked"][1].startswith('"\'\'=WT"')
    assert [float(x) for x in got["shift"]] == list(df["shift"])
