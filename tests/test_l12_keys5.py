"""L12 keys5: the last three pictures that came without a legend key -- the click editor's save
(and --selftest), the Precise engine's own overlay, and make_figure.py without a flag."""
import os
import shutil
import subprocess
import sys

import cv2
import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

SAMPLE_PLATE = os.path.join(ROOT, "Test_plates", "large", "Plate_10.tif")


def _files(d):
    return sorted(os.listdir(str(d)))


def _run(args, cwd):
    env = dict(os.environ, MPLBACKEND="Agg")          # never a real window
    return subprocess.run([sys.executable, "-B"] + args, cwd=str(cwd), env=env,
                          capture_output=True, text=True, timeout=300)


# --------------------------------------------------------------------------- #
#  1. plaque_gui.py: the click editor's save and --selftest
# --------------------------------------------------------------------------- #
def test_selftest_writes_the_key_and_text(tmp_path):
    r = _run([os.path.join(ROOT, "plaque_gui.py"), SAMPLE_PLATE, "-p", "90", "-small",
              "--selftest", "-o", "out"], tmp_path)
    assert r.returncode == 0, r.stderr
    out = tmp_path / "out"
    for name in ("out_Plate_10.tif", "out_Plate_10_legend_key.tif", "out_Plate_10_legend_key.png",
                 "out_Plate_10_legend_text.txt"):
        assert (out / name).exists(), (name, _files(out))
    text = (out / "out_Plate_10_legend_text.txt").read_text(encoding="utf-8")
    assert "auto-detected (" in text and "added by hand (" in text
    assert "watershed split" not in text                  # only the classes on this picture
    assert "Legend key       -> " in r.stdout and "Legend text      -> " in r.stdout


def _editor(tmp_path, **kw):
    """The editor on a bare Figure (no pyplot, no window)."""
    from matplotlib.figure import Figure
    import plaque_gui as pg
    img = np.full((300, 400, 3), 200, np.uint8)
    plaques = [{"source": "auto", "kind": "circle", "center": (100.0, 100.0), "radius": 25.0,
                "area_pxl": float(np.pi * 25 * 25)}]
    return pg.PlaqueEditor(img.copy(), img, img[:, :, 0], plaques, 0.1, "plate.png",
                           str(tmp_path), fig=Figure(), **kw)


@pytest.mark.parametrize("on_figure", [False, True])
def test_editor_save_writes_the_key_of_the_current_plaques(tmp_path, on_figure):
    import plaque_gui as pg
    ed = _editor(tmp_path, key_on_figure=on_figure)
    ed._save()
    text = (tmp_path / "out_plate_legend_text.txt").read_text(encoding="utf-8")
    assert "auto-detected (" in text and "added by hand" not in text
    saved = cv2.imread(str(tmp_path / "out_plate.png"))
    key = pg.plate_key(ed.plaques)
    if on_figure:                       # embedded == the stand-alone key at the figure's size
        patch = pg.key_image_for((300, 400, 3), key)
        x, y = pg.key_origin((300, 400, 3), patch.shape)
        assert np.array_equal(saved[y:y + patch.shape[0], x:x + patch.shape[1]], patch)
    else:
        assert saved.shape == (300, 400, 3)
    # follows the current plaques: erase the only one, save again, no stale key stays
    ed.plaques.clear()
    ed._save()
    assert not [f for f in _files(tmp_path) if "_legend_" in f]


def test_editor_key_on_figure_is_off_by_default(tmp_path):
    ed = _editor(tmp_path)
    assert ed.key_on_figure is False


# --------------------------------------------------------------------------- #
#  2. precise/combine.py: the Precise engine's overlay (no torch: made-up detections)
# --------------------------------------------------------------------------- #
def _combine(tmp_path, monkeypatch, plate=True, n_ps=3, n_pst=3, tag="p"):
    from precise import combine
    monkeypatch.setattr(combine, "CONTRAST_FLOOR", -10.0)      # keep the made-up recovered points
    img = np.full((600, 800, 3), 180, np.uint8)
    ps = [{"x": 300.0 + 50 * i, "y": 250.0, "area_pxl": 300.0, "diam_px": 19.5, "diam_mm": 1.0,
           "conf": 0.9} for i in range(n_ps)]
    pst = {"image": "p.png", "mm_per_px": 0.1,
           "plate": {"center": [400, 300], "radius": 250} if plate else None,
           "pst_sensitive": [{"x": 300.0 + 50 * i, "y": 380.0, "area_pxl": 300.0}
                             for i in range(n_pst)],
           "n_pst_sensitive": n_pst, "n_pst_normal": n_pst}
    summ = combine.combine_detections(pst, ps, str(tmp_path), tag, blob_enabled=False,
                                      clf_enabled=False, bgr=img)
    return combine, summ


def _text(tmp_path, tag="p"):
    return (tmp_path / ("precise_overlay_%s_legend_text.txt" % tag)).read_text(encoding="utf-8")


def test_precise_overlay_has_a_key_of_the_circles_drawn(tmp_path, monkeypatch):
    combine, summ = _combine(tmp_path, monkeypatch)
    assert summ["n_plaqseg"] == 3 and summ["n_pst_recovered"] == 3
    for end in ("_legend_key.jpg", "_legend_key.png", "_legend_text.txt"):
        assert (tmp_path / ("precise_overlay_p" + end)).exists()
    text = _text(tmp_path)
    for name in ("plaque found by PlaqSeg (", "plaque recovered by the classic detector (PST) (",
                 "detected dish (orange, solid line)",
                 "searched area (inner 80 % of the dish radius) (cyan, solid line)"):
        assert name in text
    # the key's swatches are the colours on the overlay: every listed BGR is in the key picture
    key = cv2.imread(str(tmp_path / "precise_overlay_p_legend_key.png")).astype(int)
    for bgr in (combine.PLAQSEG_BGR, combine.RECOVERED_BGR, combine.DISH_BGR, combine.LAWN_BGR):
        assert (np.abs(key - bgr).max(axis=2) <= 2).sum() > 20, bgr
    assert "legend" not in str(summ)


