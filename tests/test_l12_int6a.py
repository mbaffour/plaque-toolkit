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
ps = ST._engine()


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
    for enc in ("utf-8", "utf-8-sig"):
        assert _load(tab, pick, _write(tmp_path / "u.csv", text, enc)) == ""
        assert [s["group"] for s in tab._samples] == ["phage é", "phage è"]
    # the five bytes Windows-1252 leaves undefined stay apart too
    (tmp_path / "x.csv").write_bytes(b"group,replicate,diameter_mm\nT\x81,p1,1.5\nT\x8d,p1,2.5\n")
    _load(tab, pick, tmp_path / "x.csv")
    assert len({s["group"] for s in tab._samples}) == 2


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
