"""Improvement loop 2026-12, lane "study2": the desktop Analyze tab (app/study_tab.py), batch 2.

Real widgets of a real MainWindow, offscreen; only the modal dialogs are replaced.
"""
import os
import sys
import threading
import time
import zipfile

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


def slowed(monkeypatch, name, calls, seconds=0.6):
    ps = ST._engine()
    real = getattr(ps, name)

    def slow(*a, **k):
        calls.append(threading.current_thread() is threading.main_thread())
        time.sleep(seconds)
        return real(*a, **k)
    monkeypatch.setattr(ps, name, slow)


# --------------------------------------------------------------------------- SP-1
def test_sp1_window_stays_responsive_and_a_second_run_is_refused(st, win, monkeypatch, tmp_path):
    calls, seen = [], []
    slowed(monkeypatch, "run_stats", calls)

    def during():
        seen.append((st.analyse_btn.isEnabled(), st.zip_btn.isEnabled(), st.savefig_btn.isEnabled(),
                     win.statusBar().currentMessage(), QThread.currentThread() is win.thread()))
        st.analyse_btn.click()                 # a disabled button
        st._analyse()                          # and the method itself, mid-run
    ticks = Ticks(during)
    ticks.timer.start()
    st.analyse_btn.click()
    ticks.timer.stop()
    assert ticks.n >= 10                       # about 30 ticks fit into the 0.6 s
    assert calls == [False]                    # one run, off the UI thread
    assert seen == [(False, False, False, "Analyzing… please wait.", True)]
    assert st.analyse_btn.isEnabled() and st.zip_btn.isEnabled() and st.savefig_btn.isEnabled()
    assert st.err.text() == "" and st._chips["test"].text() == "one-way ANOVA"


def test_sp1_zip_is_written_off_the_ui_thread_without_pyplot(st, monkeypatch, tmp_path):
    import matplotlib.pyplot as plt
    st.analyse_btn.click()
    ps = ST._engine()
    real_plt, figs = ps.plt, plt.get_fignums()
    calls, during_calls = [], []
    slowed(monkeypatch, "run", calls)
    real_subplots = plt.subplots

    def subplots(*a, **k):
        assert threading.current_thread() is threading.main_thread(), "pyplot used in the worker"
        return real_subplots(*a, **k)
    monkeypatch.setattr(plt, "subplots", subplots)

    def during():
        during_calls.append((st.zip_btn.isEnabled(), st.analyse_btn.isEnabled()))
        st._export_zip()
        st._save_fig()
        st._analyse()
    save_as(monkeypatch, tmp_path / "all.zip")
    ticks = Ticks(during)
    ticks.timer.start()
    st.zip_btn.click()
    ticks.timer.stop()
    assert ticks.n >= 10 and calls == [False] and during_calls == [(False, False)]
    assert ps.plt is real_plt and plt.get_fignums() == figs
    assert st.zip_btn.isEnabled() and st.err.text() == ""
    names = zipfile.ZipFile(tmp_path / "all.zip").namelist()
    assert len(names) == 26 and "violin_diameter_mm_legend_key.svg" in names


def test_sp1_errors_arrive_as_the_same_plain_messages(st, monkeypatch, tmp_path):
    ps = ST._engine()
    st.analyse_btn.click()
    before = st.report.toPlainText()
    monkeypatch.setattr(ps, "run", lambda args: (_ for _ in ()).throw(SystemExit("[error] no room")))
    save_as(monkeypatch, tmp_path / "x.zip")
    st.zip_btn.click()
    assert st.err.text() == "Export failed: no room"
    monkeypatch.setattr(ps, "run_stats", lambda *a, **k: (_ for _ in ()).throw(
        ps.StatsError("[error] choose --equal-var no")))
    st.analyse_btn.click()
    assert st.err.text().startswith("Analysis failed: choose Variances: Unequal (Welch) The previous")
    assert st.report.toPlainText() == before and st.zip_btn.isEnabled() and st.isEnabled()