def test_precise_key_lists_only_what_is_drawn_and_drops_stale_files(tmp_path, monkeypatch):
    _combine(tmp_path, monkeypatch, plate=False, n_pst=0)
    text = _text(tmp_path)
    assert "PlaqSeg" in text and "recovered" not in text and "dish" not in text
    _combine(tmp_path, monkeypatch, plate=False, n_ps=0, n_pst=0)        # same tag, empty
    assert not [f for f in _files(tmp_path) if "_legend_" in f]
    assert (tmp_path / "precise_overlay_p.jpg").exists()


def test_precise_measurement_survives_a_missing_matplotlib(tmp_path, monkeypatch, capsys):
    from precise import combine
    def no_module():
        raise ImportError("No module named 'matplotlib'")
    monkeypatch.setattr(combine, "_legend_key_module", no_module)
    _combine(tmp_path, monkeypatch)
    assert "NOTE: no legend key was written" in capsys.readouterr().out
    for f in ("precise_p.csv", "precise_overlay_p.jpg", "summary_p.json"):
        assert (tmp_path / f).exists()
    assert not [f for f in _files(tmp_path) if "_legend_" in f]


# --------------------------------------------------------------------------- #
#  3. make_figure.py: the key without a flag
# --------------------------------------------------------------------------- #
TIDY = "SAMPLE,PLATE,MODE,DIAMETER_MM\n" + "".join(
    "%s,p%d,normal,%.2f\n" % (s, p, m + 0.05 * i)
    for s, m in (("WT", 0.8), ("2-4", 1.1)) for p in range(2) for i in range(6))


@pytest.mark.parametrize("extra", [[], ["--legend-key"], ["--key-on-figure"]])
def test_make_figure_writes_key_and_text(tmp_path, extra):
    (tmp_path / "t.csv").write_text(TIDY)
    r = _run([os.path.join(ROOT, "make_figure.py"), "--csv", "t.csv", "--out",
              str(tmp_path / "fig")] + extra, tmp_path)
    assert r.returncode == 0, r.stderr
    for ext in ("png", "pdf", "svg"):
        assert (tmp_path / ("fig_legend_key." + ext)).exists(), _files(tmp_path)
    text = (tmp_path / "fig_legend_text.txt").read_text(encoding="utf-8")
    assert "WT (orange, filled rectangles with black outline)" in text
    assert "2-4 (sky blue, filled rectangles with black outline)" in text
    assert "SAVED %s_legend_key.(png|pdf|svg)" % (tmp_path / "fig") in r.stdout


def test_make_figure_key_on_figure_is_the_standalone_key(tmp_path, monkeypatch):
    import matplotlib.pyplot as plt
    import make_figure as mf
    from plaque_stats import legend_key as lk
    (tmp_path / "t.csv").write_text(TIDY)
    embedded = []
    real = lk.embed
    monkeypatch.setattr(mf.legend_key, "embed",
                        lambda ax, key, **kw: embedded.append(real(ax, key, **kw)) or embedded[-1])
    written = []
    real_write = mf.legend_key.write_key_files
    monkeypatch.setattr(mf.legend_key, "write_key_files",
                        lambda key, *a, **k: written.append(key) or real_write(key, *a, **k))
    monkeypatch.setattr(sys, "argv", ["make_figure.py", "--csv", str(tmp_path / "t.csv"),
                                      "--out", str(tmp_path / "fig"), "--key-on-figure"])
    order = list(mf.ORDER)
    mf.main()
    plt.close("all")
    mf.ORDER = order
    alone = lk.key_figure(written[0]).legends[0]
    assert [t.get_text() for t in embedded[0].get_texts()] == [t.get_text() for t in alone.get_texts()]
    assert ([h.get_facecolor() for h in embedded[0].get_patches()]
            == [h.get_facecolor() for h in alone.get_patches()])


def test_make_figure_says_so_when_the_key_helper_is_missing(tmp_path):
    shutil.copy(os.path.join(ROOT, "make_figure.py"), str(tmp_path / "make_figure.py"))
    (tmp_path / "t.csv").write_text(TIDY)
    r = _run(["-I", str(tmp_path / "make_figure.py"), "--csv", "t.csv", "--out",
              str(tmp_path / "fig")], tmp_path)
    assert r.returncode == 0, r.stderr
    assert "legend key was skipped" in r.stdout and (tmp_path / "fig.png").exists()


# =========================================================================== supervisor (advisor review)
def test_precise_measurement_survives_an_error_while_listing_the_circles(tmp_path, monkeypatch, capsys):
    """The list of circles for the key is worked out outside write_overlay_key's own guard; an
    error there must not fail a Precise run whose CSV and summary are already written."""
    from precise import combine

    def boom(*a, **k):
        raise ValueError("shapes differ")
    monkeypatch.setattr(combine, "overlay_classes", boom)
    _combine(tmp_path, monkeypatch)
    assert os.path.exists(str(tmp_path / "precise_p.csv")) and os.path.exists(str(tmp_path / "summary_p.json"))
    assert "NOTE: no legend key was written" in capsys.readouterr().out
