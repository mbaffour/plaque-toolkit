"""Improvement loop 2026-12, lane "study": the desktop Analyze tab (app/study_tab.py).

Real widgets of a real MainWindow, offscreen; only the modal dialogs are replaced. Expected
numbers come from the files themselves (pandas), from Load study, or from the engine.
"""
import io
import os
import sys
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

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QFileDialog, QInputDialog  # noqa: E402

from app import ui as appui                # noqa: E402
from app import study_tab as ST            # noqa: E402

EXAMPLE = os.path.join(ROOT, "plaque_stats", "example_data_wide.csv")


@pytest.fixture
def dialogs(monkeypatch):
    """Queue answers for every modal dialog; an un-queued one is cancelled and recorded."""
    q = {"save": [], "open": [], "openN": [], "question": [], "sample": [], "assign": [], "seen": []}

    def pop(key, default):
        return q[key].pop(0) if q[key] else default

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: pop("save", ("", ""))))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: pop("open", ("", ""))))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: pop("openN", ([], ""))))

    def question(*a, **k):
        q["seen"].append(("question", a[2] if len(a) > 2 else ""))
        return pop("question", QMessageBox.No)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, _n=name, **k: q["seen"].append((_n, a[2] if len(a) > 2 else "")) or QMessageBox.Ok))
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: ("", False)))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("", False)))

    def sample_exec(dlg):
        q["seen"].append(("sample", dlg.name_in.text()))
        answer = pop("sample", None)
        if answer is None:
            return QDialog.Rejected
        if answer:
            dlg.name_in.setText(answer)
        return QDialog.Accepted
    monkeypatch.setattr(ST._SampleDialog, "exec", sample_exec)

    def assign_exec(dlg):
        t = dlg.table
        q["assign"].append([(t.cellWidget(i, 2).currentText(), t.item(i, 3).text(),
                             t.item(i, 4).text(), int(t.item(i, 1).text()))
                            for i in range(t.rowCount())])
        return QDialog.Accepted
    monkeypatch.setattr(ST._AssignDialog, "exec", assign_exec)
    return q


@pytest.fixture
def win(qtbot):
    w = appui.MainWindow()
    qtbot.addWidget(w)
    return w


@pytest.fixture
def st(win):
    return win.study_tab


def _status(win):
    return win.statusBar().currentMessage()


def _snap(st):
    """Per sample: (name, 2nd factor, [(plate id, diameters, areas), ...])."""
    return [(s["group"], s.get("subgroup", ""),
             [(p["replicate"], [round(x, 6) for x in p["diam"]], [round(x, 6) for x in p["area"]])
              for p in st._plates_of(s)]) for s in st._samples]


def _counts(st):
    return {s["group"]: (len(st._plates_of(s)), sum(len(p["diam"]) for p in st._plates_of(s)))
            for s in st._samples if st._plates_of(s)}


def _file_counts(path=EXAMPLE, col="group"):
    df = pd.read_csv(path, dtype=str)
    return {g: (int(d["replicate"].nunique()), int(d["diameter_mm"].notna().sum()))
            for g, d in df.groupby(col, sort=False)}


def _loaded_by_load_study(st, dialogs, path):
    dialogs["open"].append((str(path), ""))
    st._dirty = False
    st.load_study_btn.click()
    snap = _snap(st)
    st._samples, st._plates = [], []
    st._refresh_tree(dirty=False)
    return snap


def _new(st, name):
    st._samples.append({"group": name, "subgroup": ""})
    st._refresh_tree()
    st._select_sample(len(st._samples) - 1)


