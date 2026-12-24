"""Regressions for what the December 2026 verification wave found (keys V-<lane>-n are those of
_research/loop-2026-12/reports/verify-*.md)."""
import os
import subprocess
import sys

import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADER = "INDEX_COL,AREA_PXL,DIAMETER_PXL,AREA_MM2,DIAMETER_MM,MEAN_GRAY,TURBIDITY_REL,SOURCE,QC_FLAG,QC_REASON\n"


def test_v_cli_1_a_plate_with_no_plaques_is_a_row_not_a_crash(tmp_path):
    """V-cli-1 (since November): a per-plaque table that has the QC_FLAG column and no rows (what
    Batch and --multiscale write for a plate with zero plaques) crashed summarize_plates.py with
    "'numpy.float64' object has no attribute 'dropna'" and no summary.csv was written."""
    out = tmp_path / "out"
    out.mkdir()
    (out / "data-green-Blank.csv").write_text(HEADER, encoding="utf-8")
    (out / "data-green-P1.csv").write_text(HEADER + "1,100,11.3,1.0,1.13,90,0.9,auto,OK,\n"
                                           "2,400,22.6,4.0,2.26,90,0.9,auto,CORE?,\n", encoding="utf-8")
    run = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "summarize_plates.py"), "-o", str(out)],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    table = pd.read_csv(out / "summary.csv").set_index("PLATE")
    assert (table.loc["Blank", "N_PLAQUES"], table.loc["Blank", "N_SIZED"]) == (0, 0)
    assert pd.isna(table.loc["Blank", "DIAM_MM_MEAN"])
    # the other plate is summarised as before: two plaques, one of them sized
    assert (table.loc["P1", "N_PLAQUES"], table.loc["P1", "N_SIZED"], table.loc["P1", "DIAM_MM_MEAN"]) == (2, 1, 1.13)


def test_crash_the_collector_runs_on_the_gui_thread_only(qtbot):
    """verify-crash: cyclic garbage that holds Qt objects must be freed on the GUI thread; the
    app switches the automatic collector off and collects from a GUI timer."""
    import gc
    import threading
    from PySide6.QtWidgets import QApplication
    from app import main_gc
    main_gc._timer = None
    try:
        main_gc.install(QApplication.instance(), ms=20)
        assert not gc.isenabled() and main_gc._timer.isActive()
        main_gc.install(QApplication.instance(), ms=5)          # a second call changes nothing
        assert main_gc._timer.interval() == 20

        seen = []

        class Tracked:
            def __del__(self):
                seen.append(threading.current_thread() is threading.main_thread())

        def make_garbage():                                     # cycles, made on a worker thread
            for _ in range(2000):
                a, b = Tracked(), Tracked()
                a.other, b.other = b, a
        ticks = []
        main_gc._timer.timeout.connect(lambda: ticks.append(gc.get_count()))
        before = gc.get_count()
        t = threading.Thread(target=make_garbage)
        t.start(); t.join()
        after = gc.get_count()
        assert seen == []                                       # nothing collected on the worker
        # (on CI with Python 3.12 none was collected: the counter the timer followed had dropped;
        # see the next test. The message below is what found it.)
        try:
            qtbot.waitUntil(lambda: len(seen) == 4000, timeout=20000)
        except Exception:
            alive = [o for o in gc.get_objects() if type(o) is Tracked]
            per_gen = [sum(type(o) is Tracked for o in gc.get_objects(generation=g)) for g in (0, 1, 2)]
            held_by = sorted({type(r).__name__ for o in alive[:3] for r in gc.get_referrers(o)
                              if r is not alive})[:12]
            raise AssertionError(
                "collected %d of 4000; counts before the thread %r, after it %r, now %r; thresholds %r; "
                "enabled %r; timer active %r, ticks %d (first counts %r); thread alive %r; Tracked "
                "objects alive %d (per generation %r, frozen %d), held by %r; step() now gives %r, then "
                "collected %d" % (
                    len(seen), before, after, gc.get_count(), gc.get_threshold(), gc.isenabled(),
                    main_gc._timer.isActive(), len(ticks), ticks[:3], t.is_alive(), len(alive), per_gen,
                    gc.get_freeze_count(), held_by, main_gc.step(), len(seen)))
        assert all(seen)                                        # every one freed on the GUI thread
    finally:
        if main_gc._timer is not None:
            main_gc._timer.stop()
        main_gc._timer = None


