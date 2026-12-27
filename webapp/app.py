# webapp/app.py — Plaque Toolkit on the web (Shiny for Python).
# -----------------------------------------------------------------------------------------------
# Upload a plate photo -> set the dish size -> DETECT with the Precise engine (PST + PlaqSeg +
# ResNet gate, the SAME in-process code as the desktop app; Precise is not validated) -> see the annotated plate +
# a per-plaque table -> download the CSV / annotated image. Runs in any browser (incl. Chrome OS).
#
# Reuses the repo's engine directly (precise.pipeline.run_inprocess), so numbers match the desktop
# Full app. CPU inference is slower (~20-60 s/plate) but works on a free Hugging Face Space.
#
# Run locally:   shiny run --launch-browser webapp/app.py      (from the repo root, plaqueapp env)
# -----------------------------------------------------------------------------------------------
import atexit
import html
import importlib.util
import math
import os
import sys
import shutil
import tempfile

os.environ.setdefault("MPLBACKEND", "Agg")
# L12 SEC-S10: ultralytics' documented switches -- no online check, update check or telemetry, and
# no pip auto-install. Set BEFORE ultralytics is first imported; a value you set yourself wins.
os.environ.setdefault("YOLO_OFFLINE", "true")
os.environ.setdefault("YOLO_AUTOINSTALL", "false")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                       # repo root — where precise/, _plaqseg/, etc. live
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cv2
import numpy as np
import pandas as pd
from shiny import App, ui, render, reactive, req

# ------------------------------------------------------------------ engine ----
FIGURE_NAME = "plaque_annotated.jpg"

# L12 SEC-S9: every temp folder of the app is under one root, removed when the server exits.
_TMP_ROOT = tempfile.mkdtemp(prefix="plaque_web_")
atexit.register(shutil.rmtree, _TMP_ROOT, ignore_errors=True)


def _new_tmp(prefix):
    os.makedirs(_TMP_ROOT, exist_ok=True)       # a long-running host may have cleared /tmp
    return tempfile.mkdtemp(prefix=prefix, dir=_TMP_ROOT)


class _SessionFiles:
    """The one result folder a visitor's page still needs (for the overlay and downloads). It is
    per session, so one visitor's run never deletes another's result."""
    out_dir = None

    def purge(self):
        if self.out_dir:
            shutil.rmtree(self.out_dir, ignore_errors=True)
            self.out_dir = None


_ENGINE = None


