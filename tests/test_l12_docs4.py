"""L12 docs4: what the documentation verifier found (reports/verify-docs.md)."""
import os
import shutil
import subprocess
import sys

import cv2
import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def _legend_key_as_package():
    """As in test_l12_ui3.py: other test files put plaque_stats/ itself on sys.path, which hides
    the package the key module is imported from. Undone for these tests."""
    def ours(k):
        return k == "plaque_stats" or k.startswith("plaque_stats.") or k == "legend_key"
    path, mods = list(sys.path), {k: v for k, v in sys.modules.items() if ours(k)}
    for k in mods:
        del sys.modules[k]
    sys.path[:] = [ROOT] + [p for p in sys.path if os.path.abspath(p) not in (
        ROOT, os.path.join(ROOT, "plaque_stats"), os.path.join(ROOT, "plaque_stats", "agreement"))]
    yield
    for k in [k for k in sys.modules if ours(k)]:
        del sys.modules[k]
    sys.modules.update(mods)
    sys.path[:] = path


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def run(script, *args):
    env = dict(os.environ, MPLBACKEND="Agg", QT_QPA_PLATFORM="offscreen")
    out = subprocess.run([sys.executable, "-B", os.path.join(ROOT, script)] + list(args),
                         capture_output=True, text=True, env=env, timeout=600)
    assert out.returncode == 0, out.stdout + out.stderr
    return out.stdout


# --------------------------------------------------------------------------- V-docs-3
@pytest.fixture(scope="module")
def measured(tmp_path_factory):
    """measure_samples.py on one bundled plate in a sample folder "+S", switch off and on."""
    trees = {}
    for name, flags in (("off", []), ("on", ["--key-on-figure"])):
        root = tmp_path_factory.mktemp(name)
        os.makedirs(str(root / "+S"))
        shutil.copy(os.path.join(ROOT, "Test_plates", "small", "Plate_9.tif"), str(root / "+S"))
        run("measure_samples.py", "--root", str(root), *flags)
        trees[name] = root
    return trees


def test_every_measure_samples_picture_has_a_key_and_legend_text(measured):
    for tree in measured.values():
        d = tree / "+S" / "Plate_9"
        for stem, ext, words in (("Plate_9_normal", "tif", "auto-detected (green, solid line)"),
                                 ("Plate_9_sensitive", "tif", "auto-detected (green, solid line)"),
                                 ("Plate_9_dish_check", "jpg",
                                  "dish circle used for the mm scale (orange, solid line)")):
            for fmt in (ext, "png"):
                assert cv2.imread(str(d / ("%s_legend_key.%s" % (stem, fmt)))) is not None
            assert words in (d / (stem + "_legend_text.txt")).read_text(encoding="utf-8")
        # nothing left under save_results' own names
        assert not [n for n in os.listdir(str(d)) if n.startswith("out_")]


def test_key_on_figure_places_that_key_beside_an_unchanged_picture(measured):
    import plaque_gui as pgui
    off = measured["off"] / "+S" / "Plate_9"
    on = measured["on"] / "+S" / "Plate_9"
    for name in ("Plate_9_normal.tif", "Plate_9_sensitive.tif"):
        a, b = cv2.imread(str(off / name)), cv2.imread(str(on / name))
        assert b.shape[0] * b.shape[1] > a.shape[0] * a.shape[1]
        assert np.array_equal(b[:a.shape[0], :a.shape[1]], a)
    # the dish check (a JPEG): exactly the stand-alone key's entry, placed by the one placement
    a, b = cv2.imread(str(off / "Plate_9_dish_check.jpg")), cv2.imread(str(on / "Plate_9_dish_check.jpg"))
    key = pgui.outline_key([("dish circle used for the mm scale", (255, 165, 0), "solid")],
                           title="Dish check")
    want = pgui.place_key(a, key)[0]
    assert b.shape == want.shape
    assert np.abs(b.astype(int) - want.astype(int)).mean() < 3
    for name in ("Plate_9_normal.csv", "Plate_9_sensitive.csv"):
        assert (off / name).read_bytes() == (on / name).read_bytes()


def test_summary_csv_marks_formula_like_names(measured):
    summary = pd.read_csv(str(measured["off"] / "SUMMARY.csv"))
    assert summary["sample"].tolist() == ["'+S"]
    assert summary["normal_count"].iloc[0] > 0


