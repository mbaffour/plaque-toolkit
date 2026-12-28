"""Batch-measure plaque photos organised in sample subfolders, writing one output folder
per photo (inside its sample folder) with BOTH a normal (-small) and a sensitive result,
plus a dish-calibration check image.

Uses PST in CURRENT (corrected) mode: the dish is chosen as the roundest large contour so
the dark surround around the dish can't hijack the mm calibration. Same PST detection
algorithm (Trofimova & Jaschke 2021) — cite as PST.

Folder layout produced:
  <root>/<SAMPLE>/<photo>/<photo>_normal.csv      (+ _normal.<img>)
                          <photo>_sensitive.csv    (+ _sensitive.<img>)
                          <photo>_dish_check.jpg
                          <figure>_legend_key.<its format> (+ .png), <figure>_legend_text.txt
                            for each of the three pictures above that outlines something
  <root>/SUMMARY.csv

Usage:  python measure_samples.py [--root "Plaques to measure"] [--plate 100] [--key-on-figure]

Exit code 1 when a photo was left unmeasured because one of its result files is a symbolic link
(SUMMARY.csv and the console name the link); the other photos are measured all the same. Also 1,
with nothing measured, when SUMMARY.csv itself is a symbolic link.
"""
import argparse, os, csv, sys
import cv2
import plaque_gui as pgui
import plaque_size_tool as pst
from summarize_plates import _safe_cell     # L12 SEC-S2: the one spreadsheet-formula guard
from summarize_plates import refuse_link

IMG_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif")


# the dish-check circle, RGB as drawn
DISH_RGB = (255, 165, 0)


def move_key_files(saved_img, new_img):
    """L12 V-docs-3: save_results names its key files after out_<stem>; they follow the picture
    to <base>_<mode>. Keys of an earlier run go first, so a plate with no outline keeps none."""
    pgui.drop_key_files(new_img)
    old, new = os.path.splitext(saved_img)[0], os.path.splitext(new_img)[0]
    ends = ["_legend_key.%s" % f for f in pgui._key_formats(new_img)] + ["_legend_text.txt"]
    for end in ends:
        if os.path.exists(old + end):
            os.replace(old + end, new + end)


def refuse_linked(path):
    """L12 int6b-repair: raise LinkedOutputError when `path`, which this script itself is about to
    write, is a symbolic link. The sentence of the other result files (there is no -o here)."""
    try:
        refuse_link(path)
    except OSError as exc:
        raise pgui.LinkedOutputError(str(exc).replace(" with -o.", ".")) from None


def save_dish_check(ov, path, key_on_figure):
    """Write the dish-check picture, its legend key and legend text (L12 V-docs-3)."""
    key = None
    try:
        pgui.drop_key_files(path)
        key = pgui.outline_key([("dish circle used for the mm scale", DISH_RGB, "solid")],
                               title="Dish check")
        if key_on_figure:
            ov = pgui.place_key(ov, key)[0]
    except Exception as e:                        # a key must never stop a measurement
        print("NOTE: no legend key on %s (%s: %s)" % (path, type(e).__name__, e))
    cv2.imwrite(path, ov)
    try:
        pgui.write_key_files_for(key, path)
    except Exception as e:
        print("NOTE: no legend key file for %s (%s: %s)" % (path, type(e).__name__, e))


