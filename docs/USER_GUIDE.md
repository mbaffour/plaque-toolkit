# Plaque Toolkit — User Guide

> **New here?** Start with [START_HERE.md](START_HERE.md), or the project
> [README](https://github.com/mbaffour/plaque-toolkit/blob/main/README.md). For the four detection
> engines and which one to cite, see [ENGINES.md](ENGINES.md); to publish, see
> [PUBLICATION.md](PUBLICATION.md); to install, see [INSTALL.md](INSTALL.md). This page is the
> **how-to-do-each-task** guide.

A cross-platform Python toolkit for measuring bacteriophage **plaques** on Petri‑dish photos:
**size** (area & diameter in mm), **turbidity** (clarity / optical density), **count**, and
**titer (PFU/mL)** — with an interactive editor, batch cross‑phage comparison, and
publication‑ready figures.

It is built on the **published, peer‑reviewed Plaque Size Tool** (Trofimova & Jaschke,
*Virology* 2021). The validated detection/sizing algorithm is preserved as the **Published**
engine; the toolkit adds turbidity, a GUI, the **Sensitive** and **Precise** detection modes,
iPhone/HEIC support, overlap (watershed) segmentation, and quality control — all in-house and
**not** independently validated ([ENGINES.md](ENGINES.md), [PUBLICATION.md](PUBLICATION.md)).

> **Engine note.** This guide's launchers default to the **Current (corrected)** engine and let
> you switch to **Published**, **Sensitive**, or (in the app / `Precise Detect (best engine).bat`)
> **Precise**. The deep-learning **Precise** detector (PST + PlaqSeg YOLO) is now built — it ships
> in the all-in-one installer and via the two-env run-from-source path.

---

## Table of contents
1. [The 30‑second version](#1-the-30-second-version)
1b. [Visual walkthrough — the desktop app](#1b-visual-walkthrough--the-desktop-app)
2. [What it measures](#2-what-it-measures)
3. [Which tool should I use?](#3-which-tool-should-i-use)
4. [Setup (one time)](#4-setup-one-time)
5. [The drag‑and‑drop launchers](#5-the-drag-and-drop-launchers)
5b. [Desktop app — editor tools & recent features](#5b-desktop-app--editor-tools--recent-features)
5c. [Warnings, checks and remembered settings](#5c-desktop-app--warnings-checks-and-remembered-settings)
5d. [Batch](#5d-desktop-app--batch)
5e. [Analyze](#5e-desktop-app--analyze)
5f. [The browser apps](#5f-the-browser-apps)
5g. [Legend key and legend text](#5g-legend-key-and-legend-text)
6. [Command‑line reference](#6-command-line-reference)
6b. [Exit codes](#6b-exit-codes)
7. [Output files & data dictionary](#7-output-files--data-dictionary)
8. [Understanding turbidity (important)](#8-understanding-turbidity-important)
9. [Imaging protocol for publishable turbidity](#9-imaging-protocol-for-publishable-turbidity)
10. [Special modes: --watershed and --published](#10-special-modes)
11. [Using it in a paper (stats, QC, methods)](#11-using-it-in-a-paper)
12. [Optional / future work](#12-optional-future-work)
13. [Troubleshooting](#13-troubleshooting)
14. [Files in this folder](#14-files-in-this-folder)
15. [Citation](#15-citation)

---

## 1. The 30‑second version

**Easiest — the desktop app.** Install via **`Output\PlaqueToolkitSetup.exe`** (or the Precise-included
**`Output\PlaqueToolkitFullSetup.exe`**), double‑click the built **`dist\PlaqueToolkit.exe`**, or run the
app from source with **`Plaque Toolkit.bat`** (see [INSTALL.md](INSTALL.md)). One window does it all:
- **Measure tab** — pick the **engine** (Published / Current / Sensitive / Precise) → open an image →
  set **Plaque size** → auto‑detect → edit by hand (drag to add, Trace‑click, right‑click remove) → live size + turbidity table →
  scale bar → Save.
- **Compare turbidity tab** — pick a folder of phages (+ optional blank/flat references) → optical‑density
  turbidity, clarity class, count/PFU titer, per‑phage stats table, and box/histogram figures.
- **Analyze tab** — compile several plates (tag each with a **group**, an optional **2nd factor**, and a
  **replicate**), then get the violin **SuperPlot** + statistics *inside the app* — one‑way ANOVA/Tukey (or
  t‑test), or a control‑comparison when you use the 2nd factor. Stats treat the **plate** as the
  experimental unit (no pseudoreplication). Save the study, figure, summary and a copy‑paste report.
  Its controls: **Test** (Auto / Parametric / Non-parametric); **Variances** (Auto / Equal =
  ANOVA + Tukey / Unequal = Welch + Games-Howell, for 3+ samples); **Compare** (All pairs, or each
  sample against one reference with Dunnett's test, which needs a parametric test and similar
  variances); **Difference to detect** (optional; the report says how many plates per sample that
  difference needs for 80 % power); brackets **Letters** (samples sharing a letter are not
  significantly different).
- **About tab** — versions and engine/validation notes.

**Plaque size** (Measure, Batch and Compare tabs): **Standard** is the default and does not find
plaques under about 2.5 mm; **Small (< ~2.5 mm)** is for plates of small plaques and outlines large or
haloed plaques at their dark centre only; **Auto (both scales)** merges both passes and is
provisional. Published offers Standard and Small; Precise ignores the choice. Details:
[ENGINES.md](ENGINES.md).
**Do not mix Small and Standard sizes in one dataset.** Small outlines run systematically smaller than Standard outlines of the same plaque: a December 2026 check of the toolkit measured per-plate median differences of 9–17 % on the bundled small-plaque plates and 25–51 % on the bundled haloed plates.

iPhone **HEIC works directly**. (Rebuilding the installers is covered in
[DEVELOPER.md](DEVELOPER.md).)

---

**Prefer scripts? The 30‑second launcher version:**

**I have one image and want size + a quick turbidity read:**
> Drag the image onto **`Measure Plaques.bat`** → press `N` (normal plaques) → type `100`
> (dish mm) → the `out\` folder opens with `data-green-<image>.csv`.

**I want to compare turbidity across phages (the real, publishable measure):**
> Put one image per phage in a folder → drag the **folder** onto **`Compare Turbidity.bat`** →
> answer the prompts → read `out_turbidity\per_phage.csv` and the figures.

iPhone **HEIC images work directly** — no conversion needed.

---

## 1b. Visual walkthrough — the desktop app

The fastest way to learn the app is to watch it work. The screenshots below render inline on
GitHub and inside the app's own **Help → User guide** viewer.

### Step 1 — Open the app; you land on the Measure tab
Drag a plaque photo onto the drop‑zone (or click **Open image…**), set the **Dish** size
(85 mm = agar base, 100 mm = lid), and pick an **Engine** — **Precise** is the best all‑round
detector. The toolbar wraps to fit your window, so every control stays reachable.

![The Measure tab before an image is loaded](atlas_img/measure_empty.png)

### Step 2 — Detect
The app outlines every plaque, **numbers them 1→N from the top**, and fills the results table and
the summary card (plaque count, median/mean diameter, and the **mm/px calibration** — green ✓ when
the dish scale is set). The loaded photo's name, dimensions and camera appear just above the image.

![A detected plate — numbered outlines, the live per‑plaque table, and the calibration readout](atlas_img/measure_full.png)

### Step 3 — Correct by hand (optional)
The editor toolbar lets you fix anything the detector missed or over‑called (**Labels on the plaques**,
**Scale bar length**, **Scale bar colour…**, **Select all plaques** and **Deselect all** are under **More ▾**):

- **Add** — click a missed plaque and it *auto‑traces* the true outline (the **Trace tol** box tunes sensitivity); or drag to draw a circle.
- **Draw shape** — freehand around an irregular / comet / fused plaque; it's measured by its *true area*, not a circle fit.
- **Detect area** — drag a box to re‑scan just inside it.
- **Set plate** — click 3 points on the dish rim and type its mm diameter to set the scale.
- **Erase** or right‑click — remove a detection.

Click a plaque on the image and its **table row highlights** (and vice‑versa), so a plaque and its
measurement stay linked.

![The hand‑correction editor with the plaque canvas](atlas_img/editor.png)

### Step 4 — Read the numbers
The summary card is the at‑a‑glance result; the table is one row per plaque (area & diameter in
px and mm), sortable, and **Ctrl+C / Copy** puts it on the clipboard as Excel‑ready columns.

![The summary card](atlas_img/summary_card.png)

![The per‑plaque measurements table](atlas_img/results_table.png)

### Step 5 — Export
The green **Export all** button writes a CSV (`data_<stem>.csv`) + an annotated figure to an
`out/` folder in one click, and both **Save** and **Export all** write a `run_metadata.json`
(engine, settings, image hash) beside the CSV (the **More ▾** menu has individual items: figure,
side‑by‑side, ground‑truth labels, plate crop, and the **Fiji registration bundle**).

### Step 6 — Validate against Fiji, for a paper (the *Fiji agreement* tab)
Measure the same plaques in the tool and by hand in Fiji/ImageJ, then paste the two columns here.
It computes **Bland–Altman bias + 95% limits of agreement, ICC, Pearson r and the regression
slope**, draws the method‑comparison + Bland–Altman figure (plaques outside the 95% limits are red
triangles; plaques within them are circles), and writes a ready‑to‑paste Methods sentence. New to the statistics? The green
**“Understanding the agreement statistics”** link opens a plain‑language explainer. (See also
[STATS_EXPLAINED.html](STATS_EXPLAINED.html) and [PAPER_METHODS.md](PAPER_METHODS.md).)

![The Fiji agreement tab — paste two columns, get Bland–Altman + ICC + a figure](atlas_img/fiji_agreement.png)

### The other tabs
- **Batch** — run a whole folder of plates at once → per‑plate CSVs (`out_batch/<name>/`) + a
  combined `all_plaques.csv` and a `per_plate.csv` (plaques counted, plaques sized, median and
  mean over the sized plaques, and the plate's warnings). Its **Plaque size** choice (Auto /
  Standard / Small, shared with the Measure and Compare tabs) works as described in
  [ENGINES.md](ENGINES.md#app-vs-cli-the-plaque-size-choice); Published offers Standard and Small
  only.

  ![Batch tab](atlas_img/batch.png)

- **Compare turbidity** — cross‑phage optical density, clarity class, count/PFU titer, per‑phage
  stats and box/histogram figures (the publishable turbidity comparison).

  ![Compare turbidity tab](atlas_img/compare.png)

- **Analyze** — a publication-grade plotting workbench inside the app. **Create a sample** and **add
  its plates into it** (the plate you just measured, or saved per‑plaque CSVs) — three replicate plates
  of one sample sit together under it in the Samples tree; give a sample an optional **2nd factor**
  (e.g. host) to run a control‑comparison. Have a whole folder of plate CSVs? **Import & assign** picks
  them all at once and maps each CSV → its sample in one table (**each CSV = one replicate plate**, so
  replicates are real — no pseudoreplication), guessing the sample name from each file name. Click **Analyze** for the violin **SuperPlot** and the right
  test on the **plate means** — one‑way ANOVA + Tukey (or Welch t / Mann–Whitney for two), or each 2nd‑
  factor value vs a **control** you pick.
  - **Customize** everything, live: palette/theme, title + axis labels, **mean vs median** and the
    error bars (SEM / 95% CI / SD / IQR), point size, jitter, transparency, significance‑bracket mode,
    legend, log‑Y, and the figure **size + export DPI**.
  - **See the numbers**: the **Summary** and **Comparisons** sub‑tabs show the per‑sample and per‑plate
    statistics and the pairwise/control tests right there.
  - **Export**: **Save figure** (PNG/SVG/PDF/TIFF/EPS at your chosen size + DPI), **Save summary**,
    **Save compiled data** (wide, or long/standalone‑ready), or **Export everything (ZIP)** — figure in
    every format + summaries + pairwise + report + provenance, the same bundle as the standalone app.
    **Save/Load study** keeps the whole tree.
  It's the same engine as the standalone Plaque Stats app, so numbers and figures are identical. *(Full
  build only — the Light build can compile samples but needs the Full build's SciPy for the statistics.)*

- **Validate** — score the tool against your *own* ground‑truth labels (precision/recall + size agreement).

  ![Validate tab](atlas_img/validate.png)

- **About** — versions, engine list, and the honesty notes on what is and isn't peer‑reviewed.

  ![About tab](atlas_img/about.png)

---

## 2. What it measures

| Quantity | Where you get it |
|---|---|
| Plaque **area** (px² and mm²) | every tool |
| Plaque **diameter** (px and mm) | every tool |
| Plaque **count** | every tool |
| **Brightness** inside each plaque (`MEAN_GRAY`, 0–255) | every tool |
| **Turbidity / clarity** — within‑plate index | size tool & GUI |
| **Turbidity — absolute optical density (OD)** + clarity class | turbidity batch tool |
| **Titer (PFU/mL)** | turbidity batch tool (`--dilution` + `--volume-ul`) |
| **Per‑phage statistics + box/histogram figures** | turbidity batch tool |

mm values require the dish diameter (`-p`, e.g. `100`). Without it you still get pixel values.

---

## 3. Which tool should I use?

```
Do you want to COMPARE turbidity across different phages/plates?
│
├── YES → Compare Turbidity.bat  (or plaque_turbidity.py)
│         absolute OD, clarity class, count + PFU/mL, per-phage stats, figures.
│         This is the tool for a publication comparison.
│
└── NO, just measure one plate (or a few independently)
     │
     ├── Need to hand-correct (add missed / remove false plaques)?
     │      → Edit Plaques (GUI).bat   (interactive editor)
     │
     └── Just want the numbers automatically?
            → Measure Plaques.bat       (size + within-plate turbidity)
```

| Tool | File | Best for |
|---|---|---|
| **Measure Plaques** | `plaque_size_tool.py` | Fast automatic size + count + turbidity index for one image or a folder. |
| **Edit Plaques (GUI)** | `plaque_gui.py` | Reviewing/correcting detection by hand before saving. |
| **Compare Turbidity** | `plaque_turbidity.py` | Cross‑phage turbidity (OD), titer, stats, figures — the publishable comparison. |
| **HEIC → TIFF** | `heic_to_tiff.py` | Only if you want TIFF copies; all tools already read HEIC directly. |

---

## 4. Setup (one time)

The installers set this up for you; to create the source environment on a new machine:

```powershell
conda env create -f environment.yml      # creates env 'plaque' (Python 3.9)
# or:
conda create -n plaque python=3.9 -y
conda run -n plaque pip install -r requirements.txt
```

Both routes include SciPy, which the desktop app's **Analyze** and **Fiji agreement** tabs need
(see [INSTALL.md](INSTALL.md)).

> **Important:** numpy must stay **< 2** (pinned in `requirements.txt`). The upstream tool used
> an API that numpy 2.0 removed. Don't `pip install --upgrade numpy` in this env.

You run tools either via the `.bat` launchers (double‑click / drag) or with
`conda run -n plaque python <tool>.py ...`.

---

## 5. The drag‑and‑drop launchers

These are the easiest way — no commands. Each prompts for plaque size (Normal/Small) and dish
diameter, then opens the results folder.

### `Measure Plaques.bat` — automatic size + turbidity
- **Drag one or more images** onto it (HEIC/TIFF/JPG/PNG).
- Press `N` (normal) or `S` (small, <2.5 mm); type the dish mm (default 100).
- Results appear in `out\`: `data-green-<image>.csv` + an annotated `out_<image>` image.

### `Edit Plaques (GUI).bat` — interactive editor
- **Drag one image** onto it (or double‑click to pick a file).
- A window opens with auto‑detected plaques outlined. Controls:
  | Action | How |
  |---|---|
  | Add a missed plaque (circle) | left‑press at centre, drag to edge, release |
  | Add a missed plaque (auto‑trace) | click **Mode** → **Trace**, then left‑click the plaque |
  | Remove a plaque | right‑click it |
  | Undo / Save / Help | buttons (or keys `u` / `s` / `h`) |
- Click **Save** → writes `out\data-green-<image>.csv` (+ a `SOURCE` column: `auto` / `manual` /
  `watershed`) and an annotated image. Manual additions are appended to the automatic ones.

### `Compare Turbidity.bat` — cross‑phage turbidity (batch)
- **Name each image after its phage** (e.g. `T4.heic`, `T7.heic`).
- **Drag the folder** onto it.
- Answer: plaque size, dish mm, and (optionally) paths to a **blank‑agar** image and a
  **flat‑field** image (press Enter to skip — see [§9](#9-imaging-protocol-for-publishable-turbidity)).
- Results appear in `out_turbidity\` (see [§7](#7-output-files--data-dictionary)).

---

## 5b. Desktop app — editor tools & recent features

Once an image is detected, the **Measure** tab's editor lets you correct and measure by hand.

**Editor tools (toolbar):**
- **Select / pan** — click a plaque to select it (turns red); drag to pan, wheel to zoom. Shift‑drag = box‑select, Ctrl‑drag = box‑deselect.
- **Add** — click a plaque the detector missed and it **auto‑traces the true outline**; or drag to draw a circle. The **Trace tol** spinbox controls auto‑trace sensitivity (higher grabs fainter/larger boundaries).
- **Draw shape** — press‑and‑drag all the way around an **irregular plaque** (comet, blob, fused) and release; the outline is stored as a real contour and **measured by its true area** — no circle fit.
- **Detect area** — drag a box; the detector re‑scans just inside it.
- **Set plate** — click 3 points on the agar rim, type its mm diameter → sets the scale.
- **Erase** — click a detection to remove it (or right‑click anything, any tool).

**Measuring irregular shapes.** `DIAMETER_MM` is the area‑equivalent `2·√(A/π)`. For plaques found
by the Published / Current / Sensitive detectors or traced with a click, `A` is the area of the
outline's **convex hull**, so notches and concave edges are filled in (a slight upper bound). For a
**Draw shape** outline or a drawn circle, `A` is the area inside the line you drew. The **`CIRCULARITY`** column (1 = round, lower = irregular) flags comet/elongated
plaques. For shapes the auto‑trace can't follow, use **Draw shape**.

**Overlapping plaques.** Confluent/touching plaques can't be sized reliably. The app flags them:
the **`OVERLAP`** column reads `yes` and they render **dashed hot‑pink** on the image. Tick
**Exclude overlaps from stats** (next to the engine) to leave them out of the median/mean
diameter (they stay visible and in the CSV); the summary shows how many were excluded.

**Copy & tracking.** Select rows and press **Ctrl+C** (or the **Copy** button) to copy the table
as Excel‑ready TSV. **Click a plaque on the image → its table row highlights** (and vice‑versa),
so a plaque and its measurement stay linked. **View → Text size** enlarges the whole UI.

**Orient.** **Orient ▾** rotates/flips the plate (e.g. to match your Fiji hand‑labelling) and
re‑detects; it writes `out/<stem>_oriented.png` and the editor works on that copy, so exported
labels and crops match the orientation you see. Do it *before* exporting.

**Fiji / ImageJ integration.** **More ▾ → Fiji registration bundle** writes a calibrated crop +
an ImageJ ROI set (numbered to match) + a numbered map + a registration CSV; **Compare vs Fiji…**
pairs your Fiji measurements to the app's plaques **by position** (any rotation/flip) and reports
per‑plaque differences. Full walkthrough: **[FIJI_TUTORIAL.html](FIJI_TUTORIAL.html)**.

**Validating size for a paper — the "Fiji agreement" tab.** Paste your tool values and your Fiji
values (one plaque per line; Fiji Area auto‑converts to diameter) and it computes **Bland–Altman
bias + 95% limits of agreement, ICC, Pearson r, and the regression slope**, draws the
method‑comparison + Bland–Altman figure, and writes a ready‑to‑paste Methods/Results sentence
(**Copy report** / **Save figure** / **Save paired CSV**). See
[FIJI_VALIDATION_PROTOCOL.html](FIJI_VALIDATION_PROTOCOL.html) and
[PAPER_METHODS.md](PAPER_METHODS.md).

---

## 5c. Desktop app — warnings, checks and remembered settings

**Messages about a plate.** They appear as one short line above the results on **Measure**; the button
beside it (**Details ▾** or **N more ▾**) opens the rest. On **Batch** they are in the **Notes** column, and the command line prints them.
None of them changes a measured number.

- **Too many plaques for Standard to see.** After a **Standard** result, the Measure tab counts the
  plate again with the Small pass in the background. If Small finds at least twice as many plaques,
  and 10 or more extra, you see *"Standard found N; the Small pass finds M. If this plate has small
  plaques, choose Small or Auto and detect again (on large haloed plaques the Small pass also outlines
  dark centres, so more is not always better)."* (with the Published engine it says **Small**). Look at
  the plate before you switch: on large haloed plaques a higher count can be dark centres, not new
  plaques. The count runs beside the app and is stopped as soon as you start other work, so it
  never delays you; the packaged app does not make this check.
- **Exposure.** *"The image is nearly black"*, *"nearly white"* or *"has very little contrast"* means
  plaques may be missed and the count cannot be trusted; the message says what to do. A nearly black
  16-bit file often holds 12- or 14-bit camera data: in Fiji use *Image > Adjust >
  Brightness/Contrast > Auto*, then *Image > Type > 8-bit*, and measure that copy.
- **Dish size.** The **Dish** box takes a decimal comma or point (`9,5` is 9.5). A value outside 30 to
  200 mm is accepted with a note to check it. A value above the box's maximum is not used, and the
  note says which size is still in force.

**Unsaved edits.** Closing or quitting with unsaved hand edits on Measure asks **Save**, **Discard** or
**Cancel**.

**Remembered settings.** The next launch starts with the dish size, engine, plaque size and **Place key
on figure** switches you used last, the window size and the last folder. If a dish size, engine or
plaque size differs from a first launch, a line on that tab (Measure, Batch, Compare) says *"Using
your settings from last time"* and names them: check it, because a remembered dish size changes every
mm value. **View > Reset to
defaults…** puts everything back.

## 5d. Desktop app — Batch

- **Progress** shows how many plates are done.
- **Cancel** starts no new plate. Plates already being measured finish and keep their files; the
  combined tables (`per_plate.csv`, `all_plaques.csv`) are **not** written.
- **Results folder.** Results go to `out_batch` inside the photo folder. If nothing can be written
  there (a read-only stick or share), the app offers **Choose another folder…** before it starts.
- **Several plates side by side.** Run from source or from the command line, a folder of three or more
  images is measured by up to four processes at once (fewer on a small computer). This needs more
  memory; the tables are the same as one at a time. The app has no switch for it; from the toolkit folder,
  `python -m app.batch_measure FOLDER --workers 1` measures one at a time. The built (installed) app and the Precise engine always measure one at a time.
- **Unfinished runs.** At the start of a run the previous combined tables are renamed
  `stale_per_plate.csv` and `stale_all_plaques.csv` (a plate's own earlier files are renamed
  `stale_...` too), so an interrupted run leaves no table that looks like its result. A run that
  finishes removes the stale combined tables. `run_metadata.json` has `"complete": true` only for a
  run that was not stopped part way; images that failed are still counted in `n_failed` and in the
  **Problem** column.
- **Files not measured** are listed by name with the reason: `.bmp` and `.webp` pictures, names that
  look like the toolkit's own output (`out_`, `overlay_`, `figure_` and the like) and exported plate
  crops. Sub-folders are not searched, and the message says so. macOS `._` files are skipped silently.
- Two photos with the same name and different extensions (`a.tif` and `a.png`) are written as `a_tif`
  and `a_png`.

## 5e. Desktop app — Analyze

- **Start from a table.** Before there are samples, **Open a CSV** and **Try the example** are offered
  with the three columns a file needs. A single CSV with a `group` or `sample` column that names
  several samples is **split into those samples**, one plate per plate / image / replicate value. It is
  not pooled into one.
- **Statistical unit.** **Auto** tests the plate means; **Per plate** asks for them explicitly. **Per
  plaque** counts every plaque as its own data point. Plaques on one plate are not independent
  (pseudoreplication), so **Per plaque gives p-values that are too small**. Do not use it to claim a
  difference.
- **Figure size** (in the plot options below the figure): **Single column (85 mm)** or **Double column
  (174 mm)** sets width, height and the text and line sizes; your point size is kept and scaled with
  them. The desktop app, the web apps and the R app use the same preset table (the statistics
  command line has no preset option).
  The figure is drawn at its final size, so place it in the document **at 100 %**. Typing your own
  width or height returns the box to **Custom**; choosing **Custom** brings your own numbers back.
  With many samples the tab says when a single column is too narrow.
- While **Analyze** and **Export everything (ZIP)** work, the window stays responsive; the tab is greyed
  out until the job ends.

## 5f. The browser apps

- **Photo web app** (`webapp/`): the annotated plate has numbered outlines, the dish circle the mm
  scale came from and a legend key. Uploads over 30 MB or 60 megapixels are refused.
- **Plot and agreement apps** (Python): uploads over 20 MB are refused. The agreement app also takes
  two columns pasted into its text box (tool, then reference, one plaque per line), then **Use pasted
  values**.

---

## 5g. Legend key and legend text

A **legend key** is a small image of its own that lists what a figure draws, with the same colours,
line types and marks. The **legend text** is the same list in words, to paste into a figure legend and
edit. **Place key on figure** draws the key on the figure itself. The defaults below are those of a
first launch; the desktop app remembers your **Place key on figure** switches.

**Desktop app**

| Tab | Legend key | Legend text | **Place key on figure** |
|---|---|---|---|
| **Measure** | **More ▾ → Legend key…**. **Export all** and **Save results** also write it beside the figure | the **Legend text** box under the plate, with **Copy** | off |
| **Batch** | **Legend key…**, for the plates selected in the table or for all. A run also writes `out_<name>_legend_key.*` beside each annotated image | the **Legend text** box with **Copy**; a run also writes `out_<name>_legend_text.txt` | off (set it before the run) |
| **Compare turbidity** | **Legend key…** (PNG, SVG and PDF of every figure shown). The output folder has them too | a **Legend text starter** line with **Copy** under each figure | on (figures and plate overlays are re-drawn when you change it) |
| **Analyze** | **Legend key…**. **Export everything (ZIP)…** includes it | the **Legend text starter** box with **Copy** | on |
| **Fiji agreement** | **Legend key…** | the **Legend text starter** box with **Copy** | on |

**Web apps and R app**

| App | Legend key | Legend text | **Place key on figure** |
|---|---|---|---|
| **Photo web app** (`webapp/app.py`) | **Download key (JPG)** or **Download key (PNG)** | the **Legend text starter (copy and edit)** box | off |
| **Statistics web app** (`plaque_stats/app_py.py`) | **Legend key (PNG + SVG + PDF)**, a ZIP with the text | under **Legend text starter** | on |
| **Agreement web app** (`plaque_stats/agreement/app_py.py`) | **Legend key (PNG + SVG + PDF)** under each figure, a ZIP with the text | under **Legend text starter** | on |
| **R app** (`plaque_stats/app.R`) | **Legend key (PNG + SVG + PDF)**, a ZIP with the text | under **Legend text starter** | on |

**Command lines.** Files are written beside the figure; `<figure>` is the figure's file name without
its ending.

| Command | Files written | Key on the figure |
|---|---|---|
| `plaque_size_tool.py` | `out_<name>_legend_key.*`, `out_<name>_legend_text.txt` | off; `--key-on-figure` turns it on |
| `plaque_turbidity.py` | `<figure>_legend_key.*`, `<figure>_legend_text.txt` for plots and plate overlays | on; there is no switch |
| `python -m app.batch_measure` | `out_<name>_legend_key.*`, `out_<name>_legend_text.txt` | off; there is no switch |
| `measure_samples.py` | `<picture>_legend_key.*`, `<picture>_legend_text.txt` for the normal, sensitive and dish-check pictures | off; `--key-on-figure` turns it on |
| `plot_sensitive_violin.py` | `<figure>_legend_key.png`, `<figure>_legend_text.txt` | off; `--key-on-figure` turns it on |
| `make_figure.py` | `<out>_legend_key.(png\|pdf\|svg)`, `<out>_legend_text.txt` (always; `--legend-key` is still accepted and no longer needed) | off; `--key-on-figure` turns it on |
| `plaque_gui.py` (click editor, `--selftest`) | `out_<name>_legend_key.*`, `out_<name>_legend_text.txt` on every save | off; `--key-on-figure` turns it on |
| Precise engine's own overlay | `precise_overlay_<name>_legend_key.jpg` (+ `.png`), `precise_overlay_<name>_legend_text.txt` | off; there is no switch |
| `plaque_stats.py` | `<figure>_legend_key.*`, `<figure>_legend_text.txt` (`--no-legend-key` skips them) | on; `--no-legend` turns it off |
| `agreement.py` | `<figure>_legend_key.*`, `<figure>_legend_text.txt` (`--no-legend-key` skips them) | on; `--no-key` turns it off |

Every key lists only what is drawn on that picture, in the colours and line types drawn.

---

## 6. Command‑line reference

Run from the `Plaque Size Tool` folder. Prefix everything with `conda run -n plaque python`.

### `plaque_size_tool.py` — size + count + turbidity index
```
plaque_size_tool.py  (-i IMAGE | -d FOLDER)  [-p MM] [-small] [--watershed] [--published] [--check-small] [--key-on-figure] [-o OUTDIR]
```
| Flag | Meaning |
|---|---|
| `-i PATH` | one image |
| `-d PATH` | a folder of images (batch; sub-folders included) |
| `-p 100` | dish diameter in mm (enables mm columns); must be a positive number — `0` or `90mm` is rejected |
| `-small` | plaques < 2.5 mm / low‑res images |
| `--watershed` | also split touching/merged plaques ([§10](#10-special-modes)) |
| `--published` | reproduce the *exact* published tool output ([§10](#10-special-modes)) |
| `--check-small` | also run the Small pass and say so when it finds at least twice as many plaques and 10 or more extra (about 3x slower; changes no file; ignored with `-small`) |
| `--key-on-figure` | also draw the legend key in a margin beside the annotated image |
| `-o`, `--out PATH` | output folder (default `out` inside the folder you run the command from) |
| `--version` | print the toolkit version |

Output → `out\data-green-<name>.csv` and `out\out_<name>.<ext>`, with the legend key
(`out_<name>_legend_key.*`) and a ready-to-paste legend sentence (`out_<name>_legend_text.txt`) beside
each image. Two images with the same name and different extensions (`a.tif`, `a.png`) are written as
`a_tif` and `a_png`. Same‑named images in different
sub‑folders of a `-d` batch are written as `<subfolder>__<name>` so neither overwrites the other.

Example:
```powershell
conda run -n plaque python "plaque_size_tool.py" -i "C:\imgs\plate1.heic" -p 100 --watershed
```

### `plaque_gui.py` — interactive editor
```
plaque_gui.py  [IMAGE | -i IMAGE]  [-p MM] [-small] [--watershed] [--published] [-o OUTDIR]
```
No image → a file picker opens. Same outputs as the size tool plus a `SOURCE` column.

### `plaque_turbidity.py` — cross‑phage turbidity (the publishable one)
```
plaque_turbidity.py  -d FOLDER  [-p MM] [-small]
                     [--blank BLANK_IMG] [--flat FLAT_IMG] [--dark DARK_IMG]
                     [--core 0.6] [--group-by-prefix]
                     [--dilution 1e6 --volume-ul 10]
                     [--watershed] [--published] [--no-overlay] [--no-plots] [-o OUTDIR]
```
| Flag | Meaning |
|---|---|
| `-d FOLDER` | folder of plate images (filename = phage label) |
| `--blank IMG` | blank‑agar plate = the clear reference `I₀` → enables **absolute OD** |
| `--flat IMG` | flat‑field (bare light box) → corrects uneven illumination |
| `--dark IMG` | dark frame (lens covered) → removes the black‑level offset |
| `--core 0.6` | measure only the central 60 % of each plaque (avoids halo/edge contamination) |
| `--group-by-prefix` | treat `T4_1`, `T4_2` as replicates of phage `T4` |
| `--dilution`, `--volume-ul` | compute PFU/mL titer. `--dilution` is the **reciprocal** factor — `1e6` for a 10⁻⁶ dilution; values < 1 are rejected |
| `--watershed` | split touching plaques first |
| `--no-overlay`, `--no-plots` | skip the QC overlays / figures |

Output → `out_turbidity\` (default).

Example (full, with references and titer):
```powershell
conda run -n plaque python "plaque_turbidity.py" -d "C:\phages" -p 100 ^
   --blank "C:\refs\blank.tif" --flat "C:\refs\flat.tif" ^
   --group-by-prefix --dilution 1e6 --volume-ul 10
```

### `heic_to_tiff.py` — convert HEIC → TIFF (rarely needed)
```
heic_to_tiff.py  -d FOLDER  [-o OUTFOLDER]
```

---

## 6b. Exit codes

A script can rely on these (0 = the run did what was asked; a plate with zero plaques is success).

| Situation | Exit code |
|---|---|
| Size tool: no `-i` / `-d`, both of them, or `-p` that is not a positive number | 2 |
| Size tool: missing image or folder, empty folder, output folder that cannot be written (checked before measuring), any image failed | 1 |
| Size tool: a file it would write is a symbolic link (checked before measuring) | 1 |
| `summarize_plates.py`: folder missing or holding no plaque CSVs; with `-i`, an input image without a CSV (the table is still written) | 1 |
| `summarize_plates.py --strict`: a Batch run did not finish, or plates in different folders share a name (nothing is written; without `--strict` the table is written with a NOTE, exit 0) | 3 |
| `python -m app.batch_measure`: no images, output folder cannot be written, a symbolic link inside the output folder, or any image failed | 1 |
| `python -m app.batch_measure`: `--plate-mm` that is not a positive number | 2 |
| `python -m app.batch_measure` stopped by Ctrl-C / by SIGTERM (the run is marked unfinished) | 130 / 143 |
| `plaque_app.py` with an unknown option | 2 |
| `make_figure.py` without a CSV to read, or with nothing to plot (no figure is written) | 1 |
| `make_figure.py`: the CSV lacks a column it needs (the message names them) | 2 |
| `plaque_turbidity.py` without `-d` | 2 |
| `plaque_turbidity.py`: no images found | 1 |
| `plaque_turbidity.py`: some images failed | **0** — check for `errors.csv` |

---

## 7. Output files & data dictionary

### Size tool / GUI → `out\`
The command-line tools write under the folder you run them from (`out`, `out_turbidity`) unless you
give `-o`. The desktop app writes to `out` next to the image: **Save results** writes
`data-green-<stem>.csv` + `out_<stem>.<ext>`, **Export all** writes `data_<stem>.csv` +
`figure_<stem>.png` + the legend key.

- **`data-green-<name>.csv`** — one row per plaque:

| Column | Unit | Meaning |
|---|---|---|
| `INDEX_COL` | – | plaque id |
| `AREA_PXL` | px² | convex‑hull area |
| `DIAMETER_PXL` | px | area‑equivalent diameter, `2·√(area/π)` |
| `AREA_MM2` | mm² | area (0 if no `-p`) |
| `DIAMETER_MM` | mm | area‑equivalent diameter in mm |
| `MEAN_GRAY` | 0–255 | mean brightness inside the plaque |
| `TURBIDITY_REL` | 0–1 | **within‑plate** clarity index (0 = clearest plaque here, 1 = lawn). *Not* cross‑plate comparable — see [§8](#8-understanding-turbidity-important). |
| `CIRCULARITY` *(app)* | 0–1 | shape roundness `4·π·area/perimeter²`; 1 = perfect circle, lower = irregular / comet / elongated |
| `OVERLAP` *(app)* | yes/no | `yes` = touches/overlaps another plaque, so its size is unreliable (see the Exclude‑overlaps toggle) |
| `SOURCE` *(GUI / app / `--watershed` / `--multiscale`)* | – | `auto` / `manual` / `freehand` / `region` (app's **Detect area** box) / `watershed` / `small`, `split`, `standard-relaxed` (Auto) |
| `QC_FLAG`, `QC_REASON` *(app, `--qc`, `--multiscale`)* | – | see **QC flags** below |

`CIRCULARITY` and `OVERLAP` exist only in the app's measurement table, its **Export all** CSV
(`data_<stem>.csv`) and the Batch tab's `all_plaques.csv` — **not** in `data-green-*.csv`.

**Names that start with `=`, `+`, `-` or `@`.** A spreadsheet would run such a cell as a formula, so
`summary.csv`, `SUMMARY.csv` (from `measure_samples.py`) and the statistics CSVs write the name with
a leading apostrophe (`+phage` becomes `'+phage`); that apostrophe is a character in the CSV file. In the
compiled Excel workbook (`compile_excel.py`) the cell is stored as text instead: it shows `+phage`,
with no apostrophe character in it. Numbers are not changed.

A plate with **zero** plaques still writes this CSV, with the header row and no data rows —
"0 plaques" is a real observation (negative control, empty dilution) and must not disappear from
a count or titer experiment. `summarize_plates.py` lists it with `N_PLAQUES = 0`; pass
`-i <input folder>` as well and any image that produced **no** CSV at all is listed with
`CSV_FOUND = False`, so a processing failure is not mistaken for a genuine zero. With
`-r/--recursive`, `summarize_plates.py` also reads the app's `data_<plate>.csv` (Export all) and the
Batch tab's `out_batch/<plate>/` files (when two folders hold a plate of the same name, both are
kept and named by their folder path, with a NOTE), and its `MM_CALIBRATED` column says whether each plate's
mm values were calibrated (blank when the CSV had no rows). The analysis helpers
`compile_excel.py`, `plot_sensitive_violin.py` and `make_figure.py` take `--order WT,2-4,DTR` to
fix the sample order; `measure_samples.py` and `run_viralplaque.py` take `--no-small` (and
`run_viralplaque.py --plate <mm>`).

- **`out_<name>.<ext>`** — annotated image (plaques circled + numbered). A watershed‑recovered plaque is outlined cyan, dash-dot
  by the size command line, and purple, dash-dot by the desktop app and the click editor; the legend key
  beside the image says which is which.

### QC flags: which plaques to look at again
`QC_FLAG` is `OK` or one or more flags joined with `|`; `QC_REASON` says what triggered them. Flags
never change a measurement. The app's table and its exports carry `QC_FLAG`; on the command line add
`--qc` (`--multiscale` always writes both columns).

| Flag | Meaning | What to do |
|---|---|---|
| `EDGE` | touches the image border or reaches 0.93 of the dish radius (lawn edge) | check the outline is complete |
| `LARGE?` | area over 2.5× the plate's median sized plaque, normal shape | check it is one plaque |
| `MERGED?` | not one convex shape (solidity < 0.9, outlines ≥ 25 px) or elongated (> 1.5 : 1) | split or redraw if it is two |
| `NESTED` | its centre lies inside a larger plaque | check it is not counted twice |
| `TINY` | under 12 px across | do not rely on the single size |
| `BRIGHT` | brighter inside than around it | check for a bubble or glare |
| `OVERLAP` | its disk overlaps another plaque's | sizes of both are less reliable |
| `LOW_CONF` | Precise classifier score under 0.6 | check it is a plaque |
| `SPLIT` | Auto only: separated from a touching neighbour | size is less certain |
| `CORE?` | Auto only: only the dark centre is outlined | counted; **left out of size summaries** |
| `NO_SIZE` | Auto only: split piece too cut to size | counted; **left out of size summaries** |

Batch `per_plate.csv` adds, per image: `n_plaques`, `n_sized` (plaques in the size summary),
`tilt_flag` (dish axis ratio > 1.03), `n_edge`, `n_overlap`, `n_merged`, `n_split`, `n_core`,
`n_no_size`, and `notes` (plate warnings; only when there are any).

### Turbidity batch tool → `out_turbidity\`
- **`plaques_all.csv`** — every plaque, every plate: `PHAGE, PLATE, PLATE_INDEX, AREA_PXL,
  DIAMETER_MM, MEAN_GRAY, TRANSMITTANCE (I/I₀), OD (−log₁₀(I/I₀)), OD_LAWN, TURBIDITY (OD/OD_lawn,
  0–1), CLARITY (clear/intermediate/turbid)`.
- **`per_phage.csv`** — the comparison table. Per phage: `N_PLATES, N_PLAQUES`, and for each metric
  a `*_PLAQUE_MEAN` (pooled) plus `*_PLATE_MEAN` / `*_PLATE_SD`. **Use the PLATE‑level columns for
  statistics** (see [§11](#11-using-it-in-a-paper)).
- **`qc.csv`** — per plate: `PHAGE, PLATE, N_PLAQUES, BIT_DEPTH, TRANSFER, TRANSFER_SOURCE, READER,
  DISH_FOUND, I0_LEVEL, LAWN_I, MEAN_PLAQUE_I, OD_LAWN, ILLUM_CV (illumination unevenness),
  FRAC_DARKER_THAN_LAWN, FRAC_OVERCLEAR, FRAC_SATURATED (clipped pixels), POLARITY_OK, ABSOLUTE_OD,
  NATIVE_MAX, FULL_SCALE, FLAT_APPLIED, DARK_APPLIED, COUNT`, and — only when both `--dilution` and
  `--volume-ul` are given — `PFU_PER_ML, PFU_PER_ML_CI95_LO, PFU_PER_ML_CI95_HI,
  COUNT_IN_RANGE_30_300`.
- **`overlay_<plate>.png`** — QC image: dish outline + plaques coloured green→red by turbidity.
- **`compare_<metric>.png`, `hist_<metric>.png`** — per‑phage box plots & histograms of diameter
  and turbidity (publication figures).
- **`run_metadata.json`** — provenance: tool version, all settings, library versions, and a hash
  of every input image (for reproducibility / methods).
- **`errors.csv`** — only if some image failed (the batch continues past bad files).

---

## 8. Understanding turbidity (important)

Plaque turbidity = how cloudy vs clear a plaque is (a lytic phenotype signal). There are **two
different turbidity numbers** in this toolkit — use the right one:

1. **`TURBIDITY_REL` from the size tool / GUI** = a **within‑plate relative index** (0 = clearest
   plaque on *that* plate, 1 = the lawn). Great for ranking clear‑vs‑turbid **on one plate**.
   **Do NOT compare it across plates or phages** — each plate is scaled to its own plaques.

2. **`OD` / `TURBIDITY` from the turbidity batch tool** = **(apparent) optical density**,
   `OD = −log₁₀(I/I₀)`, anchored to **shared physical references** (clear agar `I₀` and the
   bacterial lawn). Comparable across plates/phages — the publishable measure. **Note:** it is a
   true *absorbance* only with radiometrically **linear input** (camera RAW / linear TIFF, ideally
   `--dark`+`--flat`); from iPhone HEIC/JPEG (tone‑mapped) it is an *apparent* OD — a within‑session
   relative measure. Use RAW/linear input for any absolute‑OD claim in a paper.

   **Linearisation (`--transfer`).** 16‑bit TIFFs are now read at their native depth and treated
   as **already linear** (scaled by the format full scale, 65535 — never by the brightest pixel
   in the frame); 8‑bit files are treated as sRGB‑encoded and the gamma is undone. Override with
   `--transfer srgb|linear` (or `--linear`). Whichever path was taken is written to `qc.csv`
   (`BIT_DEPTH`, `TRANSFER`, `TRANSFER_SOURCE`, `READER`) and to `run_metadata.json`. Before
   v1.1.0 every input was forced to 8 bits and gamma‑corrected unconditionally, which put
   0.53–0.89 OD of error on exactly the linear‑TIFF workflow this section recommends.

For the cross‑phage comparison you actually want, run **`Compare Turbidity.bat`** /
`plaque_turbidity.py`, ideally with a `--blank` reference. Without `--blank` it reports only a
relative `TRANSMITTANCE` (qualitative).

Read the columns with these limits:

- **`TRANSMITTANCE` is two different quantities.** With `--blank`, on a plate where the dish is found, it is
  I/I₀ (plaque against clear agar). Otherwise it is I/I_lawn (plaque against the lawn; above 1 means clearer than the
  lawn), and `OD`, `TURBIDITY` and `CLARITY` are empty. `ABSOLUTE_OD` in `qc.csv` says which. Do not
  combine the two.
- **`OD` is an apparent optical density and depends on exposure.** Keep exposure the same for the
  blank and every plate. In a synthetic test (December 2026 check) with the blank held fixed, a ±10 % exposure
  change in the plate image changed `OD` by about ±40 %.
- **`--flat` without `--dark` does not remove a dark offset** (the camera's signal with no light).
  A synthetic test in the same check found `OD` off by up to 0.22 without `--dark`, and `--flat` alone changing nothing
  when the blank and plate dishes are in the same place. Give `--dark` as well.
- **`CLARITY` cuts are this tool's defaults,** not a published standard: clear below 0.33,
  intermediate 0.33 to 0.66, turbid above 0.66 (`TURBIDITY`).

---

## 9. Imaging protocol for publishable turbidity

Turbidity is only as good as the imaging. For defensible numbers (transmitted light):

- **Light box** as the only light source. Camera fixed (tripod), straight down, dish centred.
- **Manual everything**: fixed exposure, ISO, focus, **white balance**; **HDR off**. (On iPhone,
  shoot **Apple ProRAW** if possible — HEIC is heavily processed and only semi‑quantitative.)
- Same dish position each shot; lids off (condensation scatters light).
- In one session capture, with identical settings:
  1. a **flat‑field** image (bare light box) → `--flat`
  2. a **blank‑agar** plate, no bacteria → `--blank` (the `I₀` clear reference; **the key one**)
  3. optionally a **dark frame** (lens covered) → `--dark`
  4. all your **phage plates** — filename = phage (use `<phage>_<rep>.ext` + `--group-by-prefix`
     for replicates)
  5. re‑image one plate twice → for a reproducibility number
- **Check `qc.csv` every run:** `POLARITY_OK` should be `True` (clear plaques brighter than lawn),
  `FRAC_SATURATED` ≈ 0 (no clipped pixels), `ILLUM_CV` low (use `--flat` if high).

---

## 10. Special modes

### `--watershed` — split touching/overlapping plaques
The validated detector drops plaques that are fused into a non‑circular blob. `--watershed`
(opt‑in, all tools) splits those blobs — one at a time, using a distance‑transform watershed with
local‑maxima seeding — and recovers the extra plaques, measured by the same math and tagged
`SOURCE=watershed` (outlined cyan, dash-dot by the size command line; purple, dash-dot by the
desktop app and the click editor). It recovers **real‑sized** plaques on dense plates and **nothing**
on well‑separated ones (no over‑segmentation). It is **off by default** and **forced off** in
`--published` mode, so it never changes the validated result unless you ask for it. (This is the
classical equivalent of what the deep‑learning PlaqSeg app does for overlap.)

### `--published` — exact validated output
By default the size pipeline applies two tiny numerical corrections (un‑truncated mm values; a
fixed concentric‑duplicate rule). On the 17 bundled plates this leaves the plaque **count
unchanged**; individual‑plaque `DIAMETER_MM` differs by **≤ ~0.04 mm** (the concentric‑pair de‑dup
can keep a slightly different surviving contour) — below imaging resolution. If you want output
**identical** to the published Plaque Size Tool (e.g. to cite it directly with no caveat), add
`--published`. The detection *algorithm* is the published one either way.

---

## 11. Using it in a paper

- **Report `OD` as the primary turbidity metric** (a relative optical density — call it *absorbance*
  only with linear/RAW input, see §8); `TURBIDITY` (0–1) is an interpretable secondary scale;
  `CLARITY` gives categorical clear/turbid (cuts at 0.33 / 0.66 are tool defaults; state them).
- **Statistics — avoid pseudoreplication.** The **plate is the biological replicate, not the
  plaque.** Use the `*_PLATE_MEAN` / `*_PLATE_SD` columns in `per_phage.csv`, with ≥3 plates per
  phage; compare phages on the per‑plate means with the bundled `plaque_stats`. Its default (`auto`)
  is a parametric test on plate means (Welch t for two samples, one‑way ANOVA for more).
  A rank-based test is chosen only when every sample has at least 8 plates and Shapiro–Wilk rejects
  normality (smallest p < 0.05 / m, m = samples tested); Levene's test at 0.05 only chooses classic
  ANOVA + Tukey HSD or Welch's ANOVA + Games-Howell, never a rank test.
  The rank tests are Mann–Whitney (two samples) and Kruskal–Wallis + Dunn (more);
  `--parametric` overrides. A mixed model with plate as a random effect is also defensible.
- **State these caveats in Methods:** (1) plaque size is **convex‑hull area**, a slight *upper*
  bound that includes any halo (inherited from the published method); (2) image plates **straight‑on
  (orthographic)** — a tilted phone shot makes the dish elliptical and biases the mm scale (the size
  tool now **warns** when the detected dish axis‑ratio > 1.03); (3) apply `--watershed` **uniformly**
  across all compared phages or not at all; (4) PFU counts are **detected (accepted) plaques only** —
  validate they fall in the 30–300 countable range; (5) for quantitative OD use **RAW/linear input
  with `--dark`/`--flat`**.
- **Methods text** can state: detection & sizing used the validated Plaque Size Tool (cite
  Trofimova & Jaschke 2021) — add "with minor numerical‑precision corrections" or run `--published`
  for an exact‑match; turbidity was measured as transmitted‑light relative optical density vs a
  cell‑free agar reference. Note that turbidity is greyscale densitometry, not a separately
  validated assay.
- **Provenance** is in `run_metadata.json` (versions, settings, image hashes) — keep it.

---

## 12. Optional / future work

- **PlaqSeg deep‑learning detection is now built in** as the **Precise** engine (PST + PlaqSeg
  YOLO‑seg, with size + turbidity measurement) — see [ENGINES.md](ENGINES.md). It runs from the
  all‑in‑one installer (no conda) or the two‑env run‑from‑source path. It is in‑house and
  **not** independently validated.
- **Validate Sensitive/Precise/the classifier on your own plates** before publishing counts or
  sizes from them — the validation playbook is in [PUBLICATION.md](PUBLICATION.md).
- A Cellpose/StarDist deep‑learning backend for the very hardest dense plates.
- Radial OD profile → explicit halo / bull's‑eye detection.

---

## 13. Troubleshooting

| Symptom | Fix |
|---|---|
| `mm columns = 0` / warning "no Petri dish detected" | the dish rim wasn't found; ensure the whole dish is in frame, or report pixels only. |
| 0 plaques found | try `-small`; check the image isn't blurry/over‑exposed; open the annotated image to see what was detected. |
| HEIC won't open in the **size CLI/GUI** | it should work directly; if not, run `heic_to_tiff.py` and use the TIFF. |
| Turbidity values look inverted / `POLARITY_OK=False` | imaging isn't true transmitted light (clear plaques should be *brighter* than the lawn). |
| `TURBIDITY`/`OD` blank in the batch output | you didn't pass `--blank`; only relative `TRANSMITTANCE` is reported then. |
| numpy errors after a `pip upgrade` | reinstall `numpy<2` (`conda run -n plaque pip install "numpy<2"`). |
| Touching plaques missed | add `--watershed`. |
| Precise says a model file is "not the file shipped with the toolkit" | The bundled model files are checked against fixed SHA-256 values before they are loaded. Download the toolkit again to restore the file. To use your own detector weights, save them under another name and set `PLAQSEG_WEIGHTS` to that path; they load with a "custom weights, not verified" notice. If you retrain, see [TRAINING_AND_MODELS.md](TRAINING_AND_MODELS.md#using-weights-you-trained-yourself). |
| Precise mode says it's "not available" | the PlaqSeg env or `_plaqseg/models/small.pt` is missing — use the all‑in‑one installer, or create the `plaqseg` env ([INSTALL.md](INSTALL.md)). Other modes keep working. |
| One image in a batch fails | both tools skip it and go on. The turbidity tool logs `errors.csv`; the size CLI records it in `run_metadata.json`, prints `N of M image(s) FAILED` and exits with code 1. |

---

## 14. Files in this folder

A short orientation; the full map of every top-level item is in [STRUCTURE.md](STRUCTURE.md).

| File | What it is |
|---|---|
| `plaque_size_tool.py` | size + count + turbidity‑index CLI (the validated engine + extensions) |
| `plaque_gui.py` | interactive add/remove editor |
| `plaque_turbidity.py` | batch cross‑phage turbidity (OD), titer, stats, figures |
| `precise/`, `_plaqseg/` | the **Precise** engine (PST + PlaqSeg YOLO) and its model weights |
| `heic_to_tiff.py` | HEIC → TIFF converter |
| `Measure Plaques.bat` / `Edit Plaques (GUI).bat` / `Compare Turbidity.bat` / `Precise Detect (best engine).bat` | drag‑and‑drop launchers |
| `app/` + `plaque_app.py` | the unified PySide6 desktop app (front‑end over the engines) |
| `dist\PlaqueToolkit.exe` | built portable app |
| `Output\PlaqueToolkitSetup.exe` / `…FullSetup.exe` | the shareable installers (Precise built into the Full one) |
| `install.bat` / `uninstall.bat` | install the built app to the Start menu (no admin) / remove it |
| `build/` | PyInstaller specs + Inno Setup installer scripts (see [DEVELOPER.md](DEVELOPER.md)) |
| `requirements.txt` / `environment.yml` / `environment-precise.yml` | dependencies (numpy<2 pinned) |
| `Test_plates\` | bundled sample images (large/ + small/) to try |
| `out\` / `out_turbidity\` | results (created on first run) |
| `../README.md` | project entry point |
| `USER_GUIDE.md` | **this guide** |

---

## 15. Citation

If you use this for published work, cite the underlying tool:

> Trofimova E, Jaschke PR. *Plaque Size Tool: An automated plaque analysis tool for simplifying
> and standardising bacteriophage plaque morphology measurements.* Virology. 2021;561(April):1–5.
> doi:10.1016/j.virol.2021.05.011

The turbidity measurement, GUI, batch OD comparison, and watershed/HEIC/QC extensions are
additions to that validated tool (describe them in your methods as above).
