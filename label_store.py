"""label_store.py — a persistent, catalogued store for plaque ground-truth labels.

Files a label set (from the desktop app's "Ground-truth labels" export, from a Fiji
Results.csv, or from any labels_*.json) into a growing training-data store, with enriched
metadata, so labels accumulate into a dataset ready for retraining the classifier.

Importing it loads only the stdlib; reading or writing a CSV cell that needs the formula mark
also imports summarize_plates (and so pandas) for the one helper. PyInstaller bundles it
automatically (it is a plain top-level import from app/plaque_canvas.py).

Store layout (default: <repo>/training_data/ from source, else ~/Plaque Toolkit Training Data;
override with the PLAQUE_TRAINING_DIR environment variable):

    training_data/
      catalog.csv                 # one row per labelled plate (the index for training)
      labels/<label_id>.json      # the label set (meta + per-plaque records)
      labels/<label_id>.csv       # the same records, flat
      images/<label_id>.<ext>     # a copy of the source plate image (if copy_image)

Label schema: {"meta": {...}, "plaques": [{index, x_px, y_px, r_px, area_px, diam_mm,
source, kind}, ...]} — the same "plaque-groundtruth-v1" the app already writes.
"""
import csv
import datetime
import errno
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

SCHEMA = "plaque-groundtruth-v1"
CATALOG_COLS = ["date", "label_id", "sample", "replicate", "image", "image_stored", "label_json",
                "n_plaques", "n_manual", "mm_per_px", "source", "engine", "app_version",
                "image_sha1", "notes"]


# L12 SEC-S1: what a label file may name as its photo (the app's formats)
IMAGE_EXTS = (".tif", ".tiff", ".jpg", ".jpeg", ".png", ".heic", ".heif", ".bmp")


def file_name(path):
    """The last part of a path written on any system ('C:\\a\\b.tif' and '/a/b.tif' -> 'b.tif');
    "" when there is none."""
    name = re.split(r"[/\\]", str(path or ""))[-1]
    return "" if name in (".", "..") else name


def output_parent(label_json_path):
    """The folder above a label file that sits in one of the toolkit's output folders (``out`` or
    ``out_*``, any case), else None. Measure saves labels into ``out/`` and the photo stays one
    folder up, so that one folder is searched too (L12 SEC-S1, supervisor decision)."""
    folder = os.path.dirname(os.path.abspath(label_json_path))
    name = os.path.basename(folder).lower()
    return os.path.dirname(folder) if (name == "out" or name.startswith("out_")) else None


def is_network_path(path):
    """A UNC path in any spelling Windows accepts: two slashes of either kind to begin with
    (//server/share, \\\\server\\share, \\/server/share, /\\server/share). L12 V-security-5."""
    return str(path).replace("\\", "/").startswith("//")


def find_image(label_json_path, meta, search_dir=None):
    """(photo path or None, refused name or None) for a label file.

    L12 SEC-S1: a label file is data from anywhere, so the paths written in it are never followed.
    Only the file NAME is used, and only for an image file that really lies in the label file's
    own folder, in ``search_dir`` (the folder the user chose) or, for a label file in an output
    folder, in the folder above it. The second value names a file that exists where the label
    file points but outside those folders, so callers can say so."""
    dirs = [os.path.dirname(os.path.abspath(label_json_path))]
    if search_dir and os.path.isdir(search_dir):
        dirs.append(os.path.abspath(search_dir))
    if output_parent(label_json_path):
        dirs.append(output_parent(label_json_path))
    # where a photo may really be: a symlink that leads anywhere else is not followed
    allowed = {os.path.realpath(d) for d in dirs}
    name, recorded = file_name(meta.get("image")), str(meta.get("image_path") or "")
    stem = os.path.splitext(name)[0]
    # the exact name in every folder first, then look-alikes (same stem, other extension)
    for names in ([name], [stem + ext for ext in IMAGE_EXTS if stem] + [file_name(recorded)]):
        for base in dirs:
            for n in names:
                if os.path.splitext(n)[1].lower() not in IMAGE_EXTS:
                    continue
                cand = os.path.join(base, n)
                if os.path.isfile(cand) and os.path.dirname(os.path.realpath(cand)) in allowed:
                    return cand, None
    # a network path (UNC) is not even looked at: on Windows that alone contacts the server
    if os.path.isabs(recorded) and not is_network_path(recorded) and os.path.isfile(recorded):
        return None, file_name(recorded)
    return None, None


# L12 V-security-3: names in CSV files. A cell a spreadsheet would run as a formula is written with
# a leading apostrophe, by the helper summary.csv and Batch's tables use (summarize_plates; it is
# imported when first needed, so that this module stays stdlib-only to import), and the readers
# take that one apostrophe off again. A name that itself starts with apostrophes before such a
# character gets one more, so it comes back unchanged too.
def _would_be_read_as_marked(v):
    from summarize_plates import FORMULA_STARTS
    return isinstance(v, str) and v.lstrip("'").startswith(FORMULA_STARTS)


def csv_cell(v):
    """`v` as it is written into a CSV file; numbers and ordinary text are unchanged."""
    if not _would_be_read_as_marked(v):
        return v
    from summarize_plates import _safe_cell
    return "'" + v if v.startswith("'") else _safe_cell(v)


