"""L12 canvas lane: label files, the training store, the Fiji bundle, zoom, cursors."""
import builtins
import csv
import json
import os
import shutil

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import label_store
from app import validate as V

PLAQUE = {"index": 1, "x_px": 10.0, "y_px": 12.0, "r_px": 3.0}


@pytest.fixture(autouse=True)
def training_dir(tmp_path, monkeypatch):
    d = tmp_path / "train"
    monkeypatch.setenv("PLAQUE_TRAINING_DIR", str(d))     # never the real training store
    return d


def _write_label(path, **meta):
    path.parent.mkdir(parents=True, exist_ok=True)
    meta.setdefault("schema", "plaque-groundtruth-v1")
    path.write_text(json.dumps({"meta": meta, "plaques": [PLAQUE]}), encoding="utf-8")
    return path


def _images(training_dir):
    d = training_dir / "images"
    return sorted(os.listdir(d)) if d.exists() else []


def _spy_open(monkeypatch):
    seen = []
    real = builtins.open

    def spy(f, *a, **k):
        seen.append(str(f))
        return real(f, *a, **k)

    monkeypatch.setattr(builtins, "open", spy)
    return seen


# --------------------------------------------------------------------------- SEC-S1
@pytest.mark.parametrize("key", ["image_path", "image_path_tif", "image_relative"])
def test_s1_a_path_outside_the_label_folder_is_never_opened_or_copied(tmp_path, training_dir, monkeypatch, key):
    secret = tmp_path / "elsewhere-private" / ("secret.tif" if key != "image_path" else "secret.txt")
    secret.parent.mkdir()
    secret.write_bytes(b"PRIVATE")
    meta = ({"image": "../elsewhere-private/secret.tif"} if key == "image_relative"
            else {"image": "plate.tif", "image_path": str(secret)})
    lab = _write_label(tmp_path / "labels" / "labels_x.json", **meta)
    seen = _spy_open(monkeypatch)
    out = label_store.ingest_label_file(str(lab))
    assert not [p for p in seen if "elsewhere-private" in p]
    assert _images(training_dir) == []
    stored = json.load(open(out))["meta"]
    assert stored["image_sha1"] is None and stored["image_stored"] is None
    assert str(tmp_path) not in json.dumps(stored)

    # calling the store with that meta and no image of one's own does not follow it either
    label_store.file_into_store(dict(meta, image="other.tif"), [PLAQUE])
    assert not [p for p in seen if "elsewhere-private" in p] and _images(training_dir) == []

    monkeypatch.setattr(V, "_engine", lambda: pytest.fail("the engine was given an outside image"))
    with pytest.raises(FileNotFoundError) as err:
        V.score_label_file(str(lab), mode="current")
    if key != "image_relative":
        assert str(err.value) == (
            "the label file points to %s outside its own folder and the chosen folder, so it was not "
            "opened; put the photo next to the label file and run again" % secret.name)


def test_s1_ingest_says_in_one_sentence_that_an_outside_path_was_not_followed(tmp_path, capsys):
    secret = tmp_path / "elsewhere-private" / "secret.tif"
    secret.parent.mkdir()
    secret.write_bytes(b"PRIVATE")
    lab = _write_label(tmp_path / "labels" / "labels_x.json", image="plate.tif", image_path=str(secret))
    label_store.ingest_label_file(str(lab))
    assert capsys.readouterr().err.strip() == (
        "labels_x.json: secret.tif is outside the label file's folder, so it was not copied; "
        "the labels were filed without the photo")


def test_s1_a_symlink_out_of_the_folder_is_not_followed(tmp_path, training_dir):
    secret = tmp_path / "elsewhere-private" / "secret.tif"
    secret.parent.mkdir()
    secret.write_bytes(b"PRIVATE")
    (tmp_path / "labels").mkdir()
    try:
        os.symlink(secret, tmp_path / "labels" / "plate.tif")
    except (OSError, NotImplementedError):
        pytest.skip("no symlinks here")
    lab = _write_label(tmp_path / "labels" / "labels_x.json", image="plate.tif")
    label_store.ingest_label_file(str(lab))
    assert _images(training_dir) == []


