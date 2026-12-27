"""Headless batch folder processor for the plaque-measurement app.

PURE Python — NO PySide6/Qt imports — so it imports and runs in a headless
interpreter (CLI, CI, a worker thread). It reuses the SAME validated detection /
calibration / measurement pipeline the GUI uses, via the thin ``app.engine_api``
adapter and ``plaque_gui`` helpers, and writes two CSVs:

  * ``out_batch/per_plate.csv``   — one row per image (counts + summary stats)
  * ``out_batch/all_plaques.csv`` — every plaque from every image (with IMAGE col)

plus, per image, a sub-folder ``out_batch/<name>/`` containing the annotated
overlay image and the per-plate ``data-green-<name>.csv`` written by
``plaque_gui.save_results``.

Each image is processed inside its own try/except so a single unreadable /
pathological image records an error row and the batch keeps going.

Run as a script:
    python -m app.batch_measure FOLDER [--plate-mm 100] [--mode current] [--out DIR]
or
    python app/batch_measure.py FOLDER ...
"""

import contextlib
import math
import os
import signal
import sys

# Image extensions we attempt to load (lower-case, with leading dot).
IMAGE_EXTS = (".tif", ".tiff", ".jpg", ".jpeg", ".png", ".heic", ".heif")

# Mode name -> kwargs passed to engine_api.detect_single. "precise" is handled
# separately (it calls engine_api.detect_precise, not detect_single).
MODE_KWARGS = {
    "published": {"published": True},
    # Current / Sensitive run engine_api.DEFAULT_PLAQUE_SIZE (filled in at run time, so the
    # default lives in one place; CT-R2 coordinator A); the Batch tab's "Plaque size" choice
    # overrides it through ``scale``
    "current":   {},
    "sensitive": {"sensitive": True},
}


# L12 ROB-F10: picture formats that are not read; a folder holding one is told so.
UNREAD_IMAGE_EXTS = (".bmp", ".webp")


def _is_appledouble(name):
    """macOS writes ._<name> beside every file on a FAT / exFAT drive: metadata, not an image
    (L12 ROB-F11). Skipped everywhere, without a message."""
    return name.startswith("._")


def skipped_files(folder):
    """[{"file", "reason"}] for the pictures directly in ``folder`` that Batch does NOT measure:
    an unread format, or a name the toolkit takes for its own output (L12 ROB-F10)."""
    if not folder or not os.path.isdir(folder):
        return []
    import plaque_size_tool as pst
    out = []
    for name in sorted(os.listdir(folder), key=natural_key):
        ext = os.path.splitext(name)[1].lower()
        if (_is_appledouble(name) or ext not in IMAGE_EXTS + UNREAD_IMAGE_EXTS
                or not os.path.isfile(os.path.join(folder, name))):
            continue
        if ext in UNREAD_IMAGE_EXTS:
            reason = "%s is not read; save it as TIFF, PNG or JPEG" % ext
        elif pst.is_toolkit_output_file(name, folder):
            prefix = next((p for p in pst.OUTPUT_FILE_PREFIXES if name.startswith(p)), None)
            reason = ("names starting %s are taken for the toolkit's own output; rename it" % prefix
                      if prefix else "a plate crop the toolkit exported (it has a .fiji.txt beside it)")
        else:
            continue
        out.append({"file": name, "reason": reason})
    return out


def skipped_note(skipped):
    """One sentence listing the skipped files and why, or ''."""
    if not skipped:
        return ""
    return "%d file%s not measured: %s." % (
        len(skipped), " was" if len(skipped) == 1 else "s were",
        "; ".join("%s (%s)" % (s["file"], s["reason"]) for s in skipped))


def find_images(folder):
    """Return a sorted list of absolute-ish image paths directly inside ``folder``
    (NON-recursive) whose extension is one of IMAGE_EXTS. Hidden/za matching is
    case-insensitive on the extension."""
    if not folder or not os.path.isdir(folder):
        return []
    out = []
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if not os.path.isfile(path) or _is_appledouble(name):
            continue
        if os.path.splitext(name)[1].lower() in IMAGE_EXTS:
            try:
                import plaque_size_tool as _pst
                if _pst.is_toolkit_output_file(name, folder):
                    continue
            except Exception:                        # pragma: no cover
                pass
            out.append(path)
    # Natural order (Plate_2 before Plate_10), so the progress line, per_plate.csv and the
    # Batch table all list the plates the way a person numbers them (CT-R1 F18).
    return sorted(out, key=lambda p: natural_key(os.path.basename(p)))


def unsearched_subfolders(folder):
    """Names of the sub-folders of ``folder`` that hold plate images (anywhere inside) but are
    NOT searched: Batch and Compare both measure the images directly in the folder only
    (find_images, the ONE rule, CT-R2 N11), and say so when this list is not empty. The
    toolkit's own output folders are not counted."""
    out = []
    if not folder or not os.path.isdir(folder):
        return out
    try:
        import plaque_size_tool as _pst
        is_out = _pst.is_toolkit_output_dir
    except Exception:                                # pragma: no cover
        def is_out(_n):
            return False
    for name in sorted(os.listdir(folder), key=natural_key):
        sub = os.path.join(folder, name)
        if not os.path.isdir(sub) or name.startswith(".") or is_out(name):
            continue
        found = False
        for r, dirs, files in os.walk(sub):
            dirs[:] = [d for d in dirs if not is_out(d)]
            if any(os.path.splitext(f)[1].lower() in IMAGE_EXTS and not _is_appledouble(f)
                   for f in files):
                found = True
                break
        if found:
            out.append(name)
    return out


def subfolder_note(folder):
    """'2 sub-folders were not searched (old, rep2): only the images directly in the folder
    are measured.' or '' (CT-R2 N11)."""
    subs = unsearched_subfolders(folder)
    if not subs:
        return ""
    return ("%d sub-folder%s %s not searched (%s): only the images directly in the folder are "
            "measured." % (len(subs), "" if len(subs) == 1 else "s",
                           "was" if len(subs) == 1 else "were", ", ".join(subs)))


def natural_key(text):
    """Sort key that orders embedded numbers by value: Plate_2 < Plate_10 < plate_11."""
    import re
    parts = re.split(r"(\d+)", str(text).lower())
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in parts if t != ""]


