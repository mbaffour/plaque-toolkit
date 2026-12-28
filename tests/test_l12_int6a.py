"""Regression tests of the integration lane "int6a" of the improvement loop 2026-12: the desktop Analyze tab
and the browser app beside the repaired statistics engine. Synthetic inputs and the shipped example only."""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")
pytest.importorskip("scipy")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATS = os.path.join(ROOT, "plaque_stats")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog  # noqa: E402

from app import study_tab as ST            # noqa: E402

WIDE = os.path.join(STATS, "example_data_wide.csv")


class _Engine:
    """The tab's engine, looked up when a test runs. Importing it here, while pytest still collects, would
    settle under which name (package or file) the other test files get theirs."""
    def __getattr__(self, name):
        if name.startswith("_"):               # pytest looks for its fixture marks on every name of this file
            raise AttributeError(name)
        return getattr(ST._engine(), name)


ps = _Engine()


def _by_path(name, *path):
    """A module under a name of its own (tests/ and the two app_py.py have names other tests import too)."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T5 = _by_path("_l12_int6a_stats5", "tests", "test_l12_stats5.py")     # the decision table, not a copy of it
REFUSED = T5.REFUSED


def _write(path, text, encoding="utf-8"):
    path.write_bytes(text.encode(encoding))
    return str(path)


def _text(path):
    with open(str(path), encoding="utf-8") as fh:
        return fh.read()


def _cli(*argv):
    ps.main([str(a) for a in argv])


@pytest.fixture
def tab(qtbot):
    t = ST.StudyTab()
    qtbot.addWidget(t)
    yield t
    t._dirty = False


@pytest.fixture
def pick(monkeypatch):
    """The answers of the file dialogs and of "Which column is the diameter?" (what was offered is kept)."""
    a = {"file": None, "column": None, "offered": []}
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *_a, **_k: (a["file"], "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(lambda *_a, **_k: ([a["file"]], "")))

    def item(_parent, _title, _text, names, *_a):
        a["offered"].append(list(names))
        return (a["column"], True) if a["column"] else ("", False)
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(item))
    monkeypatch.setattr(ST._SampleDialog, "exec", lambda d: QDialog.Accepted)
    monkeypatch.setattr(ST._AssignDialog, "exec", lambda d: QDialog.Accepted)
    return a


def _load(tab, pick, path):
    pick["file"] = str(path)
    tab._dirty = False
    tab.load_study_btn.click()
    return tab.err.text()


def _add(tab, pick, path):
    tab._samples, tab._plates = [], []; tab._refresh_tree()
    pick["file"] = str(path)
    tab.add_csv_btn.click()
    return tab.err.text()


def _values(tab, key):
    """{(sample, plate): values} of the tab."""
    return {(p["group"], p["replicate"]): list(p[key]) for p in tab._plates if p[key]}


# ------------------------------------------------------------------ 1: the tab reads a file as the engine does
def _command_line(path, column):
    """({(sample, plate): values} or REFUSED, the notes or the refusal) of the command line's reader."""
    try:
        d, _ = ps.normalize(ps.read_table(path, text_columns="all"), "group", column,
                            "replicate", "metric")
    except ps.StatsError as e:
        return REFUSED, e.message
    return {k: list(v) for k, v in d.groupby(["group", "replicate"])["value"]}, " ".join(ps.data_notes(d))


def _table(row):
    """The row's file of the decision table; its value column is one the tab knows."""
    _name, sep, cells, more, _want, _words = row
    return T5._table(cells, sep, more).replace("area", "Area_mm2", 1)


@pytest.mark.parametrize("row", T5.READING, ids=[r[0] for r in T5.READING])
def test_1_every_row_of_the_decision_table_loads_as_on_the_command_line(row, tab, pick, tmp_path):
    want, words = row[4], row[5]
    path = _write(tmp_path / "t.csv", _table(row))
    cli, said = _command_line(path, "Area_mm2")
    if want != REFUSED:                                    # the table itself is the oracle
        assert cli == {("A", "p0"): want[0:1], ("B", "p0"): want[1:2], ("A", "p1"): want[2:3], ("B", "p1"): want[3:4]}
    tab._samples, tab._plates = [{"group": "before", "subgroup": ""}], []
    err = _load(tab, pick, path)
    if want == REFUSED:
        assert cli == REFUSED and err == "Not loaded: t.csv. " + said      # the engine's sentence, whole
        assert "in column 'Area_mm2' are ambiguous" in err                 # as the file writes the name
        assert [s["group"] for s in tab._samples] == ["before"]            # the study on screen stays
    elif min(want) <= 0:                                   # -1,105 is no plaque size: the tab's own rule
        assert "Area_mm2 '-1,105' (zero or negative)" in err.replace("area_mm2", "Area_mm2") and len(tab._plates) == 0
    else:
        assert _values(tab, "area") == cli
        note = [n for n in re.split(r"(?<=\.) (?=[A-Z])", said) if n and not n.startswith("Decimal commas")]
        assert err == (" ".join(["Loaded 2 sample(s) · 4 plate(s) from t.csv."] + note) if note else "")


ROWS = {r[0]: r for r in T5.READING}


@pytest.mark.parametrize("name", ["comma file, d,ddd", "comma file, d,ddd and 1,234,567", "tab file, d,ddd; another column 1,5",
                                  "semicolon file, d.ddd and a whole number", "semicolon file, d,ddd and 1,5"])
