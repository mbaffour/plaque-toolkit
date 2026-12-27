# Plaque Stats & Violins

> **New here?** Open **[`GUIDE.html`](GUIDE.html)** — a visual, worked‑example walkthrough (your data
> in → violin figure + statistics out). This README is the full text reference.
>
> **Validating the tool against manual measurements?** See the **[`agreement/`](agreement)** subfolder —
> tool‑vs‑manual method comparison (Bland–Altman + ICC), with its own interactive
> [`GUIDE.html`](agreement/GUIDE.html). Its CLI (`agreement.py pairs.csv`) **prints which two columns it
> compared** (`columns: tool = …, manual/reference = …`) and, when it has to guess, prefers the
> diameter or area columns that match `--what diameters|area`; pass `--tool` / `--manual` to name them.

A small, self‑contained package for turning plaque measurements from **different samples** into
**publication‑ready, reproducible, customizable violin plots** plus **statistics and data
summaries**. It ships two front‑ends that read the **same data format** and give the **same numbers**:

- **`plaque_stats.py`** — a Python script/CLI (batch, scriptable, reproducible).
- **`app.R`** — an interactive R‑Shiny app (point‑and‑click, live preview, downloads).

It is built around the correct experimental design for plaque data: **the plate is the experimental
unit**, so by default the statistics are computed on **per‑plate means** (this avoids
pseudoreplication — treating hundreds of plaques from a few plates as if they were independent).

---

## 1. The data format (put your data in one of these)

**One row per plaque.** A tidy CSV (or TSV/Excel). There are two accepted shapes — pick whichever is
easier for you; both tools auto‑detect which one you gave them.

### Format A — WIDE  *(recommended; it's basically the app's per‑plaque export + two label columns)*

```csv
group,replicate,diameter_mm,area_mm2,turbidity
T4,plate1,2.34,4.30,0.12
T4,plate1,2.51,4.95,0.08
T4,plate2,2.20,3.80,0.10
T7,plate1,1.80,2.54,0.62
lambda,plate1,3.10,7.55,0.30
```

### Format B — LONG  *(one file can hold several metrics)*

```csv
group,replicate,metric,value
T4,plate1,diameter_mm,2.34
T4,plate1,diameter_mm,2.51
T7,plate1,diameter_mm,1.80
T4,plate1,turbidity,0.12
```

> A LONG file that holds **several** metrics **requires `--value <metric>`** (e.g. `--value diameter_mm`);
> the tool refuses to run otherwise, because pooling diameter, area and turbidity would mix units.
> A LONG file with a single metric needs no flag.

### The columns

| column | required? | what it is | example |
|---|---|---|---|
| **`group`** | **required** | the sample / condition / phage you are comparing — the x‑axis categories | `T4`, `T7`, `lambda`, `WT`, `mutant` |
| **`replicate`** | **strongly recommended** | the **plate** (biological/experimental unit). With it, stats are computed **per plate**; without it, plaques are pooled and you'll get a pseudoreplication warning | `plate1`, `2026‑07‑01_A` |
| **`value`** | LONG only | the number to analyse | `2.34` |
| **`metric`** | LONG only | which measurement each `value` is (lets one file hold diameter + area + turbidity) | `diameter_mm` |
| *numeric columns* | WIDE | any measurement columns (`diameter_mm`, `area_mm2`, `turbidity`, …); you pick which to plot | `2.34` |

> **Coming from the Plaque Toolkit?** Its per‑plaque CSV already has `AREA_MM2`, `DIAMETER_MM`,
> `TURBIDITY_REL`, etc. To use it here: add a **`group`** column (the phage/sample) and a
> **`replicate`** column (the plate/photo), then stack the per‑plate files into one CSV. Rename to
> lower‑case (`diameter_mm`) or just pass `--value DIAMETER_MM`.

**Write numbers without thousands separators.** `1,210` can mean 1210 or 1.21, and a wrong guess is
a factor of 1000. Commas are read as thousands separators only where the column itself proves it
(`1,234,567`, `1,210.5`, or a `950.5` in the same column), and as decimal commas where the column or
another number column of the file proves that (`1,5`, `12,25`). A column that could mean either is
refused with a message that names the cells; nothing is guessed. A file that is not UTF‑8 is read as
Windows‑1252, with a note.

