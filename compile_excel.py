"""Compile every per-photo PST result into ONE Excel workbook.

Sheets:
  - Summary (per photo)   one row per photo: normal & sensitive counts + median/mean Ø, dish info
  - Stats (per sample)    one row per sample: plate-level mean +/- SD of count & diameter (n=plates;
                          N_PLATES_SIZED_<mode> = plates behind the diameter columns)
  - Normal - all plaques  every plaque (validated -small gate), long format
  - Sensitive - all plaques  every plaque (sensitive mode), long format

Usage: python compile_excel.py [--root "Plaques to measure"] [--out Plaque_data_compiled.xlsx]
"""
import argparse, os, glob
import numpy as np
import pandas as pd
from label_store import csv_name
try:
    import openpyxl  # noqa: F401  (pandas needs it to write .xlsx)
except ImportError:
    raise SystemExit("compile_excel.py needs openpyxl to write the workbook: "
                     "pip install openpyxl   (it is in requirements.txt)")

try:
    import plaque_qc                        # the ONE size rule (size_ok); CT-R2 detection N1
except Exception:                           # pragma: no cover - a standalone copy of this script
    plaque_qc = None

MODES = ["normal", "sensitive"]
# Default sample order (the author's own strains); override with --order (PT-22).
ORDER = ["WT", "2-4", "DTR", "G12E", "I70T", "T65I", "T71A"]


def sample_key(s):
    return (ORDER.index(s) if s in ORDER else len(ORDER), s)


# L12 SEC-S2: Excel reads a cell that starts with one of these as a formula (or may, on re-entry)
_FORMULA_START = ("=", "+", "-", "@")


def _text_stays_text(ws):
    """Sample, folder and file names (and column names from the per-plate CSVs) are TEXT. Mark
    any that start like a formula as a quoted string; the value itself is unchanged and numbers
    are never touched."""
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str) and c.value.startswith(_FORMULA_START):
                c.data_type = "s"
                c.quotePrefix = True


