"""L12 apps5: the whole-tool review of 2026-12-27, the desktop app, the web apps and small tools."""
import csv
import os
import shutil
import stat
import subprocess
import sys

import cv2
import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "app", "resources", "sample.tif")
AGREE = os.path.join(ROOT, "plaque_stats", "agreement")

needs_links = pytest.mark.skipif(sys.platform.startswith("win"), reason="making a link needs rights")


# ------------------------------------------------------------ security-1: planted links
def _plant(folder, name, victim="victim.txt"):
    """`folder`/`name` is a link to a file outside `folder`; returns that file."""
    os.makedirs(str(folder), exist_ok=True)
    v = os.path.join(os.path.dirname(str(folder)), victim)
    with open(v, "w") as fh:
        fh.write("PRECIOUS")
    os.symlink(v, os.path.join(str(folder), name))
    return v


def _intact(victim):
    with open(victim) as fh:
        return fh.read() == "PRECIOUS"


def _cli(*args, **kw):
    return subprocess.run([sys.executable, "-B"] + list(args), capture_output=True, text=True,
                          env=dict(os.environ, MPLBACKEND="Agg", QT_QPA_PLATFORM="offscreen"), **kw)


@needs_links
def test_summarize_refuses_a_linked_summary(tmp_path):
    import summarize_plates
    out = tmp_path / "out"
    v = _plant(out, "summary.csv")
    (out / "data-green-P1.csv").write_text("INDEX_COL,DIAMETER_MM,AREA_MM2\n1,1.5,1.7\n")
    r = _cli(os.path.join(ROOT, "summarize_plates.py"), "-o", str(out))
    assert r.returncode == 1 and _intact(v)
    assert r.stderr.strip() == (
        "ERROR: %s is a symbolic link, so writing there would change the file it points to; "
        "remove the link or choose another folder with -o." % (out / "summary.csv"))
    with pytest.raises(OSError, match="is a symbolic link"):
        summarize_plates.summarize(str(out))
    assert _intact(v)
    os.remove(str(out / "summary.csv"))
    assert _cli(os.path.join(ROOT, "summarize_plates.py"), "-o", str(out)).returncode == 0


def _agree(out, *more):
    return _cli(os.path.join(AGREE, "agreement.py"), os.path.join(AGREE, "example_agreement.csv"),
                "--out", str(out), "--what", "d", "--formats", "png", *more)


@needs_links
def test_agreement_refuses_every_linked_output_before_it_writes(tmp_path):
    good = _agree(tmp_path / "good")
    assert good.returncode == 0, good.stderr
    names = sorted(os.listdir(str(tmp_path / "good")))
    assert "agreement_stats_d.csv" in names and "run_config_d.json" in names and len(names) == 12
    sys.path.insert(0, AGREE)
    try:
        import agreement as ag
    finally:
        sys.path.remove(AGREE)
    for name in names:                              # every file a run really writes is checked
        folder = tmp_path / ("x_" + name)
        _plant(folder, name)
        with pytest.raises(SystemExit) as e:
            ag.refuse_links(str(folder), "d", ["png"])
        assert str(folder / name) in str(e.value)
    out = tmp_path / "case" / "out"
    v = _plant(out, "agreement_stats_d.csv")
    r = _agree(out)
    assert r.returncode == 1 and _intact(v) and os.listdir(str(out)) == ["agreement_stats_d.csv"]
    assert r.stderr.strip().endswith("is a symbolic link, so writing there would change the file it "
                                     "points to; remove the link or choose another folder with --out.")


@needs_links
def test_the_label_store_never_writes_through_a_planted_temporary_file(tmp_path):
    import label_store as ls
    store = tmp_path / "store"
    v = _plant(store, "catalog.csv.tmp")
    for i in range(2):                              # a new catalog, then one more row
        ls.file_into_store({"image": "a.png"}, [{"index": i, "x_px": 1}], None, root=str(store))
    assert _intact(v) and os.path.islink(str(store / "catalog.csv.tmp"))
    assert ls.catalog_summary(str(store))[:2] == (2, 2)
    assert sorted(os.listdir(str(store))) == ["catalog.csv", "catalog.csv.tmp", "images", "labels"]
    plain = tmp_path / "plain"                      # a shared store stays readable for the others
    plain.write_text("")
    assert stat.S_IMODE(os.stat(str(store / "catalog.csv")).st_mode) == stat.S_IMODE(
        os.stat(str(plain)).st_mode)


