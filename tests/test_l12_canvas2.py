"""L12 canvas lane, batch 2: what every saved figure draws is what its legend key lists, the
two-row toolbar, plain error messages, Detect area off the UI thread."""
import os
import shutil
import sys
import threading

import cv2
import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, QPointF, Qt                      # noqa: E402
from PySide6.QtWidgets import (QApplication, QFileDialog, QGraphicsEllipseItem,   # noqa: E402
                               QGraphicsPolygonItem, QMessageBox, QPushButton)

import plaque_gui as pgui                                          # noqa: E402
from app import engine_api, fiji_export, plaque_canvas, style     # noqa: E402
from app import ui as appui                                        # noqa: E402

PLATE_6 = os.path.join(ROOT, "Test_plates", "large", "Plate_6.tif")
TIMEOUT = 120_000
ORANGE, SELECTED = (255, 165, 0), (255, 45, 45)                    # on screen only


@pytest.fixture(autouse=True)
def _legend_key_as_package():
    """As in test_l12_ui2.py: other test files put plaque_stats/ itself on sys.path, which hides
    the package the app imports legend_key from. Undone for these tests."""
    def ours(k):
        return k == "plaque_stats" or k.startswith("plaque_stats.") or k == "legend_key"
    path, mods = list(sys.path), {k: v for k, v in sys.modules.items() if ours(k)}
    for k in mods:
        del sys.modules[k]
    sys.path[:] = [ROOT] + [p for p in sys.path if os.path.abspath(p) not in (
        ROOT, os.path.join(ROOT, "plaque_stats"), os.path.join(ROOT, "plaque_stats", "agreement"))]
    yield
    for k in [k for k in sys.modules if ours(k)]:
        del sys.modules[k]
    sys.modules.update(mods)
    sys.path[:] = path


@pytest.fixture(autouse=True)
def boxes(monkeypatch, tmp_path):
    """Every modal box, recorded instead of shown."""
    monkeypatch.setenv("PLAQUE_TRAINING_DIR", str(tmp_path / "train"))
    seen = []
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, _n=name, **k: seen.append((_n, a[1], a[2])) or QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Discard))
    monkeypatch.setattr(QMessageBox, "open", lambda self: seen.append(
        ("details", self.text(), self.detailedText())))       # (macOS shows no title on a box)
    return seen


@pytest.fixture
def window(qtbot, monkeypatch):
    monkeypatch.setattr(appui.MeasureTab, "_start_small_check", lambda self: None)
    win = appui.MainWindow()
    qtbot.addWidget(win)
    win.resize(1320, 880)
    win.show()
    qtbot.wait(50)
    yield win
    win.pool.waitForDone()


@pytest.fixture
def themed(qapp):
    old = qapp.styleSheet()
    qapp.setStyleSheet(style.get_stylesheet("light"))
    yield
    qapp.setStyleSheet(old)


def _open(window, qtbot, monkeypatch, path):
    tab = window.measure_tab
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(path), "")))
    tab.open_btn.click()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert tab.image_path == str(path)
    monkeypatch.setattr(tab.editor, "_open_folder", lambda p: None)
    return tab


@pytest.fixture
def tab(window, qtbot, monkeypatch, neutral_plate_tif, tmp_path):
    folder = tmp_path / "plates"
    folder.mkdir()
    return _open(window, qtbot, monkeypatch, shutil.copy(neutral_plate_tif, folder / "P.tif"))


# =========================================================================== the legend-key rule
def _every_class(ed):
    """One plaque of every class on the plate (a CORE?-flagged one for "size not used")."""
    W = ed.orig_bgr.shape[1]
    r = 9.0
    for i, src in enumerate(("manual", "region", "watershed", "manual", "manual")):
        x = 30.0 + i * 60 if i < 4 else 30.0 + 3 * 60 + 12         # the last two overlap
        assert x < W
        ed._plaques.append({"source": src, "kind": "circle", "_uid": ed._next_uid(), "radius": r,
                            "center": (x, 30.0), "area_pxl": float(np.pi * r * r)})
    ed._changed("test plaques")


def _exact(img, rgb):
    return int(np.all(img == np.array(rgb[::-1], np.uint8), axis=2).sum())


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(rgb)


