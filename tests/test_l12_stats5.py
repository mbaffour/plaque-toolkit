"""Regression tests of the lane "stats5" of the improvement loop 2026-12: the statistics engine at its edges
(how a file is read, options that were accepted but not honoured, what the text says). Synthetic inputs only."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATS = os.path.join(ROOT, "plaque_stats")


def _load_engine():
    """The engine under a name of its own. The other test files import it as `plaque_stats` (the file) or as
    plaque_stats.plaque_stats (the folder as a package); whichever name were cached here, some of them would
    then get the wrong one, depending on the order. sys.path and sys.modules are left as they were."""
    path, had = list(sys.path), "legend_key" in sys.modules
    spec = importlib.util.spec_from_file_location("_l12_stats5_engine", os.path.join(STATS, "plaque_stats.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, STATS)                              # the engine finds its legend_key.py there
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = path
        if not had:
            sys.modules.pop("legend_key", None)
    return mod


ps = _load_engine()

WIDE = os.path.join(STATS, "example_data_wide.csv")
LONG = os.path.join(STATS, "example_data_long.csv")
APP = os.path.join(STATS, "app.R")


def _write(path, text, encoding="utf-8"):
    path.write_bytes(text.encode(encoding))
    return str(path)


def _cli(*argv):
    ps.main([str(a) for a in argv])


def _text(path):
    with open(str(path), encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture(scope="module")
def rscript():
    exe = shutil.which("Rscript")
    if not exe:
        pytest.skip("R not installed")
    pkgs = 'c("shiny","ggplot2","dplyr","tidyr","readr","DT","ggpubr","svglite","jsonlite")'
    ok = subprocess.run([exe, "-e", "q(status = !all(sapply(%s, requireNamespace, quietly = TRUE)))" % pkgs],
                        capture_output=True)
    if ok.returncode != 0:
        pytest.skip("the R app's packages are not installed")
    return exe


def test_this_file_leaves_the_engine_of_the_other_test_files_alone():
    code = ("import sys; sys.path.insert(0, %r)\n"
            "path, mods = list(sys.path), set(sys.modules)\n"
            "import test_l12_stats5 as t; assert t.ps.run_stats\n"
            "assert sys.path == path\n"
            "new = {m for m in set(sys.modules) - mods if m.split('.')[0] in ('plaque_stats', 'legend_key', 'app_py')}\n"
            "assert not new, new\n"
            "sys.path.insert(0, %r); import plaque_stats; assert plaque_stats.read_table\n"
            % (os.path.join(ROOT, "tests"), STATS))
    r = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]


# ------------------------------------------------------------------ stats-1 / stats-x1: thousands
def _table(cells, sep=",", more=None):
    """group, replicate, area and the further columns of `more` ({name: cells}), every cell quoted."""
    more = more or {}
    rows = [sep.join(["group", "replicate", "area"] + list(more))]
    for i, c in enumerate(cells):
        rows.append(sep.join(["AB"[i % 2], "p%d" % (i // 2)] + ['"%s"' % x for x in [c] + [m[i] for m in more.values()]]))
    return "\n".join(rows) + "\n"


REFUSED = "refused"
C3, P3 = ["2,345", "1,876", "1,950", "2,101"], ["2.345", "1.876", "1.950", "2.101"]
C3_INT, P3_INT = ["2,345", "1,876", "150", "2,101"], ["2.345", "1.876", "150", "2.101"]
D, D_INT = [2.345, 1.876, 1.95, 2.101], [2.345, 1.876, 150, 2.101]
COMMAS, POINTS = {"d": ["1,5", "2,5", "1,7", "1,9"]}, {"d": ["0.5", "0.25", "1.5", "2.5"]}
BY_D = "because column 'd' has decimal commas that cannot be thousands (1,5)"
# THE DECISION TABLE (stats-1): what the value column holds x what the other columns hold -> what is read.
# name: (value cells, other columns, comma or tab file: read, words of the note, semicolon file: read, words).
# A whole number without a mark (150) never leads to a reading; every doubt is a refusal.
RULES = {
    # d,ddd and nothing of its own to settle it
    "d,ddd": (C3, {}, REFUSED, "", D, "Decimal commas"),
    "d,ddd and a whole number": (C3_INT, {}, REFUSED, "", D_INT, "Decimal commas"),
    "d,ddd and small whole numbers": (["2,345", "2", "1,876", "3"], {}, REFUSED, "", [2.345, 2, 1.876, 3], "Decimal commas"),
    "d,ddd; another column 1,5": (C3, COMMAS, D, BY_D, D, "Decimal commas"),
    "d,ddd and a whole number; another column 1,5": (C3_INT, COMMAS, D_INT, BY_D, D_INT, "Decimal commas"),
    "d,ddd; another column 1.210,5": (C3, {"d": ["1.210,5", "3", "4", "5"]}, D, "(1.210,5)", D, "Decimal commas"),
    "d,ddd; another column 0.5": (C3, POINTS, REFUSED, "", REFUSED, ""),
    "d,ddd and a whole number; another column 0.5": (C3_INT, POINTS, REFUSED, "", REFUSED, ""),
    "d,ddd; another column 1,234,567": (C3, {"d": ["1,234,567", "3", "4", "5"]}, REFUSED, "", REFUSED, ""),
    "d,ddd; others 1,5 and 0.5": (C3, dict(COMMAS, e=POINTS["d"]), REFUSED, "", REFUSED, ""),
    "d,ddd; others 1,5 and 1,234,567": (C3, dict(COMMAS, e=["1,234,567", "3", "4", "5"]), REFUSED, "", REFUSED, ""),
    "d,ddd; another column d,ddd": (C3, {"d": C3}, REFUSED, "", D, "Decimal commas"),
    "d,ddd; another column d.ddd": (C3, {"d": P3}, REFUSED, "", D, "Decimal commas"),
    "d,ddd; another column whole numbers": (C3, {"d": ["150", "1200", "3", "40"]}, REFUSED, "", D, "Decimal commas"),
    "d,ddd; labels 1,5": (C3, {"plate": COMMAS["d"]}, REFUSED, "", D, "Decimal commas"),
    "d,ddd; a column of text with one 1,5": (C3, {"remark": ["1,5", "ok", "good", "-"]}, REFUSED, "", D, "Decimal commas"),
    "d,ddd and d.ddd": (["2,345", "1.876", "1,950", "150"], {}, REFUSED, "", REFUSED, ""),
    "d,ddd and d.ddd; another column 1,5": (["2,345", "1.876", "1,950", "150"], COMMAS, REFUSED, "", REFUSED, ""),
    # d,ddd and proof in the column
    "d,ddd and 1,234,567": (["1,210", "1,234,567", "950", "870"], {}, [1210, 1234567, 950, 870], "1,210 = 1210",
                            [1210, 1234567, 950, 870], "1,210 = 1210"),
    "d,ddd and 1,210.5": (["1,210", "1,105.25", "950", "870"], {}, [1210, 1105.25, 950, 870], "thousands",
                          [1210, 1105.25, 950, 870], "thousands"),
    "d,ddd and 950.5": (["1,210", "950.5", "-1,105", "87"], {}, [1210, 950.5, -1105, 87], "1,210 = 1210", REFUSED, ""),
    "d,ddd and 0.75": (["1,210", "0.75", "1,105", "87"], {}, [1210, 0.75, 1105, 87], "1,210 = 1210", REFUSED, ""),
    "d,ddd and 1,5": (["2,345", "1,5", "12,25", "950"], {}, [2.345, 1.5, 12.25, 950], "Decimal commas",
                      [2.345, 1.5, 12.25, 950], "Decimal commas"),
    "d,ddd and 0,532": (["1,210", "0,532", "0,611", "0,598"], {}, [1.21, 0.532, 0.611, 0.598], "Decimal commas",
                        [1.21, 0.532, 0.611, 0.598], "Decimal commas"),
    "d,ddd and 1,8263": (["2,345", "1,8263", "1,999", "2,111"], {}, [2.345, 1.8263, 1.999, 2.111], "Decimal commas",
                         [2.345, 1.8263, 1.999, 2.111], "Decimal commas"),
    "d,ddd, 1,5 and 950.5": (["2,345", "1,5", "950.5", "150"], {}, REFUSED, "", REFUSED, ""),
    "d,ddd and 950.5; another column 1,5": (["1,210", "950.5", "1,105", "87"], COMMAS, [1210, 950.5, 1105, 87], "1,210 = 1210",
                                            REFUSED, ""),
    "d,ddd and 1,5; another column 0.5": (["2,345", "1,5", "12,25", "950"], POINTS, [2.345, 1.5, 12.25, 950], "Decimal commas",
                                          [2.345, 1.5, 12.25, 950], "Decimal commas"),
    "1,234,567 alone": (["1,234,567", "950", "870", "990"], {}, [1234567, 950, 870, 990], "thousands",
                        [1234567, 950, 870, 990], "thousands"),
    # d.ddd
    "d.ddd": (P3, {}, D, None, D, "read as decimal points (2.345)"),
    "d.ddd and a whole number": (P3_INT, {}, D_INT, None, REFUSED, ""),
    "d.ddd and a whole number; another column 0.5": (P3_INT, POINTS, D_INT, None, D_INT, "read as decimal points (2.345)"),
    "d.ddd and 2.3": (["2.345", "1.876", "2.3", "150"], {}, [2.345, 1.876, 2.3, 150], None, [2.345, 1.876, 2.3, 150], None),
    "d.ddd; another column 1,5": (P3, COMMAS, REFUSED, "", REFUSED, ""),
    "d.ddd; labels 1,5": (P3, {"plate": COMMAS["d"]}, D, None, REFUSED, ""),
    "d.ddd; others 1,5 and 0.5": (P3, dict(COMMAS, e=POINTS["d"]), D, None, D, "read as decimal points (2.345)"),
    "d.ddd and 950,5": (["1.210", "950,5", "870,2", "990,1"], {}, REFUSED, "", [1210, 950.5, 870.2, 990.1], "1.210 = 1210"),
    "d.ddd and 1.210,5": (["1.210,5", "950", "1.105", "870"], {}, [1210.5, 950, 1105, 870], "thousands",
                          [1210.5, 950, 1105, 870], "thousands"),
    "d.ddd, 950,5 and 0.5": (["1.210", "950,5", "0.5", "990"], {}, REFUSED, "", REFUSED, ""),
}
# one row per file type: (name, delimiter, cells, other columns, what is read, words of the note)
READING = [("%s file, %s" % (word, n), sep, r[0], r[1], r[k], r[k + 1])
           for n, r in RULES.items() for word, sep, k in (("comma", ",", 2), ("tab", "\t", 2), ("semicolon", ";", 4))]


def _read_in_python(path, columns):
    """(values or REFUSED, notes or the refusal) as the command line and as the web app read the file."""
    out = []
    for df in (ps.read_table(path, text_columns="all"), ps.read_table(path)):
        assert "area" in ps.value_columns(df) and "area" in ps.numeric_columns(df)        # always offered
        try:
            d, _ = ps.normalize(df, "group", "area", "replicate", "metric")
            out.append((list(d["value"]), " ".join(ps.data_notes(d))))
        except ps.StatsError as e:
            out.append((REFUSED, e.message))
    assert out[0][0] == out[1][0]
    return out[0]


def _check_reading(got, notes, cells, want, words):
    """What is wrong with one row of the table, or ''."""
    if got != want:
        return "read %s, not %s" % (got, want)
    if want == REFUSED:
        # the column, one or two example cells, and how to write the number instead
        ok = ("The numbers in column 'area' are ambiguous: " in notes and '"%s"' % notes.split('"')[1] in notes
              and notes.split('"')[1] in cells and notes.split('"')[1].replace(",", "").replace(".", "") in notes)
    else:
        ok = (words.lower() in notes.lower()) if words else ("omma" not in notes and "oint" not in notes)
    return "" if ok else "says %r" % notes


@pytest.mark.parametrize("row", READING, ids=[r[0] for r in READING])
def test_stats1_the_decision_table_in_python(row, tmp_path):
    _, sep, cells, more, want, words = row
    path = _write(tmp_path / "t.csv", _table(cells, sep, more))
    assert _check_reading(*_read_in_python(path, more), cells, want, words) == ""


def test_stats1_an_ambiguous_column_stops_only_the_analysis_that_uses_it(tmp_path):
    path = _write(tmp_path / "t.csv", _table(["1,210", "1,105", "1,620", "1,710"], ",", {"other": ["2.5", "2.25", "1.5", "1.75"]}))
    d, _ = ps.normalize(ps.read_table(path, text_columns="all"), "group", "other", "replicate", "metric")
    assert list(d["value"]) == [2.5, 2.25, 1.5, 1.75]
    with pytest.raises(ps.StatsError, match="ambiguous"):
        _cli(path, "--value", "area", "--out", tmp_path / "o")
    assert not (tmp_path / "o").exists()                                   # before any file is written


def test_stats1_a_text_frame_without_a_file_never_guesses(tmp_path):
    """A DataFrame of text has no other columns to ask (read_table() notes them): d,ddd is refused."""
    frame = pd.DataFrame({"group": list("ABAB"), "replicate": ["p0", "p0", "p1", "p1"], "area": C3_INT, "d": COMMAS["d"]})
    with pytest.raises(ps.StatsError, match="ambiguous"):
        ps.normalize(frame, "group", "area", "replicate", "metric")
    assert list(ps.normalize(frame, "group", "d", "replicate", "metric")[0]["value"]) == [1.5, 2.5, 1.7, 1.9]


def test_stats1_text_cells_of_a_workbook_follow_the_same_rules(tmp_path):
    pytest.importorskip("openpyxl")
    for more, want in ((COMMAS, D_INT), ({}, REFUSED), (POINTS, REFUSED)):
        frame = pd.DataFrame(dict({"group": list("ABAB"), "replicate": ["p0", "p0", "p1", "p1"], "area": C3_INT}, **more))
        frame.to_excel(str(tmp_path / "t.xlsx"), index=False)
        assert _read_in_python(str(tmp_path / "t.xlsx"), more)[0] == want


def test_stats1_a_long_value_column_is_decided_from_all_of_it(tmp_path):
    rows = ["group,replicate,metric,value"]
    for g in "AB":
        rows += ['%s,p1,area,"1,210"' % g, '%s,p2,area,"1,105"' % g, "%s,p1,diam,2.34" % g, "%s,p2,diam,2.41" % g]
    raw = ps.read_table(_write(tmp_path / "l.csv", "\n".join(rows)), text_columns="all")
    d, _ = ps.normalize(raw, "group", "area", "replicate", "metric")
    assert list(d["value"]) == [1210, 1105, 1210, 1105]


def test_stats1_the_decision_table_in_python_and_in_the_r_app(rscript, tmp_path):
    """Every row through both readers, each compared with the table; and both say the same."""
    paths = [_write(tmp_path / ("%03d.csv" % i), _table(r[2], r[1], r[3])) for i, r in enumerate(READING)]
    script = tmp_path / "read.R"
    script.write_text(r"""
