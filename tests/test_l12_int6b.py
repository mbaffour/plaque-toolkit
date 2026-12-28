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
from test_l12_apps5 import _intact, _plant, needs_links, tab  # noqa: E402,F401  (tab: a fixture)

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


def _checking_itself(kind, width, height, disposal=0):
    """A small file whose reader compares the size with Pillow's limit while it opens the file."""
    import io
    import struct
    import zlib
    from PIL import Image
    if kind == "gbr":
        return struct.pack(">IIIII", 30, 2, width, height, 1) + b"GIMP" + struct.pack(">I", 10) + b"x" * 60
    if kind == "gif":                               # a 64 x 48 canvas, the size is in the first frame
        buf = io.BytesIO()
        Image.new("L", (64, 48), 90).save(buf, "GIF")
        b = bytearray(buf.getvalue())
        at = b.index(b",", 13 + (3 << ((b[10] & 7) + 1) if b[10] & 128 else 0))
        b[at + 5:at + 9] = struct.pack("<HH", width, height)
        if disposal:
            b[at:at] = b"!\xf9\x04" + bytes([disposal << 2, 0, 0, 0]) + b"\0"
        return bytes(b)
    if kind == "ico bitmap":                        # its height counts the picture and its mask
        inside = struct.pack("<IiiHHIIiiII", 40, width, 2 * height, 1, 1, 0, 0, 0, 0, 2, 2) + b"\0" * 99
    else:
        def chunk(name, data):
            return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
        inside = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0))
                  + chunk(b"IDAT", zlib.compress(b"\0" * 99)) + chunk(b"IEND", b""))
    return struct.pack("<HHHBBBBHHII", 0, 1, 1, 64, 48, 0, 0, 1, 1, len(inside), 22) + inside


@pytest.mark.parametrize("kind", ["gif", "gif disposal", "gbr", "ico bitmap", "ico png"])
def test_a_reader_with_its_own_size_check_does_not_hide_the_size(tmp_path, monkeypatch, capsys, kind):
    """int6b-repair item 1: the reader stopped at Pillow's limit, the size was "unknown", and the
    warning (400 megapixels) and the refusal (1200) were gone."""
    import warnings
    from PIL import Image
    limit = Image.MAX_IMAGE_PIXELS
    filled = []                             # "disposal 2" filled a frame of that size at 9242e7e
    fill = Image.core.fill
    monkeypatch.setattr(Image.core, "fill", lambda *a: filled.append(a[1]) or fill(*a))

    def file(width, height):
        p = tmp_path / ("%d.png" % width)
        p.write_bytes(_checking_itself(kind.split(" dis")[0], width, height, 2 * ("disposal" in kind)))
        return str(p)
    big = file(20000, 20000)
    with pytest.raises(Image.DecompressionBombError):
        Image.open(big)
    assert pst.header_size(big) == (20000, 20000)
    pst.check_image_size(big)
    assert capsys.readouterr().out == (
        "  WARNING: large image, 20000 x 20000 pixels (400 megapixels); measuring it needs a lot of "
        "memory and time.\n")
    with pytest.raises(ValueError) as e:
        pst.check_image_size(file(40000, 30000))
    assert str(e.value) == ("it declares 40000 x 30000 pixels (1200 megapixels), above the limit of "
                            "1000; measure a smaller copy of the image")
    assert max(filled, default=(0, 0)) <= (64, 48) and Image.MAX_IMAGE_PIXELS == limit
    with warnings.catch_warnings():         # from 90 to 179 megapixels Pillow only warns
        warnings.simplefilter("error")
        assert pst.header_size(file(12000, 10000)) == (12000, 10000)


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