def _circle(x=60.0, y=60.0, r=12.0):
    return {"source": "auto", "kind": "circle", "center": (x, y), "radius": r,
            "area_pxl": float(np.pi * r * r)}


@needs_links
def test_the_click_editor_save_refuses_a_linked_output(tmp_path):
    import plaque_gui as pg
    img = np.full((200, 200, 3), 120, np.uint8)
    args = ([_circle()], img, "p1.png")
    good = tmp_path / "good"
    pg.save_results(args[0], img, "p1.png", str(good), 0.05, write_key=True)
    names = sorted(os.listdir(str(good)))
    assert names == ["data-green-p1.csv", "out_p1.png", "out_p1_legend_key.png",
                     "out_p1_legend_text.txt", "run_metadata.json"]
    for name in names:
        out = tmp_path / ("x_" + name) / "out"
        v = _plant(out, name)
        with pytest.raises(pg.LinkedOutputError) as e:
            pg.save_results(args[0], img, "p1.png", str(out), 0.05, write_key=True)
        assert str(e.value) == (
            "%s is a symbolic link, so writing there would change the file it points to; remove "
            "the link or choose another folder." % (out / name))
        assert _intact(v) and os.listdir(str(out)) == [name]
    link = tmp_path / "chosen"                      # the folder itself may be a link
    os.symlink(str(good), str(link))
    assert pg.save_results(args[0], img, "p1.png", str(link), 0.05)[2] == 1


@needs_links
def test_the_click_editor_stops_before_editing_and_survives_a_late_link(tmp_path, capsys, monkeypatch):
    import plaque_gui as pg
    out = tmp_path / "out"
    v = _plant(out, "out_sample.tif")
    r = _cli(os.path.join(ROOT, "plaque_gui.py"), "-i", SAMPLE, "-p", "90", "-o", str(out), "--selftest")
    assert r.returncode == 1 and _intact(v) and "Auto-detected" not in r.stdout
    assert r.stderr.strip().startswith("ERROR: ") and "with -o." in r.stderr
    from matplotlib.figure import Figure
    img = np.full((200, 200, 3), 120, np.uint8)
    ed = pg.PlaqueEditor(img, img, img[:, :, 0], [_circle()], 0.05, "sample.tif", str(out), fig=Figure())
    ed._save()
    assert ed.ax.get_title().startswith("NOT SAVED: a file in the output folder is a link")
    assert "out_sample.tif is a symbolic link" in capsys.readouterr().out and _intact(v)


@pytest.fixture
def tab(qtbot, tmp_path, monkeypatch):
    """The Measure tab with one small plate, nothing on the user's disk or screen touched."""
    pytest.importorskip("pytestqt")
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from app import ui
    monkeypatch.setenv("PLAQUE_NO_SMALL_CHECK", "1")
    monkeypatch.setenv("PLAQUE_TRAINING_DIR", str(tmp_path / "store"))
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(ui.MeasureTab, "_start_small_check", lambda self: None)
    win = ui.MainWindow()
    qtbot.addWidget(win)
    t = win.measure_tab
    p = tmp_path / "photos" / "p1.tif"
    p.parent.mkdir()
    shutil.copy(SAMPLE, str(p))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(p), "")))
    t.open_btn.click()
    qtbot.waitUntil(lambda: not t.busy and t.editor is not None, timeout=120000)
    return t


@needs_links
@pytest.mark.parametrize("what,name", [
    ("export_all", "data_p1.csv"), ("export_all", "figure_p1.png"), ("export_all", "run_metadata.json"),
    ("export_all", "figure_p1_legend_text.txt"), ("save", "data-green-p1.csv"), ("save", "out_p1.tif")])
