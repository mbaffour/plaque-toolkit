"""Click-through round 2, desktop Analyze tab (app/study_tab.py) and Validate tab: regression tests.

Every test drives the real widgets of a real MainWindow (offscreen): buttons are CLICKED, combo
boxes and check boxes are set the way a user sets them, and only the modal dialogs (file
pickers, message boxes, input dialogs) are replaced. Finding ids are the round-2 tester's
(CT-R2 F1..F20).
"""
import io
import json
import os
import re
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

from PySide6.QtWidgets import QMessageBox, QFileDialog, QInputDialog  # noqa: E402

from app import ui as appui                # noqa: E402
from app import study_tab as ST            # noqa: E402


# --------------------------------------------------------------------------- fixtures
@pytest.fixture
def dialogs(monkeypatch):
    """Queue answers for the modal dialogs; record every message box and question."""
    q = {"save": [], "open": [], "openN": [], "question": [], "item": [], "text": [], "seen": [],
         "offered": []}

    def pop(key, default):
        return q[key].pop(0) if q[key] else default

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: pop("save", ("", ""))))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: pop("open", ("", ""))))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: pop("openN", ([], ""))))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: pop("open", "")))

    def question(*a, **k):
        q["seen"].append(("question", a[2] if len(a) > 2 else ""))
        return pop("question", QMessageBox.No)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, _n=name, **k: q["seen"].append((_n, a[2] if len(a) > 2 else "")) or QMessageBox.Ok))
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(
        lambda *a, **k: q["offered"].append(list(a[3])) or pop("item", ("", False))))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: pop("text", ("", False))))
    return q


@pytest.fixture
def win(qtbot):
    w = appui.MainWindow()
    qtbot.addWidget(w)
    return w


@pytest.fixture
def st(win):
    return win.study_tab


def _fill(st, spec, n=25, seed=0):
    """spec: [(sample, subgroup, [plate mean, ...]), ...] -> samples + plates (area = d^2)."""
    rng = np.random.default_rng(seed)
    for g, sub, mus in spec:
        st._samples.append({"group": g, "subgroup": sub})
        si = len(st._samples) - 1
        for mu in mus:
            d = np.clip(mu + rng.normal(0, 0.08, n), 0.05, None).round(3).tolist()
            st._add_plate(si, d, [round(x * x, 4) for x in d])
    st._refresh_tree()


def _snap(st):
    return [(s["group"], s.get("subgroup", ""),
             [(p["replicate"], p["diam"], p["area"]) for p in st._plates_of(s)]) for s in st._samples]


def _status(win):
    return win.statusBar().currentMessage()


def _sentence_line(report):
    """The paste sentence: the first line under the Report's "Sentence" heading (L12 UXA-14)."""
    lines = report.split("\n")
    return lines[lines.index("Sentence") + 1]


def _zip(st, dialogs, tmp_path, name="z.zip"):
    p = str(tmp_path / name)
    dialogs["save"].append((p, "ZIP (*.zip)"))
    st.zip_btn.click()
    assert os.path.exists(p), st.err.text()
    return zipfile.ZipFile(p)


def _long_action(st):
    return next(a for a in st.savedata_btn.menu().actions() if a.text().startswith("Long"))


# --------------------------------------------------------------------------- F2
HASH3 = [("#3 phage", "", [1.0, 1.05, 0.95]), ("WT", "", [1.5, 1.55, 1.45]), ("mutB", "", [2.0, 2.1, 1.9])]


def test_hash_sample_survives_save_load_and_long_export(st, dialogs, tmp_path):
    """CT-R2 F2: a sample named '#3 phage' used to vanish on Load study and from the Long
    export (lines starting with # were comments everywhere). Now # is a comment only above the
    header, and the writers quote such a first cell, so the 3-sample ANOVA stays a 3-sample
    ANOVA after re-loading -- in this tab and in the statistics engine's own reader."""
    _fill(st, HASH3)
    st.analyse_btn.click()
    assert st._chips["groups"].text() == "3" and st._chips["test"].text() == "one-way ANOVA"
    p0 = float(st._last[1]["omni"]["p"])
    before = _snap(st)

    study = tmp_path / "study.csv"
    dialogs["save"].append((str(study), "CSV (*.csv)"))
    st.save_study_btn.click()
    text = study.read_text()
    assert '\n"#3 phage",' in text                          # quoted: never a comment line
    st._dirty = False
    dialogs["open"].append((str(study), ""))
    st.load_study_btn.click()
    assert _snap(st) == before, st.err.text()
    st.analyse_btn.click()
    assert st._chips["groups"].text() == "3" and st._chips["test"].text() == "one-way ANOVA"
    assert abs(float(st._last[1]["omni"]["p"]) - p0) < 1e-12

    long_p = tmp_path / "long.csv"
    dialogs["save"].append((str(long_p), "CSV (*.csv)"))
    _long_action(st).trigger()
    assert long_p.exists()
    st._dirty = False
    dialogs["open"].append((str(long_p), ""))
    st.load_study_btn.click()
    assert [s["group"] for s in st._samples] == ["#3 phage", "WT", "mutB"]
    assert [len(st._plates_of(s)) for s in st._samples] == [3, 3, 3]
    # the statistics engine reads the tab's Long export with all three samples too
    eng = ST._engine().read_table(str(long_p))
    assert "#3 phage" in set(eng["group"].astype(str))