a <- commandArgs(trailingOnly = TRUE)
suppressMessages(suppressWarnings(source(a[1], chdir = TRUE)))
out <- lapply(a[-1], function(p) tryCatch({
  r <- read_plaque_table(p); stopifnot("area" %in% numeric_cols(r$df))
  d <- tidy_plaque_data(r$df, "group", "replicate", "area")
  list(v = I(d$value), notes = paste(grep("area", r$notes, value = TRUE), collapse = "; "))
}, plaque_data_problem = function(e) list(stop = conditionMessage(e))))
cat(jsonlite::toJSON(out, auto_unbox = TRUE, digits = NA), "\n")
""", encoding="utf-8")
    r = subprocess.run([rscript, str(script), APP] + paths, capture_output=True, text=True, timeout=300, cwd=STATS)
    assert r.returncode == 0, r.stderr[-3000:]
    wrong = []
    for (name, _s, cells, more, want, words), path, res in zip(READING, paths, json.loads(r.stdout.strip().splitlines()[-1])):
        py, said = _read_in_python(path, more)
        r_got, r_said = (REFUSED, res["stop"]) if "stop" in res else (res["v"], res["notes"])
        wrong += ["%s, %s: %s" % (name, who, w) for who, w in (
            ("Python", _check_reading(py, said, cells, want, words)),
            ("R", _check_reading(r_got, r_said, cells, want, words))) if w]
        if want == REFUSED:
            if said != r_said:                                              # word for word
                wrong.append("%s: %r is not %r" % (name, r_said, said))
        elif not all(n.rstrip(".") in r_said for n in said.split(". ") if n and not n.startswith("Decimal commas")):
            wrong.append("%s: %r lacks %r" % (name, r_said, said))
    assert not wrong, "\n".join(wrong)


def test_stats1_following_the_advice_of_a_refusal_ends_in_a_reading(tmp_path):
    """The refusal says how to write the numbers; neither way may lead to another refusal."""
    for name, sep, cells, more, want, _w in READING:
        if want != REFUSED:
            continue
        for decimals in (False, True):
            now = list(cells)
            for _ in range(3):
                got, said = _read_in_python(_write(tmp_path / "t.csv", _table(now, sep, more)), more)
                if got != REFUSED:
                    break
                if not decimals:
                    now = [c.replace(",", "").replace(".", "") if re.match(r"^[+-]?\d+[.,]\d{3}$", c) else c for c in now]
                else:
                    a, b = (",", ".") if "with a decimal point" in said else (".", ",")
                    now = [c.replace(a, b) for c in now]
            assert got != REFUSED, (name, decimals, now, said)


# ------------------------------------------------------------------ stats-2: the replicate column
def _plates(tmp_path, plate="plate", host=False):
    """3 samples x 3 plates x 6 plaques, plate column called `plate`, no true difference."""
    r = np.random.default_rng(11)
    rows = ["sample,%s%s,diameter_mm" % ("host," if host else "", plate)]
    for g in "ABC":
        for h in (("WT", "dA") if host else ("",)):
            for p in range(3):
                shift = r.normal(0, 0.3)
                rows += ["%s,%sp%d,%.3f" % (g, h + "," if host else "", p, 2.5 + shift + r.normal(0, 0.1))
                         for _ in range(6)]
    return _write(tmp_path / "plates.csv", "\n".join(rows) + "\n")


@pytest.mark.parametrize("name", ["Plates", "replicate", "plat"])
@pytest.mark.parametrize("grouped", [False, True])
def test_stats2_a_replicate_column_that_does_not_exist_is_refused(name, grouped, tmp_path):
    path = _plates(tmp_path, host=grouped)
    extra = ["--subgroup", "host"] if grouped else []
    with pytest.raises(ps.StatsError) as e:
        _cli(path, "--group", "sample", "--value", "diameter_mm", "--replicate", name, "--out", tmp_path / "o", *extra)
    assert "replicate column %r not found. Columns: ['diameter_mm'," % name in str(e.value) and "'plate'" in str(e.value)
    assert not (tmp_path / "o").exists()
    if name != "replicate":                           # the same from a library call, for a name somebody chose
        with pytest.raises(ps.StatsError, match="not found"):
            ps.normalize(pd.read_csv(path), "sample", "diameter_mm", name, "metric")


@pytest.mark.parametrize("grouped", [False, True])
def test_stats2_an_unused_plate_column_is_named_with_the_way_to_use_it(grouped, tmp_path, capsys):
    path = _plates(tmp_path, plate="Plate", host=grouped)
    argv = [path, "--group", "sample", "--value", "diameter_mm", "--formats", "png"] + (["--subgroup", "host"] if grouped else [])
    _cli(*argv, "--out", tmp_path / "a")
    console = capsys.readouterr().out
    report = _text(tmp_path / "a" / ("%sreport_diameter_mm.md" % ("grouped_" if grouped else "")))
    note = "The file has a column named 'Plate', which was not used, so single plaques were tested."
    for text in (console, report):
        assert note in text and "--replicate Plate" in text
        assert "no plate/replicate column" not in text and "no replicate/plate column" not in text
    with pytest.raises(ps.StatsError, match="add --replicate Plate"):
        _cli(*argv, "--unit", "replicate", "--out", tmp_path / "b")
    # the test itself is the same as without the column
    d = pd.read_csv(path).drop(columns="Plate")
    d.to_csv(tmp_path / "noplate.csv", index=False)
    _cli(tmp_path / "noplate.csv", *argv[1:], "--out", tmp_path / "c")
    name = "control_comparisons_diameter_mm.csv" if grouped else "pairwise_tests_diameter_mm.csv"
    assert _text(tmp_path / "a" / name) == _text(tmp_path / "c" / name)
    assert "which was not used" not in capsys.readouterr().out
    # and following the advice makes the plate the unit
    _cli(*argv, "--replicate", "Plate", "--out", tmp_path / "d")
    assert "(unit=replicate)" in capsys.readouterr().out.replace("unit=replicate);", "unit=replicate)")


def test_stats2_apps_that_chose_no_replicate_get_no_note(tmp_path):
    raw = pd.read_csv(_plates(tmp_path))
    d, _ = ps.normalize(raw, "sample", "diameter_mm", "__no_replicate__", "metric")
    assert "unused_plate_column" not in d.attrs and d["replicate"].isna().all()


# ------------------------------------------------------------------ stats-3: run_config repeats its run
def _grouped_csv(tmp_path):
    r = np.random.default_rng(3)
    rows = ["phage,host,plate,diameter_mm"]
    for g, m in (("P1", 2.0), ("P2", 1.5)):
        for h, d in (("WT", 0.0), ("dA", 0.5), ("dB", 0.1)):
            for p in range(3):
                shift = r.normal(0, 0.05)
                rows += ["%s,%s,p%d,%.3f" % (g, h, p, r.normal(m + d + shift, 0.2)) for _ in range(6)]
    return _write(tmp_path / "grouped.csv", "\n".join(rows) + "\n")


def _one_column(tmp_path):
    d = pd.read_csv(WIDE)[["group", "diameter_mm"]]           # no plates, one value column
    d.to_csv(tmp_path / "one.csv", index=False)
    return str(tmp_path / "one.csv")


SWITCHES = ["--log-y", "--no-points", "--no-n", "--no-value", "--frame", "--no-stats-table", "--title", "T",
            "--log-y-drop-nonpositive", "--no-legend", "--no-legend-key"]
RUNS = {
    "wide, defaults": (WIDE, ["--value", "diameter_mm"]),
    "wide, every switch": (WIDE, ["--value", "diameter_mm"] + SWITCHES),
    "long": (LONG, ["--value", "turbidity", "--unit", "plaque", "--center", "median", "--error", "ci95"]),
    "one value column, none named": (_one_column, []),
    "wide, tests": (WIDE, ["--value", "area_mm2", "--order", "T7,T4,lambda", "--posthoc", "dunnett", "--control", "T7",
                           "--detect", "0.5", "--equivalence-margin", "0.4", "--palette", "#112233,#445566,#778899"]),
    "grouped": (_grouped_csv, ["--group", "phage", "--subgroup", "host", "--replicate", "plate", "--value", "diameter_mm",
                               "--control", "dA", "--log-y"]),
}


def _outputs(folder):
    """{file: text} of the CSVs, the report and the legend text, without the time of the run."""
    out = {}
    for f in sorted(os.listdir(str(folder))):
        if f.endswith((".csv", ".md", ".txt")):
            out[f] = re.sub(r"_Generated .*? ·", "", _text(os.path.join(str(folder), f)))
        else:
            out[f] = None
    return out


@pytest.mark.parametrize("name", list(RUNS))
def test_stats3_the_written_config_repeats_the_run(name, tmp_path):
    data, argv = RUNS[name]
    data = data if isinstance(data, str) else data(tmp_path)
    _cli(data, *argv, "--formats", "png", "--out", tmp_path / "a")
    cfg = next(f for f in os.listdir(str(tmp_path / "a")) if f.startswith("run_config"))
    _cli(data, "--config", tmp_path / "a" / cfg, "--out", tmp_path / "b")
    assert _outputs(tmp_path / "a") == _outputs(tmp_path / "b")
    a, b = (json.loads(_text(tmp_path / d / cfg)) for d in "ab")
    assert a.pop("out") != b.pop("out")
    assert a == b                                              # every recorded setting too


@pytest.mark.parametrize("data,argv", [(LONG, ["--value", "diameter_mm"]), (_one_column, [])])
def test_stats3_a_config_written_by_an_older_version_can_be_replayed(data, argv, tmp_path):
    data = data if isinstance(data, str) else data(tmp_path)
    _cli(data, *argv, "--formats", "png", "--out", tmp_path / "a")
    p = tmp_path / "a" / "run_config_diameter_mm.json"
    cfg = json.loads(_text(p))
    assert cfg["metric"] == "diameter_mm"                      # the meaning old readers know
    del cfg["metric_column"], cfg["unit_requested"]
    p.write_text(json.dumps(cfg))
    _cli(data, "--config", p, "--out", tmp_path / "b")
    for f in ("omnibus_test_diameter_mm.csv", "pairwise_tests_diameter_mm.csv"):
        assert _text(tmp_path / "a" / f) == _text(tmp_path / "b" / f)


def test_stats3_a_hand_written_config_is_honoured_and_its_unknown_keys_named(tmp_path, capsys):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"value": "diameter_mm", "log_y": True, "show_points": False, "formats": "png",
                               "parametic": "nonparametric", "bogus_key": 1}))
    _cli(WIDE, "--config", cfg, "--title", "typed", "--out", tmp_path / "o")
    got = json.loads(_text(tmp_path / "o" / "run_config_diameter_mm.json"))
    assert (got["log_y"], got["show_points"], got["title"]) == (True, False, "typed")
    assert "bogus_key" not in got and "parametic" not in got
    for text in (capsys.readouterr().out, _text(tmp_path / "o" / "report_diameter_mm.md")):
        assert "keys this program does not know: 'parametic' (did you mean 'parametric'?), 'bogus_key'." in text
    for bad, words in (("{", "not valid JSON"), ("[1]", "one JSON object")):
        cfg.write_text(bad)
        with pytest.raises(ps.StatsError, match=words):
            _cli(WIDE, "--config", cfg)


@pytest.mark.parametrize("folder", ["study.zip", "/proc/none/of/yours", "first"])
def test_stats3_a_replay_writes_to_out_or_the_default_folder_only(folder, tmp_path, monkeypatch, capsys):
    """The desktop bundle names its ZIP in the config (with the ZIP beside it), a colleague's config a path
    that cannot be made here, an earlier run its own folder."""
    monkeypatch.chdir(tmp_path)
    _cli(WIDE, "--value", "diameter_mm", "--formats", "png", "--out", "first")
    before = {f: (tmp_path / "first" / f).read_bytes() for f in os.listdir("first")}
    cfg = json.loads(_text("first/run_config_diameter_mm.json"))
    cfg["out"] = folder
    if folder == "study.zip":                              # as app/study_tab.py writes it
        (tmp_path / "study.zip").write_bytes(b"PK")
        cfg.update({"source": "Plaque Toolkit — Analyze tab", "metric_column": None,
                    "data": "Analyze tab study (in-memory, 9 plaque rows)", "toolkit_version": "1",
                    "figure_size_in": [8, 5], "figure_size_asked_in": [8, 5], "figure_size_note": ""})
    (tmp_path / "c.json").write_text(json.dumps(cfg))
    capsys.readouterr()
    for argv, out in ((["--title", "again"], "plaque_stats_out"), (["--out", "mine"], "mine")):
        _cli(WIDE, "--config", "c.json", *argv)
        said = capsys.readouterr().out
        assert said.count("The output folder in the config file (%s) is not used: the files go to %s" % (folder, out)) == 1
        assert "does not know" not in said
        for f in ("pairwise_tests_diameter_mm.csv", "summary_by_replicate_diameter_mm.csv"):
            assert _text(os.path.join(out, f)) == _text("first/" + f)
    assert {f: (tmp_path / "first" / f).read_bytes() for f in os.listdir("first")} == before
    assert sorted(os.listdir(".")) == sorted({"first", "c.json", "mine", "plaque_stats_out"}
                                             | ({"study.zip"} if folder == "study.zip" else set()))


@pytest.mark.parametrize("grouped", [False, True])
def test_stats3_a_folder_that_cannot_be_made_is_a_plain_message(grouped, tmp_path):
    (tmp_path / "file").write_text("x")
    data = [_grouped_csv(tmp_path), "--group", "phage", "--subgroup", "host", "--replicate", "plate"] if grouped else [WIDE]
    for out in (tmp_path / "file", tmp_path / "file" / "sub"):
        with pytest.raises(ps.StatsError, match="could not make the output folder .*Choose another folder with --out"):
            _cli(*data, "--value", "diameter_mm", "--out", out)


def test_stats3_an_older_config_without_a_value_replays_when_the_metric_column_has_another_name(tmp_path):
    """fb08e94 wrote "metric": "diameter_mm" over the name of the column, and replayed such a config."""
    d = pd.read_csv(LONG)
    d = d[d["metric"] == "diameter_mm"].rename(columns={"metric": "what"})
    d.to_csv(tmp_path / "l.csv", index=False)
    _cli(tmp_path / "l.csv", "--metric", "what", "--formats", "png", "--out", tmp_path / "a")
    cfg = json.loads(_text(tmp_path / "a" / "run_config_diameter_mm.json"))
    del cfg["metric_column"], cfg["unit_requested"]
    (tmp_path / "c.json").write_text(json.dumps(cfg))
    _cli(tmp_path / "l.csv", "--config", tmp_path / "c.json", "--out", tmp_path / "b")
    assert _text(tmp_path / "a" / "pairwise_tests_diameter_mm.csv") == _text(tmp_path / "b" / "pairwise_tests_value.csv")


# ------------------------------------------------------------------ a LONG file is never pooled across metrics
def _long(tmp_path, metric="metric", value="value", more=None, metrics=("diameter_mm", "area_mm2"), name="long.csv"):
    r = np.random.default_rng(8)
    rows = [",".join(["sample", "plate", metric, value] + ([more] if more else []))]
    for g in "AB":
        for p in range(3):
            for k, m in enumerate(metrics):
                rows += ["%s,p%d,%s,%.3f%s" % (g, p, m, r.normal(2 + 3 * k, 0.2), ",b1" if more else "") for _ in range(4)]
    return _write(tmp_path / name, "\n".join(rows) + "\n")


@pytest.mark.parametrize("typed", [True, False])
@pytest.mark.parametrize("grouped", [False, True])
def test_metric_a_name_that_is_no_column_is_refused_with_the_way_to_say_it(typed, grouped, tmp_path):
    path = _long(tmp_path, more="host" if grouped else None)
    argv = [path, "--group", "sample", "--replicate", "plate", "--out", tmp_path / "o"] + (["--subgroup", "host"] if grouped else [])
    for name, hint in (("diameter_mm", "'diameter_mm' is a value of column 'metric': to analyse it pass --value diameter_mm."),
                       ("nonsense", "")):
        (tmp_path / "c.json").write_text(json.dumps({"metric": name}))
        with pytest.raises(ps.StatsError) as e:
            _cli(*argv, *(["--metric", name] if typed else ["--config", tmp_path / "c.json"]))
        msg = str(e.value)
        assert "metric column %r not found. Columns: [" % name in msg and "'metric', 'plate'" in msg and msg.endswith(
            hint or "what each row measures.)")
    assert not (tmp_path / "o").exists()
    with pytest.raises(ps.StatsError, match="'metric' not found"):         # typed, though it is the default
        _cli(WIDE, "--value", "diameter_mm", "--metric", "metric", "--out", tmp_path / "o")
    # the advice works
    _cli(*argv, "--value", "diameter_mm", "--formats", "png")
    summ = pd.read_csv(tmp_path / "o" / ("grouped_summary_diameter_mm.csv" if grouped else "summary_by_group_diameter_mm.csv"))
    assert (summ["n_plaques" if grouped else "n"] == 12).all()


POOLED = {      # what the file looks like: (file options, command-line options, words of the refusal)
    "no metric named": ({}, [], "holds 2 metrics (diameter_mm, area_mm2)"),
    "--value value": ({}, ["--value", "value"], "holds 2 metrics"),
    "the numbers have another name": ({"value": "number"}, ["--value", "number"], "Rename the column 'number' to 'value'"),
    "the only numbers have another name": ({"value": "number"}, [], "Rename the column 'number' to 'value'"),
    "the metric column has another name": ({"metric": "measure"}, [], "Pass --metric measure --value <one of them>"),
    "an unusual name, known metrics": ({"metric": "what is it"}, [], 'Pass --metric "what is it" --value <one of them>'),
    "unknown metrics": ({"metric": "variable", "metrics": ("size", "haze")}, [], "holds 2 metrics (size, haze)"),
    "--metric names a column that is the same everywhere": ({"more": "batch"}, ["--metric", "batch"], "column 'metric' holds 2 metrics"),
    "metrics taken for plates": ({"value": "number"}, ["--replicate", "metric"], "column 'metric' holds 2 metrics"),
}


@pytest.mark.parametrize("name", list(POOLED))
def test_metric_no_route_pools_two_metrics(name, tmp_path):
    opts, argv, words = POOLED[name]
    path = _long(tmp_path, **opts)
    base = [path, "--group", "sample"] + ([] if "--replicate" in argv else ["--replicate", "plate"])
    with pytest.raises(ps.StatsError) as e:
        _cli(*base, *argv, "--out", tmp_path / "o")
    assert words in str(e.value) and not (tmp_path / "o").exists()
    metric = argv[argv.index("--metric") + 1] if "--metric" in argv else None
    value = argv[1] if argv[:1] == ["--value"] else None
    with pytest.raises(ps.StatsError):                                     # the same from a library call
        ps.normalize(pd.read_csv(path), "sample", value, "plate" if "--replicate" not in argv else "metric", metric)


def test_metric_rows_without_a_metric_name_are_not_pooled_with_the_others(tmp_path):
    path = _long(tmp_path, metrics=("diameter_mm", ""))
    argv = [path, "--group", "sample", "--replicate", "plate", "--formats", "png", "--out", tmp_path / "o"]
    with pytest.raises(ps.StatsError, match="24 rows with a value have no name in column 'metric'. Pass --value diameter_mm"):
        _cli(*argv)
    _cli(*argv, "--value", "diameter_mm")
    assert (pd.read_csv(tmp_path / "o" / "summary_by_group_diameter_mm.csv")["n"] == 12).all()


def test_metric_files_with_one_measurement_are_read_as_before(tmp_path):
    for i, (opts, metric, want) in enumerate((
            ({}, None, "diameter_mm"), ({"metric": "measure"}, "measure", "diameter_mm"), ({"metric": "measure"}, "metric", "value"),
            ({"more": "batch"}, None, "diameter_mm"))):
        path = _long(tmp_path, metrics=("diameter_mm",), name="%d.csv" % i, **opts)
        d, got = ps.normalize(ps.read_table(path, text_columns="all"), "sample", None, "plate", metric)
        assert got == want and len(d) == 24
    # a wide file may have columns with such names that number or describe the rows
    w = pd.read_csv(WIDE).assign(measurement=["m%d" % (i % 3) for i in range(len(pd.read_csv(WIDE)))])
    w = w.assign(variable=np.arange(len(w)))
    for metric in ("metric", None, "variable", "area_mm2"):
        d, got = ps.normalize(w.astype(str), "group", "diameter_mm", "replicate", metric)
        assert got == "diameter_mm" and len(d) == len(w)


def test_metric_the_r_app_pools_nothing_either(rscript, tmp_path):
    files = [_long(tmp_path, name="%d.csv" % i, **o) for i, o in enumerate((
        {"value": "number"}, {"metric": "measure"}, {"metric": "what"}, {}, {"metric": "measure", "metrics": ("diameter_mm",)}))]
    script = tmp_path / "p.R"
    script.write_text(r"""