def main():
    global ORDER
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="Plaques to measure")
    ap.add_argument("--out", default="Plaque_data_compiled.xlsx")
    ap.add_argument("--order", default=None, help="comma-separated sample order for the x-axis / sheet order, e.g. 'WT,2-4,DTR' (default: %s; samples not listed follow, sorted)" % ",".join(ORDER))
    a = ap.parse_args()
    if a.order:
        ORDER = [s.strip() for s in a.order.split(",") if s.strip()]
    # CT-R3 F7: a relative --root is a folder of the CURRENT directory, as for any command (it
    # was looked for next to this program, so "--root mydata" failed from the data's folder)
    root = os.path.abspath(a.root)
    if not os.path.isdir(root):
        raise SystemExit("No folder %s: give --root the folder that holds <SAMPLE>/<photo>/"
                         "<photo>_normal.csv (a relative path is read from the current folder, %s)."
                         % (root, os.getcwd()))

    # optional dish info from SUMMARY.csv
    dish = {}
    sump = os.path.join(root, "SUMMARY.csv")
    if os.path.exists(sump):
        sdf = pd.read_csv(sump)
        for _, r in sdf.iterrows():
            # L12 docs4: measure_samples.py writes a name like +S as '+S (formula guard); the
            # folders on disk carry the plain name
            key = (csv_name(str(r.get("sample"))), os.path.splitext(csv_name(str(r.get("photo"))))[0])
            dish[key] = dict(dish_diam_px=r.get("dish_diam_px"),
                             dish_axis_ratio=r.get("dish_axis_ratio"),
                             dish_tilt_flag=r.get("dish_tilt_flag"),
                             mm_per_px=r.get("normal_mm_per_px"))

    long = {m: [] for m in MODES}
    per_photo = []
    samples = sorted([d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))], key=sample_key)
    for sample in samples:
        sdir = os.path.join(root, sample)
        rep = 0
        for photo_dir in sorted(os.listdir(sdir)):
            pdir = os.path.join(sdir, photo_dir)
            if not os.path.isdir(pdir):
                continue
            rep += 1
            rec = {"SAMPLE": sample, "REPLICATE": rep, "PLATE": photo_dir}
            d0 = dish.get((sample, photo_dir), {})
            rec.update({"DISH_DIAM_PX": d0.get("dish_diam_px"), "DISH_AXIS": d0.get("dish_axis_ratio"),
                        "TILT_FLAG": d0.get("dish_tilt_flag"), "MM_PER_PX": d0.get("mm_per_px")})
            found = False
            for m in MODES:
                csvp = os.path.join(pdir, "%s_%s.csv" % (photo_dir, m))
                if not os.path.exists(csvp):
                    rec["%s_count" % m] = None
                    continue
                df = pd.read_csv(csvp)
                df.insert(0, "SAMPLE", sample); df.insert(1, "REPLICATE", rep)
                df.insert(2, "PLATE", photo_dir); df.insert(3, "MODE", m)
                long[m].append(df)
                # CT-R2 detection N1: a table with QC_FLAG sizes only its size_ok rows; the
                # count is every row. Without QC_FLAG every row is sized, as before. Any
                # spelling of the column / case of the flags (plaque_qc.flag_column, has_flag).
                keep = plaque_qc.sized_rows(df) if plaque_qc is not None else None
                # a boolean Series: the bare list [] of a zero-plaque table selects no columns
                sized = df if keep is None else df[pd.Series(keep, index=df.index, dtype=bool)]
                dia = pd.to_numeric(sized.get("DIAMETER_MM"), errors="coerce").dropna()
                dia = dia[dia > 0]
                rec["%s_count" % m] = int(len(df))
                if keep is not None:
                    rec["%s_n_sized" % m] = int(sum(keep))
                    if sum(keep) != len(df):
                        print("%s / %s (%s): %s" % (sample, photo_dir, m,
                                                    plaque_qc.sizes_from_phrase(sum(keep), len(df))))
                rec["%s_median_mm" % m] = round(float(dia.median()), 3) if len(dia) else None
                rec["%s_mean_mm" % m] = round(float(dia.mean()), 3) if len(dia) else None
                found = True
            if found:
                per_photo.append(rec)

    # CT-R3 F7: a mode with no file at all (e.g. only *_normal.csv) is left out -- its columns
    # and its sheet -- and said once (it raised KeyError 'sensitive_median_mm')
    modes = [m for m in MODES if long[m]]
    for m in MODES:
        if m not in modes and per_photo:
            print("No *_%s.csv under %s: the %s columns and sheet are left out." % (m, root, m))
            for rec in per_photo:
                rec.pop("%s_count" % m, None)
    photo_df = pd.DataFrame(per_photo)
    if photo_df.empty:
        raise SystemExit("No <photo>_normal.csv / <photo>_sensitive.csv found under %s\n"
                         "Expected the layout measure_samples.py writes: "
                         "<root>/<SAMPLE>/<photo>/<photo>_normal.csv" % root)
    front = ["SAMPLE", "REPLICATE", "PLATE"]
    photo_df = photo_df[front + [c for c in photo_df.columns if c not in front]]

    # per-sample plate-level stats (plate = experimental unit)
    stats = []
    for sample in samples:
        sub = photo_df[photo_df["SAMPLE"] == sample]
        if sub.empty:
            continue
        row = {"SAMPLE": sample, "N_PLATES": len(sub)}
        # L12 SCI-Z2: the diameter columns are over the plates that HAVE a size, which can be
        # fewer than N_PLATES (no plaques, or all flagged), and differs between modes
        for m in modes:
            row["N_PLATES_SIZED_%s" % m] = int(pd.to_numeric(sub["%s_median_mm" % m],
                                                             errors="coerce").count())
        for m in modes:
            counts = pd.to_numeric(sub["%s_count" % m], errors="coerce").dropna()
            med = pd.to_numeric(sub["%s_median_mm" % m], errors="coerce").dropna()  # per-plate medians
            row["%s_count_mean" % m] = round(counts.mean(), 1) if len(counts) else None
            row["%s_count_sd" % m] = round(counts.std(ddof=1), 1) if len(counts) > 1 else None
            row["%s_diam_mm_mean_of_plate_medians" % m] = round(med.mean(), 3) if len(med) else None
            row["%s_diam_mm_sd_of_plate_medians" % m] = round(med.std(ddof=1), 3) if len(med) > 1 else None
        stats.append(row)
    stats_df = pd.DataFrame(stats)

    def grouped(d):
        if d.empty:
            return d
        d = d.copy()
        d["_o"] = d["SAMPLE"].map(lambda s: ORDER.index(s) if s in ORDER else len(ORDER))
        sort_cols = ["_o", "REPLICATE"] + (["INDEX_COL"] if "INDEX_COL" in d.columns else [])
        d = d.sort_values(sort_cols).drop(columns="_o")
        return d

    normal_all = grouped(pd.concat(long["normal"], ignore_index=True)) if long["normal"] else pd.DataFrame()
    sens_all = grouped(pd.concat(long["sensitive"], ignore_index=True)) if long["sensitive"] else pd.DataFrame()

    outp = a.out if os.path.isabs(a.out) else os.path.join(root, a.out)
    with pd.ExcelWriter(outp, engine="openpyxl") as xl:
        photo_df.to_excel(xl, sheet_name="Summary (per replicate)", index=False)
        stats_df.to_excel(xl, sheet_name="Stats (per sample)", index=False)
        if "normal" in modes:
            normal_all.to_excel(xl, sheet_name="Normal - all plaques", index=False)
        if "sensitive" in modes:
            sens_all.to_excel(xl, sheet_name="Sensitive - all plaques", index=False)
        for ws in xl.book.worksheets:
            _text_stays_text(ws)
    print("WROTE", outp)
    print("  photos:", len(photo_df), "| samples:", len(stats_df),
          "| normal plaques:", len(normal_all), "| sensitive plaques:", len(sens_all))


if __name__ == "__main__":
    main()