def test_hash_row_after_the_header_is_data_and_before_it_a_comment(st, dialogs, tmp_path):
    """CT-R2 F2: the comment rule shared with the engine and the R app."""
    f = tmp_path / "typed.csv"
    f.write_text("# my study, typed by hand\ngroup,replicate,diameter_mm\n"
                 "#3 phage,p1,1.0\n#3 phage,p1,1.1\nWT,p1,2.0\nWT,p2,2.1\n")
    dialogs["open"].append((str(f), ""))
    st.load_study_btn.click()
    assert [(s["group"], [p["diam"] for p in st._plates_of(s)]) for s in st._samples] == \
        [("#3 phage", [[1.0, 1.1]]), ("WT", [[2.0], [2.1]])]


# --------------------------------------------------------------------------- F5
@pytest.mark.parametrize("name,text,lines", [
    ("long_bad.csv",
     "group,subgroup,replicate,metric,value\nA,,p1,diameter_mm,1.2\nA,,p2,diameter_mm,abc\n"
     "A,,p2,diameter_mm,2.4\nB,,p1,diameter_mm,-1.0\nB,,p1,diameter_mm,1.0\nB,,p2,diameter_mm,0\n"
     "B,,p2,diameter_mm,2.2\nB,,p2,turbidity,0\n",
     ["line 3", "line 5", "line 7"]),
    ("wide_neg.csv",
     "group,replicate,diameter_mm\nA,p1,1.2\nA,p2,-0.5\nA,p3,1.4\n\nB,p1,0\nB,p2,2.1\nB,p3,2.3\n",
     ["line 3", "line 6"]),
])
def test_load_study_refuses_text_zero_and_negative_sizes(st, dialogs, tmp_path, name, text, lines):
    """CT-R2 F5: Load study applies Add CSV(s)'s value rules. Text, zero and negative sizes
    are refused with the file, the line and the cell named, and the study on screen is kept
    (a turbidity 0 in a Long file is not a size and is not refused)."""
    _fill(st, [("keep", "", [1.0, 1.1])])
    before = _snap(st)
    f = tmp_path / name
    f.write_text(text)
    st._dirty = False
    dialogs["open"].append((str(f), ""))
    st.load_study_btn.click()
    msg = st.err.text()
    assert msg.startswith("Not loaded: %s" % name), msg
    for ln in lines:
        assert ln in msg, msg
    assert "turbidity" not in msg
    assert _snap(st) == before                              # nothing replaced
    assert st._last is None


def test_load_study_keeps_blank_placeholder_rows(st, dialogs, tmp_path):
    """Blank value cells (an empty plate, an empty sample) stay legal."""
    f = tmp_path / "ok.csv"
    f.write_text("group,subgroup,replicate,diameter_mm,area_mm2,source\nA,,p1,1.0,0.8,\nA,,p2,,,\nB,,,,,\n")
    dialogs["open"].append((str(f), ""))
    st.load_study_btn.click()
    assert st.err.text() == ""
    assert _snap(st) == [("A", "", [("p1", [1.0], [0.8]), ("p2", [], [])]), ("B", "", [])]


# --------------------------------------------------------------------------- F3 / F7 / F8 / F9 / F1 / F10
def _all_plaques(tmp_path, name="all_plaques.csv", flag_col="QC_FLAG"):
    """A Batch all_plaques.csv: 2 images; Plate_6 has 4 sized + 2 CORE? + 1 NO_SIZE,
    sample.tif has 3 sized + 1 CORE?."""
    rows = ([("Plate_6.tif", 1.0 + 0.1 * i, "OK") for i in range(4)]
            + [("Plate_6.tif", 0.4, "CORE?"), ("Plate_6.tif", 0.5, "EDGE|CORE?"), ("Plate_6.tif", 0.9, "NO_SIZE")]
            + [("sample.tif", 2.0 + 0.1 * i, "OK" if i else "LARGE?") for i in range(3)]
            + [("sample.tif", 0.3, "CORE?")])
    df = pd.DataFrame(rows, columns=["IMAGE", "DIAMETER_MM", flag_col])
    df.insert(1, "INDEX", range(1, len(df) + 1))
    df["AREA_MM2"] = (df["DIAMETER_MM"] ** 2).round(4)
    df["SOURCE"] = "auto"                                   # how found, NOT a plate column
    p = tmp_path / name
    df.to_csv(p, index=False)
    return str(p)


def _assign_exec(monkeypatch, answers):
    """Fill the REAL assign dialog's table: answers[i] = sample for row i ('' = leave blank)."""
    seen = {}

    def exec_(self):
        seen["rows"] = [self.table.item(i, 0).text() for i in range(self.table.rowCount())]
        seen["n"] = [self.table.item(i, 1).text() for i in range(self.table.rowCount())]
        for i, a in enumerate(answers):
            self.table.cellWidget(i, 2).setCurrentText(a)
        return ST.QDialog.Accepted
    monkeypatch.setattr(ST._AssignDialog, "exec", exec_)
    return seen


