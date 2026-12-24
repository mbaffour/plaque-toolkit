# Validation data & figures — Plaque Toolkit

The **data and figures** behind the toolkit's local validation. The full write-up, interpretation and
limitations are in [`docs/VALIDATION_RESULTS.md`](../docs/VALIDATION_RESULTS.md); this folder is the
archived, reproducible evidence.

> **Scope & honesty.** A real, single-operator **local** validation on the authors' own plates — **not**
> an independent or peer-reviewed one. Only the **Published** engine is peer-reviewed; Precise / Sensitive
> / Current are in-house and validated *here, on these plates*. Plaque **photos are intentionally not
> included** (author data); the numbers, labels and figures below reproduce every result without them.

## Primary result — Toolkit vs manual Fiji/ImageJ (n = 100)

**`paired_toolkit_vs_fiji.csv`** — n = 100 plaques from [owner to confirm: N] plates (sampled randomly), each measured by both
the Plaque Toolkit and by independent manual tracing in Fiji/ImageJ. One row per plaque; these are pairs
only — plaque identity/coordinates are not needed for a method comparison.

**What the file does not record:** which plate each plaque came from, the engine, the Plaque size, the
mm per pixel, or the dish diameter used. It therefore cannot show which of those settings the agreement
applies to, and it does not support a per-plate analysis.

| column | meaning |
|---|---|
| `plaque_id` | row id (1–100) |
| `area_tool_mm2`, `area_fiji_mm2` | measured **area** (mm²) — the raw measurement |
| `diam_tool_mm`, `diam_fiji_mm` | **area-equivalent diameter**, `d = 2·√(A/π)` (derived from the areas) |

**Headline agreement** (reproduced from this file):

| metric | diameter | area |
|---|---|---|
| n | 100 | 100 |
| bias (Toolkit − Fiji) | **−0.028 mm** (−1.8%) | −0.069 mm² (−3.5%) |
| 95% limits of agreement | −0.146 … +0.089 mm | −0.342 … +0.204 mm² |
| **ICC(A,1)** | **0.974** | 0.973 |
| Pearson r | 0.979 | 0.978 |
| Lin's CCC | 0.974 | 0.973 |
| regression slope | 0.985 | 0.951 |

Strong agreement (ICC 0.97). The offset and scatter are roughly constant **in mm** (bias −0.028 mm, SD
of the differences 0.060 mm; regression of the difference on the mean: slope +0.006), so the
**percentage** error grows as plaques get smaller. By quarter of this file (25 plaques each, sorted by
Fiji diameter; range 0.84–2.20 mm):

| mean Fiji diameter | mean difference | mean absolute difference | mean absolute % difference |
|---:|---:|---:|---:|
| 1.15 mm | −0.015 mm | 0.063 mm | 5.8 % |
| 1.57 mm | −0.036 mm | 0.054 mm | 3.5 % |
| 1.69 mm | −0.028 mm | 0.034 mm | 2.0 % |
| 1.88 mm | −0.035 mm | 0.045 mm | 2.4 % |

Do not carry the 1.8 % figure to plaques smaller than these.

### `figures/`
Regenerated from `paired_toolkit_vs_fiji.csv` with the repo's own tool
(`plaque_stats/agreement/agreement.py`), so the archived figures match the archived data exactly:

- `agreement_diameter.*` — method-comparison scatter + Bland–Altman (diameter; the headline)
- `agreement_area.*` — the same, on area
- `*_A_method_comparison.*` · `*_B_bland_altman.*` — each panel on its own
- `agreement_stats_*.csv` · `agreement_report_*.md` · `run_config_*.json` — the numbers + provenance

The same result also appears as [`docs/PlaqueToolkit_vs_Fiji_BlandAltman.png`](../docs/PlaqueToolkit_vs_Fiji_BlandAltman.png).

## Supporting — detection & sizing vs hand-labelled ground truth

`ground_truth/`:

- `validate_permode.csv` — detection precision · recall · F1 · size-MAE per engine, pooled over the
  **9 hand-labelled plates** (IMG_3900 … IMG_3917; 745 plaques) scored in §2A of the write-up: Precise
  tp 397 / fp 21 / fn 348 → precision 0.95, recall 0.53, F1 0.68.
- `validate_perplate.csv` — the same, per plate (Precise precision 0.00–1.00, recall 0.00–0.90;
  IMG_3913 has 0 true positives in every mode).
- `labels_IMG_3907.{json,csv}`, `labels_IMG_3912.{json,csv}` — the ground-truth plaque sets for the
  **two densest** of those 9 plates (185 + 89 plaques; schema `plaque-groundtruth-v1`; plaque positions +
  areas, **no image pixels**). The other 7 label files are not archived [owner to confirm: add them].
  Labels with `source = auto` / `region` are engine-made contours kept by the labeller, so the
  `size_mae_mm` column is a self-consistency figure (≈ 0 on 7 of 9 plates), not human agreement.

## Resolution floor — tiny plaques (n = 20)

`tiny_plaques.csv` + `figures/agreement_tiny_diameter.*` — 20 very small plaques (~0.3–0.5 mm, *below*
the primary comparison's 0.84 mm floor), each measured by both methods.

| metric | tiny diameter | tiny area |
|---|---|---|
| n | 20 | 20 |
| mean bias (Toolkit − Fiji) | +0.015 mm (+3.6%) | +0.011 mm² (+7.6%) |
| 95% LoA | −0.10 … +0.13 mm | −0.07 … +0.09 mm² |
| **ICC(A,1)** | **≈ 0** (−0.01) | ≈ 0 (0.00) |
| Pearson r | ≈ 0 | ≈ 0 |

**The means agree (~4% bias) but individual plaques do not correlate (ICC ≈ 0).** At ~0.4 mm a plaque
is only ~10 px across, so a single-pixel boundary difference changes the area by 20–40 %; measurement
noise then exceeds the true size differences, and **neither method can rank tiny plaques** — a
resolution floor of the imaging, not a defect of either tool. **Report sub-0.5 mm sizes as group means,
not per-plaque.** The primary comparison (n = 100, ≥ 0.84 mm, ICC 0.974) is the citable size validation
and is unaffected.

## Reproduce

```bash
cd plaque_stats/agreement
python agreement.py ../../validation/paired_toolkit_vs_fiji.csv \
    --tool diam_tool_mm --manual diam_fiji_mm --what diameter --unit mm --out ../../validation/figures
```

…or drop `paired_toolkit_vs_fiji.csv` into the **Agreement** browser app and pick the two `diam_*` columns.
