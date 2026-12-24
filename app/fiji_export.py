"""app/fiji_export.py — one bundle that makes app<->Fiji plaque correspondence exact.

From the editor's plaques + image it writes, into a folder:
  * ``<name>_plate.tif``        calibrated crop (mm baked in) to open in Fiji
  * ``<name>_RoiSet.zip``       ImageJ ROIs (oval / polygon) in the crop's pixel frame,
                                ordered top-down so ROI #k == plaque #k
  * ``<name>_map.png``          the crop with numbered plaques (an at-a-glance map)
  * ``<name>_map_legend_key.png`` + ``<name>_map_legend_text.txt``  the map's legend key
  * ``<name>_registration.csv`` per-plaque crop-frame X/Y (px & mm) + the app measurements
  * ``<name>_fiji.txt``         how-to (calibration + the three ways to line plaques up)

Everything is expressed in the CROP's coordinate frame, which is exactly what Fiji reports
when you open ``<name>_plate.tif`` — so centroids, ROIs and numbers all line up.
"""
import os
import math

import numpy as np
import pandas as pd

from app import engine_api, imagej_roi
import plate_crop


# L12 UX-U11: the map draws one thing, a dot at each plaque centre with its number. The dot and
# its key entry read this one colour.
MAP_DOT_RGB = (255, 0, 0)


def map_key(n_plaques):
    """The legend key of ``<name>_map.png`` (None when the map has no plaques)."""
    if not n_plaques:
        return None
    from plaque_stats import legend_key
    colour = "#%02X%02X%02X" % MAP_DOT_RGB
    return legend_key.make_key([legend_key.entry("Plaque centres, numbered as in the app", colour,
                                                 kind="marker", marker="o", edge="none")],
                               fontsize=9.0, frameon=True)


def _contour_xy(p):
    c = np.asarray(p["contour"], dtype=float).reshape(-1, 2)
    return c[:, 0], c[:, 1]


def app_match_frame(plaques, orig_bgr, plate, ppm, published=None):
    """Return the app side for fiji_match.match(): INDEX, X, Y, DIAMETER in the CROP frame.

    Coordinates are millimetres when calibrated (ppm set), else crop pixels. This is the
    same frame Fiji sees when it opens the exported ``_plate.tif`` crop."""
    mm_per_px = ppm if ppm else 1.0        # `ppm` (det['pxl_per_mm']) is already mm-per-pixel
    x0, y0, _x1, _y1 = plate_crop.crop_box_from_plate(orig_bgr.shape, plate)
    rows = []
    for i, p in enumerate(plaques, start=1):
        cx, cy = p["center"]
        dia_px, _amm, dia_mm = _measure(p["area_pxl"], ppm, published)
        # Uncalibrated plate: report the PIXEL diameter rather than 0.0 mm, which made the
        # comparison show bias = -Fiji diameter (AUDIT-2026-10.md). X/Y are already px then.
        rows.append({"INDEX": i,
                     "X": (cx - x0) * mm_per_px, "Y": (cy - y0) * mm_per_px,
                     "DIAMETER": dia_mm if ppm else dia_px})
    return pd.DataFrame(rows, columns=["INDEX", "X", "Y", "DIAMETER"])


def _measure(area_pxl, ppm, published=None):
    import plaque_gui as pgui
    return pgui.measure(area_pxl, ppm, published)   # CT-R1 F7: the result's own engine flag