def test_multi_image_table_is_one_plate_per_image_in_add_csv(win, st, dialogs, tmp_path):
    """CT-R2 F3: Batch's all_plaques.csv (IMAGE column, 2 values) used to become ONE pooled
    plate. Now each image is a plate, the status says so, and each plate keeps its own left-out
    account (CT-R2 F7)."""
    _fill(st, [("T4", "", [])])
    st._select_sample(0)
    dialogs["openN"].append(([_all_plaques(tmp_path)], ""))
    st.add_csv_btn.click()
    plates = st._plates_of(st._samples[0])
    assert [(p["replicate"], len(p["diam"]), p["left_out"]) for p in plates] == \
        [("plate1", 4, 3), ("plate2", 3, 1)]
    assert plates[0]["source"] == "all_plaques.csv · Plate_6.tif"
    assert "all_plaques.csv holds 2 images: added as 2 plate(s)" in _status(win)
    assert "QC_FLAG" not in _status(win)                    # it has one


def test_multi_image_table_is_one_plate_per_image_in_import_and_assign(win, st, dialogs, tmp_path,
                                                                       monkeypatch):
    """CT-R2 F3 + F9: Import & assign offers one row per image, and the left-out count in the
    status is the one of the rows actually imported (the 2nd image is left without a sample)."""
    seen = _assign_exec(monkeypatch, ["T4", ""])
    dialogs["openN"].append(([_all_plaques(tmp_path)], ""))
    st.assign_btn.click()
    assert seen["rows"] == ["all_plaques · Plate_6.tif", "all_plaques · sample.tif"]
    assert seen["n"] == ["4", "3"]
    assert [(p["group"], len(p["diam"]), p["left_out"]) for p in st._plates] == [("T4", 4, 3)]
    msg = _status(win)
    assert "Imported 1 plate(s)" in msg
    # 2 dark-centre + 1 split piece of Plate_6 only; sample.tif's CORE? is not counted
    # (CT-R3 F8: "2 plaques outlined ..." -- the noun and a verb that agrees)
    assert "2 plaques outlined at the dark centre only" in msg and "1 split piece" in msg, msg
    assert "3 plaques outlined" not in msg


def test_left_out_account_reaches_tree_report_zip_and_study_file(win, st, dialogs, tmp_path):
    """CT-R2 F7: each plate remembers how many plaques were left out and why: tree tooltip,
    Report, ZIP report and the study file (survives Save / Load)."""
    _fill(st, [("T4", "", []), ("WT", "", [1.5, 1.6, 1.55])])
    st._select_sample(0)
    dialogs["openN"].append(([_all_plaques(tmp_path)], ""))
    st.add_csv_btn.click()
    st._add_plate(0, [1.2, 1.3, 1.25], [1.4, 1.7, 1.6])         # a 3rd T4 plate, nothing left out
    st._refresh_tree()
    child = st.tree.topLevelItem(0).child(0)
    assert "plate1: 4 plaques sized, 3 left out (2 outlined at the dark centre only" in child.toolTip(0)
    assert child.text(2) == "4 (+3 left out)"
    st.analyse_btn.click()
    rep = st.report.toPlainText()
    assert "T4 · plate1: 4 plaques sized, 3 left out (" in rep
    assert "T4 · plate2: 3 plaques sized, 1 left out (" in rep
    z = _zip(st, dialogs, tmp_path)
    md = z.read("report_diameter_mm.md").decode()
    assert "T4 · plate1: 4 plaques sized, 3 left out (" in md
    study = tmp_path / "s.csv"
    dialogs["save"].append((str(study), ""))
    st.save_study_btn.click()
    st._dirty = False
    dialogs["open"].append((str(study), ""))
    st.load_study_btn.click()
    t4 = st._plates_of(st._samples[0])
    assert [(p["left_out"], bool(p["left_out_why"])) for p in t4] == [(3, True), (1, True), (0, False)]
    assert "3 left out" in st.tree.topLevelItem(0).child(0).toolTip(0)


ALLFLAG = pd.DataFrame({"INDEX_COL": [1, 2, 3, 4], "DIAMETER_MM": [0.4, 0.5, 0.6, 0.3],
                        "AREA_MM2": [0.1, 0.2, 0.3, 0.1], "QC_FLAG": ["CORE?"] * 3 + ["NO_SIZE"]})


def test_all_flagged_plate_asks_the_same_question_on_both_routes(win, st, dialogs, tmp_path):
    """CT-R2 F8: 'All 4 plaques of X are flagged as not sizeable…' on Add CSV(s) and on Add
    current plate; No adds nothing; Yes adds one plate without sizes, and Add current does not
    add a second empty copy on the next click."""
    _fill(st, [("T4", "", [])])
    st._select_sample(0)
    f = tmp_path / "allflag.csv"
    ALLFLAG.to_csv(f, index=False)
    dialogs["openN"].append(([str(f)], ""))
    dialogs["question"].append(QMessageBox.No)
    st.add_csv_btn.click()
    q_csv = [t for k, t in dialogs["seen"] if k == "question"][-1]
    assert q_csv.startswith("All 4 plaques of allflag.csv are flagged as not sizeable (")
    assert q_csv.rstrip().endswith("counted in the statistics.") and "Add it as a plate without sizes?" in q_csv
    assert st._plates == []

    mt = win.measure_tab
    mt.model.set_dataframe(ALLFLAG.copy())
    mt.image_path = str(tmp_path / "Plate_6.tif")
    st._select_sample(0)
    dialogs["question"].append(QMessageBox.Yes)
    st.add_cur_btn.click()
    q_cur = [t for k, t in dialogs["seen"] if k == "question"][-1]
    assert q_cur.startswith("All 4 plaques of Plate_6.tif are flagged as not sizeable (")
    assert q_cur.replace("Plate_6.tif", "X") == q_csv.replace("allflag.csv", "X")   # one question
    assert [(len(p["diam"]), p["left_out"]) for p in st._plates] == [(0, 4)]
    st._select_sample(0)
    dialogs["question"].append(QMessageBox.No)                # "already added": keep one copy
    st.add_cur_btn.click()
    assert len(st._plates) == 1
    assert [t for k, t in dialogs["seen"] if k == "question"][-1].startswith("This measurement")