A ready‑to‑copy **`TEMPLATE.csv`** and two worked **`example_data_*.csv`** files are in this folder
(regenerate them any time with `python plaque_stats.py --make-example`).

---

## 2. What you get

For each run of `plaque_stats.py` (the R app gives the same numbers and offers the figure, the legend
key and the CSV tables as downloads; it writes no report or `run_config` file):

- **A violin plot in the _Violin SuperPlot_ style** (Lord *et al.* 2020, *J Cell Biol*; Kenny &
  Schoen 2021, *Mol Biol Cell*) — the convention used in current top‑journal papers: a soft,
  **neutral‑grey violin** for the distribution, individual **plaque points coloured by plate**, the
  **plate means as large outlined markers**, and the summary drawn as **mean ± SEM of the plate
  means** (the value the statistics actually use). **No boxes.** Colour‑blind‑safe, minimal
  Nature‑style axes (only left/bottom spines), and fully customizable.
- **`summary_by_group_<metric>.csv`** — n plaques, n plates, mean, SD, SEM, 95% CI, median, Q1/Q3, IQR,
  min/max, CV%.
- **`summary_by_replicate_<metric>.csv`** — the per‑plate means (what the stats use).
- **`stats_table_<metric>.{png,svg,pdf}`** — a rendered, slide‑ready **descriptive‑statistics table**
  (n, plates, Mean ± SD, mean, SD, SEM, 95% CI, median, IQR, CV%).
- **`pairwise_table_<metric>.{png,svg,pdf}`** + **`pairwise_tests_<metric>.csv`** — every pairwise
  comparison with the **magnitude** (Δ of the group means) and the **adjusted p‑value** + significance.

**Everything — the violin *and* both tables — is written in every format you pass to `--formats`
(default `png,svg,pdf`). SVG and PDF keep text as real, editable text**, so in **Inkscape / Illustrator**
you can select and change any colour, label, number or font. (Add `tiff` for a 300‑dpi LZW raster.)
- **`omnibus_test_<metric>.csv`** — the overall test.
- In the CSVs, a name that starts with `=`, `+`, `-` or `@` is written with a leading apostrophe
  (`+phage` becomes `'+phage`), so a spreadsheet does not run it as a formula. Numbers are unchanged.
- **`<figure>_legend_key.<fmt>`, `<figure>_legend_text.txt`** — the legend key and legend text.
- **Statistics** — an omnibus test + pairwise post‑hoc (see §4), with effect sizes.
- **`report_<metric>.md`** — a plain‑language summary **and a paste‑ready Methods/Results sentence**.
- **`run_config_<metric>.json`** — every setting + package versions, for reproducibility.
  `plaque_stats.py <the same data file> --config run_config_<metric>.json` repeats the run; the
  output folder comes from `--out` (default `plaque_stats_out`), never from the config file.

*(All output files are suffixed by the metric — e.g. `report_diameter_mm.md`,
`violin_diameter_mm.png` — so analysing several metrics into one folder never overwrites; two
metric names that differ only in punctuation, such as `sig+` and `sig-`, get `_2` on the second. Reading
`.xlsx` needs `openpyxl`; `.csv` needs nothing extra.)*
- Figures export as **PNG (300 dpi), SVG and PDF** — SVG/PDF keep text **editable** in
  Illustrator / Inkscape.

---

## 3. Running it

### Python (`plaque_stats.py`)

```bash
pip install -r requirements.txt        # pandas numpy matplotlib scipy (+ optional tabulate, openpyxl)

# make the example/template files
python plaque_stats.py --make-example

# analyse: compare diameter across groups, using the plate as the unit
python plaque_stats.py example_data_wide.csv \
    --group group --value diameter_mm --replicate replicate \
    --out results --title "Plaque diameter by phage"
```

Common options (everything except `--out` is also settable from a JSON `--config`):

