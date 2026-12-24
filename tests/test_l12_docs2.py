"""L12 docs2: the user documents agree with the code (buttons, flags, colours, messages)."""
import ast
import glob
import html
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def _plain(rel):
    text = _read(rel)
    if rel.endswith(".html"):
        text = re.sub(r"data:image[^\"']+", "", text)
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
    text = re.sub(r"[*`]", "", re.sub(r"(?m)^\s*> ", " ", text))
    return " ".join(text.replace("\u2011", "-").split())


def _docs():
    """Every user document of this lane. UPSTREAM_README and HOW_IT_WAS_BUILT are history."""
    pats = ("README.md", "docs/*.md", "docs/*.html", "labelling/*.md", "plaque_stats/README*.md",
            "plaque_stats/GUIDE.html", "plaque_stats/agreement/*.md",
            "plaque_stats/agreement/GUIDE.html", "webapp/README.md", "validation/README.md")
    skip = ("UPSTREAM_README.md", "HOW_IT_WAS_BUILT.md")
    out = sorted({os.path.relpath(p, ROOT) for pat in pats for p in glob.glob(os.path.join(ROOT, pat))})
    return [p for p in out if os.path.basename(p) not in skip]


def test_no_export_menu_that_the_app_calls_more():
    assert 'QPushButton("More ▾")' in _read("app/plaque_canvas.py")
    bad = [(rel, m.group(0)) for rel in _docs()
           for m in re.finditer(r"Export ?(?:\(?[▾▼]\)? ?)?→|Export [▾▼]", _plain(rel))]
    assert bad == []


def test_watershed_outline_colours_match_both_drawers():
    assert '"watershed": ("watershed split", (180, 120, 255), "dashdot")' in _read("plaque_gui.py")
    assert "PLAQUE_BGR, WATERSHED_BGR = (0, 255, 0), (255, 255, 0)" in _read("plaque_size_tool.py")
    assert "cyan, dash-dot" in _plain("docs/PLAQUE_SIZE_TOOL.md")
    guide = _plain("docs/USER_GUIDE.md")
    assert "cyan, dash-dot" in guide and "purple, dash-dot" in guide
    assert "(drawn cyan)" not in guide and "watershed-recovered in cyan)" not in guide
    web = _plain("docs/guide.html")
    assert "Purple, dash-dot" in web and "Cyan Recovered by watershed" not in web
    assert "Detected by PlaqSeg (auto, high confidence)" not in web


def test_outside_limit_points_are_described_as_triangles_too():
    assert '"kind": "marker", "marker": "^", "colour": _OUT' in _read("app/agreement.py")
    for rel in _docs():
        text = _plain(rel)
        if re.search(r"red points|turn red|= outside them|red = outside", text):
            assert "triangle" in text, rel


def test_regression_slope_is_quoted_to_three_decimals():
    assert "| regression (tool on ref) | y = 0.985 x" in _read("validation/figures/agreement_report_diameter.md")
    for rel in ("docs/PAPER_METHODS.md", "docs/VALIDATION_RESULTS.md", "docs/STATS_EXPLAINED.html"):
        assert not re.search(r"slope(?: was| is| vs)? 0\.98(?!\d)|diameter value 0\.98(?!\d)", _plain(rel)), rel


def test_editor_controls_are_where_the_docs_say():
    web = _plain("docs/guide.html")
    assert "Click Select all button" not in web and "Dropdown in the toolbar" not in web
    # the editor builds its own toolbar and More menu since L12 canvas2 (app/plaque_canvas.py)
    for label in ("Labels on the plaques", "Scale bar length", "Select all plaques"):
        assert label in _read("app/ui.py") + _read("app/plaque_canvas.py"), label
    assert "More ▾" in _plain("docs/TOOL_ATLAS.html") and "Scale bar + Colour" not in _plain("docs/TOOL_ATLAS.html")
    assert "F key or the Fit button" not in web          # the key is 0 (or Home)
    assert "Qt.Key_0, Qt.Key_Home" in _read("app/plaque_canvas.py")


# ---- command-line flags ------------------------------------------------------------ #
def _flags(*sources):
    """Long and short options given to add_argument in these files (no imports needed)."""
    out = {"--help", "--version"}
    for rel in sources:
        for node in ast.walk(ast.parse(_read(rel))):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "add_argument":
                out |= {a.value for a in node.args
                        if isinstance(a, ast.Constant) and str(a.value).startswith("-")}
            elif isinstance(node, ast.Constant) and rel == "plaque_app.py":
                out |= set(re.findall(r"--[a-z][a-z-]+", str(node.value)))
    return out