def test_violin_script_writes_the_key_of_what_it_draws(tmp_path):
    rng = np.random.default_rng(5)
    for root, flags in ((tmp_path / "off", []), (tmp_path / "on", ["--key-on-figure"])):
        for s in ("WT", "T7"):
            d = root / s / "p1"
            os.makedirs(str(d))
            pd.DataFrame({"DIAMETER_MM": rng.uniform(0.5, 2.0, 30)}).to_csv(
                str(d / "p1_sensitive.csv"), index=False)
        run("plot_sensitive_violin.py", "--root", str(root), *flags)
        assert cv2.imread(str(root / "sensitive_diameter_violin_legend_key.png")) is not None
        text = (root / "sensitive_diameter_violin_legend_text.txt").read_text(encoding="utf-8")
        assert text.startswith("WT (blue, filled rectangles); T7 (blue, filled rectangles); "
                               "median of the sample (")
        assert "solid line); single plaque (" in text
    size = lambda p: cv2.imread(str(p / "sensitive_diameter_violin.png")).shape
    assert size(tmp_path / "off") == (992, 1760, 3)          # as before: 11 x 6.2 in at 160 dpi
    assert size(tmp_path / "on") != size(tmp_path / "off")


def test_violin_key_colours_are_the_drawn_ones():
    import plot_sensitive_violin as v
    key = v.figure_key(["WT"])
    drawn = [(e["label"], e["colour"], e["edge"], e["alpha"]) for e in key["entries"]]
    assert drawn == [("WT", "#4DA3FF", "#1F4E79", 0.75),
                     ("median of the sample", "#10243A", None, 1.0),
                     ("single plaque", "#11335A", "none", 0.18)]


# --------------------------------------------------------------------------- V-docs-6 / -8
def test_agreement_guide_names_the_real_switches():
    guide = read("plaque_stats/agreement/GUIDE.html")
    app = read("plaque_stats/agreement/app_py.py")
    assert "Line / point key" not in guide
    for label in ("Place key on figure", "Stats box on Panel A"):
        assert "“%s”" % label in guide and '"%s"' % label in app


@pytest.mark.parametrize("rel", ["plaque_stats/README.md", "plaque_stats/GUIDE.html",
                                 "plaque_stats/agreement/README.md",
                                 "plaque_stats/agreement/GUIDE.html"])
def test_report_and_run_config_names_carry_their_suffix(rel):
    text = read(rel)
    for bare in ("`report.md`", "**report.md**", "<code>report.md</code>", "`run_config.json`",
                 "<code>run_config.json</code>"):
        assert bare not in text


def test_the_documented_names_are_the_ones_written(tmp_path):
    run("plaque_stats/plaque_stats.py", os.path.join(ROOT, "plaque_stats", "example_data_long.csv"),
        "--value", "diameter_mm", "--formats", "png", "--out", str(tmp_path / "s"))
    assert {"report_diameter_mm.md", "run_config_diameter_mm.json"} <= set(os.listdir(str(tmp_path / "s")))
    run("plaque_stats/agreement/agreement.py",
        os.path.join(ROOT, "plaque_stats", "agreement", "example_agreement.csv"),
        "--formats", "png", "--out", str(tmp_path / "a"))
    assert {"agreement_report_diameters.md", "agreement_stats_diameters.csv",
            "run_config_diameters.json"} <= set(os.listdir(str(tmp_path / "a")))


def test_readme_quotes_the_r_apps_no_paper_style_line():
    assert "for paper_style.json beside the app)." in read("README.md")
    assert '" beside the app"' in read("plaque_stats/app.R")


def test_excel_cell_has_no_apostrophe_and_the_guide_says_so(measured):
    openpyxl = pytest.importorskip("openpyxl")
    run("compile_excel.py", "--root", str(measured["off"]))
    wb = openpyxl.load_workbook(str(measured["off"] / "Plaque_data_compiled.xlsx"))
    cell = wb.worksheets[0]["A2"]
    assert cell.value == "+S" and cell.quotePrefix
    guide = read("docs/USER_GUIDE.md")
    assert "The apostrophe stays in the file" not in guide
    assert "with no apostrophe character in it" in guide


# --------------------------------------------------------------------------- V-docs-7
def legend_section():
    guide = read("docs/USER_GUIDE.md")
    return guide.split("## 5g. Legend key and legend text", 1)[1].split("\n## 6.", 1)[0]


def test_guide_legend_key_section_names_every_tool():
    text = legend_section()
    for tool in ("**Measure**", "**Batch**", "**Compare turbidity**", "**Analyze**", "**Fiji agreement**",
                 "webapp/app.py", "plaque_stats/app_py.py", "plaque_stats/agreement/app_py.py",
                 "plaque_stats/app.R", "plaque_size_tool.py", "plaque_turbidity.py",
                 "app.batch_measure", "measure_samples.py", "plot_sensitive_violin.py",
                 "make_figure.py", "plaque_stats.py", "agreement.py", "plaque_gui.py"):
        assert tool in text, tool


def test_guide_legend_key_labels_exist_in_the_source():
    text = legend_section()
    sources = "".join(read(p) for p in (
        "app/ui.py", "app/study_tab.py", "app/plaque_canvas.py", "webapp/app.py",
        "plaque_stats/app_py.py", "plaque_stats/agreement/app_py.py", "plaque_stats/app.R"))
    for label in ("Place key on figure", "Legend key…", "Legend text", "Legend text starter", "Copy",
                  "Export all", "Save results", "Export everything (ZIP)…", "More ▾",
                  "Download key (JPG)", "Download key (PNG)", "Legend text starter (copy and edit)",
                  "Legend key (PNG + SVG + PDF)"):
        assert label in text and label in sources, label


