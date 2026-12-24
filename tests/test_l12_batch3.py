"""Improvement loop 2026-12, lane "batch3": verification findings on the folder batch."""
import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import batch_measure, engine_api          # noqa: E402

SMALL = os.path.join(ROOT, "Test_plates", "small", "Plate_1.tif")


def _folder(tmp_path, *names, source=SMALL):
    d = tmp_path / "in"
    d.mkdir(exist_ok=True)
    for n in names:
        shutil.copy(source, d / n)
    return str(d)


def _tree(d):
    """{relative path: bytes, or 'link'} of everything under d."""
    out = {}
    for r, dirs, files in os.walk(d):
        for f in files + dirs:
            p = os.path.join(r, f)
            if os.path.islink(p):
                out[os.path.relpath(p, d)] = "link"
            elif os.path.isfile(p):
                with open(p, "rb") as fh:
                    out[os.path.relpath(p, d)] = fh.read()
            else:
                out[os.path.relpath(p, d)] = "folder"
    return out


def _victim(tmp_path, *names):
    v = tmp_path / "victim"
    v.mkdir()
    for n in names:
        (v / n).write_text("victim\n")
    return v


# =========================================================================== V-security-1: links
needs_links = pytest.mark.skipif(sys.platform.startswith("win"), reason="needs symbolic links")

LINKS = ["out folder", "plate folder", "per_plate.csv", "all_plaques.csv", "stale_per_plate.csv",
         "run_metadata.json", "stale_run_metadata.json", "a/data-green-a.csv",
         "a/stale_data-green-a.csv", "a/out_a.tif", "a/out_a_legend_text.txt",
         "a/out_a_legend_key.png", "a/a_plate.fiji.txt", "a/precise_a.csv", "dangling table",
         "dangling plate folder", "dangling out folder"]


@needs_links
@pytest.mark.parametrize("workers", [1, 3])
@pytest.mark.parametrize("what", LINKS)
def test_a_link_in_the_output_folder_is_refused_and_nothing_is_written(tmp_path, monkeypatch,
                                                                       capsys, what, workers):
    folder = _folder(tmp_path, "a.tif", "b.tif", "c.tif")
    out = os.path.join(folder, "out_batch")
    v = _victim(tmp_path, "file.txt", "per_plate.csv", "data-green-a.csv", "out_a.tif")
    if what == "out folder":
        link, target = out, str(v)
    elif what == "dangling out folder":
        link, target = out, str(tmp_path / "nowhere")
    else:
        os.makedirs(out)
        if what == "plate folder":
            link, target = os.path.join(out, "a"), str(v)
        elif what == "dangling plate folder":
            link, target = os.path.join(out, "b"), str(tmp_path / "nowhere")
        elif what == "dangling table":
            link, target = os.path.join(out, "all_plaques.csv"), str(tmp_path / "nowhere")
        else:
            link, target = os.path.join(out, what), str(v / "file.txt")
            os.makedirs(os.path.dirname(link), exist_ok=True)
    os.symlink(target, link)
    measured = []
    monkeypatch.setattr(engine_api, "detect_single", lambda *a, **k: measured.append(1))
    before = _tree(str(tmp_path))
    with pytest.raises(batch_measure.OutputFolderError) as err:
        batch_measure.batch_measure(folder, workers=workers)
    assert str(err.value) == (
        "Results cannot be saved: %s is a link that leads somewhere else, so nothing was "
        "written; remove the link or choose another output folder." % link)
    assert batch_measure.main([folder, "--workers", str(workers)]) == 1
    assert str(err.value) in capsys.readouterr().err
    with pytest.raises(batch_measure.OutputFolderError):            # the Batch tab's pre-run check
        batch_measure.check_output_folder(out + os.sep, folder)
    assert measured == [] and _tree(str(tmp_path)) == before


@needs_links
@pytest.mark.parametrize("workers", [1, 3])
def test_links_that_are_left_around_do_not_matter_and_linked_photos_are_measured(tmp_path,
                                                                                 workers):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    shutil.copy(SMALL, elsewhere / "p.tif")
    folder = _folder(tmp_path, "a.tif", "b.tif")
    os.symlink(str(elsewhere / "p.tif"), os.path.join(folder, "p.tif"))
    v = _victim(tmp_path, "file.txt")
    out = os.path.join(folder, "out_batch")
    os.makedirs(os.path.join(out, "a"))
    # names Batch does not write: its old fixed temporary names, and a file of the user's
    for link in (".tmp_per_plate.csv", ".tmp_all_plaques.csv", "a/my notes.txt"):
        os.symlink(str(v / "file.txt"), os.path.join(out, link))
    before = _tree(str(v)), _tree(str(elsewhere))
    res = batch_measure.batch_measure(folder, workers=workers)
    assert res["errors"] == [] and list(res["summary_df"]["image"]) == ["a.tif", "b.tif", "p.tif"]
    assert (_tree(str(v)), _tree(str(elsewhere))) == before
    assert not os.path.islink(os.path.join(out, "per_plate.csv"))
    # the only temporary names left are the links that were there before
    assert sorted(f for f in os.listdir(out) if f.startswith(".tmp")) == [
        ".tmp_all_plaques.csv", ".tmp_per_plate.csv"]
    mask = os.umask(0)
    os.umask(mask)
    for name in batch_measure.COMBINED_FILES:
        assert os.stat(os.path.join(out, name)).st_mode & 0o777 == 0o666 & ~mask