# options of other programs (conda, pip, git, shiny, docker)
OUTSIDE = {"--launch-browser", "--depth", "--upgrade", "--no-capture-output", "--port", "--host",
           "--reload", "--no-deps", "--name", "--live-stream", "--prune"}


def _quoted_flags(text):
    spans = re.findall(r"```.*?```|`[^`\n]+`", text, re.S)
    return {f for s in spans for f in re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", s)}


def _shell_scripts():
    """Every *.sh of the repository. Not a recursive glob: that follows symbolic links, and a
    working copy can hold scratch folders with links to anywhere (a run of this file in the
    main clone walked for two hours on 2026-12-24). os.walk does not follow links; hidden
    folders and the ignored research scratch are left out."""
    out = []
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not d.startswith(".")
                   and d not in ("_research", "build", "dist", "__pycache__", "node_modules")]
        out += [os.path.join(root, f) for f in files if f.endswith(".sh")]
    return sorted(out)


def test_shell_scripts_are_found_without_following_links():
    found = {os.path.relpath(p, ROOT) for p in _shell_scripts()}
    assert {"setup.sh", "build_macos.sh", os.path.join("releases", "v1.1.0", "run_baseline.sh")} <= found


def test_every_quoted_flag_exists_somewhere():
    sources = [os.path.relpath(p, ROOT) for pat in
               ("*.py", "app/*.py", "precise/*.py", "plaque_stats/*.py", "plaque_stats/agreement/*.py",
                "labelling/*.py", "validation/**/*.py", "_research/clf/*.py", "training_data/*.py")
               for p in glob.glob(os.path.join(ROOT, pat), recursive=True)]
    known = _flags(*sources) | OUTSIDE
    for p in _shell_scripts():
        known |= set(re.findall(r"--[a-z][a-z-]+", _read(os.path.relpath(p, ROOT))))
    bad = {rel: sorted(_quoted_flags(_read(rel)) - known) for rel in _docs() if rel.endswith(".md")}
    assert {k: v for k, v in bad.items() if v} == {}


def test_flags_of_a_one_tool_document_belong_to_that_tool():
    for doc, source in (("docs/PLAQUE_SIZE_TOOL.md", "plaque_size_tool.py"),
                        ("plaque_stats/agreement/README.md", "plaque_stats/agreement/agreement.py")):
        assert sorted(_quoted_flags(_read(doc)) - _flags(source)) == [], doc
    guide = _read("docs/USER_GUIDE.md")
    for head, source in (("### `plaque_size_tool.py`", "plaque_size_tool.py"),
                         ("### `plaque_gui.py`", "plaque_gui.py"),
                         ("### `plaque_turbidity.py`", "plaque_turbidity.py"),
                         ("### `heic_to_tiff.py`", "heic_to_tiff.py")):
        section = re.split(r"\n##", guide.split(head, 1)[1])[0]
        assert sorted(_quoted_flags(section) - _flags(source)) == [], head


# ---- what a user needs to know (item 2): quoted words and numbers come from the code ---------- #
def test_new_behaviour_is_documented_with_the_codes_own_words():
    guide = _plain("docs/USER_GUIDE.md")
    qc, ui, study = _read("plaque_qc.py"), _read("app/ui.py"), _read("app/study_tab.py")
    ratio, extra = re.search(r"SMALL_CHECK_RATIO, SMALL_CHECK_MIN_EXTRA = ([\d.]+), (\d+)", qc).groups()
    assert float(ratio) == 2 and "at least twice as many plaques, and %s or more extra" % extra in guide
    assert "more is not always better" in qc and "more is not always better" in guide
    for words, src in (("Cancel", ui), ("Reset to defaults", ui), ("Using your settings from last time", ui),
                       ("Choose another folder", ui), ("Single column (85 mm)", study),
                       ("Double column (174 mm)", study), ("Per plaque", study), ("Try the example", study),
                       ("stale_", _read("app/batch_measure.py"))):
        assert words in src and words in guide, words
    assert "p-values that are too small" in guide and "--workers 1" in guide
    lo, hi = re.search(r"USUAL_MM = \(([\d.]+), ([\d.]+)\)", _read("app/widgets.py")).groups()
    assert "outside %d to %d mm" % (float(lo), float(hi)) in guide
    web = _read("webapp/app.py")
    assert "30 MB or 60 megapixels" in guide
    assert "MAX_UPLOAD_MB = 30\n" in web and "MAX_MEGAPIXELS = 60\n" in web
    for rel in ("plaque_stats/app_py.py", "plaque_stats/agreement/app_py.py"):
        assert re.search(r"(?m)^MAX_UPLOAD_MB = 20\b", _read(rel))
    assert "over 20 MB" in guide


