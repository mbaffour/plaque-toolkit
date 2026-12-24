"""The legend key of a Batch run's annotated images, for the Batch tab (L12 UX-U11, the standing
figure rule). Nothing is drawn or worded here: the outline classes, their colours and names are
plaque_gui's, the key and its sentence plaque_stats/legend_key.py's.

batch_measure returns the key it built for each annotated image ({image file name: key}), and
carries the same dict on the plaque table (all_df.attrs["keys"], which is what the tab keeps).
A key therefore always describes the run on screen."""
import os

import plaque_gui as pgui


def plate_keys(all_df):
    """{image file name: key} of the run that made `all_df`; an image without plaques has none."""
    return getattr(all_df, "attrs", {}).get("keys") or {}


def run_key(all_df, images):
    """The key of every outline class present on the annotated images `images` together, or None
    when they hold no plaque. For ONE image it is that image's own key; for several, their keys'
    rows merged in plaque_gui's class order."""
    wanted = set(images)
    keys = [k for image, k in plate_keys(all_df).items() if image in wanted]
    if len(keys) < 2:
        return keys[0] if keys else None
    # a row's class is told by how it is drawn (colour + line style), in outline_key's own terms
    ref = pgui.outline_key([(c, pgui.PLAQUE_CLASSES[c][1], pgui.PLAQUE_CLASSES[c][2])
                            for c in pgui.CLASS_ORDER])
    drawn = [(e["colour"], e["linestyle"]) for e in ref["entries"]]
    names = [{} for _ in drawn]              # per class: the plates' row names, first seen first
    for key in keys:
        for e in key["entries"]:
            names[drawn.index((e["colour"], e["linestyle"]))][e["label"]] = None
    spec = []
    for c, labels in zip(pgui.CLASS_ORDER, names):
        if not labels:
            continue
        labels = list(labels)
        name = labels[0]
        if c == "nosize":                    # "size not used: why / why": every plate's reasons
            head = name.split(": ", 1)[0]
            why = dict.fromkeys(w for x in labels for w in x.split(": ", 1)[1].split(" / "))
            name = "%s: %s" % (head, " / ".join(why))
        _n, rgb, line = pgui.PLAQUE_CLASSES[c]
        spec.append((name, rgb, line))
    return pgui.outline_key(spec)


def run_text(all_df, images, precise=False):
    """The legend text starter of run_key ('' for no plaque). Also '' when the legend-key helper
    cannot be imported: as on the Measure canvas, a key never blocks showing a run's results.
    `precise` is not needed any more: the run's keys already carry their names."""
    try:
        key = run_key(all_df, images)
        if not key:
            return ""
        from plaque_stats import legend_key
        return legend_key.text_starter(key)
    except ImportError:
        return ""


def save_keys(all_df, images, dest_dir, precise=False, names=None):
    """Write the stand-alone key + legend text of each image in `images` that has plaques, under
    the names and formats the batch itself uses (out_<name>_legend_key.*), and for several images
    also one key covering them all (batch_legend_key.*). Returns the paths.

    `names` = {image file name: output name} of the run (batch_measure's "output_names"). x.tif and
    x.png are x_tif and x_png there; named by their stem, one key replaced the other here
    (L12 V-desktop-2). Without it the names come from the same rule, over the run's images."""
    from plaque_stats import legend_key
    if names is None:
        from app import batch_measure
        names = batch_measure.output_names(list(dict.fromkeys([*plate_keys(all_df), *images])))
    out = []
    keyed = []
    for image in images:
        key = run_key(all_df, [image])
        if key:
            keyed.append(image)
            stem, ext = os.path.splitext(image)
            out += pgui.write_key_files_for(
                key, os.path.join(dest_dir, "out_" + names.get(image, stem) + ext))
    if len(keyed) > 1:
        out += legend_key.write_key_files(run_key(all_df, keyed),
                                          os.path.join(dest_dir, "batch"), formats=("png", "svg", "pdf"))
    return out