FIGURES = {
    "save": lambda ed, d: ed.save()[1],
    "export_all": lambda ed, d: os.path.join(ed.export_all(), "figure_P.png"),
    "figure": lambda ed, d: ed.export_figure(str(d / "f.png")),
    "side by side": lambda ed, d: ed.export_comparison(str(d / "c.png")),
}


@pytest.mark.parametrize("what", list(FIGURES))
def test_key_a_saved_figure_draws_exactly_what_its_key_lists(tab, tmp_path, monkeypatch, what):
    ed = tab.editor
    _every_class(ed)
    calls, real = [], pgui.draw_outline
    monkeypatch.setattr(pgui, "draw_outline", lambda img, p, rgb, st, th: (
        calls.append((_hex(rgb), pgui._KEY_LINESTYLE[st])), real(img, p, rgb, st, th))[1])
    img = cv2.imread(FIGURES[what](ed, tmp_path))
    drawn = set(calls)
    listed = {(e["colour"], e["linestyle"]) for e in ed.legend_key()["entries"]}
    assert drawn == listed and len(listed) >= 4
    # and in the pixels of the file: every listed colour, no colour the key does not list
    for _name, rgb, _style in pgui.PLAQUE_CLASSES.values():
        assert (_exact(img, rgb) > 0) == (_hex(rgb) in {c for c, _l in listed}), rgb
    # the dish circle and the selection red are on the canvas, in no file, and in no key
    assert ed._plate_items[0].pen().color().getRgb()[:3] == ORANGE
    assert _exact(img, ORANGE) == 0 and _hex(ORANGE) not in {c for c, _l in listed}
    ed._select_all()
    red = [i for i in ed._overlay if isinstance(i, (QGraphicsEllipseItem, QGraphicsPolygonItem))]
    assert red and {i.pen().color().getRgb()[:3] for i in red} == {SELECTED}
    np.testing.assert_array_equal(cv2.imread(FIGURES[what](ed, tmp_path)), img)


def test_key_the_canvas_draws_the_classes_the_key_lists(tab):
    ed = tab.editor
    _every_class(ed)
    words = {Qt.SolidLine: "-", Qt.DashLine: "--", Qt.DotLine: ":", Qt.DashDotLine: "-."}
    on_screen = {(_hex(i.pen().color().getRgb()[:3]), words[i.pen().style()]) for i in ed._overlay
                 if isinstance(i, (QGraphicsEllipseItem, QGraphicsPolygonItem))}
    assert on_screen == {(e["colour"], e["linestyle"]) for e in ed.legend_key()["entries"]}
    for w in (ed.key_text, ed.key_cb):                       # what is on screen only is said
        assert "dashed orange circle (dish outline used for the mm scale)" in w.toolTip()
        assert "red of selected plaques" in w.toolTip()


def test_key_the_embedded_key_is_the_stand_alone_one_in_every_figure(tab, tmp_path):
    ed = tab.editor
    _every_class(ed)
    ed.key_cb.setChecked(True)
    H, W = ed.orig_bgr.shape[:2]
    patch = pgui.key_image_for((H, W), ed.legend_key())
    x, y = pgui.key_origin((H, W), patch.shape)
    kh, kw = patch.shape[:2]
    for name in ("save", "export_all", "figure"):
        img = cv2.imread(FIGURES[name](ed, tmp_path))
        np.testing.assert_array_equal(img[y:y + kh, x:x + kw], patch)
    both = cv2.imread(FIGURES["side by side"](ed, tmp_path))
    right = both[both.shape[0] - max(H, y + kh + pgui._key_pad((H, W))):, W + max(8, int(round(0.01 * W))):]
    np.testing.assert_array_equal(right[y:y + kh, x:x + kw], patch)
    q = ed._key_item.pixmap().toImage().convertToFormat(ed._key_item.pixmap().toImage().Format.Format_RGB888)
    assert (q.width(), q.height()) == (kw, kh)
    # the key files that ship beside the figures carry every colour of that key too
    for f in ("out_P_legend_key.tif", "out_P_legend_key.png", "figure_P_legend_key.png"):
        alone = cv2.imread(os.path.join(ed.out_dir, f))
        for e in ed.legend_key()["entries"]:
            rgb = tuple(int(e["colour"][i:i + 2], 16) for i in (1, 3, 5))
            assert _exact(alone, rgb) > 0, (f, e["label"])


