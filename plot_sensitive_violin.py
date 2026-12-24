"""Violin plot of plaque DIAMETER_MM per sample, pooled across each sample's replicate
plates, from the SENSITIVE-mode CSVs written by measure_samples.py.

Usage: python plot_sensitive_violin.py [--root "Plaques to measure"] [--mode sensitive] [--metric DIAMETER_MM]
                                        [--key-on-figure]

Beside <mode>_diameter_violin.png it writes <mode>_diameter_violin_legend_key.png and
<mode>_diameter_violin_legend_text.txt.
"""
import argparse, os, glob
import numpy as np
import pandas as pd
from summarize_plates import _safe_cell     # the one spreadsheet-formula guard
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
try:                                    # as make_figure.py: a standalone copy of this script
    from plaque_stats import legend_key  # still draws the figure, only the key is skipped
except Exception:                       # noqa: BLE001
    legend_key = None

# WT first (reference), then the variants. The author's strains; override with --order (PT-22).
ORDER = ["WT", "2-4", "DTR", "G12E", "I70T", "T65I", "T71A"]

# the figure is drawn from these and its legend key is built from them (L12 V-docs-3)
FACE, EDGE, BODY_ALPHA = "#4da3ff", "#1f4e79", 0.75
MEDIAN = "#10243a"
POINT, POINT_ALPHA = "#11335a", 0.18


def figure_key(labels):
    """One entry per plotted sample (all violins share one colour; the x axis names them), then
    the median bar and the single-plaque dots."""
    entries = [legend_key.entry(s, FACE, kind="patch", edge=EDGE, alpha=BODY_ALPHA, linewidth=1.0,
                                shape="rectangles") for s in labels]
    entries.append(legend_key.entry("median of the sample", MEDIAN, kind="line", linewidth=2.0))
    entries.append(legend_key.entry("single plaque", POINT, edge="none", alpha=POINT_ALPHA, size=4.0))
    return legend_key.make_key(entries, fontsize=8.0, frameon=False,
                               note="Violins: all plaques of a sample, replicate plates pooled.")


def main():
    global ORDER
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="Plaques to measure")
    ap.add_argument("--mode", default="sensitive")
    ap.add_argument("--metric", default="DIAMETER_MM")
    ap.add_argument("--order", default=None, help="comma-separated sample order for the x-axis / sheet order, e.g. 'WT,2-4,DTR' (default: %s; samples not listed follow, sorted)" % ",".join(ORDER))
    ap.add_argument("--key-on-figure", action="store_true",
                    help="also draw the legend key on the figure, outside the top-right corner "
                         "(the key is always written next to it)")
    a = ap.parse_args()
    if a.order:
        ORDER = [s.strip() for s in a.order.split(",") if s.strip()]
    if not os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), a.root)) and not os.path.isabs(a.root):
        pass
    root = a.root if os.path.isabs(a.root) else os.path.join(os.path.dirname(os.path.abspath(__file__)), a.root)

    data, labels, ns, n_plates, medians = [], [], [], [], []
    samples = [s for s in ORDER if os.path.isdir(os.path.join(root, s))]
    samples += [s for s in sorted(os.listdir(root))
                if os.path.isdir(os.path.join(root, s)) and s not in samples]

    pooled_rows = []
    for s in samples:
        vals, plates = [], 0
        for csvp in glob.glob(os.path.join(root, s, "*", "*_%s.csv" % a.mode)):
            try:
                df = pd.read_csv(csvp)
            except Exception:
                continue
            if a.metric not in df.columns:
                continue
            v = pd.to_numeric(df[a.metric], errors="coerce").dropna()
            v = v[v > 0]
            if len(v):
                vals.extend(v.tolist()); plates += 1
                for x in v.tolist():
                    pooled_rows.append({"sample": s, "plate": os.path.basename(os.path.dirname(csvp)), a.metric: x})
        if vals:
            data.append(np.array(vals)); labels.append(s); ns.append(len(vals))
            n_plates.append(plates); medians.append(float(np.median(vals)))

    if not data:
        raise SystemExit("No <photo>_%s.csv with a %s column found under %s (expected the layout "
                         "measure_samples.py writes: <root>/<SAMPLE>/<photo>/<photo>_%s.csv)"
                         % (a.mode, a.metric, root, a.mode))
    # save the pooled long-format data too
    # (names a spreadsheet would run as a formula get the toolkit's leading apostrophe, as in
    # SUMMARY.csv; a file without such names is byte-identical to before)
    pooled = pd.DataFrame(pooled_rows)
    for c in ("sample", "plate"):
        if c in pooled:
            pooled[c] = pooled[c].map(_safe_cell)
    pooled.to_csv(os.path.join(root, "%s_%s_pooled.csv" % (a.mode, a.metric)), index=False)

    fig, ax = plt.subplots(figsize=(11, 6.2))
    pos = np.arange(1, len(data) + 1)
    vp = ax.violinplot(data, positions=pos, showmedians=True, showextrema=False, widths=0.85)
    for b in vp["bodies"]:
        b.set_facecolor(FACE); b.set_edgecolor(EDGE); b.set_alpha(BODY_ALPHA)
    if "cmedians" in vp:
        vp["cmedians"].set_color(MEDIAN); vp["cmedians"].set_linewidth(2)
    # light jittered points for transparency about the underlying data
    rng = np.random.default_rng(0)
    for i, d in enumerate(data):
        x = pos[i] + (rng.random(len(d)) - 0.5) * 0.12
        ax.scatter(x, d, s=3, color=POINT, alpha=POINT_ALPHA, linewidths=0)
        ax.text(pos[i], -0.06, "n=%d\n(%d plates)\nmed %.2f" % (ns[i], n_plates[i], medians[i]),
                ha="center", va="top", fontsize=8, color="#445", transform=ax.get_xaxis_transform())

    ax.set_xticks(pos); ax.set_xticklabels(labels)
    ax.set_ylabel("Plaque diameter (mm)")
    ax.set_title("Plaque size by sample — %s mode (replicate plates pooled)" % a.mode.upper())
    ax.set_ylim(bottom=0)
    ax.margins(x=0.02)
    ax.grid(axis="y", alpha=0.25)
    note = ("Sensitive mode is the unvalidated high-recall setting (includes some false positives); "
            "plate is the experimental unit." if a.mode == "sensitive" else
            "Normal -small is the validated gate (drops sub-0.4 mm plaques); plate is the experimental unit.")
    ax.text(0.5, 1.06, note, transform=ax.transAxes, ha="center", va="bottom", fontsize=8, color="#a06010")
    fig.subplots_adjust(bottom=0.20, top=0.86)
    outp = os.path.join(root, "%s_diameter_violin.png" % a.mode)
    key = legend_key.attach(fig, figure_key(labels)) if legend_key else None
    if legend_key is None:
        print("NOTE: the legend key helper (plaque_stats/legend_key.py) was not found, so the "
              "figure is saved without a key.")
    if a.key_on_figure and key:
        legend_key.embed(ax, key)
        fig.savefig(outp, dpi=160, bbox_inches="tight")     # the key sits outside the axes
    else:
        fig.savefig(outp, dpi=160)
    print("SAVED", outp)
    if key:
        for path in legend_key.write_key_files(key, os.path.splitext(outp)[0], ("png",), dpi=160):
            print("SAVED", path)
    for lab, n, npl, med in zip(labels, ns, n_plates, medians):
        print("  %-6s n=%-5d plates=%d  median=%.3f mm" % (lab, n, npl, med))


if __name__ == "__main__":
    main()
