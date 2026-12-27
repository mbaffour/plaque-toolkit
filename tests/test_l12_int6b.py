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
