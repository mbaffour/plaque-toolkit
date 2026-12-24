"""Improvement loop 2026-12, lane "batch2": legend keys from the batch, parallel plates, stale
per-image files."""
import os
import shutil
import sys

import cv2
import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import batch_key, batch_measure          # noqa: E402
from plaque_stats import legend_key                # noqa: E402

SMALL = os.path.join(ROOT, "Test_plates", "small", "Plate_1.tif")
LARGE = os.path.join(ROOT, "Test_plates", "large", "Plate_6.tif")


def _folder(tmp_path, **sources):
    """A batch folder {name__ext: source image}."""
    d = tmp_path / "in"
    d.mkdir(exist_ok=True)
    for name, src in sources.items():
        name = name.replace("__", ".")
        if name.endswith(".tif"):
            shutil.copy(src, d / name)
        else:
            assert cv2.imwrite(str(d / name), cv2.imread(src))
    return str(d)


def _blank(tmp_path):
    p = str(tmp_path / "blank_source.png")
    cv2.imwrite(p, np.full((600, 600, 3), 120, np.uint8))
    return p


# =========================================================================== item 1: one key
def test_keys_are_returned_and_are_the_ones_beside_the_overlays(tmp_path):
    folder = _folder(tmp_path, a__tif=SMALL, b__tif=LARGE, c__png=_blank(tmp_path))
    out = str(tmp_path / "o")
    res = batch_measure.batch_measure(folder, out_dir=out, scale="auto")
    assert sorted(res["keys"]) == ["a.tif", "b.tif"]                    # no plaques: no key
    assert res["all_df"].attrs["keys"] == res["keys"]
    for image, key in res["keys"].items():
        stem = image[:-4]
        beside = os.path.join(out, stem, "out_%s_legend_text.txt" % stem)
        text = open(beside, encoding="utf-8").read().strip()
        assert legend_key.text_starter(key) == text
        assert batch_key.run_text(res["all_df"], [image]) == text


def test_the_key_of_several_plates_merges_rows_in_class_order_with_every_reason():
    import pandas as pd
    import plaque_gui as pgui
    rows = {c: (pgui.PLAQUE_CLASSES[c][1], pgui.PLAQUE_CLASSES[c][2]) for c in pgui.CLASS_ORDER}

    def key(*spec):
        return pgui.outline_key([(n,) + rows[c] for c, n in spec])
    df = pd.DataFrame()
    df.attrs["keys"] = {
        "1.tif": key(("auto", "auto-detected"), ("nosize", "size not used: split piece too overlapped")),
        "2.tif": key(("manual", "added by hand"),
                     ("nosize", "size not used: outlined at the dark centre only / "
                                "split piece too overlapped"))}
    assert batch_key.run_text(df, ["2.tif", "1.tif"]) == (
        "auto-detected (green, solid line); added by hand (blue, solid line); size not used: "
        "split piece too overlapped / outlined at the dark centre only (cyan, dotted line).")
    assert batch_key.run_key(df, ["x.tif"]) is None and batch_key.run_text(None, []) == ""