a <- commandArgs(trailingOnly = TRUE)
suppressMessages(suppressWarnings(source(a[1], chdir = TRUE)))
for (i in 2:length(a)) {
  df <- read_plaque_table(a[i])$df
  cat("##", tryCatch(nrow(tidy_plaque_data(df, "sample", "plate", setdiff(c("number", "value"), setdiff(c("number", "value"), names(df))),
                                           "diameter_mm")), plaque_data_problem = conditionMessage), "\n")
}
""", encoding="utf-8")
    r = subprocess.run([rscript, str(script), APP] + files, capture_output=True, text=True, timeout=300, cwd=STATS)
    assert r.returncode == 0, r.stderr[-3000:]
    got = [ln[3:].strip() for ln in r.stdout.splitlines() if ln.startswith("## ")]
    for text, col, rename in zip(got, ("metric", "measure", "what"), ("'number' to 'value'", "'measure' to 'metric'", "'what' to 'metric'")):
        assert text.startswith("Column '%s' holds 2 metrics (diameter_mm, area_mm2)" % col) and "Rename the column %s in" % rename in text
    assert got[3:] == ["24", "24"]


# ------------------------------------------------------------------ stats-4: a file that is not UTF-8
def test_stats4_a_windows_1252_file_keeps_its_names_apart(tmp_path, capsys):
    rows = ["group,replicate,diameter_mm"]
    for g, m in (("phage é", 2.0), ("phage è", 3.0), ("T4", 2.5)):
        rows += ["%s,p%d,%.2f" % (g, p, m + 0.02 * p + 0.01 * i) for p in range(3) for i in range(4)]
    text = "\n".join(rows) + "\n"
    old = _write(tmp_path / "old.csv", text, "cp1252")
    df, info = ps.read_table(old, return_info=True)
    assert list(dict.fromkeys(df["group"])) == ["phage é", "phage è", "T4"]
    assert "read as Windows-1252 text (an Excel CSV)" in info["note"]
    _cli(old, "--value", "diameter_mm", "--formats", "png", "--out", tmp_path / "a")
    assert "Windows-1252" in capsys.readouterr().out and "Windows-1252" in _text(tmp_path / "a" / "report_diameter_mm.md")
    # the same names and numbers as the UTF-8 file, with or without a byte order mark, which gets no note
    for enc in ("utf-8", "utf-8-sig"):
        d2, i2 = ps.read_table(_write(tmp_path / "new.csv", text, enc), return_info=True)
        pd.testing.assert_frame_equal(df, d2)
        assert "1252" not in i2["note"]


def test_stats4_bytes_windows_1252_does_not_define_stay_apart(tmp_path):
    p = tmp_path / "b.csv"
    p.write_bytes(b"group,replicate,d\n" + b"".join(b"x%c,p1,1.%d\n" % (b, i) for i, b in
                                                      enumerate((0x81, 0x8d, 0x8f, 0x90, 0x9d))))
    assert ps.read_table(str(p))["group"].nunique() == 5


# ------------------------------------------------------------------ stats-10: infinite values
@pytest.mark.parametrize("cell", ["inf", "-inf", "1e999", "Infinity"])
def test_stats10_an_infinite_value_is_dropped_and_counted(cell, tmp_path, capsys):
    d = pd.read_csv(WIDE, dtype=str)[["group", "replicate", "diameter_mm"]]
    d.loc[len(d)] = ["T4", "plate1", cell]
    d.to_csv(tmp_path / "inf.csv", index=False)
    _cli(tmp_path / "inf.csv", "--value", "diameter_mm", "--formats", "png", "--out", tmp_path / "a")
    out = capsys.readouterr().out
    assert "1 row dropped: no numeric diameter_mm value (1 not a number, 0 empty)." in out
    assert "identical values" not in _text(tmp_path / "a" / "report_diameter_mm.md")
    _cli(WIDE, "--value", "diameter_mm", "--formats", "png", "--out", tmp_path / "b")
    for f in ("pairwise_tests_diameter_mm.csv", "summary_by_group_diameter_mm.csv"):
        assert _text(tmp_path / "a" / f) == _text(tmp_path / "b" / f)              # as if the cell were empty


def test_stats10_a_frame_with_infinite_values(tmp_path):
    raw = pd.DataFrame({"group": list("AAABBB"), "replicate": ["1", "2", "3"] * 2, "d": [1.0, 1.1, np.inf, 2, 2.1, 2.2]})
    d, _ = ps.normalize(raw, "group", "d", "replicate", "metric")
    assert list(d["value"]) == [1.0, 1.1, 2, 2.1, 2.2] and "(1 not a number, 0 empty)" in ps.data_notes(d)[0]
    with pytest.raises(ps.StatsError, match="1 value is infinite"):          # a frame that skipped normalize()
        ps.run_stats(raw.rename(columns={"d": "value"}), ["A", "B"], "auto", "auto")


# ------------------------------------------------------------------ stats-9: samples without any spread
def _flat_csv(tmp_path, values, host=False):
    """One plate value per plate, 4 plaques each: values = {name: [plate values]}."""
    rows = ["group,%sreplicate,diameter_mm" % ("host," if host else "")]
    for g, vs in values.items():
        rows += ["%s,p%d,%s" % (("G," + g) if host else g, i, v) for i, v in enumerate(vs) for _ in range(4)]
    return _write(tmp_path / "flat.csv", "\n".join(rows) + "\n")


NO_SPREAD = "The test judges a difference by that spread, so its p-value is not meaningful here."


@pytest.mark.parametrize("values", [{"A": [2.0] * 3, "B": [2.1] * 3}, {"A": [2.0] * 3, "B": [2.1] * 3, "C": [2.3] * 3}])
def test_stats9_no_spread_is_said_in_console_report_and_sentence(values, tmp_path, capsys):
    path = _flat_csv(tmp_path, values)
    _cli(path, "--value", "diameter_mm", "--formats", "png", "--equivalence-margin", "0.5", "--out", tmp_path / "a")
    console, report = capsys.readouterr().out, _text(tmp_path / "a" / "report_diameter_mm.md")
    names = "A and B" if len(values) == 2 else "A, B and C"
    for text in (console, report):
        assert "No spread: in %s every plate mean has the same value. %s" % (names, NO_SPREAD) in text
        assert "the equivalence test (TOST) between samples without spread (%s) is not meaningful" % names in text
    sentence = [ln for ln in report.splitlines() if ln.startswith("> ")][0]
    assert sentence.endswith("(Note: this p-value is not meaningful, because no sample has any spread.)")
    assert "- A vs B: TOST p < 0.001 — equivalent within ±0.5 (not meaningful: neither sample has any spread)." in report
    # no number changes: the CSV still says what was computed
    assert pd.read_csv(tmp_path / "a" / "pairwise_tests_diameter_mm.csv")["p_adj"].iloc[0] < 1e-10
    assert pd.read_csv(tmp_path / "a" / "omnibus_test_diameter_mm.csv")["n_warnings"].iloc[0] <= 1


def test_stats9_one_flat_sample_of_two_asks_for_caution(tmp_path):
    df, _ = ps.normalize(pd.read_csv(_flat_csv(tmp_path, {"A": [2.0] * 3, "B": [2.1, 2.3, 2.2]})),
                         "group", "diameter_mm", "replicate", "metric")
    omni, _p, unit, rep = ps.run_stats(df, ["A", "B"], "auto", "auto")
    assert len(omni["no_spread"]) == 1 and "so the p-value rests on the spread of B alone" in omni["no_spread"][0]
    assert "(Note: A has no spread, so treat this p-value with caution.)" in ps.paste_sentence(
        "diameter_mm", ps.group_summary(df, ["A", "B"]), omni, unit, rep)


def test_stats9_grouped_and_ordinary_data(tmp_path, capsys):
    path = _flat_csv(tmp_path, {"WT": [2.0] * 3, "m1": [2.1] * 3, "m2": [2.1, 2.4, 2.2]}, host=True)
    _cli(path, "--value", "diameter_mm", "--subgroup", "host", "--control", "WT", "--formats", "png", "--out", tmp_path / "a")
    console, report = capsys.readouterr().out, _text(tmp_path / "a" / "grouped_report_diameter_mm.md")
    for text in (console, report):
        assert "G, m1 vs WT: No spread: in WT and m1 every plate mean has the same value." in text
        assert "G, m2 vs WT: No spread: in WT every plate mean has the same value, so" in text
    assert "(Note, G, m1: this p-value is not meaningful, because no sample has any spread.)" in report
    _cli(WIDE, "--value", "diameter_mm", "--equivalence-margin", "0.5", "--formats", "png", "--out", tmp_path / "b")
    assert "spread:" not in capsys.readouterr().out and "(Note" not in _text(tmp_path / "b" / "report_diameter_mm.md")


# ------------------------------------------------------------------ stats-5: what grouped mode leaves out
def test_stats5_grouped_mode_names_what_it_leaves_out(tmp_path, capsys):
    rows = ["phage,host,plate,diameter_mm"]
    cells = {"P1": ("WT", "m1", "m2"), "P2": ("m1", "m2"), "P3": ("WT", "m2")}       # P2: no control, P3: no m1
    r = np.random.default_rng(5)
    for g, hosts in cells.items():
        rows += ["%s,%s,p%d,%.3f" % (g, h, p, r.normal(2, 0.2)) for h in hosts for p in range(3) for _ in range(4)]
    rows += ["P4,WT,p1,NA", "P1,m3,p1,NA"]                                          # vanish with their rows
    path = _write(tmp_path / "miss.csv", "\n".join(rows) + "\n")
    _cli(path, "--group", "phage", "--subgroup", "host", "--control", "WT", "--replicate", "plate",
         "--value", "diameter_mm", "--formats", "png", "--out", tmp_path / "a")
    console, report = capsys.readouterr().out, _text(tmp_path / "a" / "grouped_report_diameter_mm.md")
    legend = _text(tmp_path / "a" / "grouped_diameter_mm_legend_text.txt")
    for text in (console, report):
        assert "P2 was not compared: no plates for the control WT." in text
        assert "P3 / m1 was not compared: no plates." in text
        assert "Left out: phage P4, host m3 (no row with a usable value)." in text
    for text in (report, legend):
        assert ("Not compared: P2 (no plates for the control WT), P3 / m1 (no plates). "
                "Left out: phage P4, host m3 (no row with a usable value).") in text
        assert "mean of the 3 plate means" in text and "0 to 3" not in text
    comp = pd.read_csv(tmp_path / "a" / "control_comparisons_diameter_mm.csv")
    assert list(zip(comp["group"], comp["subgroup"])) == [("P1", "m1"), ("P1", "m2"), ("P3", "m2")]


def test_stats5_a_complete_design_gets_no_such_sentence(tmp_path, capsys):
    _cli(_grouped_csv(tmp_path), "--group", "phage", "--subgroup", "host", "--replicate", "plate", "--value", "diameter_mm",
         "--formats", "png", "--out", tmp_path / "a")
    text = capsys.readouterr().out + "".join(v or "" for v in _outputs(tmp_path / "a").values())
    assert "ot compared" not in text and "Left out" not in text


# ------------------------------------------------------------------ stats-15: a log axis is not a log test
@pytest.mark.parametrize("argv,words", [
    ([], "The y axis is logarithmic, but the means and tests are on the untransformed values (arithmetic, not geometric means)."),
    (["--center", "median"], "The y axis is logarithmic, but the medians and tests are on the untransformed values."),
    (["--subgroup", "host"], "The y axis is logarithmic, but the means and tests are on the untransformed values")])
def test_stats15_a_log_axis_is_explained(argv, words, tmp_path):
    data = [_grouped_csv(tmp_path), "--group", "phage", "--replicate", "plate", "--value", "diameter_mm", "--formats", "png"]
    for name, more in (("log", ["--log-y"]), ("lin", [])):
        _cli(*data, *argv, *more, "--out", tmp_path / name)
        texts = [v for k, v in _outputs(tmp_path / name).items() if k.endswith(("_legend_text.txt", ".md"))]
        assert len(texts) == 2
        assert all((words in t) == (name == "log") and ("logarithmic" in t) == (name == "log") for t in texts)
    a, b = _outputs(tmp_path / "log"), _outputs(tmp_path / "lin")
    assert {k: v for k, v in a.items() if k.endswith(".csv")} == {k: v for k, v in b.items() if k.endswith(".csv")}


# ------------------------------------------------------------------ stats-7: digits of small values
def test_stats7_values_from_a_tenth_up_are_written_as_before():
    r = np.random.default_rng(1)
    for cen in list(10 ** r.uniform(-1, 9, 300)) + [0.1, -0.1, -3.456, 200554902.83]:
        half = abs(cen) * 10 ** r.uniform(-6, 0)
        assert ps._value_text(cen, cen - half, cen + half, 3, "sem") == "%.2f ± %.2f" % (cen, (cen + half) - cen)
        assert ps._value_text(cen, cen - half, cen + half, 3, "ci95") == "%.2f (%.2f–%.2f)" % (cen, cen - half, cen + half)
        assert ps._value_text(cen, cen, cen, 3, "none") == ps._short_value(cen) == "%.2f" % cen


@pytest.mark.parametrize("cen,half,want", [
    (0.002, 0.0003, "0.00200 ± 0.00030"), (0.05, 0.02, "0.050 ± 0.020"), (0.0996, 0.05, "0.100 ± 0.050"),
    (-0.0042, 0.0011, "-0.0042 ± 0.0011"), (0.0, 0.004, "0.0000 ± 0.0040"), (0.02, 1e-18, "0.020 ± 0.000"),
    (0.03, 0.4, "0.030 ± 0.400"), (0.01, 0.001, "0.0100 ± 0.0010"), (0.0, 0.0, "0.00")])
def test_stats7_small_values_show_two_significant_digits(cen, half, want):
    hi = cen + half if half > 1e-17 else np.nextafter(cen, 1) if half else cen
    assert ps._value_text(cen, cen - half, hi, 3, "sem") == want


@pytest.mark.parametrize("grouped", [False, True])
def test_stats7_the_sentence_and_the_labels_of_a_small_measure(grouped, tmp_path):
    rows = ["group,host,replicate,od"]
    for g, m in (("A", 0.002), ("B", 0.00004)):
        rows += ["%s,%s,p%d,%.8f" % (("G", g, p, m * (1 + 0.05 * p)) if grouped else (g, "x", p, m * (1 + 0.05 * p)))
                 for p in range(3) for _ in range(3)]
    path = _write(tmp_path / "od.csv", "\n".join(rows) + "\n")
    extra = ["--subgroup", "host"] if grouped else []
    _cli(path, "--value", "od", *extra, "--formats", "svg", "--out", tmp_path / "a")
    kind, fig = ("grouped_report", "grouped") if grouped else ("report", "violin")
    sentence = [ln for ln in _text(tmp_path / "a" / (kind + "_od.md")).splitlines() if ln.startswith("> ")][0]
    svg = _text(tmp_path / "a" / (fig + "_od.svg"))
    assert "0.0021" in sentence and "0.000042" in sentence and "0.00 " not in sentence
    assert ">0.0021<" in svg and ">0.000042<" in svg and ">0.00<" not in svg


# ------------------------------------------------------------------ stats-13: --make-example
def test_stats13_a_filled_in_template_is_never_overwritten(tmp_path, capsys):
    ps.make_example(str(tmp_path))
    assert "wrote example_data_long.csv, example_data_wide.csv, TEMPLATE.csv ->" in capsys.readouterr().out
    tmpl = tmp_path / "TEMPLATE.csv"
    fresh = tmpl.read_bytes()
    mine = fresh + b"SampleC,plate1,2.0,3.1,0.4\n"
    tmpl.write_bytes(mine)
    (tmp_path / "example_data_wide.csv").unlink()
    ps.make_example(str(tmp_path))
    out = capsys.readouterr().out
    assert tmpl.read_bytes() == mine
    assert "wrote example_data_long.csv, example_data_wide.csv ->" in out and "kept TEMPLATE.csv: the file has other content" in out
    assert (tmp_path / "example_data_wide.csv").read_text() == _text(WIDE)
    # Windows line ends are not a change; a removed template is written again
    tmpl.write_bytes(fresh.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    ps.make_example(str(tmp_path))
    assert "kept" not in capsys.readouterr().out
    tmpl.unlink()
    ps.make_example(str(tmp_path))
    assert tmpl.read_bytes() == fresh


def test_stats13_the_launcher_says_so_and_stays_a_dos_file():
    with open(os.path.join(STATS, "Make Example + Template Data.bat"), "rb") as fh:
        raw = fh.read()
    assert b"that you have changed is kept, never overwritten." in raw
    assert raw.count(b"\n") == raw.count(b"\r\n") and raw.decode("ascii")


# ------------------------------------------------------------------ stats-17: metrics that differ in punctuation
def test_stats17_two_metrics_never_write_to_the_same_files(tmp_path, capsys):
    d = pd.read_csv(WIDE)[["group", "replicate", "diameter_mm", "area_mm2"]]
    d.columns = ["group", "replicate", "sig+", "sig-"]
    d.to_csv(tmp_path / "s.csv", index=False)

    def run(metric):
        _cli(tmp_path / "s.csv", "--value=" + metric, "--formats", "png", "--no-stats-table", "--out", tmp_path / "o")
        return set(os.listdir(str(tmp_path / "o"))), capsys.readouterr().out
    first, out = run("sig+")
    assert "summary_by_group_sig_.csv" in first and "are named" not in out                # no collision: as always
    before = _outputs(tmp_path / "o")
    both, out = run("sig-")
    assert "The files of sig- are named ..._sig__2, because" in out
    assert len(both) == 2 * len(first) and {k: _outputs(tmp_path / "o")[k] for k in first} == before
    assert json.loads(_text(tmp_path / "o" / "run_config_sig__2.json"))["metric"] == "sig-"
    assert run("sig-")[0] == run("sig+")[0] == both                                       # a repeat replaces its own
    assert json.loads(_text(tmp_path / "o" / "run_config_sig_.json"))["metric"] == "sig+"


# ------------------------------------------------------------------ stats-19: p just under a threshold
def test_stats19_a_printed_p_is_always_on_the_side_of_its_stars():
    assert ps.fmt_p(0.0499999) == "0.0499999" and ps.stars(0.0499999) == "*"
    assert [ps.fmt_p(p) for p in (0.04996, 0.05, 0.034, 0.0095, 0.5)] == ["0.04996", "0.050", "0.034", "0.009", "0.500"]
    for t in (0.05, 0.01, 0.001):
        for p in [np.nextafter(t, 0), np.nextafter(t, 1), t] + [t * (1 + s * 10.0 ** -k) for k in range(1, 16) for s in (-1, 1)]:
            text = ps.fmt_p(p)
            shown = 0.0 if text.startswith("<") else float(text)
            assert (shown < t) == (p < t), (p, text)


# ------------------------------------------------------------------ perf-5: Tukey, once per pair
@pytest.mark.parametrize("k,unequal", [(2, False), (3, False), (3, True), (12, False), (12, True), (40, True)])
def test_perf5_tukey_is_scipys_bit_for_bit(k, unequal, monkeypatch):
    from scipy import stats as st
    r = np.random.default_rng(5 + k)
    groups = {"g%d" % i: r.normal(1 + 0.03 * i, 0.1, 5 - (i % 3 if unequal else 0)) for i in range(k)}
    groups["single"] = np.array([1.0])                                  # one plate: n/a, as before
    res = st.tukey_hsd(*[v for v in groups.values() if len(v) >= 2])
    cells = []
    real = st.studentized_range.sf
    monkeypatch.setattr(st.studentized_range, "sf", lambda q, *a: (cells.append(np.size(q)), real(q, *a))[1])
    got = ps.tukey(groups)
    assert cells == [k * (k - 1) // 2]                                  # each pair once
    names = list(groups)[:-1]
    for i in range(k):
        for j in range(i + 1, k):
            assert got[(names[i], names[j])] == float(res.pvalue[i, j])
        assert np.isnan(got[(names[i], "single")])
    assert len(got) == (k + 1) * k // 2


def test_perf5_tukey_without_spread_is_scipys_too():
    from scipy import stats as st
    for vals in ([[2.0] * 3, [2.0] * 3, [2.0] * 3], [[2.0] * 3, [2.1] * 3, [2.1] * 3]):
        with np.errstate(all="ignore"):
            want, got = st.tukey_hsd(*vals).pvalue, ps.tukey(dict(zip("ABC", map(np.array, vals))))
        np.testing.assert_array_equal([got[("A", "B")], got[("A", "C")], got[("B", "C")]], [want[0, 1], want[0, 2], want[1, 2]])


# ------------------------------------------------------------------ perf-4: densities are remembered
@pytest.mark.parametrize("log_y", [False, True])
def test_perf4_a_redraw_reuses_the_densities_and_draws_the_same_picture(log_y, tmp_path, monkeypatch):
    from matplotlib import mlab
    from matplotlib.axes import Axes
    raw = ps.read_table(WIDE)
    df, metric = ps.normalize(raw, "group", "diameter_mm", "replicate", "metric")
    g2 = df.assign(subgroup=np.where(df["replicate"] == "plate1", "WT", "m"))
    calls = []
    real = mlab.GaussianKDE.evaluate
    monkeypatch.setattr(mlab.GaussianKDE, "evaluate", lambda self, pts: (calls.append(1), real(self, pts))[1])

    def draw(title, frame=df):
        o = dict(ps.DEFAULTS, title=title, log_y=log_y)
        figs = [ps.plot_violin(frame, ["T4", "T7", "lambda"], o, metric, {}),
                ps.plot_grouped(g2, ["T4", "T7", "lambda"], ["WT", "m"], "WT", o, metric, pd.DataFrame())]
        out = []
        for i, f in enumerate(figs):
            ps.save_figure_file(f, str(tmp_path / ("%d.png" % i)), 80)
            out.append((tmp_path / ("%d.png" % i)).read_bytes())
        return out
    ps._DENSITIES.clear()
    first = draw("a")
    assert len(calls) == 9                                       # 3 samples, 6 cells
    assert draw("a") == first and draw("b") != first and len(calls) == 9
    changed = df.copy()
    changed.loc[0, "value"] += 0.001
    draw("a", changed)
    assert len(calls) == 10                                      # only the sample that changed
    # the picture is the one matplotlib's own violinplot gives
    monkeypatch.setattr(ps, "_violins", lambda ax, d, positions, widths: Axes.violinplot(
        ax, d, positions=positions, widths=widths, showextrema=False))
    assert draw("a") == first


def test_perf4_the_memory_is_bounded(monkeypatch):
    ps._DENSITIES.clear()
    monkeypatch.setattr(ps, "_DENSITIES_MAX", 4)
    for i in range(9):
        ps._density(np.arange(5.0) + i)
    assert len(ps._DENSITIES) == 4
    a = ps._density(np.arange(5.0))
    a["vals"][:] = 0                                             # a caller's copy, not the remembered one
    assert ps._density(np.arange(5.0))["vals"].max() > 0


# ------------------------------------------------------------------ security-1: planted links
def _link(target, path):
    try:
        os.symlink(str(target), str(path))
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let the test make a symbolic link")


@pytest.mark.parametrize("grouped", [False, True])
def test_security1_no_output_is_written_through_a_link_out_of_the_folder(grouped, tmp_path):
    data = [_grouped_csv(tmp_path), "--group", "phage", "--replicate", "plate", "--value", "diameter_mm",
            "--formats", "png,svg"] + (["--subgroup", "host"] if grouped else [])
    _cli(*data, "--out", tmp_path / "ok")
    names = sorted(os.listdir(str(tmp_path / "ok")))                 # every file of a real run
    assert len(names) == (9 if grouped else 15), names
    victim = tmp_path / "victim.txt"
    victim.write_text("mine")
    out = tmp_path / "o"
    for name in names:
        for target in (victim, tmp_path / "not_there.txt"):          # a dangling link would create a file
            out.mkdir()
            _link(target, out / name)
            with pytest.raises(ps.StatsError, match="is a symbolic link out of the output folder"):
                _cli(*data, "--out", out)
            assert victim.read_text() == "mine" and not (tmp_path / "not_there.txt").exists(), name
            assert os.listdir(str(out)) == [name]                    # nothing was written before the stop
            shutil.rmtree(str(out))


def test_security1_links_the_user_made_for_the_folder_still_work(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    _link(real, tmp_path / "o")
    (real / "old.md").write_text("x")
    _link(real / "old.md", real / "report_diameter_mm.md")           # inside the folder
    _cli(WIDE, "--value", "diameter_mm", "--formats", "png", "--out", tmp_path / "o")
    assert (real / "old.md").read_text(encoding="utf-8").startswith("# Plaque statistics report")


def test_security1_make_example_too(tmp_path):
    (tmp_path / "f").mkdir()
    _link(tmp_path / "new.csv", tmp_path / "f" / "TEMPLATE.csv")
    with pytest.raises(ps.StatsError, match="symbolic link"):
        ps.make_example(str(tmp_path / "f"))
    assert not (tmp_path / "new.csv").exists()


# ------------------------------------------------------------------ stats-16 / stats-x2: the two text files
def test_stats16_the_text_files_name_what_is_written_and_where(tmp_path):
    readme = _text(os.path.join(STATS, "results", "README.txt"))
    named = {m.replace("<metric>", "diameter_mm") for m in re.findall(r"^  (\S+?)(?:\.\w+|\.\*)(?= )", readme, re.M)}
    _cli(WIDE, "--value", "diameter_mm", "--formats", "png", "--out", tmp_path / "a")
    assert named == {os.path.splitext(f)[0] for f in os.listdir(str(tmp_path / "a"))}
    _cli(_grouped_csv(tmp_path), "--group", "phage", "--subgroup", "host", "--replicate", "plate", "--value", "diameter_mm",
         "--formats", "png", "--no-legend-key", "--out", tmp_path / "g")
    for f in os.listdir(str(tmp_path / "g")):
        assert os.path.splitext(f)[0].replace("diameter_mm", "<metric>") in readme, f
    start = _text(os.path.join(STATS, "START_HERE.txt"))
    assert "saved in the  results" not in start and "the app's download buttons" in " ".join(start.split())


# ------------------------------------------------------------------ the R app says the same, with the same digits
def _r(rscript, tmp_path, code, *argv):
    """What the R code (app.R loaded, arguments in `a`) leaves in `out`, read back from JSON."""
    script = tmp_path / "s.R"
    script.write_text("a <- commandArgs(trailingOnly = TRUE)\nsuppressMessages(suppressWarnings(source(a[1], chdir = TRUE)))\n"
                      "num <- function(i) as.numeric(strsplit(a[i], ' ')[[1]])\n" + code
                      + "\ncat(jsonlite::toJSON(out, auto_unbox = TRUE, digits = NA, null = 'null'), '\\n')\n", encoding="utf-8")
    r = subprocess.run([rscript, str(script), APP] + [str(x) for x in argv], capture_output=True, text=True, timeout=300, cwd=STATS)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_r_parity_stats7_and_19_digits(rscript, tmp_path):
    r = np.random.default_rng(2)
    cens = [0.002, 0.05, 0.0996, 0.1, 0.0999999, 0.01, 0.00999, -0.0042, 0.02, 0.03, 0.03, 0.0, 0.0, -0.1, 12.345] + list(
        10 ** r.uniform(-7, 6, 200))
    halves = [0.0003, 0.02, 0.05, 0.004, 0.01, 0.001, 0.02, 0.0011, 1e-12, 0.4, 0.01, 0.004, 0.2, 0.02, 1.003] + [
        c * f for c, f in zip(cens[15:], 10 ** r.uniform(-4, 0, 200))]
    ps_ = [0.0499999, 0.04996, 0.05, 0.034, 0.0095, 0.00999999, 0.5, 0.0009, 0.001, 0.0500001, 0.123456] + [
        t * (1 + s * 10.0 ** -k) for t in (0.05, 0.01, 0.001) for k in range(1, 13) for s in (-1, 1)] + list(r.uniform(0.001, 0.999, 200))
    out = _r(rscript, tmp_path, """