def test_plates_without_sizes_are_counted_by_one_rule(win, st, dialogs):
    """CT-R2 F8: tree, compiled line, PLATES chip and Summary N agree (plates with at least one
    sized plaque); the plate without sizes is named in the warning and the Report."""
    _fill(st, [("T4", "", [1.0, 1.1]), ("WT", "", [1.5, 1.6, 1.55])])
    st._add_plate(0, [], [], left_out={"n": 89, "why": "89 outlined at the dark centre only"})
    st._refresh_tree()
    top = st.tree.topLevelItem(0)
    assert top.text(2).startswith("2 plate(s) + 1 without sizes")
    assert st.count_lbl.text().startswith("2 sample(s) · 5 plate(s) compiled; 1 plate(s) without sizes")
    assert "T4/plate3" in st.count_lbl.text()
    st.analyse_btn.click()
    assert st._chips["plates"].text() == "5"
    n_plates = st._last[1]["summary"]["n_units"].astype(int).tolist()
    assert n_plates == [2, 3]
    msg = "T4/plate3 has no sized plaques (89 left out: 89 outlined at the dark centre only)"
    assert msg in st.warn_lbl.text() and msg in st.report.toPlainText()


def test_import_without_qc_flag_column_says_so_once(win, st, dialogs, tmp_path):
    """CT-R2 F1 (tab part): a per-plaque table without QC_FLAG is used whole, and the import
    message says so once, naming the files."""
    _fill(st, [("T4", "", [])])
    st._select_sample(0)
    paths = []
    for i in (1, 2):
        p = tmp_path / ("data-green-p%d.csv" % i)
        p.write_text("INDEX_COL,DIAMETER_MM,AREA_MM2,SOURCE\n1,1.2,1.1,auto\n2,1.3,1.3,auto\n")
        paths.append(str(p))
    dialogs["openN"].append((paths, ""))
    st.add_csv_btn.click()
    msg = _status(win)
    assert msg.count("no QC_FLAG column") == 1, msg
    assert ("data-green-p1.csv, data-green-p2.csv have no QC_FLAG column: every row was used; "
            "plaques outlined at the dark centre only, if any, cannot be told apart.") in msg
    assert st.err.text() == ""                               # not a blocking error


def test_qc_flag_column_is_found_whatever_its_case_and_cells_go_to_plaque_qc(st, dialogs, tmp_path,
                                                                            monkeypatch):
    """CT-R2 F10 (tab side): 'qc_flag' / 'Qc_Flag' headers are read, and every cell reaches
    plaque_qc.size_ok exactly as it is in the file (the rule lives there, not in the tab)."""
    import plaque_qc
    got = []
    real = plaque_qc.size_ok
    monkeypatch.setattr(plaque_qc, "size_ok", lambda f: got.append(f) or real(f))
    _fill(st, [("T4", "", [])])
    st._select_sample(0)
    paths = [_all_plaques(tmp_path, "lower.csv", "qc_flag"), _all_plaques(tmp_path, "mixed.csv", "Qc_Flag")]
    dialogs["openN"].append((paths, ""))
    st.add_csv_btn.click()
    assert [len(p["diam"]) for p in st._plates] == [4, 3, 4, 3]
    assert "EDGE|CORE?" in got and "LARGE?" in got


# Depends on the detection fixer's plaque_qc change (tokens matched case- and space-tolerantly).
# Alone in this worktree plaque_qc still matches exact tokens, so this test is expected to fail
# (xfail) until both sides are merged; then it passes (and an unexpected pass is fine).
import plaque_qc as _pqc                                      # noqa: E402
_PQC_TOLERANT = bool(not _pqc.size_ok("core?") and not _pqc.size_ok("MERGED? | CORE?"))


@pytest.mark.xfail(not _PQC_TOLERANT, reason="needs the detection fixer's tolerant plaque_qc tokens "
                   "(CT-R2 F10, plaque_qc side)", strict=False)
def test_qc_flag_cells_edited_by_hand_are_still_recognised(st, dialogs, tmp_path):
    """CT-R2 F10: 'core?' and 'MERGED? | CORE?' (an edited file) are left out like 'CORE?'."""
    _fill(st, [("T4", "", [])])
    st._select_sample(0)
    f = tmp_path / "edited.csv"
    pd.DataFrame({"DIAMETER_MM": [1.0, 1.1, 0.4, 0.5], "QC_FLAG": ["OK", "", "core?", "MERGED? | CORE?"]}
                 ).to_csv(f, index=False)
    dialogs["openN"].append(([str(f)], ""))
    st.add_csv_btn.click()
    assert [(p["diam"], p["left_out"]) for p in st._plates] == [([1.0, 1.1], 2)]


