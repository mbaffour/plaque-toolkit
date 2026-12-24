"""L12 engine2 lane: speed of the detection path (identical results), outline line types,
the unfinished-Batch note of summarize_plates."""
import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2                                          # noqa: E402
import plaque_size_tool as pst                      # noqa: E402

PLATE_6 = os.path.join(ROOT, "Test_plates", "large", "Plate_6.tif")


# --------------------------------------------------------------------------- #
#  SP-7: prepare_df / filter_contours without DataFrame.apply(axis=1)
# --------------------------------------------------------------------------- #
def _apply_prepare(contours):
    """The row-wise-apply version that shipped before, kept as the reference."""
    obj = np.empty(len(contours), dtype=object)
    for i in range(len(contours)):
        obj[i] = contours[i]
    df = pd.DataFrame({'CONTOURS': obj})
    df['HULL'] = df.apply(lambda x: cv2.convexHull(x['CONTOURS']), axis=1)
    df['AREA_PXL'] = df.apply(lambda x: cv2.contourArea(x['HULL']), axis=1)
    circle = df.apply(lambda x: cv2.minEnclosingCircle(x['HULL']), axis=1)
    df['ENCL_CENTER'] = circle.str[0]
    df['ENCL_DIAMETER_PXL'] = circle.str[1] * 2
    df['PERIMETER_PXL'] = df.apply(lambda x: f"{cv2.arcLength(x['HULL'], True):.2f}", axis=1)
    return df


def _apply_masks(df, image_size, small, sensitive):
    pmin = image_size[1] / 15
    gmin, gdiam = pmin, 12 if small else 30
    if sensitive:
        gmin, gdiam = 25, 5
    diff = pst.calc_AREA_PXL_diff
    tests = (
        lambda x: x['AREA_PXL'] < 100000 and x['AREA_PXL'] > gmin
        and diff(x) < 0.21 and x['ENCL_DIAMETER_PXL'] > gdiam,
        lambda x: x['AREA_PXL'] > pmin and diff(x) > 0.21 and x['ENCL_DIAMETER_PXL'] < 30,
        lambda x: x['AREA_PXL'] < pmin or diff(x) > 0.21,
        lambda x: x['AREA_PXL'] > 100000 and diff(x) < 0.21,
    )
    return [list(df.index[df.apply(t, axis=1)]) for t in tests]    # green, red, other, plate


@pytest.fixture(scope="module")
def plate6():
    image = pst.read_and_dim(PLATE_6)[0]
    binary = pst.process_image(image, 2.5)[0]
    return pst.get_contours(binary), binary.shape


@pytest.mark.parametrize("small,sensitive", [(False, False), (True, False), (False, True)])
@pytest.mark.parametrize("take", [None, 1])
def test_sp7_same_table_and_same_gates_without_apply(plate6, monkeypatch, small, sensitive, take):
    contours, size = plate6
    contours = contours[:take]
    monkeypatch.setattr(pst, "small_plaques", small)
    monkeypatch.setattr(pst, "sensitive", sensitive)
    ref = _apply_prepare(contours)
    ref_groups = _apply_masks(ref, size, small, sensitive)

    def no_apply(self, *a, **k):
        raise AssertionError("row-wise DataFrame.apply is back in the detection path")
    monkeypatch.setattr(pd.DataFrame, "apply", no_apply)
    got = pst.prepare_df(contours)
    groups = pst.filter_contours(contours, size)

    assert list(got.columns) == list(ref.columns)
    assert got.dtypes.tolist() == ref.dtypes.tolist()
    for col in ("AREA_PXL", "ENCL_DIAMETER_PXL", "PERIMETER_PXL", "ENCL_CENTER"):
        assert got[col].tolist() == ref[col].tolist()          # exact, not approximate
    assert all(np.array_equal(a, b) for a, b in zip(got["HULL"], ref["HULL"]))
    assert [list(g["INDEX_COL"]) for g in groups] == ref_groups
    if take is None:
        assert len(ref_groups[0]) > 20                          # the plate really has plaques


def test_sp7_no_contours_still_gives_four_empty_tables():
    for df in pst.filter_contours([], (100, 100)):
        assert len(df) == 0 and list(df.columns) == ["INDEX_COL"]      # as before SP-7


