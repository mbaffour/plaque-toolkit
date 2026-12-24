"""Lane "size" of the 2026-12 loop: command-line tool, its warnings, the app's engine wrapper.
Synthetic inputs and bundled plates only. Every CLI run writes into tmp_path."""
import os
import shutil
import subprocess
import sys

import cv2
import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import plaque_size_tool as pst  # noqa: E402

SAMPLE = os.path.join(ROOT, "app", "resources", "sample.tif")


def _cli(args, cwd, script="plaque_size_tool.py", prelude=""):
    path = os.path.join(ROOT, script)
    cmd = [sys.executable, "-B", path]
    if prelude:
        code = ("import sys, runpy\n%s\nsys.path.insert(0, %r)\nsys.argv = [%r] + sys.argv[1:]\n"
                "runpy.run_path(%r, run_name='__main__')" % (prelude, ROOT, path, path))
        cmd = [sys.executable, "-B", "-c", code]
    return subprocess.run(cmd + list(args), cwd=str(cwd), capture_output=True, text=True,
                          timeout=600)


def _blank(path, value=0, shape=(800, 800)):
    cv2.imwrite(str(path), np.full(shape + (3,), value, np.uint8))
    return str(path)


@pytest.fixture
def _engine_package():
    """plaque_stats as the package the app and the CLI see: other test modules put
    plaque_stats/ on sys.path and import the flat module under the same name."""
    saved_path = list(sys.path)

    def ours():
        return [k for k in sys.modules if k == "plaque_stats" or k.startswith("plaque_stats.")]
    saved = {k: sys.modules.pop(k) for k in ours()}
    sys.path[:] = [p for p in sys.path
                   if os.path.abspath(p) != os.path.join(ROOT, "plaque_stats")]
    try:
        yield
    finally:
        for k in ours():
            del sys.modules[k]
        sys.modules.update(saved)
        sys.path[:] = saved_path


# ------------------------------------------------------------------ ROB-F18 legend key
def test_f18_overlay_gets_key_and_text(tmp_path, _engine_package):
    r = _cli(["-i", SAMPLE, "-p", "100", "-o", "o"], tmp_path)
    assert r.returncode == 0, r.stderr
    o = tmp_path / "o"
    assert (o / "out_sample_legend_key.tif").is_file() and (o / "out_sample_legend_key.png").is_file()
    import plaque_gui
    from plaque_stats import legend_key
    want = legend_key.text_starter(plaque_gui.outline_key([("detected plaque", (0, 255, 0), "solid")]))
    text = (o / "out_sample_legend_text.txt").read_text()
    assert text == want + "\n"
    assert text.startswith("detected plaque (") and text.endswith("green, solid line).\n")
    key = cv2.imread(str(o / "out_sample_legend_key.png"))
    assert ((key == (0, 255, 0)).all(axis=2)).sum() > 20          # the exact outline colour
    # the default overlay is the plate itself, nothing added
    assert cv2.imread(str(o / "out_sample.tif")).shape == cv2.imread(SAMPLE).shape


def test_f18_key_on_figure_is_the_standalone_key(tmp_path, _engine_package):
    import plaque_gui
    assert _cli(["-i", SAMPLE, "-p", "100", "-o", "plain"], tmp_path).returncode == 0
    r = _cli(["-i", SAMPLE, "-p", "100", "-o", "k", "--key-on-figure"], tmp_path)
    assert r.returncode == 0, r.stderr
    plain = cv2.imread(str(tmp_path / "plain" / "out_sample.tif"))
    keyed = cv2.imread(str(tmp_path / "k" / "out_sample.tif"))
    H, W = plain.shape[:2]
    assert np.array_equal(keyed[:H, :W], plain)
    key = plaque_gui.outline_key([("detected plaque", (0, 255, 0), "solid")])
    patch = plaque_gui.key_image_for(plain.shape, key)
    x, y = plaque_gui.key_origin(plain.shape, patch.shape)
    assert np.array_equal(keyed[y:y + patch.shape[0], x:x + patch.shape[1]], patch)