| flag | meaning |
|---|---|
| `--value diameter_mm` | which measurement to analyse (WIDE) / which `metric` (LONG) |
| `--replicate replicate` | the plate column (omit if you truly have no replicates). A name that is not a column of the file is an error; it used to be ignored, and single plaques were tested |
| `--metric metric` | LONG files only: the COLUMN that says what each row measures. To pick one measurement use `--value`; a `--metric` that names no column is an error |
| `--unit auto\|replicate\|plaque` | statistical unit (default `auto` → per‑plate when replicates exist) |
| `--parametric auto\|parametric\|nonparametric` | force a test family (default `auto`: parametric on plate means; rank tests only with ≥ 8 per group and rejected normality — see §4) |
| `--subgroup col --control LEVEL` | second factor (e.g. host): each non‑control level is tested against `LEVEL` **within every group**; the p‑values are **Holm‑adjusted within each group** and the raw p is kept in the CSV as `p_raw` |
| `--order T4,T7,lambda` | x‑axis order |
| `--palette okabe\|set2\|tab10\|warm\|cool\|grays` or `"#hex,#hex,…"` | a named colour theme, or your own per‑sample colours |
| `--equal-var auto\|yes\|no` | 3+ samples, parametric: `auto` lets Levene decide, `no` forces Welch's ANOVA + Games–Howell, `yes` forces ANOVA + Tukey |
| `--posthoc auto\|dunnett` with `--control NAME` | `dunnett`: compare every sample with one control (simultaneous 95 % intervals) instead of all pairs |
| `--detect 0.2` | report the plates per sample needed to detect this difference (unit of the measurement) with 80 % power; at least 3 |
| `--legend-key` / `--no-legend-key` | write (default) or skip `<figure>_legend_key.<fmt>` and `<figure>_legend_text.txt` beside the figure |
| `--no-legend` | keep the key off the figure itself |
| `--equivalence-margin 0.5` | adds a TOST equivalence test per pair for the margin you give (in the unit of the measurement) |
| `--annotate auto\|all\|adjacent\|letters\|none` | which pairs get significance brackets; `letters` draws a compact letter display instead (samples sharing a letter do not differ); with more than 5 samples `auto` shows only the significant comparisons against the first sample |
| `--violin-fill auto\|neutral\|group` | violin fill (default `auto`: neutral grey in SuperPlot mode; use `group` + `--palette` to colour each sample differently) |
| `--center mean\|median` | group centre marker (default mean) |
| `--error sd\|sem\|ci95\|iqr\|none` | error bar on the centre marker (auto: SEM for mean, IQR for median; with `--center median` only `iqr`, `ci95` (bootstrap) or `none`) |
| `--frame` | draw a full box/frame around the plot (all four spines) |
| `--no-n` | hide the `n = …` plaque‑count labels on top of each group |
| `--no-stats-table` | skip the rendered descriptive‑stats table PNG |
| `--formats png,svg,pdf,tiff` | which figure formats to write |
| `--title / --ylabel / --xlabel / --width / --height / --dpi / --log-y / --no-points / --theme` | figure customization (`--log-y` refuses values ≤ 0 unless `--log-y-drop-nonpositive` is given; the number dropped is then stated) |

### R‑Shiny (`app.R`)

```r
# first time only:
install.packages(c("shiny","ggplot2","dplyr","tidyr","readr","DT","ggpubr","scales","svglite","jsonlite","zip"))

# then, from the folder that contains plaque_stats/:
shiny::runApp("plaque_stats", launch.browser = TRUE)
# (or open app.R in RStudio and click "Run App")
```

Upload your CSV (or click **Load example data**), pick the `group` / `replicate` / value columns,
toggle the options, and **download** the figure (PNG/SVG/PDF) and the summary/stats tables. The
**Data format** tab restates the format above.