def error_reason(exc, path):
    """Why a plate could not be measured, in plain words and WITHOUT the path."""
    name = os.path.basename(path)
    raw = " ".join(str(exc).split()) or type(exc).__name__
    low = raw.lower()
    if "cannot identify image file" in low or "could not be read" in low:
        return ("not a readable image (empty or damaged file?). Re-export it as TIFF, PNG or "
                "JPEG and run the batch again")
    # drop the path (quoted or not) from the engine's sentence; it is given once, at the end
    reason = raw
    for token in (repr(path), '"%s"' % path, path, repr(name)):
        reason = reason.replace(token, "").strip()
    return " ".join(reason.split()).strip(" :-") or type(exc).__name__


def friendly_error(exc, path):
    """One line for a plate that could not be measured: FILE NAME first, then the reason in
    plain words, the full path last. The raw exception text started with a 150-character
    path, so the reason was cut off in the table and the status line (CT-R1 F18)."""
    return "%s: %s  [%s]" % (os.path.basename(path), error_reason(exc, path), path)


# coordinator B: the per_plate.csv Problem text of a plate with no dish (and so no mm scale):
# plaque_qc's own sentence, so Batch, Measure and Compare say the same thing (CT-R3 F8: with
# its reason once, plaque_qc.no_dish_sentence)
import plaque_qc as _qc                                     # noqa: E402 (light: math only)
NO_DISH_PROBLEM = _qc.no_dish_sentence()


def qc_flag_counts(df):
    """How many of a plate's plaques carry each 'look at me' QC flag: EDGE (touches the dish
    rim / image border), OVERLAP (touches another plaque) and MERGED? (probably two plaques
    counted as one). Tells the user WHICH plates to open in Measure (CT-R1, idea 8)."""
    out = {"n_edge": 0, "n_overlap": 0, "n_merged": 0, "n_split": 0, "n_core": 0}
    if df is None or "QC_FLAG" not in getattr(df, "columns", ()):
        return out
    for flags in df["QC_FLAG"].fillna("").astype(str):
        parts = set(flags.split("|"))
        out["n_edge"] += "EDGE" in parts
        out["n_overlap"] += "OVERLAP" in parts
        out["n_merged"] += "MERGED?" in parts
        out["n_split"] += "SPLIT" in parts           # CT-R1 detection D8 (Auto)
        out["n_core"] += "CORE?" in parts
    return {k: int(v) for k, v in out.items()}


def _safe_float(v):
    """Best-effort float() that returns None instead of raising (for stat fields)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    # guard against NaN sneaking into CSVs as a number
    return f if f == f else None


# L12 ROB-F9: the two combined tables. A run sets the previous ones aside as stale_<name> before
# it measures anything, so a killed or failed run leaves no table that looks like its result.
COMBINED_FILES = ("per_plate.csv", "all_plaques.csv")


def run_status(out_dir):
    """Did the last Batch run into ``out_dir`` finish? True / False from the ``complete`` field of
    its run_metadata.json; None when there is no record (no run, or one from an older version).
    Anything that reads per_plate.csv, all_plaques.csv or the per-plate folders can ask this."""
    import json
    try:
        with open(os.path.join(out_dir, "run_metadata.json"), encoding="utf-8") as fh:
            done = json.load(fh).get("complete")
    except (OSError, ValueError, AttributeError):
        return None
    return done if isinstance(done, bool) else None


class OutputFolderError(OSError):
    """The results cannot be written to the output folder; str() is the message for the user."""


# ---- links (L12 V-security-1) ---------------------------------------------------------- #
# A symbolic link in the output folder sends a write, rename or delete somewhere else, so a run
# that would meet one is refused before anything is written. The output folder itself may be a
# link: it is the folder the user chose, and the run writes into what it leads to. Every path Batch
# writes is either in this list, inside a folder that is checked, or a temporary one made new by
# tempfile.
def _is_outside(path, root):
    real, root = os.path.realpath(path), os.path.realpath(root)
    return real != root and not real.startswith(os.path.join(root, ""))


def _refuse_link(path, out_dir):
    if os.path.islink(path) or (os.path.lexists(path) and _is_outside(path, out_dir)):
        raise OutputFolderError(
            "Results cannot be saved: %s is a link that leads somewhere else, so nothing was "
            "written; remove the link or choose another output folder." % path)


def _own_names(name, path):
    """Lower-case names of the files Batch (or its engine) writes for one image."""
    stem = os.path.splitext(os.path.basename(path))[0]
    ours = ["data-green-%s.csv" % name, "out_%s_legend_text.txt" % name,
            "%s_plate.tif" % name, "%s_plate.fiji.txt" % name,
            "precise_%s.csv" % stem, "precise_overlay_%s.jpg" % stem, "summary_%s.json" % stem,
            "precise_overlay_%s_legend_key.jpg" % stem, "precise_overlay_%s_legend_key.png" % stem,
            "precise_overlay_%s_legend_text.txt" % stem,
            # the two-environment Precise route also leaves its in-between files here
            "%s_pst.json" % stem, "plaqseg_%s.csv" % stem, "plaqseg_overlay_%s.jpg" % stem]
    ours += [pattern % (name, ext) for ext in IMAGE_EXTS
             for pattern in ("out_%s%s", "out_%s_legend_key%s")]
    return {f.lower() for f in ours}


def check_links(out_dir, plates=()):
    """Raise OutputFolderError when, inside ``out_dir``, a file Batch writes, one of the
    per-plate folders of ``plates`` [(name, image file)] or a file Batch writes there is a link."""
    for f in COMBINED_FILES + ("run_metadata.json",):
        for n in (f, "stale_" + f):
            path = os.path.join(out_dir, n)
            _refuse_link(path, out_dir)
            if os.path.isdir(path):     # an older version left one for an image of that name
                raise OutputFolderError(
                    "Results cannot be saved: %s is a folder, and Batch writes a file of that "
                    "name; rename or remove it, or choose another output folder." % path)
    for name, path in plates:
        perimg = os.path.join(out_dir, name)
        _refuse_link(perimg, out_dir)
        ours = _own_names(name, path)
        try:
            there = os.listdir(perimg)
        except OSError:                          # not there (yet): nothing to follow
            there = list(ours)
        for f in there:
            low = f.lower()                      # an image may itself be named stale_...
            if low in ours or (low.startswith("stale_") and low[6:] in ours):
                _refuse_link(os.path.join(perimg, f), out_dir)


def check_output_folder(out_dir, folder=None):
    """Create ``out_dir`` if needed and prove a file can be written in it, BEFORE anything is
    measured (L12 ROB-F13). No link may lead out of it (check_links); with ``folder``, the
    per-plate folders of that folder's images are looked at too. Raises OutputFolderError with
    one plain sentence."""
    import errno
    import tempfile
    images = find_images(folder) if folder else []
    check_links(out_dir, [(n, p) for p, n in output_names(images).items()]
                + _previous_plates(out_dir))
    try:
        os.makedirs(out_dir, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".tmp_write_", dir=out_dir):
            pass
    except OSError as exc:
        why = {errno.EACCES: "you do not have permission to write there",
               errno.EPERM: "you do not have permission to write there",
               errno.EROFS: "it is on a read-only disk",
               errno.ENOSPC: "the disk is full",
               errno.EEXIST: "a file with that name is in the way",
               errno.ENOTDIR: "a file with that name is in the way"}.get(exc.errno, exc.strerror)
        raise OutputFolderError("Results cannot be saved in %s: %s. Choose another output folder."
                                % (out_dir, why)) from None


def _write_csv_atomic(df, path):
    """df.to_csv(path) through a temporary file, so ``path`` is either whole or absent. The file
    is made inside a new folder with a random name (L12 V-security-1: a fixed name could be a
    link somebody left there), and keeps the usual file permissions."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix=".tmp_%s." % os.path.basename(path),
                                     dir=os.path.dirname(path)) as staging:
        tmp = os.path.join(staging, os.path.basename(path))
        df.to_csv(tmp, index=False)
        os.replace(tmp, path)


