"""Thin adapter — the ONLY module that imports the validated engine.

The engine uses process-global flags (small_plaques / use_published / watershed_enabled).
Every engine call funnels through here under a lock so the flags are set atomically and the
GUI never touches the engine directly.
"""
import os
import sys
import threading

import numpy as np

import plaque_size_tool as pst
import plaque_gui as pgui

_LOCK = threading.Lock()

# The default "Plaque size" of the Current / Sensitive engines, in ONE place (an open owner
# decision, CT-R2 coordinator note A): the Measure, Batch and Compare tabs' Plaque size box,
# app/batch_measure.py and app/validate.py all read it. One of plaque_gui.SCALES.
DEFAULT_PLAQUE_SIZE = "standard"


def numpy_version():
    return np.__version__


def resource_path(name):
    """Locate a bundled resource both from source and inside a PyInstaller bundle."""
    if getattr(sys, "frozen", False):
        return os.path.join(sys._MEIPASS, "app", "resources", name)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", name)


def read_image(path):
    return pst.read_image_bgr(path)


def small_pass_count(path, published=False):
    """L12 ACC-3: how many plaques Plaque size "Small" finds on this image -- for
    plaque_qc.small_check_sentence(n_standard, n_small). It is a whole detection (about 3x
    Standard's time): call it off the UI thread. It takes the engine lock itself."""
    return detect_single(path, scale="small", published=published)["n_plaques"]


