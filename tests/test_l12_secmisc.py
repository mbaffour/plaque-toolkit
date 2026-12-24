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
