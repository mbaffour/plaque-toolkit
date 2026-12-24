"""Improvement loop 2026-12, lane "study2": the desktop Analyze tab (app/study_tab.py), batch 2.

Real widgets of a real MainWindow, offscreen; only the modal dialogs are replaced.
"""
import functools
import io
import json
import os
import re
import sys
import threading
import time
import zipfile

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")
pytest.importorskip("scipy")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QThread, QTimer                                  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox        # noqa: E402

from app import ui as appui                # noqa: E402
from app import study_tab as ST            # noqa: E402

EXAMPLE = os.path.join(ROOT, "plaque_stats", "example_data_wide.csv")


@pytest.fixture(autouse=True)
def no_modals(monkeypatch):
    for name in ("question", "warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.No))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))


@pytest.fixture
def win(qtbot):
    w = appui.MainWindow()
    qtbot.addWidget(w)
    return w


@pytest.fixture
def st(win):
    tab = win.study_tab
    tab._load_frame(pd.read_csv(EXAMPLE))
    return tab


def save_as(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(path), "")))


class Ticks:
    """A UI-thread timer: it only fires while the UI thread is free."""

    def __init__(self, during=None):
        self.n, self.during = 0, during
        self.timer = QTimer()
        self.timer.setInterval(20)
        self.timer.timeout.connect(self.tick)

    def tick(self):
        self.n += 1
        if self.during and self.n == 3:
            self.during()


def slowed(monkeypatch, name, calls, ticks, needed=10):
    """The engine call waits until the UI timer has fired `needed` times. A blocked UI thread
    cannot fire it, so the wait then times out (no dependence on how loaded the machine is)."""
    ps = ST._engine()
    real = getattr(ps, name)

    def slow(*a, **k):
        calls.append(threading.current_thread() is threading.main_thread())
        deadline = time.monotonic() + 60
        while ticks.n < needed and time.monotonic() < deadline:
            time.sleep(0.01)
        calls.append(ticks.n >= needed)
        return real(*a, **k)
    monkeypatch.setattr(ps, name, functools.wraps(real)(slow))


# --------------------------------------------------------------------------- SP-1
def test_sp1_window_stays_responsive_and_a_second_run_is_refused(st, win, monkeypatch, tmp_path):
    calls, seen = [], []

    def during():
        seen.append((st.analyse_btn.isEnabled(), st.zip_btn.isEnabled(), st.savefig_btn.isEnabled(),
                     win.statusBar().currentMessage(), QThread.currentThread() is win.thread()))
        st.analyse_btn.click()                 # a disabled button
        st._analyse()                          # and the method itself, mid-run
    ticks = Ticks(during)
    slowed(monkeypatch, "run_stats", calls, ticks)
    ticks.timer.start()
    st.analyse_btn.click()
    ticks.timer.stop()
    assert calls == [False, True]              # one run, off the UI thread, the timer firing
    assert st._pool.stackSize() == appui.WORKER_STACK_BYTES
    assert seen == [(False, False, False, "Analyzing… please wait.", True)]
    assert st.analyse_btn.isEnabled() and st.zip_btn.isEnabled() and st.savefig_btn.isEnabled()
    assert st.err.text() == "" and st._chips["test"].text() == "one-way ANOVA"


def test_sp1_zip_is_written_off_the_ui_thread_without_pyplot(st, monkeypatch, tmp_path):
    import matplotlib.pyplot as plt
    st.analyse_btn.click()
    ps = ST._engine()
    figs = plt.get_fignums()
    calls, during_calls = [], []
    made = []                                   # the thread each engine figure is made on

    def used(*a, **k):
        raise AssertionError("pyplot used while writing the ZIP")
    for name in ("figure", "subplots"):
        monkeypatch.setattr(plt, name, used)
    new_figure = ps._new_figure
    monkeypatch.setattr(ps, "_new_figure", lambda *a, **k: (
        made.append(threading.current_thread() is threading.main_thread()), new_figure(*a, **k))[1])

    def during():
        during_calls.append((st.zip_btn.isEnabled(), st.analyse_btn.isEnabled()))
        st._export_zip()
        st._save_fig()
        st._analyse()
    save_as(monkeypatch, tmp_path / "all.zip")
    ticks = Ticks(during)
    slowed(monkeypatch, "run", calls, ticks)
    ticks.timer.start()
    st.zip_btn.click()
    ticks.timer.stop()
    assert calls == [False, True] and during_calls == [(False, False)]
    # the violin figure and the two table images, all made in the worker, none known to pyplot
    assert made == [False, False, False] and plt.get_fignums() == figs
    assert not hasattr(ps, "plt")
    assert st.zip_btn.isEnabled() and st.err.text() == ""
    names = zipfile.ZipFile(tmp_path / "all.zip").namelist()
    assert len(names) == 26 and "violin_diameter_mm_legend_key.svg" in names


