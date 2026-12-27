"""Combine the per-plate `data-green-*.csv` files into one `summary.csv`
(one row per plate: plaque count + size stats). Aggregation only -- it does NOT
re-run detection, so it never changes any measurement.

Usage:
  python summarize_plates.py [-o OUT_FOLDER]          # default folder: out
  python summarize_plates.py -o OUT -i IMAGE_FOLDER   # also list plates that
                                                      # produced no CSV at all
  python summarize_plates.py -o OUT -r --strict       # for scripts: no table from an
                                                      # unfinished run or shared names

A plate with **zero** plaques is a real observation (a negative control, a
dilution that came up empty) and gets a row with `N_PLAQUES = 0` -- dropping it
would bias every mean count and titer upward. See AUDIT-2026-09.md (PT-3).
"""
import argparse
import glob
import json
import os
import re
import sys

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
    # a boolean Series, not the bare list: on a table with no rows the empty list [] would
    # select NO COLUMNS, and the plate (zero plaques, e.g. from Batch) crashed the summary
    return d[pd.Series(keep, index=d.index, dtype=bool)], int(sum(keep))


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
        # one row per plate PER FOLDER: data-green- wins over data_ there (it sorts first)
        out.setdefault((os.path.dirname(csv), _plate_of(csv)), csv)
    # L12 V-cli-6: two run folders can hold a plate of the same name. Keyed on the name
    # alone, one of them was silently dropped; keep both, named by their path under out_dir.
    names = [plate for _folder, plate in out]
    found = []
    for (folder, plate), csv in out.items():
        if names.count(plate) > 1:
            rel = os.path.relpath(folder, out_dir).replace(os.sep, "/")
            if rel != ".":
                plate = rel if rel.split("/")[-1] == plate else rel + "/" + plate
        found.append((plate, csv))
    every = [plate for plate, _csv in found]        # still equal: X/Plate_1 and X/Plate_1/...
    return sorted((plate if every.count(plate) == 1 else "%s (%s)" % (
        plate, os.path.relpath(csv, out_dir).replace(os.sep, "/")), csv) for plate, csv in found)


def _plate_of(csv):
    """The plate name a per-plate CSV carries in its file name."""
    base = os.path.basename(csv)
    return base[len(PREFIX if base.startswith(PREFIX) else APP_PREFIX):-len(SUFFIX)]


# L12 SEC-S2: a spreadsheet runs a cell that starts with one of these as a formula
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(v):
    """A text cell prefixed with ' when a spreadsheet would run it; numbers (also as text) are
    untouched. L12 V-analysis-2: a name that already is apostrophes plus such a start gets one more,
    so "+a.tif" and "'+a.tif" stay two names and the readers' "take one mark off" restores both.
    The same rule as csv_safe() in plaque_stats.py, repeated here: this script is installed without
    that package."""
    if not (isinstance(v, str) and v.lstrip("'").startswith(FORMULA_STARTS)):
        return v
    if not v.startswith("'"):
        try:
            float(v)
            return v
        except ValueError:
            pass
    return "'" + v


def stale_csvs(out_dir):
    """L12 ROB-F9: the data-green files in `out_dir` that the latest run there did not write,
    by its run_metadata.json ([] when that file does not list any CSV)."""
    try:
        with open(os.path.join(out_dir, "run_metadata.json"), encoding="utf-8") as fh:
            images = json.load(fh)["images"]
        written = {i["csv"] for i in images if i.get("csv")}
    except Exception:
        return []
    if not written:
        return []
    return sorted(n for n in os.listdir(out_dir)
                  if n.startswith(PREFIX) and n.endswith(SUFFIX) and n not in written)


def _run_status(folder):
    """False when the Batch run into ``folder`` did not finish: the ``complete`` field of its
    run_metadata.json, the rule of app.batch_measure.run_status (a test keeps the two equal).
    Read here, not imported: this script is installed without the ``app`` package and can be
    copied on its own."""
    try:
        with open(os.path.join(folder, "run_metadata.json"), encoding="utf-8") as fh:
            done = json.load(fh).get("complete")
    except (OSError, ValueError, AttributeError):
        return None
    return done if isinstance(done, bool) else None


def unfinished_runs(out_dir, csvs):
    """``out_dir`` and the folders between it and each of ``csvs`` whose last Batch run did not
    finish (L12 engine2): out_batch keeps one run_metadata.json above its per-plate folders."""
    top = os.path.abspath(out_dir)
    folders = {top}
    for path in csvs:
        folder = os.path.dirname(os.path.abspath(path))
        while folder.startswith(top + os.sep):
            folders.add(folder)
            folder = os.path.dirname(folder)
    return [f for f in sorted(folders) if _run_status(f) is False]


