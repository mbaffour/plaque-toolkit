"""Improvement loop 2026-12, lane "batch3": verification findings on the folder batch."""
import contextlib
import os
import shutil
import signal
import subprocess
import sys
import time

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

LINKS = ["plate folder", "per_plate.csv", "all_plaques.csv", "stale_per_plate.csv",
         "run_metadata.json", "stale_run_metadata.json", "a/data-green-a.csv",
         "a/stale_data-green-a.csv", "a/out_a.tif", "a/out_a_legend_text.txt",
         "a/out_a_legend_key.png", "a/a_plate.fiji.txt", "a/precise_a.csv", "a/a_pst.json",
         "a/plaqseg_a.csv", "a/plaqseg_overlay_a.jpg", "dangling table",
         "dangling plate folder"]


@needs_links
@pytest.mark.parametrize("workers", [1, 3])
@pytest.mark.parametrize("what", LINKS)
def test_a_link_in_the_output_folder_is_refused_and_nothing_is_written(tmp_path, monkeypatch,
                                                                       capsys, what, workers):
    folder = _folder(tmp_path, "a.tif", "b.tif", "c.tif")
    out = os.path.join(folder, "out_batch")
    v = _victim(tmp_path, "file.txt", "per_plate.csv", "data-green-a.csv", "out_a.tif")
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
def test_a_linked_output_folder_is_written_into(tmp_path, workers):
    folder = _folder(tmp_path, "a.tif", "b.tif", "c.tif")
    drive = tmp_path / "drive"
    drive.mkdir()
    out = os.path.join(folder, "out_batch")
    os.symlink(str(drive), out)
    for _again in range(2):
        res = batch_measure.batch_measure(folder, workers=workers)
        assert res["errors"] == [] and res["out_dir"] == out
        assert os.path.islink(out) and batch_measure.run_status(str(drive)) is True
        assert sorted(os.listdir(drive)) == ["a", "all_plaques.csv", "b", "c", "per_plate.csv",
                                             "run_metadata.json"]
        assert (drive / "a" / "data-green-a.csv").is_file()
    v = _victim(tmp_path, "file.txt")                      # a link inside it is still refused
    os.remove(drive / "per_plate.csv")
    os.symlink(str(v / "file.txt"), str(drive / "per_plate.csv"))
    before = _tree(str(tmp_path))
    with pytest.raises(batch_measure.OutputFolderError):
        batch_measure.batch_measure(folder, workers=workers)
    assert _tree(str(tmp_path)) == before


@needs_links
def test_an_output_folder_link_that_leads_nowhere_creates_nothing(tmp_path):
    folder = _folder(tmp_path, "a.tif")
    out = os.path.join(folder, "out_batch")
    os.symlink(str(tmp_path / "unplugged"), out)
    before = _tree(str(tmp_path))
    with pytest.raises(batch_measure.OutputFolderError):
        batch_measure.batch_measure(folder)
    assert _tree(str(tmp_path)) == before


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


# =========================================================================== V-cli-2 / V-cli-8
def _group(pgid):
    """PIDs of the live processes in a process group."""
    out = subprocess.run(["ps", "-axo", "pid=,pgid=,stat="], capture_output=True, text=True).stdout
    return [int(f[0]) for f in (line.split() for line in out.splitlines())
            if int(f[1]) == pgid and not f[2].startswith("Z")]


def _wait_for(what, seconds, message):
    end = time.time() + seconds
    while time.time() < end:
        value = what()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError(message)


def _default_signals():
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, signal.SIG_DFL)


@contextlib.contextmanager
def _batch_process(tmp_path, workers, plates=8):
    """A real `python -m app.batch_measure` in its own process group; every process of it that
    is still alive at the end is killed by PID, and none may be left."""
    folder = _folder(tmp_path, *("p%d.tif" % i for i in range(plates)))
    log = tmp_path / "log.txt"
    with open(log, "w") as fh:
        p = subprocess.Popen(
            [sys.executable, "-B", "-m", "app.batch_measure", folder, "--workers", str(workers),
             "--out", str(tmp_path / "o")], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT,
            env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1"),
            start_new_session=True, preexec_fn=_default_signals)
    try:
        yield p, str(tmp_path / "o"), lambda: log.read_text()
    finally:
        for pid in _group(p.pid):
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
        p.wait(timeout=30)
        _wait_for(lambda: not _group(p.pid), 20, "processes of the run are still alive")