def rotate_flip(bgr, op):
    """Return a rotated/flipped copy of a BGR image. op ∈ {cw, ccw, fliph, flipv}."""
    import cv2
    if op == "cw":
        return cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
    if op == "ccw":
        return cv2.rotate(bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
    if op == "fliph":
        return cv2.flip(bgr, 1)   # left–right
    if op == "flipv":
        return cv2.flip(bgr, 0)   # top–bottom
    return bgr


def write_image(path, bgr):
    """Write a BGR image to disk (used for the oriented working copy)."""
    import cv2
    cv2.imwrite(path, bgr)


def detect_single(path, plate_mm=None, small=False, watershed=False, published=False, sensitive=False,
                  scale=None, legacy=False):
    """Run the validated detection on one image; return a results dict (no Qt types).
    sensitive=True lowers the size gates to catch tiny plaques (forced off under published).

    ``scale`` = "auto" | "standard" | "small" (CT-R1 detection D1): the plaque-size handling,
    see plaque_gui.run_detection. None keeps the old switch: small=True is "small",
    small=False is "standard". Published never runs Auto (it falls back to Standard).
    ``legacy=True`` runs the pre-1.3 one-pass path (the dish from the same pass, nothing
    dropped); only Precise uses it, so its calibration and ROI do not change."""
    scale = pgui.resolve_scale(scale, small, published=bool(published))
    info = {}
    with _LOCK:
        pst.use_published = bool(published)
        pst.watershed_enabled = bool(watershed) and not bool(published)
        plate_size = str(plate_mm) if plate_mm else None
        (display_rgb, orig_bgr, proc_gray, plaques,
         ppm, candidates, lawn_gray, plate) = pgui.run_detection(
             path, plate_size, scale == "small", bool(sensitive),
             scale=(None if legacy else scale), info=info)
    embedded, scale_notes = False, []
    if not ppm:
        # No dish to calibrate from (e.g. an already-cropped plate). If the image carries
        # an embedded ImageJ/Fiji mm scale — like our own "Cropped plate for Fiji" export —
        # use it so sizes stay in millimetres instead of falling back to pixels.
        import plate_crop
        emb = plate_crop.read_mm_per_px(path)
        if emb:
            ppm, embedded = emb, True
    # CT-R1 detection D4: plain warnings about the dish / image size, for every engine
    # (informational only: no number changes). CT-R2: built AFTER the embedded-scale fallback,
    # so a cropped image that carries its own scale is not told "pixels only".
    image_warnings = []
    try:
        import plaque_qc
        image_warnings = plaque_qc.exposure_warning(orig_bgr)
        # scaled=True: the app says how sizes are scaled itself (no-dish sentence / embedded
        # note), so the exposure warning does not repeat "pixels only"
        dw = plaque_qc.dish_plausibility(plate, orig_bgr.shape, image=orig_bgr, scaled=True)
        if embedded:
            dw = [EMBEDDED_SCALE_NOTE if w == plaque_qc.NO_DISH_WARNING else w for w in dw]
            if plate is None and EMBEDDED_SCALE_NOTE not in dw:
                dw.append(EMBEDDED_SCALE_NOTE)
        if embedded:
            scale_notes = plate_crop.embedded_scale_notes(path, ppm, orig_bgr.shape[1])
            dw = dw + scale_notes
        info["dish_warnings"] = dw
        if image_warnings and not plate:
            # the Measure flag line and the Batch Problem column build their no-dish sentence
            # from this reason (L12 ROB-F16)
            info["dish_reason"] = plaque_qc.exposure_cause(orig_bgr)
    except Exception:                         # a warning must never break a detection
        pass
    # CT-R2: the plate's size warnings (large plaques outlined at the core, few sized, many
    # tiny), from the ONE call every tab uses. L12: plus the warnings about the picture itself,
    # so the Batch Notes column carries them too.
    size_warnings = []
    try:
        size_warnings = [w for w in (info.get("dish_warnings") or [])
                         if w == plaque_qc.dish_size_warning(2.0 * float(plate["radius"]))]
    except Exception:                         # no dish
        pass
    info["plate_warnings"] = image_warnings + size_warnings + scale_notes + plate_warnings(plaques, ppm, orig_bgr=orig_bgr,
                                                             plate=plate)
    return {
        "display_rgb": display_rgb,
        # which engine produced this -- carried with the result so sizing/provenance
        # never depend on the mutable pst globals (AUDIT-2026-10.md, PT-30)
        "published": bool(published), "small": scale == "small",
        # how the plaque sizes were found and where the dish came from (CT-R1 detection D1-D4)
        "scale": scale,
        "dish_source": info.get("dish_source"),
        "dish_reason": info.get("dish_reason"),
        "n_outside_dish": int(info.get("n_outside_dish") or 0),
        "n_small_added": int(info.get("n_small_added") or 0),
        "dish_warnings": list(info.get("dish_warnings") or []),
        "plate_warnings": list(info.get("plate_warnings") or []),
        # Auto only (CT-R1 detection D8): plaques by edge source and how clusters were resolved
        "sources": info.get("sources"),
        "halo_resolution": info.get("halo_resolution"),
        "sensitive": bool(sensitive) and not bool(published),
        "orig_bgr": orig_bgr,
        "proc_gray": proc_gray,
        "plaques": plaques,
        "pxl_per_mm": ppm,
        "candidates": candidates,
        "lawn_gray": lawn_gray,
        "plate": plate,
        "n_plaques": len(plaques),
    }


EMBEDDED_SCALE_NOTE = "No dish found: the scale embedded in the image file is used."


def plate_warnings(plaques=None, mm_per_px=None, flags=None, orig_bgr=None, plate=None,
                   diams_px=None):
    """The plate's size warnings (plaque_qc.plate_warnings) -- the ONE place the app calls it,
    for the Measure flag line, the Batch Notes column and run_metadata.json, and the Compare
    QC note (CT-R2). Give the plaque dicts (their area-equivalent diameters are used; their QC
    flags are computed with plaque_gui.qc_flags when ``flags`` is None and the image is given)
    or ``diams_px`` directly. Never raises."""
    import math
    try:
        import plaque_qc
        if diams_px is None:
            diams_px = [2.0 * math.sqrt(max(float(p["area_pxl"]), 0.0) / math.pi)
                        for p in (plaques or [])]
            if flags is None and orig_bgr is not None and plaques:
                flags = [f for f, _w in pgui.qc_flags(plaques, orig_bgr, mm_per_px, plate=plate)]
        return list(plaque_qc.plate_warnings(list(diams_px), mm_per_px,
                                             list(flags) if flags is not None else None))
    except Exception:                         # a warning must never break a detection
        return []


def size_counts(flags):
    """{'n_sized', 'n_core', 'n_no_size'} of a plate's QC flags: every plaque is in exactly one
    (coordinator C; plaque_qc.size_ok decides). The Batch per_plate.csv and Measure's
    run_metadata.json count with this one call."""
    import plaque_qc
    flags = ["" if f is None or (isinstance(f, float) and f != f) else f for f in list(flags)]
    ok = [plaque_qc.size_ok(f) for f in flags]
    core = sum(1 for f, k in zip(flags, ok) if not k and plaque_qc.has_flag(f, "CORE?"))
    return {"n_sized": int(sum(ok)), "n_core": int(core), "n_no_size": int(len(flags) - sum(ok) - core)}


def plate_size_record(plaques, mm_per_px, flags):
    """CT-R3 F3: what run_metadata.json says about a plate's sizes, from the plaques NOW on it
    (Measure's Save results and Export all): plate_warnings (plate_warnings, the one call) and
    n_sized / n_core / n_no_size (size_counts) -- as the Batch and Compare runs and the CLI
    record them. ``flags`` = the QC_FLAG of each plaque, as in the table."""
    flags = list(flags)
    rec = size_counts(flags)
    rec["plate_warnings"] = plate_warnings(plaques, mm_per_px, flags=flags)
    return rec


def _eff_radius(p):
    """Area-equivalent radius (px) of a plaque, whatever its shape."""
    import math
    if p.get("kind") == "circle" and p.get("radius"):
        return float(p["radius"])
    return math.sqrt(max(float(p.get("area_pxl", 0.0)), 1.0) / math.pi)


def overlap_flags(plaques, margin=1.0):
    """Return a list of bools: True where a plaque's area-equivalent disk overlaps/touches
    another's (centre distance < (r_i + r_j) * margin). Uniform for circles and contours,
    O(n^2) over the (few) plaques. Overlapping plaques can't be sized reliably, so callers
    can flag/exclude them."""
    # CT-R1 F9: the test lives in plaque_gui so the exported figure (which cannot import this
    # module) marks exactly the plaques the canvas and the OVERLAP column mark.
    return pgui.overlap_flags(plaques, margin=margin)


def _circularity(p):
    """4*pi*A / P^2 in [0,1]; 1.0 = perfect circle. Circles score 1.0; irregular contours
    (comet/blob/fused) score lower, so odd shapes are visible in the table."""
    import cv2
    import math
    import numpy as np
    if p.get("kind") == "circle":
        return 1.0
    c = np.asarray(p.get("contour"), dtype=np.int32).reshape(-1, 1, 2)
    per = cv2.arcLength(c, True)
    if per <= 0:
        return 0.0
    area = cv2.contourArea(c)
    return round(min(1.0, 4.0 * math.pi * area / (per * per)), 3)


def measure_table(plaques, orig_bgr, ppm, lawn_gray, published=None, plate=None, with_reason=False):
    """Per-plaque DataFrame mirroring what save_results writes, but WITHOUT writing files
    (for live display of the editable plaque set). Adds CIRCULARITY (shape) and OVERLAP
    (touches another plaque) so irregular / confluent plaques are visible and filterable.

    ``with_reason=True`` appends a QC_REASON column (why each QC_FLAG was raised; CT-R1 F24).
    It is off by default so the 11 columns every caller and CSV relies on stay as they are."""
    import cv2
    import pandas as pd
    gray = cv2.cvtColor(orig_bgr, cv2.COLOR_BGR2GRAY)
    means = [pgui.plaque_mean_gray(gray, p) for p in plaques]
    lg = lawn_gray if lawn_gray is not None else pst.estimate_lawn_gray(gray)
    turb = pst.turbidity_indices(means, lg)
    over = overlap_flags(plaques)
    circs = [_circularity(p) for p in plaques]
    # CT-R1 detection D5 / CT-R2 N2: the one shared flag call (Save results and the Compare
    # tab flag with it too)
    qc = pgui.qc_flags(plaques, orig_bgr, ppm, plate=plate, circularities=circs)
    rows = []
    for i, (p, mg, tb, ov) in enumerate(zip(plaques, means, turb, over), start=1):
        dia_pxl, area_mm2, dia_mm = pgui.measure(p["area_pxl"], ppm, published)
        rows.append({"INDEX": i, "AREA_PXL": round(p["area_pxl"], 2),
                     # CT-R3 F1: no mm scale = blank mm cells (was 0.0) in every file from here
                     "DIAMETER_PXL": round(dia_pxl, 2), "AREA_MM2": pgui.mm_cell(area_mm2, ppm),
                     "DIAMETER_MM": pgui.mm_cell(dia_mm, ppm), "MEAN_GRAY": round(mg, 2),
                     "TURBIDITY_REL": (round(tb, 3) if tb == tb else ""),
                     "CIRCULARITY": circs[i - 1], "OVERLAP": ("yes" if ov else "no"),
                     "SOURCE": p["source"], "QC_FLAG": qc[i - 1][0], "QC_REASON": qc[i - 1][1]})
    cols = ["INDEX", "AREA_PXL", "DIAMETER_PXL", "AREA_MM2", "DIAMETER_MM", "MEAN_GRAY",
            "TURBIDITY_REL", "CIRCULARITY", "OVERLAP", "SOURCE", "QC_FLAG"]
    return pd.DataFrame(rows, columns=cols + (["QC_REASON"] if with_reason else []))


def save_single(plaques, orig_bgr, image_path, out_dir, ppm, lawn_gray, published=None, **kw):
    """Write one plate's standard outputs. Extra keywords (the engine flags that produced the
    plaques, dish mm, edited, ...) go straight to plaque_gui.save_results (CT-R1 F6)."""
    return pgui.save_results(plaques, orig_bgr, image_path, out_dir, ppm, lawn_gray,
                             published=published, **kw)


def detect_region(orig_bgr, roi, sensitive=True, small=True, published=False):
    """Locked wrapper around pgui.detect_region: re-detect plaques inside an ROI of an
    already-loaded image (the editor's 'Detect area' tool). Returns plaque dicts
    (source='region'). Holds the engine lock so the process-global flags are set safely."""
    with _LOCK:
        prev_pub = pst.use_published
        pst.use_published = bool(published)
        try:
            return pgui.detect_region(orig_bgr, roi, sensitive=sensitive, small=small)
        finally:
            pst.use_published = prev_pub


class PreciseUnavailable(RuntimeError):
    """Raised when the Precise (PST+PlaqSeg) pipeline cannot run on this machine
    (e.g. the plaqseg conda env or the YOLO weights are missing). Carries a friendly
    message so the GUI can show it without crashing."""


def _project_root():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _torch_inprocess_available():
    """True iff torch + ultralytics import in THIS interpreter (the unified/frozen env),
    so Precise can run in-process with no conda subprocesses. Cheap-ish (imports torch),
    so cache the result."""
    global _TORCH_INPROC
    try:
        return _TORCH_INPROC
    except NameError:
        pass
    # L12 SEC-S10: ultralytics must not check online or install packages by itself, whichever
    # entry point imports it first (plaque_app.py sets the same two; setdefault keeps a user's own)
    os.environ.setdefault("YOLO_OFFLINE", "true")
    os.environ.setdefault("YOLO_AUTOINSTALL", "false")
    try:
        import torch        # noqa: F401
        import ultralytics  # noqa: F401
        _TORCH_INPROC = True
    except Exception:
        _TORCH_INPROC = False
    return _TORCH_INPROC


_WARMED = False


def warmup_precise():
    """Preload the Precise models (PlaqSeg YOLO + the classifier) into their module caches
    so the user's FIRST Precise click doesn't pay the cold import/load. Safe to call from a
    background daemon thread; no-ops when torch is unavailable or already warmed. Never
    raises — warmup is best-effort."""
    global _WARMED
    if _WARMED:
        return
    try:
        if not _torch_inprocess_available():
            return
        from precise.pipeline import _load_yolo, DEFAULT_WEIGHTS
        _load_yolo(DEFAULT_WEIGHTS)          # populate the YOLO cache
        try:
            from precise import combine
            combine.load_clf()               # populate the classifier cache
        except Exception:
            pass
        _WARMED = True
    except Exception:
        pass


def precise_available():
    """Best-effort check that the Precise pipeline *could* run here.
    Returns (ok: bool, reason: str). Cheap — checks files/dirs + import availability,
    never launches a (heavy) subprocess.

    Two ways Precise can run:
      1. IN-PROCESS — torch + ultralytics importable in the current interpreter (the
         unified 'plaqueapp' env or the frozen self-contained app). No conda needed.
      2. TWO-ENV SUBPROCESS — a separate 'plaqseg' conda env, located portably via
         app.env_paths.plaqseg_python() (the run-from-source path on dev machines)."""
    root = _project_root()
    weights = os.path.join(root, "_plaqseg", "models", "small.pt")
    if not os.path.exists(weights):
        return False, "the PlaqSeg model weights (_plaqseg/models/small.pt) were not found."

    # Path 1: in-process torch (unified env / frozen app).
    if _torch_inprocess_available():
        return True, ""

    # Path 2: two-env subprocess fallback (run-from-source on a machine with both envs).
    runner = os.path.join(root, "precise", "run_precise.py")
    if not os.path.exists(runner):
        return False, ("precise/run_precise.py is not bundled and torch/ultralytics are "
                       "not importable in this interpreter.")
    try:
        from app.env_paths import plaqseg_python
    except Exception:  # pragma: no cover - app pkg always importable here
        from env_paths import plaqseg_python
    plaqseg_py = plaqseg_python()
    if not plaqseg_py or not os.path.exists(plaqseg_py):
        return False, ("the PlaqSeg environment was not found. Precise needs either "
                       "torch + ultralytics in this Python, or a second conda env "
                       "('plaqseg') with PyTorch + ultralytics. Set the PLAQSEG_PY "
                       "environment variable to point at its python if it lives in a "
                       "non-standard location.")
    return True, ""


def _precise_plaques_from_df(pdf, ppm):
    """Convert the Precise CSV (cols X, Y, DIAMETER_MM, SOURCE, …) into editable plaque dicts
    (circles) so the canvas shows the ACTUAL Precise detections, editable like any other.
    PlaqSeg-confirmed -> 'auto' (green); PST/blob recall -> 'region' (orange) so the user can
    scrutinise the recovered ones. ppm is mm/px."""
    import math
    out = []
    if pdf is None or len(pdf) == 0:
        return out
    cols = {str(c).upper(): c for c in pdf.columns}
    xk, yk, dk = cols.get("X"), cols.get("Y"), cols.get("DIAMETER_MM")
    pk = cols.get("DIAMETER_PXL")                    # pixel fallback when uncalibrated
    sk = cols.get("SOURCE")
    if not (xk and yk and ((dk and ppm) or pk)):
        return out
    for _, r in pdf.iterrows():
        try:
            x = float(r[xk]); y = float(r[yk])
            if ppm and dk:
                r_px = max((float(r[dk]) / 2.0) / ppm, 1.0)
            else:
                r_px = max(float(r[pk]) / 2.0, 1.0)
        except Exception:
            continue
        src = (str(r[sk]).lower() if sk else "plaqseg")
        source = "auto" if src in ("plaqseg", "auto", "") else "region"
        pk_ = cols.get("P_PLAQUE")
        try:
            pp = float(r[pk_]) if pk_ else None
            pp = pp if pp == pp else None
        except Exception:
            pp = None
        out.append({"source": source, "kind": "circle", "center": (x, y),
                    "radius": r_px, "area_pxl": float(math.pi * r_px * r_px), "p_plaque": pp})
    return out


# public name (the photo web app draws a Precise result with it)
precise_plaques_from_df = _precise_plaques_from_df


def detect_precise(path, plate_mm=None, out_dir=None, timeout=900, progress=None):
    """Run the Precise (PST + PlaqSeg) two-env pipeline on one image and return a results
    dict compatible with the table/summary code. Slow (CPU heavy) — call on a worker thread.

    Raises PreciseUnavailable with a friendly message if the env/model/runner is missing or
    the subprocess fails. ``progress`` is an optional callable(str) for status lines."""
    import subprocess
    import json
    import glob
    import pandas as pd

    ok, reason = precise_available()
    if not ok:
        raise PreciseUnavailable(
            "The Precise engine is not available: " + reason +
            "\n\nUse Published, Current, or Sensitive mode instead.")

    root = _project_root()
    runner = os.path.join(root, "precise", "run_precise.py")
    tag = os.path.splitext(os.path.basename(path))[0]
    if out_dir is None:
        out_dir = os.path.join(os.path.dirname(path), "out_precise")
    os.makedirs(out_dir, exist_ok=True)

    # Geometry/calibration + the original BGR come from the validated engine (fast, plaque env)
    # so the table / overlay / scale bar have what they need regardless of the precise CSV.
    # legacy=True: Precise keeps the one-pass -small detection and the dish it has always taken
    # from it (its mm scale and 0.80 R ROI); the CT-R1 dish fix (D2) is NOT applied to Precise
    # until the owner decides, because a published preprint used these numbers.
    base = detect_single(path, plate_mm=plate_mm, small=True, legacy=True)

    # ---- IN-PROCESS path (unified 'plaqueapp' env or frozen self-contained app) -------- #
    # If torch + ultralytics import here, run the whole Precise pipeline in THIS process —
    # no conda envs, no subprocess. This is what makes the self-contained installer work.
    if _torch_inprocess_available():
        if progress:
            progress("Running Precise pipeline in-process (PST + PlaqSeg + classifier)…")
        try:
            from precise.pipeline import run_inprocess
            # reuse `base` (the classic detection already computed above) so the pipeline's
            # PST front doesn't repeat the identical normal pass or re-read the image.
            # Under _LOCK: the pipeline's PST sensitive pass mutates the engine globals.
            with _LOCK:
                summ = run_inprocess(path, plate_mm=(plate_mm or 100), out_dir=out_dir,
                                     clf=True, blob=False, tag=tag, base=base)
        except Exception as e:  # surface a friendly message; keep the GUI alive
            raise PreciseUnavailable(
                "The in-process Precise pipeline failed:\n\n%s\n\n"
                "Published / Current / Sensitive modes still work." % e)
        csv_path = summ.get("csv") or os.path.join(out_dir, "precise_%s.csv" % tag)
        pdf = pd.read_csv(csv_path)
        overlay = summ.get("overlay")
        result = dict(base)
        result["precise"] = True
        result["precise_df"] = pdf
        result["precise_summary"] = summ
        result["precise_overlay"] = overlay
        result["precise_csv"] = csv_path
        result["n_plaques"] = int(summ.get("n_final", len(pdf)))
        _pl = _precise_plaques_from_df(pdf, base.get("pxl_per_mm"))
        _adopt_precise_plaques(result, _pl, pdf)
        return result

    # ---- TWO-ENV SUBPROCESS fallback (run-from-source with separate plaque/plaqseg envs) #
    # run_precise.py is launched with the running interpreter, which from source is the
    # 'plaque' env python (a real interpreter that can run the .py and import plaque_gui).
    py = sys.executable
    if getattr(sys, "frozen", False):
        # In a PyInstaller build sys.executable IS the GUI binary: launching it with a .py
        # argument opened a second app window (AUDIT-2026-10.md). Use the plaque env.
        from app import env_paths
        py = env_paths.find_env_python("plaque")
        if not py:
            raise PreciseUnavailable(
                "Precise needs the 'plaqseg' two-env setup, but no 'plaque' conda environment "
                "was found to drive it from this installed app. Install the Full build, or "
                "run from source.")
    cmd = [py, runner, "--image", path, "--out", out_dir,
           "--tag", tag, "--plate-mm", str(plate_mm or 100)]
    if progress:
        progress("Running Precise pipeline (PST + PlaqSeg)… this can take a minute.")
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as e:
        raise PreciseUnavailable("Could not launch the Precise runner: %s" % e)
    except subprocess.TimeoutExpired:
        raise PreciseUnavailable("The Precise pipeline timed out (>%ds)." % timeout)

    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        msg = "\n".join(tail[-8:]) if tail else "unknown error"
        raise PreciseUnavailable(
            "The Precise pipeline failed to complete.\n\n" + msg +
            "\n\nThis usually means the PlaqSeg env or model is misconfigured. "
            "Published / Current / Sensitive modes still work.")

    csv_path = os.path.join(out_dir, "precise_%s.csv" % tag)
    if not os.path.exists(csv_path):
        raise PreciseUnavailable("The Precise pipeline produced no output CSV.")

    pdf = pd.read_csv(csv_path)
    summ = {}
    sum_path = os.path.join(out_dir, "summary_%s.json" % tag)
    if os.path.exists(sum_path):
        try:
            summ = json.load(open(sum_path))
        except Exception:
            summ = {}
    overlays = glob.glob(os.path.join(out_dir, "precise_overlay_%s.jpg" % tag))
    overlay = overlays[0] if overlays else None

    result = dict(base)
    result["precise"] = True
    result["precise_df"] = pdf
    result["precise_summary"] = summ
    result["precise_overlay"] = overlay
    result["precise_csv"] = csv_path
    result["n_plaques"] = int(summ.get("n_final", len(pdf)))
    _pl = _precise_plaques_from_df(pdf, base.get("pxl_per_mm"))
    _adopt_precise_plaques(result, _pl, pdf)
    return result


def _adopt_precise_plaques(result, plaques, pdf):
    """Put the Precise detections into the result, or fail loudly. The old code kept the
    Current(-small) plaques while reporting Precise's count whenever the CSV could not be
    mapped (no mm calibration), so the table and CSV silently showed another engine's
    plaques under the Precise label (AUDIT-2026-10.md, PT-32)."""
    if plaques:
        result["plaques"] = plaques
    elif pdf is not None and len(pdf) > 0:
        raise PreciseUnavailable(
            "Precise found %d plaques but they could not be mapped onto the image (no X/Y or "
            "size columns). The result was NOT shown to avoid presenting another engine's "
            "plaques as Precise." % len(pdf))
    else:
        result["plaques"] = []
    result["n_plaques"] = len(result["plaques"])
    result["published"] = False


def reading_order_key(p):
    """Sort key that numbers plaques the way the Measure tab and the user guide do: #1 is the
    topmost plaque, counting downward, left-to-right between plaques at the same height.
    The ONE definition of that order: the canvas (PlaqueCanvas._reorder) and the Batch tab's
    per-image outputs both sort with it, so plaque #7 in a batch CSV / annotated image is
    plaque #7 when the same plate is opened in Measure (CT-R1 F17)."""
    c = p["center"]
    return (c[1], c[0])


def reading_order(plaques):
    """`plaques` as a new list in reading_order_key order (stable; the input is untouched)."""
    return sorted(plaques, key=reading_order_key)


def compare_images(directory):
    """The images a Compare run analyses in `directory`: the images directly in it, by the
    SAME rule as the Batch tab (batch_measure.find_images: sub-folders are not searched,
    CT-R2 N11), and the list the run itself is given, so the tab's "no images" check can
    never disagree with the engine (CT-R1 F2)."""
    from app import batch_measure
    return batch_measure.find_images(directory)


def run_compare(directory, plate_mm=None, small=False, blank=None, flat=None, dark=None,
                core=1.0, group_by_prefix=False, dilution=None, volume_ul=None,
                watershed=False, published=False, out_dir="out_turbidity", key_on_figure=True,
                scale=None):
    """Batch cross-phage turbidity. Writes per_phage.csv/qc.csv/figures into out_dir and
    returns the plaque-level DataFrame, out_dir and `figures`: the records of the figures
    THIS run wrote (plaque_turbidity.write_plots), which is exactly what the tab shows --
    never a glob of the folder, which also matched an earlier run's files (CT-R1 F4).

    ``scale`` = the tab's Plaque size ("auto" / "standard" / "small", CT-R2 N1): the plaques
    are detected exactly as the Measure and Batch tabs detect them with engine Current.

    L12 security-1: raises batch_measure.OutputFolderError, before anything is measured, when
    out_dir/run_metadata.json is a link (it is written twice, here and by plaque_turbidity)."""
    import plaque_turbidity as ptb
    from app import batch_measure
    batch_measure._refuse_link(os.path.join(out_dir, "run_metadata.json"), out_dir)
    overlays = []
    with _LOCK:
        pst.use_published = bool(published)
        pst.watershed_enabled = bool(watershed) and not bool(published)
        pst.sensitive = False            # never inherit a Measure-tab Sensitive run (PT-29)
        pst.small_plaques = bool(small)
        df = ptb.run_batch(
            directory, str(plate_mm) if plate_mm else None, bool(small),
            blank or None, flat or None, out_dir,
            group_by_prefix=bool(group_by_prefix), dark_path=dark or None,
            core_frac=float(core), make_overlays=True,
            dilution=dilution, volume_ul=volume_ul, make_plots=False,
            key_on_figure=bool(key_on_figure), overlay_records=overlays,
            images=compare_images(directory),
            scale=(pgui.resolve_scale(scale, small) if (scale and not published) else None))
    warnings = compare_plate_warnings(df)
    if warnings:
        _add_to_metadata(out_dir, {"plate_warnings": warnings})
    # Plotting runs here, on the caller's (worker) thread, AFTER the engine lock is released.
    figures = ptb.write_plots(df, out_dir, key_on_figure=bool(key_on_figure))
    return {"df": df, "out_dir": out_dir, "figures": figures, "overlays": overlays,
            "plate_warnings": warnings}


def compare_plate_warnings(df):
    """{plate: [warning]} for a Compare run's plaque table (plate_warnings, the one call; the
    diameters in px from AREA_PXL, the scale from DIAMETER_MM, the QC flags when present)."""
    import math
    import plaque_qc
    out = {}
    if df is None or not len(df) or "PLATE" not in df.columns:
        return out
    fcol = plaque_qc.flag_column(df)
    for plate, g in df.groupby("PLATE", sort=False):
        dpx = [2.0 * math.sqrt(max(float(a), 0.0) / math.pi) for a in g["AREA_PXL"]]
        mm = None
        try:
            ratios = [float(d) / p for d, p in zip(g["DIAMETER_MM"], dpx) if p > 0 and float(d) > 0]
            mm = (sum(ratios) / len(ratios)) if ratios else None
        except (TypeError, ValueError):
            mm = None
        w = plate_warnings(diams_px=dpx, mm_per_px=mm,
                           flags=(g[fcol].tolist() if fcol is not None else None))
        if w:
            out[str(plate)] = w
    return out


def _add_to_metadata(out_dir, extra):
    """Merge `extra` into out_dir/run_metadata.json (best effort; never through a link)."""
    import json
    from app import batch_measure
    path = os.path.join(out_dir, "run_metadata.json")
    try:
        batch_measure._refuse_link(path, out_dir)
        with open(path, encoding="utf-8") as fh:
            meta = json.load(fh)
        meta.update(extra)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
    except batch_measure.OutputFolderError as exc:
        print("  (run_metadata.json was not completed: %s)" % exc)
    except (OSError, ValueError):
        pass


def render_compare_figures(df, out_dir, key_on_figure=True, overlays=None):
    """Re-draw the Compare figures of the run whose plaque table is `df`, with or without
    the legend key on the figure (the tab's "Place key on figure" switch), AND the run's QC
    overlays from their records (CT-R2 N8: the switch left the overlays' key stale). Same
    code as the run itself, so the result has the same shape as run_compare's."""
    import plaque_turbidity as ptb
    figures = ptb.write_plots(df, out_dir, key_on_figure=bool(key_on_figure))
    overlays = ptb.redraw_overlays(overlays, out_dir, key_on_figure=bool(key_on_figure))
    return {"df": df, "out_dir": out_dir, "figures": figures, "overlays": overlays}


def save_compare_keys(figures, dest_dir):
    """Write the stand-alone legend key (+ legend text) of every figure record in `figures`
    into `dest_dir`, in the figure's own formats. Each key is the one its figure was drawn
    with (the record carries it), so this can never be a stale copy. Returns the paths. Raises
    batch_measure.OutputFolderError, with nothing written, when one of the files is a link."""
    import plaque_turbidity as ptb
    from app import batch_measure
    legend_key = ptb._legend_key_module()        # the helper the figures themselves used
    if legend_key is None:
        raise RuntimeError("the legend-key helper (plaque_stats/legend_key.py) is not installed")
    os.makedirs(dest_dir, exist_ok=True)
    jobs, out = [], []
    for f in figures or []:
        key = f.get("key")
        if not key or not key.get("entries"):
            continue
        base = os.path.join(dest_dir, os.path.splitext(os.path.basename(f["png"]))[0])
        formats = [os.path.splitext(p)[1].lstrip(".") for p in f.get("files", [])] or ["png"]
        for end in ["_legend_key.%s" % fmt for fmt in formats] + ["_legend_text.txt"]:
            batch_measure._refuse_link(base + end, dest_dir)
        jobs.append((key, base, formats))
    for key, base, formats in jobs:
        out.extend(legend_key.write_key_files(key, base, formats, dpi=300))
    return out


NO_STATISTICS = "not in this build (SciPy is not bundled)"


def check_statistics():
    """Whether the self-tests (smoke, ui.uitest) test the statistics. The Lite / onedir Windows
    builds leave SciPy out on purpose (build/plaque_app.spec, plaque_app_onedir.spec), so there
    those checks are reported as absent, not failed. A build that is MEANT to carry statistics sets
    PLAQUE_SMOKE_REQUIRE_STATS=1 (build_macos.sh does), and then a missing SciPy fails the gate
    like any other error."""
    import importlib.util
    need_stats = os.environ.get("PLAQUE_SMOKE_REQUIRE_STATS", "") not in ("", "0", "false", "False")
    return need_stats or importlib.util.find_spec("scipy") is not None


def smoke(extra=None):
    """Headless self-test used as the M0 packaging acceptance gate (works in the frozen exe)."""
    import cv2
    print("python  :", sys.version.split()[0])
    print("numpy   :", numpy_version())
    print("opencv  :", cv2.__version__)
    try:
        import pillow_heif  # noqa: F401
        print("heif    : available")
    except Exception as e:
        print("heif    : MISSING ->", e)

    ok = numpy_version().startswith("1.")          # the numpy<2 hard pin
    targets = [extra] if extra else [resource_path("sample.tif"), resource_path("sample.heic")]
    for p in targets:
        try:
            r = detect_single(p, plate_mm=100)
            print(f"  {os.path.basename(p)}: {r['n_plaques']} plaques  (cal={r['pxl_per_mm']})")
            ok = ok and r["n_plaques"] > 0
        except Exception as e:
            print(f"  {os.path.basename(p)}: ERROR {e}")
            ok = False
    with_stats = check_statistics()
    for name, check in (("stats", _smoke_stats), ("agreement", _smoke_agreement)):
        if not with_stats:
            print(f"  {name}: {NO_STATISTICS}")
            continue
        try:
            print(f"  {name}: {check()}")
        except Exception as e:                       # noqa: BLE001 -- report, then fail the gate
            import traceback
            traceback.print_exc()
            print(f"  {name}: ERROR {type(e).__name__}: {e}")
            ok = False
    print("SMOKE", "OK" if ok else "FAIL")
    return 0 if ok else 1


def _stats_engine():
    """The statistics engine module (plaque_stats/plaque_stats.py), found the way the Analyze tab
    finds it (app/study_tab.py _engine; not imported from there, which would load Qt): the
    package import of a source checkout or the frozen app, or -- when something already imported
    the engine FILE under the top-level name 'plaque_stats' (the standalone app's own layout, and
    tests that put plaque_stats/ on sys.path) -- that module itself."""
    try:
        from plaque_stats import plaque_stats as ps
        return ps
    except ImportError:
        m = sys.modules.get("plaque_stats")
        if m is not None and hasattr(m, "run_stats"):
            return m
        raise


def _smoke_stats():
    """One small statistics analysis through the engine the Analyze tab uses (plaque_stats run on
    its own example data set, written by make_example into a temp folder): proves SciPy / pandas
    / matplotlib work together in this build. Raises on any error or a missing result."""
    import contextlib
    import io
    import shutil
    import tempfile
    import matplotlib
    matplotlib.use("Agg", force=True)
    ps = _stats_engine()
    tmp = tempfile.mkdtemp(prefix="plaque_smoke_stats_")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            ps.make_example(tmp)
            res = ps.run({**ps.DEFAULTS, "data": os.path.join(tmp, "example_data_long.csv"),
                          "value": "diameter_mm", "out": os.path.join(tmp, "out"),
                          "formats": ["png"], "dpi": 40, "_stamp": "", "stats_table": False,
                          "legend_key": False})
        om = res["omni"]
        p = om.get("p")
        if p is None or not (0.0 <= float(p) <= 1.0):
            raise RuntimeError("the analysis gave no p-value (%r)" % (p,))
        pw = om.get("power") or {}
        if not pw.get("available"):
            raise RuntimeError("the power estimate is not available: %s" % pw.get("reason"))
        if not any(f.endswith(".png") for f in os.listdir(res["out"])):
            raise RuntimeError("the analysis wrote no figure")
        return "%s, p = %.3g, %d samples, detectable difference %.3g" % (
            om.get("test"), float(p), len(res["order"]), pw["detectable_diff"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _smoke_agreement():
    """One tool-vs-manual agreement computation (app/agreement.py, the Validate tab's maths):
    Bland-Altman, ICC(A,1) and its exact F interval. Raises on any error or a non-finite value."""
    import math
    from app import agreement as ag
    ref = [0.62, 0.71, 0.80, 0.95, 1.10, 1.22, 1.35, 1.51, 1.66, 1.80]
    tool = [0.64, 0.70, 0.83, 0.93, 1.13, 1.20, 1.38, 1.49, 1.70, 1.78]
    s = ag.compute(tool, ref)
    lo, hi = ag.icc_ci(tool, ref)
    vals = (s["bias"], s["loa_lo"], s["loa_hi"], s["icc"], s["r"], lo, hi)
    if not all(math.isfinite(v) for v in vals) or not (lo <= s["icc"] <= hi):
        raise RuntimeError("non-finite or inconsistent agreement statistics: %r" % (vals,))
    return "bias %.3g, ICC %.3f [%.3f, %.3f]" % (s["bias"], s["icc"], lo, hi)
