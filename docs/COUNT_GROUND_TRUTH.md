# Count accuracy: what can be claimed, and how to measure it

## What cannot be claimed today
The repository cannot support a statement of how accurately the toolkit **counts** plaques:

- ground-truth label files are archived for only two plates (IMG_3907, IMG_3912);
- the plate photos are not in the repository;
- many of those labels are engine-made contours kept by the labeller (`source` = `auto` or `region`),
  so a match can be the engine compared with itself.

The figures in [VALIDATION_RESULTS.md](VALIDATION_RESULTS.md) are a local record with those limits. The
100-plaque Fiji comparison is about **size** of plaques already found, not about counting.

## Labelling protocol (proposed)
Proposed by an internal review: the plate design, the blank lawns, double labelling from scratch, the
label file beside the photo, consensus with agreement between labellers, and per-cell scores. The
rest is practical detail added here. It has not yet been carried out.

1. **Plates:** 12–16 plates covering small/large plaques × sparse/dense × with/without halo (a 2×2×2
   design, at least one plate per cell, preferably two), plus 4 blank lawns.
2. **Freeze first:** photograph all plates and fix the toolkit version, engine and Plaque size before
   anyone looks at results.
3. **Label from scratch, twice.** Two people label every plate independently (one person twice, days
   apart, is weaker: say so). Start empty: in the **Measure** tab, Shift-drag a box round all
   detections and press Delete, check the table is empty, then add plaques by hand. Do not keep any
   detected outline.
4. **Save** each labelling with **More ▾ → Ground-truth labels…** (schema `plaque-groundtruth-v1`)
   beside the photo, named with the labeller. Keep the photo with the labels.
5. **Report agreement between the labellers** first. It limits what any engine score can mean.
6. **Consensus:** resolve disagreements together, without engine output, into one label file per plate.
7. **Score** each engine against the consensus (**Validate** tab). Report precision, recall and F1
   **per cell** of the design and per plate, and false positives per blank lawn. Do not report only a
   pooled figure.

For size claims, trace outlines with **Draw shape** or in Fiji. An outline made with a click is traced
by the toolkit's own method, so it is not independent for size.