@pytest.mark.parametrize("button", ["add_csv_btn", "assign_btn"])
def test_1_add_csv_and_import_read_alike(name, button, tab, pick, tmp_path):
    """The numbers as the diameter; the area column of the same file is held to the same rule."""
    text = _table(ROWS[name])
    for column, key in (("Diameter_mm", "diam"), ("Area_mm2", "area")):
        body = text.replace("Area_mm2", column)
        if key == "area":                                  # beside an ordinary diameter column (whole numbers)
            sep = ROWS[name][1]
            head, *rest = body.splitlines()
            body = "\n".join([head + sep + "diameter_mm"] + [ln + sep + "2" for ln in rest]) + "\n"
        path = _write(tmp_path / "t.csv", body)
        cli, said = _command_line(path, column)
        tab._samples, tab._plates = [], []; tab._refresh_tree()
        pick["file"] = path
        getattr(tab, button).click()
        if cli == REFUSED:
            assert tab.err.text() == "t.csv: %s Skipped." % said and tab._plates == []
        else:
            assert _values(tab, key) == cli
            assert ("thousands" in said) == ("thousands" in tab.err.text())
            assert ("because column 'd' has decimal commas" in said) == ("because column 'd'" in tab.err.text())


def test_1_this_file_leaves_the_engine_of_the_other_test_files_alone(tmp_path):
    """Collected first, it must not decide what `import plaque_stats` gives the files after it."""
    other = _write(tmp_path / "test_other.py", "import sys\nsys.path.insert(0, %r)\nimport plaque_stats as ps\n\n\n"
                   "def test_it():\n    assert ps.fmt_p(0.5)\n" % STATS)
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q",
                        os.path.abspath(__file__), other, "-k", "test_it"], capture_output=True, text=True, timeout=300,
                       cwd=ROOT)
    assert "1 passed" in r.stdout, r.stdout[-2000:]


def test_1_a_column_chosen_by_hand_is_offered_and_refused_by_its_name(tab, pick, tmp_path):
    path = _write(tmp_path / "t.csv", 'group,plaque size\nA,"1,210"\nB,"1,105"\n')
    pick["column"] = "plaque size"
    err = _add(tab, pick, path)
    assert pick["offered"] == [["plaque size"]] and tab._plates == []
    assert "The numbers in column 'plaque size' are ambiguous: \"1,210\" and \"1,105\"" in err


def test_1_a_long_file_is_judged_by_its_whole_value_column(tab, pick, tmp_path):
    rows = ["group,replicate,metric,value"]
    for g in "AB":
        rows += ['%s,p1,area_mm2,"1,210"' % g, "%s,p1,diameter_mm,2.34" % g]
    path = _write(tmp_path / "l.csv", "\n".join(rows) + "\n")
    for read in (_load, _add):
        err = read(tab, pick, path)
        assert _values(tab, "area") == {("A", "p1"): [1210.0], ("B", "p1"): [1210.0]}
        assert _values(tab, "diam") == {("A", "p1"): [2.34], ("B", "p1"): [2.34]}
        assert "Commas in 'value' were read as thousands separators (1,210 = 1210)." in err
    path = _write(tmp_path / "l.csv", "\n".join(r.replace("2.34", "2") for r in rows) + "\n")
    for read in (_load, _add):
        assert "in column 'value' are ambiguous" in read(tab, pick, path)


def test_1_a_windows_1252_file_keeps_its_names_apart(tab, pick, tmp_path):
    text = "group,replicate,diameter_mm\nphage é,p1,1.5\nphage è,p1,2.5\n"
    path = _write(tmp_path / "w.csv", text, "cp1252")
    note = ps.read_table(path, return_info=True)[1]["note"]
    engine = "not UTF-8, so read as Windows-1252 text (an Excel CSV): check names with accents or symbols"
    assert engine in note
    for read in (_load, _add):
        err = read(tab, pick, path)
        assert [s["group"] for s in tab._samples] == ["phage é", "phage è"]
        assert "w.csv is " + engine in err and err.startswith(("Loaded 2 sample(s)", "Added 2 samples"))
    assert "w.csv has no QC_FLAG column" in err                # what Add CSV says of every such file is not lost
    for enc in ("utf-8", "utf-8-sig"):
        assert _load(tab, pick, _write(tmp_path / "u.csv", text, enc)) == ""
        assert [s["group"] for s in tab._samples] == ["phage é", "phage è"]
    # the five bytes Windows-1252 leaves undefined stay apart too
    (tmp_path / "x.csv").write_bytes(b"group,replicate,diameter_mm\nT\x81,p1,1.5\nT\x8d,p1,2.5\n")
    _load(tab, pick, tmp_path / "x.csv")
    assert len({s["group"] for s in tab._samples}) == 2


@pytest.mark.parametrize("cell", ["inf", "1e999"])
def test_1_an_infinite_size_is_refused_as_not_a_number(cell, tab, pick, tmp_path):
    path = _write(tmp_path / "i.csv", "group,replicate,diameter_mm\nA,p1,1.5\nA,p1,%s\nB,p1,2\n" % cell)
    assert "line 3: diameter_mm '%s' (not a number)" % cell in _load(tab, pick, path) and tab._plates == []
    assert _add(tab, pick, path) == "i.csv: 1 cell(s) of 'diameter_mm' are not numbers. Skipped."


def _long(tmp_path, metrics, metric="metric", sample=True, value="value"):
    """2 samples (or none named) x 3 plates x 4 plaques, every plaque measured once per metric."""
    r = np.random.default_rng(8)
    rows = [",".join((["group"] if sample else []) + ["replicate", metric, value])]
    for g in ("AB" if sample else "A"):
        for p in range(3):
            for k, m in enumerate(metrics):
                rows += [("%s," % g if sample else "") + "p%d,%s,%.2f" % (p, m, r.normal(2 + 3 * k, .2)) for _ in range(4)]
    return _write(tmp_path / "long.csv", "\n".join(rows) + "\n")