def test_key_the_fiji_map_draws_only_the_dots_its_key_lists(tab, tmp_path):
    ed = tab.editor
    _every_class(ed)
    d = ed.export_fiji_bundle(str(tmp_path / "fiji"))
    img = cv2.imread(os.path.join(d, "P_map.png"))
    (e,) = fiji_export.map_key(len(ed.plaques))["entries"]
    assert (e["colour"], e["marker"]) == (_hex(fiji_export.MAP_DOT_RGB), "o")
    assert _exact(img, fiji_export.MAP_DOT_RGB) > 0
    for rgb in [v[1] for v in pgui.PLAQUE_CLASSES.values()] + [ORANGE, SELECTED]:
        assert _exact(img, rgb) == 0


@pytest.mark.parametrize("what,figure", [("_save_results", "out_P"), ("export_all", "figure_P")])
def test_key_no_key_of_an_earlier_save_stays_beside_a_figure_without_plaques(tab, what, figure):
    ed = tab.editor
    getattr(tab, what)()
    def keys():
        return sorted(f for f in os.listdir(ed.out_dir) if f.startswith(figure + "_legend"))
    first = keys()
    assert first and figure + "_legend_text.txt" in first
    ed._select_all(); ed._remove_selected()
    getattr(tab, what)()
    assert keys() == []                                      # it listed outlines that are gone
    ed._undo_last()
    getattr(tab, what)()
    assert keys() == first


@pytest.mark.parametrize("ext", [".png", ".tif", ".jpg", ".jpeg", ".pdf", ".svg"])
def test_key_the_stand_alone_key_comes_in_every_format_of_the_figure(tab, tmp_path, monkeypatch, ext):
    ed, asked = tab.editor, []
    path = str(tmp_path / ("k" + ext))
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: asked.append(a[3]) or (path, "")))
    assert ed.export_legend_key() == path and os.path.getsize(path) > 500
    assert asked == [ed._FIG_FILTER] and ext in ed._FIG_FILTER


# =========================================================================== the toolbar
def _bar(ed):
    return ed._btns[plaque_canvas.TOOL_SELECT].parentWidget()


def _rows(ed):
    flow = _bar(ed).layout()
    boxes = [flow.itemAt(i).widget().geometry() for i in range(flow.count())]
    rows = []
    for g in boxes:                                     # a new row starts at the left edge
        if g.x() == boxes[0].x():
            rows.append([])
        rows[-1].append(g)
    assert all(g.right() <= _bar(ed).width() for g in boxes)          # nothing is cut off
    return len(rows)


@pytest.mark.parametrize("size,small", [((1320, 880), False), ((1024, 700), True)])
def test_u4_the_toolbar_has_two_rows_and_every_action(tab, window, qtbot, themed, size, small):
    ed = tab.editor
    window.resize(*size)
    qtbot.wait(300)
    # Two rows with the macOS fonts the layout was measured with. The Linux CI machines' wider
    # fonts need a third row in the small window (run of 2026-12-24); nothing is cut off there
    # either (_rows checks that), so that is allowed off macOS.
    assert _rows(ed) == 2 or (small and sys.platform != "darwin" and _rows(ed) == 3)
    names = [b.text() for b in _bar(ed).findChildren(QPushButton) if b.isVisible()]
    assert names == ["Select" if small else "Select / pan", "Add", "Draw shape", "Detect area", "Erase",
                     "Set plate", "Ruler", "Remove selected", "Undo", "Redo", "–", "Fit", "+",
                     "⬇  Export all", "More ▾"]
    assert ed.trace_tol.isVisible() and _bar(ed).findChild(QPushButton, "Primary").text() == "⬇  Export all"
    assert not ed.label_combo.isVisible() and not ed.scale_combo.isVisible()
    window.resize(1320, 880)                            # back to full size when there is room again
    qtbot.wait(300)
    assert ed._btns["select"].text() == "Select / pan" and _rows(ed) == 2


