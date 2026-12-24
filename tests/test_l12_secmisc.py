"""L12 security + command-line odds and ends (lane secmisc)."""
import hashlib
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(args, cwd=ROOT, timeout=120, env=None):
    e = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1")
    e.update(env or {})
    return subprocess.run([sys.executable] + args, cwd=str(cwd), env=e, timeout=timeout,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


# --------------------------------------------------------- SEC-S2 / SCI-Z2 compile_excel
def test_compiled_workbook_keeps_names_as_text_and_counts_sized_plates(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    root = tmp_path / "root"
    for sample, photo, rows in (("=1+1", "p1", "1,-1.5,1.5\n"), ("=1+1", "p2", "1,-2.0,\n"),
                                ("@SUM(1)", "p3", "1,-3.0,2.0\n")):
        d = root / sample / photo
        d.mkdir(parents=True)
        (d / (photo + "_normal.csv")).write_text("INDEX_COL,+OFFSET,DIAMETER_MM\n" + rows)
    r = _run([os.path.join(ROOT, "compile_excel.py"), "--root", str(root), "--out", "x.xlsx"])
    assert r.returncode == 0, r.stderr
    wb = openpyxl.load_workbook(str(root / "x.xlsx"))
    for ws in wb.worksheets:
        cells = [c for row in ws.iter_rows() for c in row]
        assert not [c.value for c in cells if c.data_type == "f"], ws.title
        names = [c for c in cells if c.value in ("=1+1", "@SUM(1)")]
        assert {c.value for c in names} == {"=1+1", "@SUM(1)"}, ws.title
        assert all(c.data_type == "s" and c.quotePrefix for c in names)
    ws = wb["Normal - all plaques"]
    head = [c.value for c in ws[1]]
    col = head.index("+OFFSET")
    assert ws[1][col].data_type == "s" and ws[1][col].quotePrefix
    assert sorted(row[col].value for row in ws.iter_rows(min_row=2)) == [-3.0, -2.0, -1.5]

    ws = wb["Stats (per sample)"]
    head = [c.value for c in ws[1]]
    assert head[:3] == ["SAMPLE", "N_PLATES", "N_PLATES_SIZED_normal"]
    got = {r[0].value: (r[1].value, r[2].value,
                        r[head.index("normal_diam_mm_mean_of_plate_medians")].value)
           for r in ws.iter_rows(min_row=2)}
    assert got == {"=1+1": (2, 1, 1.5), "@SUM(1)": (1, 1, 2.0)}


# --------------------------------------------------------- SEC-S6 weights integrity
def _sha(p):
    return hashlib.sha256(open(str(p), "rb").read()).hexdigest()


def test_manifest_matches_the_shipped_weights():
    from precise import weights_check as wc
    assert set(wc.MANIFEST) == {"_plaqseg/models/small.pt", "_plaqseg/models/nano.pt",
                                "_research/clf/plaque_clf.pt"}
    for rel, want in wc.MANIFEST.items():
        path = os.path.join(ROOT, rel)
        with open(path, "rb") as fh:
            if fh.read(40).startswith(b"version https://git-lfs"):
                pytest.skip("LFS pointer files in this checkout")
        assert _sha(path) == want, rel
        assert wc.verify(path) is True


def test_bundled_file_that_differs_is_refused_custom_one_is_noted(tmp_path, monkeypatch, capsys):
    from precise import weights_check as wc
    shipped = tmp_path / "_plaqseg" / "models" / "small.pt"
    shipped.parent.mkdir(parents=True)
    shipped.write_bytes(b"genuine")
    monkeypatch.setattr(wc, "ROOT", str(tmp_path))
    monkeypatch.setattr(wc, "MANIFEST", {"_plaqseg/models/small.pt": _sha(shipped)})
    monkeypatch.setattr(wc, "_NOTICED", set())
    assert wc.verify(str(shipped)) is True
    assert capsys.readouterr().out == ""

    shipped.write_bytes(b"replaced")
    with pytest.raises(wc.WeightsError) as e:
        wc.verify(str(tmp_path / "_plaqseg" / "." / "models" / "small.pt"))   # spelled differently
    assert str(e.value).startswith("Not loading _plaqseg/models/small.pt: it is not the file")

    shipped.unlink()
    with pytest.raises(wc.WeightsError, match="missing or unreadable"):
        wc.verify(str(shipped))

    mine = tmp_path / "mine.pt"
    mine.write_bytes(b"my model")
    assert wc.verify(str(mine)) is False and wc.verify(str(mine)) is False
    assert capsys.readouterr().out == "Model weights mine.pt: custom weights, not verified.\n"


@pytest.mark.parametrize("entry", ["run_inprocess", "warmup", "cli"])
def test_refusal_happens_before_any_loader_runs(entry, tmp_path, monkeypatch):
    """torch / ultralytics are replaced by stubs that record being asked to load: real
    loading is not exercised here."""
    import types
    loaded = []
    fake_u = types.ModuleType("ultralytics")
    fake_u.YOLO = lambda *a, **k: loaded.append("YOLO")
    fake_t = types.ModuleType("torch")
    fake_t.load = lambda *a, **k: loaded.append("torch.load")
    monkeypatch.setitem(sys.modules, "ultralytics", fake_u)
    monkeypatch.setitem(sys.modules, "torch", fake_t)
    from precise import pipeline, weights_check as wc
    monkeypatch.setattr(wc, "MANIFEST", {k: "0" * 64 for k in wc.MANIFEST})
    monkeypatch.setattr(pipeline, "_YOLO_CACHE", {})
    monkeypatch.delenv("PLAQSEG_WEIGHTS", raising=False)
    img = os.path.join(ROOT, "app", "resources", "sample.tif")
    if entry == "run_inprocess":
        with pytest.raises(wc.WeightsError):
            pipeline.run_inprocess(img, out_dir=str(tmp_path / "o"))
        assert not (tmp_path / "o").exists()
    elif entry == "warmup":                       # engine_api.warmup calls _load_yolo directly
        with pytest.raises(wc.WeightsError):
            pipeline._load_yolo(pipeline.DEFAULT_WEIGHTS)
    else:
        import importlib
        import _plaqseg
        monkeypatch.delattr(_plaqseg, "run_plaqseg", raising=False)
        monkeypatch.setitem(sys.modules, "_plaqseg.run_plaqseg", None)   # restored afterwards
        del sys.modules["_plaqseg.run_plaqseg"]
        run_plaqseg = importlib.import_module("_plaqseg.run_plaqseg")    # binds the stub YOLO
        monkeypatch.setattr(run_plaqseg, "YOLO", fake_u.YOLO)
        monkeypatch.setattr(sys, "argv", ["run_plaqseg.py", pipeline.DEFAULT_WEIGHTS, img,
                                          str(tmp_path / "o"), "t"])
        with pytest.raises(SystemExit) as e:
            run_plaqseg.main()
        assert str(e.value).startswith("Not loading _plaqseg/models/small.pt")
    assert loaded == []


def test_cached_classifier_is_still_checked(tmp_path, monkeypatch):
    """The app's warm-up fills combine's classifier cache without coming through the pipeline."""
    from precise import pipeline, weights_check as wc
    bad = dict(wc.MANIFEST, **{"_research/clf/plaque_clf.pt": "0" * 64})
    monkeypatch.setattr(wc, "MANIFEST", bad)
    monkeypatch.setattr(wc, "_VERIFIED", set())
    monkeypatch.setattr(pipeline.combine, "_CLF_CACHE", ("infer", "model", "meta"))
    monkeypatch.setattr(pipeline, "_YOLO_CACHE", {})
    monkeypatch.delenv("PLAQSEG_WEIGHTS", raising=False)
    with pytest.raises(wc.WeightsError, match="_research/clf/plaque_clf.pt"):
        pipeline.run_inprocess(os.path.join(ROOT, "app", "resources", "sample.tif"),
                               out_dir=str(tmp_path / "o"))
    assert not (tmp_path / "o").exists()


# --------------------------------------------------------- SEC-S7 no local paths in records
@pytest.mark.parametrize("rel,key,name", [
    ("validation/figures/run_config_area.json", "data", "paired_toolkit_vs_fiji.csv"),
    ("validation/figures/run_config_diameter.json", "data", "paired_toolkit_vs_fiji.csv"),
    ("validation/ground_truth/labels_IMG_3907.json", "image_path", "IMG_3907.jpeg"),
    ("validation/ground_truth/labels_IMG_3912.json", "image_path", "IMG_3912.jpeg")])
def test_committed_records_name_the_file_only(rel, key, name):
    import json
    with open(os.path.join(ROOT, rel)) as fh:
        text = fh.read()
    d = json.loads(text)
    assert (d[key] if key in d else d["meta"][key]) == name
    assert "Users" not in text


# --------------------------------------------------------- SEC-S3 / S13 Windows launchers
# Static text checks only: .bat files cannot be run here.
def _bats():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not d.startswith((".", "_research"))]
        for f in files:
            if f.lower().endswith(".bat"):
                p = os.path.join(base, f)
                with open(p, encoding="utf-8", errors="replace") as fh:
                    yield os.path.relpath(p, ROOT), fh.read().splitlines()


def test_launchers_quote_the_paths_they_echo_and_keep_delayed_expansion_off():
    import re
    path_var = re.compile(r"%~[a-z]*[0-9]|%(SCRIPT_DIR|FOLDER|OUT|PYEXE|RSCRIPT|FIJI|ROOT|APP|"
                          r"DEST)%", re.I)
    seen = 0
    for rel, lines in _bats():
        for line in lines:
            assert "enabledelayedexpansion" not in line.lower(), rel
            if re.match(r"\s*echo\b", line, re.I):
                outside = "".join(line.split('"')[::2])
                assert not path_var.search(outside), "%s: %s" % (rel, line)
                seen += bool(path_var.search(line))
    assert seen >= 20


@pytest.mark.parametrize("rel,port", [("plaque_stats/Run Analysis App.bat", 8000),
                                      ("plaque_stats/agreement/Run Agreement App (browser).bat", 8010)])
def test_web_launchers_free_only_their_own_port(rel, port):
    # SEC-S13 is NOT closed for these two: a rewrite that checked the process's command line could
    # not be run or syntax-checked without Windows, so the original line is kept. What it does
    # is pinned here: it stops the LISTENER on this app's own loopback port and nothing else.
    lines = dict(_bats())[os.path.normpath(rel)]
    (kill,) = [x for x in lines if "taskkill" in x.lower()]
    assert 'findstr "127.0.0.1:%d"' % port in kill and "findstr LISTENING" in kill
    assert "/IM" not in kill.upper()                 # by process id of that listener, never by name
    assert not any("Stop-Process" in x for x in lines)


# --------------------------------------------------------- SEC-S15 GitHub Actions
def test_workflows_are_read_only_and_pin_actions_to_commits():
    import glob
    import re
    files = glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))
    assert len(files) >= 2
    for p in files:
        with open(p) as fh:
            text = fh.read()
        assert "\npermissions:\n  contents: read\n\njobs:\n" in text, p
        uses = re.findall(r"uses:\s*(.+)", text)
        assert uses
        for u in uses:
            assert re.match(r"[\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$", u), u