def test_1_add_csv_of_a_long_file_without_a_sample_column_does_not_pool_its_metrics(tab, pick, tmp_path):
    """`value` was offered as the diameter: 24 "diameters" from 12 plaques, half of them areas."""
    pick["column"] = "value"
    path = _long(tmp_path, ("diameter_mm", "area_mm2"), sample=False)
    want = pd.read_csv(path)
    assert _add(tab, pick, path) == "" and pick["offered"] == []
    for key, metric in (("diam", "diameter_mm"), ("area", "area_mm2")):
        assert sum(_values(tab, key).values(), []) == list(want["value"][want["metric"] == metric])
    # a metric column with another name, or with metrics nobody knows: refused, in the tab's own words
    for metrics, column in ((("diameter_mm", "area_mm2"), "measure"), (("size", "haze"), "metric")):
        err = _add(tab, pick, _long(tmp_path, metrics, column, sample=False))
        assert tab._plates == [] and "--" not in err
        assert ("Column '%s' holds 2 metrics (%s) and 'value' has the numbers of all of them; pooling them would mix "
                "units. Keep only the rows of one of them in the file." % (column, ", ".join(metrics))) in err
    # one measurement under any name is read as before; a file of areas has no diameter
    _add(tab, pick, _long(tmp_path, ("size",), "measure", sample=False))
    assert len(sum(_values(tab, "diam").values(), [])) == 12
    err = _add(tab, pick, _long(tmp_path, ("area_mm2",), sample=False))
    assert "is a long file without a diameter metric (metrics: area_mm2)" in err and tab._plates == []


def test_1_the_light_build_reads_as_before(tab, pick, tmp_path, monkeypatch):
    """No SciPy, so no engine: files still load (compiling a study works there)."""
    def none():
        raise ImportError("No module named 'scipy'")
    monkeypatch.setattr(ST, "_engine", none)
    monkeypatch.setattr(ST, "_stats_available", lambda: False)
    path = _write(tmp_path / "t.csv", 'group,replicate,diameter_mm\nA,p1,"2,5"\nB,p1,1.25\n')
    for read in (_load, _add):
        assert read(tab, pick, path) == ""
        assert _values(tab, "diam") == {("A", "p1"): [2.5], ("B", "p1"): [1.25]}


@pytest.mark.parametrize("light", [False, True], ids=["full build", "Light build"])
@pytest.mark.parametrize("button", ["add_csv_btn", "assign_btn"])
def test_1_a_long_file_without_a_scale_says_so(button, light, tab, pick, tmp_path, monkeypatch):
    """The names diameter_mm and area_mm2 with empty values: "without a diameter metric (metrics: diameter_mm, ..."."""
    if light:
        def none():
            raise ImportError("No module named 'scipy'")
        monkeypatch.setattr(ST, "_engine", none)
        monkeypatch.setattr(ST, "_stats_available", lambda: False)

    def said(rows, head="group,replicate,metric,value"):
        tab._samples, tab._plates = [], []; tab._refresh_tree()
        pick["file"] = _write(tmp_path / "long_noscale.csv", "\n".join([head] + rows) + "\n")
        getattr(tab, button).click()
        return tab.err.text()

    def rows(d="", a="", groups="AB"):
        return ["%s,p1,%s" % (g, m) for g in groups for m in ("diameter_mm,%s" % d, "area_mm2,%s" % a) for _ in range(2)]
    sentence = ("long_noscale.csv · %s: no millimetre sizes in this plate (it was measured without a scale). Set the dish or "
                "use the Ruler on the Measure tab and save it again. Skipped.")
    err = said(rows())
    assert tab._plates == [] and "without a diameter metric" not in err
    assert sentence % "A · p1" in err and sentence % "B · p1" in err
    err = said(rows(a="3.1"))                                  # areas, but no diameter was written
    assert tab._plates == [] and sentence % "A · p1" in err and "without a diameter metric" not in err
    err = said(rows(groups="A"))                               # one sample
    assert tab._plates == [] and "no millimetre sizes in this" in err and "without a diameter metric" not in err
    # one plate of two has a scale: it is added
    err = said(rows("2.1", "3.4", "A") + rows(groups="B"))
    assert _values(tab, "diam") == {("A", "p1"): [2.1, 2.1]} and sentence % "B · p1" in err
    # no diameter rows at all: the other sentence, with values and without
    for value in ("3.1", ""):
        err = said(["%s,p1,area_mm2,%s" % (g, value) for g in "AB"])
        assert err == "long_noscale.csv is a long file without a diameter metric (metrics: area_mm2). Skipped."
        assert tab._plates == []


def test_1_loading_a_file_first_does_not_freeze_the_window_with_scipy(tmp_path):
    """perf-3: the engine's rules need SciPy; it is loaded in a worker when the background has not done it."""
    code = r'''
import sys, threading
sys.path.insert(0, %r)
WHERE = {}
class Spy:
    def find_spec(self, name, path=None, target=None):
        WHERE.setdefault(name, threading.current_thread() is threading.main_thread())
sys.meta_path.insert(0, Spy())
from PySide6.QtWidgets import QApplication, QFileDialog
from app import study_tab, warm_imports
app = QApplication([])
for load in ("_load_study", "_add_csvs", "_import_assign", "_try_example")[%d:][:1]:
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (%r, ""))
    QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([%r], ""))
    study_tab._AssignDialog.exec = lambda d: 0
    t = study_tab.StudyTab()
    assert "scipy.stats" not in sys.modules
    getattr(t, load)()
    assert WHERE["scipy.stats"] is False and warm_imports.ready(), load
    assert t._plates or load == "_import_assign", t.err.text()
print("FINE")
'''
    for i in range(4):
        r = subprocess.run([sys.executable, "-B", "-c", code % (ROOT, i, WIDE, WIDE)], capture_output=True, text=True,
                           env=dict(os.environ, HOME=str(tmp_path)), cwd=str(tmp_path), timeout=300)
        assert "FINE" in r.stdout, r.stdout + r.stderr


# ------------------------------------------------------------------ 2: the ZIP's run_config repeats its run
def _choose(combo, data):
    combo.setCurrentIndex(combo.findData(data))


