"""Improvement loop 2026-12, lane "batch2": legend keys from the batch, parallel plates, stale
per-image files."""
import os
import shutil
import sys

import cv2
import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import batch_key, batch_measure          # noqa: E402
from plaque_stats import legend_key                # noqa: E402

SMALL = os.path.join(ROOT, "Test_plates", "small", "Plate_1.tif")
LARGE = os.path.join(ROOT, "Test_plates", "large", "Plate_6.tif")


def _folder(tmp_path, **sources):
    """A batch folder {name__ext: source image}."""
    d = tmp_path / "in"
    d.mkdir(exist_ok=True)
    for name, src in sources.items():
        name = name.replace("__", ".")
        if name.endswith(".tif"):
            shutil.copy(src, d / name)
        else:
            assert cv2.imwrite(str(d / name), cv2.imread(src))
    return str(d)


def _blank(tmp_path):
    p = str(tmp_path / "blank_source.png")
    cv2.imwrite(p, np.full((600, 600, 3), 120, np.uint8))
    return p


# =========================================================================== item 1: one key
def test_keys_are_returned_and_are_the_ones_beside_the_overlays(tmp_path):
    folder = _folder(tmp_path, a__tif=SMALL, b__tif=LARGE, c__png=_blank(tmp_path))
    out = str(tmp_path / "o")
    res = batch_measure.batch_measure(folder, out_dir=out, scale="auto")
    assert sorted(res["keys"]) == ["a.tif", "b.tif"]                    # no plaques: no key
    assert res["all_df"].attrs["keys"] == res["keys"]
    for image, key in res["keys"].items():
        stem = image[:-4]
        beside = os.path.join(out, stem, "out_%s_legend_text.txt" % stem)
        text = open(beside, encoding="utf-8").read().strip()
        assert legend_key.text_starter(key) == text
        assert batch_key.run_text(res["all_df"], [image]) == text


def test_the_key_of_several_plates_merges_rows_in_class_order_with_every_reason():
    import pandas as pd
    import plaque_gui as pgui
    rows = {c: (pgui.PLAQUE_CLASSES[c][1], pgui.PLAQUE_CLASSES[c][2]) for c in pgui.CLASS_ORDER}

    def key(*spec):
        return pgui.outline_key([(n,) + rows[c] for c, n in spec])
    df = pd.DataFrame()
    df.attrs["keys"] = {
        "1.tif": key(("auto", "auto-detected"), ("nosize", "size not used: split piece too overlapped")),
        "2.tif": key(("manual", "added by hand"),
                     ("nosize", "size not used: outlined at the dark centre only / "
                                "split piece too overlapped"))}
    assert batch_key.run_text(df, ["2.tif", "1.tif"]) == (
        "auto-detected (green, solid line); added by hand (blue, solid line); size not used: "
        "split piece too overlapped / outlined at the dark centre only (cyan, dotted line).")
    assert batch_key.run_key(df, ["x.tif"]) is None and batch_key.run_text(None, []) == ""


# =========================================================================== item 2: a pool
class _LastFirst:
    """Stands in for the process pool: jobs run here, and complete newest first."""

    def __init__(self, log):
        self.log, self.waiting = log, []

    def submit(self, fn, job):
        from concurrent.futures import Future
        f = Future()
        self.waiting.append((f, fn, job))
        self.log.append(("submit", job["name"]))
        return f

    def step(self):
        f, fn, job = self.waiting.pop()
        f.set_result(fn(job))

    def shutdown(self, wait=True):
        self.log.append(("shutdown", wait))


def _fake_pool(monkeypatch):
    import concurrent.futures as cf
    log, pools = [], []

    def new_pool(n):
        pools.append(_LastFirst(log))
        return pools[-1]

    def wait(fs, return_when=None):
        pools[-1].step()
        return {f for f in fs if f.done()}, set()
    monkeypatch.setattr(batch_measure, "_new_pool", new_pool)
    monkeypatch.setattr(cf, "wait", wait)
    return log


def _four(tmp_path):
    return _folder(tmp_path, p1__tif=SMALL, p2__tif=SMALL, p3__tif=SMALL, p4__tif=SMALL)


def _read(out, name):
    with open(os.path.join(out, name), "rb") as fh:
        return fh.read()