def test_s1_the_name_is_matched_in_the_label_and_chosen_folders(tmp_path, training_dir):
    d = tmp_path / "labels"
    lab = _write_label(d / "labels_p.json", image="plate.tif", image_path=r"C:\Users\someone\plate.tif")
    (d / "plate.tif").write_bytes(b"BESIDE")
    assert V._resolve_image_path(str(lab), json.load(open(lab))["meta"]) == str(d / "plate.tif")
    out = label_store.ingest_label_file(str(lab))
    assert (training_dir / "images" / _images(training_dir)[0]).read_bytes() == b"BESIDE"
    assert json.load(open(out))["meta"]["image_path"] == "plate.tif"     # no user name kept

    chosen = tmp_path / "chosen"
    chosen.mkdir()
    (chosen / "q.jpg").write_bytes(b"Q")
    meta = {"image": "q.jpg", "image_path": "/nowhere/q.jpg"}
    assert V._resolve_image_path(str(lab), meta, str(chosen)) == str(chosen / "q.jpg")
    assert V._resolve_image_path(str(lab), meta) is None


@pytest.mark.parametrize("stem", ["IMG_3907", "IMG_3912"])
def test_s1_bundled_labels_still_resolve_with_their_photo_beside_them(tmp_path, stem):
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "validation", "ground_truth", "labels_%s.json" % stem)
    lab = tmp_path / os.path.basename(src)
    shutil.copy(src, lab)
    (tmp_path / (stem + ".jpeg")).write_bytes(b"photo")
    meta = json.load(open(lab))["meta"]
    assert V._resolve_image_path(str(lab), meta) == str(tmp_path / (stem + ".jpeg"))


# --------------------------------------------------------------------------- the editor
@pytest.fixture
def editor(qtbot, tmp_path, monkeypatch, neutral_plate_tif):
    from app import engine_api
    from app.plaque_canvas import PlaqueCanvas
    photo_dir = tmp_path / "plates"
    photo_dir.mkdir()
    photo = str(shutil.copy(neutral_plate_tif, photo_dir / "P.tif"))
    det = engine_api.detect_single(photo, plate_mm=90)
    ed = PlaqueCanvas(det, photo, str(photo_dir / "out"))
    qtbot.addWidget(ed)
    ed.said = []
    monkeypatch.setattr(ed, "_info", lambda title, text: ed.said.append((title, text)))
    monkeypatch.setattr(ed, "_open_folder", lambda path: None)
    monkeypatch.setattr(ed, "_ask_path", lambda *a: pytest.fail("a file dialog was opened"))
    ed.resize(900, 700)
    ed.show()
    qtbot.waitExposed(ed)
    return ed


# --------------------------------------------------------------------------- SEC-S7
def test_s7_exported_labels_name_the_photo_without_its_folder(editor, tmp_path, training_dir):
    out = tmp_path / "plates" / "out"
    out.mkdir()
    editor.export_groundtruth(str(out / "labels_P.json"))
    text = (out / "labels_P.json").read_text()
    meta = json.loads(text)["meta"]
    assert meta["image"] == meta["image_path"] == "P.tif"
    assert str(tmp_path) not in text
    assert _images(training_dir)                       # the store still gets its copy of the photo
    assert ("To score these labels on the Validate tab, keep a copy of P.tif in the same folder as "
            "the labels file.") in editor.said[-1][1]
    # beside the photo nothing needs saying, and the labels score from there
    beside = tmp_path / "plates" / "labels_P2.json"
    editor.export_groundtruth(str(beside))
    assert "keep a copy" not in editor.said[-1][1]
    assert V.score_label_file(str(beside), mode="current")["recall"] > 0.9


# --------------------------------------------------------------------------- ROB-F17
OLD = "date,label_id,sample,image,n_plaques\n2025-01-01,x,WT,a.tif,5\n"
# what the old code appended under that header: 15 values, so n_plaques was read from the wrong one
BROKEN = OLD + "2026-01-01,y,T1,,t.tif,,labels/y.json,1,0,0.07,app,,,,\n"