def measure_one(ppath, outdir, base, plate_mm, small=True, key_on_figure=False):
    """Run normal + sensitive on one photo; return a summary row dict."""
    row = {"photo": os.path.basename(ppath)}
    os.makedirs(outdir, exist_ok=True)
    dish_check = os.path.join(outdir, "%s_dish_check.jpg" % base)
    refuse_linked(dish_check)                     # before measuring, as save_results does for its own
    plate_info = None
    for mode, sens in (("normal", False), ("sensitive", True)):
        det = pgui.run_detection(ppath, str(plate_mm), small, sens)
        disp, orig, proc, plaques, ppm, cand, lawn, plate = det
        csv_path, img_path, n = pgui.save_results(plaques, orig, ppath, outdir, ppm, lawn,
                                                  write_key=True, key=key_on_figure)
        # rename the fixed-name outputs to <base>_<mode>.*
        new_csv = os.path.join(outdir, "%s_%s.csv" % (base, mode))
        new_img = os.path.join(outdir, "%s_%s%s" % (base, mode, os.path.splitext(img_path)[1]))
        os.replace(csv_path, new_csv)
        os.replace(img_path, new_img)
        move_key_files(img_path, new_img)
        if n and not os.path.exists(os.path.splitext(new_img)[0] + "_legend_text.txt"):
            print("NOTE: no legend key was written for %s (it needs matplotlib)" % new_img)
        row["%s_count" % mode] = n
        row["%s_mm_per_px" % mode] = round(ppm, 5) if ppm else None
        if mode == "normal":
            plate_info = (plate, orig)
            row["dish_diam_px"] = round(plate["diam_px"]) if plate else None
            row["dish_axis_ratio"] = round(plate["axis_ratio"], 3) if (plate and plate.get("axis_ratio")) else None
            if not plate:
                # No dish -> no mm calibration: every DIAMETER_MM in the CSV is 0. Say so in
                # the summary instead of leaving blanks that look like a clean run.
                row["dish_tilt_flag"] = "NO DISH"
            else:
                row["dish_tilt_flag"] = "TILTED?" if (plate.get("axis_ratio") and plate["axis_ratio"] > 1.03) else ""
    # dish-calibration check image (orange circle = dish used for mm scaling)
    if plate_info and plate_info[0]:
        plate, orig = plate_info
        ov = orig.copy()
        c = (int(plate["center"][0]), int(plate["center"][1]))
        cv2.circle(ov, c, max(int(plate["radius"]), 1), DISH_RGB[::-1], 6)
        save_dish_check(ov, dish_check, key_on_figure)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="Plaques to measure")
    ap.add_argument("--plate", default="100")
    ap.add_argument("--no-small", dest="small", action="store_false",
                    help="use the standard size gates instead of -small (the default here, "
                         "which can miss the dish on some large-plate photos)")
    ap.add_argument("--key-on-figure", action="store_true",
                    help="also place the legend key on each picture, in a margin beside it "
                         "(the key is always written next to it as <picture>_legend_key)")
    a = ap.parse_args()
    pst.use_published = False          # CURRENT (corrected) mode -> roundest-dish calibration
    pst.watershed_enabled = False

    root = a.root if os.path.isabs(a.root) else os.path.join(os.path.dirname(os.path.abspath(__file__)), a.root)
    summary = os.path.join(root, "SUMMARY.csv")
    try:
        refuse_linked(summary)
    except pgui.LinkedOutputError as e:
        sys.exit("ERROR: %s" % e)
    rows, linked = [], 0
    for sample in sorted(os.listdir(root)):
        sdir = os.path.join(root, sample)
        if not os.path.isdir(sdir):
            continue
        photos = sorted(f for f in os.listdir(sdir) if f.lower().endswith(IMG_EXT))
        for photo in photos:
            base = os.path.splitext(photo)[0]
            ppath = os.path.join(sdir, photo)
            outdir = os.path.join(sdir, base)
            try:
                r = measure_one(ppath, outdir, base, a.plate, a.small, a.key_on_figure)
                r = {"sample": sample, **r}
            except pgui.LinkedOutputError as e:
                # L12 int6b: the whole sentence (it names the link and what to do), and exit code 1
                linked += 1
                rows.append({"sample": sample, "photo": photo, "error": str(e)})
                print("NOT MEASURED  %s %s: %s" % (sample, photo, e))
                continue
            except Exception as e:
                # keep the count columns numeric/empty; the message goes in its own column
                r = {"sample": sample, "photo": photo, "error": "%s: %s" % (type(e).__name__, str(e)[:120])}
            rows.append(r)
            print("done  %-6s %-16s  normal=%s  sensitive=%s  dish_axis=%s%s" % (
                sample, r.get("photo"), r.get("normal_count"), r.get("sensitive_count"),
                r.get("dish_axis_ratio"), ("  " + r["dish_tilt_flag"]) if r.get("dish_tilt_flag") else ""))

    keys = ["sample", "photo", "normal_count", "sensitive_count", "dish_diam_px",
            "dish_axis_ratio", "dish_tilt_flag", "normal_mm_per_px", "sensitive_mm_per_px", "error"]
    with open(summary, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: _safe_cell(v) for k, v in r.items()})     # L12 SEC-S2
    print("SUMMARY_WRITTEN ->", summary, "| photos:", len(rows))
    if linked:
        print("%d of %d photos NOT MEASURED because of a link (see above)" % (linked, len(rows)))
    return 1 if linked else 0


if __name__ == "__main__":
    sys.exit(main())