# --------------------------------------------------------------------------- #
#  SP-8: mean grey from the plaque's bounding box
# --------------------------------------------------------------------------- #
def _shapes(width, height, n=600):
    """Circles and freehand polygons inside, across and wholly off the image."""
    rng = np.random.default_rng(3)
    for i in range(n):
        cx = float(rng.uniform(-60, width + 60))
        cy = float(rng.uniform(-60, height + 60))
        r = float(rng.uniform(0.3, 45))
        yield {"kind": "circle", "center": (cx, cy), "radius": r}
        k = int(rng.integers(1, 9))                    # 1 and 2 points included
        pts = np.column_stack([cx + rng.uniform(-r, r, k), cy + rng.uniform(-r, r, k)])
        contour = np.round(pts).astype(np.int32)
        yield {"kind": "contour", "contour": contour if i % 2 else contour.reshape(-1, 1, 2)}


def test_sp8_bounding_box_mean_equals_the_full_image_mask():
    import plaque_gui as pgui
    gray = np.random.default_rng(5).integers(0, 256, (211, 307)).astype(np.uint8)
    shapes = list(_shapes(307, 211))
    full = [pst.mean_gray_in_mask(gray, pgui._plaque_mask(gray.shape, p)) for p in shapes]
    assert [pgui.plaque_mean_gray(gray, p) for p in shapes] == full      # exact
    assert 0.0 in full and len(set(full)) > 500      # off-image ones, and really varied


def test_sp8_tables_no_longer_build_a_full_image_mask(monkeypatch, tmp_path):
    import plaque_gui as pgui
    from app import engine_api as ea
    image = cv2.imread(PLATE_6)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    plaques = [{"kind": "circle", "center": (500.0, 600.0), "radius": 14.0, "area_pxl": 615.0,
                "source": "manual"}]
    want = round(pst.mean_gray_in_mask(gray, pgui._plaque_mask(gray.shape, plaques[0])), 2)

    def full_mask(*_a):
        raise AssertionError("a full-image mask per plaque is back")
    monkeypatch.setattr(pgui, "_plaque_mask", full_mask)
    table = ea.measure_table(plaques, image, 10.0, 90.0)
    assert table["MEAN_GRAY"].tolist() == [want]
    csv = pgui.save_results(plaques, image, PLATE_6, str(tmp_path), 10.0, 90.0,
                            write_provenance=False)[0]
    assert pd.read_csv(csv)["MEAN_GRAY"].tolist() == [want]


# --------------------------------------------------------------------------- #
#  UX-U16: "watershed split" is drawn and keyed dash-dot
# --------------------------------------------------------------------------- #
def _runs(line):
    """Lengths of the lit runs of a 1-D boolean row (runs cut by either end left out)."""
    edges = np.flatnonzero(np.diff(line.astype(np.int8))) + 1
    return [int(b - a) for a, b in zip(edges, edges[1:]) if line[a]]


def _square(x0, x1, y0, y1):
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=np.int32)


def test_u16_watershed_outline_alternates_dash_and_dot():
    import plaque_gui as pgui
    img = np.zeros((420, 420, 3), np.uint8)
    name, rgb, style = pgui.PLAQUE_CLASSES["watershed"]
    assert (name, style) == ("watershed split", "dashdot")
    pgui.draw_outline(img, {"kind": "contour", "contour": _square(10, 400, 10, 400)},
                      rgb, style, 2)
    runs = _runs(img[9, 30:380].max(axis=1) > 100)            # along the top edge
    assert len(runs) >= 8
    long_ = [r > 7 for r in runs]
    assert all(a != b for a, b in zip(long_, long_[1:]))                    # dash, dot, dash
    assert max(r for r in runs if r <= 7) * 2 < min(r for r in runs if r > 7)
    others = {k: v[2] for k, v in pgui.PLAQUE_CLASSES.items() if k != "watershed"}
    assert others == {"auto": "solid", "manual": "solid", "region": "solid",
                      "overlap": "dashed", "nosize": "dotted"}


def test_u16_key_and_legend_text_say_what_is_drawn():
    import plaque_gui as pgui
    from plaque_stats import legend_key
    plaques = [{"kind": "circle", "center": (60.0, 60.0), "radius": 20.0, "area_pxl": 1256.0,
                "source": s} for s in ("manual", "watershed")]
    plaques[1]["center"] = (200.0, 60.0)
    key = pgui.plate_key(plaques)
    assert [(e["label"], e["linestyle"]) for e in key["entries"]] == [
        ("added by hand", "-"), ("watershed split", "-.")]
    assert "watershed split (purple, dot-dash line)" in legend_key.text_starter(key)
    image = np.full((300, 400, 3), 128, np.uint8)
    out = pgui.annotate_plaques(image, plaques, None, labels="none", scalebar=False, key=True)
    patch = pgui.key_image_for(image.shape, key)          # the stand-alone key picture
    x, y, w, h = pgui.figure_with_key(image, patch)[1]     # where the figure carries it
    assert np.array_equal(out[y:y + h, x:x + w], patch)