@needs_links
@pytest.mark.parametrize("there", [True, False], ids=["target exists", "dangling"])
def test_measure_samples_writes_its_own_two_files_through_no_link(tmp_path, there):
    """int6b-repair item 2: SUMMARY.csv and <photo>_dish_check.jpg overwrote the target, exit code 0."""
    import csv
    import shutil
    root = tmp_path / "root"
    (root / "S1" / "p1").mkdir(parents=True)
    for name in ("p1", "p2"):
        shutil.copy(SAMPLE, str(root / "S1" / (name + ".tif")))
    victim = tmp_path / "victim"

    def link(path):
        if there:
            victim.write_bytes(b"PRECIOUS")
        os.symlink(str(victim), str(path))
        return "%s is a symbolic link, so writing there would change the file it points to; remove the link " \
               "or choose another folder." % path

    def run():
        r = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "measure_samples.py"), "--root", str(root),
                            "--plate", "90"], capture_output=True, text=True, env=dict(os.environ, MPLBACKEND="Agg"))
        assert victim.read_bytes() == b"PRECIOUS" if there else not victim.exists()
        return r
    said = link(root / "SUMMARY.csv")
    r = run()
    assert r.returncode == 1 and r.stderr.splitlines()[-1] == "ERROR: " + said and r.stdout == ""
    assert os.listdir(str(root / "S1" / "p1")) == [] and not (root / "S1" / "p2").exists()    # none measured
    os.remove(str(root / "SUMMARY.csv"))

    dish = root / "S1" / "p1" / "p1_dish_check.jpg"
    said = link(dish)
    r = run()
    with open(str(root / "SUMMARY.csv"), newline="") as fh:
        rows = {row["photo"]: row for row in csv.DictReader(fh)}
    assert r.returncode == 1 and "NOT MEASURED  S1 p1.tif: " + said in r.stdout
    assert rows["p1.tif"]["error"] == said and os.listdir(str(root / "S1" / "p1")) == [dish.name]
    assert int(rows["p2.tif"]["normal_count"]) > 10 and (root / "S1" / "p2" / "p2_dish_check.jpg").stat().st_size > 1000

    os.remove(str(dish))
    r = run()
    assert r.returncode == 0 and dish.stat().st_size > 1000 and "NOT MEASURED" not in r.stdout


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


def test_the_macos_build_check_asks_for_the_statistics_in_the_window_test_too(tmp_path):
    """int6b-repair item 4: that build carries SciPy, so --uitest must not leave the statistics out.
    build_macos.sh runs with the stand-ins of test_l12_pack5.py; the pretend app fails as the real one does."""
    if sys.platform == "win32":
        pytest.skip("needs bash")
    from test_l12_pack5 import _executable, _run_build_macos
    app = tmp_path / "app_stub"
    _executable(app, '#!/bin/sh\necho "RAN $1 require=$PLAQUE_SMOKE_REQUIRE_STATS"\n'
                     '[ "$1" = --uitest ] && [ "$PLAQUE_SMOKE_REQUIRE_STATS" = 1 ] && exit 1\n'
                     'echo "PRECISE_SMOKE OK"\nexit 0\n')
    _executable(tmp_path / "py", '#!/bin/sh\n[ "$1" = -c ] && exit 0\n'
                'd="dist/Plaque Toolkit.app/Contents/MacOS"\nmkdir -p "$d"\n'
                'cp "%s" "$d/Plaque Toolkit"\n' % app)
    r = _run_build_macos(tmp_path, {"PLAQUE_PY": str(tmp_path / "py")})
    assert "RAN --smoke require=1" in r.stdout and "RAN --uitest require=1" in r.stdout, r.stdout
    assert r.returncode == 1 and "ERROR: frozen --uitest failed" in r.stdout


# ------------------------------------------------------------ item 8: links in Measure and Compare
@needs_links
def test_turning_a_plate_does_not_write_through_a_link(tab, monkeypatch):
    from app import messages, ui
    out = tab.editor.out_dir
    victim, path = _plant(out, "p1_oriented.png"), os.path.join(out, "p1_oriented.png")
    shown, turned = [], []
    monkeypatch.setattr(messages, "show_error", lambda _p, title, text, details="", other_folder=None:
                        shown.append((title, text, other_folder)))
    monkeypatch.setattr(tab, "_detect", lambda job=None: turned.append(job["detect_src"]))
    tab._orient("rot90")
    (title, text, other), = shown
    assert _intact(victim) and os.listdir(out) == ["p1_oriented.png"] and not turned
    assert title == "Orientation failed" and text == (
        "Results cannot be saved: %s is a link that leads somewhere else, so nothing was written; "
        "remove the link or choose another output folder." % path)
    fresh = os.path.join(os.path.dirname(out), "fresh")
    os.mkdir(fresh)
    monkeypatch.setattr(ui.QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: fresh))
    other()                                             # "Choose another folder..." turns it there
    assert turned == [os.path.join(fresh, "p1_oriented.png")] and os.path.getsize(turned[0]) > 1000
    os.remove(path)
    assert _intact(victim) and len(shown) == 1


