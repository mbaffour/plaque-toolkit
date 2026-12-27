"""Regression tests for the integration lane int6b of the 2026-12 review (changes that needed two lanes)."""
import os
import subprocess
import sys

import numpy as np
import pytest

pytest.importorskip("cv2")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import plaque_size_tool as pst  # noqa: E402
from test_l12_apps5 import _intact, _plant, needs_links  # noqa: E402,F401

SAMPLE = os.path.join(ROOT, "app", "resources", "sample.tif")


# ------------------------------------------------------------ item 4: memory of Measure and Batch
@pytest.mark.parametrize("scale", [None, "standard", "auto"])
def test_the_desktop_engine_keeps_no_full_photo_mask_per_plaque(monkeypatch, scale):
    """perf-1: one mask per plaque was photo pixels x plaques bytes (2.5 GB at 8 megapixels and 300
    plaques). The lawn grey is the one the old arithmetic gives, exactly."""
    from app import engine_api
    made, old_lawn = [], []
    mask_of, lawn_of = pst._mask_from_contour, pst.estimate_lawn_gray

    def lawn(gray, dish_mask=None, exclude_masks=None, exclude_contours=None):
        masks = exclude_masks or [mask_of(gray.shape, c) for c in exclude_contours]
        old_lawn.append((len(masks), lawn_of(gray, dish_mask, masks)))
        return lawn_of(gray, dish_mask, exclude_masks, exclude_contours)
    monkeypatch.setattr(pst, "_mask_from_contour", lambda *a: made.append(1) or mask_of(*a))
    monkeypatch.setattr(pst, "estimate_lawn_gray", lawn)
    det = engine_api.detect_single(SAMPLE, plate_mm=90, scale=scale)
    (n, value), = old_lawn
    assert n >= det["n_plaques"] > 10 and det["lawn_gray"] == value
    assert len(made) <= 1                                           # the dish alone


# ------------------------------------------------------------ item 5: Pillow's limit is never lifted
def _declaring(path, width, height):
    """A small real picture whose header is changed to say width x height."""
    import io
    import struct
    import zlib
    from PIL import Image
    kind = {".png": "PNG", ".jpg": "JPEG", ".tif": "TIFF", ".bmp": "BMP"}[path.suffix]
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (90, 80, 70)).save(buf, kind)
    b = bytearray(buf.getvalue())
    if kind == "PNG":
        b[16:24] = struct.pack(">II", width, height)
        b[29:33] = struct.pack(">I", zlib.crc32(bytes(b[12:29])))
    elif kind == "JPEG":
        i = b.index(b"\xff\xc0")
        b[i + 5:i + 9] = struct.pack(">HH", height, width)
    elif kind == "BMP":
        b[18:26] = struct.pack("<ii", width, height)
    else:
        at = struct.unpack("<I", b[4:8])[0]
        for k in range(struct.unpack("<H", b[at:at + 2])[0]):
            e = at + 2 + 12 * k
            tag = struct.unpack("<H", b[e:e + 2])[0]
            if tag in (256, 257):
                b[e:e + 12] = struct.pack("<HHII", tag, 4, 1, width if tag == 256 else height)
    path.write_bytes(bytes(b))
    return str(path)


@pytest.mark.parametrize("ext", [".png", ".jpg", ".tif", ".bmp"])
def test_a_size_far_above_pillows_limit_is_read_without_lifting_the_limit(tmp_path, monkeypatch, capsys, ext):
    """The desktop app opens pictures in several threads: while one header was read, the limit was
    off for all of them, and a 500-megapixel file got past it in another thread."""
    from PIL import Image
    Image.init()
    big = _declaring(tmp_path / ("big" + ext), 25000, 20000)
    kind = {".png": "PNG", ".jpg": "JPEG", ".tif": "TIFF", ".bmp": "BMP"}[ext]
    reader, accept = Image.OPEN[kind]
    limit, seen = Image.MAX_IMAGE_PIXELS, []
    monkeypatch.setitem(Image.OPEN, kind, (
        lambda fp, name: seen.append(Image.MAX_IMAGE_PIXELS) or reader(fp, name), accept))
    assert pst.header_size(big) == (25000, 20000)
    assert limit and seen == [limit] and Image.MAX_IMAGE_PIXELS == limit
    with pytest.raises(Image.DecompressionBombError):           # Pillow itself still refuses it
        Image.open(big)
    pst.check_image_size(big)
    assert capsys.readouterr().out == (
        "  WARNING: large image, 25000 x 20000 pixels (500 megapixels); measuring it needs a lot of "
        "memory and time.\n")
    with pytest.raises(ValueError) as e:
        pst.check_image_size(_declaring(tmp_path / ("huge" + ext), 40000, 30000))
    assert str(e.value) == ("it declares 40000 x 30000 pixels (1200 megapixels), above the limit of "
                            "1000; measure a smaller copy of the image")