def test_u4_no_width_from_a_small_window_up_needs_a_third_row(tab, qtbot, themed):
    ed = plaque_canvas.PlaqueCanvas(dict(tab.det), tab.image_path, tab.editor.out_dir)
    qtbot.addWidget(ed)
    ed.show()
    seen = set()
    for w in range(509, 760):
        ed.resize(w, 600)
        QApplication.sendPostedEvents()
        assert _rows(ed) <= (2 if sys.platform == "darwin" else 3), w      # wider fonts off macOS
        seen.add(ed._btns["select"].text())
    assert seen == {"Select", "Select / pan"}


MORE = ["Labels on the plaques", "Scale bar length", "Scale bar colour…", "Select all plaques", "Deselect all"]


@pytest.mark.parametrize("adapter", [True, False])
def test_u4_the_editor_builds_its_more_menu_with_or_without_the_adapter_in_ui(
        window, qtbot, monkeypatch, neutral_plate_tif, adapter):
    """app/ui.py still runs _compact_toolbar on the finished editor; with or without it each entry
    is there once and the row holds what it held."""
    if hasattr(appui, "_compact_toolbar") and not adapter:
        monkeypatch.setattr(appui, "_compact_toolbar", lambda ed: None)
    ed = _open(window, qtbot, monkeypatch, neutral_plate_tif).editor
    qtbot.wait(50)
    n = _bar(ed).layout().count()
    ed.more_menu.aboutToShow.emit()                    # opening it again adds nothing
    names = [a.text() for a in ed.more_menu.actions() if not a.isSeparator()]
    assert names[0].startswith("Everything") and names[-5:] == MORE
    assert len(names) == len(set(names)) and n == 17
    acts = {a.text(): a for a in ed.more_menu.actions()}
    acts["Labels on the plaques"].menu().actions()[2].trigger()
    acts["Scale bar length"].menu().actions()[3].trigger()
    assert ed.label_mode == "none" and ed._scalebar_mm == 2.0
    acts["Select all plaques"].trigger()
    assert len(ed.selected) == len(ed.plaques) > 0
    acts["Deselect all"].trigger()
    assert not ed.selected


# =========================================================================== plain messages
def _boom(exc):
    def raiser(*a, **k):
        raise exc
    return raiser


SAVES = {   # what fails, how it is saved, its words
    "figure": (("plaque_gui.write_figure",), lambda ed, p: ed.export_figure(p), "the annotated figure"),
    "side by side": (("plaque_gui.write_figure",), lambda ed, p: ed.export_comparison(p), "the side-by-side figure"),
    "input": (("plaque_gui.write_figure",), lambda ed, p: ed.export_input(p), "the input image"),
    "table": (("pandas.DataFrame.to_csv",), lambda ed, p: ed.export_csv(p), "the table"),
    "key": (("plaque_stats.legend_key.save_key",), lambda ed, p: ed.export_legend_key(p), "the legend key"),
    "crop": (("plate_crop.save_plate_crop",), lambda ed, p: ed.export_plate_crop(p), "the cropped plate"),
    "bundle": (("app.fiji_export.save_bundle",), lambda ed, p: ed.export_fiji_bundle(p), "the Fiji bundle"),
    "labels": (("pandas.DataFrame.to_csv",), lambda ed, p: ed.export_groundtruth(p), "the labels"),
}


@pytest.mark.parametrize("exc,why,do", [
    (PermissionError(13, "Permission denied", "/secret/x"),
     "the app may not write there, or the file is open in another program",
     "Close that program or choose another folder, then save it again."),
    (OSError(28, "No space left on device"), "there is no room left there (disk full)",
     "Free some space or choose another folder, then save it again."),
    (ZeroDivisionError("float division by zero"), "an unexpected error",
     "Try another folder or format; if it happens again, report it with the details below.")])
@pytest.mark.parametrize("what", list(SAVES))
def test_a_failed_save_is_one_sentence_with_the_technical_text_behind_details(
        tab, boxes, tmp_path, monkeypatch, what, exc, why, do):
    import plate_crop                                              # noqa: F401 -- patched by name
    import plaque_stats.legend_key                                 # noqa: F401
    targets, save, words = SAVES[what]
    for t in targets:
        monkeypatch.setattr(t, _boom(exc))
    assert save(tab.editor, str(tmp_path / "x.png")) is None
    (kind, text, details), = boxes
    assert kind == "details"
    assert text == "Could not save %s as x.png: %s. %s" % (words, why, do)
    assert str(exc) in details and "Traceback" in details
    assert tab.editor.hint.text().startswith("could not save %s as x.png: %s" % (words, why))
    assert "Errno" not in tab.editor.hint.text()