def _newest(folder):
    return max(os.path.getmtime(os.path.join(r, f)) for r, _d, fs in os.walk(folder) for f in fs)


posix = pytest.mark.skipif(sys.platform.startswith("win"), reason="POSIX signals")


@posix
@pytest.mark.parametrize("how", [signal.SIGKILL, signal.SIGTERM], ids=["sigkill", "sigterm"])
def test_no_worker_outlives_a_killed_parent(tmp_path, how):
    with _batch_process(tmp_path, workers=3) as (p, out, log):
        _wait_for(lambda: "1/8 " in log(), 300, "no plate finished:\n" + log())
        family = _group(p.pid)
        assert len(family) >= 4                               # the parent and three workers
        if how == signal.SIGKILL:
            killed = time.time()
            p.send_signal(how)
            p.wait(timeout=30)
            _wait_for(lambda: not _group(p.pid), 8, "left behind: %s" % _group(p.pid))
            time.sleep(2)
            assert _newest(out) < killed + 1.0                # nothing written after it died
        else:                                                 # handled as a cancel
            p.send_signal(how)
            assert p.wait(timeout=300) == 128 + signal.SIGTERM
            _wait_for(lambda: not _group(p.pid), 8, "left behind: %s" % _group(p.pid))
            assert "Stopped: " in log() and "of 8 images measured" in log()
            assert "could not measure plates in parallel" not in log()
        assert batch_measure.run_status(out) is False
        assert not os.path.exists(os.path.join(out, "per_plate.csv"))
        assert "Traceback" not in log()


@posix
@pytest.mark.parametrize("workers,when", [(3, "as the workers start"), (3, "while measuring"),
                                          (1, "while measuring")])
def test_ctrl_c_stops_with_one_line_and_no_traceback(tmp_path, workers, when):
    with _batch_process(tmp_path, workers) as (p, out, log):
        if when == "while measuring":
            _wait_for(lambda: "1/8 " in log(), 300, "no plate finished:\n" + log())
        else:
            _wait_for(lambda: len(_group(p.pid)) >= 4, 120, "no workers")
        for pid in _group(p.pid):                             # Ctrl-C reaches them all
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGINT)
        assert p.wait(timeout=300) == 128 + signal.SIGINT
        _wait_for(lambda: not _group(p.pid), 8, "left behind: %s" % _group(p.pid))
        text = log()
        assert "Traceback" not in text and "KeyboardInterrupt" not in text, text
        assert text.count("Stopping: no new plate is started") == 1
        assert batch_measure.run_status(out) is False
        assert not os.path.exists(os.path.join(out, "per_plate.csv"))


# =========================================================================== V-cli-4: dish size
@pytest.mark.parametrize("bad", ["nan", "inf", "-inf", "0", "-5"])
def test_an_impossible_dish_size_is_refused_before_anything(tmp_path, monkeypatch, capsys, bad):
    folder = _folder(tmp_path, "a.tif")
    before = _tree(folder)
    measured = []
    monkeypatch.setattr(engine_api, "detect_single", lambda *a, **k: measured.append(1))
    want = "the dish diameter must be a number of millimetres above 0, got %r" % float(bad)
    with pytest.raises(ValueError) as err:
        batch_measure.batch_measure(folder, plate_mm=float(bad))
    assert str(err.value) == want
    with pytest.raises(SystemExit) as stop:
        batch_measure.main([folder, "--plate-mm=" + bad])
    assert stop.value.code == 2
    assert "--plate-mm: " + want in capsys.readouterr().err
    assert measured == [] and _tree(folder) == before


def test_no_dish_size_still_means_pixels_only(tmp_path):
    res = batch_measure.batch_measure(_folder(tmp_path, "a.tif"), plate_mm=None)
    assert res["errors"] == [] and res["summary_df"]["mm_per_px"].isna().all()
    assert res["all_df"]["DIAMETER_PXL"].notna().all()


