"""L12 webapp: the photo web app (webapp/app.py). No torch: the Precise CSV is synthetic."""
import importlib.util
import os
import subprocess
import sys
import types

import cv2
import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "Test_plates", "large", "Plate_2.tif")
pytest.importorskip("shiny")


@pytest.fixture(scope="module")
def web():
    spec = importlib.util.spec_from_file_location("l12_webapp_under_test",
                                                  os.path.join(ROOT, "webapp", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _plate(h=900, w=900):
    """A plain grey 'plate': no colour of a plaque class is in it."""
    return np.full((h, w, 3), 90, np.uint8)


def _df(rows):
    cols = ["X", "Y", "DIAMETER_MM", "SOURCE", "DIAMETER_PXL"]
    return pd.DataFrame([[x, y, 0.0, s, d] for x, y, d, s in rows], columns=cols)


BOTH = [(200, 200, 60, "plaqseg"), (600, 250, 60, "pst")]


def _has_colour(img_bgr, rgb):
    return bool(np.all(img_bgr == np.array(rgb[::-1], np.uint8), axis=-1).any())


def _figure(web, out, rows, monkeypatch):
    """_plate_figure plus the exact (un-JPEGed) array it wrote."""
    pgui = web._engine().pgui
    written = []
    real = pgui.write_figure
    os.makedirs(str(out), exist_ok=True)
    with monkeypatch.context() as m:
        m.setattr(pgui, "write_figure", lambda img, p: written.append(img) or real(img, p))
        path, key = web._plate_figure(_plate(), _df(rows), None, None, str(out))
    return path, key, written[0]


def test_key_lists_exactly_the_classes_drawn(web, tmp_path, monkeypatch):
    pgui = web._engine().pgui
    _p, key, img = _figure(web, tmp_path / "two", BOTH, monkeypatch)
    assert [e["label"] for e in key["entries"]] == ["auto-detected", "classic detector only"]
    for cls, (_n, rgb, _s) in pgui.PLAQUE_CLASSES.items():
        assert _has_colour(img, rgb) == (cls in ("auto", "region")), cls
    assert [e["colour"] for e in key["entries"]] == [
        "#%02X%02X%02X" % pgui.PLAQUE_CLASSES[c][1] for c in ("auto", "region")]
    assert [e["linestyle"] for e in key["entries"]] == ["-", "-"]
    # the next result has one class: its key, text and files follow it
    path, one, img = _figure(web, tmp_path / "one", BOTH[:1], monkeypatch)
    assert [e["label"] for e in one["entries"]] == ["auto-detected"]
    assert not _has_colour(img, pgui.PLAQUE_CLASSES["region"][1])
    with open(os.path.splitext(path)[0] + "_legend_text.txt", encoding="utf-8") as fh:
        assert "classic" not in fh.read()


def test_overlapping_plaques_are_keyed_dashed(web, tmp_path, monkeypatch):
    _p, key, _img = _figure(web, tmp_path, [(300, 300, 80, "plaqseg"), (340, 300, 80, "plaqseg")],
                            monkeypatch)
    assert [(e["label"], e["linestyle"]) for e in key["entries"]] == [("overlapping", "--")]


def test_embedded_key_is_the_standalone_key_and_text_names_its_colours(web, tmp_path, monkeypatch):
    from plaque_stats import legend_key
    pgui = web._engine().pgui
    path, key, img = _figure(web, tmp_path, BOTH, monkeypatch)
    base = os.path.splitext(path)[0]
    for name in ("_legend_key.jpg", "_legend_key.png", "_legend_text.txt"):
        assert os.path.getsize(base + name) > 0, name
    # the embedded picture is the stand-alone drawing, placed beside the unchanged figure
    placed, (x, y, w, h) = pgui.place_key(img, key)
    assert np.array_equal(placed[y:y + h, x:x + w], pgui.key_image_for(img.shape, key))
    assert np.array_equal(placed[:img.shape[0], :img.shape[1]], img)
    # ... and the downloadable PNG is that same drawing at its own resolution
    alone = cv2.imread(base + "_legend_key.png")
    assert np.array_equal(alone, pgui.key_image(key, 300 * key["fontsize"] / 72.0))
    text = web._key_text(key)
    with open(base + "_legend_text.txt", encoding="utf-8") as fh:
        assert fh.read() == text + "\n"
    for e in key["entries"]:
        assert "%s (%s, solid line)" % (e["label"], legend_key.colour_name(e["colour"])) in text


def test_switch_off_serves_the_figure_and_on_serves_it_with_the_key(web, tmp_path, monkeypatch):
    path, key, img = _figure(web, tmp_path, BOTH, monkeypatch)
    assert web._figure_to_show(path, key, False) == path
    pgui = web._engine().pgui
    written, real = [], pgui.write_figure
    monkeypatch.setattr(pgui, "write_figure", lambda a, p: written.append(a) or real(a, p))
    assert os.path.exists(web._figure_to_show(path, key, True))
    placed, figure = written[0], web._read_bgr(path)     # the web path reads the saved figure
    x, y = pgui.key_origin(figure.shape, pgui.key_image_for(figure.shape, key).shape)
    patch = pgui.key_image_for(figure.shape, key)
    assert np.array_equal(placed[y:y + patch.shape[0], x:x + patch.shape[1]], patch)
    assert np.array_equal(placed[:figure.shape[0], :figure.shape[1]], figure)
    assert placed.shape != figure.shape


def test_no_plaques_means_no_key_and_no_key_files(web, tmp_path):
    path, key = web._plate_figure(_plate(), _df([]), None, None, str(tmp_path))
    assert key is None and web._key_text(key) == ""
    assert os.listdir(str(tmp_path)) == [web.FIGURE_NAME]
    assert web._figure_to_show(path, key, True) == path


def fake_pipeline(monkeypatch, csv, **summary):
    """Stand in for precise.pipeline (it needs torch). Returns the list of calls made."""
    calls = []

    def run_inprocess(image_path, **kw):
        calls.append(sorted(kw))
        return dict({"csv": csv, "overlay": None, "mm_per_px": None, "n_final": 1}, **summary)

    import precise
    fake = types.ModuleType("precise.pipeline")
    fake.run_inprocess = run_inprocess
    monkeypatch.setitem(sys.modules, "precise.pipeline", fake)
    monkeypatch.setattr(precise, "pipeline", fake, raising=False)
    return calls


def test_run_precise_returns_the_keyed_figure_and_leaves_the_measurement(web, tmp_path, monkeypatch):
    csv = str(tmp_path / "precise.csv")
    _df([(900, 900, 40, "plaqseg")]).to_csv(csv, index=False)
    calls = fake_pipeline(monkeypatch, csv)
    summary, df, figure = web._run_precise(SAMPLE, 100, True, str(tmp_path))
    assert calls == [["clf", "out_dir", "plate_mm"]]          # engine call unchanged
    pd.testing.assert_frame_equal(df, pd.read_csv(csv))
    assert os.path.basename(figure) == web.FIGURE_NAME
    assert [e["label"] for e in summary["web_key"]["entries"]] == ["auto-detected"]


def test_the_warning_pass_leaves_the_engine_switches_as_they_were(web, tmp_path, monkeypatch):
    pst = web._engine().pst
    csv = str(tmp_path / "precise.csv")
    _df([(900, 900, 40, "plaqseg")]).to_csv(csv, index=False)
    fake_pipeline(monkeypatch, csv)
    names = ("small_plaques", "sensitive", "watershed_enabled", "use_published")
    for name in names:
        monkeypatch.setattr(pst, name, False)
    web._run_precise(SAMPLE, 100, True, str(tmp_path))
    assert [getattr(pst, n) for n in names] == [False] * 4


def test_engine_loads_when_the_app_file_is_the_module_app():
    """`shiny run webapp/app.py` names the file `app`, hiding the repo's app/ package."""
    code = ("import sys; sys.path.insert(0, 'webapp'); import app; "
            "assert app.__file__.endswith('app.py'); print(app._engine().detect_single.__name__)")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, timeout=120,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    assert r.stdout.strip() == "detect_single", r.stderr


# ------------------------------------------------------------- SEC-S4 / SEC-S5 upload limits
def _png_header_only(path, w, h):
    """A PNG that says it is w x h and has no pixel data: decoding it cannot succeed."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    with open(str(path), "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                 + chunk(b"IEND", b""))


def _refusal(web, monkeypatch, path):
    ran = []
    monkeypatch.setattr(web, "_run_precise", lambda *a: ran.append(a))
    with pytest.raises(web.UploadRejected) as err:
        web._measure_checked(web._SessionFiles(), str(path), "a.png", 90, True)
    assert ran == [] and "\n" not in str(err.value) and str(path) not in str(err.value)
    return str(err.value)


def test_a_file_over_30_mb_is_refused(web, tmp_path, monkeypatch):
    big = tmp_path / "big.png"
    with open(str(big), "wb") as fh:
        fh.truncate(30 * 1024 * 1024 + 1)
    assert _refusal(web, monkeypatch, big).startswith("This file is 30.1 MB; the limit is 30 MB. Resize")


@pytest.mark.parametrize("side", [8000, 30000])     # our limit; Pillow's own refusal
def test_too_many_pixels_is_refused_from_the_header(web, tmp_path, monkeypatch, side):
    from PIL import ImageFile
    decoded = []
    monkeypatch.setattr(ImageFile.ImageFile, "load", lambda self: decoded.append(1))
    png = tmp_path / "huge.png"
    _png_header_only(png, side, side)
    text = _refusal(web, monkeypatch, png)
    assert "the limit is 60 megapixels. Make the photo smaller" in text and decoded == []


@pytest.mark.parametrize("content", [b"not an image", None])
def test_a_damaged_file_gives_one_sentence(web, tmp_path, monkeypatch, content):
    path = tmp_path / "bad.png"
    if content is None:                             # a real PNG cut in half
        ok, buf = cv2.imencode(".png", np.random.RandomState(1).randint(0, 255, (80, 80, 3)).astype(np.uint8))
        content = buf.tobytes()[: len(buf) // 2]
    path.write_bytes(content)
    assert _refusal(web, monkeypatch, path).startswith("This file could not be read as an image")


@pytest.mark.parametrize("ext,dtype", [(".jpg", np.uint8), (".png", np.uint8), (".tif", np.uint16)])
def test_ordinary_photos_pass_the_check(web, tmp_path, ext, dtype):
    path = tmp_path / ("ok" + ext)
    assert cv2.imwrite(str(path), np.zeros((60, 80, 3), dtype))
    web._check_upload(str(path))
    web._check_upload(SAMPLE)


# ------------------------------------------------------------- the engine's warnings, zero plaques
def _measure_image(web, tmp_path, monkeypatch, img, rows, **summary):
    png = str(tmp_path / "in.png")
    assert cv2.imwrite(png, img)
    csv = str(tmp_path / "precise.csv")
    _df(rows).to_csv(csv, index=False)
    fake_pipeline(monkeypatch, csv, n_final=len(rows), **summary)
    s, df, _fig = web._run_precise(png, 90, True, str(tmp_path))
    return s, web._summary_html(s, df)


def test_a_black_photo_is_named_and_zero_plaques_get_a_hint(web, tmp_path, monkeypatch):
    s, page = _measure_image(web, tmp_path, monkeypatch, np.zeros((900, 900, 3), np.uint8), [],
                             median_diam_mm=None, mean_diam_mm=None)
    assert s["web_warnings"][0].startswith("The image is nearly black")
    assert "<b>0 plaques</b>" in page and "The image is nearly black" in page
    assert web.ZERO_PLAQUE_HINT in page and "nan" not in page and s["web_key"] is None
    assert "set the plate by hand in the app)" not in page


def test_dish_size_warning_is_shown(web, tmp_path, monkeypatch):
    import plaque_qc
    img = np.full((700, 700, 3), 40, np.uint8)
    cv2.circle(img, (350, 350), 210, (170, 170, 170), -1)          # a 420 px dish
    s, page = _measure_image(web, tmp_path, monkeypatch, img, [(350, 350, 40, "plaqseg")],
                             mm_per_px=0.15, median_diam_mm=6.0, mean_diam_mm=6.0)
    assert any(w.startswith("The dish is ") and "outside the" in w for w in s["web_warnings"])
    assert "The dish is " in page and "median \u00d8 <b>6.00 mm</b>" in page
    assert web.ZERO_PLAQUE_HINT not in page


def test_no_scale_is_said_not_printed_as_nan(web, tmp_path, monkeypatch):
    s, page = _measure_image(web, tmp_path, monkeypatch, _plate(), [(300, 300, 40, "plaqseg")],
                             median_diam_mm=None, mean_diam_mm=None)
    assert "no millimetre scale" in page and "nan" not in page
    assert any(w.startswith("The image has very little contrast") for w in s["web_warnings"])


def test_an_embedded_scale_is_said(web, tmp_path, monkeypatch):
    eng = web._engine()
    base = {"dish_warnings": [eng.EMBEDDED_SCALE_NOTE], "orig_bgr": _plate(), "plate": None}
    assert web._warnings(base, _df([]), 0.1) == [eng.EMBEDDED_SCALE_NOTE]


def test_no_dish_advice_points_to_the_desktop_app(web):
    import plaque_qc
    base = {"dish_warnings": [plaque_qc.NO_DISH_WARNING], "orig_bgr": _plate(), "plate": None}
    [w] = web._warnings(base, _df([]), None)
    assert w.endswith("(or set the plate by hand in the desktop app).")


# ------------------------------------------------------------- first-run clarity
def test_the_first_screen_says_what_to_upload_and_what_comes_back(web):
    page = str(web.app_ui)
    assert web.INTRO in page and "up to 30 MB" in web.INTRO
    assert "Place key on figure" in page and "Plaque size" not in page.split(web.INTRO)[0]


# ------------------------------------------------------------- the dish outline and its key entry
DISH = {"center": (450.0, 450.0), "radius": 400.0}


@pytest.mark.parametrize("rows", [BOTH, []])
def test_the_dish_is_drawn_and_keyed_exactly_when_found(web, tmp_path, monkeypatch, rows):
    from plaque_stats import legend_key
    pgui = web._engine().pgui
    written, real = [], pgui.write_figure
    monkeypatch.setattr(pgui, "write_figure", lambda a, p: written.append(a) or real(a, p))
    path, key = web._plate_figure(_plate(), _df(rows), 0.1, DISH, str(tmp_path))
    img = written[0]
    dish = [e for e in key["entries"] if e["label"] == web.DISH_NAME]
    assert len(dish) == 1 and len(key["entries"]) == 1 + (2 if rows else 0)
    assert dish[0]["colour"] == "#%02X%02X%02X" % web.DISH_RGB and dish[0]["linestyle"] == "--"
    assert _has_colour(img, web.DISH_RGB)
    on_circle = [tuple(img[int(round(450 + 400 * np.sin(a))), int(round(450 + 400 * np.cos(a)))])
                 == web.DISH_RGB[::-1] for a in np.linspace(0, 2 * np.pi, 720, endpoint=False)]
    assert 0.2 < np.mean(on_circle) < 0.9                          # dashed, on the dish rim
    text = web._key_text(key)
    assert "%s (%s, dashed line)" % (web.DISH_NAME, legend_key._colour_words(key["entries"])[-1]) in text
    with open(os.path.splitext(path)[0] + "_legend_text.txt", encoding="utf-8") as fh:
        assert fh.read() == text + "\n"
    alone = cv2.imread(os.path.splitext(path)[0] + "_legend_key.png")
    assert np.array_equal(alone, pgui.key_image(key, 300 * key["fontsize"] / 72.0))
    web._figure_to_show(path, key, True)
    figure = web._read_bgr(path)
    patch = pgui.key_image_for(figure.shape, key)
    x, y = pgui.key_origin(figure.shape, patch.shape)
    assert np.array_equal(written[-1][y:y + patch.shape[0], x:x + patch.shape[1]], patch)

    # no dish found: nothing drawn, no entry
    written.clear()
    _p, key = web._plate_figure(_plate(), _df(rows), 0.1, None, str(tmp_path))
    assert not _has_colour(written[0], web.DISH_RGB)
    assert web.DISH_NAME not in web._key_text(key)


def test_the_dish_is_dashed_as_on_the_desktop_canvas(web):
    # L12 V-web-4: same line type as the canvas; the colour is no longer the canvas's orange
    with open(os.path.join(ROOT, "app", "plaque_canvas.py"), encoding="utf-8") as fh:
        body = fh.read().split("def _draw_plate(self):", 1)[1].split("def _dish_tag", 1)[0]
    assert "Qt.DashLine" in body
    assert web.DISH_STYLE == "dashed"


def test_the_dish_of_a_bundled_plate_is_keyed_and_matches_its_scale(web, tmp_path, monkeypatch):
    plate = os.path.join(ROOT, "Test_plates", "large", "Plate_4.tif")
    base = web._engine().detect_single(plate, plate_mm=90, small=True, legacy=True)
    csv = str(tmp_path / "precise.csv")
    _df([(900, 900, 40, "plaqseg")]).to_csv(csv, index=False)
    fake_pipeline(monkeypatch, csv, mm_per_px=base["pxl_per_mm"])
    summary, _df_, _fig = web._run_precise(plate, 90, True, str(tmp_path))
    assert web.DISH_NAME in [e["label"] for e in summary["web_key"]["entries"]]
    assert base["pxl_per_mm"] == pytest.approx(90 / (2 * base["plate"]["radius"]))