def test_measure_saves_refuse_a_linked_output_and_say_so(tab, monkeypatch, what, name):
    from app import messages, ui
    out = tab.editor.out_dir
    v = _plant(out, name)
    shown = []
    monkeypatch.setattr(messages, "show_error", lambda _p, title, text, details="", other_folder=None:
                        shown.append((title, text, other_folder is not None)))
    monkeypatch.setattr(ui, "_ask_other_folder", lambda _p, text: shown.append(("ask", text, True)) and False)
    getattr(tab, what)()
    assert _intact(v) and os.listdir(out) == [name]
    (title, text, other), = shown
    assert os.path.join(out, name) in text and "link" in text and "choose another" in text and other
    assert "unexpected" not in text
    os.remove(os.path.join(out, name))
    getattr(tab, what)()
    assert os.path.isfile(os.path.join(out, name)) and _intact(v)


# ------------------------------------------------------------ security-2: formula-like names
def test_the_validation_table_marks_formula_like_names(qtbot, tmp_path, monkeypatch):
    pytest.importorskip("pytestqt")
    import json
    from app import ui, validate
    win = ui.MainWindow()
    qtbot.addWidget(win)
    lab = tmp_path / "lab"
    lab.mkdir()
    shutil.copy(SAMPLE, str(lab / "=1+1.tif"))
    shutil.copy(SAMPLE, str(lab / "plain.tif"))
    for stem in ("=1+1", "plain"):
        (lab / ("%s.json" % stem)).write_text(json.dumps({
            "meta": {"image": stem + ".tif", "schema": "plaque-groundtruth-v1"},
            "plaques": [{"index": 1, "x_px": 5, "y_px": 5, "r_px": 9, "area_px": 254.0, "diam_mm": None,
                         "source": "manual", "kind": "circle"}]}))
    tab = win.validate_tab
    tab._res = res = validate.validate(str(lab), modes=("current",))
    out = tab._save(str(tmp_path / "v.csv"))
    with open(out[1], newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert [(r["label_file"], r["image"]) for r in rows] == [
        ("'=1+1.json", "'=1+1.tif"), ("plain.json", "plain.tif")]
    assert list(res["per_plate_df"]["image"]) == ["=1+1.tif", "plain.tif"]       # on screen: as it is
    # nothing else in the file is touched
    want = res["per_plate_df"].assign(label_file=["'=1+1.json", "plain.json"],
                                      image=["'=1+1.tif", "plain.tif"])
    with open(out[1], encoding="utf-8", newline="") as fh:
        assert fh.read() == want.to_csv(index=False, float_format="%.6g", lineterminator=os.linesep)


def test_the_viralplaque_tables_mark_formula_like_names(tmp_path, monkeypatch):
    import run_viralplaque as rv
    for sample, photo in (("=S1", "=p.tif"), ("WT", "a.tif")):
        (tmp_path / sample).mkdir()
        (tmp_path / sample / photo).write_bytes(b"")
    monkeypatch.setattr(rv, "check_imagej", lambda: None)
    monkeypatch.setattr(rv, "run_one", lambda img, *a, **k: {
        "count": 1, "median_mm": 1.5, "mean_mm": 1.5, "diams": [1.5], "note": "-x" if "=" in img else ""})
    monkeypatch.setattr(sys, "argv", ["x", "--root", str(tmp_path)])
    rv.main()
    assert (tmp_path / "viralplaque_summary.csv").read_text().splitlines() == [
        "SAMPLE,REPLICATE,PLATE,vp_count,vp_median_mm,vp_mean_mm,note",
        "'=S1,1,'=p,1,1.5,1.5,'-x", "WT,1,a,1,1.5,1.5,"]
    assert (tmp_path / "plot_data_viralplaque.csv").read_text().splitlines() == [
        "SAMPLE,REPLICATE,PLATE,DIAMETER_MM", "'=S1,1,'=p,1.5", "WT,1,a,1.5"]


# ------------------------------------------------------------ security-7: file names are text
HTML = "<b>ZZ<img src=q>"


def test_the_fiji_file_label_and_the_editor_hint_show_a_file_name_as_text(tab, qtbot, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFileDialog
    from app import fiji_dialog, fiji_export
    ed = tab.editor
    path = tmp_path / (HTML + ".json")
    ed.export_groundtruth(str(path))
    assert "labels → %s.json" % HTML in ed.hint.text() and ed.hint.textFormat() == Qt.PlainText
    df = fiji_export.app_match_frame(ed.plaques, ed.orig_bgr, ed.plate, ed.ppm)
    dlg = fiji_dialog.FijiCompareDialog(df, calibrated=True)
    qtbot.addWidget(dlg)
    csv_path = tmp_path / (HTML + ".csv")
    csv_path.write_text("Area,X,Y\n1.0,2.0,3.0\n")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(csv_path), "")))
    dlg._choose()
    assert dlg.file_lbl.text() == HTML + ".csv" and dlg.file_lbl.textFormat() == Qt.PlainText