@needs_links
def test_compare_does_not_write_its_metadata_through_a_link(tmp_path, monkeypatch, capsys):
    """The victim is a valid JSON file: the second write reads it first."""
    import json
    import plaque_turbidity as ptb
    from app import batch_measure, engine_api
    out = tmp_path / "out"
    out.mkdir()
    victim = tmp_path / "victim.json"
    victim.write_text('{"mine": 1}')
    os.symlink(str(victim), str(out / "run_metadata.json"))
    engine_api._add_to_metadata(str(out), {"plate_warnings": {"p": ["w"]}})
    assert victim.read_text() == '{"mine": 1}' and "run_metadata.json is a link" in capsys.readouterr().out
    monkeypatch.setattr(ptb, "run_batch", lambda *a, **k: pytest.fail("measured"))
    with pytest.raises(batch_measure.OutputFolderError) as e:
        engine_api.run_compare(str(tmp_path), out_dir=str(out))
    assert str(out / "run_metadata.json") + " is a link" in str(e.value)
    assert victim.read_text() == '{"mine": 1}' and os.listdir(str(out)) == ["run_metadata.json"]
    os.remove(str(out / "run_metadata.json"))
    (out / "run_metadata.json").write_text('{"tool": "t"}')
    engine_api._add_to_metadata(str(out), {"plate_warnings": {"p": ["w"]}})
    assert json.loads((out / "run_metadata.json").read_text()) == {"tool": "t", "plate_warnings": {"p": ["w"]}}


@needs_links
def test_compare_saves_no_legend_key_through_a_link(tmp_path, monkeypatch):
    pytest.importorskip("matplotlib")
    import plaque_turbidity as ptb
    from app import batch_measure, engine_api, messages, ui
    lk = ptb._legend_key_module()
    key = lk.make_key([lk.entry("T4", "#1f77b4", "patch"), lk.entry("T7", "#ff7f0e", "patch")], title="Phage")
    figs = [{"png": str(tmp_path / (n + ".png")), "files": [n + ".png", n + ".svg"], "key": key}
            for n in ("hist", "box")]
    good = tmp_path / "good"
    paths = engine_api.save_compare_keys(figs, str(good))
    names = sorted(os.listdir(str(good)))
    assert len(names) == 6 and sorted(os.path.basename(p) for p in paths) == names
    for name in names:
        dest = tmp_path / ("x_" + name) / "keys"
        victim = _plant(dest, name)
        with pytest.raises(batch_measure.OutputFolderError) as e:
            engine_api.save_compare_keys(figs, str(dest))
        assert str(dest / name) + " is a link" in str(e.value)
        assert _intact(victim) and os.listdir(str(dest)) == [name]
    shown = []
    monkeypatch.setattr(messages, "show_error", lambda _p, title, text, details="", **k: shown.append((title, text)))
    monkeypatch.setattr(ui.QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(dest)))
    ui.CompareTab._save_keys(type("Tab", (), {"_figures": figs, "last_out": None})())
    assert shown == [("Legend key", str(e.value))]                      # the sentence, not "unexpected error"


# ------------------------------------------------------------ item 11: pip install -r requirements.txt
def test_requirements_txt_has_every_package_the_statistics_launchers_ask_for():
    """The file is read; nothing was installed from it."""
    import re

    def read(*rel):
        with open(os.path.join(ROOT, *rel), encoding="utf-8") as fh:
            return fh.read()
    listed = dict(re.findall(r"(?m)^([A-Za-z][\w-]*)([<>=][^\s#]*)", read("requirements.txt")))
    asked = {}
    for folder in ("plaque_stats", os.path.join("plaque_stats", "agreement"), "labelling"):
        for name in sorted(os.listdir(os.path.join(ROOT, folder))):
            if name.endswith(".bat") and name != "find_stats_python.bat":
                found = re.findall(r'find_stats_python\.bat" "([a-z,]+)"', read(folder, name))
                asked[name] = found[0].split(",") if found else []
    assert sum("shiny" in v for v in asked.values()) == 2               # the two browser launchers
    assert {n for v in asked.values() for n in v} - set(listed) == set()
    env = dict(re.findall(r"(?m)^      - ([A-Za-z][\w-]*)([<>=][^\s#]*)", read("environment.yml")))
    assert listed["shiny"] == env["shiny"] == ">=1.0"
