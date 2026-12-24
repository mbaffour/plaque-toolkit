"""Regression tests for the command-line findings of the 2026-12 verification round
(lane cli3: V-cli-3, -1, -6, -7, -9, -10, V-security-1 (size tool) and S5)."""
import glob
import os
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import plaque_size_tool as pst  # noqa: E402

PLATES = [(os.path.join(ROOT, "Test_plates", s), mm) for s, mm in (("large", "90"), ("small", "55"))]


def _cli(script, *args, cwd):
    return subprocess.run([sys.executable, "-B", os.path.join(ROOT, script)] + list(args),
                          cwd=str(cwd), capture_output=True, text=True)


# --------------------------------------------------------------------------- #
#  V-cli-3: the overlay's legend key lists exactly the outlines that can be seen
# --------------------------------------------------------------------------- #
def _seen(output, base):
    """RGB of the outline classes visible in the pixels of an overlay. Solid outlines have
    their exact colour; the anti-aliased cyan dash-dot blends with the grey below it, which
    keeps blue == green > red."""
    changed = (output != base).any(axis=2)
    seen = set()
    for bgr in (pst.PLAQUE_BGR, pst.RED_BGR, pst.OTHER_BGR, pst.DISH_BGR):
        if (changed & (output == bgr).all(axis=2)).any():
            seen.add(tuple(reversed(bgr)))
    b, g, r = (output[..., i].astype(int) for i in range(3))
    if (changed & (b == g) & (g > r + 40)).any():
        seen.add(tuple(reversed(pst.WATERSHED_BGR)))
    return seen


@pytest.mark.parametrize("flags", [[], ["-debug"], ["--watershed"]], ids=["default", "debug", "watershed"])
def test_vcli3_key_lists_exactly_the_visible_outlines(flags, tmp_path, monkeypatch):
    seen_red = 0
    for folder, mm in PLATES:
        record = []
        real_classes, real_draw = pst.overlay_classes, pst.draw_contours

        def draw(image, *frames):
            out = real_draw(image, *frames)
            record.append({"base": image, "out": out.copy()})
            return out

        def classes(*a, **k):
            spec = real_classes(*a, **k)
            record[-1]["key"] = {c[1] for c in spec}
            return spec

        monkeypatch.chdir(tmp_path)             # -debug writes test_pic_*.jpg to the current folder
        monkeypatch.setattr(pst, "draw_contours", draw)
        monkeypatch.setattr(pst, "overlay_classes", classes)
        monkeypatch.setattr(pst, "write_overlay_key", lambda *a: None)
        monkeypatch.setattr(sys, "argv", ["plaque_size_tool.py", "-d", folder, "-p", mm,
                                          "-o", str(tmp_path / os.path.basename(folder))] + flags)
        monkeypatch.setattr(pst, "out_dir_path", pst.out_dir_path)
        pst.main()
        monkeypatch.undo()
        assert len(record) == len(glob.glob(os.path.join(folder, "*.tif")))
        for i, r in enumerate(record):
            assert r["key"] == _seen(r["out"], r["base"]), (folder, i)
            seen_red += (255, 0, 0) in r["key"]
    assert (seen_red > 0) == (flags == ["-debug"])          # the red class is now really shown


def test_vcli3_a_class_painted_over_is_not_keyed(monkeypatch):
    import pandas as pd
    monkeypatch.setattr(pst, "debug_mode", True)
    base = np.full((20, 20, 3), 100, np.uint8)              # a photo of exactly the grey
    out = base.copy()
    out[5, 5] = pst.PLAQUE_BGR
    one = pd.DataFrame({"x": [1]})
    names = [c[0] for c in pst.overlay_classes(one, one, one, one.iloc[:0], drawn=(out, base))]
    assert names == ["detected plaque"]


# --------------------------------------------------------------------------- #
#  V-cli-1 (fixed by the supervisor) and V-cli-9: empty and unsized tables
# --------------------------------------------------------------------------- #
QC_HEADER = "INDEX_COL,AREA_PXL,DIAMETER_PXL,AREA_MM2,DIAMETER_MM,MEAN_GRAY,TURBIDITY_REL,QC_FLAG,QC_REASON\n"
TIDY = "SAMPLE,PLATE,MODE,DIAMETER_MM,QC_FLAG\n"