# --------------------------------------------------------------------------- F6 / F13 / F14
THREE = [("WT", "", [1.0, 1.1, 1.05]), ("mutA", "", [1.5, 1.6, 1.55]), ("mutB", "", [1.2, 1.25, 1.3])]
_FLAG = re.compile(r"(?<![-|\w])--[a-z]")                  # '--equal-var', not '|---|' or 'n--x'
_DOUBLED = re.compile(r"(\([^()]{1,60}\))\s*\1")


def _md_section(md, title):
    m = re.search(r"\n## %s\n\n?(.*?)\n(?=## )" % re.escape(title), md + "\n## END", re.S)
    return m.group(1).strip() if m else None


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=\.)\s+", text) if len(s.strip()) > 12]


def test_report_follows_center_and_error_bars_without_reanalyze(st, dialogs, tmp_path):
    """CT-R2 F6: after Error bars = SD or Center = Median (no re-Analyze) the Report says what
    the figure shows; the Report's Figure line, the caption and the ZIP report's Figure section
    are one text, and the ZIP's paste-ready sentence is the Report's."""
    _fill(st, THREE)
    st.analyse_btn.click()
    assert "mean ± SEM" in st.report.toPlainText()
    st.error_sel.setCurrentIndex(st.error_sel.findData("sd"))
    rep = st.report.toPlainText()
    assert "mean ± SD" in rep and "mean ± SEM" not in rep, rep
    assert "Figure: " + st.fig_caption.text() in rep
    z = _zip(st, dialogs, tmp_path)
    md = z.read("report_diameter_mm.md").decode()
    assert _md_section(md, "Figure") == st.fig_caption.text()
    paste = _md_section(md, "Paste-ready sentence").lstrip("> ").strip()
    # the same sentence; the ZIP names the metric by its column (diameter_mm), the screen by its label.
    # L12 UXA-5: from the column the engine also writes the unit after each value
    assert (paste.split(" ", 1)[1].replace(" mm", "")
            == _sentence_line(rep).split("Diameter (mm) ", 1)[1])
    st.center_sel.setCurrentIndex(st.center_sel.findData("median"))
    rep = st.report.toPlainText()
    assert "median" in _sentence_line(rep) and "mean ±" not in _sentence_line(rep)
    assert "Figure: " + st.fig_caption.text() in rep


@pytest.mark.parametrize("annot", ["auto", "letters", "all", "adjacent", "none"])
def test_annotation_sentence_is_said_once(st, dialogs, annot):
    """CT-R2 F14: the caption and the Report 'Figure:' line used to say the annotation
    sentence twice ('Brackets: the significant pairs.' after '… Brackets: the significant
    pairs.'). No sentence of the caption appears twice."""
    _fill(st, THREE)
    st.annot_sel.setCurrentIndex(st.annot_sel.findData(annot))
    st.analyse_btn.click()
    cap = st.fig_caption.text()
    sents = _sentences(cap)
    assert len(sents) == len(set(sents)), cap
    fig_line = next(l for l in st.report.toPlainText().split("\n") if l.startswith("Figure: "))
    assert fig_line == "Figure: " + cap


def _scan(texts, where):
    for t in texts:
        assert not _FLAG.search(t), (where, _FLAG.search(t).group(0), t[max(0, _FLAG.search(t).start() - 80):][:200])
        assert not _DOUBLED.search(t), (where, _DOUBLED.search(t).group(0))


def test_no_command_line_flags_or_doubled_brackets_on_screen_in_any_combination(st, dialogs):
    """CT-R2 F13: every screen text (Report, warnings, caption, errors) uses the tab's control
    names and never repeats a bracket phrase ('(Welch) (Welch)'), across every combination of
    Test x Variances x Compare x Brackets the tab can reach."""
    _fill(st, THREE)
    st.analyse_btn.click()
    seen = 0
    for annot in ("auto", "letters", "all"):
        st.annot_sel.setCurrentIndex(st.annot_sel.findData(annot))
        for cmp_ in (None, "mutA"):
            st.cmp_to_sel.setCurrentIndex(st.cmp_to_sel.findData(cmp_) if cmp_ else 0)
            for par in ("auto", "parametric", "nonparametric"):
                i = st.param_sel.findData(par)
                if not ST._combo_row_enabled(st.param_sel, i):
                    continue
                st.param_sel.setCurrentIndex(i)
                for var in ("auto", "yes", "no"):
                    j = st.var_sel.findData(var)
                    if not ST._combo_row_enabled(st.var_sel, j):
                        continue
                    st.var_sel.setCurrentIndex(j)
                    st.analyse_btn.click()
                    _scan([st.report.toPlainText(), st.warn_lbl.text(), st.fig_caption.text(),
                           st.err.text(), st.cmp_cap.text()], (annot, cmp_, par, var))
                    seen += 1
            st.param_sel.setCurrentIndex(0); st.var_sel.setCurrentIndex(0)
    assert seen >= 15