def test_f18_classes_follow_what_is_drawn(monkeypatch):
    import pandas as pd
    g = pd.DataFrame({"SOURCE": ["auto", "watershed"]})
    none = pd.DataFrame()
    some = pd.DataFrame({"a": [1]})
    monkeypatch.setattr(pst, "debug_mode", False)
    assert pst.overlay_classes(g, some, some, some) == [
        ("detected plaque", (0, 255, 0), "solid"),
        ("plaque recovered by watershed", (0, 255, 255), "dashdot")]   # L12 UX-U16
    monkeypatch.setattr(pst, "debug_mode", True)
    assert [s[1] for s in pst.overlay_classes(g, some, none, some)][2:] == [(255, 0, 0), (255, 128, 0)]
    assert pst.overlay_classes(g.iloc[0:0], some, some, some) == []


def test_f18_no_plaque_no_stale_key(tmp_path):
    img = tmp_path / "p.tif"
    shutil.copy(SAMPLE, img)
    assert _cli(["-i", str(img), "-o", "o"], tmp_path).returncode == 0
    assert (tmp_path / "o" / "out_p_legend_key.png").is_file()
    _blank(img)
    assert _cli(["-i", str(img), "-o", "o"], tmp_path).returncode == 0
    assert not [n for n in os.listdir(tmp_path / "o") if "legend" in n]


def test_f18_without_matplotlib_one_note_and_measure(tmp_path):
    d = tmp_path / "in"
    d.mkdir()
    shutil.copy(SAMPLE, d / "a.tif")
    shutil.copy(SAMPLE, d / "b.tif")
    r = _cli(["-d", "in", "-o", "o"], tmp_path, prelude="sys.modules['matplotlib'] = None")
    assert r.returncode == 0, r.stderr
    assert r.stdout.count("NOTE: no legend key was written") == 1
    assert (tmp_path / "o" / "data-green-b.csv").is_file()


# ------------------------------------------------------------------ ROB-F2 16-bit + orientation
@pytest.mark.parametrize("orientation,turns", [(None, 0), (2, "lr"), (3, 2), (5, "t"), (6, -1), (8, 1)])
def test_f2_16bit_tiff_with_orientation_is_not_white(tmp_path, orientation, turns):
    from PIL import Image
    rng = np.random.default_rng(2)
    grey = rng.integers(0, 65536, (60, 90)).astype(np.uint16)
    path = tmp_path / "g16.tif"
    Image.fromarray(grey).save(path, tiffinfo={274: orientation} if orientation else {})
    high = (grey >> 8).astype(np.uint8)
    want = high[:, ::-1] if turns == "lr" else high.T if turns == "t" else np.rot90(high, turns)
    got = pst.read_image_bgr(str(path))
    assert got.dtype == np.uint8 and np.array_equal(got[..., 0], want)


# ------------------------------------------------------------------ ROB-F3 / F16 exposure
def _sample_as(path, fn):
    cv2.imwrite(str(path), fn(cv2.imread(SAMPLE)))
    return str(path)


def test_f3_12bit_in_16bit_is_named(tmp_path):
    p = _sample_as(tmp_path / "dim.tif", lambda a: a.astype(np.uint16) * 16)     # 0..4080
    r = _cli(["-i", p, "-p", "90", "-o", "o"], tmp_path)
    assert r.returncode == 0, r.stderr
    assert "WARNING: The image is nearly black (grey levels 0 to" in r.stdout
    assert "No dish could be found, so sizes are in pixels only." in r.stdout
    assert "whole dish is in the frame" not in r.stdout


def test_f3_causes_and_bundled_plates_quiet():
    import glob
    import plaque_qc as q
    img = np.full((700, 700), 10, np.uint8)
    img[:350] = 250
    assert q.exposure_cause(img) is None
    assert q.exposure_cause(np.full((700, 700), 3, np.uint8)) == q.EXPOSURE_BLACK
    assert q.exposure_cause(np.full((700, 700), 240, np.uint8)) == q.EXPOSURE_WHITE
    assert q.exposure_cause(np.full((700, 700), 120, np.uint8)) == q.EXPOSURE_FLAT
    for f in glob.glob(os.path.join(ROOT, "Test_plates", "*", "*.tif")) + [SAMPLE]:
        assert q.exposure_cause(pst.read_image_bgr(f)) is None, f


