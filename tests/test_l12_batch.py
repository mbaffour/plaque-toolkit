"""Improvement loop 2026-12, lane "batch": the folder-batch module and the Fiji bundle."""
import os
import sys

import cv2
import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import fiji_export                              # noqa: E402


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