def test_exit_code_table_matches_the_programs():
    """Runs the cheap cases; the table in the guide must give the same codes."""
    import subprocess
    import sys
    import tempfile
    guide = _read("docs/USER_GUIDE.md").split("## 6b. Exit codes", 1)[1].split("\n## ", 1)[0]
    with tempfile.TemporaryDirectory() as tmp:
        def code(script, *args):
            return subprocess.run([sys.executable, "-B", os.path.join(ROOT, script)] + list(args), cwd=tmp,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        assert code("plaque_size_tool.py") == 2
        assert code("plaque_size_tool.py", "-d", "missing") == 1
        assert code("plaque_turbidity.py") == 2
        assert code("plaque_turbidity.py", "-d", tmp) == 1
        assert code("summarize_plates.py", "-o", "missing") == 1
        with open(os.path.join(tmp, "x.tif"), "w") as fh:
            fh.write("junk")
        assert code("plaque_turbidity.py", "-d", tmp, "-o", "out") == 0
        assert os.path.isfile(os.path.join(tmp, "out", "errors.csv"))
    assert "some images failed | **0**" in guide and "| 2 |" in guide and "| 1 |" in guide


def test_weights_advice_matches_the_check():
    src = _read("precise/weights_check.py")
    assert "it is not the file shipped with the toolkit" in src and "PLAQSEG_WEIGHTS" in src
    for rel in ("docs/USER_GUIDE.md", "docs/TRAINING_AND_MODELS.md"):
        assert "PLAQSEG_WEIGHTS" in _read(rel), rel
    assert "MANIFEST" in _read("docs/TRAINING_AND_MODELS.md")


def test_upgrading_page_is_linked_and_matches_the_changelog():
    for rel in ("README.md", "docs/START_HERE.md", "docs/README.md"):
        assert "UPGRADING.md)" in _read(rel), rel
    page = _plain("docs/UPGRADING.md")
    assert "No measured value changes" in page and "No measured value changes" in _read("CHANGELOG.md")
    assert "Re-run it" in page and not re.search(r"\b(SEC|UX|UXA|ROB|SCI|ACC|DOC|SP)-", page)
    assert "N_PLATES_SIZED_" in _read("compile_excel.py")


def test_screenshots_can_be_regenerated():
    """Every picture in docs/atlas_img is written by docs/make_screenshots.py, at full width."""
    import struct
    script = _read("docs/make_screenshots.py")
    for path in glob.glob(os.path.join(ROOT, "docs", "atlas_img", "*.png")):
        name = os.path.basename(path)
        assert '"%s"' % name in script, name
        with open(path, "rb") as fh:
            width = struct.unpack(">I", fh.read(24)[16:20])[0]
        assert width == {"editor.png": 1013, "results_table.png": 640,
                         "summary_card.png": 673}.get(name, 1750), name
    assert "settings=" not in script                 # nobody's remembered settings are read


def test_first_day_path_names_real_files_and_buttons():
    start, readme = _plain("docs/START_HERE.md"), _plain("README.md")
    canvas = _read("app/plaque_canvas.py")
    for words in ("Place key on figure", "Export all", "Open image"):
        assert words in start and words in readme and words in canvas + _read("app/ui.py"), words
    for rel in ("environment.yml", "Test_plates/large/Plate_10.tif", "Plaque Toolkit.command",
                "Plaque Toolkit.bat", "Plaque Toolkit.sh"):
        assert os.path.exists(os.path.join(ROOT, rel)), rel
    assert "environment.yml" in start and "Plate_10.tif" in start and "legend key" in start
    assert len(_read("docs/START_HERE.md").split()) <= 103       # no longer than before