def csv_name(v):
    """A cell read from a CSV file, without the apostrophe csv_cell put in front."""
    if not (isinstance(v, str) and v.startswith("'")):    # ordinary cells: nothing to import
        return v
    return v[1:] if _would_be_read_as_marked(v) else v


def csv_names(values):
    """{cell as written: name as read} for the names of one column (or one header row). As csv_name,
    except in a hand-made file that holds both "'=a" and a bare "=a" (this toolkit never writes the
    bare one): there "'=a" is kept as typed, so the two stay two names (L12 V-analysis-2; the same
    rule as the statistics reader)."""
    values = [v for v in values if isinstance(v, str)]
    taken = {v for v in values if csv_name(v) == v}
    read = {}
    marked = {v for v in values if csv_name(v) != v}
    for v in sorted(marked, key=lambda x: (len(x) - len(x.lstrip("'")), x)):   # "'=a" before "''=a"
        out = csv_name(v)
        if out in taken:
            out = v
        read[v] = out
        taken.add(out)
    return read


class LabelStoreError(ValueError):
    """The store cannot be used as it is; the message is meant for the user."""


def _read_catalog(cat):
    """(header, rows) of catalog.csv; rows are dicts. L12 ROB-F17."""
    try:
        with open(cat, newline="", encoding="utf-8-sig") as f:
            lines = [[csv_name(v) for v in r] for r in csv.reader(f) if r]
    except (UnicodeDecodeError, csv.Error):
        lines = None
    if lines is None or (lines and "label_id" not in lines[0]):
        raise LabelStoreError("the training store's catalog.csv is not a readable label catalog "
                              "(%s); move it somewhere else and export again" % cat)
    header = lines[0] if lines else []
    rows = []
    for vals in lines[1:]:
        # older versions appended full rows under a shorter, older header: read those by position
        cols = (CATALOG_COLS if len(header) < len(vals) == len(CATALOG_COLS) else header)
        row = dict(zip(cols, vals))
        row[None] = vals[len(cols):]            # values beyond the header are kept as they are
        rows.append(row)
    return header, rows


def _append_to_catalog(cat, row):
    """Add one row, by column name. The file is rewritten beside itself and swapped in, so an
    older header is brought up to date and no row lands under the wrong column (L12 ROB-F17)."""
    header, rows = _read_catalog(cat) if os.path.exists(cat) else ([], [])
    cols = CATALOG_COLS + [h for h in header if h not in CATALOG_COLS]
    # L12 security-1: in a new folder with a random name, as Batch writes its tables
    # (app/batch_measure._write_csv_atomic): a fixed "catalog.csv.tmp" could be a link somebody
    # left in a shared store, and was written through
    with tempfile.TemporaryDirectory(prefix=".tmp_catalog.", dir=os.path.dirname(cat)) as staging:
        tmp = os.path.join(staging, "catalog.csv")
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([csv_cell(c) for c in cols])                 # L12 V-security-3
            for r in rows + [row]:
                w.writerow([csv_cell(v) for v in [r.get(c, "") for c in cols] + r.get(None, [])])
        os.replace(tmp, cat)


def store_root():
    """Resolve the training-data store folder (env override > source checkout > user home)."""
    env = os.environ.get("PLAQUE_TRAINING_DIR")
    if env:
        return os.path.abspath(env)
    here = os.path.dirname(os.path.abspath(__file__))
    markers = ("app", "_research", "plaque_size_tool.py")
    if any(os.path.exists(os.path.join(here, m)) for m in markers):
        return os.path.join(here, "training_data")                       # source checkout
    return os.path.join(os.path.expanduser("~"), "Plaque Toolkit Training Data")


def sha1_file(path, block=1 << 20):
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(block), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:                                                    # noqa: BLE001
        return None


def parse_sample_replicate(stem):
    """'WT-1' -> ('WT','1'); 'T65I_2' -> ('T65I','2'); 'IMG_3907' -> ('IMG_3907', None)."""
    m = re.match(r"^(?P<s>.+?)[-_](?P<r>\d+)$", str(stem))
    if m and not m.group("s").upper().startswith("IMG"):
        return m.group("s"), m.group("r")
    return str(stem), None


def _now():
    return datetime.datetime.now()