def test_the_header_size_is_the_one_pillow_reports(tmp_path):
    from PIL import Image
    pics = [SAMPLE, os.path.join(ROOT, "app", "resources", "sample.heic")]
    for kind in ("PNG", "JPEG", "TIFF", "BMP", "GIF", "PPM"):
        pics.append(str(tmp_path / (kind + ".png")))            # the content counts, not the name
        Image.new("RGB", (37, 21)).save(pics[-1], kind)
    for p in pics:
        try:
            with Image.open(p) as im:
                size = im.size
        except Image.UnidentifiedImageError:                    # .heic where pillow-heif is missing
            size = None
        assert pst.header_size(p) == size, p
    (tmp_path / "empty.png").write_bytes(b"")
    (tmp_path / "junk.png").write_bytes(b"not a picture at all, only text")
    (tmp_path / "cut.png").write_bytes((tmp_path / "PNG.png").read_bytes()[:20])
    for p in ("empty.png", "junk.png", "cut.png", "absent.png", ""):
        assert pst.header_size(str(tmp_path / p)) is None, p


# ------------------------------------------------------------ item 6: measure_samples.py and links
@needs_links
def test_measure_samples_names_the_link_and_ends_with_code_1(tmp_path):
    import csv
    import shutil
    root = tmp_path / ("a folder with a long name " * 5) / "root"       # the old text was cut at 120
    for name in ("p1", "p2"):
        (root / "S1").mkdir(parents=True, exist_ok=True)
        shutil.copy(SAMPLE, str(root / "S1" / (name + ".tif")))
    (root / "S1" / "p3.tif").write_bytes(b"not a picture")
    link = "data-green-p1.csv"
    victim = _plant(root / "S1" / "p1", link)

    def run():
        r = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "measure_samples.py"), "--root", str(root),
                            "--plate", "90"], capture_output=True, text=True,
                           env=dict(os.environ, MPLBACKEND="Agg"))
        with open(str(root / "SUMMARY.csv"), newline="") as fh:
            return r, {row["photo"]: row for row in csv.DictReader(fh)}
    r, rows = run()
    said = ("%s is a symbolic link, so writing there would change the file it points to; remove the "
            "link or choose another folder." % (root / "S1" / "p1" / link))
    assert r.returncode == 1 and _intact(victim), r.stderr
    assert "NOT MEASURED  S1 p1.tif: " + said in r.stdout
    assert "1 of 3 photos NOT MEASURED because of a link (see above)" in r.stdout
    assert rows["p1.tif"]["error"] == said and rows["p1.tif"]["normal_count"] == ""
    assert int(rows["p2.tif"]["normal_count"]) > 10 and rows["p2.tif"]["error"] == ""
    broken = rows["p3.tif"]["error"]
    os.remove(str(root / "S1" / "p1" / link))
    r, rows = run()                         # a photo that cannot be read is reported as before
    assert r.returncode == 0 and rows["p3.tif"]["error"] == broken != "" and "NOT MEASURED" not in r.stdout
    assert int(rows["p1.tif"]["normal_count"]) > 10


# ------------------------------------------------------------ item 7: --uitest on the Light build
@pytest.mark.parametrize("scipy,require,code,study", [
    (False, "", 0, "not in this build (SciPy is not bundled)"), (False, "1", 1, "False"), (True, "", 0, "True")])
def test_uitest_skips_the_statistics_where_scipy_is_left_out(tmp_path, scipy, require, code, study):
    pytest.importorskip("PySide6")
    if scipy:
        pytest.importorskip("scipy")
    run = ("import sys; sys.path.insert(0, %r)\n%s\nfrom app.ui import uitest\nsys.exit(uitest())"
           % (ROOT, "" if scipy else "sys.modules['scipy'] = None"))
    r = subprocess.run([sys.executable, "-B", "-c", run], capture_output=True, text=True, timeout=600,
                       cwd=str(tmp_path), env=dict(os.environ, QT_QPA_PLATFORM="offscreen", MPLBACKEND="Agg",
                                                   TMPDIR=str(tmp_path), PLAQUE_SMOKE_REQUIRE_STATS=require,
                                                   PLAQUE_TRAINING_DIR=str(tmp_path / "store")))
    last = [line for line in r.stdout.splitlines() if line.startswith("UITEST ") and "| rows" in line]
    assert r.returncode == code, r.stdout + r.stderr
    assert len(last) == 1 and last[0].startswith("UITEST %s | rows " % ("FAIL" if code else "OK"))
    assert last[0].endswith("| fiji True | study " + study)
    assert ("study-check error" in r.stdout) == bool(code)