# =========================================================================== V-security-4: names
@pytest.mark.parametrize("workers", [1, 3])
def test_an_image_named_like_a_batch_file_gets_a_safe_folder_and_a_note(tmp_path, workers):
    stems = ["per_plate.csv", "All_Plaques.csv", "run_metadata.json", "stale_per_plate.csv"]
    folder = _folder(tmp_path, *[s + ".tif" for s in stems])
    out = str(tmp_path / "o")
    for _again in range(2):                                   # the second run failed too
        res = batch_measure.batch_measure(folder, out_dir=out, workers=workers)
        assert res["errors"] == [] and batch_measure.run_status(out) is True
        assert res["output_names"] == {s + ".tif": s + "_tif" for s in stems}
        for s in stems:
            assert os.path.isfile(os.path.join(out, s + "_tif", "data-green-%s_tif.csv" % s))
        notes = dict(zip(res["summary_df"]["image"], res["summary_df"]["notes"]))
        assert notes["per_plate.csv.tif"].endswith(
            "Its results are in the folder per_plate.csv_tif: Batch uses the name "
            "per_plate.csv itself.")
    assert sorted(f for f in os.listdir(out) if os.path.isfile(os.path.join(out, f))) == [
        "all_plaques.csv", "per_plate.csv", "run_metadata.json"]


@pytest.mark.parametrize("left", [["per_plate.csv"], ["per_plate.csv", "stale_per_plate.csv"]],
                         ids=["one folder", "both"])
def test_a_folder_left_under_a_table_name_is_refused_before_measuring(tmp_path, monkeypatch, left):
    """An older version left these for an image named per_plate.csv.tif."""
    folder, out = _folder(tmp_path, "a.tif"), tmp_path / "o"
    for name in left:
        (out / name).mkdir(parents=True)
        (out / name / "data.csv").write_text("x")
    measured = []
    monkeypatch.setattr(engine_api, "detect_single", lambda *a, **k: measured.append(1))
    before = _tree(str(tmp_path))
    with pytest.raises(batch_measure.OutputFolderError) as err:
        batch_measure.batch_measure(folder, out_dir=str(out))
    assert str(err.value) == (
        "Results cannot be saved: %s is a folder, and Batch writes a file of that name; rename "
        "or remove it, or choose another output folder." % (out / "per_plate.csv"))
    assert measured == [] and _tree(str(tmp_path)) == before


@needs_links
def test_a_link_is_seen_under_the_files_of_an_image_named_stale(tmp_path):
    folder, v = _folder(tmp_path, "stale_x.tif"), _victim(tmp_path, "file.txt")
    out = os.path.join(folder, "out_batch")
    os.makedirs(os.path.join(out, "stale_x"))
    os.symlink(str(v / "file.txt"), os.path.join(out, "stale_x", "stale_x_plate.tif"))
    with pytest.raises(batch_measure.OutputFolderError):
        batch_measure.batch_measure(folder, crops=True)
    assert (v / "file.txt").read_text() == "victim\n"


# =========================================================================== V-desktop-7: re-runs
def _files(out):
    """{plate folder: its file names}."""
    return {d: sorted(os.listdir(os.path.join(out, d))) for d in sorted(os.listdir(out))
            if os.path.isdir(os.path.join(out, d))}


@pytest.mark.parametrize("how", ["cancelled", "killed", "failed to write"])
def test_a_rerun_that_does_not_finish_leaves_no_older_plate_looking_current(tmp_path,
                                                                           monkeypatch, how):
    folder, out = _folder(tmp_path, "a.tif", "b.tif", "c.tif"), str(tmp_path / "o")
    batch_measure.batch_measure(folder, out_dir=out, plate_mm=100, workers=1)
    first = _files(out)
    os.remove(os.path.join(folder, "c.tif"))              # its old results must not stay either
    done = []

    def stop(line):
        done.append(line)
        if how == "killed":
            raise KeyboardInterrupt
    kwargs = dict(out_dir=out, plate_mm=50, workers=1, progress=stop,
                  should_cancel=lambda: how == "cancelled" and len(done) >= 1)
    if how == "failed to write":
        def full(*_a):
            raise OSError(28, "No space left on device")
        monkeypatch.setattr(batch_measure, "_write_csv_atomic", full)
    if how == "cancelled":
        batch_measure.batch_measure(folder, **kwargs)
    else:
        with pytest.raises(KeyboardInterrupt if how == "killed" else OSError):
            batch_measure.batch_measure(folder, **kwargs)
    now = _files(out)
    measured = ["a", "b"] if how == "failed to write" else ["a"]
    for plate in "abc":
        if plate in measured:                              # this run's, and nothing stale
            assert now[plate] == first[plate]
        else:
            assert now[plate] == sorted("stale_" + f for f in first[plate])