def refuse_link(path):
    """L12 security-1: raise OSError when `path`, which is about to be written, is a symbolic link:
    writing through it overwrites the file it points at. The rule and the words of
    plaque_size_tool.check_out_links, which only knows that tool's own file names; Batch's check is
    in the ``app`` package, which this script is installed without."""
    if os.path.islink(path):
        raise OSError("%s is a symbolic link, so writing there would change the file it points to; "
                      "remove the link or choose another folder with -o." % path)


def summarize(out_dir, images_dir=None, recursive=False, status=None, strict=False):
    """Write summary.csv; returns its path, or None when there is nothing to summarise.
    ``status`` (a dict) receives "no_csv": the input images that produced no CSV.
    ``strict``: write nothing (and set status["strict"]) when a Batch run did not finish or
    plates in different folders share a name (L12 V-cli-7).
    Raises OSError, with nothing written, when summary.csv is a symbolic link."""
    out = os.path.join(out_dir, "summary.csv")
    refuse_link(out)
    rows = []
    seen = set()
    found = _find_csvs(out_dir, recursive)
    unfinished = unfinished_runs(out_dir, [csv for _plate, csv in found])
    for folder in unfinished:
        print("NOTE: the last Batch run into %s did not finish (run_metadata.json). Plates may be "
              "missing, or CSVs there may be left over from an earlier run. Run the batch again "
              "to finish it." % folder)
    renamed = [plate for plate, csv in found if plate != _plate_of(csv)]
    if renamed:
        print("NOTE: %d plates share a name with a plate in another folder. All are in the table, "
              "named by their path under %s: %s" % (len(renamed), out_dir, ", ".join(renamed)))
    if strict and (unfinished or renamed):
        why = (["a Batch run did not finish"] if unfinished else []) + (
            ["plates in different folders share a name"] if renamed else [])
        print("ERROR: --strict: summary.csv was not written because %s (see the NOTE above)."
              % " and ".join(why), file=sys.stderr)
        if status is not None:
            status["strict"] = True
        return None
    for plate, csv in found:
        seen.update((plate, _plate_of(csv)))        # -i knows a plate by its file name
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
    if status is not None:
        status["no_csv"] = list(missing)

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
    df["PLATE"] = df["PLATE"].map(_safe_cell)
    df.to_csv(out, index=False)
    print(df.to_string(index=False))
    if "N_SIZED" in df.columns:
        for _, r in df.iterrows():
            if r["N_SIZED"] != r["N_PLAQUES"]:
                print("%s: %s (the size columns use only plaques whose size is reliable; "
                      "see QC_FLAG)" % (r["PLATE"], plaque_qc.sizes_from_phrase(r["N_SIZED"], r["N_PLAQUES"])))
    # a plate with no CSV failed or was never measured: not an observation of 0 (L12)
    n_zero = int(((df["N_PLAQUES"] == 0) & df["CSV_FOUND"]).sum())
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
    stale = stale_csvs(out_dir)
    if stale:
        print(f"NOTE: {len(stale)} file(s) in {out_dir} were not written by the latest run there "
              f"(run_metadata.json) and are in this table: {', '.join(stale[:5])}"
              f"{'...' if len(stale) > 5 else ''}. If they are left over from an earlier run, "
              f"move them out and summarise again.")
    print(f"\nWrote {out}  ({len(df)} plates)")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Summarise per-plate plaque CSVs into one table",
        epilog="Exit code: 0 summary.csv written (an unfinished Batch run or plates sharing a "
               "name are reported in a NOTE); 1 nothing to summarise, a missing folder, "
               "summary.csv being a link, or input images without a CSV; 2 wrong options; 3 --strict refused to write.")
    ap.add_argument("-o", "--out", default="out",
                    help="folder holding data-green-*.csv (default: out)")
    ap.add_argument("-i", "--images", default=None,
                    help="optional: the folder of INPUT images, so plates that produced no "
                         "CSV at all are listed too (CSV_FOUND = False)")
    ap.add_argument("-r", "--recursive", action="store_true",
                    help="also look in sub-folders (the app's Batch tab writes out_batch/<plate>/)")
    ap.add_argument("--strict", action="store_true",
                    help="write nothing and exit 3 when a Batch run did not finish or two "
                         "folders hold a plate of the same name")
    a = ap.parse_args()
    # L12 ROB-F15: a missing folder or a plate without a CSV is a failure, not exit 0
    for flag, folder in (("-o", a.out), ("-i", a.images)):
        if folder is not None and not os.path.isdir(folder):
            sys.exit("ERROR: %s folder not found: %s" % (flag, folder))
    try:
        refuse_link(os.path.join(a.out, "summary.csv"))
    except OSError as e:
        sys.exit("ERROR: %s" % e)
    status = {}
    if summarize(a.out, a.images, a.recursive, status, a.strict) is None:
        sys.exit(3 if status.get("strict") else 1)
    if status.get("no_csv"):
        sys.exit("ERROR: %d input image(s) have no CSV (see above); summary.csv was written "
                 "with them marked CSV_FOUND = False." % len(status["no_csv"]))
