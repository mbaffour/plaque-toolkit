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