# --------------------------------------------------------- ROB-F12 command lines
@pytest.mark.parametrize("args,code,out,err", [
    (["--help"], 0, "usage: plaque_app.py", ""),
    (["-h"], 0, "usage: plaque_app.py", ""),
    (["--version"], 0, "Plaque Toolkit ", ""),
    (["--bogus"], 2, "", "Unknown argument: --bogus"),
    (["no_such_file.jpg"], 2, "", "Unknown argument: no_such_file.jpg")])
def test_plaque_app_answers_without_opening_the_window(args, code, out, err):
    r = _run([os.path.join(ROOT, "plaque_app.py")] + args, timeout=60)
    assert r.returncode == code, r.stderr
    assert out in r.stdout and err in r.stderr


def test_plaque_app_still_launches_for_no_args_files_and_qt_options(monkeypatch):
    import types
    import plaque_app
    fake = types.ModuleType("app.ui")
    fake.launch = lambda: "launched"
    monkeypatch.setitem(sys.modules, "app.ui", fake)
    import app
    monkeypatch.setattr(app, "ui", fake, raising=False)
    for args in ([], [os.path.join(ROOT, "README.md")], ["-psn_0_123"], ["-style", "fusion"]):
        monkeypatch.setattr(sys, "argv", ["plaque_app.py"] + args)
        assert plaque_app.main() == "launched", args