def test_rows_keep_the_folder_order_and_progress_counts_completions(tmp_path, monkeypatch):
    folder = _four(tmp_path)
    one, many = str(tmp_path / "one"), str(tmp_path / "many")
    batch_measure.batch_measure(folder, out_dir=one, workers=1)
    _fake_pool(monkeypatch)
    said = []
    res = batch_measure.batch_measure(folder, out_dir=many, workers=3, progress=said.append)
    assert [s.split()[:2] for s in said] == [["1/4", "p3:"], ["2/4", "p4:"], ["3/4", "p2:"], ["4/4", "p1:"]]
    assert list(res["summary_df"]["image"]) == ["p1.tif", "p2.tif", "p3.tif", "p4.tif"]
    assert list(res["keys"]) == list(res["summary_df"]["image"])
    for name in batch_measure.COMBINED_FILES:
        assert _read(many, name) == _read(one, name)
    assert batch_measure.run_status(many) is True


def test_a_cancel_stops_submitting_and_marks_the_run_incomplete(tmp_path, monkeypatch):
    folder, out = _four(tmp_path), str(tmp_path / "o")
    log = _fake_pool(monkeypatch)
    said = []
    res = batch_measure.batch_measure(folder, out_dir=out, workers=2, progress=said.append,
                                      should_cancel=lambda: len(said) >= 1)
    # two were being measured when the cancel came: both are kept, nothing more is started
    assert log == [("submit", "p1"), ("submit", "p2"), ("shutdown", True)]
    assert res["cancelled"] is True and list(res["summary_df"]["image"]) == ["p1.tif", "p2.tif"]
    assert batch_measure.run_status(out) is False
    assert not os.path.exists(os.path.join(out, "per_plate.csv"))


def test_a_killed_pool_run_shuts_the_pool_and_leaves_nothing_complete(tmp_path, monkeypatch):
    folder, out = _four(tmp_path), str(tmp_path / "o")
    log = _fake_pool(monkeypatch)

    def killed(line):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        batch_measure.batch_measure(folder, out_dir=out, workers=2, progress=killed)
    assert log[-1] == ("shutdown", True)
    assert batch_measure.run_status(out) is False
    assert not os.path.exists(os.path.join(out, "per_plate.csv"))


@pytest.mark.parametrize("how", ["does not start", "breaks"])
def test_without_a_working_pool_the_plates_are_measured_one_at_a_time(tmp_path, monkeypatch,
                                                                       capsys, how):
    from concurrent.futures import Future
    from concurrent.futures.process import BrokenProcessPool

    class Broken:
        def submit(self, fn, job):
            f = Future()
            f.set_exception(BrokenProcessPool("a worker died"))
            return f

        def shutdown(self, wait=True):
            pass

    def new_pool(n):
        if how == "breaks":
            return Broken()
        raise OSError("no more processes")
    monkeypatch.setattr(batch_measure, "_new_pool", new_pool)
    said = []
    res = batch_measure.batch_measure(_four(tmp_path), out_dir=str(tmp_path / "o"), workers=3,
                                      progress=said.append)
    assert res["errors"] == [] and len(res["summary_df"]) == 4
    assert [s.split()[0] for s in said] == ["1/4", "2/4", "3/4", "4/4"]
    assert "could not measure plates in parallel" in capsys.readouterr().out


def test_the_number_of_processes(monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 11)
    n = batch_measure.pool_workers
    assert [n(None, 17, "current"), n(None, 2, "current"), n(None, 0, "current"),
            n(8, 17, "published"), n(1, 17, "current"), n(None, 17, "precise")] == [4, 1, 1, 8, 1, 1]
    # two plates gain nothing from a pool and it costs memory: one starts from three images,
    # unless the caller asks for workers
    assert [n(None, 3, "current"), n(2, 2, "current")] == [3, 2]
    monkeypatch.setattr(os, "cpu_count", lambda: 2)
    assert n(None, 17, "current") == 1
    monkeypatch.setattr(os, "cpu_count", lambda: 11)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert n(4, 17, "current") == 1                       # a new process would reopen the app