def _names_as_text(df, columns):
    """A copy of ``df`` for writing to CSV: in ``columns`` (those that begin with a file name), a
    cell a spreadsheet would run as a formula gets the leading apostrophe, by the helper
    summary.csv uses (L12 V-security-3). The caller's table, and the files and folders on disk,
    keep the real names."""
    from summarize_plates import _safe_cell
    out = df.copy()
    for column in columns:
        if column in out.columns:
            out[column] = out[column].map(_safe_cell)
    return out


def _write_run_record(out_dir, engine, settings, images, extra):
    """run_metadata.json through provenance.write_metadata, replaced in one step: it writes into a
    staging folder that holds a copy of the current record (so earlier runs stay listed)."""
    import shutil
    import tempfile
    import provenance
    current = os.path.join(out_dir, "run_metadata.json")
    try:
        with tempfile.TemporaryDirectory(prefix=".tmp_run_", dir=out_dir) as staging:
            if os.path.isfile(current):
                shutil.copy(current, staging)
            written = provenance.write_metadata(staging, "app/batch_measure.py", engine,
                                                settings, images, extra)
            if written:
                os.replace(written, current)
                return True
    except Exception as exc:
        print("  (could not write run_metadata.json: %s)" % exc)
    return False


def check_plate_mm(plate_mm):
    """Raise ValueError unless ``plate_mm`` is a dish size: a finite number above 0, the size
    tool's rule for -p (L12 V-cli-4: -5 gave negative mm per pixel and wrong diameters, nan
    blank ones, both without a word). None = no dish size: sizes in pixels only."""
    if plate_mm is None:
        return
    try:
        ok = math.isfinite(float(plate_mm)) and float(plate_mm) > 0
    except (TypeError, ValueError):
        ok = False
    if not ok:
        raise ValueError("the dish diameter must be a number of millimetres above 0, got %r"
                         % (plate_mm,))


def reserved_name(name):
    """True for a name Batch gives a file of its own in the output folder (L12 V-security-4:
    the folder of the image per_plate.csv.tif stood where the table had to go)."""
    own = COMBINED_FILES + ("run_metadata.json",)
    return name.lower() in own + tuple("stale_" + f for f in own)


def output_names(images):
    """{image path: name of its result folder and files}. The name is the file's stem; only
    images whose stems collide (a.tif, a.png, A.jpg: compared without case, as macOS and Windows
    folders are) get the extension added, so none overwrites another (L12 ROB-F5). The same for
    a stem that is one of Batch's own file names (reserved_name)."""
    stems = {p: os.path.splitext(os.path.basename(p))[0] for p in images}
    count = {}
    for stem in stems.values():
        count[stem.lower()] = count.get(stem.lower(), 0) + 1
    names = {p: stem for p, stem in stems.items()
             if count[stem.lower()] == 1 and not reserved_name(stem)}
    taken = {n.lower() for n in names.values()}
    for p, stem in stems.items():
        if p not in names:
            base = "%s_%s" % (stem, os.path.splitext(p)[1][1:])
            name, k = base, 2
            while name.lower() in taken:
                name, k = "%s_%d" % (base, k), k + 1
            names[p] = name
            taken.add(name.lower())
    return names


# ---- an image's own folder ------------------------------------------------------------ #
def _own_files(perimg, name, path):
    """The files in ``perimg`` that Batch (or its engine) names for this image and that exist
    now; anything else in the folder is not ours to touch."""
    if not os.path.isdir(perimg):
        return []
    ours = _own_names(name, path)
    return [f for f in os.listdir(perimg) if f.lower() in ours]


def _set_aside(perimg, name, path):
    """Rename an image's result files to stale_<file>, so that whatever is left under a result's
    own name was written by this run (L12 batch2: a failed plate kept an earlier run's CSV)."""
    for f in _own_files(perimg, name, path):
        os.replace(os.path.join(perimg, f), os.path.join(perimg, "stale_" + f))


def _drop_replaced(perimg, name, path):
    """After a plate succeeded: remove each stale_ file that has been written afresh. One that
    was not (a crop not asked for this time, the key of a plate now without plaques) stays,
    under the stale_ name."""
    for f in _own_files(perimg, name, path):
        old = os.path.join(perimg, "stale_" + f)
        if os.path.exists(old):
            os.remove(old)


# ---- a worker must not outlive the run (L12 V-cli-2) ------------------------------------ #
_in_pool_worker = False      # set by _init_worker; the serial path never ends its own process


def _stop_if_orphaned():
    """In a pool worker whose parent is gone (killed): leave now, before writing anything."""
    import multiprocessing
    if _in_pool_worker and not multiprocessing.parent_process().is_alive():
        os._exit(1)


def _exit_with_parent():
    import multiprocessing
    multiprocessing.parent_process().join()      # returns when the parent has ended, however
    os._exit(1)


@contextlib.contextmanager
def _children_deaf_to_ctrl_c():
    """Ctrl-C reaches every process of a terminal's run, and each worker printed its own
    traceback (L12 V-cli-8). A process started in this block inherits SIGINT blocked; here it
    is only held back until the block ends. The parent alone decides what Ctrl-C means."""
    if not hasattr(signal, "pthread_sigmask"):   # Windows: _init_worker ignores it instead
        yield
        return
    old = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


