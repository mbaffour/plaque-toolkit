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
