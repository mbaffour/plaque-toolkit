"""The legend key of a Batch run's annotated images, for the Batch tab (L12 UX-U11, the standing
figure rule). Nothing is drawn or worded here: the outline classes, their colours and names are
plaque_gui's, the key and its sentence plaque_stats/legend_key.py's.

batch_measure writes each annotated image's own key beside it but does not return the keys, so
they are rebuilt from the run's plaque table (all_df: SOURCE, OVERLAP and QC_FLAG are exactly what
an outline's class is decided from). A key therefore always describes the run on screen."""
import os

import plaque_gui as pgui


def _rows(all_df, images):
    if all_df is None or not len(all_df) or "SOURCE" not in getattr(all_df, "columns", ()):
        return []
    df = all_df[all_df["IMAGE"].isin(list(images))]
    return [({"source": s, "qc_flag": f if isinstance(f, str) else ""}, o == "yes")
            for s, f, o in zip(df["SOURCE"], df["QC_FLAG"], df["OVERLAP"])]


def run_key(all_df, images, precise=False):
    """The key of every outline class present on the annotated images `images` together, or None
    when they hold no plaque. For ONE image it is the key drawn on, and saved beside, that image
    (plaque_gui.plate_key; pinned by tests/test_l12_ui.py)."""
    rows = _rows(all_df, images)
    present = {pgui.plaque_class(p, ov) for p, ov in rows}
    spec = []
    for k in pgui.CLASS_ORDER:
        if k not in present:
            continue
        _n, rgb, line = pgui.PLAQUE_CLASSES[k]
        name = pgui.class_name(k, precise)
        if k == "nosize":
            why = [pgui._NOSIZE_REASON.get(pgui.size_note(p)) for p, _ov in rows]
            name = "%s: %s" % (name, " / ".join(dict.fromkeys(w for w in why if w)))
        spec.append((name, rgb, line))
    return pgui.outline_key(spec)


def run_text(all_df, images, precise=False):
    """The legend text starter of run_key ('' for no plaque). Also '' when the legend-key helper
    cannot be imported: as on the Measure canvas, a key never blocks showing a run's results."""
    try:
        key = run_key(all_df, images, precise)
        if not key:
            return ""
        from plaque_stats import legend_key
        return legend_key.text_starter(key)
    except ImportError:
        return ""


def save_keys(all_df, images, dest_dir, precise=False):
    """Write the stand-alone key + legend text of each image in `images` that has plaques, under
    the names and formats the batch itself uses (out_<name>_legend_key.*), and for several images
    also one key covering them all (batch_legend_key.*). Returns the paths."""
    from plaque_stats import legend_key
    out = []
    keyed = []
    for image in images:
        key = run_key(all_df, [image], precise)
        if key:
            keyed.append(image)
            out += pgui.write_key_files_for(key, os.path.join(dest_dir, "out_" + image))
    if len(keyed) > 1:
        out += legend_key.write_key_files(run_key(all_df, keyed, precise),
                                          os.path.join(dest_dir, "batch"), formats=("png", "svg", "pdf"))
    return out
