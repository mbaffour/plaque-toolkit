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
