"""Regressions for what the December 2026 verification wave found (keys V-<lane>-n are those of
_research/loop-2026-12/reports/verify-*.md)."""
import os
import subprocess
import sys

import pandas as pd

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