def test_the_save_dialog_still_opens_when_the_photo_folder_is_read_only(tab, monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: asked.append(a[2]) or ("", "")))
    monkeypatch.setattr(plaque_canvas.os, "makedirs", _boom(PermissionError(13, "Permission denied")))
    assert tab.editor.export_figure() is None and asked == ["figure_P.png"]


@pytest.fixture
def fiji(qtbot, monkeypatch):
    import pandas as pd
    from app import fiji_dialog
    df = pd.DataFrame({"INDEX": [1, 2, 3], "X": [1.0, 5.0, 9.0], "Y": [1.0, 6.0, 2.0], "DIAMETER": [1.0, 1.2, 0.9]})
    dlg = fiji_dialog.FijiCompareDialog(df)
    qtbot.addWidget(dlg)

    def choose(path, content):
        path.write_bytes(content)
        monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(path), "")))
        dlg._choose()
    dlg.choose = choose
    return dlg


GOOD = b" ,Area,X,Y\n1,0.785,1,1\n2,1.13,5,6\n3,0.636,9,2\n"


@pytest.mark.parametrize("content", [b"", bytes(range(256)) * 20], ids=["empty", "binary"])
def test_a_file_that_is_no_fiji_table_is_said_in_plain_words(fiji, boxes, tmp_path, content):
    fiji.choose(tmp_path / "<b>x.csv", content)
    text = ("Could not use <b>x.csv: it is not a readable Results table. In Fiji, choose File › Save As "
            "in the Results window, save it as .csv and choose that file.")
    (kind, said, details), = boxes
    assert (kind, said) == ("details", text) and "Traceback" in details
    assert fiji.fail_note.text() == text and fiji.fail_note.textFormat() == Qt.PlainText


def test_fiji_messages_written_for_the_user_are_shown_as_they_are(fiji, boxes, tmp_path):
    fiji.choose(tmp_path / "x.csv", b"X,Y,Area\n")
    assert boxes == [("critical", "Couldn't read that table", "No usable rows (X/Y) found in the Fiji table.")]


def test_fiji_a_failed_match_and_a_failed_save_are_plain(fiji, boxes, tmp_path, monkeypatch):
    from app import fiji_match
    with monkeypatch.context() as m:
        m.setattr(fiji_match, "match", _boom(IndexError("index 3 is out of bounds")))
        fiji.choose(tmp_path / "x.csv", GOOD)
    kind, said, details = boxes.pop()
    assert kind == "details" and "out of bounds" in details
    assert said.startswith("Could not use x.csv: its rows could not be paired") and "out of bounds" not in said
    fiji.choose(tmp_path / "x.csv", GOOD)
    assert fiji.save_btn.isEnabled() and not boxes
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(tmp_path / "gone" / "p.csv"), "")))
    fiji._save()                                             # it used to raise with nothing said
    kind, said, details = boxes.pop()
    assert kind == "details" and "Traceback" in details
    assert said.startswith("Could not save the paired table as p.csv: ") and not boxes


# =========================================================================== Detect area
NEW = {"source": "region", "kind": "circle", "center": (60.0, 60.0), "radius": 12.0, "area_pxl": 452.4}


@pytest.fixture
def gate(monkeypatch):
    """engine_api.detect_region that waits for `gate.open.set()` and finds one plaque."""
    class Gate:
        open, threads, result = threading.Event(), [], [NEW]

    def fake(orig, roi, **kw):
        Gate.threads.append(threading.current_thread())
        assert Gate.open.wait(30)
        if isinstance(Gate.result, BaseException):
            raise Gate.result
        return [dict(p) for p in Gate.result]
    Gate.open.clear(); Gate.threads.clear(); Gate.result = [NEW]
    monkeypatch.setattr(engine_api, "detect_region", fake)
    yield Gate
    Gate.open.set()
    plaque_canvas._area_pool().waitForDone()
    QApplication.processEvents()