def test_vcli1_compile_excel_takes_a_plate_with_zero_plaques(tmp_path):
    pytest.importorskip("openpyxl")
    import pandas as pd
    for photo, rows in (("p1", "1,100,11,3.14,2.0,5,0.1,,\n"), ("p2", "")):
        folder = tmp_path / "root" / "WT" / photo
        folder.mkdir(parents=True)
        (folder / (photo + "_normal.csv")).write_text(QC_HEADER + rows)
    r = _cli("compile_excel.py", "--root", "root", "--out", str(tmp_path / "c.xlsx"), cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    sheet = pd.read_excel(tmp_path / "c.xlsx", sheet_name="Summary (per replicate)")
    assert sheet["PLATE"].tolist() == ["p1", "p2"]
    assert sheet["normal_count"].tolist() == [1, 0]
    assert sheet["normal_median_mm"].tolist()[0] == 2.0 and pd.isna(sheet["normal_median_mm"][1])


def test_vcli1_make_figure_takes_a_plate_with_no_sized_row(tmp_path):
    (tmp_path / "t.csv").write_text(TIDY + "WT,p1,normal,1.0,\nWT,p1,normal,1.2,\n"
                                    "WT,p2,normal,0.3,CORE?\nWT,p2,normal,0.4,NO_SIZE\n")
    r = _cli("make_figure.py", "--csv", "t.csv", "--out", "fig", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert "Sizes from 2 of 4 plaques" in r.stdout and "1 samples | 2 plaques" in r.stdout
    assert (tmp_path / "fig.png").is_file()


@pytest.mark.parametrize("rows", ["", "WT,p1,normal,0.3,CORE?\n"], ids=["header-only", "all-unsized"])
def test_vcli9_make_figure_refuses_a_table_with_nothing_to_plot(rows, tmp_path):
    (tmp_path / "t.csv").write_text(TIDY + rows)
    r = _cli("make_figure.py", "--csv", "t.csv", "--out", "fig", cwd=tmp_path)
    assert r.returncode == 1
    assert r.stderr.strip() == ("make_figure.py: nothing to plot, t.csv has no plaque with a "
                                "DIAMETER_MM above 0 in normal mode; no figure was written.")
    assert not list(tmp_path.glob("fig*"))


# --------------------------------------------------------------------------- #
#  V-cli-6: plates of the same name in different run folders are all kept
# --------------------------------------------------------------------------- #
def _run_folder(folder, plate, n=1):
    folder.mkdir(parents=True, exist_ok=True)
    rows = "".join("%d,%d.0,3.14\n" % (i + 1, 2) for i in range(n))
    (folder / ("data-green-%s.csv" % plate)).write_text("INDEX_COL,DIAMETER_MM,AREA_MM2\n" + rows)


def _summary(path):
    import pandas as pd
    d = pd.read_csv(path / "summary.csv")
    return list(zip(d["PLATE"], d["N_PLAQUES"]))


def test_vcli6_same_named_plates_are_all_kept(tmp_path):
    top = tmp_path / "top"
    _run_folder(top / "runA" / "pl" / "Plate_1", "Plate_1", 1)
    _run_folder(top / "runB" / "pl" / "Plate_1", "Plate_1", 2)
    _run_folder(top / "runB" / "pl" / "Plate_2", "Plate_2", 3)
    images = tmp_path / "images"
    images.mkdir()
    (images / "Plate_1.tif").write_bytes(b"")
    r = _cli("summarize_plates.py", "-o", "top", "-r", "-i", "images", cwd=tmp_path)
    assert r.returncode == 0, r.stderr                      # Plate_1 is not "without a CSV"
    assert _summary(top) == [("Plate_2", 3), ("runA/pl/Plate_1", 1), ("runB/pl/Plate_1", 2)]
    assert ("NOTE: 2 plates share a name with a plate in another folder. All are in the table, "
            "named by their path under top: runA/pl/Plate_1, runB/pl/Plate_1") in r.stdout


def test_vcli6_names_stay_distinct_with_a_csv_above_its_plate_folder(tmp_path):
    _run_folder(tmp_path / "x", "Plate_1", 1)
    _run_folder(tmp_path / "x" / "Plate_1", "Plate_1", 2)
    _run_folder(tmp_path, "Plate_1", 3)
    r = _cli("summarize_plates.py", "-o", ".", "-r", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert sorted(_summary(tmp_path)) == [
        ("Plate_1", 3), ("x/Plate_1 (x/Plate_1/data-green-Plate_1.csv)", 2),
        ("x/Plate_1 (x/data-green-Plate_1.csv)", 1)]


# --------------------------------------------------------------------------- #
#  V-cli-7: --strict
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("case", ["unfinished", "collision"])
def test_vcli7_strict_exits_3_and_leaves_the_summary_alone(case, tmp_path):
    out = tmp_path / "out"
    _run_folder(out / "Plate_1", "Plate_1")
    if case == "collision":
        _run_folder(out / "again" / "Plate_1", "Plate_1")
        why = "plates in different folders share a name"
    else:
        (out / "run_metadata.json").write_text('{"complete": false}')
        why = "a Batch run did not finish"
    (out / "summary.csv").write_text("old\n")
    r = _cli("summarize_plates.py", "-o", "out", "-r", "--strict", cwd=tmp_path)
    assert r.returncode == 3
    assert r.stderr.strip() == ("ERROR: --strict: summary.csv was not written because %s "
                                "(see the NOTE above)." % why)
    assert (out / "summary.csv").read_text() == "old\n"
    r = _cli("summarize_plates.py", "-o", "out", "-r", cwd=tmp_path)      # default: as before
    assert r.returncode == 0 and "NOTE: " in r.stdout
    assert (out / "summary.csv").read_text().startswith("PLATE,")


def test_vcli7_strict_writes_a_clean_folder_and_help_states_the_codes(tmp_path):
    _run_folder(tmp_path / "out" / "Plate_1", "Plate_1")
    r = _cli("summarize_plates.py", "-o", "out", "-r", "--strict", cwd=tmp_path)
    assert r.returncode == 0 and _summary(tmp_path / "out") == [("Plate_1", 1)]
    text = " ".join(_cli("summarize_plates.py", "--help", cwd=tmp_path).stdout.split())
    assert "--strict" in text and "3 --strict refused to write" in text


# --------------------------------------------------------------------------- #
#  V-cli-9: wrong columns / a plate without a CSV.  V-cli-10: the legend text
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("header, metric, has", [
    ("name,size\na,1\n", "DIAMETER_MM", "name, size"),
    ("SAMPLE,PLATE,DIAMETER_MM\nWT,p1,1\n", "AREA_MM2", "SAMPLE, PLATE, DIAMETER_MM")])
def test_vcli9_make_figure_names_the_columns(header, metric, has, tmp_path):
    (tmp_path / "t.csv").write_text(header)
    r = _cli("make_figure.py", "--csv", "t.csv", "--metric", metric, cwd=tmp_path)
    assert r.returncode == 2
    assert r.stderr.strip() == ("make_figure.py needs the columns SAMPLE, PLATE and %s; t.csv "
                                "has: %s." % (metric, has))


def test_vcli9_summarize_images_without_a_csv_is_one_sentence_exit_1(tmp_path):
    _run_folder(tmp_path / "out", "Plate_1")
    (tmp_path / "images").mkdir()
    for name in ("Plate_1.tif", "Plate_2.tif"):
        (tmp_path / "images" / name).write_bytes(b"")
    r = _cli("summarize_plates.py", "-o", "out", "-i", "images", cwd=tmp_path)
    assert r.returncode == 1
    assert r.stderr.strip() == ("ERROR: 1 input image(s) have no CSV (see above); summary.csv was "
                                "written with them marked CSV_FOUND = False.")


def test_vcli10_legend_text_describes_the_mark_in_the_key(tmp_path):
    (tmp_path / "t.csv").write_text(TIDY + "WT,p1,normal,1.0,\nWT,p1,normal,1.2,\n")
    r = _cli("make_figure.py", "--csv", "t.csv", "--out", "fig", "--legend-key", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    text = (tmp_path / "fig_legend_text.txt").read_text()
    assert "WT (orange, filled rectangles with black outline)" in text
    assert "filled violin" not in text


# --------------------------------------------------------------------------- #
#  V-security-1: the size tool does not write through symbolic links
# --------------------------------------------------------------------------- #
def _one_plate(tmp_path):
    import shutil
    (tmp_path / "in").mkdir()
    shutil.copy(os.path.join(ROOT, "Test_plates", "large", "Plate_10.tif"), tmp_path / "in")
    return ["-d", "in", "-p", "90"]


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need privileges on Windows")
@pytest.mark.parametrize("name", [
    "data-green-Plate_10.csv", "out_Plate_10.tif", "out_Plate_10_legend_key.tif",
    "out_Plate_10_legend_key.png", "out_Plate_10_legend_text.txt", "run_metadata.json"])
def test_vsec1_a_linked_output_file_is_refused_before_measuring(name, tmp_path):
    args = _one_plate(tmp_path)
    (tmp_path / "out").mkdir()
    victim = tmp_path / "victim"
    victim.write_text("keep me")
    os.symlink(victim, tmp_path / "out" / name)
    r = _cli("plaque_size_tool.py", *args, cwd=tmp_path)
    assert r.returncode == 1
    assert r.stderr.strip() == (
        "ERROR: ./out/%s is a symbolic link, so writing there would change the file it points to; "
        "remove the link or choose another folder with -o." % name)
    assert "Processing" not in r.stdout and victim.read_text() == "keep me"
    assert os.listdir(tmp_path / "out") == [name]


def test_vsec1_the_lower_case_key_name_is_checked_too(tmp_path, monkeypatch):
    monkeypatch.setattr(pst, "_output_stems", {})
    asked = []
    monkeypatch.setattr(pst.os.path, "islink", lambda p: asked.append(os.path.basename(p)) or False)
    pst.check_out_links(str(tmp_path), ["Plate.TIF"])
    assert {"out_Plate.TIF", "out_Plate_legend_key.TIF", "out_Plate_legend_key.tif"} <= set(asked)


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need privileges on Windows")
def test_vsec1_a_dangling_link_is_refused_and_a_linked_out_folder_is_not(tmp_path):
    args = _one_plate(tmp_path)
    (tmp_path / "real").mkdir()
    os.symlink(tmp_path / "real", tmp_path / "out")             # the folder the user chose
    os.symlink(tmp_path / "nowhere", tmp_path / "real" / "run_metadata.json")
    assert _cli("plaque_size_tool.py", *args, cwd=tmp_path).returncode == 1
    assert not (tmp_path / "nowhere").exists()
    os.remove(tmp_path / "real" / "run_metadata.json")          # inside pytest's tmp_path
    r = _cli("plaque_size_tool.py", *args, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "real" / "data-green-Plate_10.csv").is_file()


# --------------------------------------------------------------------------- #
#  S5: the declared size of an image is read before it is decoded
# --------------------------------------------------------------------------- #
def _png_header(path, width, height):
    """A PNG of a few bytes that declares width x height (its pixel data is missing)."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(b"\0")) + chunk(b"IEND", b""))


@pytest.mark.parametrize("width, height, decoded, message", [
    (9999, 10000, True, None),
    (10000, 10000, True, "  WARNING: large image, 10000 x 10000 pixels (100 megapixels); measuring "
                         "it needs a lot of memory and time."),
    (20000, 10000, True, "  WARNING: large image, 20000 x 10000 pixels (200 megapixels)"),
    (40000, 30000, False, "(ValueError: it declares 40000 x 30000 pixels (1200 megapixels), above "
                          "the limit of 1000; measure a smaller copy of the image); skipping it")])
def test_s5_declared_size_is_checked_before_decoding(width, height, decoded, message, tmp_path,
                                                     monkeypatch, capsys):
    from PIL import Image
    _png_header(tmp_path / "big.png", width, height)
    calls = []

    def no_decode(path):
        calls.append(path)
        raise RuntimeError("decode stubbed out")

    limit = Image.MAX_IMAGE_PIXELS
    monkeypatch.setattr(pst, "read_and_dim", no_decode)
    monkeypatch.setattr(pst, "out_dir_path", pst.out_dir_path)
    monkeypatch.setattr(sys, "argv", ["plaque_size_tool.py", "-i", str(tmp_path / "big.png"),
                                      "-o", str(tmp_path / "out")])
    with pytest.raises(SystemExit) as stop:
        pst.main()
    out = capsys.readouterr().out
    assert stop.value.code == 1 and bool(calls) == decoded
    assert ("WARNING: large image" in out) == (decoded and message is not None)
    assert message is None or message in out
    assert Image.MAX_IMAGE_PIXELS == limit


def test_s5_the_image_librarys_own_limit_is_kept_and_reported_plainly(tmp_path, monkeypatch, capsys):
    """Supervisor's rule on S5: the size tool does not raise Pillow's decompression guard (JPEG,
    HEIC and brightened images are read through it); above it the user gets one plain line."""
    from PIL import Image
    _png_header(tmp_path / "big.png", 15000, 14000)              # 210 megapixels: WARNING band
    limit = Image.MAX_IMAGE_PIXELS
    seen = []

    def decode(path):
        seen.append(Image.MAX_IMAGE_PIXELS)
        with Image.open(path):                                   # Pillow refuses, as before
            pass

    monkeypatch.setattr(pst, "read_and_dim", decode)
    monkeypatch.setattr(pst, "out_dir_path", pst.out_dir_path)
    monkeypatch.setattr(sys, "argv", ["plaque_size_tool.py", "-i", str(tmp_path / "big.png"),
                                      "-o", str(tmp_path / "out")])
    with pytest.raises(SystemExit) as stop:
        pst.main()
    out = capsys.readouterr().out
    assert stop.value.code == 1 and seen == [limit] and Image.MAX_IMAGE_PIXELS == limit
    assert "WARNING: large image, 15000 x 14000 pixels (210 megapixels)" in out
    assert ("could not be processed (it has more pixels than the image library accepts for this "
            "kind of file (about 178 megapixels)); measure a smaller copy of the image") in out
    assert "Traceback" not in out and "bomb" not in out.lower()