cen <- num(2); half <- num(3); p <- num(4)
out <- list(pm = mapply(plus_minus, cen, half), short = vapply(cen, short_value, ""), p = fmt_p(p), p3 = fmt_p3(p), stars = p_stars(p),
            old = sprintf("%.2f \u00b1 %.2f", cen, half), oldp = formatC(p, format = "f", digits = 3), na = plus_minus(0.5, NA))
""", *[" ".join(repr(float(v)) for v in x) for x in (cens, halves, ps_)])
    for c, h, pm, short, old in zip(cens, halves, out["pm"], out["short"], out["old"]):
        nd = ps._decimals(c, h)
        assert pm == "%.*f ± %.*f" % (nd, c, nd, h) and short == ps._short_value(c), (c, h)
        assert ps._value_text(c, c - h, c + h, 3, "sem") == pm or abs(h) < 1e-9 * max(1, abs(c)) or h == 1e-12, (c, h)
        assert abs(c) < 0.1 or pm == old                                       # from 0.1 up as always
    assert out["na"] == "0.50 ± n/a"
    for p, text, p3, star, old in zip(ps_, out["p"], out["p3"], out["stars"], out["oldp"]):
        assert (text, star) == (ps.fmt_p(p), ps.stars(p)), p
        shown = 0.0 if p3.startswith("<") else float(p3)
        assert all((shown < t) == (p < t) for t in (0.05, 0.01, 0.001)), (p, p3)
        if min(abs(p - t) for t in (0.05, 0.01, 0.001)) > 0.0006 and p > 0.001:
            assert text == old and p3 == "%#.3g" % p                           # away from a threshold as always


def test_r_parity_stats15_the_log_axis_sentence(rscript, tmp_path):
    out = _r(rscript, tmp_path, """