@pytest.mark.parametrize("par,var,cmp_,annot", [
    ("auto", "auto", None, "auto"),           # Levene note: 'choose Variances: Unequal (Welch)'
    ("auto", "no", None, "letters"),          # Welch ANOVA + Games-Howell, letters
    ("parametric", "auto", "mutA", "auto"),   # Dunnett chosen by the user
    ("nonparametric", "auto", None, "all"),   # Kruskal-Wallis chosen by the user
])
def test_zip_report_uses_the_tabs_words(st, dialogs, tmp_path, par, var, cmp_, annot):
    """CT-R2 F13: the ZIP's report_*.md says 'Variances: Unequal (Welch)', 'Compare: vs mutA
    (Dunnett)', 'Test: Non-parametric' -- the tab's control names, never '--equal-var no',
    '`--posthoc dunnett`' or a doubled '(Welch) (Welch)'."""
    _fill(st, THREE)
    st.annot_sel.setCurrentIndex(st.annot_sel.findData(annot))
    st.param_sel.setCurrentIndex(st.param_sel.findData(par))
    st.var_sel.setCurrentIndex(st.var_sel.findData(var))
    if cmp_:
        st.cmp_to_sel.setCurrentIndex(st.cmp_to_sel.findData(cmp_))
    st.analyse_btn.click()
    assert st._last is not None, st.err.text()
    z = _zip(st, dialogs, tmp_path)
    md = z.read("report_diameter_mm.md").decode()
    _scan([md, st.report.toPlainText()], (par, var, cmp_, annot))
    assert "`" not in md.split("## Group summary")[-1].split("|")[0]
    if cmp_:
        assert "Dunnett (each sample vs the control mutA" in md
    if par == "nonparametric":
        assert "Test: Non-parametric" in md
    if var == "no":
        assert "Variances: Unequal (Welch)" in md


@pytest.mark.parametrize("engine,screen", [
    ("If you expect the groups to differ in spread, choose --equal-var no (Welch).",
     "If you expect the groups to differ in spread, choose Variances: Unequal (Welch)."),
    ("choose --equal-var no.", "choose Variances: Unequal (Welch)."),      # after the engine fix
    ("`--posthoc dunnett` was chosen by the user.", "Compare: vs mutA (Dunnett) was chosen by the user."),
    ("`--parametric nonparametric` was chosen by the user.", "Test: Non-parametric was chosen by the user."),
    ("`--equal-var auto`: Levene p = 0.4", "Variances: Auto: Levene p = 0.4"),
    ("Override with `--parametric`.", "Override with the Test control."),
    ("Every pair is in the pairwise table. `--annotate letters` gives a compact letter display, "
     "`--annotate all` every bracket.",
     "Every pair is in the pairwise table. Choose Brackets: Letters for a compact letter display, "
     "or Brackets: All pairs for every bracket."),
    ("Welch ANOVA (Welch) (Welch)", "Welch ANOVA (Welch)"),
])
def test_engine_phrases_become_the_tabs_control_names(engine, screen):
    """CT-R2 F13: whole engine phrases are replaced, longest first; no doubled bracket."""
    assert ST._ui_words(engine, "mutA") == screen


# --------------------------------------------------------------------------- F11 / F12
def test_compare_reference_follows_a_rename(st, dialogs, monkeypatch):
    """CT-R2 F11: renaming the sample chosen in 'Compare: vs X (Dunnett)' used to switch the test
    to All pairs (Tukey) silently. The reference is the sample itself, so it follows the rename."""
    _fill(st, THREE)
    st.cmp_to_sel.setCurrentIndex(st.cmp_to_sel.findData("mutA"))
    st.analyse_btn.click()
    assert st._last[1]["omni"]["posthoc"] == "Dunnett"
    st._select_sample(1)
    monkeypatch.setattr(ST._SampleDialog, "exec",
                        lambda self: (self.name_in.setText("mutA-renamed"), ST.QDialog.Accepted)[1])
    st.edit_btn.click()
    assert st.cmp_to_sel.currentData() == "mutA-renamed"
    assert st.cmp_to_sel.currentText() == "vs mutA-renamed (Dunnett)"
    st.analyse_btn.click()
    assert st._last[1]["omni"]["posthoc"] == "Dunnett"
    assert st._last[1]["omni"]["control"] == "mutA-renamed"
    # removing the reference sample falls back to All pairs
    st._select_sample(1)
    st.remove_btn.click()
    assert st.cmp_to_sel.currentData() is None


def _enabled(combo, data):
    # read from the model's flags (no QStandardItem wrapper left behind; see ST._set_combo_row)
    return ST._combo_row_enabled(combo, combo.findData(data))


def test_dunnett_greys_the_choices_it_cannot_be_combined_with(st, dialogs):
    """CT-R2 F12: with Compare = vs a sample (Dunnett), Variances 'Unequal (Welch)' and Test
    'Non-parametric' are greyed with a tooltip saying why -- and the other way round."""
    _fill(st, THREE)
    st.analyse_btn.click()
    assert _enabled(st.var_sel, "no") and _enabled(st.param_sel, "nonparametric")
    st.cmp_to_sel.setCurrentIndex(st.cmp_to_sel.findData("mutA"))
    assert not _enabled(st.var_sel, "no") and not _enabled(st.param_sel, "nonparametric")
    tip = ST._combo_row_tip(st.var_sel, st.var_sel.findData("no"))
    assert "Dunnett" in tip and "similar variances" in tip
    assert "parametric" in ST._combo_row_tip(st.param_sel, st.param_sel.findData("nonparametric"))
    st.cmp_to_sel.setCurrentIndex(0)                         # All pairs
    assert _enabled(st.var_sel, "no") and _enabled(st.param_sel, "nonparametric")
    st.var_sel.setCurrentIndex(st.var_sel.findData("no"))
    assert not _enabled(st.cmp_to_sel, "mutA")
    assert "Variances: Unequal (Welch)" in ST._combo_row_tip(st.cmp_to_sel, st.cmp_to_sel.findData("mutA"))
    st.var_sel.setCurrentIndex(st.var_sel.findData("auto"))
    st.param_sel.setCurrentIndex(st.param_sel.findData("nonparametric"))
    assert not _enabled(st.cmp_to_sel, "WT")