def test_guide_command_switches_exist():
    for script, flag in (("plaque_size_tool.py", "--key-on-figure"),
                         ("make_figure.py", "--legend-key"),
                         ("plaque_stats/plaque_stats.py", "--no-legend-key"),
                         ("plaque_stats/agreement/agreement.py", "--no-key")):
        assert '"%s"' % flag in read(script) and flag in legend_section()


# --------------------------------------------------------------------------- V-docs-9 / -11
def test_upgrading_carries_the_changed_outlines_and_files():
    text = " ".join(read("docs/UPGRADING.md").split())
    for words in ("dash-dot", "plates finish out of order", "previous_runs", "`planned`",
                  "stale_<file>", "measure_samples.py", "label store"):
        assert words in text, words


@pytest.mark.parametrize("rel", ["webapp/app.py", "webapp/README_HF.md"])
def test_web_wording_calls_precise_not_validated_as_the_readme_does(rel):
    text = " ".join(read(rel).replace("<b>", "").replace("</b>", "").replace("**", "").split())
    assert "Precise is in-house and not validated" in text
    assert "validated code" not in text and "validated in-process code" not in text
    assert "In-house, not validated;" in read("README.md")


# --------------------------------------------------------------------------- V-docs-10
@pytest.mark.parametrize("turn", [5, 6, 7, 8])
def test_a_quarter_turned_tiff_is_read_without_an_opencv_error_line(tmp_path, turn):
    from PIL import Image
    stored = (np.arange(40 * 60).reshape(40, 60) % 251).astype(np.uint16) * 257
    path = str(tmp_path / "t.tif")
    Image.fromarray(stored).save(path, tiffinfo={274: turn})
    code = ("import sys, numpy as np; sys.path.insert(0, %r); import plaque_size_tool as p; "
            "np.save(%r, p.read_image_bgr(%r))" % (ROOT, str(tmp_path / "a.npy"), path))
    out = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True,
                         timeout=120)
    assert out.returncode == 0, out.stderr
    assert "ERROR" not in out.stdout + out.stderr
    upright = {5: lambda a: a.T, 6: lambda a: np.rot90(a, -1),
               7: lambda a: np.rot90(a, 2).T, 8: lambda a: np.rot90(a, 1)}[turn](stored >> 8)
    assert np.array_equal(np.load(str(tmp_path / "a.npy"))[:, :, 0], upright)


# =========================================================================== hand-offs (supervisor)
def test_compiled_workbook_keeps_the_dish_columns_of_a_marked_sample(measured):
    """SUMMARY.csv now writes +S as '+S; compile_excel.py matched it to the folder +S by the raw
    cell and left the dish columns of that sample blank."""
    pytest.importorskip("openpyxl")
    run("compile_excel.py", "--root", str(measured["off"]))
    book = pd.read_excel(str(measured["off"] / "Plaque_data_compiled.xlsx"), sheet_name=None)
    rows = [df for df in book.values() if "DISH_DIAM_PX" in df.columns]
    assert rows, list(book)
    assert all(df["DISH_DIAM_PX"].notna().all() and (df["DISH_DIAM_PX"] > 0).all() for df in rows)
    assert all(df["MM_PER_PX"].notna().all() for df in rows if "MM_PER_PX" in df.columns)


def test_violin_legend_text_names_the_dark_blues_as_blues(tmp_path):
    for s in ("WT", "T7"):
        d = tmp_path / s / "p1"
        os.makedirs(str(d))
        pd.DataFrame({"DIAMETER_MM": np.linspace(0.5, 2.0, 30)}).to_csv(str(d / "p1_sensitive.csv"),
                                                                       index=False)
    run("plot_sensitive_violin.py", "--root", str(tmp_path))
    text = (tmp_path / "sensitive_diameter_violin_legend_text.txt").read_text(encoding="utf-8")
    assert "median of the sample (dark navy, solid line); single plaque (navy, filled circles)" in text


def test_violin_pooled_csv_marks_formula_like_names(tmp_path):
    for s in ("WT", "+S"):
        d = tmp_path / s / "p1"
        os.makedirs(str(d))
        pd.DataFrame({"DIAMETER_MM": np.linspace(0.5, 2.0, 30)}).to_csv(str(d / "p1_sensitive.csv"),
                                                                       index=False)
    run("plot_sensitive_violin.py", "--root", str(tmp_path))
    pooled = pd.read_csv(str(tmp_path / "sensitive_DIAMETER_MM_pooled.csv"), dtype=str)
    assert set(pooled["sample"]) == {"WT", "'+S"}