def save_bundle(plaques, orig_bgr, plate, ppm, lawn_gray, out_dir, base_name, published=None,
                key_on_figure=False):
    """Write the full Fiji registration bundle. Returns a dict of output paths + metadata.

    The map's legend key and legend text are always written beside it (L12 UX-U11);
    ``key_on_figure`` also places that key beside the map, leaving the map's own pixels as is."""
    import cv2
    import plaque_gui as pgui
    os.makedirs(out_dir, exist_ok=True)
    mm_per_px = ppm if ppm else None       # `ppm` (det['pxl_per_mm']) is already mm-per-pixel
    x0, y0, x1, y1 = plate_crop.crop_box_from_plate(orig_bgr.shape, plate)

    # 1) calibrated crop TIFF
    tiff_path = os.path.join(out_dir, f"{base_name}_plate.tif")
    info = plate_crop.save_plate_crop(orig_bgr, plate, mm_per_px, tiff_path, write_readme=False)

    # 2) measurements in the app's order/INDEX
    df = engine_api.measure_table(plaques, orig_bgr, ppm, lawn_gray, published=published, plate=plate)

    # 3) ROIs (crop frame) + registration rows + a numbered map
    crop = np.ascontiguousarray(orig_bgr[y0:y1, x0:x1]).copy()
    rois, reg, numbers = [], [], []
    dot_bgr = MAP_DOT_RGB[::-1]
    font = pgui.figure_metrics(crop.shape)          # the numbers in the key's own font and size
    for i, p in enumerate(plaques, start=1):
        cx, cy = p["center"]
        xc, yc = cx - x0, cy - y0
        if p.get("kind") == "circle":
            r = float(p.get("radius", math.sqrt(max(p["area_pxl"], 1) / math.pi)))
            rois.append((f"{i:04d}", imagej_roi.oval_roi(xc - r, yc - r, 2 * r, 2 * r)))
        else:
            xs, ys = _contour_xy(p)
            rois.append((f"{i:04d}", imagej_roi.polygon_roi(xs - x0, ys - y0)))
        row = df.iloc[i - 1]
        reg.append({"INDEX": i,
                    "X_CROP_PX": round(float(xc), 1), "Y_CROP_PX": round(float(yc), 1),
                    "X_MM": (round(float(xc) * mm_per_px, 3) if mm_per_px else ""),
                    "Y_MM": (round(float(yc) * mm_per_px, 3) if mm_per_px else ""),
                    "DIAMETER_MM": row["DIAMETER_MM"], "AREA_MM2": row["AREA_MM2"],
                    "MEAN_GRAY": row["MEAN_GRAY"], "TURBIDITY_REL": row["TURBIDITY_REL"],
                    "SOURCE": row["SOURCE"]})
        p0 = (int(round(xc)), int(round(yc)))
        cv2.circle(crop, p0, 3, dot_bgr, -1)
        _w, th = pgui.text_size(str(i), font["font_px"], font["stroke"])
        numbers.append((str(i), p0[0] + 5, p0[1] - 5 - th, font["font_px"], (255, 255, 255),
                        font["stroke"]))
    pgui._draw_texts(crop, numbers)                 # after every dot, so no dot covers a number

    roiset = os.path.join(out_dir, f"{base_name}_RoiSet.zip")
    imagej_roi.write_roiset(rois, roiset)
    map_path = os.path.join(out_dir, f"{base_name}_map.png")
    key = map_key(len(plaques))
    key_path, text_path = (os.path.join(out_dir, f"{base_name}_map_legend_{s}")
                           for s in ("key.png", "text.txt"))
    for stale in (key_path, text_path):             # a re-export with no plaques keeps none
        if os.path.exists(stale):
            os.remove(stale)
    if key_on_figure:
        crop, _rect = pgui.place_key(crop, key)
    pgui.pst.imwrite_checked(map_path, crop)        # never a silent False
    pgui.write_key_files_for(key, map_path)

    reg_cols = ["INDEX", "X_CROP_PX", "Y_CROP_PX", "X_MM", "Y_MM", "DIAMETER_MM",
                "AREA_MM2", "MEAN_GRAY", "TURBIDITY_REL", "SOURCE"]
    reg_path = os.path.join(out_dir, f"{base_name}_registration.csv")
    pd.DataFrame(reg, columns=reg_cols).to_csv(reg_path, index=False)

    readme = _write_readme(out_dir, base_name, info, len(plaques))
    if key is None:
        key_path = text_path = None
    return {"tiff": info["tiff"], "roiset": roiset, "map": map_path,
            "registration": reg_path, "readme": readme,
            "legend_key": key_path, "legend_text": text_path,
            "n": len(plaques), "calibrated": bool(mm_per_px), "out_dir": out_dir}


def _write_readme(out_dir, base_name, info, n):
    path = os.path.join(out_dir, f"{base_name}_fiji.txt")
    mm = info.get("mm_per_px")
    L = []
    L.append("FIJI REGISTRATION BUNDLE — line up the SAME plaques in Fiji and the app")
    L.append("=" * 68)
    L.append(f"Plaques: {n}   (numbered 1..N top-to-bottom, same as the app)")
    if mm:
        L.append(f"Scale  : 1 px = {mm:.5f} mm  ({1.0/mm:.2f} px/mm) — baked into the TIFF")
    else:
        L.append("Scale  : NONE (no dish detected) — set it in Fiji, or match by pixels")
    L.append("")
    L.append("FILES")
    L.append(f"  {base_name}_plate.tif        the plate crop — OPEN THIS in Fiji")
    L.append(f"  {base_name}_RoiSet.zip       the app's plaques as ImageJ ROIs (same order)")
    L.append(f"  {base_name}_map.png          the crop with plaque numbers drawn on")
    if n:
        L.append(f"  {base_name}_map_legend_key.png  the map's legend key")
        L.append(f"  {base_name}_map_legend_text.txt the same key as a sentence for a figure legend")
    L.append(f"  {base_name}_registration.csv per-plaque X/Y (px & mm) + app measurements")
    L.append("")
    L.append("THREE WAYS TO COMPARE THE SAME PLAQUE (use any / all):")
    L.append("")
    L.append("  A. LOAD THE APP'S OUTLINES (fastest, guarantees #k == #k)")
    L.append(f"     1. Open {base_name}_plate.tif in Fiji.")
    L.append("     2. Analyze > Tools > ROI Manager > More >> > Open… >  the RoiSet.zip.")
    L.append("     3. Set Measurements: tick Area, Centroid, Feret's, Display label.")
    L.append("     4. ROI Manager > Measure. Row k is plaque #k in the app.")
    L.append("        (These are the app's regions — great for measurement agreement.)")
    L.append("")
    L.append("  B. MATCH YOUR OWN INDEPENDENT TRACES BY POSITION (best for validation)")
    L.append(f"     1. Open {base_name}_plate.tif (or your own image) and trace plaques")
    L.append("        yourself. Set Measurements MUST include 'Centroid' (X, Y) + Area.")
    L.append("     2. Measure all, File > Save As > Results.csv.")
    L.append("     3. Back in the app: 'Compare vs Fiji…' next to the table, pick that CSV.")
    L.append("        The app pairs each of your rows to the nearest plaque by location and")
    L.append("        prints the per-plaque differences — no matching numbers needed.")
    L.append("")
    L.append("  C. EYEBALL WITH THE MAP")
    L.append(f"     Keep {base_name}_map.png open beside Fiji to see which plaque is #k.")
    L.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return path
