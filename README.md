# Plaque Toolkit

*Nicknamed **"Frankenstein's Plaque Lab"** — it stitches several tools into one.*

A desktop + command-line toolkit for measuring bacteriophage **plaques** on Petri-dish
photos: **size** (area and diameter in mm), **turbidity** (clarity / optical density),
**count**, and **titer (PFU/mL)** — with an interactive editor, batch cross-phage
comparison, and publication-ready figures. Runs on **Windows** and **macOS (Apple Silicon)**.

It is built on the **published, peer-reviewed Plaque Size Tool**
(Trofimova & Jaschke, *Virology* 2021, [doi:10.1016/j.virol.2021.05.011](https://doi.org/10.1016/j.virol.2021.05.011)).
The validated detection/sizing algorithm is preserved unchanged as a selectable **Published**
mode; everything else (turbidity, the GUI, the Sensitive and Precise detection modes, HEIC
support, watershed splitting, the ML classifier) is an **in-house extension** that has **not**
been independently validated. The distinction matters for publication — see
[**Engines**](docs/ENGINES.md) and [**Publication**](docs/PUBLICATION.md).

> **Honesty note.** Only **Published** mode reproduces a peer-reviewed method and may be
> cited as such. **Current**, **Sensitive**, **Precise**, and the classifier are useful but
> unvalidated; to publish counts/sizes from them you must validate them on your *own* plates
> (see [PUBLICATION.md](docs/PUBLICATION.md)).

---

## 60-second quick start

### Option A — the desktop app (point-and-click)

1. **Get it.** A clone or ZIP contains no built app: run `conda env create -f environment.yml`
   ([INSTALL.md](docs/INSTALL.md)), then double-click **`Plaque Toolkit.command`** (macOS),
   **`Plaque Toolkit.bat`** (Windows) or **`Plaque Toolkit.sh`** (Linux). A Windows installer, if you were
   given one (`PlaqueToolkitFullSetup.exe` has **Precise** built in), needs no conda.
2. **Measure.** **Open image…** (to try: `Test_plates/large/Plate_10.tif`), check the **Dish** size and
   the outlines, and correct them by hand if needed.
3. **Figure.** Tick **Place key on figure**, then **Export all**: `out/` next to the photo gets the
   annotated figure, its legend key, a legend sentence and the CSV.

Other tabs: **Batch**, **Compare turbidity**, **Analyze**, **Validate**, **Fiji agreement**, **About**.
Plaques are numbered **1…N from the top**.

### Option B — drag-and-drop launchers (no app, no commands)

Drag a photo (or folder) onto one of the `.bat` files in this folder. iPhone **HEIC works
directly**.

| Drag onto… | What it does |
|---|---|
| **`Measure Plaques.bat`** | Auto-measure size + turbidity → CSV + annotated image in `out\` |
| **`Edit Plaques (GUI).bat`** | Open the click-editor to add/remove plaques by hand, then save |
| **`Batch Plates (CSV per plate).bat`** | Measure a whole folder → one CSV per plate + `summary.csv` |
| **`Original Plaque Size Tool (1 plate).bat`** / **`(batch).bat`** | The exact **Published** (citable) engine |
| **`Compare Turbidity.bat`** | Cross-phage optical-density turbidity, clarity, titer, figures |
| **`Precise Detect (best engine).bat`** | The best detector (PST + PlaqSeg YOLO) |
| **`Add Scale Bar.bat`** | Stamp a physical "5 mm" scale bar onto a photo |
| **`Plaque Toolkit (app).bat`** | Launch the desktop app from source |

There is also a **`Plaque Toolkit (all versions)\`** hub with an interactive HTML readme that
builds the exact command for you.

---

## The four detection engines

This is the core concept. Pick the engine for the job; only one is citable.

| Engine | What it is | Validation status | Use it for |
|---|---|---|---|
| **Published** | The exact Trofimova & Jaschke 2021 measurement algorithm. Byte-identical to the original upstream tool on neutral-grey TIFF/PNG input; the image is *read* the modern way (EXIF-aware, HEIC-capable, in-memory dimming), which can shift diameters by up to ~0.5 mm on **colour-cast or JPEG** plates — see [docs/UPSTREAM_EXACT.md](docs/UPSTREAM_EXACT.md) and the opt-in `--upstream-exact` flag. | **Peer-reviewed & validated.** The only citable mode. Byte-identical to the upstream program on neutral-grey TIFF/PNG; up to ~0.5 mm apart on colour-cast or JPEG plates (the ~0.04 mm figure is Current vs Published). | Numbers that go in a paper. |
| **Current** | Same algorithm + bug-fixes + non-truncated values + (in the desktop app / click-editor / Precise front end only) a corrected dish/calibration that picks the roundest large contour so the dark surround can't hijack the mm scale; the size CLI `plaque_size_tool.py`, the Measure/Batch `.bat` launchers and the turbidity tool still take the largest contour, as upstream does. | In-house. Differs from Published only by ≤ ~0.04 mm / count unchanged on the bundled plates. | Routine day-to-day measuring (the **default**). |
| **Sensitive** | Current with the size gates lowered to catch sub-0.4 mm plaques. | **In-house, not validated.** Higher recall **but more false positives** — verify by eye. | Finding tiny plaques; exploratory counts. |
| **Precise** | PST dish + calibration → artifact masks → **PlaqSeg YOLO** primary → density switch → gated PST-sensitive recall → union; optional learned plaque-vs-texture classifier gate. | **In-house, not validated;** PlaqSeg itself is not peer-reviewed. | The best detector on dense, countable plates. |

Full detail, including *why* ImageJ and the published ViralPlaque macro fail on these
top-lit iPhone plates: [**docs/ENGINES.md**](docs/ENGINES.md).

---

### Plaque size

Current and Sensitive offer **Standard** (the default), **Small (< ~2.5 mm)** and **Auto (both
scales)**; Published offers Standard and Small; Precise has its own fixed detection. Standard does not
find plaques under about 2.5 mm. Small outlines run smaller than Standard ones on the same plaque, so
do not mix the two in one dataset. See [docs/ENGINES.md](docs/ENGINES.md).

---

## Documentation map

Used an earlier version? Read [what changed for my existing results](docs/UPGRADING.md).

**→ [docs/README.md](docs/README.md) is the full, categorized documentation index — start there.** The
highlights:

| Doc | What's inside |
|---|---|
| [**docs/USER_GUIDE.md**](docs/USER_GUIDE.md) | How to do each task: measure, edit, batch, compare turbidity, scale bars, outputs, troubleshooting. |
| [**docs/ENGINES.md**](docs/ENGINES.md) | The four detection modes in depth: how each works, when to use it, and its validation status. |
| [**docs/UPSTREAM_EXACT.md**](docs/UPSTREAM_EXACT.md) | Exactly how Published differs from the original upstream *program*, with measured numbers, and the opt-in `--upstream-exact` flag. |
| [**docs/INSTALL.md**](docs/INSTALL.md) | Install on Windows / macOS / Linux: the two installers, run-from-source, and the optional Precise environment. |
| [**docs/PUBLICATION.md**](docs/PUBLICATION.md) | The honest validation playbook: what to validate, how (Fiji ground truth, Bland-Altman/ICC, plate-level stats, negative control), and what to write in Methods. |
| [**docs/DEVELOPER.md**](docs/DEVELOPER.md) | File map, the two-env vs unified-env design, the ML classifier, and how to rebuild the installers. |
| [**docs/STRUCTURE.md**](docs/STRUCTURE.md) | Every top-level file/folder mapped to its purpose. |
| [**releases/v1.1.0/MANIFEST.md**](releases/v1.1.0/MANIFEST.md) | The frozen record of v1.1.0: source checksums, the exact library versions, and checksums of every number it produced on the bundled plates (the regression oracle). |
| [**docs/PLAQUE_SIZE_TOOL.md**](docs/PLAQUE_SIZE_TOOL.md) | Focused reference for the core `plaque_size_tool.py` size CLI. |
| [**docs/CREDITS_AND_LINEAGE.md**](docs/CREDITS_AND_LINEAGE.md) | Every upstream tool/model/dataset/library, its licence, and what's original here. |
| [**docs/VALIDATION_RESULTS.md**](docs/VALIDATION_RESULTS.md) · [**docs/PAPER_METHODS.md**](docs/PAPER_METHODS.md) | The local validation numbers, and paste‑ready Methods/Results text. |
| [**docs/VALIDATION_STUDY_PROTOCOL.md**](docs/VALIDATION_STUDY_PROTOCOL.md) | Checklist for validating on **new plates from scratch**: plate design, photography, blind labelling, scoring against other tools, and the archive a reviewer can re-run. |
| [**docs/MANUSCRIPT_METHODS_AND_AI.md**](docs/MANUSCRIPT_METHODS_AND_AI.md) | Brief paste‑ready Methods paragraph **+ a use‑of‑AI statement** for a manuscript. |
| [**docs/TRAINING_AND_MODELS.md**](docs/TRAINING_AND_MODELS.md) | **How the models were built and trained** — the classifier, datasets, the fine‑tune loop, tuning, and provenance. |
| [**docs/HOW_IT_WAS_BUILT.md**](docs/HOW_IT_WAS_BUILT.md) | The build‑and‑design narrative: origin, architecture, the four engines, and the honesty caveats. |
| [**plaque_stats/README.md**](plaque_stats/README.md) | The standalone **stats & violin** analysis workspace (CLI + R‑Shiny + Python‑Shiny + frozen app). |
| [**LICENSING.md**](LICENSING.md) · [**THIRD_PARTY_LICENSES.md**](THIRD_PARTY_LICENSES.md) | Per‑build licensing and every bundled component's licence. |
| `docs/STATS_EXPLAINED.html`, `docs/TOOL_ATLAS.html`, `docs/guide.html`, `docs/setup_and_run.html` | Interactive/visual HTML guides. |

The original upstream Plaque Size Tool manual (install via pip, Colab link, original CLI
options) is preserved at [**docs/UPSTREAM_README.md**](docs/UPSTREAM_README.md).

---

## What it measures

| Quantity | Where |
|---|---|
| Plaque **area** (px² and mm²) and **diameter** (px and mm) | every engine |
| Plaque **count** | every engine |
| **Brightness** inside each plaque (`MEAN_GRAY`, 0–255) | every engine |
| **Turbidity** — within-plate clarity index (`TURBIDITY_REL`) | size tool & GUI |
| **Turbidity** — absolute optical density (OD) + clarity class | Compare Turbidity tool |
| **Titer (PFU/mL)** | Compare Turbidity tool |
| **Per-phage statistics + box/histogram figures** | Compare Turbidity tool |

mm values require the dish diameter (`-p`, e.g. `100`). Without it you still get pixel values.

---

## Legend key

Every figure that colours its samples, plates or phages comes with a **legend key**: a small
image listing each one with the exact colour, marker and fill it has in the figure, in the
figure's font, plus a **legend text starter** to paste into your figure legend, e.g.

> WT (gold, filled rectangles with black outline); 2-4 (sky blue, filled rectangles with black outline); plate1 (blue, filled circles with black outline).

Format: `NAME (colour, marker or line); NAME (...); ...` — plain colour names, *filled*/*open*
markers, the outline colour when it differs. Edit it freely; it is a starting point.

* **Desktop app, Analyze tab:** beside **Save figure…** — **Legend key…** (saves the key in the
  figure's format: PNG, SVG, PDF, TIFF or EPS), **Place key on figure** (draws the same key just
  outside the plot's top-right corner), and the read-only **Legend text starter** line with
  **Copy**. The key always follows the figure on screen: rename a sample or change the palette
  and re-Analyze, and the key and the sentence change with it. **Export everything (ZIP)**
  includes `violin_<metric>_legend_key.(png|svg|pdf|tiff)` and `violin_<metric>_legend_text.txt`.
* **Compare turbidity:** each colour histogram is saved with `hist_<metric>_legend_key.png` and
  `hist_<metric>_legend_text.txt` beside it, and so is each box plot (`compare_<metric>_…`); the
  tab shows the text starter with **Copy** and has **Legend key…** and **Place key on figure**
  (on at first launch).
* **Measure and Batch:** the plate overlay has a key of its outline colours: **More ▾ → Legend key…**
  (also written by **Export all** and **Save results**); Batch writes it beside every annotated image.
  Both tabs have **Place key on figure**.
* **Fiji agreement:** **Legend key…**, **Place key on figure** and the text starter.
* **Plaque Stats (CLI and web app):** the CLI writes `<figure>_legend_key.<fmt>` and
  `<figure>_legend_text.txt` beside every violin/grouped figure (`--no-legend-key` to skip,
  `--no-legend` to keep the key off the figure); the web app (`app_py.py`) and the R Shiny
  app (`app.R`) each have a *Legend key* download (PNG + SVG + PDF + text, zipped),
  *Place key on figure* and the text starter with *Copy*.
* **`measure_samples.py` and `plot_sensitive_violin.py`:** every picture gets
  `<picture>_legend_key.*` and `<picture>_legend_text.txt`; `--key-on-figure` also draws the key on it.
* **`make_figure.py`:** always writes `<out>_legend_key.(png|pdf|svg)` +
  `<out>_legend_text.txt` (`--legend-key` is still accepted and no longer needed);
  `--key-on-figure` draws it on the figure.
* **`plaque_gui.py` (click editor) and the Precise engine's own overlay:** every saved picture
  gets its key and legend text; the click editor has `--key-on-figure`.

SVG and PDF keys keep the names as real text (editable in Illustrator/Inkscape). Figures
that colour nothing by sample, group or class (tables, for example) have no key.

## One style for the whole paper (R Shiny app)

The R Shiny app (`plaque_stats/app.R`) reads the same `paper_style.json` that
[CFU Plot Studio](https://github.com/mbaffour/cfu-plot-studio) 0.4.0 writes with **Save as
paper style**, so one file gives every figure of a paper — CFU plots and plaque violins alike —
the same strain colours and font.

* **Colours belong to names.** A sample's colour is stored against its NAME, not its position
  in the file: load another CSV and every name the app has seen keeps its colour, and a new
  name takes the first colour of the current theme no other name is using. Choosing another
  colour theme (or typing custom hex) recolours the names loaded now, in order. The legend key
  and the text starter follow, since they are built from the same mapping.
* **Font and look.** The sidebar's **Font** menu (Default sans, Arial, Helvetica, Times New
  Roman, Serif, Custom…), **Base font size**, **Axis colour** and **Axis line width** are
  threaded through the figure, the n row, the significance brackets, the key placed on the
  figure and the stand-alone key files, so all of them share one font and size. A font this
  machine does not have is drawn in the default sans; the app says so once and in the line
  under the inputs.
* **The paper style.** At every start the app looks for `paper_style.json` beside `app.R`
  (or wherever the `CFU_PAPER_STYLE` environment variable points) and applies it; the line
  under the look inputs says `Paper style: <file name>, saved <when>` or `No paper style (looked
  for paper_style.json beside the app).` (with `CFU_PAPER_STYLE` set it names that file and
  says `named by CFU_PAPER_STYLE`). An unreadable file says so and changes nothing. The file is git-ignored.

Only the settings both apps share are taken (an explicit allowlist); everything else in the
file is ignored:

| `paper_style.json` → `settings` | R Shiny input | how |
|---|---|---|
| `font_family` (+ `font_family_custom`) | **Font** (+ **Custom font name**) | a family the menu lacks goes through *Custom…* |
| `font_size` | **Base font size** | ggplot `base_size` |
| `axis_color` | **Axis colour** | `axis.line`, `axis.ticks`, the frame |
| `axis_line_width` | **Axis line width** | `axis.line`, `axis.ticks`; the frame is 0.1 heavier, as before |
| `sample_palette` (name → hex) | the colour registry | merged BY NAME; names your data lacks are kept; the violins are coloured by sample even with plates present |
| `title_size`, `time_palette`, `plot_title`, `legend_position`, `x_angle`, `download_width`, `download_height`, `y_min`, `y_max`, `plot_mode`, `box_line_width`, … | — | ignored |

With every input at its default the figure is byte-identical to 1.2.0
(`tests/test_paper_style.py` renders it with both versions of `app.R` and compares the SVGs).
The Python front-ends (`plaque_stats.py`, `app_py.py`, the Analyze tab) do not read the file
yet.

---

## Citation

If you use this for published work, cite the underlying validated tool, and describe any
in-house extensions you used (and your own validation of them) in your Methods — see
[PUBLICATION.md](docs/PUBLICATION.md).

> Trofimova E, Jaschke PR. *Plaque Size Tool: An automated plaque analysis tool for
> simplifying and standardising bacteriophage plaque morphology measurements.* Virology.
> 2021;561(April):1–5. doi:10.1016/j.virol.2021.05.011

The upstream source is at <https://github.com/ellinium/plaque_size_tool>.

If you use the **Precise** engine (Full build), also cite **OnePetri**, whose dataset/model lineage
it derives from:

> Shamash M, Maurice CF. *OnePetri: accelerating common bacteriophage Petri dish assays with
> computer vision.* PHAGE. 2021. doi:10.1089/phage.2021.0012

## Large files (contributors)

This repo already contains some large binaries (test-plate `.tif` images and model
weights `.pt`, tens of MB each). The `.pt` weights (`_plaqseg/models/*.pt`,
`_research/clf/plaque_clf.pt`) are committed as **ordinary git blobs**, not LFS pointers —
`.gitattributes` declares an LFS rule for `*.pt`, but git-lfs was not installed when they were
added — so a plain clone, a GitHub source tarball and a **Zenodo source archive all include the
CC BY-NC-SA 4.0 weights** (see [LICENSING.md](LICENSING.md)). To keep the repo from growing
further, **new** large assets should be added via **[Git LFS](https://git-lfs.com/)** or attached
as **GitHub release assets** rather than committed as ordinary blobs:

```bash
git lfs install          # once per machine
# *.tif, *.tiff, *.heic and *.pt are already routed to LFS in .gitattributes,
# so any new/changed file matching those patterns is tracked automatically.
```

Existing history is intentionally left untouched (no rewrite), so already-committed
files stay as they are — this only changes how *future* large files are stored.

> **Caution:** the Hugging Face Space builds from a shallow clone (`webapp/Dockerfile`,
> `git clone --depth 1`) and relies on the weights being plain files. Pushing a `.pt` through
> LFS would leave the Space with a pointer file and break it unless a `git lfs pull` step is
> added to that Dockerfile.

## License

**Free and open for everyone** — see **[LICENSING.md](LICENSING.md)** for the details, and
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) for every bundled component.

- Our own source code is **Apache‑2.0** ([LICENSE](LICENSE)), building on the peer‑reviewed
  **Plaque Size Tool** (also Apache‑2.0).
- The **Light** installer (`PlaqueToolkitSetup.exe`) is entirely permissive — **Apache‑2.0, free for
  any use including commercial.**
- The **Full** installer (`PlaqueToolkitFullSetup.exe`) adds the **Precise** engine, which is built on
  **Ultralytics YOLO (AGPL‑3.0)** and **PlaqSeg/classifier weights trained on the OnePetri dataset
  (CC BY‑NC‑SA 4.0, NonCommercial)**. It is therefore **free for non‑commercial research use** under
  AGPL‑3.0 with the model weights under CC BY‑NC‑SA 4.0. For commercial use, use the Light build (or
  see [LICENSING.md](LICENSING.md)).

Attribution: Plaque Size Tool (Trofimova & Jaschke 2021), OnePetri (Shamash & Maurice 2021),
Ultralytics YOLO, Qt/PySide6, and the libraries listed in
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