# =========================================================================== 1. UXA-1
def test_uxa1_add_csv_of_a_combined_file_makes_one_sample_per_group(win, st, dialogs):
    """The reviewer's repro: an empty sample selected, "Add CSV(s)", example_data_wide.csv. It
    used to become ONE sample of 3 plates / 219 plaques (T4 + T7 + lambda pooled per plate)."""
    want = _loaded_by_load_study(st, dialogs, EXAMPLE)
    _new(st, "S1")
    dialogs["openN"].append(([EXAMPLE], ""))
    st.add_csv_btn.click()
    assert _counts(st) == _file_counts()
    assert set(_counts(st)) == {"T4", "T7", "lambda"}
    assert _snap(st) == [("S1", "", [])] + want
    assert _status(win).startswith("Added 3 samples x 3 plates from example_data_wide.csv. "
                                   "Nothing was added to 'S1': the file names its own samples.")
    assert st.err.text() == "" and dialogs["seen"] == []


def test_uxa1_add_csv_needs_no_selected_sample_for_a_combined_file(win, st, dialogs):
    want = _loaded_by_load_study(st, dialogs, EXAMPLE)
    dialogs["openN"].append(([EXAMPLE], ""))
    st.add_csv_btn.click()
    assert _snap(st) == want and st.err.text() == ""
    assert _status(win).startswith("Added 3 samples x 3 plates from example_data_wide.csv.")


def test_uxa1_import_and_assign_prefills_one_sample_per_group(win, st, dialogs):
    want = _loaded_by_load_study(st, dialogs, EXAMPLE)
    dialogs["openN"].append(([EXAMPLE], ""))
    st.assign_btn.click()
    df = pd.read_csv(EXAMPLE)
    n = df.groupby(["group", "replicate"], sort=False).size()
    assert dialogs["assign"] == [[(g, "", r, int(c)) for (g, r), c in n.items()]]
    assert _snap(st) == want
    assert "3 samples x 3 plates from example_data_wide.csv" in _status(win)


def test_uxa1_sample_column_subgroup_long_and_qc_flag(win, st, dialogs, tmp_path):
    """A 'sample' column, a 2nd factor, unbalanced plates, a flagged row and the Long export."""
    f = tmp_path / "s.csv"
    f.write_text("Sample,replicate,diameter_mm,QC_FLAG\n"
                 "WT,plate1,1.0,OK\nWT,plate1,9.0,CORE?\nWT,plate2,1.2,OK\nmut,plate1,2.0,OK\n",
                 encoding="utf-8")
    dialogs["openN"].append(([str(f)], ""))
    st.add_csv_btn.click()
    assert [(g, [(r, d) for r, d, _a in p]) for g, _s, p in _snap(st)] == [
        ("WT", [("plate1", [1.0]), ("plate2", [1.2])]), ("mut", [("plate1", [2.0])])]
    assert "2 samples, 3 plates from s.csv (WT: 2, mut: 1)" in _status(win)

    st._samples, st._plates = [], []
    g = tmp_path / "long.csv"
    rows = ["group,subgroup,replicate,metric,value"]
    for sub, mm in (("LE392", 1.0), ("C600", 2.0)):
        rows += ["T4,%s,plate1,diameter_mm,%s" % (sub, mm), "T4,%s,plate1,area_mm2,%s" % (sub, mm * 3)]
    g.write_text("\n".join(rows) + "\n", encoding="utf-8")
    want = _loaded_by_load_study(st, dialogs, g)
    dialogs["openN"].append(([str(g)], ""))
    st.add_csv_btn.click()
    assert _snap(st) == want == [("T4", "LE392", [("plate1", [1.0], [3.0])]),
                                 ("T4", "C600", [("plate1", [2.0], [6.0])])]