def _drag(ed, qtbot, a, b):
    vp = ed.view.viewport()
    p, q = (ed.view.mapFromScene(QPointF(*xy)) for xy in (a, b))
    qtbot.mousePress(vp, Qt.LeftButton, pos=p)
    qtbot.mouseMove(vp, q)
    qtbot.mouseRelease(vp, Qt.LeftButton, pos=q)


def _look(ed):
    """The plaques as the editor holds them, without their private ids."""
    return [(p["source"], p["center"], p["area_pxl"]) for p in ed.plaques]


def test_detect_area_runs_off_the_ui_thread_and_undo_works_as_before(tab, qtbot, gate):
    ed = tab.editor
    ed._btns["region"].click()
    before = _look(ed)
    _drag(ed, qtbot, (30, 30), (100, 100))
    # the window is not blocked: the box was accepted, the tool waits, everything else works
    assert ed._area_job and not ed._btns["region"].isEnabled() and _look(ed) == before
    assert ed.view.viewport().cursor().shape() == Qt.WaitCursor
    assert ed.hint.text().startswith("looking for plaques in that area (Current gates)…") and not ed.dirty
    n_items = len(ed.scene.items())
    _drag(ed, qtbot, (30, 30), (100, 100))                         # one box at a time
    assert len(ed.scene.items()) == n_items
    ed._select_all(); ed._clear_selection()
    gate.open.set()
    qtbot.waitUntil(lambda: ed._area_job is None, timeout=5000)
    assert len(gate.threads) == 1 and gate.threads[0] is not threading.main_thread()
    assert ed._btns["region"].isEnabled() and ed.view.viewport().cursor().shape() != Qt.WaitCursor
    after = _look(ed)
    assert len(after) == len(before) + 1 and ("region", (60.0, 60.0), 452.4) in after and ed.dirty
    assert tab.model.rowCount() == len(after)
    assert ed.hint.text().startswith("added 1 detect-area plaque(s) (Current gates)")
    ed._undo_last()
    assert _look(ed) == before and "undid the 1 Detect-area plaque(s)" in ed.hint.text()
    ed._redo_last()
    assert _look(ed) == after


def test_detect_area_keeps_what_was_edited_while_it_ran(tab, qtbot, gate):
    ed = tab.editor
    ed._detect_region((30, 30, 70, 70))
    gone = ed.plaques[0]["center"]
    ed._erase_at(QPointF(*gone))
    ed._add_circle(QPointF(60, 60), 14)                            # the same plaque, by hand
    mine = _look(ed)
    gate.open.set()
    qtbot.waitUntil(lambda: ed._area_job is None, timeout=5000)
    assert _look(ed) == mine and "no new plaques in that area" in ed.hint.text()


def test_detect_area_is_ignored_when_the_image_has_changed(tab, window, qtbot, monkeypatch, gate, tmp_path):
    old = tab.editor
    old._detect_region((30, 30, 70, 70))
    kept = old.plaques                       # (the old editor itself is destroyed, lane leak3)
    n = len(kept)
    other = tmp_path / "plates" / "Q.tif"
    shutil.copy(tab.image_path, other)
    _open(window, qtbot, monkeypatch, other)
    new, rows = tab.editor, tab.model.rowCount()
    calls = []
    monkeypatch.setattr(tab, "refresh_table", lambda *a: calls.append(1))
    gate.open.set()
    plaque_canvas._area_pool().waitForDone()
    qtbot.wait(100)
    assert new is not old and len(new.plaques) == n == rows and not new.dirty
    assert len(kept) == n and [p for p in old.plaques if p["source"] == "region"] == [] and calls == []
    assert new._btns["region"].isEnabled()


def test_detect_area_that_ends_during_a_save_is_an_unsaved_edit_after_it(tab, qtbot, monkeypatch, gate):
    ed, real = tab.editor, pgui.save_results
    n = len(ed.plaques)
    ed._detect_region((30, 30, 70, 70))

    def slow(*a, **k):
        gate.open.set()
        plaque_canvas._area_pool().waitForDone()                   # it ends while files are written
        threading.Event().wait(0.3)
        return real(*a, **k)
    monkeypatch.setattr(pgui, "save_results", slow)
    assert tab._save_results()
    assert ed._area_job and len(ed.plaques) == n and not ed.dirty
    qtbot.waitUntil(lambda: ed._area_job is None, timeout=5000)
    assert len(ed.plaques) == n + 1 and ed.dirty


