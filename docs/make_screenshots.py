"""Regenerate docs/atlas_img/ from the real widgets, off screen, using only the shipped example
(sample.tif), the bundled Test_plates and the built-in agreement example.

    python docs/make_screenshots.py [OUT_DIR]        (default: docs/atlas_img)

Nothing of the person running it is shown: no remembered settings are read and the photos are
copied to a temporary folder that is opened by a relative name. Look at every picture before
committing it: the row numbers of the Fiji agreement preview draw clipped off screen.
"""
import glob
import os
import shutil
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = "1.25"          # 1400 x 844 window -> 1750 x 1055 pixels
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "atlas_img"))


def main():
    from PySide6.QtCore import QThreadPool
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtWidgets import QApplication
    from app import engine_api, style
    from app.ui import MainWindow

    app = QApplication.instance() or QApplication([])
    for path in ("/System/Library/Fonts/Supplemental/Arial.ttf", "C:/Windows/Fonts/segoeui.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(path):
            families = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(path))
            app.setFont(QFont(families[0], 10))
            break
    app.setStyleSheet(style.get_stylesheet("light"))
    os.makedirs(OUT, exist_ok=True)

    win = None

    def settle():
        for _ in range(8):
            app.processEvents()
            QThreadPool.globalInstance().waitForDone(60000)
            if win is not None:                 # the app's own pool: the background Small check
                win.pool.waitForDone(60000)
        app.processEvents()

    def save(widget, name):
        settle()
        assert widget.grab().save(os.path.join(OUT, name)), name
        print("wrote", name)

    old = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            shutil.copy(engine_api.resource_path("sample.tif"), "sample.tif")
            os.mkdir("example_plates")
            for p in sorted(glob.glob(os.path.join(ROOT, "Test_plates", "large", "*.tif")))[:3]:
                shutil.copy(p, "example_plates")

            win = MainWindow()                  # no settings store: first-launch values
            win.resize(1400, 844)
            win.show()
            measure = win.measure_tab
            save(win, "measure_empty.png")

            measure.image_path = "sample.tif"
            measure.on_detected(engine_api.detect_single("sample.tif", plate_mm=100))
            save(win, "measure_full.png")
            save(measure.summary_card, "summary_card.png")
            save(measure.table, "results_table.png")
            save(measure.editor, "editor.png")

            def show(tab):
                for i in range(win.tabs.count()):
                    if win.tabs.tabText(i).strip() == tab:
                        win.tabs.setCurrentIndex(i)
                        return win.tabs.widget(i)
                raise LookupError(tab)

            show("Batch")
            batch = win.batch_tab
            batch.folder.setText("example_plates")
            batch._run()
            while batch.busy:
                settle()
            save(win, "batch.png")

            show("Compare turbidity")
            save(win, "compare.png")
            show("Validate")
            save(win, "validate.png")
            show("About")
            save(win, "about.png")
            show("Fiji agreement")
            win.agreement_tab._example()
            save(win, "fiji_agreement.png")
            win.close()
        finally:
            os.chdir(old)


if __name__ == "__main__":
    main()