def _set_up(tab, kind):
    """A study and the choices of one bundle; the metric's column."""
    if kind == "grouped":
        r = np.random.default_rng(3)
        rows = [("P%d" % g, h, "p%d" % p, "%.3f" % r.normal(1 + g + d, .2), "x.csv") for g in (1, 2)
                for h, d in (("WT", 0), ("dA", .5), ("dB", .1)) for p in range(3) for _ in range(6)]
        tab._load_frame(pd.DataFrame(rows, columns=["group", "subgroup", "replicate", "diameter_mm", "source"]))
    else:
        tab._load_frame(ST._read_text_table(WIDE), "example")
    if kind == "every choice":
        tab._samples.reverse()                 # another order of the samples
        _choose(tab.metric_sel, "area")
        _choose(tab.unit_sel, "plaque")
        _choose(tab.var_sel, "no")
        _choose(tab.center_sel, "median")
        tab.title_in.setText("T")
    if kind == "Dunnett":
        tab._refresh_mode()
        _choose(tab.cmp_to_sel, "T7")
        assert tab.cmp_to_sel.currentData() == "T7"
    if kind == "grouped":
        tab._refresh_mode()
        tab.control_sel.setCurrentText("dA")
    return "area_mm2" if kind == "every choice" else "diameter_mm"


@pytest.mark.parametrize("kind", ["as it opens", "every choice", "Dunnett", "grouped"])
def test_2_the_config_of_a_bundle_repeats_it_on_the_command_line(kind, tab, tmp_path, monkeypatch, capsys):
    col = _set_up(tab, kind)
    tab._analyse()
    assert tab.err.text() == ""
    tab._write_everything(str(tmp_path / "study.zip"))
    bundle = tmp_path / "bundle"
    zipfile.ZipFile(str(tmp_path / "study.zip")).extractall(str(bundle))
    cfg = json.loads(_text(bundle / ("run_config_%s.json" % col)))
    assert "out" not in cfg                                   # it held the name of the ZIP
    assert cfg["source"] == "Plaque Toolkit — Analyze tab" and "study.zip" not in json.dumps(cfg)
    results = sorted(f for f in os.listdir(str(bundle)) if f.endswith("_%s.csv" % col))
    assert results == (["control_comparisons_diameter_mm.csv", "grouped_summary_diameter_mm.csv"] if kind == "grouped" else
                       ["%s_%s.csv" % (n, col) for n in ("omnibus_test", "pairwise_tests", "summary_by_group",
                                                         "summary_by_replicate")])
    for data in ("compiled_wide.csv", "compiled_long.csv", "study.csv"):
        os.makedirs(str(tmp_path / data))
        monkeypatch.chdir(tmp_path / data)
        capsys.readouterr()
        _cli(bundle / data, "--config", bundle / ("run_config_%s.json" % col))
        console = capsys.readouterr().out
        assert "output folder in the config file" not in console and "Not used" not in console
        for f in results:
            assert _text(os.path.join("plaque_stats_out", f)) == _text(bundle / f), (data, f)


# ------------------------------------------------------------------ 3: no spread, unused plate column on screen
@pytest.fixture(scope="module")
def web():
    pytest.importorskip("shiny")
    path = list(sys.path)
    sys.path.insert(0, STATS)                                 # it imports the engine by its file name
    try:
        return _by_path("_l12_int6a_web", "plaque_stats", "app_py.py")
    finally:
        sys.path[:] = path


def _web_sel(web, df, **kw):
    d = web.picker_defaults(df)
    s = dict(group=d["group"], value=d["value"], replicate=d["replicate"], subgroup=web.NONE, control=None,
             order=web.group_levels(df, d["group"]), compare="all", unit="auto", parametric="auto", equal_var="auto",
             center="mean", error="auto", violin_fill="auto", brackets="auto", palette_name="", palette_custom="",
             show_points=True, show_n=True, show_value=True, frame=False, log_y=False, log_drop=False, title="",
             ylabel="", width=8.0, height=5.2, place_key=True)
    s.update(kw)
    return s


def _flat(tmp_path, values, host=None):
    """One value per plate, three plaques each; `host`: {sample: 2nd factor}."""
    rows = ["group,%sreplicate,diameter_mm" % ("subgroup," if host else "")]
    for g, vals in values.items():
        for p, v in enumerate(vals):
            rows += ["%s,%sp%d,%s" % (g.split("/")[0], g.split("/")[1] + "," if host else "", p, v)] * 3
    return _write(tmp_path / "flat.csv", "\n".join(rows) + "\n")


FLAT = {"all flat": ({"A": [2.0] * 3, "B": [2.1] * 3, "C": [2.3] * 3}, "its p-value is not meaningful here"),
        "one of two flat": ({"A": [2.0] * 3, "B": [2.1, 2.3, 2.2]}, "the p-value rests on the spread of B alone")}


@pytest.mark.parametrize("name", list(FLAT))
def test_3_no_spread_is_a_warning_on_both_screens_and_said_once(name, tab, web, tmp_path):
    values, words = FLAT[name]
    path = _flat(tmp_path, values)
    # the desktop tab
    tab._load_frame(ST._read_text_table(path))
    tab._analyse()
    omni = tab._last[1]["omni"]
    text = omni["no_spread"][0]
    assert words in text and text in omni["notes"] and text not in omni["warnings"]       # as the engine keeps it
    assert "⚠ " + text in tab.warn_lbl.text().splitlines() and not tab.warn_lbl.isHidden()
    report = tab.report.toPlainText()
    assert "⚠ " + text in report.splitlines() and "Note: No spread" not in report and report.count(text) == 1
    assert "No spread" not in tab.caution_lbl.text()
    # the files keep the engine's count of its own warnings
    tab._write_everything(str(tmp_path / "z.zip"))
    with zipfile.ZipFile(str(tmp_path / "z.zip")) as z:
        csv = pd.read_csv(io.BytesIO(z.read("omnibus_test_diameter_mm.csv")))
        assert int(csv["n_warnings"][0]) == len(omni["warnings"])
        assert "⚠️ **%s**" % text in z.read("report_diameter_mm.md").decode("utf-8")
    # the browser app
    df, info = web.read_upload(path)
    a = web.compute(df, _web_sel(web, df), info)
    assert a["warnings"].count(text) == 1 and not any("No spread" in n for n in a["notes"])