def test_detect_area_failing_is_said_in_plain_words(tab, qtbot, boxes, gate):
    ed = tab.editor
    gate.result = ZeroDivisionError("float division by zero")
    before = _look(ed)
    ed._detect_region((30, 30, 70, 70))
    gate.open.set()
    qtbot.waitUntil(lambda: ed._area_job is None, timeout=5000)
    (kind, text, details), = boxes
    assert text == ("Detect area could not finish because of an unexpected error. Try again; if it "
                    "happens again, report it with the details below.") and "division" in details
    assert ed.hint.text().startswith("Detect area could not finish, so nothing was added")
    assert _look(ed) == before and not ed.dirty and ed._btns["region"].isEnabled()


def test_detect_area_finds_what_the_engine_finds(tab, qtbot):
    ed = tab.editor
    x, y = ed.plaques[0]["center"]
    want = [p for p in engine_api.detect_region(ed.orig_bgr, (x - 60, y - 60, 120, 120), sensitive=False,
                                                small=False, published=False)]
    ed._erase_at(QPointF(x, y))
    ed._detect_region((x - 60, y - 60, 120, 120))
    qtbot.waitUntil(lambda: ed._area_job is None, timeout=TIMEOUT)
    got = [p for p in ed.plaques if p["source"] == "region"]
    assert want and [(p["center"], p["area_pxl"]) for p in got] == [(p["center"], p["area_pxl"]) for p in want]


# =========================================================================== UX-U16 the dark edge
def _contrast(rgb, grey):
    def lum(c):
        lin = [v / 255 / 12.92 if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in c]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2] + 0.05
    a, b = lum(rgb), lum((grey,) * 3)
    return max(a, b) / min(a, b)


def test_u16_a_light_lawn_gets_a_dark_edge_under_the_outlines_on_screen_only(tab, tmp_path):
    ed = tab.editor
    _every_class(ed)
    green = pgui.PLAQUE_CLASSES["auto"][1]
    limit = plaque_canvas._LIGHT_LAWN
    assert _contrast(green, limit) >= 3.0 > _contrast(green, limit + 1)
    assert ed.lawn_gray > limit
    edges = list(ed._edge_items)
    outlines = [i for i in ed._overlay if isinstance(i, (QGraphicsEllipseItem, QGraphicsPolygonItem))]
    assert not set(edges) & set(ed._overlay) and len(outlines) == len(ed.plaques)
    dashes = lambda pen: [round(d * pen.widthF(), 3) for d in pen.dashPattern()]
    # one edge per line type, broken exactly where that outline is broken
    assert sorted(dashes(e.pen()) for e in edges) == sorted(
        [list(d) for d in {tuple(dashes(i.pen())) for i in outlines}]) and len(edges) == 3
    assert all(e.scene() is ed.scene and e.zValue() < outlines[0].zValue()
               and e.pen().widthF() == outlines[0].pen().widthF() + 2
               and (e.pen().style() == Qt.SolidLine or e.pen().capStyle() == Qt.FlatCap) for e in edges)
    box, got = outlines[0].boundingRect(), edges[0].path().boundingRect()
    for i in outlines[1:]:
        box = box.united(i.boundingRect())
    for e in edges[1:]:
        got = got.united(e.path().boundingRect())
    assert max(abs(got.left() - box.left()), abs(got.right() - box.right())) < 4      # all plaques
    with_edge = [cv2.imread(f(ed, tmp_path)) for f in FIGURES.values()]
    ed.lawn_gray = limit                                            # a dark lawn: drawn as before
    ed._render()
    assert ed._edge_items == [] and all(e.scene() is None for e in edges)
    for a, f in zip(with_edge, FIGURES.values()):                   # and in no file either way
        np.testing.assert_array_equal(a, cv2.imread(f(ed, tmp_path)))
    ed.lawn_gray = 200
    ed._select_all(); ed._remove_selected()
    assert ed._edge_items == []