def _rows(root):
    with open(root / "catalog.csv", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


@pytest.mark.parametrize("before,n_before,total_before", [(OLD, 1, 5), (BROKEN, 2, 6), (OLD.rstrip(), 1, 5)])
def test_f17_an_older_catalog_is_migrated_not_appended_under_the_wrong_header(
        training_dir, before, n_before, total_before):
    training_dir.mkdir()
    (training_dir / "catalog.csv").write_text(before, encoding="utf-8")
    assert label_store.catalog_summary()[:2] == (n_before, total_before)
    label_store.file_into_store({"image": "P-1.tif", "mm_per_px": 0.07}, [PLAQUE])
    assert label_store.catalog_summary()[:2] == (n_before + 1, total_before + 1)
    rows = _rows(training_dir)
    assert list(rows[0]) == label_store.CATALOG_COLS
    assert (rows[0]["label_id"], rows[0]["image"], rows[0]["n_plaques"]) == ("x", "a.tif", "5")
    assert (rows[-1]["sample"], rows[-1]["replicate"], rows[-1]["image_stored"], rows[-1]["n_plaques"],
            rows[-1]["source"]) == ("P", "1", "", "1", "app")


def test_f17_a_column_the_user_added_is_kept(training_dir):
    training_dir.mkdir()
    (training_dir / "catalog.csv").write_text("label_id,n_plaques,mine\nx,5,keep\n", encoding="utf-8")
    label_store.file_into_store({"image": "P.tif"}, [PLAQUE])
    assert [r["mine"] for r in _rows(training_dir)] == ["keep", ""]


@pytest.mark.parametrize("junk", [b"\xff\xfe garbage", b"a;b;c\n1;2;3\n"])
def test_f17_a_corrupt_catalog_is_a_plain_message_and_nothing_is_written(training_dir, junk):
    training_dir.mkdir()
    (training_dir / "catalog.csv").write_bytes(junk)
    for call in (label_store.catalog_summary,
                 lambda: label_store.file_into_store({"image": "P.tif"}, [PLAQUE])):
        with pytest.raises(label_store.LabelStoreError) as err:
            call()
        assert str(err.value) == (
            "the training store's catalog.csv is not a readable label catalog (%s); move it "
            "somewhere else and export again" % (training_dir / "catalog.csv"))
    assert (training_dir / "catalog.csv").read_bytes() == junk
    assert sorted(os.listdir(training_dir)) == ["catalog.csv"]


@pytest.mark.parametrize("kind", ["a file", "read-only", "corrupt"])
def test_f17_the_editor_says_when_the_labels_did_not_reach_the_store(editor, tmp_path, training_dir, kind):
    if kind == "a file":
        training_dir.write_text("x")
        reason = "Not a directory"
    elif kind == "read-only":
        if not hasattr(os, "geteuid") or os.geteuid() == 0:
            pytest.skip("needs a read-only folder")
        training_dir.mkdir()
        training_dir.chmod(0o500)
        reason = "Permission denied"
    else:
        training_dir.mkdir()
        (training_dir / "catalog.csv").write_bytes(b"\xff\xfe")
        reason = "catalog.csv is not a readable label catalog"
    lab = tmp_path / "plates" / "labels_P.json"
    try:
        editor.export_groundtruth(str(lab))
    finally:
        if kind == "read-only":
            training_dir.chmod(0o700)
    assert lab.exists()                                       # the export itself still happens
    title, text = editor.said[-1]
    assert "NOT filed into your training store (%s)" % training_dir in text and reason in text
    assert "Also filed" not in text
    assert "NOT filed into the training store" in editor.hint.text()


# --------------------------------------------------------------------------- Fiji bundle wiring
def test_the_fiji_map_carries_the_key_when_the_switch_is_on(editor, tmp_path):
    import cv2
    files = {}
    for on in (False, True):
        editor.key_cb.setChecked(on)
        d = tmp_path / ("fiji_on" if on else "fiji_off")
        assert editor.export_fiji_bundle(str(d)) == str(d)
        files[on] = (cv2.imread(str(d / "P_map.png")), cv2.imread(str(d / "P_map_legend_key.png")),
                     (d / "P_map_legend_text.txt").read_text())
    (off_map, off_key, off_text), (on_map, on_key, on_text) = files[False], files[True]
    assert np.array_equal(off_key, on_key) and off_text == on_text
    h, w = off_map.shape[:2]
    assert on_map.shape[0] * on_map.shape[1] > h * w             # the key sits beside the plate
    assert np.array_equal(on_map[:h, :w], off_map)               # whose own pixels are unchanged
    from app import fiji_export
    from plaque_stats import legend_key
    import plaque_gui as pgui
    want, _rect = pgui.place_key(off_map, fiji_export.map_key(len(editor.plaques)))
    assert np.array_equal(on_map, want)


# --------------------------------------------------------------------------- UX-U3 zoom
def _wheel(view, angle=(0, 0), pixel=(0, 0), pos=None, phase=None):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    pos = pos or QPointF(view.viewport().rect().center())
    ev = QWheelEvent(pos, QPointF(view.viewport().mapToGlobal(pos.toPoint())), QPoint(*pixel),
                     QPoint(*angle), Qt.NoButton, Qt.NoModifier,
                     Qt.NoScrollPhase if phase is None else phase, False)
    QApplication.sendEvent(view.viewport(), ev)


def _scale(view):
    return view.transform().m11()


def test_u3_a_wheel_notch_zooms_as_before_and_small_deltas_zoom_in_proportion(editor):
    view = editor.view
    s0 = _scale(view)
    _wheel(view, angle=(0, 120))
    assert _scale(view) / s0 == pytest.approx(1.2)
    _wheel(view, angle=(0, -120))
    assert _scale(view) == pytest.approx(s0)
    for _ in range(10):
        _wheel(view, angle=(0, 4))                   # was 1.2**10 = 6.2x
    assert _scale(view) / s0 == pytest.approx(1.2 ** (40 / 120.0))


def test_u3_a_sideways_swipe_does_not_zoom(editor):
    from PySide6.QtCore import Qt
    s0 = _scale(editor.view)
    _wheel(editor.view, angle=(240, 0))
    _wheel(editor.view, angle=(40, 0), pixel=(20, 0), phase=Qt.ScrollUpdate)
    _wheel(editor.view)
    assert _scale(editor.view) == pytest.approx(s0)


def test_u3_trackpad_pixels_zoom_smoothly(editor):
    from PySide6.QtCore import Qt
    s0 = _scale(editor.view)
    for _ in range(30):                              # 60 px of finger travel = one notch
        _wheel(editor.view, angle=(0, 16), pixel=(0, 2), phase=Qt.ScrollUpdate)
    assert _scale(editor.view) / s0 == pytest.approx(1.2)


def test_u3_zoom_stays_centred_on_the_cursor(editor):
    from PySide6.QtCore import QPointF, Qt
    view = editor.view
    for _ in range(6):
        _wheel(view, angle=(0, 120))                 # zoomed in: there is room to scroll
    c = view.viewport().rect().center()
    pos = QPointF(c.x() + 90, c.y() - 60)
    under = lambda: view.viewportTransform().inverted()[0].map(pos)
    before = under()
    for _ in range(40):
        _wheel(view, pixel=(0, 3), phase=Qt.ScrollUpdate, pos=pos)
    d = (under() - before) * _scale(view)            # drift on screen, px
    assert abs(d.x()) <= 2 and abs(d.y()) <= 2


def test_u3_pinch_zooms(editor):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QNativeGestureEvent, QPointingDevice
    from PySide6.QtWidgets import QApplication
    view = editor.view
    s0 = _scale(view)
    pos = QPointF(view.viewport().rect().center())
    for value in (0.25, 0.0005):
        QApplication.sendEvent(view.viewport(), QNativeGestureEvent(
            Qt.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(), 2, pos, pos, pos, value,
            QPointF(0, 0)))
    assert _scale(view) / s0 == pytest.approx(1.25 * 1.0005, rel=1e-6)