def test_f3_app_result_carries_the_cause(tmp_path):
    from app import engine_api
    import plaque_qc as q
    p = _blank(tmp_path / "black.tif", 4)
    d = engine_api.detect_single(p, plate_mm=90, scale="standard")
    assert d["n_plaques"] == 0 and d["dish_reason"] == q.EXPOSURE_BLACK
    assert d["plate_warnings"][0].startswith("The image is nearly black")
    assert d["dish_warnings"][0].startswith("The image is nearly black")
    assert "pixels only" not in " ".join(d["dish_warnings"])      # the flag line says it once
    s = q.no_dish_sentence(d["dish_reason"])
    assert s.startswith("No dish found (the image is nearly black)") and "in the frame" not in s


# ------------------------------------------------------------------ ROB-F6 dish pixel size
@pytest.mark.parametrize("factor,warns", [(0.45, True), (1.0, False), (2.6, True)])
def test_f6_dish_outside_tuned_size(tmp_path, factor, warns):
    p = _sample_as(tmp_path / "s.tif", lambda a: cv2.resize(a, None, fx=factor, fy=factor))
    from app import engine_api
    d = engine_api.detect_single(p, plate_mm=100, scale="standard")
    assert d["plate"], "a dish is found at this size"
    for key in ("dish_warnings", "plate_warnings"):
        hit = [w for w in d[key] if "px range the detector was tuned for" in w]
        assert len(hit) == (1 if warns else 0), (key, d[key])
    if warns:
        assert hit[0].startswith("The dish is %.0f px across, outside the 600-2500 px"
                                 % (2 * d["plate"]["radius"]))


def test_f6_no_bundled_plate_warns():
    """Both dish rules (the CLI's largest contour, the app's roundest)."""
    import glob
    import plaque_qc as q
    files = glob.glob(os.path.join(ROOT, "Test_plates", "*", "*.tif")) + [SAMPLE]
    assert len(files) == 18
    for f in files:
        image, _orig, _b = pst.read_and_dim(f)
        binary = pst.process_image(image, 2.5)[0]
        dishes = pst.filter_contours(pst.get_contours(binary), binary.shape)[3]
        ad = dishes.apply(pst.calc_AREA_PXL_diff, axis=1)
        for d in (dishes["ENCL_DIAMETER_PXL"].max(),
                  dishes[ad <= ad.min() + 0.05]["ENCL_DIAMETER_PXL"].max()):
            assert q.DISH_MIN_PX <= d <= q.DISH_MAX_PX, (f, d)


# ------------------------------------------------------------------ ROB-F1 embedded scale
def _tagged(path, x_res, y_res=None):
    from PIL import Image
    img = np.full((600, 800), 120, np.uint8)
    img[::2] = 30                                   # no dish, but a usable grey range
    Image.fromarray(img).save(path, tiffinfo={270: "ImageJ=1.54f\nunit=mm\n", 282: float(x_res),
                                              283: float(y_res or x_res), 296: 1})
    return str(path)


@pytest.mark.parametrize("x_res,y_res,implausible,differ", [
    (8.0, None, False, False), (2.0, None, True, False), (8.0, 10.0, False, True)])
def test_f1_embedded_scale_is_said(tmp_path, x_res, y_res, implausible, differ):
    from app import engine_api
    d = engine_api.detect_single(_tagged(tmp_path / "c.tif", x_res, y_res), plate_mm=90,
                                 scale="standard")
    assert d["pxl_per_mm"] == pytest.approx(1.0 / x_res)
    assert engine_api.EMBEDDED_SCALE_NOTE in d["dish_warnings"]
    want = ("Scale read from the file: %.4g mm per pixel (%g pixels per mm), so the image is "
            "%g mm wide." % (1.0 / x_res, x_res, 800 / x_res))
    for key in ("dish_warnings", "plate_warnings"):
        text = " ".join(d[key])
        assert want in text
        assert ("implausible for a plate photo" in text) is implausible
        assert ("X and Y resolutions differ" in text) is differ


# ------------------------------------------------------------------ ACC-3 small-plaque check
def _plate(name):
    import glob
    return glob.glob(os.path.join(ROOT, "Test_plates", "*", name + ".tif"))[0]