def test_crash_the_collector_finds_garbage_the_counter_no_longer_shows(qtbot):
    """CI, Python 3.12, 24 December 2026: 4000 cyclic objects made on a worker were never
    collected, because Python's young-object counter drops when older objects are freed by
    reference count (there: deferred deletions of earlier tests) and read 3 with all the garbage
    alive. The timer now also sweeps the youngest generation every few ticks."""
    import gc
    import threading
    from PySide6.QtWidgets import QApplication
    from app import main_gc
    main_gc._timer = None
    try:
        main_gc.install(QApplication.instance(), ms=10)
        seen = []

        class Tracked:
            def __del__(self):
                seen.append(threading.current_thread() is threading.main_thread())

        def make_garbage():
            for _ in range(500):
                a, b = Tracked(), Tracked()
                a.other, b.other = b, a
        old = [[] for _ in range(20000)]               # older objects, counted out by a collection
        gc.collect()
        t = threading.Thread(target=make_garbage)
        t.start(); t.join()
        del old                                         # freed by reference count: the counter drops
        assert gc.get_count()[0] <= gc.get_threshold()[0] and seen == []   # the thresholds see nothing
        qtbot.waitUntil(lambda: len(seen) == 1000, timeout=10000)
        assert all(seen)                                # and still on the GUI thread
    finally:
        if main_gc._timer is not None:
            main_gc._timer.stop()
        main_gc._timer = None


def test_crash_launch_installs_the_gui_thread_collector():
    src = open(os.path.join(ROOT, "app", "ui.py"), encoding="utf-8").read()
    launch = src[src.index("\ndef launch("):]
    assert "main_gc.install(app)" in launch[:launch.index("MainWindow(")]


def test_leak_a_table_context_menu_is_released(qtbot, monkeypatch):
    """leak3: every right-click on a table left its menu alive as a child of the table."""
    import pandas as pd
    from PySide6.QtCore import QCoreApplication, QEvent, QPoint
    from PySide6.QtWidgets import QMenu
    import app.widgets as W
    from app.widgets import CopyableTableView, PandasTableModel

    class QuietMenu(QMenu):                 # the real exec() waits for a click
        def exec(self, *a, **k):
            return None
    monkeypatch.setattr(W, "QMenu", QuietMenu)
    view = CopyableTableView(); qtbot.addWidget(view)
    model = PandasTableModel(); model.set_dataframe(pd.DataFrame({"a": [1, 2], "b": [3, 4]}))
    view.setModel(model)
    for _ in range(5):
        view._context_menu(QPoint(2, 2))
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert view.findChildren(QMenu) == []


def test_v_security_7_the_agreement_reader_refuses_an_oversize_workbook(tmp_path, monkeypatch):
    """The agreement tools read .xlsx too; the statistics lane's size rule holds there as well."""
    import importlib.util
    import zipfile
    import pandas as pd
    spec = importlib.util.spec_from_file_location(
        "agreement_for_verify", os.path.join(ROOT, "plaque_stats", "agreement", "agreement.py"))
    ag = importlib.util.module_from_spec(spec); spec.loader.exec_module(ag)
    big = str(tmp_path / "big.xlsx")
    with zipfile.ZipFile(big, "w", zipfile.ZIP_DEFLATED) as z:
        with z.open("xl/worksheets/sheet1.xml", "w") as fh:
            for _ in range(201):
                fh.write(b"\0" * (1024 * 1024))
    assert os.path.getsize(big) < 1024 * 1024
    parsed = []
    monkeypatch.setattr(pd, "read_excel", lambda *a, **kw: parsed.append(a))
    with pytest.raises(ValueError) as e:
        ag.read_paired(big)
    assert str(e.value) == ("big.xlsx unpacks to 201 MB and workbooks are read up to 200 MB; save the "
                            "two columns as a CSV file and use that.")
    assert parsed == []
    monkeypatch.undo()
    pytest.importorskip("openpyxl")
    ok = str(tmp_path / "ok.xlsx")
    pd.DataFrame({"toolkit_mm": [1.0, 2.0, 3.0], "fiji_mm": [1.1, 2.1, 2.9]}).to_excel(ok, index=False)
    df, _note = ag.read_paired(ok)[:2]
    assert len(df) == 3