def test_3_no_spread_in_grouped_mode_and_none_in_ordinary_data(tab, web, tmp_path):
    path = _flat(tmp_path, {"P1/WT": [2.0] * 3, "P1/dA": [2.5] * 3}, host=True)
    tab._load_frame(ST._read_text_table(path))
    tab._analyse()
    assert tab.warn_lbl.text().count("⚠ P1, dA vs WT: No spread:") == 1
    df, info = web.read_upload(path)
    a = web.compute(df, _web_sel(web, df, subgroup="subgroup", control="WT"), info)
    assert sum("No spread" in w for w in a["warnings"]) == 1 and not any("No spread" in n for n in a["notes"])
    tab._load_frame(ST._read_text_table(WIDE))
    tab._analyse()
    df, info = web.read_upload(WIDE)
    a = web.compute(df, _web_sel(web, df), info)
    for shown in (tab.warn_lbl.text(), tab.report.toPlainText(), " ".join(a["warnings"] + a["notes"])):
        assert "No spread" not in shown


@pytest.mark.parametrize("column", ["Plate", "replicate"])
def test_3_the_browser_app_names_a_plate_column_that_is_not_used(column, web, tmp_path):
    d = pd.read_csv(WIDE).rename(columns={"replicate": column})
    path = str(tmp_path / "p.csv")
    d.assign(host=["WT", "dA"] * (len(d) // 2) + ["WT"] * (len(d) % 2)).to_csv(path, index=False)
    df, info = web.read_upload(path)
    note = ("The file has a column named '%s', which was not used, so single plaques were tested. If it says which plate "
            "each plaque is on, choose it as the Replicate (plate) column: the plate is then the statistical unit." % column)
    for more in ({}, {"subgroup": "host", "control": "WT"}):
        sel = _web_sel(web, df, replicate=web.NONE, **more)
        a = web.compute(df, sel, info)
        assert a["unit"] == "plaque" and a["notes"].count(note) == 1
        assert "--" not in " ".join(a["notes"] + a["warnings"]) and "Add a 'replicate'" not in " ".join(a["warnings"])
        # nothing to say: the column is used, the plaque was chosen on purpose, there is no such column
        for quiet, table in ((dict(sel, replicate=column), df), (dict(sel, unit="plaque"), df),
                             (sel, df.drop(columns=column))):
            assert not any("which was not used" in n for n in web.compute(table, quiet, info)["notes"])
        with pytest.raises(web.ps.StatsError) as e:
            web.compute(df, dict(sel, unit="replicate"), info)
        assert "'%s': choose it as the Replicate (plate) column" % column in web.message_of(e.value)
    # the plate column taken for something else is not "unused"
    a = web.compute(df, _web_sel(web, df, replicate=web.NONE, group=column, order=web.group_levels(df, column)), info)
    assert not any("which was not used" in n for n in a["notes"])


# ------------------------------------------------------------------ 9: a label column of a WIDE file is no metric column
def _wide(tmp_path, column, levels, value="diameter_mm", name="wide.csv"):
    """2 samples x 3 plates x 8 plaques, one number each; `column` labels every plaque with one of `levels`."""
    r = np.random.default_rng(5)
    rows = ["sample,plate,%s,%s" % (column, value)]
    for g in "AB":
        for p in range(3):
            rows += ["%s,p%d,%s,%.3f" % (g, p, levels[i % len(levels)], r.normal(2, .2)) for i in range(8)]
    return _write(tmp_path / name, "\n".join(rows) + "\n")


LABELS = {      # the re-verifier's two files, and other ways to write them
    "class": ("class", ("turbidity", "clear")),
    "method": ("method", ("diameter_mm", "area_mm2")),
    "measured by": ("measure", ("diameter_mm", "area_mm2")),
}
LONG_FILES = {  # (metric column, its names, number column, command-line options): refused by whatever route
    "value, a column of any name": ("what", ("diameter_mm", "area_mm2"), "value", []),
    "value, one known name": ("class", ("turbidity", "clear"), "value", []),
    "Value and Metric": ("Metric", ("diameter_mm", "area_mm2"), "Value", []),
    "a column called metric": ("metric", ("size", "haze"), "diameter_mm", ["--value", "diameter_mm"]),
    "the column --metric names": ("what", ("diameter_mm", "area_mm2"), "number", ["--value", "number", "--metric", "what"]),
    "a usual name": ("parameter", ("size", "haze"), "value", ["--value", "value"]),
}


@pytest.mark.parametrize("name", list(LABELS))
def test_9_a_label_column_of_a_wide_file_is_not_a_metric_column(name, tab, web, pick, tmp_path):
    column, levels = LABELS[name]
    path = _wide(tmp_path, column, levels)
    whole = pd.read_csv(path)
    # the command line: the numbers of the same file without that column
    whole.drop(columns=column).to_csv(tmp_path / "without.csv", index=False)
    for data, out in ((path, "a"), (tmp_path / "without.csv", "b")):
        _cli(data, "--group", "sample", "--replicate", "plate", "--value", "diameter_mm", "--formats", "png", "--out", tmp_path / out)
    for f in ("omnibus_test", "pairwise_tests", "summary_by_group", "summary_by_replicate"):
        assert _text(tmp_path / "a" / (f + "_diameter_mm.csv")) == _text(tmp_path / "b" / (f + "_diameter_mm.csv"))
    assert list(pd.read_csv(tmp_path / "a" / "summary_by_group_diameter_mm.csv")["n"]) == [24, 24]
    # the browser app and the desktop tab
    df, info = web.read_upload(path)
    assert len(web.compute(df, _web_sel(web, df), info)["d"]) == 48
    assert _add(tab, pick, path) == "" and sum(len(p["diam"]) for p in tab._plates) == 48


@pytest.mark.parametrize("name", list(LONG_FILES))
def test_9_a_long_file_is_still_refused_by_every_route(name, tmp_path):
    column, levels, value, argv = LONG_FILES[name]
    path = _wide(tmp_path, column, levels, value)
    with pytest.raises(ps.StatsError, match="holds 2 metrics \\(%s\\)" % ", ".join(levels)):
        _cli(path, "--group", "sample", "--replicate", "plate", *argv, "--out", tmp_path / "o")
    assert not (tmp_path / "o").exists()


def test_9_the_r_app_decides_alike(tmp_path):
    exe = shutil.which("Rscript")
    if not exe:
        pytest.skip("R not installed")
    pkgs = 'c("shiny","ggplot2","dplyr","tidyr","readr","DT","ggpubr","svglite","jsonlite")'
    if subprocess.run([exe, "-e", "q(status = !all(sapply(%s, requireNamespace, quietly = TRUE)))" % pkgs],
                      capture_output=True).returncode:
        pytest.skip("the R app's packages are not installed")
    long_files = [v[:3] for v in LONG_FILES.values() if v[2] != "number"]       # the R app has no --metric
    files = [(c, lev, "diameter_mm") for c, lev in LABELS.values()] + long_files
    paths = [_wide(tmp_path, *f, name="%d.csv" % i) for i, f in enumerate(files)]
    (tmp_path / "p.R").write_text(r"""
a <- commandArgs(trailingOnly = TRUE)
suppressMessages(suppressWarnings(source(a[1], chdir = TRUE)))
for (p in a[-1]) {
  df <- read_plaque_table(p)$df
  v <- intersect(c("diameter_mm", "value", "Value"), names(df))[1]
  cat("##", tryCatch(nrow(tidy_plaque_data(df, "sample", "plate", v)), plaque_data_problem = conditionMessage), "\n")
}
""", encoding="utf-8")
    r = subprocess.run([exe, str(tmp_path / "p.R"), os.path.join(STATS, "app.R")] + paths, capture_output=True, text=True,
                       timeout=300, cwd=STATS)
    assert r.returncode == 0, r.stderr[-3000:]
    got = [ln[3:].strip() for ln in r.stdout.splitlines() if ln.startswith("## ")]
    assert got[:len(LABELS)] == ["48"] * len(LABELS)
    for text, (column, levels, _v) in zip(got[len(LABELS):], long_files):
        if column != "Metric":                               # (a real LONG layout: its metric menu picks the rows)
            assert text.startswith("Column '%s' holds 2 metrics (%s)" % (column, ", ".join(levels))), text


# ------------------------------------------------------------------ 9, repair: which column says what the rows measure
DM, TC, SH, AB = ("diameter_mm", "area_mm2"), ("turbidity", "clear"), ("size", "haze"), ("a", "b")
# The whole rule, row by row: {(what happens, why): [(label column, its values, number column), ...]}.
# "refused": by the name of the label column; "analysed": every number is used; "picked": the rows of one metric.
DECISIONS = {
    ("refused", "a long file whose number column does not say what it holds"): [
        ("measurement", DM, "number"), ("parameter", DM, "number"), ("variable", DM, "number"), ("measure", DM, "number"),
        ("quantity", DM, "number"), ("metrics", DM, "number"), ("what", DM, "number"), ("assay", DM, "number"),
        ("measurement", DM, "result"), ("variable", DM, "value_mm"), ("what", ("diameter_pxl", "area_pxl"), "size"),
        ("what", ("Diameter_MM", "AREA_MM2"), "Number"), ("what", DM, "account"), ("what", DM, "titled")],
    ("refused", "the same, beside a column called value"): [
        ("measurement", DM, "value"), ("parameter", DM, "value"), ("variable", DM, "value"), ("measure", DM, "value"),
        ("quantity", DM, "value"), ("metrics", DM, "value"), ("what", DM, "value"), ("assay", DM, "Value")],
    ("refused", "one measurement of the toolkit among the values is enough"): [
        ("what", ("diameter_mm", "mean_grey"), "number"), ("type", ("perimeter", "area_mm2"), "reading"),
        ("class", TC, "value"), ("class", TC, "Value"), ("class", TC, "number"), ("class", TC, "size_mm")],
    ("refused", "a usual name for the metric column, metrics nobody knows"): [
        ("parameter", SH, "value"), ("variable", SH, "number"), ("measurement", ("length", "width"), "result"),
        ("quantity", ("Diameter (mm)", "Area (mm2)"), "number"), ("measure", ("mean", "max"), "size_mm")],
    ("refused", "the price: a usual name that holds ordinary labels"): [
        ("parameter", ("low", "high"), "value"), ("parameter", ("low", "high"), "number"),
        ("variable", ("treated", "untreated"), "size_mm"), ("parameter", ("low", "high"), "radius_mm")],
    ("refused", "a column called metric, whatever the number column is called"): [
        ("metric", SH, "diameter_mm"), ("metric", DM, "number"), ("Metric", DM, "number"), ("metric", AB, "count")],
    ("picked", "metric and value: the long layout, one metric is chosen"): [
        ("metric", DM, "value"), ("Metric", DM, "Value"), ("METRIC", DM, "value")],
    ("analysed", "a wide file: the number column names what it holds"): [
        ("class", TC, "diameter_mm"), ("class", TC, "Diameter_MM"), ("class", TC, "Diameter (mm)"), ("class", TC, "diameter"),
        ("class", TC, "mean_diameter_mm"), ("class", TC, "diam_mm"), ("class", TC, "mean_diam_mm"), ("class", TC, "diam_px"),
        ("class", TC, "area_mm2"), ("class", TC, "area_pxl"), ("class", TC, "hull area"), ("class", TC, "PlaqueArea_mm2"),
        ("variable", ("low", "high"), "areas_mm2"), ("class", TC, "turbidity"),
        ("class", TC, "count"), ("class", TC, "plaque_counts"), ("class", TC, "PFU/mL"), ("class", TC, "log10_titre"),
        ("type", TC, "diameter_mm"), ("variable", TC, "diameter_mm"), ("variable", ("turbidity", "haze"), "diameter_mm"),
        ("parameter", ("low", "high"), "diameter_mm"), ("parameter", ("low", "high"), "diam_mm"),
        ("measure", ("x", "y"), "diameter_mm"), ("quantity", AB, "count"), ("variable", ("treated", "untreated"), "titer")],
    ("analysed", "a label that could be no metric, beside any number column"): [
        ("class", ("turbid", "clear"), "number"), ("class", ("small", "large"), "value"), ("medium", ("LB", "TB"), "value"),
        ("method", ("manual", "automatic"), "result")],
    ("analysed", "one measurement only, or labels that are numbers"): [
        ("measurement", ("diameter_mm",), "number"), ("what", ("diameter_mm",), "value"), ("variable", ("only",), "value"),
        ("measurement", ("1", "2"), "value"), ("measurement", ("1", "2"), "number")],
    ("analysed", "the limit: nothing in the file tells these long files from the wide and labelled ones above"): [
        ("method", DM, "diameter_mm"), ("measure", DM, "diameter_mm"), ("type", ("area_mm2", "diameter_mm"), "diameter_mm"),
        ("type", ("diameter", "area"), "value"), ("readout", ("Diameter (mm)", "Area (mm2)"), "number"), ("assay", SH, "value"),
        ("what", ("mean_diameter_mm", "max_diameter_mm"), "number")],
}
ROWS_9 = [(want, *row) for (want, _why), rows in DECISIONS.items() for row in rows]


def _decision_file(folder, i):
    return _wide(folder, *ROWS_9[i][1:], name="%d.csv" % i)


def _as_decided(i, n, said):
    """Row i of the table against (rows used, or None; the refusal)."""
    want, column, levels, value = ROWS_9[i]
    if want == "refused":
        assert n is None and re.match("(\\[error\\] )?[Cc]olumn '%s' holds 2 metrics \\(%s\\) and '%s' has the numbers of all of them;" % (
            column, re.escape(", ".join(levels)), re.escape(value)), said), (ROWS_9[i], n, said)
    else:
        assert n == (24 if want == "picked" else 48), (ROWS_9[i], n, said)


def test_9_the_decision_table_has_every_kind_of_row():
    assert len(ROWS_9) >= 60 and len(set(ROWS_9)) == len(ROWS_9)


@pytest.mark.parametrize("i", range(len(ROWS_9)), ids=["%s: %s = %s, %s" % (w, c, "/".join(lv), v) for w, c, lv, v in ROWS_9])
def test_9_which_column_says_what_the_rows_measure(i, tmp_path):
    want, _column, levels, value = ROWS_9[i]
    df = ps.read_table(_decision_file(tmp_path, i), text_columns=("sample", "plate"))
    # the column named, and found by itself where it is the only one; a long layout needs its metric named
    for asked in (("diameter_mm",) if want == "picked" else (value,) if levels[0] == "1" else (value, None)):
        try:
            n, said = len(ps.normalize(df, "sample", asked, "plate", "metric")[0]), ""
        except ps.StatsError as e:
            n, said = None, str(e)
        _as_decided(i, n, said)


@pytest.fixture(scope="module")
def rscript():
    exe = shutil.which("Rscript")
    if not exe:
        pytest.skip("R not installed")
    pkgs = 'c("shiny","ggplot2","dplyr","tidyr","readr","DT","ggpubr","svglite","jsonlite")'
    if subprocess.run([exe, "-e", "q(status = !all(sapply(%s, requireNamespace, quietly = TRUE)))" % pkgs],
                      capture_output=True).returncode:
        pytest.skip("the R app's packages are not installed")
    return exe


def _r_reads(rscript, folder, files):
    """[(rows used or None, the refusal)] of the R app for [(path, number column)]."""
    (folder / "jobs.json").write_text(json.dumps([list(f) for f in files]), encoding="utf-8")
    (folder / "t.R").write_text(r"""
a <- commandArgs(trailingOnly = TRUE)
suppressMessages(suppressWarnings(source(a[1], chdir = TRUE)))
for (j in jsonlite::fromJSON(a[2], simplifyVector = FALSE)) {
  df <- read_plaque_table(j[[1]])$df
  cat("##", tryCatch(nrow(tidy_plaque_data(df, "sample", "plate", j[[2]], "diameter_mm")), plaque_data_problem = conditionMessage), "\n")
}
""", encoding="utf-8")
    r = subprocess.run([rscript, str(folder / "t.R"), os.path.join(STATS, "app.R"), str(folder / "jobs.json")],
                       capture_output=True, text=True, timeout=600, cwd=STATS)
    assert r.returncode == 0, r.stderr[-3000:]
    got = [ln[3:].strip() for ln in r.stdout.splitlines() if ln.startswith("## ")]
    assert len(got) == len(files)
    return [(int(g), "") if g.isdigit() else (None, g) for g in got]


def test_9_the_r_app_follows_the_same_table(rscript, tmp_path):
    for i, got in enumerate(_r_reads(rscript, tmp_path, [(_decision_file(tmp_path, i), ROWS_9[i][3]) for i in range(len(ROWS_9))])):
        _as_decided(i, *got)


def test_9_the_refusal_gives_ways_out_that_work(rscript, tmp_path):
    """A long file: the columns get the names of the long layout. A label column: the sentence names the change that
    frees the file (another name for a column that holds diameter_mm would not)."""
    argv = ["--group", "sample", "--replicate", "plate", "--formats", "png", "--out", tmp_path / "o"]
    path = _wide(tmp_path, "what", DM, "number")
    text = _text(path)
    renamed = _write(tmp_path / "value.csv", text.replace("what,number", "what,value"))
    both = _write(tmp_path / "both.csv", text.replace("what,number", "metric,value"))
    named = _write(tmp_path / "named.csv", text.replace("what,number", "what,diameter_mm"))
    with pytest.raises(ps.StatsError) as e:
        _cli(path, *argv)
    assert not (tmp_path / "o").exists()
    assert "Rename the column 'number' to 'value' and pass --metric what --value <one of them>. (If 'what'" in str(e.value)
    end = ("(If 'what' is not what the rows measure, name the column 'number' after the one measurement it holds, "
           "such as diameter_mm, area_mm2 or count.)")
    assert str(e.value).endswith(end)
    _cli(renamed, *argv, "--metric", "what", "--value", "area_mm2")
    assert list(pd.read_csv(tmp_path / "o" / "summary_by_group_area_mm2.csv")["n"]) == [12, 12]
    _cli(named, *argv)
    assert list(pd.read_csv(tmp_path / "o" / "summary_by_group_diameter_mm.csv")["n"]) == [24, 24]
    # a usual name with labels nobody knows: another name for the label column is enough
    path = _wide(tmp_path, "parameter", ("low", "high"), "number", name="p.csv")
    with pytest.raises(ps.StatsError) as e:
        _cli(path, *argv)
    assert str(e.value).endswith("(If 'parameter' is not what the rows measure, rename it.)")
    dose = _write(tmp_path / "dose.csv", _text(path).replace("parameter", "dose"))
    _cli(dose, *argv)
    assert list(pd.read_csv(tmp_path / "o" / "summary_by_group_number.csv")["n"]) == [24, 24]
    # the R app
    got = _r_reads(rscript, tmp_path, [(str(tmp_path / "wide.csv"), "number"), (both, None), (named, "diameter_mm"),
                                       (path, "number"), (dose, "number")])
    assert "Rename the column 'number' to 'value' and 'what' to 'metric' in the file, load it again" in got[0][1]
    assert got[0][1].endswith(end) and got[3][1].endswith("(If 'parameter' is not what the rows measure, rename it.)")
    assert [g[0] for g in got] == [None, 24, 48, None, 48]


@pytest.mark.parametrize("button", ["add_csv_btn", "assign_btn"])
def test_9_the_tab_refuses_a_long_file_whose_number_column_was_chosen(button, tab, pick, tmp_path):
    for i, row in enumerate(ROWS_9):
        if row[0] != "refused" or row[3] != "number":
            continue
        tab._samples, tab._plates = [], []; tab._refresh_tree()
        pick["file"], pick["column"] = _decision_file(tmp_path, i), "number"
        getattr(tab, button).click()
        said = tab.err.text()
        assert tab._plates == [] and "Column '%s' holds 2 metrics (%s)" % (row[1], ", ".join(row[2])) in said, said
        assert "Keep only the rows of one of them in the file. (If '%s' is not" % row[1] in said and "--" not in said


# ------------------------------------------------------------------ 10: two diameters of a long file are not one
@pytest.mark.parametrize("kind,metrics", [
    ("diameter", ("mean_diameter_mm", "max_diameter_mm")), ("area", ("Area (mm2)", "hull_area_mm2")),
    ("diameter", ("diameter_mm", "area_mm2", "max_diameter_mm"))])
def test_10_two_diameters_or_areas_of_a_long_file_are_refused_by_name(kind, metrics, tab, pick, tmp_path):
    """Load study took 48 diameters from 24 plaques, mean and maximum together."""
    path = _long(tmp_path, metrics)
    names = [m for m in metrics if kind in m.lower()]
    words = ("The long file has 2 %s metrics (%s), and they would be analysed as one. Keep only the rows of the one you "
             "want in the file and load it again." % (kind, ", ".join(names)))
    tab._samples, tab._plates = [{"group": "before", "subgroup": ""}], []
    assert _load(tab, pick, path) == "Not loaded: long.csv. " + words
    assert [s["group"] for s in tab._samples] == ["before"]             # the study on screen stays
    assert _add(tab, pick, path) == "long.csv: %s Skipped." % words and tab._plates == []
    pick["file"] = path
    tab.assign_btn.click()
    assert tab.err.text() == "long.csv: %s Skipped." % words and tab._plates == []
    # following the advice loads the one that was kept, plaque for plaque
    d = pd.read_csv(path)
    d = d[~d["metric"].isin(names[1:])]
    d.to_csv(path, index=False)
    for read in (_load, _add):
        if read is _load or kind == "diameter":
            assert read(tab, pick, path) == ""
            got = _values(tab, "diam" if kind == "diameter" else "area")
            assert sum(got.values(), []) == list(d["value"][d["metric"] == names[0]]) and len(got) == 6


def test_10_files_with_one_of_each_load_as_before(tab, pick, tmp_path):
    # other units, other measurements, one name in two spellings, a second name without any number
    path = _long(tmp_path, ("diameter_mm", "area_mm2", "diameter_px", "turbidity"))
    d = pd.read_csv(path)
    d.loc[d.index[-1], "metric"] = "Turbidity"
    spelled = d.assign(metric=[m.replace("diameter_mm", "Diameter_MM") if i % 2 else m for i, m in enumerate(d["metric"])])
    empty = pd.concat([d, pd.DataFrame({"group": ["A"], "replicate": ["p0"], "metric": ["max_diameter_mm"], "value": [""]})])
    for table in (d, spelled, empty):
        table.to_csv(path, index=False)
        for read in (_load, _add):
            assert read(tab, pick, path) == ""
            assert [len(sum(_values(tab, k).values(), [])) for k in ("diam", "area")] == [24, 24]
    # the tab's own Long export comes back
    tab._load_frame(ST._read_text_table(WIDE))
    before = _values(tab, "diam"), _values(tab, "area")
    ST._write_csv(tab._long_frame(), path)
    assert _load(tab, pick, path) == "" and (_values(tab, "diam"), _values(tab, "area")) == before
