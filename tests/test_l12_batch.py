"""Improvement loop 2026-12, lane "batch": the folder-batch module and the Fiji bundle."""
import json
import os
import shutil
import sys

import cv2
import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import batch_measure, engine_api, fiji_export   # noqa: E402


# =========================================================================== UX-U11: Fiji map key
def _fiji_inputs():
    img = np.full((500, 500, 3), 120, np.uint8)
    plate = {"center": (250, 250), "radius": 230}
    plaques = [{"center": (x, y), "radius": 12.0, "area_pxl": 452.0, "kind": "circle",
                "source": "auto"} for x, y in ((180, 160), (300, 310))]
    return plaques, img, plate


def test_u11_fiji_map_ships_its_legend_key_and_text(tmp_path):
    plaques, img, plate = _fiji_inputs()
    info = fiji_export.save_bundle(plaques, img, plate, 0.2, 120.0, str(tmp_path), "p1")
    key_png = tmp_path / "p1_map_legend_key.png"
    text = tmp_path / "p1_map_legend_text.txt"
    assert info["legend_key"] == str(key_png) and info["legend_text"] == str(text)
    assert text.read_text() == "Plaque centres, numbered as in the app (red, filled circles).\n"
    k = cv2.imread(str(key_png))
    assert ((k[:, :, 2] > 240) & (k[:, :, 1] < 15) & (k[:, :, 0] < 15)).sum() > 20   # the red dot
    # the dot on the map is the colour the key shows
    m = cv2.imread(info["map"])
    x0, y0 = 250 - 237, 250 - 237                        # crop box: radius * 1.03
    assert tuple(m[160 - y0, 180 - x0]) == (0, 0, 255)
    assert "p1_map_legend_key.png" in open(info["readme"], encoding="utf-8").read()


def test_u11_key_on_figure_is_the_same_key_and_leaves_the_map_pixels(tmp_path):
    import plaque_gui as pgui
    plaques, img, plate = _fiji_inputs()
    off = fiji_export.save_bundle(plaques, img, plate, 0.2, 120.0, str(tmp_path / "off"), "p1")
    on = fiji_export.save_bundle(plaques, img, plate, 0.2, 120.0, str(tmp_path / "on"), "p1",
                                 key_on_figure=True)
    a, b = cv2.imread(off["map"]), cv2.imread(on["map"])
    h, w = a.shape[:2]
    assert b.shape[0] * b.shape[1] > h * w and np.array_equal(b[:h, :w], a)
    patch = pgui.key_image_for(a.shape, fiji_export.map_key(len(plaques)))
    x, y = pgui.key_origin(a.shape, patch.shape)
    assert np.array_equal(b[y:y + patch.shape[0], x:x + patch.shape[1]], patch)


def test_u11_no_plaques_no_key_and_no_stale_key(tmp_path):
    plaques, img, plate = _fiji_inputs()
    fiji_export.save_bundle(plaques, img, plate, 0.2, 120.0, str(tmp_path), "p1")
    info = fiji_export.save_bundle([], img, plate, 0.2, 120.0, str(tmp_path), "p1")
    assert info["legend_key"] is None and info["legend_text"] is None
    assert not (tmp_path / "p1_map_legend_key.png").exists()
    assert not (tmp_path / "p1_map_legend_text.txt").exists()


# =========================================================================== helpers
SAMPLE = os.path.join(ROOT, "Test_plates", "small", "Plate_1.tif")


def _folder(tmp_path, *names, source=SAMPLE):
    d = tmp_path / "in"
    d.mkdir(exist_ok=True)
    img = cv2.imread(source)
    for n in names:
        if os.path.splitext(n)[1].lower() in (".tif", ".tiff"):
            shutil.copy(source, d / n)
        else:
            assert cv2.imwrite(str(d / n), img)
    return str(d)


def _kill_at(prefix):
    def progress(line):
        if line.startswith(prefix):
            raise KeyboardInterrupt
    return progress


