"""L12 docs lane: packaging and doc-consistency checks."""
import ast
import glob
import html
import os
import re
import shutil
import subprocess
import sys

import pytest

try:
    import tomllib                      # Python 3.11+
except ImportError:
    import tomli as tomllib             # installed with pytest below 3.11

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def _toml(rel):
    return tomllib.loads(_read(rel))


def _setup_py_modules():
    for node in ast.walk(ast.parse(_read("setup.py"))):
        if isinstance(node, ast.keyword) and node.arg == "py_modules":
            return ast.literal_eval(node.value)
    raise AssertionError("setup.py has no py_modules")


def _local_imports(rel):
    """Every repo-local module a file imports, at any depth (functions and try blocks too)."""
    local = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ROOT, "*.py"))}
    local |= {"plaque_stats", "app", "precise"}
    found = set()
    for node in ast.walk(ast.parse(_read(rel))):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = ([node.module + "." + a.name for a in node.names]
                     if node.module == "plaque_stats" else [node.module])
        else:
            continue
        for name in names:
            parts = name.split(".")
            if parts[0] not in local:
                continue
            found.add(".".join(parts[:2]) if parts[0] == "plaque_stats" else parts[0])
    return found


def test_d2_every_local_import_of_a_packaged_module_is_packaged():
    packaged = _toml("pyproject.toml")["tool"]["setuptools"]["py-modules"]
    missing = []
    for mod in packaged:
        for dep in _local_imports(mod.replace(".", "/") + ".py"):
            # `import legend_key` is plaque_turbidity's fallback for running inside plaque_stats/
            if dep != "legend_key" and dep not in packaged:
                missing.append("%s imports %s" % (mod, dep))
    assert missing == []
    assert sorted(_setup_py_modules()) == sorted(packaged)


def _copy_tree_for_build(tmp_path):
    src = tmp_path / "src"
    (src / "plaque_stats").mkdir(parents=True)
    for p in glob.glob(os.path.join(ROOT, "*.py")) + [os.path.join(ROOT, n) for n in
                                                     ("pyproject.toml", "README.md")]:
        shutil.copy(p, str(src))
    for p in glob.glob(os.path.join(ROOT, "plaque_stats", "*.py")):
        shutil.copy(p, str(src / "plaque_stats"))
    return src


def test_d2_built_modules_can_make_a_legend_key(tmp_path):
    """Build what setup.py lists into a temp folder and make a key using only that folder."""
    pytest.importorskip("setuptools")          # often absent on 3.12; the list test still guards
    src = _copy_tree_for_build(tmp_path)
    lib = tmp_path / "lib"
    subprocess.check_call([sys.executable, "-B", "setup.py", "-q", "build_py", "--build-lib", str(lib)],
                          cwd=str(src))
    empty = tmp_path / "empty"
    empty.mkdir()
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import plaque_turbidity as t\n"
            "lk = t._legend_key_module(); assert lk is not None, 'no legend_key'\n"
            "print(lk.__file__)\n"
            "print(lk.text_starter(lk.make_key([lk.entry('T4', '#000000', kind='line')])))\n")
    out = subprocess.check_output([sys.executable, "-I", "-B", "-c", code, str(lib)],
                                  cwd=str(empty), universal_newlines=True)
    assert str(lib) in out.splitlines()[0]
    assert "T4" in out


def test_d13_stats_package_lists_its_guide():
    files = _toml("plaque_stats/pyproject.toml")["tool"]["setuptools"]["data-files"]["share/plaque_stats"]
    assert "GUIDE.html" in files
    for name in files:
        assert os.path.isfile(os.path.join(ROOT, "plaque_stats", name))


def test_d1_documented_source_installs_include_scipy():
    assert re.search(r"(?m)^\s*- scipy>=", _read("environment.yml"))
    req = _read("requirements.txt")
    assert re.search(r"(?m)^scipy>=", req) and re.search(r"(?m)^PySide6", req)
    desktop = _toml("pyproject.toml")["project"]["optional-dependencies"]["desktop"]
    assert {d.split(">")[0] for d in desktop} == {"PySide6", "scipy"}
    assert "'desktop': [%s]" % ", ".join(repr(d) for d in desktop) in _read("setup.py")