**One style for the whole paper.** The app reads the `paper_style.json` that
[CFU Plot Studio](https://github.com/mbaffour/cfu-plot-studio) 0.4.0 writes (**Save as paper
style**): put it beside `app.R`, or point the `CFU_PAPER_STYLE` environment variable at it, and
at every start the app takes its sample colours (`sample_palette`, merged **by sample name** —
names your data lacks are kept, so one file can name every strain of the paper), font
(`font_family` / `font_family_custom`), base font size (`font_size`), axis colour
(`axis_color`) and axis line width (`axis_line_width`); everything else in the file (plot title,
legend position, download size, y limits, `time_palette`, …) is ignored. The line under the look
inputs names the file and when it was saved, or says `No paper style (looked for …)`. Sample
colours are keyed by name in any case: load another CSV and every sample the session has seen
keeps its colour, a new one takes the first unused colour of the theme, and choosing another
theme recolours the loaded names in order. **Font**, **Base font size**, **Axis colour** and
**Axis line width** reach the figure, the n row, the brackets and the legend key alike; a font
this machine lacks is drawn in the default sans and the app says so. With every input at its
default the figure is unchanged from 1.2.0 (byte-identical SVG). See the toolkit README →
"One style for the whole paper" for the full mapping table.

### Python Shiny — the browser app (`app_py.py`)

A **web app (HTML in your browser)** that **imports `plaque_stats.py` directly** — the same
`plot_violin` / `group_summary` / `run_stats` functions the CLI uses — so the figure and every
statistic are **identical** (no re‑implementation). Same controls as the R app, plus the descriptive
+ pairwise tables and PNG/SVG/PDF downloads. It reads uploaded files up to 20 MB.

```bash
pip install shiny openpyxl                 # once (plus the requirements above)
shiny run --reload plaque_stats/app_py.py  # opens http://127.0.0.1:8000 in your browser
```

Use whichever you prefer — **CLI** (batch/scriptable), **R‑Shiny** (`app.R`), or **Python‑Shiny**
(`app_py.py`); all three read the same data format and give the same numbers.

### A self‑contained analysis workspace (double‑click launchers)

This folder is also a **stand‑alone analysis workspace** — drop data in, get figures out, no command
line needed. Double‑click a launcher (each looks for a Python that has the packages it needs, and
says what to install if there is none):