def test_uxa1_a_saved_study_adds_back_as_load_study_reads_it(st, dialogs, tmp_path):
    st._samples = [{"group": "WT", "subgroup": ""}, {"group": "mut", "subgroup": ""},
                   {"group": "later", "subgroup": ""}]
    st._add_plate(0, [1.0, 1.1], [], source="a.csv", left_out={"n": 2, "why": "flagged"})
    st._add_plate(0, [], [], source="b.csv")
    st._add_plate(1, [2.0], [], source="c.csv")
    st._refresh_tree()
    path = tmp_path / "study.csv"
    dialogs["save"].append((str(path), ""))
    st.save_study_btn.click()
    want = _loaded_by_load_study(st, dialogs, path)
    dialogs["openN"].append(([str(path)], ""))
    st.add_csv_btn.click()
    assert _snap(st) == want, st.err.text()
    assert (st._plates[0]["left_out"], st._plates[0]["source"]) == (2, "a.csv")
    assert dialogs["seen"] == []


def test_uxa1_a_file_without_a_group_column_behaves_as_before(win, st, dialogs, tmp_path):
    f = tmp_path / "plates.csv"
    f.write_text("replicate,diameter_mm\nr1,1.0\nr1,1.1\nr2,1.2\n", encoding="utf-8")
    one = tmp_path / "one.csv"
    one.write_text("group,diameter_mm\nX,3.0\nX,3.1\n", encoding="utf-8")   # one group only
    _new(st, "WT")
    dialogs["openN"].append(([str(f), str(one)], ""))
    st.add_csv_btn.click()
    assert _snap(st) == [("WT", "", [("plate1", [1.0, 1.1], []), ("plate2", [1.2], []),
                                     ("plate3", [3.0, 3.1], [])])]
    assert _status(win).startswith("Added 3 replicate plate(s). plates.csv holds 2 replicates: "
                                   "added as 2 plate(s).")


def test_uxa1_legend_key_follows_the_split_samples(st, dialogs):
    """The key lists the samples the split created, in order, and follows rename and removal."""
    dialogs["openN"].append(([EXAMPLE], ""))
    st.add_csv_btn.click()

    st.fill_sel.setCurrentIndex(st.fill_sel.findData("group"))   # violins carry the sample colours

    def entries():
        st.analyse_btn.click()
        key = ST._legend_key().from_figure(st._last_fig)
        labels = [e["label"] for e in key["entries"]]
        assert labels[-3:] == ["plate1", "plate2", "plate3"]     # the plate markers follow the samples
        return labels[:-3]
    assert entries() == ["T4", "T7", "lambda"]
    assert st.key_text.text().index("T4") < st.key_text.text().index("lambda")
    st._select_sample(1)
    dialogs["sample"].append("T7 delta")
    st.edit_btn.click()
    assert entries() == ["T4", "T7 delta", "lambda"]
    st._select_sample(0)
    st.remove_btn.click()
    assert entries() == ["T7 delta", "lambda"]
    assert "T4" not in st.key_text.text() and "T7 delta" in st.key_text.text()


# =========================================================================== 2. UXA-7
def test_uxa7_empty_state_panel_and_try_the_example(win, st, dialogs, qtbot):
    assert not st.empty_panel.isHidden() and st.tree.isHidden()
    assert st.open_csv_btn.text() == "Open a CSV" and st.example_btn.text() == "Try the example"
    texts = [l.text() for l in st.columns_lbls]
    assert len(texts) == 3
    for col, text in zip(("diameter_mm", "group", "replicate"), texts):
        assert text.startswith("<b>%s</b>" % col)
    st.example_btn.click()
    assert st.err.text() == "" and _counts(st) == _file_counts()
    assert st.empty_panel.isHidden() and not st.tree.isHidden() and not st._dirty
    assert "made-up numbers" in _status(win)
    st.analyse_btn.click()
    assert st._last is not None
    dialogs["question"].append(QMessageBox.Yes)
    st.clear_btn.click()
    assert not st.empty_panel.isHidden()


def test_uxa7_example_works_without_the_shipped_file(st, dialogs, monkeypatch):
    """The packaged app has no plaque_stats/*.csv: the engine writes the same example."""
    monkeypatch.setattr(ST, "_example_csv", lambda: None)
    st.example_btn.click()
    assert st.err.text() == "" and _counts(st) == _file_counts()