cases <- expand.grid(center = c("mean", "median"), unit = c("auto", "plaque"), log_y = c(TRUE, FALSE), stringsAsFactors = FALSE)
out <- lapply(seq_len(nrow(cases)), function(i) c(as.list(cases[i, ]), text = figure_sentence(cases$center[i], "auto", TRUE,
  n_units = c(3, 3), unit = cases$unit[i], log_y = cases$log_y[i])))
out <- c(out, list(list(box = figure_sentence("mean", "auto", FALSE, log_y = TRUE), lin = figure_sentence("mean", "auto", FALSE))))
""")
    said = lambda t: re.findall(r"The y axis is logarithmic, but .*? values(?: \(.*?\))?\.", t)          # noqa: E731
    for case in out[:-1]:
        o = ps._plot_opts(dict(ps.DEFAULTS, center=case["center"], unit=case["unit"], log_y=case["log_y"]))
        want = said(ps.figure_sentence(o, True, [3, 3]))
        assert said(case["text"]) == want and len(want) == case["log_y"]
        assert case["text"].index("Whisker:") < case["text"].index(want[0] if want else "n = plaques") <= case["text"].index("n = plaques")
    assert "The y axis is logarithmic, but the tests are on the untransformed values. n =" in out[-1]["box"]
    assert "logarithmic" not in out[-1]["lin"]


def test_r_parity_stats9_and_7_warning_and_sentence(rscript, tmp_path):
    flat = {"three flat": {"A": [2.0] * 3, "B": [2.1] * 3, "C": [2.3] * 3}, "one of two": {"A": [2.0] * 3, "B": [2.1, 2.3, 2.2]},
            "two flat": {"A": [2.0] * 3, "B": [2.1] * 3}, "one of three": {"A": [2.0] * 3, "B": [2.1, 2.3, 2.2], "C": [2.2, 2.4, 2.1]},
            "small": {"A": [0.002, 0.0021, 0.0023], "B": [0.00004, 0.00005, 0.00004]},
            "small three": {"A": [0.002, 0.0021, 0.0023], "B": [0.00004, 0.00005, 0.00004], "C": [0.5, 0.51, 0.6]}}
    files = []
    for i, v in enumerate(flat.values()):
        (tmp_path / str(i)).mkdir()
        files.append(_flat_csv(tmp_path / str(i), v))
    out = _r(rscript, tmp_path, """