# ------------------------------------------------------------ security-8: the example folder
@needs_links
@pytest.mark.parametrize("which", ["launcher", "app"])
def test_the_example_data_never_goes_through_a_shared_folder(tmp_path, which):
    """The app's files in a folder without the example that cannot be written to, and the old fixed
    folder made beforehand by somebody else."""
    v = _plant(tmp_path / "tmp" / "plaque_stats_example", "example_data_long.csv")
    (tmp_path / "tmp" / "plaque_stats_example" / "example_data_wide.csv").write_text("group\nPLANTED\n")
    code = """
import os, sys
sys.path.insert(0, os.path.join(%r, "plaque_stats"))
import plaque_stats_launch as L
if %r == "launcher":
    L._base_dir = lambda: %r
    L._dir_is_writable = lambda d: False
    a = os.path.join(L._ensure_example_data(), "example_data_wide.csv"); b = a
else:
    import app_py
    app_py.HERE, app_py.sys.prefix = %r, %r
    a, b = app_py._example_wide_path(), app_py._example_wide_path()
assert a == b, (a, b)
print("@@".join(["", os.path.dirname(a), open(a).readline().strip(), oct(os.stat(os.path.dirname(a)).st_mode)[-3:]]))
""" % (ROOT, which, str(tmp_path / "none"), str(tmp_path / "none"), str(tmp_path / "none"))
    env = {k: x for k, x in os.environ.items() if k != "PLAQUE_STATS_EXAMPLE_DIR"}
    r = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True,
                       env=dict(env, TMPDIR=str(tmp_path / "tmp"), MPLBACKEND="Agg"))
    assert r.returncode == 0, r.stderr
    folder, header, mode = r.stdout.strip().split("@@")[1:]
    assert header == "group,replicate,diameter_mm,area_mm2,turbidity" and mode == "700"
    assert os.path.basename(folder) != "plaque_stats_example" and not os.path.exists(folder)  # gone at exit
    with open(v) as fh:
        assert fh.read() == "PRECIOUS"


# ------------------------------------------------------------ security-10: the megapixel limit
def _declares(path, w, h):
    """A PNG of under 200 kB whose header says w x h; its pixels are missing."""
    import struct
    import zlib

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(b"\0" * (w + 1))) + chunk(b"IEND", b""))
    return str(path)


TOO_LARGE = ("it declares 40000 x 40000 pixels (1600 megapixels), above the limit of 1000; "
             "measure a smaller copy of the image")


@pytest.mark.parametrize("scale", [None, "standard", "auto"])
def test_the_desktop_engine_refuses_a_huge_picture_before_decoding_it(tmp_path, monkeypatch, scale):
    from PIL import Image
    from app import engine_api
    big, limit = _declares(tmp_path / "big.png", 40000, 40000), Image.MAX_IMAGE_PIXELS
    monkeypatch.setattr(engine_api.pst, "read_image_bgr", lambda p: pytest.fail("decoded"))
    with pytest.raises(ValueError) as e:
        engine_api.detect_single(big, plate_mm=90, scale=scale)
    assert str(e.value) == TOO_LARGE
    assert limit and Image.MAX_IMAGE_PIXELS == limit                # Pillow's own guard is as it was