# =========================================================================== ROB-F9: killed run
def test_f9_a_killed_run_leaves_nothing_that_looks_complete(tmp_path):
    folder, out = _folder(tmp_path, "p1.tif", "p2.tif"), str(tmp_path / "out")
    batch_measure.batch_measure(folder, out_dir=out)
    assert batch_measure.run_status(out) is True
    old = open(os.path.join(out, "per_plate.csv"), "rb").read()

    with pytest.raises(KeyboardInterrupt):
        batch_measure.batch_measure(folder, out_dir=out, progress=_kill_at("2/"))
    assert batch_measure.run_status(out) is False
    assert not os.path.exists(os.path.join(out, "per_plate.csv"))
    assert not os.path.exists(os.path.join(out, "all_plaques.csv"))
    assert open(os.path.join(out, "stale_per_plate.csv"), "rb").read() == old

    batch_measure.batch_measure(folder, out_dir=out)         # the next full run tidies up
    assert batch_measure.run_status(out) is True
    assert sorted(f for f in os.listdir(out) if not os.path.isdir(os.path.join(out, f))) == [
        "all_plaques.csv", "per_plate.csv", "run_metadata.json"]
    meta = json.load(open(os.path.join(out, "run_metadata.json")))
    assert [m["complete"] for m in meta["previous_runs"]] == [False, True]   # one record per run


def test_f9_a_failed_write_leaves_no_half_file(tmp_path, monkeypatch):
    import pandas as pd
    folder, out = _folder(tmp_path, "p1.tif"), str(tmp_path / "out")
    real = pd.DataFrame.to_csv

    def disk_full(self, path=None, *a, **k):
        if "all_plaques" in str(path):
            with open(path, "w") as fh:
                fh.write("IMAGE,IND")
            raise OSError(28, "No space left on device")
        return real(self, path, *a, **k)

    monkeypatch.setattr(pd.DataFrame, "to_csv", disk_full)
    with pytest.raises(OSError):
        batch_measure.batch_measure(folder, out_dir=out)
    assert batch_measure.run_status(out) is False
    assert not os.path.exists(os.path.join(out, "all_plaques.csv"))
    assert not [f for f in os.listdir(out) if f.startswith(".tmp")]


def test_f9_status_of_a_folder_without_a_marker_is_unknown(tmp_path):
    assert batch_measure.run_status(str(tmp_path)) is None
    (tmp_path / "run_metadata.json").write_text('{"tool": "app/batch_measure.py"}')
    assert batch_measure.run_status(str(tmp_path)) is None


# =========================================================================== ROB-F5: same stem
def test_f5_same_stem_images_get_their_own_folders_and_files(tmp_path):
    folder, out = _folder(tmp_path, "a.tif", "a.png", "A.jpg", "a_png.tif", "b.tif"), str(tmp_path / "o")
    res = batch_measure.batch_measure(folder, out_dir=out)
    names = res["output_names"]
    assert names["b.tif"] == "b" and names["a_png.tif"] == "a_png"       # no clash: unchanged
    assert names["a.tif"] == "a_tif" and names["A.jpg"] == "A_jpg"
    assert names["a.png"] == "a_png_2"                                   # a_png is taken
    for n in names.values():
        for f in ("data-green-%s.csv" % n, "out_%s_legend_text.txt" % n):
            assert os.path.isfile(os.path.join(out, n, f)), f
    assert len({v.lower() for v in names.values()}) == 5
    meta = json.load(open(os.path.join(out, "run_metadata.json")))
    assert {m["file"]: m["output_name"] for m in meta["images"]} == names
    import summarize_plates                                              # one row per image
    assert len(summarize_plates._find_csvs(out, recursive=True)) == 5


# =========================================================================== ROB-F11 / F10
def test_f11_appledouble_files_are_skipped_silently(tmp_path):
    folder = _folder(tmp_path, "a.tif")
    open(os.path.join(folder, "._a.tif"), "wb").write(b"\x00\x05\x16\x07")
    res = batch_measure.batch_measure(folder, out_dir=str(tmp_path / "o"))
    assert res["n_images"] == 1 and res["errors"] == []
    assert res["skipped"] == [] and res["skipped_note"] == ""


def test_f10_files_skipped_for_their_name_or_type_are_listed(tmp_path, capsys):
    folder = _folder(tmp_path, "a.tif", "out_x.tif", "overlay_y.png", "b.bmp", "c.webp")
    open(os.path.join(folder, "notes.txt"), "w").write("not an image")
    res = batch_measure.batch_measure(folder, out_dir=str(tmp_path / "o"))
    assert res["n_images"] == 1
    assert [s["file"] for s in res["skipped"]] == ["b.bmp", "c.webp", "out_x.tif", "overlay_y.png"]
    assert res["skipped_note"] == (
        "4 files were not measured: b.bmp (.bmp is not read; save it as TIFF, PNG or JPEG); "
        "c.webp (.webp is not read; save it as TIFF, PNG or JPEG); "
        "out_x.tif (names starting out_ are taken for the toolkit's own output; rename it); "
        "overlay_y.png (names starting overlay_ are taken for the toolkit's own output; rename it).")
    meta = json.load(open(tmp_path / "o" / "run_metadata.json"))
    assert meta["skipped_files"] == res["skipped"]
    assert batch_measure.main([folder, "--out", str(tmp_path / "o2")]) == 0
    assert res["skipped_note"] in capsys.readouterr().out