def test_spawned_workers_write_the_same_files_and_error_rows(tmp_path):
    """The real pool: a broken file, a blank plate and two plates."""
    folder = _folder(tmp_path, a__tif=SMALL, d__tif=LARGE, c__png=_blank(tmp_path))
    open(os.path.join(folder, "b.png"), "w").write("x")
    one, many = str(tmp_path / "one"), str(tmp_path / "many")
    r1 = batch_measure.batch_measure(folder, out_dir=one, workers=1, scale="auto", crops=True,
                                     key_on_figure=True)
    said = []
    r2 = batch_measure.batch_measure(folder, out_dir=many, workers=3, scale="auto", crops=True,
                                     key_on_figure=True, progress=said.append)
    assert sorted(s.split()[0] for s in said) == ["1/4", "2/4", "3/4", "4/4"]
    assert r2["errors"] == r1["errors"] and [e["image"] for e in r2["errors"]] == ["b.png"]
    assert r2["keys"] == r1["keys"] and sorted(r2["keys"]) == ["a.tif", "d.tif"]

    def files(d):
        return sorted(os.path.relpath(os.path.join(r, f), d) for r, _s, fs in os.walk(d)
                      for f in fs if f != "run_metadata.json")
    assert files(many) == files(one)
    for name in files(one):
        assert _read(many, name) == _read(one, name), name


def test_an_unguarded_script_still_gets_one_correct_run(tmp_path):
    """spawn re-imports the main script: without a __main__ guard the workers must not run the
    batch again; the parent finishes it one plate at a time."""
    import json
    import subprocess
    folder, out = _folder(tmp_path, a__tif=SMALL, b__tif=SMALL), str(tmp_path / "o")
    script = tmp_path / "unguarded.py"
    script.write_text("import sys\nsys.path.insert(0, %r)\nfrom app import batch_measure\n"
                      "res = batch_measure.batch_measure(%r, out_dir=%r, workers=2)\n"
                      "print('plates', len(res['summary_df']), len(res['errors']))\n"
                      % (ROOT, folder, out))
    p = subprocess.run([sys.executable, "-B", str(script)], capture_output=True, text=True,
                       timeout=600, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr
    assert p.stdout.count("plates 2 0") == 1
    assert "could not measure plates in parallel" in p.stdout
    with open(os.path.join(out, "run_metadata.json")) as fh:
        meta = json.load(fh)
    assert meta["complete"] is True and not meta["previous_runs"]        # one run only


# =========================================================================== item 3: stale files
def test_a_failed_plate_leaves_no_file_that_looks_current(tmp_path):
    import summarize_plates
    folder, out = _folder(tmp_path, a__tif=SMALL, b__tif=SMALL), str(tmp_path / "o")
    batch_measure.batch_measure(folder, out_dir=out, crops=True, workers=1)
    good = sorted(os.listdir(os.path.join(out, "a")))
    assert "data-green-a.csv" in good and "out_a.tif" in good and "a_plate.tif" in good
    open(os.path.join(out, "a", "my notes.txt"), "w").write("mine")
    with open(os.path.join(folder, "a.tif"), "w") as fh:
        fh.write("x")
    res = batch_measure.batch_measure(folder, out_dir=out, crops=True, workers=1)
    assert [e["image"] for e in res["errors"]] == ["a.tif"]
    # every file Batch named is set aside; a file it did not write is left alone
    assert sorted(os.listdir(os.path.join(out, "a"))) == sorted(
        ["stale_" + n for n in good] + ["my notes.txt"])
    assert [plate for plate, _csv in summarize_plates._find_csvs(out, recursive=True)] == ["b"]
    shutil.copy(SMALL, os.path.join(folder, "a.tif"))        # repaired: nothing stale stays
    batch_measure.batch_measure(folder, out_dir=out, crops=True, workers=1)
    assert sorted(os.listdir(os.path.join(out, "a"))) == sorted(good + ["my notes.txt"])


def test_a_plate_that_now_has_no_plaques_keeps_no_earlier_legend_key(tmp_path):
    folder, out = _folder(tmp_path, a__png=SMALL), str(tmp_path / "o")
    batch_measure.batch_measure(folder, out_dir=out)
    assert os.path.isfile(os.path.join(out, "a", "out_a_legend_key.png"))
    shutil.copy(_blank(tmp_path), os.path.join(folder, "a.png"))
    res = batch_measure.batch_measure(folder, out_dir=out)
    assert res["errors"] == [] and res["keys"] == {}
    assert sorted(os.listdir(os.path.join(out, "a"))) == [
        "data-green-a.csv", "out_a.png",
        "stale_out_a_legend_key.png", "stale_out_a_legend_text.txt"]
