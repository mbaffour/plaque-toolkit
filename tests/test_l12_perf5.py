"""Lane "perf5" of the 2026-12 loop: memory of a measurement, how many plates Batch measures at
once, and what still froze the window (first use of SciPy, loading a large study, large tables).
Synthetic inputs with fixed seeds and bundled plates only."""
import os
import subprocess
import sys
import tracemalloc

import cv2
import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import plaque_size_tool as pst  # noqa: E402


def _files(folder, but=("run_metadata.json",)):
    out = {}
    for r, _d, fs in os.walk(str(folder)):
        for f in fs:
            if f not in but:
                with open(os.path.join(r, f), "rb") as fh:
                    out[os.path.relpath(os.path.join(r, f), str(folder))] = fh.read()
    return out


# ------------------------------------------------------------------ perf-1 memory per plaque
W, H, DRAWN = 3333, 2500, 300                       # 8.3 megapixels, inside the tuned dish size
FULL_MASKS_MB = W * H * DRAWN / 1048576.0           # what one mask per plaque takes: 2384 MB


def _photo():
    rng = np.random.default_rng(7)
    radius, cx, cy = int(.45 * H), W // 2, H // 2
    im = np.full((H, W), 20, np.uint8)
    cv2.circle(im, (cx, cy), radius, 150, -1)
    cv2.circle(im, (cx, cy), int(radius * .97), 95, -1)
    spots = []
    while len(spots) < DRAWN:
        a, q = rng.uniform(0, 2 * np.pi), np.sqrt(rng.uniform(0, .85 ** 2)) * radius
        r = rng.uniform(.014, .020) * radius
        x, y = cx + q * np.cos(a), cy + q * np.sin(a)
        if all((x - u) ** 2 + (y - v) ** 2 > (1.6 * (r + s)) ** 2 for u, v, s in spots):
            spots.append((x, y, r))
    for i, (x, y, r) in enumerate(spots):           # not all equally clear: the means differ
        cv2.circle(im, (int(x), int(y)), int(r), 35 + i % 20, -1)
    im = cv2.GaussianBlur(im, (0, 0), H / 1500.0).astype(np.float32)
    im += np.random.default_rng(8).normal(0, 2, im.shape).astype(np.float32)
    return cv2.cvtColor(np.clip(im, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


@pytest.fixture(scope="module")
def big_photo(tmp_path_factory):
    path = tmp_path_factory.mktemp("perf5") / "big.tif"
    cv2.imwrite(str(path), _photo())
    return str(path)


# The code before perf-1 (fb08e94), with one full-photo mask alive at a time so that the
# reference itself does not need 2.5 GB.
OLD_PATH = '''
import cv2, numpy as np
def full_mask(shape, c):
    mask = np.zeros(shape[:2], dtype="uint8")
    cv2.drawContours(mask, [np.asarray(c, dtype=np.int32)], -1, 255, -1)
    return mask
def old_mean(img, contour):
    return cv2.mean(img, full_mask(img.shape, contour))[0]
def old_numbers(gray, dish, hulls):
    """(lawn, [mean per plaque]) not rounded"""
    region = np.full(gray.shape[:2], 255, np.uint8) if dish is None else full_mask(gray.shape, dish)
    for h in hulls:
        region[full_mask(gray.shape, h) > 0] = 0
    vals = gray[region > 0]
    return float(np.median(vals if vals.size else gray.ravel())), [old_mean(gray, h) for h in hulls]
def old_add_turbidity(orig_bgr, plate_df, green_df):
    green_df = green_df.copy()
    gray = cv2.cvtColor(orig_bgr, cv2.COLOR_BGR2GRAY)
    dish = plate_df.loc[plate_df['ENCL_DIAMETER_PXL'].idxmax(), 'HULL'] if len(plate_df) else None
    lawn, means = old_numbers(gray, dish, list(green_df['HULL']))
    green_df['MEAN_GRAY'] = [round(v, 2) for v in means]
    green_df['TURBIDITY_REL'] = [round(v, 3) for v in pst.turbidity_indices(means, lawn)]
    return green_df
'''


def _old():
    ns = {"pst": pst}
    exec(OLD_PATH, ns)
    return ns


def _run_tool(cwd, photo, old=False):
    """The size tool in its own process; returns its peak resident memory in MB."""
    code = ("import sys\nsys.path.insert(0, %r)\nimport plaque_size_tool as pst\n" % ROOT
            + (OLD_PATH + "pst.add_turbidity = old_add_turbidity\n"
               "pst.get_mean_grey_colour = old_mean\n" if old else "")
            + "sys.argv = ['plaque_size_tool.py', '-i', %r, '-p', '90', '-o', 'out', '--qc', "
              "'--key-on-figure', '-debug']\npst.main()\n" % photo
            + "import resource\nr = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss\n"
              "print('PEAK', r / (1048576.0 if sys.platform == 'darwin' else 1024.0))\n")
    os.makedirs(str(cwd))
    r = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(cwd), capture_output=True,
                       text=True, timeout=600)
    assert r.returncode == 0, r.stderr
    assert "plaques were found" in r.stdout
    return float(r.stdout.rsplit("PEAK", 1)[1])


@pytest.mark.skipif(sys.platform == "win32", reason="the resource module is POSIX only")
def test_perf1_peak_memory_and_the_same_files(big_photo, tmp_path):
    """Measured on fb08e94: 2.5-2.7 GB footprint; now about 0.2 GB. Bound: 800 MB resident."""
    peak = _run_tool(tmp_path / "new", big_photo)
    assert peak < 800, "peak %.0f MB" % peak
    _run_tool(tmp_path / "old", big_photo, old=True)
    new, old = _files(tmp_path / "new"), _files(tmp_path / "old")
    csv = os.path.join("out", "data-green-big.csv")
    assert new[csv].count(b"\n") > 250                      # the plaques really are there
    assert sorted(new) == sorted(old) and len(new) >= 12    # CSV, overlay, key, text, debug
    assert [f for f in new if new[f] != old[f]] == []


def test_perf1_turbidity_does_not_hold_a_mask_per_plaque():
    """What numpy (OpenCV's arrays included) allocates in add_turbidity: a few photos, not 300."""
    im = np.full((H, W, 3), 90, np.uint8)
    hulls = [cv2.convexHull(cv2.ellipse2Poly((60 + 90 * (i % 35), 60 + 90 * (i // 35)), (20, 15),
                                             i, 0, 360, 10)) for i in range(DRAWN)]
    green = pd.DataFrame({"HULL": hulls})
    pst.add_turbidity(im[:200, :200], pd.DataFrame(), green[:1])        # imports are not counted
    tracemalloc.start()
    try:
        pst.add_turbidity(im, pd.DataFrame(), green)
        peak = tracemalloc.get_traced_memory()[1] / 1048576.0
    finally:
        tracemalloc.stop()
    assert peak < 200 < FULL_MASKS_MB / 10


def test_perf1_means_and_lawn_are_exactly_the_old_numbers():
    """Unrounded, on noise, for outlines inside, on and across every border of the image."""
    rng = np.random.default_rng(3)
    gray = rng.integers(0, 256, (300, 400), dtype=np.uint8)
    colour = rng.integers(0, 256, (300, 400, 3), dtype=np.uint8)
    old, hulls = _old(), []
    for _ in range(300):
        c = np.array([rng.uniform(-15, 415), rng.uniform(-15, 315)])
        pts = c + rng.normal(0, rng.uniform(1, 18), (int(rng.integers(1, 14)), 2))
        hulls.append(cv2.convexHull(pts.astype(np.int32)))
    ragged = [np.array(h[::-1]) for h in hulls] + [
        (c + rng.normal(0, 12, (9, 2))).astype(np.int32).reshape(-1, 1, 2)      # self-crossing
        for c in rng.uniform(30, 270, (100, 2))]
    for img in (gray, colour):
        assert [pst.get_mean_grey_colour(img, h) for h in hulls + ragged] == \
               [old["old_mean"](img, h) for h in hulls + ragged]
    dish = cv2.convexHull(cv2.ellipse2Poly((200, 150), (170, 140), 0, 0, 360, 5))
    for d in (None, dish):
        lawn, _ = old["old_numbers"](gray, d, hulls[:40])
        mask = None if d is None else pst._mask_from_contour(gray.shape, d)
        assert pst.estimate_lawn_gray(gray, mask, exclude_contours=hulls[:40]) == lawn
        # the callers that still pass masks get the same number
        assert pst.estimate_lawn_gray(
            gray, mask, [pst._mask_from_contour(gray.shape, h) for h in hulls[:40]]) == lawn
    everything = [np.array([[0, 0], [399, 0], [399, 299], [0, 299]])]         # no lawn left
    assert pst.estimate_lawn_gray(gray, None, exclude_contours=everything) == float(np.median(gray))