def test_a_large_scan_is_measured_with_the_size_tools_warning(tmp_path, capsys, monkeypatch):
    from app import engine_api
    mid = _declares(tmp_path / "mid.png", 12000, 10000)
    small = cv2.imread(SAMPLE)
    monkeypatch.setattr(engine_api.pst, "read_image_bgr", lambda p: small)
    assert engine_api.detect_single(mid, plate_mm=90, scale="standard")["n_plaques"] > 0
    assert "WARNING: large image, 12000 x 10000 pixels (120 megapixels)" in capsys.readouterr().out


def test_measure_and_batch_say_the_size_and_the_limit(tab, qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from app import batch_measure, messages
    folder = tmp_path / "scans"
    folder.mkdir()
    big, shown = _declares(folder / "big.png", 40000, 40000), []
    monkeypatch.setattr(messages, "show_error", lambda _p, title, text, details="", **k: shown.append(text))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (big, "")))
    tab.open_btn.click()
    qtbot.waitUntil(lambda: not tab.busy, timeout=60000)
    assert shown == ["big.png could not be opened: %s." % TOO_LARGE]
    batch_measure.batch_measure(str(folder), plate_mm=90, out_dir=str(tmp_path / "b"))
    with open(str(tmp_path / "b" / "per_plate.csv"), encoding="utf-8") as fh:
        assert TOO_LARGE in fh.read()


# ------------------------------------------------------------ perf-12: "Working... please wait."
@pytest.mark.parametrize("ends", ["ok", "refused"])
def test_the_photo_app_says_it_is_working_before_it_measures(tmp_path, monkeypatch, ends):
    """The page's own websocket, with the engine replaced: which status lines does it send?"""
    pytest.importorskip("shiny")
    import asyncio
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location("l12_apps5_webapp", os.path.join(ROOT, "webapp", "app.py"))
    web = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(web)
    calls = []

    def stand_in(_files, src, name, plate_mm, clf):
        calls.append((src, name, plate_mm, clf))
        if ends == "refused":
            raise web.UploadRejected("too big")
        return {"n_final": 0}, pd.DataFrame(), str(tmp_path / "none.jpg")
    monkeypatch.setattr(web, "_measure_checked", stand_in)
    said = []

    async def page():
        to_app, from_app = asyncio.Queue(), asyncio.Queue()
        scope = {"type": "websocket", "path": "/websocket/", "raw_path": b"/websocket/", "root_path": "",
                 "scheme": "ws", "query_string": b"", "headers": [], "subprotocols": [],
                 "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 2), "asgi": {"version": "3.0"}}
        server = asyncio.ensure_future(web.app(scope, to_app.get, from_app.put))

        async def tell(method, data):
            await to_app.put({"type": "websocket.receive",
                              "text": json.dumps({"method": method, "data": data})})

        async def until(text):
            """Read messages until a status line with `text`; the lines are kept in `said`."""
            while True:
                sent = await asyncio.wait_for(from_app.get(), 30)
                status = (json.loads(sent.get("text") or "{}").get("values") or {}).get("status")
                if status:
                    said.append(status["html"])
                    if text in status["html"]:
                        return
        await to_app.put({"type": "websocket.connect"})
        await tell("init", {
            "go:shiny.action": 0, "plate_mm:shiny.number": 90, "clf": True, "place_key": False,
            "image": [{"name": "p.jpg", "datapath": "/x/0.jpg", "size": 1, "type": "image/jpeg"}],
            ".clientdata_output_status_hidden": False})
        await until("Upload a plate")
        for click in (1, 2):                            # and again: a second run says it too
            del said[:]
            await tell("update", {"go:shiny.action": click})
            await until("Done" if ends == "ok" else "Upload a plate")
            assert len(said) == 2 and "Working… please wait." in said[0], said
            assert calls == [("/x/0.jpg", "p.jpg", 90, True)] * click     # measured once per click
        await to_app.put({"type": "websocket.disconnect", "code": 1000})
        await asyncio.wait_for(server, 30)
    asyncio.run(page())