def test_uxa7_open_a_csv_with_no_sample_offers_to_create_one(win, st, dialogs, tmp_path):
    f = tmp_path / "WT_plate1.csv"
    f.write_text("diameter_mm\n1.0\n1.1\n", encoding="utf-8")
    dialogs["openN"].append(([str(f)], ""))
    st.open_csv_btn.click()                                  # cancelled
    assert st._samples == [] and dialogs["seen"] == [("sample", "WT")]
    assert st.err.text() == ("Not added: WT_plate1.csv. Create or select a sample first, then add "
                             "CSV(s) to it.")
    dialogs["openN"].append(([str(f)], ""))
    dialogs["sample"].append("")                             # accept the prefilled name
    st.add_csv_btn.click()
    assert [(g, [(r, d) for r, d, _a in p]) for g, _s, p in _snap(st)] == [("WT", [("plate1", [1.0, 1.1])])]
    assert st.err.text() == ""


# =========================================================================== 3. UXA-3 / UXA-10
def _scroll(win, st):
    from PySide6.QtWidgets import QScrollArea
    return next(a for a in win.findChildren(QScrollArea) if a.widget() is st)


@pytest.mark.parametrize("size", [(1320, 880), (900, 600)])
def test_uxa3_the_figure_is_in_view_after_analyze(win, st, dialogs, qtbot, size):
    win.show()
    win.resize(*size)
    win.tabs.setCurrentWidget(next(a for a in [win.tabs.widget(i) for i in range(win.tabs.count())]
                                   if a is st or st in a.findChildren(type(st))))
    qtbot.wait(100)
    st.example_btn.click()
    sa = _scroll(win, st)
    sa.verticalScrollBar().setValue(0)
    st.analyse_btn.click()

    def top():
        return st.canvas.mapTo(sa.viewport(), st.canvas.rect().topLeft()).y()

    def in_view():
        h = sa.viewport().height()
        assert 0 <= top() < h / 2, (top(), h)
    qtbot.waitUntil(in_view, timeout=3000)
    if size[1] >= 880:                                 # room for the chips and the whole figure
        chips = st.stat_card.mapTo(sa.viewport(), st.stat_card.rect().topLeft()).y()
        assert chips >= 0 and top() + st.canvas.height() <= sa.viewport().height()
    # a control that re-runs the analysis leaves the page where the user put it
    sa.verticalScrollBar().setValue(0)
    st.param_sel.setCurrentIndex(st.param_sel.findData("parametric"))
    qtbot.wait(200)
    assert sa.verticalScrollBar().value() == 0


def test_uxa10_wait_cursor_and_status_while_analyze_and_zip_run(win, st, dialogs, tmp_path, monkeypatch):
    st.example_btn.click()
    seen = []

    def spy(name):
        real = getattr(st, name)

        def run(*a, **k):
            cur = QApplication.overrideCursor()
            seen.append((name, cur is not None and cur.shape(), _status(win)))
            return real(*a, **k)
        monkeypatch.setattr(st, name, run)
    spy("_analyse_now")
    spy("_write_everything")
    st.analyse_btn.click()
    path = tmp_path / "z.zip"
    dialogs["save"].append((str(path), ""))
    st.zip_btn.click()
    from PySide6.QtCore import Qt
    assert seen == [("_analyse_now", Qt.WaitCursor, "Analyzing… please wait."),
                    ("_write_everything", Qt.WaitCursor, "Exporting everything (ZIP)… please wait.")]
    assert QApplication.overrideCursor() is None and _status(win).startswith("Exported everything")
    assert zipfile.ZipFile(path).namelist()
    # a failure gives the cursor back too
    monkeypatch.setattr(st, "_write_everything", lambda p: (_ for _ in ()).throw(ValueError("disk full")))
    dialogs["save"].append((str(path), ""))
    st.zip_btn.click()
    assert QApplication.overrideCursor() is None and st.err.text() == "Export failed: disk full"