def test_acc3_sentence_rule():
    import plaque_qc as q
    assert q.small_check_sentence(15, 45) == (
        "Standard found 15; the Small pass finds 45. If this plate has small plaques, choose "
        "Small or Auto and detect again (on large haloed plaques the Small pass also outlines "
        "dark centres, so more is not always better).")
    assert "choose Small and detect again (" in q.small_check_sentence(0, 38, published=True)
    assert q.small_check_sentence(10, 20) and not q.small_check_sentence(10, 19)
    assert not q.small_check_sentence(2, 11)                 # fewer than 10 extra
    # (Standard, Small) on the bundled plates, command line / app: which of them fire
    counts = {"Plate_1": (33, 43), "Plate_2": (19, 46), "Plate_3": (51, 90), "Plate_4": (10, 18),
              "Plate_5": (51, 81), "Plate_6": (48, 96), "Plate_7": (25, 27), "Plate_8": (19, 27),
              "Plate_9": (15, 45), "Plate_10": (25, 31), "Plate_11": (0, 38),
              "Plate_12": (12, 20), "Plate_13": (1, 37), "Plate_14": (17, 21),
              "Plate_15": (16, 36), "Plate_16": (15, 46), "Plate_17": (5, 17), "sample": (16, 42)}
    fire = {k for k, (n, m) in counts.items() if q.small_check_sentence(n, m)}
    assert fire == {"Plate_2", "Plate_6", "Plate_9", "Plate_11", "Plate_13", "Plate_15",
                    "Plate_16", "Plate_17", "sample"}
    assert not q.small_check_sentence(48, 89) and not q.small_check_sentence(12, 19)


@pytest.mark.parametrize("name,n,m", [("Plate_9", 15, 45), ("Plate_11", 0, 38),
                                      ("Plate_13", 1, 37)])
def test_acc3_small_pass_count(name, n, m):
    from app import engine_api
    import plaque_qc as q
    assert pst.small_pass_count(_plate(name)) == m and pst.small_plaques is False
    assert engine_api.detect_single(_plate(name), scale="standard")["n_plaques"] == n
    assert q.small_check_sentence(n, engine_api.small_pass_count(_plate(name)))


def test_acc3_cli_check_small_and_zero_hint(tmp_path):
    r = _cli(["-i", _plate("Plate_11"), "-p", "55", "-o", "o", "--check-small"], tmp_path)
    assert r.returncode == 0, r.stderr
    assert "No plaques found with Plaque size: Standard. If the plate has small plaques" in r.stdout
    assert "WARNING: Standard found 0; the Small pass finds 38." in r.stdout
    assert r.stdout.count("(command line: -small or --multiscale)") == 2
    r = _cli(["-i", _plate("Plate_9"), "-p", "55", "-o", "p"], tmp_path)
    assert "Small pass finds" not in r.stdout and "No plaques found" not in r.stdout