out <- lapply(a[-1], function(f) {
  d <- tidy_plaque_data(read_plaque_table(f)$df, "group", "replicate", "diameter_mm")
  one <- function(center, unit = "auto") {
    st <- plaque_run_stats(d, unit = unit)
    summ <- as.data.frame(d %>% group_by(group) %>% summarise(n = n(), n_plates = n_distinct(replicate), mean = mean(value), sd = sd(value)))
    list(warn = I(grep("^No spread", st$warnings, value = TRUE)), box = omnibus_text(st), p = st$p,
         text = stats_sentence("diameter_mm", summ, st, center_table(d, st$rm, center, "auto", unit), center, "auto"))
  }
  list(mean = one("mean"), median = one("median"), plaque = one("mean", "plaque"))
})
""", *files)
    note = lambda t: re.findall(r" \(Note: .*?\)$", t)                                                   # noqa: E731
    numbers = lambda t: re.findall(r"-?\d+\.\d+ ± \d+\.\d+|\d+\.\d+ \(\d+\.\d+–\d+\.\d+\)", t)        # noqa: E731
    for name, path, got in zip(flat, files, out):
        df, _ = ps.normalize(ps.read_table(path), "group", "diameter_mm", "replicate", "metric")
        order = list(flat[name])
        for how, r in got.items():
            unit = "plaque" if how == "plaque" else "auto"
            omni, _p, u, rep = ps.run_stats(df, order, unit, "auto")
            text = ps.paste_sentence("diameter_mm", ps.group_summary(df, order), omni, u, rep,
                                     {"center": "median" if how == "median" else "mean"})
            if name == "two flat":             # R's t-test gives no p-value here, and says why
                assert r["p"] in (None, "NA") and r["warn"] == [omni["no_spread"][0].replace(
                    "so its p-value is not meaningful here", "so there is no p-value")]
                assert note(r["text"]) == [" (Note: no p-value, because no sample has any spread.)"]
            else:
                assert r["warn"] == omni["no_spread"], (name, how)
                assert note(r["text"]) == note(text), (name, how)
            assert all(w in r["box"] for w in r["warn"])
            if name.startswith("small") and how != "plaque":
                assert numbers(r["text"]) == numbers(text) and len(numbers(text)) == len(order), (name, how)
                assert numbers(text)[0].startswith("0.0021")


# ------------------------------------------------------------------ the refusals in the running R app
SERVER = r"""
Sys.setenv(CFU_PAPER_STYLE = file.path(tempdir(), "none.json"))
app <- shinyApp(ui, server); out <- list()
testServer(app, {
  session$setInputs(order = "", unit = "auto", param = "auto", equal_var = "auto", show_points = TRUE, vfill = "auto", center = "mean",
    error = "auto", show_n = TRUE, frame = FALSE, show_sig = TRUE, annotate = "auto", log_y = FALSE, title = "", ylab = "", xlab = "",
    palette_name = "", palette = "", width = 8, height = 5.2, dpi = 72, place_key = TRUE, font_family = "sans", font_family_custom = "",
    base_size = 14, axis_color = "#33413c", axis_line_width = 0.6)
  seen <- function() lapply(setNames(nm = c("omni", "sentence", "pairwise", "summary_group", "summary_rep", "violin", "key_text", "plot_notes",
                                            "dl_png", "dl_key", "dl_stats", "dl_sumg")), function(o)
    tryCatch({ output[[o]]; "shown" }, validation = function(e) paste("message:", conditionMessage(e)),
             shiny.silent.error = function(e) "empty", error = function(e) paste("ERROR:", conditionMessage(e))))
  for (f in a[-1]) {
    session$setInputs(file = list(datapath = f, name = basename(f)))
    one <- list(status = data_msg()$type, menu = as.character(output$col_pickers$html))
    session$setInputs(group = "group", replicate = "replicate", value = "area", metric = "area")
    one$area <- seen()
    session$setInputs(value = "d", metric = "d"); one$other <- seen()
    one$omni <- tryCatch(output$omni, error = conditionMessage)
    session$setInputs(log_y = TRUE); one$log <- tryCatch(output$key_text, error = conditionMessage); session$setInputs(log_y = FALSE)
    one$lin <- tryCatch(output$key_text, error = conditionMessage)
    session$setInputs(value = "area", metric = "area"); one$again <- seen()
    out[[length(out) + 1]] <<- one
  }
})
"""


def test_the_r_app_shows_the_refusal_in_place_of_every_result_and_goes_on(rscript, tmp_path):
    amb, points = ["1,210", "1,105", "1,620", "1,710"], ["0.5", "0.25", "1.5", "2.5"]
    wide = _write(tmp_path / "wide.csv", _table(amb, ",", {"d": points}))
    unmarked = _write(tmp_path / "long.csv", "group,replicate,metric,value\n" + "".join(
        '%s,p%d,%s,"%s"\n' % ("AB"[i % 2], i // 2, m, c) for m, cells in (("area", amb), ("d", C3)) for i, c in enumerate(cells)))
    pooled = _write(tmp_path / "pooled.csv", "group,replicate,metric,area,d\n" + "".join(
        "%s,p%d,%s,%d.5,%d.25\n" % ("AB"[i % 2], i // 2 % 3, "xy"[i // 6], i + 2, i + 3) for i in range(12)))
    got = _r(rscript, tmp_path, SERVER, wide, unmarked, pooled)
    # the value column is ambiguous: offered, refused by name in every place, and another column works
    text = "message: " + ps._ambiguous_text("area", "comma?", amb[:2])
    results = ("omni", "sentence", "pairwise", "summary_group", "summary_rep", "violin", "key_text", "dl_png", "dl_key", "dl_stats", "dl_sumg")
    w = got[0]
    assert w["status"] == "info" and '<select id="value"' in w["menu"] and '<option value="area" selected>' in w["menu"]
    for state in ("area", "again"):
        assert {o: w[state][o] for o in results} == dict.fromkeys(results, text)
    assert set(w["other"].values()) == {"shown"} and w["omni"].startswith("Welch t-test: p = ")
    log_said = "The y axis is logarithmic, but the means and tests are on the untransformed values (arithmetic, not geometric means)."
    assert log_said in w["log"] and "logarithmic" not in w["lin"]                  # stats-15, in the running app
    # a LONG file: the metric menu, and the same refusal for each of its metrics
    assert '<select id="metric"' in got[1]["menu"]
    for state in ("area", "other"):
        assert got[1][state]["omni"] == "message: " + ps._ambiguous_text("value", "comma?", amb[:2])
    # two metrics under one number column
    assert got[2]["area"]["omni"].startswith("message: Column 'metric' holds 2 metrics (x, y) and 'area' has the numbers of all")
    assert not [v for g in got for s_ in ("area", "other", "again") for v in g[s_].values() if v.startswith("ERROR")]
