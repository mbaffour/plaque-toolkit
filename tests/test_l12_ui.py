"""L12 (December 2026 loop), lane ui: the main window's Measure, Batch and Compare tabs.

Real widgets on the offscreen platform; every modal dialog is replaced. Finding keys are those of
the loop's reviewer reports (UX-U1, ROB-F7, ...)."""
import os
import shutil
import sys

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QLocale, Qt                                      # noqa: E402
from PySide6.QtTest import QTest                                   # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox   # noqa: E402

from app import engine_api, style                                  # noqa: E402
from app import ui as appui                                        # noqa: E402

TIMEOUT = 120_000
PLATE_6 = os.path.join(ROOT, "Test_plates", "large", "Plate_6.tif")


@pytest.fixture(autouse=True)
def _legend_key_as_package():
    """As in test_ct_r1_measure.py: other test files put plaque_stats/ itself on sys.path, which
    hides the package the app imports legend_key from. Undone for these tests."""
    def ours(k):
        return k == "plaque_stats" or k.startswith("plaque_stats.") or k == "legend_key"
    path, mods = list(sys.path), {k: v for k, v in sys.modules.items() if ours(k)}
    for k in mods:
        del sys.modules[k]
    sys.path[:] = [ROOT] + [p for p in sys.path if os.path.abspath(p) not in (
        ROOT, os.path.join(ROOT, "plaque_stats"), os.path.join(ROOT, "plaque_stats", "agreement"))]
    yield
    for k in [k for k in sys.modules if ours(k)]:
        del sys.modules[k]
    sys.modules.update(mods)
    sys.path[:] = path


class Dialogs:
    def __init__(self):
        self.seen = []                          # (kind, title, text)
        self.question = QMessageBox.Discard
        self.buttons = None
        self.open_path = ""
        self.folder = ""

    def of(self, kind):
        return [d for d in self.seen if d[0] == kind]