| launcher | what it does |
|---|---|
| **`Run Analysis App.bat`** | opens the browser app at `http://127.0.0.1:8000` (recommended) |
| **`Make Example + Template Data.bat`** | writes `TEMPLATE.csv` + the worked examples so you can see the format |
| **`Run CLI (example).bat`** | runs a full analysis on the example data into `results\` and opens it |
| **`Run R App.bat`** | launches the R‑Shiny version (needs R + its packages; uses the newest R, or the one `PLAQUE_RSCRIPT` names) |

Put your file in **`data\`**, run the app, and your figures/tables land in **`results\`**.
`START_HERE.txt` is the 3‑step quick‑start. Read `data\README.txt` for the format.

### Install it as a command (pip)

```bash
pip install .            # from this folder;  add [app] for the browser app, [excel] for .xlsx
plaque-stats --help                          # the CLI, from anywhere
plaque-stats data.csv --value diameter_mm --replicate replicate --out results
plaque-stats-app                             # launches the browser app + opens it
```

This keeps the flat layout, so `import plaque_stats`, `python plaque_stats.py …` and
`shiny run app_py.py` all still work exactly as before.

### Stand‑alone `.exe` (no Python needed)

For a collaborator with **no Python at all**, freeze the browser app into a Windows executable:

```powershell
powershell -ExecutionPolicy Bypass -File build_exe\build_app.ps1
# -> build_exe\dist\Plaque Stats App\Plaque Stats App.exe   (ship the whole folder)
```

Double‑clicking the `.exe` starts the app and opens it in the browser — zero setup. (One‑dir bundle,
~400 MB; the deep‑learning stack the desktop app uses is excluded since the stats app never needs it.)

### Keep the Downloads copy in sync

A stand‑alone copy for day‑to‑day analysis can live outside the repo (by default
`%USERPROFILE%\Downloads\Plaque Stats Analysis`; set `$env:PLAQUE_STATS_DEST` or pass the
destination as the first argument to point it elsewhere).
After changing the code here, refresh it (your dropped `data\` and generated `results\` in the copy are
never deleted):

```powershell
powershell -ExecutionPolicy Bypass -File sync_to_downloads.ps1
```

---

## 4. The statistics (and why plate‑level)

The **plate is the experimental unit**, so by default every test runs on **per‑plate means**, not on
individual plaques (pooling plaques is *pseudoreplication* and inflates significance). You can override
with `--unit plaque` (the report will flag it).

| situation | omnibus | pairwise post‑hoc |
|---|---|---|
| **2 groups**, parametric | Welch's *t*‑test | — (+ Cohen's *d*) |
| **2 groups**, non‑parametric | Mann–Whitney U | — |
| **>2 groups**, parametric, equal variances | one‑way ANOVA | Tukey HSD |
| **>2 groups**, parametric, **unequal variances** (Levene p < 0.05) | **Welch's ANOVA** | **Games–Howell** |
| **>2 groups**, non‑parametric | Kruskal–Wallis | Dunn (Holm‑adjusted) |

**How `auto` chooses.** With **fewer than 8 replicates (plates) in any group** — the usual case —
`auto` is **always parametric on the plate means**: Shapiro–Wilk is unreliable at that *n* and the rank
tests are underpowered (Mann–Whitney cannot reach p < 0.05 at 3 vs 3). Only when **every group has
≥ 8 replicates** does it consult Shapiro–Wilk (per group, Bonferroni‑corrected) and switch to the
non‑parametric family if normality is rejected.
A rank-based test is chosen only when every sample has at least 8 plates and Shapiro–Wilk rejects
normality (smallest p < 0.05 / m, m = samples tested); Levene's test at 0.05 only chooses classic
ANOVA + Tukey HSD or Welch's ANOVA + Games-Howell, never a rank test. In the parametric
>2‑group case, a failed Levene test switches ANOVA + Tukey to **Welch's ANOVA + Games–Howell**
(`--equal-var no` forces that choice, `--equal-var yes` forces ANOVA + Tukey; Levene cannot detect
unequal spread at 3 plates per sample, so choose it yourself when you expect it).
`--parametric parametric|nonparametric` overrides all of this; the report always states which test ran.
For `--subgroup`/`--control` comparisons `auto` always uses Welch's *t*‑test on the plate means:
normality is not checked there, whatever the number of plates (`--parametric nonparametric` gives
Mann–Whitney). The p‑values are Holm‑adjusted within that group (raw p kept as `p_raw`). Significance stars:
`*** p<0.001, ** p<0.01, * p<0.05, ns`.

> The Python and R tools use the same logic and are cross‑checked to give the **same p‑values** on the
> same data.

---

## 5. Reproducibility & customization

- **Reproducible:** point jitter is seeded (`--seed`); every command‑line run writes
  `run_config_<metric>.json` with all settings + `numpy`/`pandas`/`scipy` versions. Re‑running the same command reproduces the figure.
- **Customizable:** palette, group order, labels/title, show/hide points·box·mean·brackets, log axis,
  figure size and dpi, statistical unit and test family — all exposed in both tools.
- **Editable output:** SVG/PDF keep text as text for final tweaks in a vector editor.

---

## References (the visual scheme & stats)

- Lord SJ, Velle KB, Mullins RD, Fritz‑Laylin LK. **SuperPlots: Communicating reproducibility and
  variability in cell biology.** *J Cell Biol* 2020;219(6):e202001064. doi:10.1083/jcb.202001064
- Kenny M, Schoen I. **Violin SuperPlots: visualizing replicate heterogeneity in large data sets.**
  *Mol Biol Cell* 2021;32(15):1333–1334. doi:10.1091/mbc.E21‑03‑0130
- Okabe M, Ito K. *Color Universal Design* (the colour‑blind‑safe qualitative palette).

---

## 6. Files in this package

| file | what it is |
|---|---|
| `plaque_stats.py` | the Python analysis script / CLI |
| `app.R` | the R‑Shiny interactive app |
| `TEMPLATE.csv` | a blank‑ish template to copy your data into |
| `example_data_wide.csv` / `example_data_long.csv` | worked examples (3 phages × 3 plates) |
| `requirements.txt` | Python dependencies |
| `README.md` | this file |

Licensed the same way as the toolkit's permissive components — **Apache‑2.0** (only common permissive
libraries are used: pandas/numpy/matplotlib/scipy for Python; ggplot2/rstatix/ggpubr for R).
