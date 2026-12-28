# What changed for my existing results

For people who used the toolkit before the December 2026 changes. The full list is in the
[CHANGELOG](https://github.com/mbaffour/plaque-toolkit/blob/main/CHANGELOG.md).

## Will my numbers change?

No measured value changes in this round: no diameter, area, count, turbidity, titer, test result or
table. One drawn value does: in the **R app**, with Statistical unit "per plaque", the bar, whisker
and value label on the figure used to be the plate means while the test and the sentence used the
plaques. The figure now shows what the sentence says (and what Python draws). **Redraw R figures made
with "per plaque"**; "per plate" and "auto" figures are unchanged.
The size command line's `data-green-*.csv` files (default and `--published`) and the turbidity tool's
`plaques_all.csv` and `per_phage.csv` are byte-identical to v1.1.0 on the bundled plates. Earlier
rounds of changes are listed separately in the CHANGELOG, some with their own "Numbers that change".

**Three ways a statistics run could be wrong without a message** were found by the review of
27 December 2026 and are closed. If one applies to an analysis you made, run it again:

- **Numbers written with thousands separators** (`1,210`). They were read as 1.21 (statistics
  command line, web app, R app and the desktop Analyze tab; v1.1.0 dropped such rows instead).
  They are now read as 1210 where the column proves it and refused where it could mean either.
- **`--replicate` with a column name that is not in the file** (a typing mistake). The run went
  on per plaque, without plates, and gave far smaller p-values. It is now an error. Also in v1.1.0.
- **`--metric` with a name that is not a column**, on a long-format file. Every measurement in
  the file (diameters and areas together) went into one test. It is now an error. Also in v1.1.0.

The same review's second part found faults that are **not fixed**; three can make a number or a
picture wrong: the dish circle on a photo with a wide, plain, near-black margin (every mm value
too small), Measure's "Detect area" adding a plaque twice, and `add_scale.py`'s bar on some
plates. They are described in the CHANGELOG under "Found by the second run of the review".

## I built an analysis by adding one combined CSV in Analyze. Is it still right?

**Re-run it.** If one CSV held several samples (a `group` or `sample` column) and you added it with
**Add CSV(s)** or **Import & assign**, every group was put into one sample, plate by plate. That
analysis compared mixtures. The file is now split into one sample per name. Analyses made with
**Load study…**, or from one file per sample, are not affected.

## My script checks the exit code

Some runs that used to report success now report failure. The full table is in the
[user guide](USER_GUIDE.md#6b-exit-codes).

| Now non-zero | Code |
|---|---|
| Size tool: no arguments, `-i` with `-d`, `-p nan` | 2 |
| Size tool: `-d` on a missing or empty folder, output folder that cannot be written | 1 |
| `summarize_plates.py` on a missing or empty folder | 1 |
| `python -m app.batch_measure` when an image failed | 1 |
| `plaque_app.py` with an unknown option | 2 |
| `make_figure.py` without a CSV | 1 |
| Statistics tool: `--replicate` or `--metric` naming no column; a number column that could be read two ways; a long file whose measurements would be pooled | 1 |
| `summarize_plates.py`, the agreement tool, `plaque_gui.py`, `measure_samples.py`: a file they would write is a symbolic link | 1 |

## Which files and names are different?

- Two photos with the same name and different extensions in one folder (`a.tif` and `a.png`) used to
  overwrite each other's results. They are now written as `a_tif` and `a_png`.
- Each command-line overlay and the Fiji bundle's map have a legend key and legend text beside them.
- `measure_samples.py` writes `<picture>_legend_key.*` and `<picture>_legend_text.txt` beside each of
  its pictures, and `plot_sensitive_violin.py` beside its figure. The pictures are unchanged unless you
  pass `--key-on-figure`; in the CSVs only the marked names in `SUMMARY.csv` differ (below).
- `make_figure.py` always writes `<out>_legend_key.*` and `<out>_legend_text.txt` (`--legend-key` is
  still accepted). A save from the `plaque_gui.py` click editor writes `out_<name>_legend_key.*` and
  the legend text; the Precise engine writes `precise_overlay_<name>_legend_key.jpg` (+ `.png`) and
  `precise_overlay_<name>_legend_text.txt` beside its overlay. A folder you process again gains these
  files; the pictures and tables themselves are unchanged.
- `plot_sensitive_violin.py` marks formula-like sample names in its pooled CSV as `SUMMARY.csv` does.
- Batch renames the previous combined tables to `stale_*` until a run completes. When a plate is
  measured again, its earlier per-image files are renamed `stale_<file>` first and removed once the new
  ones are written.
- Batch's `run_metadata.json` has `complete`, `cancelled`, `skipped_files` and `planned`, and keeps
  earlier runs under `previous_runs`, as the size tool's does.
- A sample or plate name starting with `=`, `+`, `-` or `@` is written with a leading apostrophe in the
  statistics CSVs, `summary.csv` and `SUMMARY.csv` (`measure_samples.py`). In the compiled Excel
  workbook the cell is stored as text and holds the name as typed, with no apostrophe.
  The same holds for the Analyze tab's saved study and tables, the Batch tables and the label store's
  catalog. The desktop readers (**Load study…**, **Add CSV(s)**, **Import & assign**, the label store)
  remove the apostrophe again; other programs (R, pandas, a spreadsheet opening the CSV) show it.
  A name that already starts with an apostrophe and then one of those characters (`'+a.tif`) is
  written with one more (`''+a.tif`), so it is not confused with `+a.tif`; a name that is only a signed
  number (`-5`) is written as it is.
- The compiled Excel workbook has new `N_PLATES_SIZED_<mode>` columns after `N_PLATES`, so later
  columns have moved right.
- Exported label files store the photo's file name, not its full path. Keep each photo with its labels:
  it is looked for beside the label file, in the folder chosen on **Validate**, and, for labels in the
  toolkit's own `out` folder, one folder up.

## Why do outlines or progress lines look different?

- Plaques recovered by the watershed split are outlined **dash-dot** where they were solid: purple in
  the app, in Batch and in saved app figures, cyan in the `--watershed` command-line overlay. Keys and
  legend text say so. Default overlays are byte-identical.
- Batch measures up to four plates at a time, so plates finish out of order: the status reads
  "k of N plates done (latest: …)", and a script reading `progress` lines sees names out of order.

## Why does a sentence or a label read differently?

- Figures and sentences say "Diameter (mm)" where they used the column name `diameter_mm`.
- The agreement sentence gives the regression slope to three decimals, and says so when an ICC limit
  falls outside -1 to 1.
- The bootstrap interval of the median is called "approximate" below 20 plates per group. The interval
  itself is unchanged.

## Why does a plate or a photo behave differently?

- A 16-bit TIFF with an orientation tag used to read as all white (0 plaques). It is read correctly now.
- New warnings name a nearly black, white or flat image, an unusual dish size and a scale taken from
  the image file. A decimal comma in the **Dish** box is read as one (`9,5` used to become 95).
- A bundled Precise model file that is not the shipped one is refused. See
  [using your own weights](TRAINING_AND_MODELS.md#using-weights-you-trained-yourself).
- The photo web app draws the plate as the desktop app does, and refuses uploads over 30 MB or
  60 megapixels. The plot and agreement web apps refuse uploads over 20 MB.

## A statistics file that used to be read is now refused

- **A comma or point that could be a thousands separator or a decimal mark** (`1,210` beside
  `950`): write the numbers without thousands separators, or with a decimal part.
- **A long-format file** (one column naming the measurement, one column of numbers): pass
  `--metric <that column> --value <one measurement>`, or keep one measurement in the file.
- **A label column called `measurement`, `parameter`, `variable`, `measure`, `quantity` or
  `metrics`** beside a number column whose name does not say what it holds: rename the label
  column, or name the number column after its measurement (`diameter_mm`, `area_mm2`, `count`).
- **The toolkit's grey-value or transmittance column beside a label column that holds a
  measurement word** (`class` = turbidity / clear): rename the label's values; the message's
  advice to rename the number column does not fit this case.

## Installing

- An existing `plaque` conda environment needs `conda env update -n plaque -f environment.yml`
  once (the statistics and agreement browser apps need `shiny`); with pip, run
  `pip install -r requirements.txt` again.
- `Run R App.bat` uses the newest installed R; set `PLAQUE_RSCRIPT` to the `Rscript.exe` of the R
  that has the packages if that is another one. The Windows launchers were rewritten and have
  not been run on Windows: see [WINDOWS_CHECKLIST.md](WINDOWS_CHECKLIST.md).