def test_a_run_after_a_killed_one_sets_aside_what_only_the_killed_run_measured(tmp_path):
    folder, out = _folder(tmp_path, "a.tif", "b.tif"), str(tmp_path / "o")

    def killed(_line):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):                    # a new output folder: no history
        batch_measure.batch_measure(folder, out_dir=out, workers=1, progress=killed)
    os.remove(os.path.join(folder, "a.tif"))
    batch_measure.batch_measure(folder, out_dir=out, workers=1)
    now = _files(out)
    assert now["a"] and all(f.startswith("stale_") for f in now["a"])
    assert now["b"] and not any(f.startswith("stale_") for f in now["b"])
    batch_measure.batch_measure(folder, out_dir=out, workers=1)      # unchanged plates, again
    assert _files(out) == now


@needs_links
def test_an_earlier_runs_plate_folder_that_is_now_a_link_is_refused(tmp_path):
    folder, out = _folder(tmp_path, "a.tif", "b.tif"), str(tmp_path / "o")
    batch_measure.batch_measure(folder, out_dir=out, workers=1)
    v = _victim(tmp_path, "data-green-a.csv")
    shutil.rmtree(os.path.join(out, "a"))
    os.symlink(str(v), os.path.join(out, "a"))
    os.remove(os.path.join(folder, "a.tif"))              # only the old record names folder "a"
    before = _tree(str(tmp_path))
    with pytest.raises(batch_measure.OutputFolderError):
        batch_measure.batch_measure(folder, out_dir=out)
    assert _tree(str(tmp_path)) == before


def test_a_record_cannot_send_the_clean_up_outside_the_output_folder(tmp_path):
    import json
    folder, out = _folder(tmp_path, "a.tif"), tmp_path / "o"
    out.mkdir()
    (tmp_path / "data-green-...csv").write_text("x")
    (out / "run_metadata.json").write_text(json.dumps({
        "tool": "app/batch_measure.py", "images": [{"file": "q.tif", "output_name": ".."},
                                                    {"file": "q.tif", "output_name": "../in"}]}))
    assert batch_measure._previous_plates(str(out)) == []


# =========================================================================== V-security-3: names
@pytest.mark.parametrize("workers", [1, 3])
def test_a_formula_like_file_name_is_written_as_text_in_the_combined_tables(tmp_path, workers):
    import pandas as pd
    stems = ["=1+1", "+phage", "-T4", "@x", "\tt", "plain"]
    folder, out = _folder(tmp_path, *[s + ".tif" for s in stems]), str(tmp_path / "o")
    open(os.path.join(folder, "=bad.png"), "w").write("x")
    res = batch_measure.batch_measure(folder, out_dir=out, workers=workers)
    images = list(res["summary_df"]["image"])
    assert sorted(images) == sorted([s + ".tif" for s in stems] + ["=bad.png"])   # real names
    safe = [i if i == "plain.tif" else "'" + i for i in images]
    per_plate = pd.read_csv(os.path.join(out, "per_plate.csv"))
    assert list(per_plate["image"]) == safe
    bad = per_plate[per_plate["image"] == "'=bad.png"]["error"].iloc[0]
    assert bad.startswith("'=bad.png: not a readable image")
    plaques = pd.read_csv(os.path.join(out, "all_plaques.csv"))
    assert set(plaques["IMAGE"]) == {s for s in safe if s != "'=bad.png"}
    assert set(res["all_df"]["IMAGE"]) == {s + ".tif" for s in stems}
    assert os.path.isfile(os.path.join(out, "=1+1", "data-green-=1+1.csv"))