# ------------------------------------------------------------------ ROB-F5 / F10 / F11
def test_f5_same_stem_different_extension(tmp_path):
    d = tmp_path / "in"
    (d / "sub").mkdir(parents=True)
    shutil.copy(SAMPLE, d / "a.tif")
    img = cv2.imread(SAMPLE)
    cv2.imwrite(str(d / "a.png"), img)
    cv2.imwrite(str(d / "sub" / "A.jpg"), img)
    shutil.copy(SAMPLE, d / "solo.tif")
    (d / "._a.tif").write_bytes(b"\x00\x05\x16\x07 metadata")
    cv2.imwrite(str(d / "x.bmp"), img[:50, :50])
    r = _cli(["-d", "in", "-o", "o"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    got = sorted(n for n in os.listdir(tmp_path / "o") if n.startswith("data-green-"))
    assert got == ["data-green-a_png.csv", "data-green-a_tif.csv", "data-green-solo.csv",
                   "data-green-sub__A.csv"]
    assert "by sub-folder and/or extension so none overwrites another" in r.stdout
    assert "._a" not in r.stdout and "x.bmp" in r.stdout and ".bmp / .webp" in r.stdout
    s = _cli(["-o", "o", "-i", "in"], tmp_path, script="summarize_plates.py")
    assert s.returncode == 0 and "no CSV was found" not in s.stdout, s.stdout


def test_f5_subfolder_names_unchanged():
    assert pst.unique_stems(["d/a/P.tif", "d/b/P.tif", "d/Q.tif"], "d") == {
        "d/a/P.tif": "a__P", "d/b/P.tif": "b__P"}
    got = pst.unique_stems(["d/a.tif", "d/a.png", "d/a_tif.tif"], "d")
    assert got == {"d/a.tif": "a_tif_2", "d/a.png": "a_png"}


# ------------------------------------------------------------------ ROB-F12 / F15 / F13 / F7
@pytest.mark.parametrize("args,code,message", [
    ([], 2, "give an image with -i, or a folder of images with -d"),
    (["-i", SAMPLE, "-d", "."], 2, "not both"),
    (["-i", "nope.tif"], 1, "ERROR: no such image file: nope.tif"),
    (["-d", "nope"], 1, "nope is not there"),
    (["-d", SAMPLE], 1, "is a file (use -i for one image)"),
    (["-d", "empty"], 1, "ERROR: no image to measure in empty"),
    (["-i", SAMPLE, "-p", "nan"], 2, "must be a number in millimetres"),
    (["-i", SAMPLE, "-p", "inf"], 2, "must be a number in millimetres"),
])
def test_f12_command_line_errors(tmp_path, args, code, message):
    (tmp_path / "empty").mkdir()
    r = _cli(args, tmp_path)
    assert r.returncode == code, r.stdout + r.stderr
    assert message in r.stderr and "Traceback" not in r.stderr
    assert not (tmp_path / "out").exists()


def test_f13_unwritable_output_is_refused_before_measuring(tmp_path):
    (tmp_path / "afile").write_text("x")
    r = _cli(["-i", SAMPLE, "-o", "afile/out"], tmp_path)
    assert r.returncode == 1 and "cannot write to the output folder afile/out" in r.stderr
    assert "Processing" not in r.stdout and "Traceback" not in r.stderr


def test_f7_unusual_plate_size_warns_once(tmp_path):
    r = _cli(["-i", SAMPLE, "-p", "9", "-o", "o"], tmp_path)
    assert r.returncode == 0
    assert r.stdout.count("WARNING: -p 9 mm is outside the usual 30-200 mm") == 1
    r = _cli(["-i", SAMPLE, "-p", "90", "-o", "q"], tmp_path)
    assert "outside the usual" not in r.stdout


# ------------------------------------------------------------------ summarize_plates
def _sum(tmp_path, *args):
    return _cli(list(args), tmp_path, script="summarize_plates.py")


def _green(folder, name):
    (folder / ("data-green-%s.csv" % name)).write_text(
        "INDEX_COL,DIAMETER_MM,AREA_MM2\n1,-2.5,4.0\n2,3.0,7.0\n")


def test_f15_summarize_exit_codes(tmp_path):
    assert _sum(tmp_path, "-o", "nope").returncode == 1
    (tmp_path / "o").mkdir()
    assert _sum(tmp_path, "-o", "o").returncode == 1
    _green(tmp_path / "o", "a")
    assert _sum(tmp_path, "-o", "o").returncode == 0
    (tmp_path / "in").mkdir()
    shutil.copy(SAMPLE, tmp_path / "in" / "a.tif")
    shutil.copy(SAMPLE, tmp_path / "in" / "failed.tif")
    r = _sum(tmp_path, "-o", "o", "-i", "in")
    assert r.returncode == 1 and "1 input image(s) have no CSV" in r.stderr
    assert "real observation" not in r.stdout and "failed" in (tmp_path / "o" / "summary.csv").read_text()


def test_f9_leftover_csv_is_named(tmp_path):
    (tmp_path / "in").mkdir()
    shutil.copy(SAMPLE, tmp_path / "in" / "a.tif")
    assert _cli(["-d", "in", "-o", "o"], tmp_path).returncode == 0
    assert "not written by the latest run" not in _sum(tmp_path, "-o", "o").stdout
    _green(tmp_path / "o", "old")
    out = _sum(tmp_path, "-o", "o").stdout
    assert "NOTE: 1 file(s) in o were not written by the latest run" in out
    assert "data-green-old.csv" in out


def test_s2_formula_names_are_text_and_numbers_untouched(tmp_path):
    import pandas as pd
    o = tmp_path / "o"
    o.mkdir()
    for name in ("=1+1", "@SUM(1)", "plate"):
        _green(o, name)
    assert _sum(tmp_path, "-o", "o").returncode == 0
    df = pd.read_csv(o / "summary.csv")
    assert sorted(df["PLATE"]) == ["'=1+1", "'@SUM(1)", "plate"]
    assert df["DIAM_MM_MAX"].tolist() == [3.0, 3.0, 3.0]
    import summarize_plates as sp
    assert sp._safe_cell(-2.5) == -2.5 and sp._safe_cell("-x") == "'-x"
