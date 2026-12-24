# What changed for my existing results

For people who used the toolkit before the December 2026 changes. The full list is in the
[CHANGELOG](https://github.com/mbaffour/plaque-toolkit/blob/main/CHANGELOG.md).

## Will my numbers change?

No measured value changes in this round: no diameter, area, count, turbidity, titer or statistic.
The size command line's `data-green-*.csv` files (default and `--published`) and the turbidity tool's
`plaques_all.csv` and `per_phage.csv` are byte-identical to v1.1.0 on the bundled plates. Earlier
rounds of changes are listed separately in the CHANGELOG, some with their own "Numbers that change".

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

## Which files and names are different?

- Two photos with the same name and different extensions in one folder (`a.tif` and `a.png`) used to
  overwrite each other's results. They are now written as `a_tif` and `a_png`.
- Each command-line overlay and the Fiji bundle's map have a legend key and legend text beside them.
- Batch renames the previous combined tables to `stale_*` until a run completes, and
  `run_metadata.json` has `complete`, `cancelled` and `skipped_files`.
- A sample or plate name starting with `=`, `+`, `-` or `@` is written with a leading apostrophe in the
  statistics CSVs, `summary.csv` and `SUMMARY.csv` (`measure_samples.py`). In the compiled Excel
  workbook the cell is stored as text and holds the name as typed, with no apostrophe.
- The compiled Excel workbook has new `N_PLATES_SIZED_<mode>` columns after `N_PLATES`, so later
  columns have moved right.
- Exported label files store the photo's file name, not its full path. Keep each photo with its labels.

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