def test_a_refused_combination_keeps_the_last_good_result(st, dialogs, tmp_path):
    """CT-R2 F12: an engine refusal (reached programmatically, past the greyed item) never wipes
    the previous valid result: chips, figure, tables and exports stay, the message is shown and
    the control is set back, so the ZIP is the result on screen."""
    _fill(st, THREE)
    st.cmp_to_sel.setCurrentIndex(st.cmp_to_sel.findData("mutA"))
    st.analyse_btn.click()
    test, p = st._chips["test"].text(), st._chips["p"].text()
    st.var_sel.setCurrentIndex(st.var_sel.findData("no"))   # Dunnett + Welch: refused
    assert "Analysis failed" in st.err.text() and "previous result stays on screen" in st.err.text()
    assert st._chips["test"].text() == test and st._chips["p"].text() == p
    assert st._last_fig is not None and st.zip_btn.isEnabled() and st.report.toPlainText()
    assert st.var_sel.currentData() == "auto"
    z = _zip(st, dialogs, tmp_path)
    omni = pd.read_csv(io.BytesIO(z.read("omnibus_test_diameter_mm.csv")))
    assert omni["posthoc"][0] == "Dunnett"


# --------------------------------------------------------------------------- F4 / F19 / F16
LONG12 = ["T4 wild-type control #%d" % i if i % 2 else "lambda cI857 mutant line %02d" % i for i in range(12)]


def _twelve(st):
    _fill(st, [(n, "", [1.0 + 0.25 * k, 1.05 + 0.25 * k, 0.95 + 0.25 * k]) for k, n in enumerate(LONG12)], n=12)
    st.fill_sel.setCurrentIndex(st.fill_sel.findData("group"))
    st.width_in.setValue(6.0)
    st.analyse_btn.click()
    assert st._last is not None, st.err.text()


def test_saved_size_is_reported_as_saved(win, st, dialogs, tmp_path):
    """CT-R2 F4 (tab half): a figure that grew (key placed below) is reported at the size it was
    saved at -- in the readout beside Width / Height, the Save figure status and the ZIP
    run_config -- not at the 6.0 x 5.4 in asked for."""
    from PIL import Image
    _twelve(st)
    st.dpi_in.setValue(100)
    dialogs["save"].append((str(tmp_path / "f.png"), "PNG image (*.png)"))
    st.savefig_btn.click()
    w_px, h_px = Image.open(tmp_path / "f.png").size
    w, h = w_px / 100.0, h_px / 100.0
    assert h > 5.2 + 0.3                                    # it did grow (key below; CT-R3 default 5.2 in)
    said = "%.1f × %.1f in" % (w, h)
    msg = _status(win)
    assert said in msg and "taller than the 5.2 in asked for" in msg, msg
    assert said in st.size_lbl.text() and "taller than the 5.2 in asked for" in st.size_lbl.text()
    z = _zip(st, dialogs, tmp_path)
    cfg = json.loads(z.read("run_config_diameter_mm.json"))
    assert abs(cfg["figure_size_in"][0] - w) < 0.011 and abs(cfg["figure_size_in"][1] - h) < 0.011
    assert cfg["figure_size_asked_in"] == [6.0, 5.2]
    png = Image.open(io.BytesIO(z.read("violin_diameter_mm.png"))).size
    assert png == (w_px, h_px)


def _shown(win, qtbot, size):
    win.resize(*size); win.show(); qtbot.waitExposed(win)
    win.tabs.setCurrentIndex(3)
    qtbot.wait(100)


def test_preview_is_the_figure_at_its_size_in_inches(win, st, dialogs, qtbot):
    """CT-R2 F19 (first half): the preview used to be an 8.06 x 5.18 in figure (canvas at 96 px
    per inch, figure at 100 dpi). It is now the chosen size in inches, scaled as a whole to fit
    the panel, so text has the saved file's proportion to the plot."""
    _shown(win, qtbot, (1320, 880))
    _fill(st, THREE)
    st.analyse_btn.click()
    qtbot.wait(100)
    fig = st._last_fig
    assert np.allclose(fig.get_size_inches(), [8.0, 5.2], atol=0.011)   # CT-R3 default
    assert abs(st.canvas.width() / st.canvas.height() - 8.0 / 5.2) < 0.01
    st.width_in.setValue(16.0)                               # wider than the panel: scaled down
    win.resize(900, 600)
    qtbot.wait(200)
    fig = st._last_fig
    assert np.allclose(fig.get_size_inches(), [16.0, 5.2], atol=0.02)
    sa = st._scroll_area()
    assert st.canvas.width() <= sa.viewport().width()
    assert abs(st.canvas.width() / st.canvas.height() - 16.0 / 5.2) < 0.01
    assert sa.horizontalScrollBar().maximum() == 0