def _engine():
    """app/engine_api.py, loaded by file path: `shiny run webapp/app.py` imports THIS file as the
    module `app`, which hides the repo's `app` package."""
    global _ENGINE
    if _ENGINE is None:
        spec = importlib.util.spec_from_file_location("plaque_engine_api",
                                                      os.path.join(ROOT, "app", "engine_api.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _ENGINE = mod
    return _ENGINE


def _read_bgr(path):
    """The pixels Precise measured on (the same read as precise/pipeline.py)."""
    bgr = cv2.imread(path)
    if bgr is None:
        from PIL import Image
        bgr = cv2.cvtColor(np.array(Image.open(path).convert("RGB")), cv2.COLOR_RGB2BGR)
    return bgr


# L12 V-web-4 (legend-key rule): the dish circle, dashed as on the desktop Measure canvas, in a
# colour NO plaque class has. The canvas's orange (255, 165, 0) could not be told from "classic
# detector only" (255, 170, 0) in the key. Red reads on dark and on pale lawns.
DISH_RGB, DISH_STYLE = (228, 26, 28), "dashed"
DISH_NAME = "dish outline used for the mm scale"


def _plate_figure(bgr, df, mm_per_px, plate, out_dir):
    """L12 legend-key rule: the annotated plate as the desktop app draws a Precise result, its
    legend key, and the key files beside it. Plaque #n is row n of the CSV. A detected dish
    (``plate``) is drawn and keyed too, so the visitor can check what the mm scale came from.
    Returns (figure_path, key); key is None when nothing was outlined."""
    eng = _engine()
    pgui = eng.pgui
    plaques = eng.precise_plaques_from_df(df, mm_per_px)
    figure = pgui.annotate_plaques(bgr, plaques, mm_per_px, plate=plate, precise=True)
    tagged = [dict(p) for p in plaques]              # the key reads the flags the figure drew
    pgui.tag_qc(tagged, bgr, mm_per_px, plate=plate)
    key = pgui.plate_key(tagged, precise=True)
    if plate:
        circle = {"kind": "circle", "center": plate["center"], "radius": plate["radius"]}
        pgui.draw_outline(figure, circle, DISH_RGB, DISH_STYLE, pgui.figure_metrics(figure.shape)["line"])
        dish = pgui.outline_key([(DISH_NAME, DISH_RGB, DISH_STYLE)], title="Outlines")
        if key:                              # one key: the dish after the plaque classes
            dish["entries"] = key["entries"] + dish["entries"]
        key = dish
    path = pgui.write_figure(figure, os.path.join(out_dir, FIGURE_NAME))
    pgui.write_key_files_for(key, path)
    return path, key


def _figure_to_show(path, key, place_key):
    """The annotated plate, or (switch on) the same picture with the key placed beside it."""
    if not (place_key and key):
        return path
    pgui = _engine().pgui
    placed, _rect = pgui.place_key(_read_bgr(path), key)
    return pgui.write_figure(placed, os.path.splitext(path)[0] + "_with_key.jpg")


def _key_text(key):
    if not key:
        return ""
    from plaque_stats import legend_key
    return legend_key.text_starter(key)


ZERO_PLAQUE_HINT = ("No plaques found. Check that the whole dish is in the photo and in focus, and that "
                    "the dish diameter is right. If there are plaques on the plate, the desktop app "
                    "offers other ways of detecting them and lets you add plaques by hand.")


def _warnings(base, df, mm_per_px):
    """The warnings the desktop app's Measure tab shows for a Precise result: about the picture,
    the dish and the scale (from the detection), then about the sizes of the plaques found."""
    eng = _engine()
    out = list(base.get("dish_warnings") or [])
    out += eng.plate_warnings(eng.precise_plaques_from_df(df, mm_per_px), mm_per_px,
                              orig_bgr=base.get("orig_bgr"), plate=base.get("plate"))
    return [w.replace("in the app)", "in the desktop app)") for w in dict.fromkeys(out)]


def _summary_html(s, df):
    """The result box: counts and sizes (or why there are none), then the warnings."""
    n = s.get("n_final", len(df))
    box = ("<div style='border-left:4px solid %s;background:%s;padding:.6em 1em;"
           "border-radius:6px;margin-bottom:10px'>%s</div>")
    parts = ["<b>%d plaque%s</b>" % (n, "" if n == 1 else "s")]
    if s.get("median_diam_mm") is not None and s.get("mm_per_px"):
        parts += ["median \u00d8 <b>%.2f mm</b>" % s["median_diam_mm"],
                  "mean \u00d8 <b>%.2f mm</b>" % s["mean_diam_mm"],
                  "scale <b>%.4f mm/px</b>" % s["mm_per_px"]]
    elif n and not s.get("mm_per_px"):
        parts.append("no millimetre scale: DIAMETER_MM is 0 in the CSV, use DIAMETER_PXL (pixels)")
    if n:
        parts.append("density: %s" % s.get("density_regime", "?"))
    out = box % ("#0e7d5b", "#f0f7f4", " &nbsp;\u00b7&nbsp; ".join(parts))
    notes = list(s.get("web_warnings") or []) + ([] if n else [ZERO_PLAQUE_HINT])
    return out + "".join(box % ("#b45309", "#fff7ed", "\u26a0 " + html.escape(w)) for w in notes)


def _run_precise(image_path, plate_mm, clf, out_dir):
    """Call the repo's in-process Precise pipeline. Returns (summary, df, figure_path)."""
    import precise.pipeline as pipe
    summary = pipe.run_inprocess(image_path, plate_mm=float(plate_mm), out_dir=out_dir,
                                 clf=bool(clf))
    csv = summary.get("csv")
    df = pd.read_csv(csv) if csv and os.path.exists(csv) else pd.DataFrame()
    # AFTER the measurement, so it cannot change a number: the dish, the way the desktop app
    # gets it for a Precise run
    eng = _engine()
    flags = ("small_plaques", "sensitive", "watershed_enabled", "use_published")
    before = [getattr(eng.pst, f) for f in flags]    # the next upload finds the engine as it was
    try:
        base = eng.detect_single(image_path, plate_mm=float(plate_mm), small=True, legacy=True)
    finally:
        for f, v in zip(flags, before):
            setattr(eng.pst, f, v)
    figure, key = _plate_figure(_read_bgr(image_path), df, summary.get("mm_per_px"),
                                base.get("plate"), out_dir)
    summary["web_key"] = key
    summary["web_warnings"] = _warnings(base, df, summary.get("mm_per_px"))
    return summary, df, figure


def _measure_upload(files, src, name, plate_mm, clf):
    """Measure one upload. Our copy of the photo is deleted as soon as the run ends (Shiny
    deletes its own upload when the page is closed); the previous result is deleted first."""
    files.purge()
    upload = _new_tmp("upload_")
    try:
        img = os.path.join(upload, "plate" + (os.path.splitext(name)[1] or ".png"))
        shutil.copyfile(src, img)
        files.out_dir = _new_tmp("precise_web_")
        return _run_precise(img, plate_mm, clf, files.out_dir)
    except BaseException:
        files.purge()
        raise
    finally:
        shutil.rmtree(upload, ignore_errors=True)


# L12 SEC-S4 / SEC-S5: a small file can unpack to gigabytes, so both limits are checked from the
# file size and the image header, before anything decodes the pixels
MAX_UPLOAD_MB = 30
MAX_MEGAPIXELS = 60


class UploadRejected(ValueError):
    """An upload that is not measured; the message is what the visitor reads."""


def _too_many_pixels(size=""):
    return UploadRejected("This photo is %stoo large: the limit is %d megapixels. Make the photo "
                          "smaller (a dish about 2000 px across is plenty) and upload it again."
                          % (size, MAX_MEGAPIXELS))


def _check_upload(path):
    from PIL import Image
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    n = os.path.getsize(path)
    if n > MAX_UPLOAD_MB * 1024 * 1024:
        raise UploadRejected("This file is %.1f MB; the limit is %d MB. Resize the photo or save it "
                             "as a JPG, then upload it again." % (math.ceil(n * 10 / 1024.0 / 1024.0) / 10.0, MAX_UPLOAD_MB))
    damaged = ("This file could not be read as an image (it may be damaged or incomplete): export "
               "the photo again as a JPG or PNG and upload that.")
    try:
        with Image.open(path) as im:                 # reads the header only
            w, h = im.size
            if w * h > MAX_MEGAPIXELS * 1000000:
                raise _too_many_pixels("%d x %d px, which is " % (w, h))
            im.load()                                # within the limits: is it all there?
    except UploadRejected:
        raise
    except Image.DecompressionBombError:             # Pillow's own refusal, at about 179 MP
        raise _too_many_pixels()
    except Exception:                                # noqa: BLE001
        raise UploadRejected(damaged)


def _measure_checked(files, src, name, plate_mm, clf):
    files.purge()
    _check_upload(src)
    return _measure_upload(files, src, name, plate_mm, clf)


INTRO = ("Upload a photo of one Petri dish (JPG, PNG or TIFF, up to %d MB) and give the dish "
         "diameter: you get back the photo with each plaque outlined and numbered, and a table of "
         "plaque sizes to download." % MAX_UPLOAD_MB)

HELP = """
<div style="max-width:820px;line-height:1.5">
<h4>What this is</h4>
<p>The <b>Plaque Toolkit</b> measurement engine, in your browser. Upload a Petri-dish photo, tell it
the dish diameter, and it detects and measures the plaques with the <b>Precise</b> engine — the same
code as the desktop app (PST detector + PlaqSeg YOLO + a ResNet precision gate).</p>
<p><b>Precise is in-house and not validated</b>, and PlaqSeg itself is not peer-reviewed. The only citable
mode is <b>Published</b>, in the desktop app and on the command line.</p>
<h4>How to use it</h4>
<ol>
<li><b>Upload</b> a plate photo (JPG / PNG / TIFF, up to 30 MB and 60 megapixels). A flat, evenly lit, top-down shot works best.</li>
<li>Set the <b>dish diameter (mm)</b> — the true outer dish size (e.g. 90 mm). This is the scale, so
   get it right: every size depends on it.</li>
<li>Click <b>Measure</b>. On a free CPU host the first run wakes the server and can take ~1 min;
   after that ~20–60 s per plate.</li>
<li>Read the <b>annotated plate</b> + the <b>measurements</b> table (area-equivalent diameter,
   <code>d = 2·√(A/π)</code>), and <b>download</b> the CSV / image.</li>
</ol>
<h4>Good to know</h4>
<ul>
<li><b>Diameters are area-equivalent</b> (the diameter of a circle with the same area). The toolkit's
   comparison with manual Fiji tracing (100 plaques, ICC 0.974; see the repo's <code>validation/</code>)
   does not record which engine was used.</li>
<li>Precise is <b>conservative on very dense plates</b> (it under-counts rather than guessing). For
   crowded plates, the desktop app adds manual add/erase tools.</li>
<li>Nothing is kept: your photo and results are held in temporary folders only while this page is
   open, and deleted when you close it. (If the server is stopped abruptly, temporary files can
   remain until the host clears them.)</li>
</ul>
</div>
"""

# L12 V-web-6: the page title does not wrap by default, so on a 390 px phone it was cut off and
# the whole page scrolled sideways
TITLE_CSS = ".bslib-page-title{white-space:normal;min-width:0;overflow-wrap:anywhere}"

app_ui = ui.page_sidebar(
    ui.sidebar(
        ui.input_file("image", "Plate photo", accept=["image/*", ".tif", ".tiff", ".jpg", ".jpeg", ".png", ".bmp"]),
        ui.input_numeric("plate_mm", "Dish diameter (mm)", 90, min=10, max=200, step=1),
        ui.input_checkbox("clf", "Precision gate (ResNet filter) — recommended", True),
        ui.input_action_button("go", "Measure", class_="btn-primary"),
        ui.output_ui("status"),
        width=320,
    ),
    ui.head_content(ui.tags.style(TITLE_CSS)),
    ui.p(INTRO),
    ui.navset_tab(
        ui.nav_panel("Result",
                     ui.output_ui("summary_box"),
                     ui.input_switch("place_key", "Place key on figure", False),
                     ui.output_image("overlay", height="auto"),
                     ui.download_button("dl_overlay", "Download annotated image"),
                     ui.output_ui("key_box")),
        ui.nav_panel("Measurements",
                     ui.output_data_frame("table"),
                     ui.download_button("dl_csv", "Download CSV")),
        ui.nav_panel("How to use", ui.HTML(HELP)),
    ),
    title="Plaque Toolkit — measure plaques online",
)


def server(input, output, session):
    result = reactive.value(None)          # (summary, df, overlay_path) or None
    busy = reactive.value(False)
    todo = reactive.value(None)             # the clicked measurement, until it is done
    files = _SessionFiles()
    session.on_ended(files.purge)           # L12 SEC-S9: closing the page deletes the result

    @reactive.effect
    @reactive.event(input.go)
    def _clicked():
        f = input.image()
        if not f:
            ui.notification_show("Upload a plate photo first.", type="warning")
            return
        busy.set(True)
        result.set(None)
        todo.set({"src": f[0]["datapath"], "name": f[0]["name"], "plate_mm": input.plate_mm(),
                  "clf": input.clf(), "page_told": False})

    @reactive.effect
    def _measure():
        job = todo.get()
        if job is None:
            return
        if not job["page_told"]:
            # perf-12: the page is redrawn only when an update ends, so "Working..." never showed.
            # End this one, and measure in the next.
            job["page_told"] = True
            reactive.invalidate_later(0.1)
            return
        try:
            with ui.Progress(min=0, max=1) as p:
                p.set(0.1, message="Detecting plaques…",
                      detail="Precise engine on CPU — this can take ~20–60 s.")
                summary, df, overlay = _measure_checked(files, job["src"], job["name"],
                                                        job["plate_mm"], job["clf"])
                p.set(1.0, message="Done")
            result.set((summary, df, overlay))
        except UploadRejected as e:
            ui.notification_show(str(e), type="error", duration=None)
        except Exception as e:                              # noqa: BLE001
            first = (str(e).strip().splitlines() or [type(e).__name__])[0]
            ui.notification_show("Measurement failed: %s" % first, type="error", duration=None)
            result.set(None)
        finally:
            todo.set(None)
            busy.set(False)

    @render.ui
    def status():
        if busy.get():
            return ui.p("Working… please wait.", style="color:#b45309;font-weight:600")
        r = result.get()
        if r is None:
            return ui.p("Upload a plate, set the dish size, and click Measure.", style="color:#667")
        return ui.p("✓ Done — see the Result and Measurements tabs.", style="color:#0e7d5b;font-weight:600")

    @render.ui
    def summary_box():
        r = result.get()
        if r is None:
            return ui.HTML("")
        s, df, _ = r
        return ui.HTML(_summary_html(s, df))

    def _figure():
        """The figure of the CURRENT result, with the key on it when the switch is on."""
        r = result.get()
        req(r is not None)
        s, _, path = r
        req(path and os.path.exists(path))
        return _figure_to_show(path, s.get("web_key"), input.place_key())

    @render.image
    def overlay():
        path = _figure()
        return {"src": path, "width": "100%", "style": "max-width:900px;border-radius:8px"}

    @render.ui
    def key_box():
        r = result.get()
        req(r is not None)
        key = r[0].get("web_key")
        if not key:
            return ui.p("No plaques are outlined on this image, so there is no legend key.",
                        style="margin-top:1em")
        return ui.div(
            ui.h5("Legend key", style="margin-top:1em"),
            ui.output_image("key_image", height="auto"),
            ui.div(ui.download_button("dl_key", "Download key (JPG)"),
                   ui.download_button("dl_key_png", "Download key (PNG)"),
                   style="display:flex;gap:.5em;flex-wrap:wrap;margin:.5em 0"),
            ui.tags.label("Legend text starter (copy and edit)", **{"for": "key_text"}),
            ui.tags.textarea(_key_text(key), id="key_text", readonly="readonly", rows="4",
                             class_="form-control", style="max-width:900px"),
            ui.p("Plaque numbers follow the row order of the CSV.", style="color:#667"))

    def _key_file(ext):
        r = result.get()
        req(r is not None and r[0].get("web_key"))
        path = "%s_legend_key.%s" % (os.path.splitext(r[2])[0], ext)
        req(os.path.exists(path))
        return path

    @render.image
    def key_image():
        return {"src": _key_file("png"), "alt": "Legend key", "style": "max-width:min(100%,320px)"}

    @render.data_frame
    def table():
        r = result.get()
        req(r is not None)
        _, df, _ = r
        return df

    # ---- downloads ----
    @render.download(filename="plaque_measurements.csv")
    def dl_csv():
        r = result.get(); req(r is not None)
        _, df, _ = r
        yield df.to_csv(index=False)

    @render.download(filename=FIGURE_NAME)
    def dl_overlay():
        with open(_figure(), "rb") as fh:
            yield fh.read()

    @render.download(filename="plaque_annotated_legend_key.jpg")
    def dl_key():
        with open(_key_file("jpg"), "rb") as fh:
            yield fh.read()

    @render.download(filename="plaque_annotated_legend_key.png")
    def dl_key_png():
        with open(_key_file("png"), "rb") as fh:
            yield fh.read()


app = App(app_ui, server)