def _watershed_overlay():
    green = pd.DataFrame({"CONTOURS": [_square(20, 80, 20, 80), _square(100, 220, 20, 140)],
                          "SOURCE": ["auto", "watershed"], "INDEX_COL": [0, 1],
                          "DIAMETER_MM": [1.0, 2.0], "DIAMETER_PXL": [60.0, 120.0]})
    green["HULL"] = green["CONTOURS"]
    none = green.iloc[0:0]
    return green, none, none, none


def _solid_reference(green):
    """The overlay as draw_contours made it before U16: every outline solid."""
    ref = np.zeros((200, 260, 3), np.uint8)
    for i, row in green.iterrows():
        colour = pst.WATERSHED_BGR if row["SOURCE"] == "watershed" else pst.PLAQUE_BGR
        pst.draw_one_contour(ref, row, colour)
    return ref


def test_u16_command_line_overlay_and_key(monkeypatch):
    monkeypatch.setattr(pst, "debug_mode", False)
    frames = _watershed_overlay()
    out = pst.draw_contours(np.zeros((200, 260, 3), np.uint8), *frames)
    ref = _solid_reference(frames[0])
    assert np.array_equal(out[:, :90], ref[:, :90])             # the detected plaque: unchanged
    assert len(_runs(out[140, 101:219].max(axis=1) > 0)) >= 6   # dash-dot, not one line
    assert [s for _n, _c, s in pst.overlay_classes(*frames)] == ["solid", "dashdot"]
    key = pst.overlay_key(*frames)
    assert [e["linestyle"] for e in key["entries"]] == ["-", "-."]


def test_u16_copied_without_plaque_gui_draws_and_keys_solid(monkeypatch):
    monkeypatch.setattr(pst, "debug_mode", False)
    monkeypatch.setitem(sys.modules, "plaque_gui", None)        # import raises ImportError
    frames = _watershed_overlay()
    out = pst.draw_contours(np.zeros((200, 260, 3), np.uint8), *frames)
    assert np.array_equal(out, _solid_reference(frames[0]))
    assert [s for _n, _c, s in pst.overlay_classes(*frames)] == ["solid", "solid"]
    assert [e["linestyle"] for e in pst.overlay_key(*frames)["entries"]] == ["-", "-"]


# --------------------------------------------------------------------------- #
#  summarize_plates: say when a Batch folder's last run did not finish
# --------------------------------------------------------------------------- #
def _batch_folder(root, complete):
    plate = root / "out_batch" / "Plate_1"
    plate.mkdir(parents=True)
    (plate / "data-green-Plate_1.csv").write_text("INDEX_COL,DIAMETER_MM,AREA_MM2\n1,2.0,3.14\n")
    meta = {} if complete is None else {"complete": complete}
    (root / "out_batch" / "run_metadata.json").write_text(json.dumps(meta))
    return str(root / "out_batch")


@pytest.mark.parametrize("copied_alone", [False, True])
@pytest.mark.parametrize("complete", [False, True, None])
def test_summarize_notes_an_unfinished_batch(tmp_path, capsys, monkeypatch, complete, copied_alone):
    import summarize_plates
    if copied_alone:
        monkeypatch.setitem(sys.modules, "app.batch_measure", None)     # import fails
    out = _batch_folder(tmp_path, complete)
    summarize_plates.summarize(out, recursive=True)
    said = capsys.readouterr().out
    assert ("NOTE: the last Batch run into %s did not finish" % out in said) == (complete is False)


def test_summarize_plain_run_notes_it_and_a_folder_above_the_csvs(tmp_path, capsys):
    import summarize_plates
    out = _batch_folder(tmp_path, False)
    assert summarize_plates.summarize(out) is None              # plain run: no CSV at the top
    assert "did not finish" in capsys.readouterr().out
    summarize_plates.summarize(str(tmp_path), recursive=True)   # pointed one level higher
    assert "run into %s did not finish" % out in capsys.readouterr().out


def test_summarize_reads_the_run_status_as_the_batch_module_does(tmp_path):
    """Supervisor follow-up: summarize_plates must not import the app package (it is installed
    without it), so it reads the field itself; the two rules must stay the same."""
    import json
    import summarize_plates
    from app import batch_measure
    assert "from app" not in open(summarize_plates.__file__, encoding="utf-8").read()
    for content in (None, "{", "[]", "{}", '{"complete": true}', '{"complete": false}',
                    '{"complete": "yes"}', '{"complete": null}'):
        folder = tmp_path / ("c%d" % abs(hash(content)))
        folder.mkdir()
        if content is not None:
            (folder / "run_metadata.json").write_text(content, encoding="utf-8")
        assert summarize_plates._run_status(str(folder)) is batch_measure.run_status(str(folder))