def _previous_plates(out_dir):
    """[(folder name, image file name)] of the per-plate folders that the Batch runs recorded in
    ``out_dir`` used: the images each one measured, and those it set out to measure (a killed
    run lists only the latter)."""
    import json
    found = {}
    for record_file in ("run_metadata.json", "stale_run_metadata.json"):
        try:
            with open(os.path.join(out_dir, record_file), encoding="utf-8") as fh:
                top = json.load(fh)
            records = [top] + list(top.get("previous_runs") or [])
        except (OSError, ValueError, AttributeError, TypeError):
            continue
        for record in records:
            try:
                if record.get("tool") != "app/batch_measure.py":
                    continue
                pairs = list((record.get("planned") or {}).items())
                pairs += [(i.get("file"), i.get("output_name")) for i in record.get("images") or []]
            except (AttributeError, TypeError):
                continue
            for file, name in pairs:
                if not isinstance(file, str):
                    continue
                name = name or os.path.splitext(file)[0]
                # a plain folder name only: the record is a file anyone could have edited
                if isinstance(name, str) and name not in (".", "..") \
                        and name == os.path.basename(name) and "\0" not in name:
                    found[(name, file)] = None
    return list(found)


# ---- one plate (L12 SP-4) ------------------------------------------------------------- #
# Top-level and fed plain values only, so a "spawn" worker process can import and run it; the
# serial path calls the very same function.
def _measure_one(job):
    """Measure one image and write its own folder. Returns plain data: name, row (per_plate.csv),
    df (its plaques), det_info, key, said (the progress text) and, for a failure, error."""
    import app.engine_api as engine_api
    import plaque_gui

    path, name = job["path"], job["name"]
    folder, out_dir, mode = job["folder"], job["out_dir"], job["mode"]
    plate_mm, mode_kwargs = job["plate_mm"], job["mode_kwargs"]
    crops, key_on_figure = job["crops"], job["key_on_figure"]
    perimg = os.path.join(out_dir, name)
    out = {"name": name}
    try:
        _stop_if_orphaned()
        _set_aside(perimg, name, path)
        # ---- detect -------------------------------------------------- #
        if mode == "precise":
            det = engine_api.detect_precise(
                path, plate_mm=plate_mm, out_dir=perimg)
        else:
            det = engine_api.detect_single(
                path, plate_mm=plate_mm, **mode_kwargs)

        # Number the plaques exactly as the Measure tab does (#1 = topmost), so a row of
        # data-green-<name>.csv / all_plaques.csv and a number on the annotated image
        # mean the same plaque as in Measure. The engine's own order ran bottom-up
        # (CT-R1 F17). Only the ORDER changes; every measured value is the same.
        plaques = engine_api.reading_order(det["plaques"])
        orig_bgr = det["orig_bgr"]
        ppm = det["pxl_per_mm"]
        lawn_gray = det["lawn_gray"]
        plate = det.get("plate")
        # how the dish was found and what was dropped, for run_metadata.json (D2-D4)
        info = out["det_info"] = {
            k: det[k] for k in ("dish_source", "dish_reason", "n_outside_dish",
                                "dish_warnings", "plate_warnings", "sources")
            if det.get(k) is not None}

        # ---- save annotated image + per-image CSV -------------------- #
        # save_results creates ``perimg`` itself; it writes the overlay and
        # the data-green-<name>.csv mirroring the single-image GUI output.
        # CT-R2 N8 (the standing figure rule): every overlay ships its legend key + text,
        # one per overlay because the outline classes present differ from plate to plate
        # save_results names its files after the path's stem; it reads nothing from it
        # here (write_provenance=False), so a clashing image is passed under its own name
        save_as = path
        if name != os.path.splitext(os.path.basename(path))[0]:
            save_as = os.path.join(folder, name + os.path.splitext(path)[1])
        _stop_if_orphaned()
        plaque_gui.save_results(plaques, orig_bgr, save_as, perimg, ppm,
                                lawn_gray, plate=plate, published=(mode == "published"),
                                write_provenance=False,   # the batch writes its own below
                                key=bool(key_on_figure), write_key=True,
                                precise=(mode == "precise"))

        # ---- optional Fiji-calibrated cropped-plate TIFF ------------- #
        if crops:
            _stop_if_orphaned()
            import plate_crop
            plate_crop.save_plate_crop(
                orig_bgr, plate, ppm, os.path.join(perimg, name + "_plate.tif"))

        # ---- measurement table (no file writes) ---------------------- #
        df = engine_api.measure_table(plaques, orig_bgr, ppm, lawn_gray,
                                      published=(mode == "published"), plate=plate)
        if det.get("sources") is not None:
            # CT-R2 N9: the same SOURCE words as the Measure tab's flag line
            info["sources"] = plaque_gui.source_counts_now(
                [dict(p, qc_flag=f) for p, f in zip(plaques, df["QC_FLAG"])])

        # diameter summary stats over this plate's plaques
        # sizes from size_ok rows only: CORE? / NO_SIZE plaques count but their diameter is
        # another edge definition / not reliable (CT-R1 detection D10a)
        import plaque_qc
        sized = (df[[plaque_qc.size_ok(f) for f in df["QC_FLAG"]]]
                 if len(df) and "QC_FLAG" in df.columns else df)
        n_sized = int(len(sized))
        # coordinator C: every plaque is in exactly one of n_sized / n_core / n_no_size
        # (engine_api.size_counts: the one count, Measure's run_metadata.json uses it too)
        n_no_size = (engine_api.size_counts(df["QC_FLAG"])["n_no_size"]
                     if "QC_FLAG" in df.columns else 0)
        if len(sized) and ppm:
            diam = sized["DIAMETER_MM"].astype(float)
            median_diam = _safe_float(diam.median())
            mean_diam = _safe_float(diam.mean())
        else:
            median_diam = mean_diam = None

        # dish ellipticity -> tilt flag (calibration scales off the dish, so
        # an axis ratio > 1.03 means mm values may be biased).
        axis_ratio = None
        if plate:
            axis_ratio = _safe_float(plate.get("axis_ratio"))
        tilt_flag = bool(axis_ratio is not None and axis_ratio > 1.03)

        n_plaques = len(plaques)                 # what the CSV actually holds
        problem = None
        if not ppm:
            # coordinator B: no dish = no millimetres. The CSV used to say 0.0 mm.
            problem = (_qc.no_dish_sentence(det.get("dish_reason")) if not plate else
                       "Dish size is 0: sizes in px only (type the dish diameter)")
        row = {
            "image": os.path.basename(path),
            "n_plaques": n_plaques,
            "n_sized": n_sized,
            "mm_per_px": _safe_float(ppm),
            "median_diam_mm": median_diam,
            "mean_diam_mm": mean_diam,
            "axis_ratio": axis_ratio,
            "tilt_flag": tilt_flag,
        }
        row.update(qc_flag_counts(df))           # n_edge / n_overlap / n_merged
        row["n_no_size"] = n_no_size
        if problem:
            row["error"] = problem
        # CT-R2: the plate's size warnings (engine_api.plate_warnings, at detection)
        notes = list(det.get("plate_warnings") or [])
        if notes:
            row["notes"] = "  ".join(notes)
        out["row"] = row

        # the legend key of this annotated image, from the same plaques, flags and builder
        # as the files save_results wrote beside it (L12: one key implementation)
        try:
            key = plaque_gui.plate_key([dict(p, qc_flag=f)
                                        for p, f in zip(plaques, df["QC_FLAG"])],
                                       mode == "precise")
        except Exception:                        # a key must never fail a plate
            key = None
        out["key"] = key

        # add the IMAGE column and stash for the combined all_plaques.csv
        df = df.copy()
        df.insert(0, "IMAGE", os.path.basename(path))
        out["df"] = df
        out["said"] = "%s: %d plaques" % (name, n_plaques)
        _stop_if_orphaned()
        _drop_replaced(perimg, name, path)

    except Exception as exc:  # one bad image must not abort the whole batch
        message = friendly_error(exc, path)
        out["error"] = {"image": os.path.basename(path), "error": message,
                        "reason": error_reason(exc, path)}
        # record an error row in the per-plate table so it's visible in the CSV
        out["row"] = {
            "image": os.path.basename(path),
            "n_plaques": None,
            "n_sized": None,
            "mm_per_px": None,
            "median_diam_mm": None,
            "mean_diam_mm": None,
            "axis_ratio": None,
            "tilt_flag": None,           # unknown for a plate that was not measured
            "n_edge": None,
            "n_overlap": None,
            "n_merged": None,
            "n_split": None,
            "n_core": None,
            "n_no_size": None,
            "error": message,
        }
        out["said"] = message
        _stop_if_orphaned()
        try:                                 # what this attempt half-wrote is not a result
            _set_aside(perimg, name, path)
        except OSError as exc2:
            print("  (could not mark the old files of %s: %s)" % (name, exc2))
    return out