@pytest.mark.parametrize("n_samples,n_plates", [(4, 8), (3, 24), (11, 2), (1, 12), (6, 30), (13, 13), (2, 3)])
def test_v_analysis_5_python_key_keeps_every_section_under_its_heading(n_samples, n_plates, tmp_path):
    """verify-analysis V-analysis-5, Python side: 4 samples and 8 plates were drawn as "sample, 4
    samples, plate, p1" in one column and p2..p8 in a second column under no heading."""
    try:
        from plaque_stats import legend_key as lk
    except ImportError:
        import legend_key as lk
    entries = [lk.entry("s%d" % i, "#4C6E9C", kind="patch", section="sample") for i in range(n_samples)]
    entries += [lk.entry("p%d" % i, "#E0A458", section="plate") for i in range(n_plates)]
    key = lk.make_key(entries, fontsize=8)
    plain = lk.rows(key)[0]
    rws, _title, ncol = lk.arranged(key)
    # the same entries in the same order; only empty rows were added
    assert [r for r in rws if r["kind"] != "blank"] == plain
    if len(plain) <= lk.KEY_ROWS_PER_COLUMN:
        assert rws == plain and ncol == 1
        return
    assert len(rws) % ncol == 0
    height = len(rws) // ncol
    cols = [rws[i:i + height] for i in range(0, len(rws), height)]
    for c in cols:
        kinds = [r["kind"] for r in c]
        # a column starts with a heading or, for a section going on, an empty row under its line
        assert kinds[0] in ("header", "blank") or c is cols[0]
        for at, k in enumerate(kinds):
            if k == "header":                       # a heading never sits last in a column
                assert at + 1 < len(kinds) and kinds[at + 1] not in ("header", "blank"), c
    assert height <= lk.KEY_ROWS_PER_COLUMN + 1
    # an explicit column count is the caller's: plain rows
    assert lk.arranged(lk.make_key(entries, fontsize=8, ncol=2))[0] == plain
    # the drawn key holds exactly these rows in these columns (a matplotlib that dropped the
    # empty rows would shift every entry after them)
    legend = lk.key_figure(key).legends[0]
    assert [t.get_text() for t in legend.get_texts()] == [r["label"] for r in rws]
    assert legend._ncols == ncol
    lk.save_key(key, str(tmp_path / "k.png"), dpi=80)
    assert (tmp_path / "k.png").stat().st_size > 500


def test_v_analysis_2_analyze_reader_keeps_a_marked_and_a_bare_name_apart(tmp_path):
    """The Analyze tab's reader: a file written by the toolkit comes back exactly ('+a.tif is the
    plate +a.tif); a hand-made file with both '=a and =a keeps them as two samples."""
    from app import study_tab
    from label_store import csv_cell
    names = ["+a.tif", "'+a.tif", "''=a", "-5", "WT", "'WT"]
    p = tmp_path / "toolkit.csv"
    p.write_text("sample,diameter_mm\n" + "".join("%s,1.0\n" % csv_cell(n) for n in names), encoding="utf-8")
    assert list(study_tab._read_text_table(str(p))["sample"]) == names
    p = tmp_path / "by_hand.csv"
    p.write_text("sample,diameter_mm\n'=a,1.0\n=a,2.0\n'+b,3.0\n", encoding="utf-8")
    assert list(study_tab._read_text_table(str(p))["sample"]) == ["'=a", "=a", "+b"]