# =========================================================================== 4. UXA-14
def _fill(st, spec, n=25, seed=0):
    rng = np.random.default_rng(seed)
    for g, sub, mus, sd in spec:
        st._samples.append({"group": g, "subgroup": sub})
        si = len(st._samples) - 1
        for mu in mus:
            st._add_plate(si, np.clip(rng.normal(mu, sd, n), 0.05, None).round(3).tolist(), [])
    st._refresh_tree()


def _sections(text):
    lines = text.split("\n")
    names = ("Result", "Why this test", "Check", "Sentence")
    at = sorted((lines.index(h), h) for h in names if h in lines)
    assert [h for _, h in at] == [h for h in names if h in lines] and lines[0] == "Result"
    got = {h: [x for x in lines[a + 1:b] if x]
           for (a, h), (b, _) in zip(at, at[1:] + [(len(lines), "")])}
    return [got.get(h, []) for h in names]


def test_uxa14_spread_note_beside_the_chips_and_report_headings(st, dialogs):
    st.example_btn.click()
    st.analyse_btn.click()
    omni = st._last[1]["omni"]
    note = next(n for n in omni["notes"] if "spread" in n)
    assert st.caution_lbl.parentWidget() is st.stat_card and not st.caution_lbl.isHidden()
    assert st.caution_lbl.text() == st._words("Note: " + note)
    ps = ST._engine()
    result, why, check, sentence = _sections(st.report.toPlainText())
    pairs = [r for r in omni["pairwise"] if r["p_adj"] < 0.05]
    assert len(pairs) == 3
    # the example's three pairs, as the engine's own paste sentence gives them
    assert result == ["one-way ANOVA, p < 0.001", "Pairwise (Tukey HSD):", "  T4 vs T7 p < 0.001",
                      "  T4 vs lambda p = 0.001", "  T7 vs lambda p < 0.001"]
    assert all(line.strip() in sentence[0] for line in result[2:])
    assert why[0].startswith("Test choice: one-way ANOVA, followed by Tukey HSD.") and len(why) == 1
    assert check[0] == st._words("Sensitivity: " + ps.sensitivity_text(omni))
    assert st._words("Note: " + note) in check
    assert sentence[0].startswith("Diameter differed between the 3 samples")   # L12 analyze3
    assert sentence[1] == "Figure: " + st.fig_caption.text()
    st._refresh_tree()                                       # a data change takes the note away
    assert st.caution_lbl.text() == "" and st.caution_lbl.isHidden()


def test_uxa14_sensitivity_pairs_get_a_line_each(st, dialogs, monkeypatch):
    _fill(st, [("a", "", [1.0, 1.02, 0.98], 0.05), ("b", "", [1.3, 1.32, 1.28], 0.05),
               ("c", "", [1.6, 1.62, 1.58], 0.05)])
    ps = ST._engine()
    diffs = ["a vs b is significant only with equal variances assumed (Tukey HSD)",
             "a vs c is significant only without that assumption (Games-Howell)"]
    real = ps.run_stats

    def run(*a, **k):
        omni, posthoc, unit, have_rep = real(*a, **k)
        omni["sensitivity"] = {"differ": diffs, "text": "omnibus head; " + "; ".join(diffs) + "."}
        return omni, posthoc, unit, have_rep
    monkeypatch.setattr(ps, "run_stats", run)
    st.analyse_btn.click()
    check = _sections(st.report.toPlainText())[2]
    assert check[:3] == ["Sensitivity: omnibus head", "  " + diffs[0], "  " + diffs[1]]