def file_into_store(meta, plaques, image_path=None, *, source="app", engine=None,
                    app_version=None, notes="", copy_image=True, root=None):
    """Write a label set (+ optional image copy) into the store and append a catalog row.

    `meta`/`plaques` follow the app's schema. Returns the stored label .json path.
    """
    root = os.path.abspath(root or store_root())
    cat = os.path.join(root, "catalog.csv")
    if os.path.exists(cat):             # checked first, so a bad catalog leaves no stray files
        _read_catalog(cat)
        if not os.access(cat, os.W_OK):
            raise PermissionError(errno.EACCES, "Permission denied", cat)
    labels_dir = os.path.join(root, "labels")
    imgs_dir = os.path.join(root, "images")
    os.makedirs(labels_dir, exist_ok=True)
    os.makedirs(imgs_dir, exist_ok=True)

    # L12 SEC-S1: only the image the CALLER hands over is opened, never a path written in meta
    img = image_path
    name = file_name(meta.get("image") or img or meta.get("image_path")) or "label"
    stem = os.path.splitext(name)[0]
    sample, rep = parse_sample_replicate(stem)
    now = _now()
    # stem + timestamp + a short digest of the labels themselves: two exports within one
    # second (a re-ingest, or duplicate stems in a folder) used to get the same id and the
    # second silently overwrote the first (AUDIT-2026-10.md, PT-37).
    _digest = hashlib.sha1(json.dumps(plaques, sort_keys=True, default=str).encode()).hexdigest()[:6]
    label_id = "%s_%s_%s" % (re.sub(r"[^A-Za-z0-9._-]", "_", stem), now.strftime("%Y%m%d-%H%M%S"), _digest)
    if os.path.exists(os.path.join(labels_dir, label_id + ".json")):
        raise FileExistsError("label %s is already in the store (identical labels, same second)" % label_id)
    sha = sha1_file(img) if (img and os.path.exists(img)) else None

    image_stored = ""
    if copy_image and img and os.path.exists(img):
        ext = os.path.splitext(img)[1] or ".png"
        image_stored = os.path.join("images", label_id + ext)
        try:
            shutil.copy2(img, os.path.join(root, image_stored))
        except Exception:                                                # noqa: BLE001
            image_stored = ""

    full_meta = dict(meta)
    # The store is meant to be shared/retrained from: keep the image's name and digest,
    # not the absolute path (which carries the user's home folder / user name).
    for k in ("image", "image_path"):
        if full_meta.get(k):
            full_meta[k] = file_name(full_meta[k])
    full_meta.update(schema=SCHEMA, label_id=label_id,
                     date=now.isoformat(timespec="seconds"),
                     sample=sample, replicate=rep, source=source, engine=engine,
                     app_version=app_version, image_sha1=sha,
                     image_stored=(image_stored or None), notes=notes)

    label_json = os.path.join(labels_dir, label_id + ".json")
    with open(label_json, "w", encoding="utf-8") as f:
        json.dump({"meta": full_meta, "plaques": plaques}, f, indent=2)

    if plaques:                                                          # flat CSV of the records
        cols = list(plaques[0].keys())
        with open(os.path.join(labels_dir, label_id + ".csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([csv_cell(k) for k in cols])                  # L12 V-security-3
            for p in plaques:
                w.writerow([csv_cell(p.get(k)) for k in cols])

    # "small" = the detector's small-scale pass (CT-R1 detection D1), not a hand edit
    n_manual = sum(1 for p in plaques if str(p.get("source", "auto")) not in ("auto", "small", "split", "standard-relaxed"))
    row = {"date": full_meta["date"], "label_id": label_id, "sample": sample, "replicate": rep or "",
           # the NAME is recorded even when there is no photo to copy (L12 SEC-S1)
           "image": file_name(img or meta.get("image_path") or meta.get("image")),
           "image_stored": image_stored,
           "label_json": os.path.relpath(label_json, root).replace("\\", "/"),
           "n_plaques": len(plaques), "n_manual": n_manual,
           "mm_per_px": meta.get("mm_per_px"), "source": source, "engine": engine or "",
           "app_version": app_version or "", "image_sha1": sha or "", "notes": notes}
    _append_to_catalog(cat, row)
    return label_json


def ingest_label_file(path, *, source="import", notes="", copy_image=True, root=None):
    """Read an existing labels_*.json (app export) and file it into the store."""
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    meta = d.get("meta", {})
    plaques = d.get("plaques", d.get("records", []))
    img, refused = find_image(path, meta)                                # L12 SEC-S1
    if refused:
        where = "folder and the one above it" if output_parent(path) else "folder"
        print("%s: %s is outside the label file's %s, so it was not copied; the labels were "
              "filed without the photo" % (os.path.basename(path), refused, where), file=sys.stderr)
    return file_into_store(meta, plaques, img, source=source, engine=meta.get("engine"),
                           app_version=meta.get("app_version"), notes=notes,
                           copy_image=copy_image, root=root)


def catalog_summary(root=None):
    """Return (n_plates, n_plaques, by_sample dict) from the store's catalog, or (0,0,{})."""
    root = os.path.abspath(root or store_root())
    cat = os.path.join(root, "catalog.csv")
    if not os.path.exists(cat):
        return 0, 0, {}
    n, tot, by = 0, 0, {}
    for r in _read_catalog(cat)[1]:
        n += 1
        try:
            tot += int(r.get("n_plaques") or 0)
        except ValueError:
            pass
        by[r.get("sample", "")] = by.get(r.get("sample", ""), 0) + 1
    return n, tot, by


if __name__ == "__main__":
    r = store_root()
    try:
        n, tot, by = catalog_summary(r)
    except (LabelStoreError, OSError) as e:                   # L12 ROB-F17: a sentence, not a trace
        sys.exit(str(e))
    print("training-data store:", r)
    print("labelled plates: %d | plaques: %d | by sample: %s" % (n, tot, by))