# =========================================================================== ROB-F13: folder, cancel
@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="needs a folder this user cannot write")
def test_f13_an_unwritable_output_folder_is_refused_before_measuring(tmp_path, monkeypatch, capsys):
    folder = _folder(tmp_path, "a.tif")
    ro = tmp_path / "ro"
    ro.mkdir()
    calls = []
    monkeypatch.setattr(engine_api, "detect_single", lambda *a, **k: calls.append(1))
    out = str(ro / "results")
    want = ("Results cannot be saved in %s: you do not have permission to write there. "
            "Choose another output folder." % out)
    os.chmod(ro, 0o555)
    try:
        with pytest.raises(batch_measure.OutputFolderError) as err:
            batch_measure.batch_measure(folder, out_dir=out)
        assert str(err.value) == want
        with pytest.raises(batch_measure.OutputFolderError):
            batch_measure.check_output_folder(str(ro))          # exists, but read-only
        assert batch_measure.main([folder, "--out", out]) == 1
    finally:
        os.chmod(ro, 0o755)
    assert calls == [] and want in capsys.readouterr().err and os.listdir(ro) == []


def test_f13_cancel_stops_between_images_and_marks_the_run_incomplete(tmp_path):
    folder, out = _folder(tmp_path, "p1.tif", "p2.tif", "p3.tif"), str(tmp_path / "o")
    done = []
    # one at a time (L12 SP-4: with a pool, the plates already being measured are kept;
    # the pool's cancel is in tests/test_l12_batch2.py)
    res = batch_measure.batch_measure(folder, out_dir=out, progress=done.append,
                                      should_cancel=lambda: len(done) >= 1, workers=1)
    assert res["cancelled"] is True and res["n_images"] == 3
    assert list(res["summary_df"]["image"]) == ["p1.tif"]
    assert batch_measure.run_status(out) is False
    assert not os.path.exists(os.path.join(out, "per_plate.csv"))
    assert json.load(open(os.path.join(out, "run_metadata.json")))["cancelled"] is True
    assert batch_measure.batch_measure(folder, out_dir=out)["cancelled"] is False


# =========================================================================== ROB-F15
def test_f15_the_command_exits_non_zero_when_an_image_failed(tmp_path):
    folder = _folder(tmp_path, "a.tif")
    assert batch_measure.main([folder, "--out", str(tmp_path / "ok")]) == 0
    open(os.path.join(folder, "broken.png"), "w").write("x")
    assert batch_measure.main([folder, "--out", str(tmp_path / "bad")]) == 1
    assert batch_measure.run_status(str(tmp_path / "bad")) is True       # it did go through all


def test_f15_no_future_warning_from_blank_and_uncalibrated_plates(tmp_path):
    import warnings
    folder = _folder(tmp_path, "a.tif")
    img = cv2.imread(SAMPLE)
    h, w = img.shape[:2]
    cv2.imwrite(os.path.join(folder, "b_crop.png"), img[h // 4:3 * h // 4, w // 4:3 * w // 4])
    cv2.imwrite(os.path.join(folder, "c_blank.png"), np.full((600, 600, 3), 120, np.uint8))
    with warnings.catch_warnings():
        warnings.filterwarnings("error", category=FutureWarning, message=".*DataFrame concatenation.*")
        res = batch_measure.batch_measure(folder, out_dir=str(tmp_path / "o"))
    df = res["all_df"]
    assert res["errors"] == [] and list(df.columns)[:3] == ["IMAGE", "INDEX", "AREA_PXL"]
    crop = df[df["IMAGE"] == "b_crop.png"]
    assert len(crop) and crop["DIAMETER_MM"].isna().all()      # no dish: the mm cells stay empty
    assert df[df["IMAGE"] == "a.tif"]["DIAMETER_MM"].notna().all()