def test_uxa14_grouped_report_has_one_line_per_differing_comparison(st, dialogs):
    _fill(st, [("WT", "ctrl", [1.0, 1.02, 0.98], 0.05), ("WT", "treat", [0.6, 0.62, 0.58], 0.05),
               ("mut", "ctrl", [1.0, 1.01, 0.99], 0.05), ("mut", "treat", [1.0, 1.02, 0.98], 0.05)])
    st.control_sel.setCurrentText("ctrl")
    st.analyse_btn.click()
    comp = st._last[1]["comparisons"]
    assert [bool(p < 0.05) for p in comp["p"]] == [True, False]
    result, why, _check, sentence = _sections(st.report.toPlainText())
    p = ST._engine().p_text(comp["p"].iloc[0])
    assert result == ["WT: treat vs ctrl, Holm-adjusted %s" % p]
    assert why[0].startswith("p-values are Holm-adjusted within each sample")
    assert sentence[0].startswith("Each subgroup was compared with the control ctrl")


# =========================================================================== 5. UXA-15 / UXA-18
def test_uxa15_comparison_columns_fit_their_contents(win, st, dialogs, qtbot):
    win.show()
    win.resize(1320, 880)
    st.example_btn.click()
    st.analyse_btn.click()
    st.results.setCurrentIndex(2)
    qtbot.wait(100)
    tv = st.tbl_cmp
    m = tv.model()
    heads = [m.headerData(c, ST.Qt.Horizontal) for c in range(m.columnCount())]
    col = heads.index("95% CI")
    for row in range(m.rowCount()):
        text = m.data(m.index(row, col))
        assert tv.columnWidth(col) >= tv.fontMetrics().horizontalAdvance(text) + 6, text
    for c in range(m.columnCount() - 1):                     # the last one stretches
        assert tv.columnWidth(c) >= tv.sizeHintForColumn(c), heads[c]


def test_uxa18_the_figure_canvas_is_named_with_the_result_sentence(st, dialogs):
    st.example_btn.click()
    st.analyse_btn.click()
    name = st.canvas.accessibleName()
    assert name == _sections(st.report.toPlainText())[3][0]
    assert name.startswith("Diameter differed between the 3 samples")   # L12 analyze3
    st.center_sel.setCurrentIndex(st.center_sel.findData("median"))   # a new canvas, a new name
    assert "median" in st.canvas.accessibleName()
    assert st.canvas.accessibleName() == _sections(st.report.toPlainText())[3][0]


def test_uxa14_no_test_and_no_difference_states_add_no_wording(st, dialogs):
    """2 / 1 / 1 plates (no omnibus possible), a rank test with no differing pair, and a grouped
    study where nothing differs: the Report states no verdict of its own and nests no brackets."""
    _fill(st, [("a", "", [1.0, 1.1], 0.05), ("b", "", [1.3], 0.05), ("c", "", [1.6], 0.05)])
    st.analyse_btn.click()
    omni = st._last[1]["omni"]
    result = _sections(st.report.toPlainText())[0]
    assert result == [omni["test"]] and omni["test"].startswith("n/a (") and "p = n/a" not in result[0]

    st._samples, st._plates = [], []
    _fill(st, [("a", "", [1.0, 1.1, 0.9], 0.05), ("b", "", [1.02, 1.12, 0.92], 0.05),
               ("c", "", [1.04, 0.94, 1.14], 0.05)])
    st.param_sel.setCurrentIndex(st.param_sel.findData("nonparametric"))
    st.analyse_btn.click()
    result = _sections(st.report.toPlainText())[0]
    assert len(result) == 1 and result[0].startswith("Kruskal\u2013Wallis, p = ")

    st.param_sel.setCurrentIndex(st.param_sel.findData("auto"))
    st._samples, st._plates = [], []
    _fill(st, [("WT", "ctrl", [1.0, 1.1, 0.9], 0.05), ("WT", "treat", [1.02, 1.12, 0.92], 0.05)])
    st.control_sel.setCurrentText("ctrl")
    st.analyse_btn.click()
    p = ST._engine().p_text(st._last[1]["comparisons"]["p"].iloc[0])
    assert _sections(st.report.toPlainText())[0] == ["WT: treat vs ctrl, Holm-adjusted " + p]