@pytest.fixture
def dialogs(monkeypatch):
    d = Dialogs()
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, _n=name, **k: d.seen.append((_n, a[1], a[2])) or QMessageBox.Ok))

    def question(*a, **k):
        d.seen.append(("question", a[1], a[2]))
        d.buttons = a[3]
        return d.question
    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (d.open_path, "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: d.folder))
    return d


@pytest.fixture
def window(qtbot, dialogs):
    win = appui.MainWindow()
    qtbot.addWidget(win)
    win.show()
    win.resize(1320, 880)
    qtbot.wait(50)
    return win


@pytest.fixture
def themed(qapp):
    """The app's real stylesheet (launch() applies it), so what is drawn is what users see."""
    old = qapp.styleSheet()
    qapp.setStyleSheet(style.get_stylesheet("light"))
    yield
    qapp.setStyleSheet(old)


def _tab(window, cls):
    return window.findChild(cls)


def _copy(src, folder, name=None):
    folder.mkdir(parents=True, exist_ok=True)
    return shutil.copy(str(src), str(folder / (name or os.path.basename(str(src)))))


def _mode_index(key):
    return [k for _l, k, _h in appui.MODES].index(key)


def _open(window, qtbot, dialogs, path, scale=None):
    tab = window.measure_tab
    tab.mode.setCurrentIndex(_mode_index("current"))
    if scale:
        tab.scale_box.set_scale(scale)
    dialogs.open_path = str(path)
    tab.open_btn.click()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    return tab


# =========================================================================== UX-U1
def _edited(window, qtbot, dialogs, tmp_path, plate):
    tab = _open(window, qtbot, dialogs, _copy(plate, tmp_path / "a"))
    ed = tab.editor
    ed.select_uids([ed.plaques[0]["_uid"]])
    ed._remove_selected()
    assert ed.dirty
    dialogs.seen.clear()
    return tab


def _saved_csv(tmp_path):
    return tmp_path / "a" / "out" / "data-green-neutral_plate.csv"


def test_u1_close_cancel_keeps_the_window_and_the_edits(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    n = len(tab.editor.plaques)
    dialogs.question = QMessageBox.Cancel
    assert window.close() is False and window.isVisible()
    assert [d[1] for d in dialogs.of("question")] == ["Unsaved edits"]
    assert dialogs.of("question")[0][2].startswith("neutral_plate.tif has unsaved edits")
    assert dialogs.buttons == QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
    assert len(tab.editor.plaques) == n and tab.editor.dirty
    assert not _saved_csv(tmp_path).exists()


def test_u1_close_save_writes_the_edited_plate_then_closes(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    n = len(tab.editor.plaques)
    dialogs.question = QMessageBox.Save
    assert window.close() is True and not window.isVisible()
    assert len(_saved_csv(tmp_path).read_text().strip().splitlines()) == n + 1


def test_u1_close_discard_closes_without_writing(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    dialogs.question = QMessageBox.Discard
    assert window.close() is True
    assert not _saved_csv(tmp_path).exists()


def test_u1_a_failed_save_keeps_the_window_open(window, qtbot, dialogs, tmp_path, neutral_plate_tif, monkeypatch):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)

    def boom(*a, **k):
        raise OSError("disk full")
    # the write itself: L12 SP-3 runs the editor's save on a copy, in a worker
    monkeypatch.setattr("plaque_gui.save_results", boom)
    dialogs.question = QMessageBox.Save
    assert window.close() is False and window.isVisible() and tab.editor.dirty
    box, = [b for b in tab.findChildren(QMessageBox) if b.isVisible()]          # V-desktop-3
    assert "there is no room left there (disk full)" in box.text()
    assert "OSError: disk full" in box.detailedText()


def test_u1_nothing_unsaved_closes_without_a_question(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    tab.save()
    assert ("information", "Saved") in [d[:2] for d in dialogs.seen]
    dialogs.seen.clear()
    assert window.close() is True and dialogs.seen == []


def test_u1_opening_another_image_offers_save_too(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _edited(window, qtbot, dialogs, tmp_path, neutral_plate_tif)
    ed = tab.editor
    other = _copy(neutral_plate_tif, tmp_path / "b", "other.tif")
    dialogs.question = QMessageBox.Cancel
    _open(window, qtbot, dialogs, other)
    assert tab.editor is ed and ed.dirty
    dialogs.question = QMessageBox.Save
    _open(window, qtbot, dialogs, other)
    assert _saved_csv(tmp_path).exists() and tab.image_path == other and not tab.editor.dirty


# =========================================================================== UX-U11
def _run_batch(window, qtbot, folder, scale=None):
    tab = _tab(window, appui.BatchTab)
    window.tabs.setCurrentIndex(1)
    tab.folder.setText(str(folder))
    if scale:
        tab.scale_box.set_scale(scale)
    tab._run()
    qtbot.waitUntil(lambda: tab.run_btn.isEnabled(), timeout=TIMEOUT)
    return tab


def _select(tab, image):
    images = list(tab.model.dataframe()["image"])
    tab.table.selectRow(tab.proxy.mapFromSource(tab.model.index(images.index(image), 0)).row())


def test_u11_batch_key_row_is_the_key_of_the_annotated_images(window, qtbot, dialogs, tmp_path,
                                                              neutral_plate_tif, blank_plate_png):
    """Text and saved files on the tab = the files the batch wrote beside each annotated image,
    on a real plate with several outline classes."""
    src = tmp_path / "in"
    _copy(PLATE_6, src)
    _copy(neutral_plate_tif, src)
    _copy(blank_plate_png, src)
    tab = _tab(window, appui.BatchTab)
    assert not tab.key_btn.isEnabled() and tab.key_text.text() == ""
    _run_batch(window, qtbot, src, scale="auto")
    out = src / "out_batch"

    def beside(stem, end):
        return (out / stem / ("out_%s_legend_%s" % (stem, end)))
    all_text = tab.key_text.text()
    assert tab.key_cap.text() == "Legend text (all plates)" and tab.key_btn.isEnabled()
    _select(tab, "Plate_6.tif")
    assert tab.key_cap.text() == "Legend text (selected plate)"
    assert tab.key_text.text() == beside("Plate_6", "text.txt").read_text(encoding="utf-8").strip()
    assert "size not used" in tab.key_text.text()
    for clause in tab.key_text.text().rstrip(".").split("; "):
        assert clause in all_text
    dest = tmp_path / "keys"
    dest.mkdir()
    dialogs.folder = str(dest)
    tab.key_btn.click()
    assert sorted(os.listdir(dest)) == ["out_Plate_6_legend_key.png", "out_Plate_6_legend_key.tif",
                                        "out_Plate_6_legend_text.txt"]
    assert (dest / "out_Plate_6_legend_key.png").read_bytes() == beside("Plate_6", "key.png").read_bytes()
    # a plate without plaques has nothing to key
    _select(tab, "blank_plate.png")
    assert tab.key_text.text() == "" and not tab.key_btn.isEnabled()
    # nothing selected: every plate + one key for the run
    tab.table.clearSelection()
    assert tab.key_text.text() == all_text
    tab.key_btn.click()
    names = set(os.listdir(dest))
    assert {"batch_legend_key.png", "batch_legend_key.svg", "batch_legend_key.pdf",
            "out_neutral_plate_legend_key.png"} <= names
    assert not [n for n in names if "blank" in n]
    assert (dest / "batch_legend_text.txt").read_text(encoding="utf-8").strip() == all_text
    tab.key_copy.click()
    assert QApplication.clipboard().text() == all_text


def test_u11_the_batch_key_never_outlives_its_run(window, qtbot, dialogs, tmp_path, neutral_plate_tif,
                                                  monkeypatch):
    _copy(neutral_plate_tif, tmp_path / "in")
    tab = _run_batch(window, qtbot, tmp_path / "in")
    assert tab.key_text.text().startswith("auto-detected (green")

    def boom(*a, **k):
        raise RuntimeError("no")
    monkeypatch.setattr(appui.batch_measure, "batch_measure", boom)
    tab._run()
    assert tab.key_text.text() == "" and not tab.key_btn.isEnabled()
    qtbot.waitUntil(lambda: tab.run_btn.isEnabled(), timeout=TIMEOUT)
    assert tab.key_text.text() == "" and not tab.key_btn.isEnabled()


def test_u11_key_switch_default_per_tab_and_choice_is_remembered(window, qtbot, dialogs, tmp_path,
                                                                 neutral_plate_tif):
    # figure tabs start with the key on the figure; the two plate-photo tabs start with it off
    # (the pre-existing defaults: flipping them is the owner's decision)
    assert _tab(window, appui.CompareTab).key_cb.isChecked()
    assert _tab(window, appui.AgreementTab).key_cb.isChecked()
    assert window.study_tab.legend_cb.isChecked()
    assert not _tab(window, appui.BatchTab).key_cb.isChecked()
    tab = _open(window, qtbot, dialogs, _copy(neutral_plate_tif, tmp_path / "a"))
    assert not tab.editor.key_cb.isChecked() and not tab.editor.key_on_figure
    assert tab.editor._key_item is None and not tab.editor.dirty
    tab.editor.key_cb.setChecked(True)             # the user's choice ...
    assert tab.editor._key_item is not None
    tab.redetect_btn.click()
    qtbot.waitUntil(lambda: not tab.busy, timeout=TIMEOUT)
    assert tab.editor.key_cb.isChecked() and tab.editor._key_item is not None   # ... is kept


# =========================================================================== UX-U6, UX-U9
def _cell_pixel(tab, row, column):
    """Colour actually drawn in the top-left corner of a cell (clear of its text)."""
    from PySide6.QtCore import QPoint
    ix = tab.proxy.mapFromSource(tab.model.index(row, column))
    tab.table.scrollTo(ix)
    img = tab.table.viewport().grab().toImage()
    k = img.devicePixelRatio()
    at = (tab.table.visualRect(ix).topLeft() + QPoint(3, 3)) * k
    return ix.row(), img.pixelColor(at)


def test_u6_flagged_rows_are_tinted_on_screen_under_the_app_stylesheet(themed, window, qtbot, dialogs, tmp_path):
    tab = _open(window, qtbot, dialogs, _copy(PLATE_6, tmp_path / "a"), scale="auto")
    flags = list(tab.model.dataframe()["QC_FLAG"])
    ok = [i for i, f in enumerate(flags) if f == "OK"][:2]
    bad = [i for i, f in enumerate(flags) if f != "OK"][:2]
    for i in ok:
        c = _cell_pixel(tab, i, 0)[1]
        assert c.blue() >= c.red() - 2, (i, c.name())               # white / cool grey row
    for i in bad:
        c = _cell_pixel(tab, i, 0)[1]
        assert c.red() - c.blue() > 40, (i, c.name())               # amber
    # selecting the row still shows the selection colour
    row, _c = _cell_pixel(tab, bad[0], 0)
    tab.table.selectRow(row)
    assert _cell_pixel(tab, bad[0], 0)[1].name() == style.LIGHT["accent_soft"]


def test_u9_diameter_is_visible_without_scrolling(themed, window, qtbot, dialogs, tmp_path):
    tab = _open(window, qtbot, dialogs, _copy(PLATE_6, tmp_path / "a"), scale="auto")
    cols = list(tab.model.dataframe().columns)
    hdr, width = tab.table.horizontalHeader(), tab.table.viewport().width()

    def shown():
        return [cols[hdr.logicalIndex(v)] for v in range(hdr.count())]
    assert shown()[:4] == ["INDEX", "DIAMETER_MM", "QC_FLAG", "AREA_MM2"]
    for c in ("DIAMETER_MM", "QC_FLAG"):
        i = cols.index(c)
        assert hdr.sectionViewportPosition(i) + hdr.sectionSize(i) <= width, c
    # display only: the data, and what Copy puts on the clipboard, keep the CSV column order
    assert cols[:5] == ["INDEX", "AREA_PXL", "DIAMETER_PXL", "AREA_MM2", "DIAMETER_MM"]
    assert tab.table.selection_tsv(all_rows=True)[0].splitlines()[0].split("\t") == cols
    # no mm scale: the pixel diameter leads
    tab.editor.plate = None
    tab.editor.ppm = None
    tab.editor._sync_det()
    tab.refresh_table()
    assert shown()[:4] == ["INDEX", "DIAMETER_PXL", "QC_FLAG", "AREA_PXL"]


# =========================================================================== UX-U7
def _contrast(a, b):
    def lum(h):
        v = [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_u7_one_short_warning_the_rest_behind_more(themed, window, qtbot, dialogs, tmp_path):
    tab = _open(window, qtbot, dialogs, _copy(PLATE_6, tmp_path / "a"), scale="auto")
    assert tab.flag_head.text() == "⚠ Plaques wider than about 135 px may be outlined at their dark centre."
    assert tab.flag_head.isVisible() and not tab.flag_label.isVisible()
    assert tab.flag_more.isVisible() and tab.flag_more.text() == "2 more ▾"
    closed = tab.summary_card.sizeHint().height()
    tab.flag_more.click()
    lines = tab.flag_label.text().split("\n")
    assert tab.flag_label.isVisible() and tab.flag_more.text() == "Less ▴" and len(lines) == 3
    assert lines[0].startswith("⚠ Plaques wider than about 135 px (6.4 mm") and "161 px" in lines[0]
    assert lines[1].startswith("Sizes from 62 of 89 plaques (")
    assert lines[2].startswith("Edges: 48 auto (standard pass)")
    tab.flag_more.click()
    assert not tab.flag_label.isVisible() and tab.summary_card.sizeHint().height() == closed
    assert _contrast(tab.flag_head.palette().windowText().color().name(), style.LIGHT["surface"]) >= 4.5
    # it follows View > Text size
    small = tab.flag_head.fontInfo().pixelSize()
    window._set_text_scale(1.4)
    assert tab.flag_head.fontInfo().pixelSize() > small


def test_u7_the_missing_scale_comes_before_everything_else(window, qtbot, dialogs, tmp_path):
    tab = _open(window, qtbot, dialogs, _copy(PLATE_6, tmp_path / "a"), scale="auto")
    tab.editor.plate = None
    tab.editor.ppm = None
    tab.editor._sync_det()
    tab.refresh_table()
    assert tab.flag_head.text() == "⚠ No dish found: sizes are in pixels only."


def test_u7_a_clean_plate_has_no_flag_line(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _open(window, qtbot, dialogs, _copy(neutral_plate_tif, tmp_path / "a"), scale="standard")
    tab._set_flags([])
    assert not tab.flag_head.isVisible() and not tab.flag_more.isVisible() and not tab.flag_label.isVisible()
    tab._set_flags([(tab._INFO, "1 detection outside the dish was left out.", None)])
    assert tab.flag_head.text() == "1 detection outside the dish was left out."
    assert not tab.flag_more.isVisible()                    # nothing more to show


# =========================================================================== UX-U10, ROB-F16, SEC-S14
def _box(parent):
    boxes = [b for b in parent.findChildren(QMessageBox) if b.isVisible()]
    assert len(boxes) == 1
    return boxes[0]


def test_u10_a_damaged_image_is_one_sentence_with_the_traceback_behind_details(window, qtbot, dialogs, tmp_path):
    name = '<img src="x.png">bad.tif'
    (tmp_path / name).write_bytes(b"not an image")
    tab = _open(window, qtbot, dialogs, tmp_path / name)
    want = (name + " could not be opened: it is not a readable image (the file may be empty or damaged). "
            "Open the original photo, or export it again as TIFF, PNG or JPEG.")
    box = _box(tab)
    assert box.text() == want and box.textFormat() == Qt.PlainText
    assert "Traceback" in box.detailedText() and "Traceback" not in box.text()
    box.close()
    # the drop area says it too and keeps its instructions
    assert tab.placeholder.text().startswith(want) and tab._DROP_TEXT in tab.placeholder.text()
    assert tab.placeholder.textFormat() == Qt.PlainText
    assert dialogs.of("critical") == []


def test_f16_causes_we_know_are_explained_and_others_do_not_show_exception_text():
    from app import messages
    tb = "\n\nTraceback (most recent call last):\n  File x\n"
    text, det = messages.image_error("[Errno 2] No such file or directory: '/a/b.tif'" + tb, "/a/b.tif")
    assert text.startswith("b.tif could not be opened: the file is no longer there.") and "Traceback" in det
    text, det = messages.image_error("index 3 is out of bounds" + tb, "/a/b.tif")
    assert "index 3" not in text and text.startswith("b.tif could not be measured") and "index 3" in det
    # a reason the engine wrote for the user is shown as it is, with nothing hidden
    assert messages.image_error("The dish size must be positive.", "/a/b.tif") == ("The dish size must be positive.", "")
    text, det = messages.job_error("[Errno 13] Permission denied: '/v/out_batch'" + tb, "The batch")
    assert text.startswith("The batch could not finish: the app may not read or write in that folder.")


def test_s14_file_names_are_never_rich_text(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    from app import messages
    assert messages.plain("Plate_6.tif\nline 2") == "Plate_6.tif\nline 2"
    assert "&lt;img" in messages.plain("<img src=x>") and "<img" not in messages.plain("<img src=x>")
    tab = _open(window, qtbot, dialogs, _copy(neutral_plate_tif, tmp_path / "a", "<b>x<b>.tif"))
    assert "<b>x<b>.tif" in tab.img_info.text() and tab.img_info.textFormat() == Qt.PlainText
    assert "<b>" not in tab.img_info.toolTip() and "<b>" not in tab.params_summary.toolTip()
    tab.editor.dirty = True
    dialogs.question = QMessageBox.Cancel
    assert tab._confirm_discard("Re-detect") is False
    assert "&lt;b&gt;x&lt;b&gt;.tif has unsaved edits" in dialogs.of("question")[0][2]
    for lab in (_tab(window, appui.BatchTab).status, _tab(window, appui.CompareTab).qc):
        assert lab.textFormat() == Qt.PlainText


# =========================================================================== ROB-F7
def _type(box, text, enter=True):
    edit = box.lineEdit()
    edit.selectAll()
    QTest.keyClicks(edit, text)
    if enter:
        QTest.keyClick(edit, Qt.Key_Return)


@pytest.mark.parametrize("cls", [appui.MeasureTab, appui.BatchTab, appui.CompareTab])
def test_f7_dish_box_never_drops_what_was_typed(window, qtbot, cls):
    box = _tab(window, cls).plate
    assert box.value() == 100 and box.hint.isHidden()              # default unchanged
    for typed, value in (("85", 85.0), ("92,5", 92.5), ("92.5", 92.5), ("0", 0.0), ("90 mm", 90.0)):
        _type(box, typed)
        assert box.value() == value, typed
        assert box.hint.isHidden(), typed
    # a decimal comma is a decimal comma (was 95 mm), and an unusual size is only questioned
    _type(box, "9,5")
    assert box.value() == 9.5
    assert box.hint.text() == "A dish of 9.5 mm is unusual (most are 30 to 200 mm): check the number."
    assert not box.hint.isHidden()
    _type(box, "90")
    assert box.value() == 90 and box.hint.isHidden()
    # too large: the whole entry is refused and said so (was 90 and 123 mm)
    for typed in ("9000", "12345"):
        _type(box, typed, enter=False)
        assert box.value() == 90 and box.lineEdit().text().startswith(typed)   # nothing half-applied
        QTest.keyClick(box.lineEdit(), Qt.Key_Return)
        assert box.value() == 90 and box.text().startswith("90")
        assert box.hint.text() == ("%s mm is more than 500 mm, so it was not used: the dish size is "
                                   "still 90 mm." % typed)
    box.setValue(100)
    assert box.hint.isHidden()
    _type(box, "85.256")
    want = 85.3 if box.decimals() == 1 else 85.26
    assert box.value() == want and box.hint.text() == "85.256 mm was rounded to %g mm." % want
    # a computer set to a decimal comma: both marks still work
    box.setLocale(QLocale(QLocale.German))
    for typed, value in (("9.5", 9.5), ("92,5", 92.5)):
        _type(box, typed)
        assert box.value() == value and box.text().startswith(str(value).replace(".", ","))
    # the arrows, and an emptied box, behave as before
    box.stepUp()
    assert box.value() == 93.5
    _type(box, "")
    QTest.keyClick(box.lineEdit(), Qt.Key_Backspace)
    QTest.keyClick(box.lineEdit(), Qt.Key_Return)
    assert box.value() == 93.5


def test_f7_the_plate_on_screen_follows_the_box(window, qtbot, dialogs, tmp_path, neutral_plate_tif):
    tab = _open(window, qtbot, dialogs, _copy(neutral_plate_tif, tmp_path / "a"))
    ppm = tab.editor.ppm
    _type(tab.plate, "9000")
    assert tab.plate.value() == 100 and tab.editor.ppm == pytest.approx(ppm)
    _type(tab.plate, "50,0")
    assert tab.editor.ppm == pytest.approx(ppm / 2)


# =========================================================================== UX-U14, UX-U13, ACC-10
def _qc(**kw):
    import pandas as pd
    base = dict(PLATE="A_1", PHAGE="A", DISH_FOUND=True, N_PLAQUES=12, ILLUM_CV=0.05,
                ABSOLUTE_OD=True, POLARITY_OK=True)
    return pd.DataFrame([dict(base, **kw), dict(base, PLATE="A_2", N_PLAQUES=80)])


def test_u14_qc_passed_says_what_was_checked():
    note = appui.compare_qc_note(_qc(), titer=True)
    assert ("✓ QC passed on every photo: dish found, plaques found, even lighting, polarity (plaques "
            "not darker than the lawn). The counts themselves are not judged.") in note
    assert "Counts outside 30–300 make PFU/mL uncertain: A_1." in note
    # only what was measured is claimed
    note = appui.compare_qc_note(_qc(ILLUM_CV=None, ABSOLUTE_OD=False))
    assert "even lighting" not in note and "only where the blank was applied" in note
    assert "Counts outside" not in note                     # no titer, no PFU/mL to doubt
    assert "QC passed" not in appui.compare_qc_note(_qc(DISH_FOUND=False), titer=True)


def test_u13_the_save_button_names_its_files_and_the_other_buttons(window, qtbot, dialogs, tmp_path,
                                                                   neutral_plate_tif):
    tab = _open(window, qtbot, dialogs, _copy(neutral_plate_tif, tmp_path / "a"))
    tip = tab.save_btn.toolTip()
    out = tmp_path / "a" / "out"
    tab.save_btn.click()
    first = set(os.listdir(out))
    tab.editor.export_all()
    second = set(os.listdir(out)) - first
    assert {"data-green-neutral_plate.csv", "out_neutral_plate.tif"} <= first
    assert {"data_neutral_plate.csv", "figure_neutral_plate.png"} <= second
    for name in ("data-green-<name>.csv", "out_<name>", "data_<name>.csv", "figure_<name>.png"):
        assert name in tip


def test_acc10_published_says_how_its_diameter_is_derived(window):
    import plaque_gui as pgui
    from PySide6.QtWidgets import QLabel
    import math
    published = appui.MODES[_mode_index("published")][2]
    assert "each diameter is worked out from the area rounded to 2 decimals" in published
    assert "area rounded to 2 decimals" in window.about_tab.findChild(QLabel, "AboutBody").text()
    _px, area, dia = pgui.measure(60.0, 0.0412, published=True)          # and that is what it does
    assert dia == pytest.approx(2 * math.sqrt(round(area, 2) / math.pi)) and round(area, 2) != area