@pytest.mark.parametrize("size", [(1024, 700), (900, 600)])
def test_no_button_off_screen_in_a_narrow_window(win, st, dialogs, qtbot, size):
    """CT-R2 F16: at 1024x700 and 900x600 the tab needs no horizontal scrolling and every button
    is on screen (the Analyze row, the compile row, the export bar and Customize wrap)."""
    from PySide6.QtWidgets import QPushButton, QToolButton
    _shown(win, qtbot, size)
    _twelve(st)
    qtbot.wait(200)
    sa = st._scroll_area()
    assert sa.horizontalScrollBar().maximum() == 0
    vw = sa.viewport().width()
    for b in st.findChildren(QPushButton) + st.findChildren(QToolButton):
        if b.isVisibleTo(st) and b.window() is win:
            right = b.mapTo(st, b.rect().topRight()).x()
            assert right <= vw, (b.text(), right, vw)
    assert st.assign_btn.text() == "Import && assign…"     # shows 'Import & assign…'


# --------------------------------------------------------------------------- F17 / F18 / F20
def test_validate_clears_results_at_the_start_of_every_run(win, dialogs, tmp_path):
    """CT-R2 F17: a run on a folder without label files used to leave the previous run's tables
    and status ('Scored 2 plates x 1 engine') beside the new folder."""
    vt = next(win.tabs.widget(i).widget() for i in range(win.tabs.count())
              if win.tabs.tabText(i).strip() == "Validate")
    vt.mode_model.set_dataframe(pd.DataFrame({"engine": ["current"], "F1": [0.9]}))     # an earlier run
    vt.plate_model.set_dataframe(pd.DataFrame({"plate": ["a", "b"], "F1": [0.9, 0.8]}))
    vt.status.setText("Scored 2 plates x 1 engine.")
    vt.sentence.setText("Detection was validated …")
    vt._res = {"n_label_files": 2}
    vt.save_btn.setEnabled(True)
    empty = tmp_path / "empty"; empty.mkdir()
    vt.labels.setText(str(empty))
    vt.run_btn.click()
    assert any(k == "warning" for k, _ in dialogs["seen"])
    assert vt.mode_model.rowCount() == 0 and vt.plate_model.rowCount() == 0
    assert "Scored" not in vt.status.text() and "No label files" in vt.status.text()
    assert vt.sentence.text() == "" and not vt.save_btn.isEnabled() and vt._res is None


def test_analyze_guide_link_opens_the_analyze_statistics(st, dialogs):
    """CT-R2 F18: the 'plain-language guide' link opened the agreement-statistics guide
    (Bland-Altman, ICC). It opens the section that explains how the Analyze test is chosen."""
    st.learn_lbl.linkActivated.emit("#stats")
    v = st._guide_viewer
    try:
        assert v._path.endswith(os.path.join("plaque_stats", "README.md"))
        text = v.browser.toPlainText()
        for word in ("experimental unit", "Welch", "ANOVA", "Tukey", "Games"):
            assert word in text, word
        assert "STATS_EXPLAINED" not in v._path
        cur = v.browser.textCursor().block().text()
        assert cur.startswith("4. The statistics")              # scrolled to the section
    finally:
        v.close()


def test_fiji_message_names_the_blank_first_column(tmp_path):
    """CT-R2 F20: '(found: , Area)' -- Fiji's row-number column has a blank header."""
    from app import fiji_match
    f = tmp_path / "r.csv"
    f.write_text(" ,Area\n1,12.5\n2,13.0\n")
    with pytest.raises(ValueError) as e:
        fiji_match.load_fiji_results(str(f))
    assert "(found: (unnamed column), Area)" in str(e.value)


def test_area_only_file_is_not_offered_area_as_the_diameter(st, dialogs, tmp_path):
    """CT-R2 F20: an area-only CSV's AREA_MM2 was offered in 'Which column is the diameter?';
    a refused file's message has no '. —' double punctuation."""
    _fill(st, [("WT", "", [])])
    st._select_sample(0)
    a = tmp_path / "area_only.csv"; a.write_text("INDEX_COL,AREA_MM2\n1,2.5\n2,3.1\n")
    j = tmp_path / "data.json"; j.write_text('{"DIAMETER_MM": [1, 2]}\n')
    dialogs["openN"].append(([str(a), str(j)], ""))
    st.add_csv_btn.click()
    assert all("AREA_MM2" not in o for o in dialogs["offered"])
    assert ". —" not in st.err.text() and "JSON, not a CSV table. Skipped." in st.err.text()


def test_no_combo_item_wrapper_outlives_its_use(st, dialogs):
    """CI 2026-11: greying combo entries through QStandardItem wrappers left them in shiboken's
    map; after the window went away a new QAction at the same address came back as the stale
    QStandardItem and building the next MainWindow failed ("'QStandardItem' object has no
    attribute 'connect'"). After every control sync no QStandardItem wrapper may remain."""
    import gc
    import shiboken6
    from PySide6.QtGui import QStandardItem
    _fill(st, THREE)
    st.analyse_btn.click()
    st.cmp_to_sel.setCurrentIndex(st.cmp_to_sel.findData("mutA"))
    st.cmp_to_sel.setCurrentIndex(0)
    st.var_sel.setCurrentIndex(st.var_sel.findData("no"))
    st.center_sel.setCurrentIndex(st.center_sel.findData("median"))
    gc.collect()
    assert not [w for w in shiboken6.getAllValidWrappers() if isinstance(w, QStandardItem)]
    assert not _enabled(st.cmp_to_sel, "mutA") and not _enabled(st.error_sel, "sd")