def _plain(rel):
    text = html.unescape(_read(rel)) if rel.endswith(".html") else _read(rel)
    return " ".join(re.sub(r"(?m)^\s*> ", " ", text).split())


def test_d3_documented_auto_rule_matches_the_engine():
    src = _read("plaque_stats/plaque_stats.py")
    min_plates = re.search(r"use_param = True if min_n < (\d+) else bool\(all_normal\)", src).group(1)
    alpha = re.search(r"sw_thr = ([\d.]+) / sw_m", src).group(1)
    levene = re.search(r"lev_unequal = .*levene_p < ([\d.]+)", src).group(1)
    rule = ("A rank-based test is chosen only when every sample has at least %s plates and "
            "Shapiro–Wilk rejects normality (smallest p < %s / m, m = samples tested); Levene's test "
            "at %s only chooses classic ANOVA + Tukey HSD or Welch's ANOVA + Games-Howell, never a "
            "rank test." % (min_plates, alpha, levene))
    for rel in ("docs/USER_GUIDE.md", "docs/METHODS_TEMPLATE.md", "docs/PUBLICATION.md",
                "docs/PUBLISHING_CHECKLIST.md", "docs/VALIDATION_GUIDE.md", "docs/guide.html",
                "plaque_stats/README.md"):
        assert rule in _plain(rel), rel
        assert not re.search(r"(Wilk (or|\+) Levene|Levene fails|either fails)", _plain(rel)), rel


def test_d3_the_engine_follows_that_rule():
    """8 plates, normal but very unequal spread -> parametric; 8 plates, skewed -> rank.
    A pin, not a regression test. Run in a subprocess: the flat `plaque_stats` module must not
    meet the `plaque_stats` folder other tests import in the same process."""
    code = """
import sys; sys.path.insert(0, sys.argv[1])
import numpy as np, pandas as pd, plaque_stats as ps
def run(samples):
    df = pd.DataFrame([{"group": g, "replicate": "%s%d" % (g, i), "value": float(v)}
                       for g, vals in samples.items() for i, v in enumerate(vals)])
    o = ps.run_stats(df, list(samples), "auto", "auto")[0]
    print(o["parametric_used"], o["test"].replace("\u2013", "-"))
z = np.array([-1.5, -1.0, -0.6, -0.2, 0.2, 0.6, 1.0, 1.5])
run({"a": 10 + 0.1 * z, "b": 12 + 3 * z, "c": 14 + 0.1 * z})
run({"a": [1, 1, 1, 1.1, 1.1, 1.2, 1.2, 30], "b": 2 + z, "c": 3 + z})
"""
    out = subprocess.check_output([sys.executable, "-B", "-c", code,
                                   os.path.join(ROOT, "plaque_stats")], universal_newlines=True)
    assert out.splitlines() == ["True Welch ANOVA", "False Kruskal-Wallis"]


def test_d4_plaque_size_choices_and_default_are_documented():
    assert 'DEFAULT_PLAQUE_SIZE = "standard"' in _read("app/engine_api.py")
    labels = re.search(r"SCALE_LABELS = \(.*?\)\)\n", _read("plaque_gui.py"), re.S).group(0)
    for label in ("Auto (both scales)", "Standard", "Small (< ~2.5 mm)"):
        assert label in labels
        for rel in ("README.md", "docs/USER_GUIDE.md"):
            assert label in _plain(rel), (rel, label)
    for rel in ("docs/ENGINES.md", "docs/USER_GUIDE.md"):
        assert "Do not mix Small and Standard sizes in one dataset" in _plain(rel), rel
    for rel in ("docs/PAPER_METHODS.md", "docs/METHODS_TEMPLATE.md", "docs/MANUSCRIPT_METHODS_AND_AI.md"):
        assert "Plaque size" in _read(rel) and "Small or Auto" in _plain(rel), rel


