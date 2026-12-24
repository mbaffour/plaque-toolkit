"""Combine the per-plate `data-green-*.csv` files into one `summary.csv`
(one row per plate: plaque count + size stats). Aggregation only -- it does NOT
re-run detection, so it never changes any measurement.

Usage:
  python summarize_plates.py [-o OUT_FOLDER]          # default folder: out
  python summarize_plates.py -o OUT -i IMAGE_FOLDER   # also list plates that
                                                      # produced no CSV at all

A plate with **zero** plaques is a real observation (a negative control, a
dilution that came up empty) and gets a row with `N_PLAQUES = 0` -- dropping it
would bias every mean count and titer upward. See AUDIT-2026-09.md (PT-3).
"""
import argparse
import glob
import os
import re

import pandas as pd

try:
    import plaque_qc                        # the ONE size rule (size_ok); CT-R2 detection N1
except Exception:                           # pragma: no cover - a standalone copy of this script
    plaque_qc = None

PREFIX, SUFFIX = "data-green-", ".csv"
APP_PREFIX = "data_"            # the desktop app's "Export all" CSV (same columns, INDEX not INDEX_COL)
IMAGE_EXTS = (".tif", ".tiff", ".jpg", ".jpeg", ".png", ".heic", ".heif")


def _natural_key(s):
    """Sort Plate_2 before Plate_10 (plain string order puts Plate_10 first)."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]


def _sized(d):
    """(rows whose size may be summarised, n_sized or None). A table with a QC_FLAG column
    (the app's CSVs, --multiscale) sizes only plaque_qc.size_ok rows; one without sizes every
    row, exactly as before (CT-R2 detection N1). The column is found in any spelling
    (plaque_qc.flag_column: qc_flag, Qc_Flag) and the flags in any case / spacing."""
    if d is None:
        return d, None
    keep = plaque_qc.sized_rows(d) if plaque_qc is not None else None
    if keep is None:
        return d, None
    return d[keep], int(sum(keep))


def _stats_row(plate, d, csv_found=True):
    s, n_sized = _sized(d)
    dm = pd.to_numeric(s.get("DIAMETER_MM"), errors="coerce").dropna() if d is not None else []
    am = pd.to_numeric(s.get("AREA_MM2"), errors="coerce").dropna() if d is not None else []
    # A plate with no detected dish has mm columns of 0 (Current) or nan (Published). Zero
    # is a placeholder, not a diameter: averaging it in gave DIAM_MM_MEAN = 0.0 for a plate
    # with real plaques (AUDIT-2026-10.md). Leave the mm cells blank instead, as for nan.
    if len(dm):
        dm = dm[dm > 0]
    if len(am):
        am = am[am > 0]
    row = {
        "PLATE": plate,
        "N_PLAQUES": len(d) if d is not None else 0,
        "DIAM_MM_MEAN": round(dm.mean(), 3) if len(dm) else "",
        "DIAM_MM_MEDIAN": round(dm.median(), 3) if len(dm) else "",
        "DIAM_MM_MIN": round(dm.min(), 3) if len(dm) else "",
        "DIAM_MM_MAX": round(dm.max(), 3) if len(dm) else "",
        "AREA_MM2_MEAN": round(am.mean(), 4) if len(am) else "",
        "MM_CALIBRATED": bool(len(dm)) if d is not None and len(d) else "",
        "CSV_FOUND": bool(csv_found),
    }
    if n_sized is not None:
        row["N_SIZED"] = n_sized
    return row


def _image_stems(images_dir):
    paths = []
    try:
        import plaque_size_tool as _pst
    except Exception:                       # pragma: no cover
        _pst = None
    for root, dirs, files in os.walk(images_dir):
        if _pst:
            dirs[:] = sorted(x for x in dirs if not _pst.is_toolkit_output_dir(x))
        for f in sorted(files):
            if os.path.splitext(f)[1].lower() in IMAGE_EXTS and not f.startswith("._"):
                if _pst and _pst.is_toolkit_output_file(f, root):
                    continue
                paths.append(os.path.join(root, f))
    # the names the command line gives their CSVs, shared stems included (L12 ROB-F5)
    named = _pst.unique_stems(paths, images_dir) if _pst else {}
    return [named.get(p) or os.path.splitext(os.path.basename(p))[0] for p in paths]


def _find_csvs(out_dir, recursive=False):
    """(plate, path) for every per-plate CSV: the CLI's data-green-<plate>.csv, the app's
    data_<plate>.csv (Export all), and with recursive=True the batch tab's
    out_batch/<plate>/data-green-<plate>.csv (AUDIT-2026-10.md, PT-12 extension)."""
    pats = [PREFIX + "*" + SUFFIX, APP_PREFIX + "*" + SUFFIX]
    found = []
    for pat in pats:
        found += glob.glob(os.path.join(out_dir, pat))
        if recursive:
            found += glob.glob(os.path.join(out_dir, "**", pat), recursive=True)
    out = {}
    for csv in sorted(set(found)):
        base = os.path.basename(csv)
        plate = base[len(PREFIX):-len(SUFFIX)] if base.startswith(PREFIX) else base[len(APP_PREFIX):-len(SUFFIX)]
        out.setdefault(plate, csv)                  # data-green- wins over data_ for one plate
    return sorted(out.items())


def summarize(out_dir, images_dir=None, recursive=False):
    rows = []
    seen = set()
    for plate, csv in _find_csvs(out_dir, recursive):
        seen.add(plate)
        rows.append(_stats_row(plate, pd.read_csv(csv)))

    # Optionally enumerate the INPUT images too, so a plate that produced no CSV at
    # all (a crash, a skipped file) is visible as a gap rather than silently absent.
    missing = []
    if images_dir:
        for stem in _image_stems(images_dir):
            if stem not in seen:
                seen.add(stem)
                missing.append(stem)
                rows.append(_stats_row(stem, None, csv_found=False))

    if not rows:
        print("No %s*%s files found in %s" % (PREFIX, SUFFIX, out_dir))
        return None
    df = pd.DataFrame(rows)
    if "N_SIZED" in df.columns:
        # only when some table had QC_FLAG: plates without it are sized on every row
        df["N_SIZED"] = [int(v) if v == v else int(n) for v, n in zip(df["N_SIZED"], df["N_PLAQUES"])]
        cols = list(df.columns)
        cols.remove("N_SIZED")
        cols.insert(cols.index("N_PLAQUES") + 1, "N_SIZED")
        df = df[cols]
    df = df.iloc[sorted(range(len(df)), key=lambda i: _natural_key(df["PLATE"].iloc[i]))]
    df = df.reset_index(drop=True)
    out = os.path.join(out_dir, "summary.csv")
    df.to_csv(out, index=False)
    print(df.to_string(index=False))
    if "N_SIZED" in df.columns:
        for _, r in df.iterrows():
            if r["N_SIZED"] != r["N_PLAQUES"]:
                print("%s: %s (the size columns use only plaques whose size is reliable; "
                      "see QC_FLAG)" % (r["PLATE"], plaque_qc.sizes_from_phrase(r["N_SIZED"], r["N_PLAQUES"])))
    n_zero = int((df["N_PLAQUES"] == 0).sum())
    if n_zero:
        print(f"\nNote: {n_zero} plate(s) have N_PLAQUES = 0. That is a real observation "
              f"and is included in this table on purpose.")
    n_uncal = int((df["MM_CALIBRATED"] == False).sum())
    if n_uncal:
        print(f"WARNING: {n_uncal} plate(s) have plaques but no mm calibration (no dish was "
              f"detected); their mm columns are blank, not zero.")
    if missing:
        print(f"WARNING: no CSV was found for {len(missing)} input image(s) "
              f"({', '.join(missing[:5])}{'...' if len(missing) > 5 else ''}). They are listed "
              f"with CSV_FOUND = False and N_PLAQUES = 0 -- check whether they failed to process, "
              f"because that is NOT the same as a genuine zero count.")
    print(f"\nWrote {out}  ({len(df)} plates)")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Summarise per-plate plaque CSVs into one table")
    ap.add_argument("-o", "--out", default="out",
                    help="folder holding data-green-*.csv (default: out)")
    ap.add_argument("-i", "--images", default=None,
                    help="optional: the folder of INPUT images, so plates that produced no "
                         "CSV at all are listed too (CSV_FOUND = False)")
    ap.add_argument("-r", "--recursive", action="store_true",
                    help="also look in sub-folders (the app's Batch tab writes out_batch/<plate>/)")
    a = ap.parse_args()
    summarize(a.out, a.images, a.recursive)