def test_sp1_errors_arrive_as_the_same_plain_messages(st, monkeypatch, tmp_path):
    ps = ST._engine()
    st.analyse_btn.click()
    before = st.report.toPlainText()
    monkeypatch.setattr(ps, "run", lambda args, **kw: (_ for _ in ()).throw(SystemExit("[error] no room")))
    save_as(monkeypatch, tmp_path / "x.zip")
    st.zip_btn.click()
    assert st.err.text() == "Export failed: no room"
    monkeypatch.setattr(ps, "run_stats", lambda *a, **k: (_ for _ in ()).throw(
        ps.StatsError("[error] choose --equal-var no")))
    st.analyse_btn.click()
    assert st.err.text().startswith("Analysis failed: choose Variances: Unequal (Welch) The previous")
    assert st.report.toPlainText() == before and st.zip_btn.isEnabled() and st.isEnabled()


def _member(path, name):
    """A ZIP member with what differs between ANY two exports taken out: dates, random SVG ids,
    the ZIP's own file name."""
    data = zipfile.ZipFile(path).read(name)
    if not name.endswith((".svg", ".pdf", ".json", ".md")):
        return data
    text = data.decode("latin1")
    text = re.sub(r"<dc:date>.*?</dc:date>|/CreationDate \([^)]*\)|"
                  r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?(\.\d+)?", "DATE", text)
    text = re.sub(r'(id="|url\(#|href="#)([mph])[0-9a-f]{10}', r"\1ID", text)
    text = re.sub(r"(C[0-9a-f]+_[0-9a-f]+_)[0-9a-f]{10}", r"\1ID", text)
    return text.replace(os.path.basename(str(path)), "X.zip").encode("latin1")


def test_sp1_the_worker_path_gives_the_same_bytes_as_running_inline(qtbot, monkeypatch, tmp_path):
    def export(name):
        w = appui.MainWindow()
        qtbot.addWidget(w)
        tab = w.study_tab
        tab._load_frame(pd.read_csv(EXAMPLE))
        tab.analyse_btn.click()
        save_as(monkeypatch, tmp_path / name)
        tab.zip_btn.click()
        assert tab.err.text() == ""
        tables = [getattr(tab, t).model()._df.to_csv() for t in ("tbl_group", "tbl_rep", "tbl_cmp")]
        return [tab.report.toPlainText(), tab.fig_caption.text(), tab.key_text.text()] + tables
    with monkeypatch.context() as inline:
        inline.setattr(ST.study_jobs, "run_in_worker", lambda pool, fn: fn())
        screen_a = export("a.zip")
    screen_b = export("b.zip")
    assert screen_a == screen_b
    a, b = tmp_path / "a.zip", tmp_path / "b.zip"
    names = sorted(zipfile.ZipFile(a).namelist())
    assert names == sorted(zipfile.ZipFile(b).namelist()) and len(names) == 26
    for n in names:
        assert _member(a, n) == _member(b, n), n


# --------------------------------------------------------------------------- SP-10
def _grouped_frame():
    rng = np.random.default_rng(3)
    rows = []
    for g, m in (("P1", 1.0), ("P2", 1.5)):
        for sub, k in (("hostA", 0.0), ("hostB", 0.4)):
            for rep in ("1", "2", "3"):
                rows += [(g, sub, rep, round(float(v), 3)) for v in rng.normal(m + k, 0.1, 12)]
    return pd.DataFrame(rows, columns=["group", "subgroup", "replicate", "diameter_mm"])


@pytest.mark.parametrize("grouped", [False, True])
def test_sp10_the_zip_draws_the_figure_once_and_reuses_the_screen_statistics(
        win, monkeypatch, tmp_path, grouped):
    ps = ST._engine()
    tab = win.study_tab
    tab._load_frame(_grouped_frame() if grouped else pd.read_csv(EXAMPLE))
    count = {}

    def counted(module, name):
        real = getattr(module, name)

        def fn(*a, **k):
            count[name] = count.get(name, 0) + 1
            return real(*a, **k)
        # keep the signature the tab reads when it remembers the call
        monkeypatch.setattr(module, name, functools.wraps(real)(fn))
    stats = "grouped_stats" if grouped else "run_stats"
    plot = "plot_grouped" if grouped else "plot_violin"
    counted(ps, stats)
    counted(ps, plot)
    tab.analyse_btn.click()
    count.clear()
    save_as(monkeypatch, tmp_path / "a.zip")
    tab.zip_btn.click()
    assert tab.err.text() == ""
    assert count == {plot: 1}
    stem = "grouped_diameter_mm" if grouped else "violin_diameter_mm"
    cached = zipfile.ZipFile(tmp_path / "a.zip")
    # the same tables as when the engine computes them again
    tab._last[1]["computed"]._call[1]["parametric"] = "not this"
    save_as(monkeypatch, tmp_path / "b.zip")
    tab.zip_btn.click()
    assert count == {plot: 2, stats: 1}
    fresh = zipfile.ZipFile(tmp_path / "b.zip")
    assert sorted(cached.namelist()) == sorted(fresh.namelist())
    assert stem + ".svg" in cached.namelist()
    csvs = [n for n in cached.namelist() if n.endswith(".csv")]
    assert len(csvs) >= 4
    for n in csvs:
        assert cached.read(n) == fresh.read(n), n


# --------------------------------------------------------------------------- UXA-2
def _svg_text_pt(path):
    svg = open(path, encoding="utf-8").read()
    sizes = [float(x) for x in re.findall(r'font(?:-size)?:[^;"]*?([\d.]+)px', svg)]
    assert len(sizes) == svg.count("<text") > 3            # every text element was read
    width_pt = float(re.search(r'<svg[^>]*?width="([\d.]+)pt"', svg).group(1))
    return min(sizes), width_pt / 72 * 25.4


# L12 analyze3: the engine's presets (83 x 80 mm and 174 x 115 mm, saved with its margin); the
# point size is no longer changed by a preset
@pytest.mark.parametrize("preset,mm,height,point", [("single", 85, 80 / 25.4, 16.0),
                                                    ("double", 174, 115 / 25.4, 16.0)])
def test_uxa2_a_size_preset_exports_at_the_column_width_with_readable_text(
        st, monkeypatch, tmp_path, preset, mm, height, point):
    st.analyse_btn.click()
    redraws = []
    real = st._redraw
    monkeypatch.setattr(st, "_redraw", lambda: (redraws.append(1), real()))
    st.size_sel.setCurrentIndex(st.size_sel.findData(preset))
    assert len(redraws) == 1
    assert st.width_in.value() == pytest.approx(ST._engine().SIZE_PRESETS[preset]["width"], abs=0.01)
    assert st.height_in.value() == pytest.approx(height, abs=0.05) and st.point_size.value() == point
    save_as(monkeypatch, tmp_path / "f.svg")
    st.savefig_btn.click()
    smallest, width_mm = _svg_text_pt(tmp_path / "f.svg")
    assert 0.94 * mm < width_mm <= mm + 0.2 and smallest >= 6.0
    save_as(monkeypatch, tmp_path / "k.svg")
    st._save_key()
    assert _svg_text_pt(tmp_path / "k.svg")[0] >= 6.0
    assert "DejaVu Sans" in (tmp_path / "k.svg").read_text()      # the figure's font


def test_uxa2_custom_is_the_default_and_a_typed_size_returns_to_it(st):
    assert [st.size_sel.itemText(i) for i in range(st.size_sel.count())] == [
        "Custom", "Single column (85 mm)", "Double column (174 mm)"]
    assert st.size_sel.currentData() is None
    assert (st.width_in.value(), st.height_in.value(), st.point_size.value()) == (8.0, 5.2, 16.0)
    st.size_sel.setCurrentIndex(1)
    st.width_in.setValue(5.0)
    assert st.size_sel.currentData() is None and st.width_in.value() == 5.0
    assert st.height_in.value() == pytest.approx(80 / 25.4, abs=0.05)


# --------------------------------------------------------------------------- UXA-16
def test_uxa16_auto_is_the_default_and_changes_nothing(st):
    assert [st.unit_sel.itemText(i) for i in range(st.unit_sel.count())] == ["Auto", "Per plate",
                                                                             "Per plaque"]
    assert st.unit_sel.currentData() == "auto"
    st.analyse_btn.click()
    auto = (st.report.toPlainText(), st._chips["p"].text(), st._chips["unit"].text())
    assert auto[2] == "plate"
    st.unit_sel.setCurrentIndex(st.unit_sel.findData("replicate"))
    assert (st.report.toPlainText(), st._chips["p"].text(), st._chips["unit"].text()) == auto


def test_uxa16_per_plaque_reaches_the_test_the_report_and_the_zip(st, monkeypatch, tmp_path):
    ps = ST._engine()
    st.analyse_btn.click()
    st.unit_sel.setCurrentIndex(st.unit_sel.findData("plaque"))
    df = st._last[1]["df"]
    omni = ps.run_stats(df, st._last[1]["order"], "plaque", "auto")[0]
    assert st._chips["unit"].text() == "plaque"
    assert st._last[1]["omni"]["p"] == omni["p"] and st._chips["p"].text() == ps.fmt_p(omni["p"])
    for text in (st.report.toPlainText(), st.warn_lbl.text(), st.key_text.text()):
        assert "--unit" not in text
    assert "because Statistical unit: per plaque was chosen" in st.warn_lbl.text()
    assert "(Statistical unit: per plaque)" in st.fig_caption.text()
    save_as(monkeypatch, tmp_path / "p.zip")
    st.zip_btn.click()
    z = zipfile.ZipFile(tmp_path / "p.zip")
    cfg = json.loads(z.read("run_config_diameter_mm.json"))
    assert cfg["unit"] == "plaque"
    tests = pd.read_csv(io.BytesIO(z.read("omnibus_test_diameter_mm.csv")))
    assert tests["unit"][0] == "plaque" and tests["p"][0] == pytest.approx(omni["p"])
    assert "--unit" not in z.read("report_diameter_mm.md").decode()


def test_uxa16_grouped_takes_the_unit_and_a_refusal_puts_the_control_back(win, monkeypatch):
    ps = ST._engine()
    tab = win.study_tab
    tab._load_frame(_grouped_frame())
    tab.analyse_btn.click()
    assert tab._chips["unit"].text() == "plate"
    tab.unit_sel.setCurrentIndex(tab.unit_sel.findData("plaque"))
    assert tab._chips["unit"].text() == "plaque" and tab._last[1]["unit"] == "plaque"
    monkeypatch.setattr(ps, "grouped_stats", lambda *a, **k: (_ for _ in ()).throw(
        ps.StatsError("[error] --unit replicate needs plates")))
    tab.unit_sel.setCurrentIndex(tab.unit_sel.findData("replicate"))
    assert tab.err.text().startswith("Analysis failed: Statistical unit: per plate needs plates")
    assert tab.unit_sel.currentData() == "plaque"


def test_uxa16_per_plaque_tests_a_file_without_a_plate_column(st):
    rng = np.random.default_rng(5)
    st._load_frame(pd.DataFrame({"group": ["A"] * 20 + ["B"] * 20,
                                 "diameter_mm": np.r_[rng.normal(1, 0.1, 20), rng.normal(2, 0.1, 20)]}))
    st.analyse_btn.click()
    assert "set Statistical unit to Per plaque" in st.warn_lbl.text()
    assert st._chips["test"].text() == "none (1 plate per sample)"
    st.unit_sel.setCurrentIndex(st.unit_sel.findData("plaque"))
    assert st.err.text() == "" and st._chips["unit"].text() == "plaque"
    assert st._chips["p"].text() == "< 0.001"