# ---- several plates at once (L12 SP-4) -------------------------------------------------- #
MAX_WORKERS = 4
MIN_POOL_IMAGES = 3      # below this a folder is measured in this process (asked-for workers still apply)


# L12 perf-2: what one plate may need while it is measured, from the size of its photo alone:
# WORKER_MB + MB_PER_MEGAPIXEL x megapixels. The number of plaques no longer matters (plaque_gui
# keeps no mask per plaque, L12 int6b). A bright photo needs the most, because it is dimmed in
# floating point (24 bytes per pixel for a moment). Highest memory of one process measured on
# bright photos with 300 plaques, in MB: 24 megapixels 704, 60 megapixels 1631, 100 megapixels
# 2650. The estimate is 872, 1880 and 3000 (int6b-repair: 25 left 2 % at 100 megapixels).
WORKER_MB = 200
MB_PER_MEGAPIXEL = 28


def machine_memory_mb():
    """The computer's memory in MB, or None when the system does not say."""
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):          # MEMORYSTATUSEX
                _fields_ = ([("length", ctypes.c_ulong), ("load", ctypes.c_ulong)]
                            + [("f%d" % i, ctypes.c_ulonglong) for i in range(7)])
            status = Status()
            status.length = ctypes.sizeof(Status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            size = status.f0                         # ullTotalPhys
        else:
            size = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except Exception:
        return None
    return size / 1048576.0 if size > 0 else None


def workers_for_memory(images, most):
    """L12 perf-2: the largest number of plates, up to ``most``, that fit in HALF of the
    computer's memory even when the largest photos are measured at the same time. 1 when that
    cannot be told: the memory is unknown, or a photo's header cannot be read."""
    import plaque_size_tool as pst
    memory = machine_memory_mb()
    sizes = [pst.header_size(path) for path in images]
    if memory is None or None in sizes:
        return 1
    needs = sorted((WORKER_MB + MB_PER_MEGAPIXEL * w * h / 1e6 for w, h in sizes), reverse=True)
    n = 1
    while n < min(most, len(needs)) and sum(needs[:n + 1]) <= memory / 2.0:
        n += 1
    return n


def pool_workers(workers, n_images, mode, images=None):
    """How many processes measure the plates; 1 = in this process, one after another.
    ``workers`` None = min(4, processors - 1), fewer when the photos in ``images`` (their paths)
    are too large for this computer's memory; never more than there are images. A number the
    caller asked for is not limited by the memory."""
    import multiprocessing as mp
    # Precise: the deep model stays in one process. Frozen app: a new process would start the
    # app again unless the entry script calls multiprocessing.freeze_support(). A daemon
    # process may not have children. A main script that is not a file (``python - < x.py``)
    # cannot be re-imported by a spawned process.
    main_file = getattr(sys.modules.get("__main__"), "__file__", None)
    if (mode == "precise" or getattr(sys, "frozen", False) or mp.current_process().daemon
            or (main_file and not os.path.exists(main_file))):
        return 1
    if workers is None:
        # two plates gain nothing from a pool (measured: 5.3-7.7 s serial, 5.6-6.3 s pooled) and
        # it costs 250-500 MB more memory: start one from MIN_POOL_IMAGES images
        if n_images < MIN_POOL_IMAGES:
            return 1
        workers = min(MAX_WORKERS, (os.cpu_count() or 2) - 1)
        if workers > 1 and images is not None:
            workers = workers_for_memory(images, workers)
    return max(1, min(int(workers), n_images))


def _init_worker(cv_threads, rc):
    """A worker starts fresh: give it this process's figure settings (the legend key is drawn
    with matplotlib) and its share of the processors. It ends when its parent does."""
    import threading
    global _in_pool_worker
    _in_pool_worker = True
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    threading.Thread(target=_exit_with_parent, daemon=True).start()
    import cv2
    import matplotlib
    cv2.setNumThreads(cv_threads)
    for key, value in rc.items():
        try:
            matplotlib.rcParams[key] = value
        except Exception:                            # pragma: no cover
            pass


def _new_pool(n):
    """``n`` spawned processes (the macOS / Windows way; never "fork" from a threaded app)."""
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    import matplotlib
    rc = {k: dict.__getitem__(matplotlib.rcParams, k) for k in list(matplotlib.rcParams)
          if not k.startswith(("backend", "interactive"))}
    return ProcessPoolExecutor(n, mp_context=mp.get_context("spawn"), initializer=_init_worker,
                               initargs=(max(1, (os.cpu_count() or 1) // n), rc))


def _measure_all(jobs, n, should_cancel, finished):
    """Run every job, calling finished(index, result) in the order they complete. Returns True
    when should_cancel stopped the run before every job had been started."""
    from concurrent.futures import FIRST_COMPLETED, wait
    todo = list(range(len(jobs)))        # not started, in find_images order
    running = {}                         # future -> index
    pool, failure = None, None
    cancelled = False
    if n > 1:
        try:
            pool = _new_pool(n)
        except Exception as exc:
            failure = exc
    if pool is not None:
        try:
            while (todo or running) and failure is None:
                # at most n submitted, so a cancel leaves nothing queued behind it
                while todo and len(running) < n:
                    if should_cancel is not None and should_cancel():
                        cancelled, todo = True, []
                        break
                    try:
                        with _children_deaf_to_ctrl_c():     # the first submit starts them
                            running[pool.submit(_measure_one, jobs[todo[0]])] = todo[0]
                    except Exception as exc:
                        failure = exc
                        break
                    todo.pop(0)
                if failure is not None or not running:
                    break
                done, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in sorted(done, key=running.get):
                    try:
                        result = future.result()
                    except Exception as exc:     # the pool broke: a plate's own error is data
                        failure = exc
                        continue
                    finished(running.pop(future), result)
        finally:                                 # no process writes on after we return
            for future in running:
                future.cancel()
            pool.shutdown(wait=True)
    if failure is not None and not (should_cancel is not None and should_cancel()):
        print("  (could not measure plates in parallel: %s; going on one at a time)"
              % (str(failure) or type(failure).__name__))
    if not cancelled:                    # the serial path: workers = 1, or what a pool left
        for i in sorted(todo + list(running.values())):
            if should_cancel is not None and should_cancel():
                return True
            finished(i, _measure_one(jobs[i]))
    return cancelled


def batch_measure(folder, plate_mm=100, mode="current", small=None, watershed=False,
                  out_dir=None, progress=None, crops=False, scale=None, key_on_figure=False,
                  should_cancel=None, workers=None):
    """Measure every image in ``folder`` and write combined CSVs.

    Parameters
    ----------
    folder : str
        Directory containing plate images (searched non-recursively).
    plate_mm : float
        Physical plate diameter in mm used for the px->mm calibration.
    mode : {"published", "current", "sensitive", "precise"}
        Detection mode. Maps to engine_api kwargs (see MODE_KWARGS); "precise"
        runs the slower PST+PlaqSeg pipeline via engine_api.detect_precise.
    small, watershed : bool
        Passed through to detect_single. ``small`` only takes effect for the
        "published" mode override below (the other modes already set it); it is
        accepted for API symmetry with the GUI.
    scale : {"auto", "standard", "small"} or None
        Plaque size (CT-R1 detection D1). None = the mode's default:
        engine_api.DEFAULT_PLAQUE_SIZE for Current and Sensitive, Standard for Published (Small when ``small`` is True). Published never
        runs Auto (it falls back to Standard); Precise ignores it.
    out_dir : str or None
        Output directory. Defaults to ``<folder>/out_batch`` and is created. Checked for writing
        before anything is measured (OutputFolderError).
    progress : callable(str) or None
        Optional status callback, invoked once per image.
    crops : bool
        When True, also write a Fiji/ImageJ-calibrated cropped-plate TIFF per image
        (``<name>_plate.tif`` + a ``.fiji.txt`` sidecar) into the per-image folder,
        so the same scale-bar-in-Fiji workflow applies to every photo in one run.
    key_on_figure : bool
        Draw the legend key on every annotated image (the Batch tab's "Place key on figure").
        The stand-alone key (in the overlay's format, + PNG) and the legend text are written
        beside every annotated image either way (CT-R2 N8).
    should_cancel : callable() -> bool or None
        Asked before each image is started. True stops the run (plates already being measured are
        finished and kept): ``cancelled`` is True, the returned tables
        hold the plates measured so far, no per_plate.csv / all_plaques.csv is written and the
        run stays marked incomplete.

    workers : int or None
        Processes that measure plates side by side (L12 SP-4). None = min(4, processors - 1),
        never more than the images, and fewer for large photos (L12 perf-2: together the plates may
        need at most half of the computer's memory, see workers_for_memory); 1 = one after another
        in this process. Precise, a frozen
        app and a pool that cannot start use 1. The tables are the same either way.

    Returns
    -------
    dict with keys: summary_df, all_df, out_dir, n_images, errors, output_names, skipped, skipped_note, cancelled, plaque_size (the plaque size
    that ran; None for Precise), keys ({image file name: legend key of its annotated image};
    also in all_df.attrs["keys"]).
    """
    # Imported here (not at module top) so importing this module stays cheap and
    # never drags in cv2 / the engine just to call find_images.
    import pandas as pd

    import multiprocessing

    from summarize_plates import _safe_cell      # noqa: F401 -- missing: fail before measuring

    import app.engine_api as engine_api
    import plaque_gui

    # A spawned worker re-imports the main script. A script that calls this with no
    # ``if __name__ == "__main__":`` guard would run the whole batch again inside each worker,
    # over the same folder: stop there, and the parent falls back to one plate at a time.
    if getattr(multiprocessing.current_process(), "_inheriting", False):
        raise RuntimeError('batch_measure called while a worker process was starting: put the '
                           'call under  if __name__ == "__main__":')

    check_plate_mm(plate_mm)                    # before anything is read or written
    mode = (mode or "current").lower()
    if mode not in ("published", "current", "sensitive", "precise"):
        raise ValueError(
            "mode must be one of published/current/sensitive/precise, got %r" % mode)

    if out_dir is None:
        out_dir = os.path.join(folder, "out_batch")
    check_output_folder(out_dir, folder)        # before anything is written
    # a linked output folder is followed once, here, so the whole run writes to one place
    shown_dir, out_dir = out_dir, os.path.realpath(out_dir)

    # detect_single kwargs for the non-precise modes. Honour the caller's
    # ``watershed`` flag, and let an explicit small=True still apply in published
    # mode (published forces sensitive off inside the engine regardless).
    mode_kwargs = dict(MODE_KWARGS.get(mode, {"small": True}))
    if mode in ("current", "sensitive"):
        mode_kwargs.setdefault("scale", engine_api.DEFAULT_PLAQUE_SIZE)
    # Watershed splitting exists only in the Current / Sensitive engines: Published forces it
    # off inside the engine and Precise never reads it. Record (and pass) what is APPLIED,
    # not what was ticked -- run_metadata.json said watershed:true for Published runs that
    # never split anything (CT-R1 F18).
    watershed_used = bool(watershed) and mode in ("current", "sensitive")
    if watershed_used:
        mode_kwargs["watershed"] = True
    # Published gets -small ONLY when the caller asks for it. The old default (small=True)
    # made the Batch tab's "Published" run the engine with -small, so it disagreed with the
    # Measure tab and with `plaque_size_tool.py --published` on every plate
    # (AUDIT-2026-10.md, PT-33).
    if small and mode == "published":
        mode_kwargs["small"] = True
    if scale is not None and mode != "precise":
        mode_kwargs.pop("small", None)
        mode_kwargs["scale"] = plaque_gui.resolve_scale(scale, published=(mode == "published"))
    if mode == "precise":
        scale_used = None
    else:
        scale_used = plaque_gui.resolve_scale(mode_kwargs.get("scale"), mode_kwargs.get("small", False),
                                              published=(mode == "published"))
    small_used = scale_used == "small"

    images = find_images(folder)
    N = len(images)
    skipped = skipped_files(folder)
    names = output_names(images)

    plate_rows = []     # one dict per image -> per_plate.csv
    all_frames = []     # list of per-image plaque DataFrames -> all_plaques.csv
    errors = []         # list of {"image", "error"} for failures
    det_info = {}       # image -> dish provenance (CT-R1 detection D2-D4)
    keys = {}           # image -> legend key of its annotated image (none without plaques)

    # ---- mark the folder "not finished" before anything is measured (L12 ROB-F9) ------- #
    import uuid
    import provenance
    engine_label = provenance.engine_name(published=(mode == "published"),
                                          sensitive=(mode == "sensitive"),
                                          precise=(mode == "precise"))
    settings = {"mode": mode, "plate_size_mm": plate_mm, "small": small_used,
                "plaque_size": scale_used, "watershed": watershed_used, "crops": bool(crops),
                "folder": folder, "key_on_figure": bool(key_on_figure)}
    run_id = uuid.uuid4().hex[:12]
    previous = _previous_plates(out_dir)        # read before this run's record replaces it
    for leftover in COMBINED_FILES:
        old = os.path.join(out_dir, leftover)
        if os.path.exists(old):
            os.replace(old, os.path.join(out_dir, "stale_" + leftover))
    if not _write_run_record(out_dir, engine_label, settings, [],
                             {"run_id": run_id, "complete": False,
                              "planned": {os.path.basename(p): n for p, n in names.items()}}):
        old = os.path.join(out_dir, "run_metadata.json")     # it must not speak for this run
        if os.path.exists(old):
            os.replace(old, os.path.join(out_dir, "stale_run_metadata.json"))

    # Every per-plate result of earlier runs is set aside now, not only when its plate comes up:
    # after a cancel or a failure only this run's plates have current files (L12 V-desktop-7)
    for name, file in previous + [(n, p) for p, n in names.items()]:
        try:
            _set_aside(os.path.join(out_dir, name), name, file)
        except OSError as exc:
            print("  (could not mark the old files of %s: %s)" % (name, exc))

    jobs = [{"path": path, "name": names[path], "folder": folder, "out_dir": out_dir,
             "mode": mode, "plate_mm": plate_mm, "mode_kwargs": mode_kwargs, "crops": bool(crops),
             "key_on_figure": bool(key_on_figure)} for path in images]
    results = {}                         # index in find_images order -> _measure_one's result

    def finished(i, result):
        results[i] = result
        if progress:                     # "k/N": plates finished, in the order they finish
            progress("%d/%d %s" % (len(results), N, result["said"]))

    cancelled = _measure_all(jobs, pool_workers(workers, N, mode, images), should_cancel, finished)

    # rows are joined in find_images order, whatever order the plates finished in
    for i in sorted(results):
        result, image = results[i], os.path.basename(images[i])
        stem = os.path.splitext(image)[0]
        if reserved_name(stem):
            note = ("Its results are in the folder %s: Batch uses the name %s itself."
                    % (names[images[i]], stem))
            result["row"]["notes"] = "  ".join(filter(None, [result["row"].get("notes"), note]))
        plate_rows.append(result["row"])
        if "det_info" in result:
            det_info[image] = result["det_info"]
        if "error" in result:
            errors.append(result["error"])
            continue
        all_frames.append(result["df"])
        if result.get("key"):
            keys[image] = result["key"]

    # ---- assemble + write the combined CSVs ------------------------------ #
    plate_cols = ["image", "n_plaques", "n_sized", "mm_per_px", "median_diam_mm",
                  "mean_diam_mm", "axis_ratio", "tilt_flag",
                  "n_edge", "n_overlap", "n_merged", "n_split", "n_core",   # + CT-R1 D8
                  "n_no_size"]                                              # + CT-R2 (C)
    if any("error" in r for r in plate_rows):
        plate_cols = plate_cols + ["error"]
    if any(r.get("notes") for r in plate_rows):
        plate_cols = plate_cols + ["notes"]
    summary_df = pd.DataFrame(plate_rows, columns=plate_cols)
    # Counts are whole numbers. One failed plate (None) used to turn the whole column into
    # floats, so the CSV and the table read "44.0" and "nan" (CT-R1 F18). The nullable
    # integer type writes 44 and an empty cell.
    for col in ("n_plaques", "n_sized", "n_edge", "n_overlap", "n_merged", "n_split", "n_core",
                "n_no_size"):
        summary_df[col] = pd.array(summary_df[col].tolist(), dtype="Int64")

    if all_frames:
        # pandas deprecates letting empty frames (a plate with no plaques) and all-empty
        # columns (mm without a dish) take part in a concat; they are left out and the
        # columns restored, which writes the same CSV (L12 ROB-F15)
        full = [f.dropna(axis=1, how="all") for f in all_frames if len(f)]
        all_df = (pd.concat(full, ignore_index=True).reindex(columns=all_frames[0].columns)
                  if full else all_frames[0])
    else:
        # empty frame with the expected columns so downstream code never KeyErrors
        all_df = pd.DataFrame(columns=[
            "IMAGE", "INDEX", "AREA_PXL", "DIAMETER_PXL", "AREA_MM2",
            "DIAMETER_MM", "MEAN_GRAY", "TURBIDITY_REL", "CIRCULARITY", "OVERLAP", "SOURCE", "QC_FLAG"])

    if not cancelled:               # part of a folder must not look like the folder's result
        _write_csv_atomic(_names_as_text(summary_df, ("image", "error")),
                          os.path.join(out_dir, "per_plate.csv"))
        _write_csv_atomic(_names_as_text(all_df, ("IMAGE",)),
                          os.path.join(out_dir, "all_plaques.csv"))

    all_df.attrs["keys"] = keys     # travels with the table the Batch tab keeps (batch_key)

    by_file = {os.path.basename(p): n for p, n in names.items()}
    # Provenance sibling: which engine, settings and toolkit version made these
    # CSVs (PT-9). Purely additive -- no measurement column changes. Written LAST: its
    # ``complete`` field is the marker that the files above are this run's (L12 ROB-F9).
    _write_run_record(
        out_dir, engine_label, settings,
        [dict({"file": r.get("image"), "output_name": by_file.get(r.get("image")),
               "n_plaques": r.get("n_plaques"),
               "mm_per_px": r.get("mm_per_px"), "axis_ratio": r.get("axis_ratio"),
               "tilt_flag": r.get("tilt_flag"), "error": r.get("error")},
              **det_info.get(r.get("image"), {}))
         for r in plate_rows],
        {"run_id": run_id, "complete": not cancelled, "cancelled": cancelled,
         "n_failed": len(errors), "skipped_files": skipped})
    for leftover in () if cancelled else COMBINED_FILES + ("run_metadata.json",):
        stale = os.path.join(out_dir, "stale_" + leftover)
        if os.path.exists(stale):
            os.remove(stale)

    return {
        "summary_df": summary_df,
        "all_df": all_df,
        "out_dir": shown_dir,           # the folder as the caller named it
        "keys": keys,                   # image file name -> its legend key (plaque_gui.plate_key)
        "n_images": N,
        "skipped": skipped,             # [{"file", "reason"}]: pictures not measured
        "skipped_note": skipped_note(skipped),
        "output_names": by_file,        # image file name -> its result folder / file name
        "errors": errors,
        "cancelled": cancelled,         # stopped by should_cancel: the tables are partial
        "plaque_size": scale_used,      # what ran (None for Precise): the tab's no-plaque hint
    }


def _ensure_repo_on_path():
    """Insert the repo root (parent of this 'app' package) on sys.path so that
    'import app.engine_api' and 'import plaque_gui' resolve when this file is run
    directly as a script (python app/batch_measure.py ...)."""
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    if root not in sys.path:
        sys.path.insert(0, root)


@contextlib.contextmanager
def _stop_signals():
    """While the command runs, SIGINT (Ctrl-C) and SIGTERM ask it to stop, like the tab's
    Cancel (L12 V-cli-2 / V-cli-8); a second one ends it at once (its workers follow). Yields
    the list the signal numbers are put in. A signal that is already ignored stays ignored."""
    got, old = [], {}

    def stop(number, _frame):
        if got:
            os._exit(128 + number)
        got.append(number)
        os.write(2, b"Stopping: no new plate is started; plates being measured now finish "
                    b"first (Ctrl-C again to stop at once).\n")

    try:
        for number in (signal.SIGINT, signal.SIGTERM):
            if signal.getsignal(number) != signal.SIG_IGN:
                try:
                    old[number] = signal.signal(number, stop)
                except ValueError:                  # not the main thread
                    pass
        yield got
    finally:
        for number, handler in old.items():
            signal.signal(number, handler)


def main(argv=None):
    import argparse

    _ensure_repo_on_path()

    ap = argparse.ArgumentParser(
        description="Batch-measure every plate image in a folder (headless).")
    ap.add_argument("folder", help="folder of plate images (non-recursive)")
    ap.add_argument("--plate-mm", type=float, default=100,
                    help="plate diameter in mm for the px->mm calibration (default 100)")
    ap.add_argument("--mode", default="current",
                    choices=["published", "current", "sensitive", "precise"],
                    help="detection mode (default current)")
    ap.add_argument("--out", default=None,
                    help="output directory (default <folder>/out_batch)")
    ap.add_argument("--crops", action="store_true",
                    help="also write a Fiji-calibrated cropped-plate TIFF per image")
    ap.add_argument("--workers", type=int, default=None,
                    help="plates measured side by side (default min(4, processors - 1); "
                         "1 = one at a time)")
    args = ap.parse_args(argv)

    try:
        check_plate_mm(args.plate_mm)
    except ValueError as exc:
        ap.error("--plate-mm: %s" % exc)                                   # exit 2
    if not find_images(args.folder):
        # an empty folder used to "succeed" with 0 images and two header-only CSVs
        print("No images found in %s (looked for %s). Nothing was written."
              % (args.folder, ", ".join(IMAGE_EXTS)))
        note = skipped_note(skipped_files(args.folder))
        if note:
            print(note)
        return 1

    try:
        with _stop_signals() as stopped:
            res = batch_measure(args.folder, plate_mm=args.plate_mm, mode=args.mode,
                                out_dir=args.out, crops=args.crops, progress=lambda s: print(s),
                                workers=args.workers, should_cancel=lambda: bool(stopped))
    except OutputFolderError as exc:
        print(exc, file=sys.stderr)
        return 1
    if res["cancelled"]:
        print("Stopped: %d of %d images measured; the combined tables were not written and the "
              "run is marked incomplete." % (len(res["summary_df"]), res["n_images"]),
              file=sys.stderr)
        return 128 + stopped[0]

    # Print the per-plate summary as plain text.
    summary = res["summary_df"]
    print()
    print(summary.to_string(index=False))
    print()
    if res["skipped_note"]:
        print(res["skipped_note"])
    print("images: %d   errors: %d   out_dir: %s"
          % (res["n_images"], len(res["errors"]), res["out_dir"]))
    if stopped:                               # every plate was already being measured
        return 128 + stopped[0]
    return 1 if res["errors"] else 0          # L12 ROB-F15: a script must see a failure


if __name__ == "__main__":
    sys.exit(main())