def test_d5_every_qc_flag_is_documented():
    flags = sorted(set(re.findall(r'flags\.append\("([A-Z_?]+)"\)', _read("plaque_qc.py"))))
    assert len(flags) == 11, flags
    guide = _read("docs/USER_GUIDE.md")
    for f in flags:
        assert "| `%s` |" % f in guide, f
        assert "`%s`" % f in _read("docs/PLAQUE_SIZE_TOOL.md"), f
    for opt in ("--qc", "--multiscale"):
        assert "| `%s` |" % opt in _read("docs/PLAQUE_SIZE_TOOL.md"), opt


def test_d5_turbidity_limits_match_the_code():
    lo, hi = re.search(r'"clear" if turb < ([\d.]+) else \("turbid" if turb > ([\d.]+)',
                       _read("plaque_turbidity.py")).groups()
    guide = _plain("docs/USER_GUIDE.md")
    assert "clear below %s, intermediate %s to %s, turbid above %s" % (lo, lo, hi, hi) in guide
    assert "I/I_lawn" in guide and "`--flat` without `--dark` does not remove a dark offset" in guide
    assert "convex hull" in guide and "real outline area" not in guide


def test_d6_d9_output_and_control_names():
    guide = _plain("docs/USER_GUIDE.md")
    assert "next to the image / inside the batch folder" not in guide and "size CLI stops" not in guide
    assert "raise SystemExit(1)" in _read("plaque_size_tool.py")
    assert 'QPushButton("More ▾")' in _read("app/plaque_canvas.py")
    for p in glob.glob(os.path.join(ROOT, "docs", "*")):
        if p.endswith((".md", ".html")):
            assert "Export ▾" not in _read(os.path.relpath(p, ROOT)), p


def test_d12_stats_options_and_file_names():
    readme = _read("plaque_stats/README.md")
    for opt in ("--detect", "--legend-key", "--no-legend-key", "--no-legend"):
        assert '"%s"' % opt in _read("plaque_stats/plaque_stats.py") and opt in readme, opt
    for stem in ("summary_by_group", "summary_by_replicate", "omnibus_test"):
        assert stem + "_{mt}.csv" in _read("plaque_stats/plaque_stats.py")
        assert stem + "_<metric>.csv" in readme


def test_d14_relative_links_in_help_docs_stay_inside_docs():
    for rel in ("docs/START_HERE.md", "docs/USER_GUIDE.md"):
        for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", _read(rel)):
            if "://" not in target:
                assert not target.startswith(".."), (rel, target)
                assert os.path.exists(os.path.join(ROOT, "docs", target)), (rel, target)


def test_acc9_validation_readme_matches_the_paired_file():
    import pandas as pd
    d = pd.read_csv(os.path.join(ROOT, "validation", "paired_toolkit_vs_fiji.csv"), comment="#")
    assert list(d.columns) == ["plaque_id", "area_tool_mm2", "area_fiji_mm2", "diam_tool_mm",
                               "diam_fiji_mm"]
    text = _plain("validation/README.md")
    assert "What the file does not record" in text
    e = d.diam_tool_mm - d.diam_fiji_mm
    assert "SD of the differences %.3f mm" % e.std() in text
    pct = (e.abs() / d.diam_fiji_mm * 100).groupby(pd.qcut(d.diam_fiji_mm, 4), observed=True).mean()
    for value in pct:
        assert "%.1f %%" % value in text


def test_acc15_count_protocol_names_the_real_schema_and_menu():
    text = _plain("docs/COUNT_GROUND_TRUTH.md")
    assert "plaque-groundtruth-v1" in text and 'SCHEMA = "plaque-groundtruth-v1"' in _read("label_store.py")
    assert "Ground-truth labels…" in text
    assert 'addAction("Ground-truth labels…"' in _read("app/plaque_canvas.py")
    archived = sorted(os.path.basename(p) for p in
                      glob.glob(os.path.join(ROOT, "validation", "ground_truth", "labels_*.json")))
    assert archived == ["labels_IMG_3907.json", "labels_IMG_3912.json"]