@pytest.mark.parametrize("args", [[], ["--csv", "nope.csv"]])
def test_make_figure_without_a_csv_says_so_in_one_sentence(args, tmp_path):
    r = _run([os.path.join(ROOT, "make_figure.py")] + args, cwd=tmp_path)
    assert r.returncode == 1
    assert "Traceback" not in r.stderr
    (line,) = r.stderr.strip().splitlines()
    assert line.startswith("make_figure.py needs a CSV of plaque sizes and there is no file")


# --------------------------------------------------------- SEC-S9 photo web app temp files
def _webapp():
    pytest.importorskip("shiny")
    import importlib.util
    spec = importlib.util.spec_from_file_location("l12_webapp", os.path.join(ROOT, "webapp", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_web_app_deletes_the_photo_and_keeps_only_this_visitors_result(tmp_path, monkeypatch):
    """The Precise engine is replaced by a stub that writes an overlay (no torch here)."""
    web = _webapp()
    seen = []

    def fake_run(image_path, plate_mm, clf, out_dir):
        seen.append(image_path)
        assert open(image_path, "rb").read() == b"photo"
        overlay = os.path.join(out_dir, "o.jpg")
        open(overlay, "w").close()
        return {}, None, overlay

    monkeypatch.setattr(web, "_run_precise", fake_run)
    src = tmp_path / "0.jpg"
    src.write_bytes(b"photo")
    one, two = web._SessionFiles(), web._SessionFiles()
    first = web._measure_upload(one, str(src), "a.jpg", 90, True)[2]
    others = [web._measure_upload(two, str(src), "b.jpg", 90, True)[2] for _ in range(6)]
    assert os.path.exists(first)                                  # not purged by another visitor
    assert [os.path.exists(p) for p in others] == [False] * 5 + [True]
    assert not any(os.path.exists(os.path.dirname(p)) for p in seen)     # every photo copy gone
    one.purge()                                                   # what session end calls
    two.purge()
    assert os.listdir(web._TMP_ROOT) == []

    def boom(*a):
        raise RuntimeError("bad image")

    monkeypatch.setattr(web, "_run_precise", boom)
    with pytest.raises(RuntimeError):
        web._measure_upload(one, str(src), "a.jpg", 90, True)
    assert os.listdir(web._TMP_ROOT) == []
    text = open(os.path.join(ROOT, "webapp", "app.py"), encoding="utf-8").read()
    assert "session.on_ended(files.purge)" in text
    assert "only while this page is\n   open, and deleted when you close it" in text


# --------------------------------------------------------- SEC-S10 no network at load
@pytest.mark.parametrize("module", ["precise.pipeline", "plaque_app", "webapp"])
def test_ultralytics_is_told_to_stay_offline_before_it_is_imported(module):
    load = ("import runpy; runpy.run_path('webapp/app.py')" if module == "webapp"
            else "import " + module)
    if module == "webapp":
        pytest.importorskip("shiny")
    code = (load + "\nimport os, sys\nprint(os.environ['YOLO_OFFLINE'], "
                   "os.environ['YOLO_AUTOINSTALL'], 'ultralytics' in sys.modules)")
    env = {k: v for k, v in os.environ.items() if k not in ("YOLO_OFFLINE", "YOLO_AUTOINSTALL")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, timeout=120,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    assert r.stdout.strip() == "true false False", r.stderr
    text = open(os.path.join(ROOT, "_plaqseg", "run_plaqseg.py")).read()
    assert text.index('setdefault("YOLO_OFFLINE"') < text.index("from ultralytics import YOLO")
