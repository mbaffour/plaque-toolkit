# Changelog

All notable changes to the Plaque Toolkit. The version lives in `_version.py`
(one source of truth — see `AUDIT-2026-09.md`, PT-13).

**Honesty policy for this file.** Any release that changes a *measurement number*
says so explicitly, under a "Numbers that change" heading, naming the engine and
the conditions. A release with no such heading changed no number.

---

## Unreleased — improvement loop 2026-12 (same branch, on top of the click-through below)

Eight read-only reviews (security, documentation, desktop use, the analysis front-ends, speed,
measurement accuracy, the correctness of the maths, robustness to awkward inputs) were triaged
and fixed one file-lane at a time, each fix with a regression test that fails on the old code.
`plaque_size_tool.py` default and `--published` CSVs and the turbidity `plaques_all.csv` /
`per_phage.csv` stay byte-identical to the frozen v1.1.0 baseline. This entry grows as lanes
are merged. **Not done yet:** the second run of the whole-tool review (27 December) found 182 more faults,
three of them serious, and **none of those is fixed**: see "Found by the second run of the
review, not fixed" below. The turbidity tool's lane (QC of over-exposed blank / flat frames,
dark-frame warning, orientation tags, exit codes, 20 items) has been written and is on its own
branch, `claude/l12-turbidity`; it is **not in this build** because its independent check had
not finished.

**How this entry was checked.** After the first fixes were merged, seven independent read-only
verifiers (security, command lines, web and agreement, desktop, analysis and statistics,
documentation, and a crash investigation) tested the build against this entry. Sentences they
found false here were corrected. Faults they found are fixed where this entry says "found by
verification"; the ones left open are under "Known issues" at the end. Confirmed by a
verifier's own run: default and `--published` outputs equal the frozen baseline (documentation
verifier); Measure and Batch write byte-identical tables, overlays and keys for the same plate
and settings, and the app's Published equals `--published` (desktop verifier); 477 statistics
recomputed with SciPy / statsmodels (analysis verifier) and the agreement statistics recomputed
in R (web verifier) agree with the toolkit. Timings and file counts quoted below are the
fixing lanes' own before / after measurements on one Mac.

**The whole-tool review of 27 December 2026 ran in two parts.** In the first, the statistics
engine, security and privacy, packaging / installers / licences / CI, and speed and memory were
each read by a reviewer and then checked by an independent verifier; the reviewers of the other
twelve areas were stopped by the reviewing model's safeguards before they started. What those
four areas found is under "After the whole-tool review" below; each fix there was tested by a
second, independent verifier, the faults those verifiers found in the fixes were repaired, and
the repairs were verified again. In the second part, by the owner's decision, the other twelve
areas were reviewed on another model, on the build with those fixes in it: the size engine and
its command lines, turbidity and titer, every figure and the legend-key rule, the desktop
app's Measure tab, its Analyze / Batch / Fiji-agreement tabs, the web apps, the R app, the
Precise engine and labelling, the documentation, the test suite, the validation evidence, and
consistency across the tools. Eleven of those reviews were checked by an independent verifier;
the test suite's was not checked when this was written, and the review's completeness check
(what did no area look at?) had not run. **What the second part found is listed, not fixed.**
Not covered by anyone: Windows, the packaged app with the Precise engine, a real Precise run
(no torch on the machine used), and the published v1.1.0 installer.

### Numbers that change

No measured value changes (no diameter, area, count, turbidity or titer), and no test result
or table changes for a file that was read correctly and a command that was typed correctly.
One drawn value changes: the R app's bar and whisker under "per plaque" (next section).
**Three ways in which the statistics could give a wrong result without saying so are closed
(found by the whole-tool review; details under "After the whole-tool review"). Check older
analyses against them:**

* **Numbers with a thousands separator.** A cell such as `"1,210"` was read as 1.21 with only
  a console note (new in this branch; v1.1.0 dropped such rows). Such a column is now read as
  1210 where the column proves it and refused where it does not.
* **A mistyped `--replicate`** (statistics command line; also in v1.1.0) was ignored, and single
  plaques were tested as if they were independent. On a test file with no real difference
  this gave p < 0.001 where the plates gave p = 0.472. It is an error now.
* **A `--metric` that names no column** (statistics command line, long-format files; also in
  v1.1.0) was ignored, and every measurement of the file was pooled into one test (a small
  test file, diameters and areas mixed: p = 0.217 where the diameters alone give p = 0.770).
  It is an error now. `--metric` names the column that says what each row measures; `--value`
  picks the measurement.

### Results, texts and files that change (read this before re-running old work)

* **Analyze tab: a CSV that holds several samples is no longer pooled.** "Add CSV(s)" and
  "Import & assign" on a file with a `group` / `sample` column used to put every group into ONE
  sample, plate by plate (the shipped example gave plates of 72 / 73 / 74 plaques mixing T4, T7
  and lambda). The file is now split into one sample per name, as "Load study..." always did.
  **Any analysis built by adding a combined CSV that way was a comparison of mixtures and should
  be re-run.**
* **R app figures made with Statistical unit "per plaque" change** (found by verification).
  The test, the stars and the sentence used the plaques, but the bar, whisker and value label
  on the figure were still the plate means, so the figure contradicted its own sentence and
  the Python figure (verifier's data, one sample: bar 2.40, SEM 0.23 drawn; 2.52, SEM 0.05 in
  the sentence and in Python). R now draws what Python draws: on the shipped example T4
  2.59 -> 2.61, T7 1.78 -> 1.77, lambda unchanged at 3.16; the whiskers change too (SEM of
  T4 0.055 -> 0.038, lambda 0.012 -> 0.037). This was so
  in R at v1.1.0 and in November. No test result, p-value, table or CSV changes; "per plate"
  and "auto" figures are unchanged. **Redraw R figures made with "per plaque".**
* **Paste-ready sentences and axis labels.** Figures and sentences say "Diameter (mm)" /
  "Diameter in T4 was 2.00 ± 0.05 mm" instead of the raw column name (`diameter_mm`), in the
  statistics engine, the Python web app and R. The agreement sentence gives the regression slope
  to three decimals, as the figure does (0.98 -> 0.985 on the shipped validation data), and says
  so when an ICC limit falls outside -1 to 1 (the limits themselves are unchanged).
* **Median interval wording.** The bootstrap interval of the median is called "approximate"
  below 20 plates per group (the word was dropped at 10 plates before; a check with 1500
  simulations found about 90 % coverage at 8-12 plates, 93 % at 20). The interval is unchanged.
* **Exit codes.** Command lines now return non-zero where they used to "succeed": no arguments,
  `-d` on a missing / empty folder, `-i` together with `-d`, `-p nan`, an unwritable `-o`
  (checked before measuring), `summarize_plates.py` on a missing or empty folder,
  `python -m app.batch_measure` when an image failed, `plaque_app.py` with an unknown option,
  `make_figure.py` without a CSV. Scripts that ignored these cases will now see them.
* **File names, only on a real collision.** Two photos with the same name and different
  extensions in one folder (`a.tif` + `a.png`, a camera's raw + JPEG pair) used to overwrite each
  other's results; they are now written as `a_tif` / `a_png` (size command line and Batch).
* **New files beside outputs.** Every overlay of the size command line
  (`plaque_size_tool.py`) gets `out_<name>_legend_key.*` and `out_<name>_legend_text.txt`; the Fiji bundle's map gets its key and text; Batch writes
  `stale_*` copies of the previous combined tables until a run completes, and
  `run_metadata.json` gains `complete`, `cancelled`, `skipped_files`, `planned` (and Batch's
  record now keeps `previous_runs`, as the size tool's does). When a plate is measured
  again, its earlier per-image files are renamed `stale_<file>` first and removed once the new
  ones are written, so a plate that fails no longer leaves an old CSV looking current.
* **Watershed outlines are dash-dot.** Plaques recovered by the watershed split were drawn with
  a solid line; they are now dash-dot (purple in the app, in Batch and in saved app figures;
  cyan in the `--watershed` command-line overlay), and every key and legend text says so, so
  they can be told apart without colour. Default overlays are byte-identical.
* **Batch progress counts finished plates.** Folders of three or more images are measured up to
  four at a time (see Speed), so plates finish out of order: the status reads "k of N plates
  done (latest: ...)", and a script reading `progress` lines sees names out of order.
* `measure_samples.py` writes a sample or photo name starting with `=`, `+`, `-` or `@` with
  a leading apostrophe in `SUMMARY.csv` (`compile_excel.py` reads it back to the plain name).
* **CSV text cells.** A sample or plate name starting with `=`, `+`, `-` or `@` is written with
  a leading apostrophe in the statistics CSVs and `summary.csv`, so a spreadsheet cannot run it
  as a formula (`+phage` -> `'+phage`); in the compiled Excel workbook the cell is stored as
  text (it shows `+phage`, with no apostrophe character). Numbers are untouched.
  The same holds for the Analyze tab's saved study and tables, the Batch tables and the label
  store's catalog; the desktop readers (Load study, Add CSV(s), Import & assign, the label
  store) remove the mark again, so the name you see in the app is the name you typed. Other
  programs (R, pandas, a spreadsheet opening the CSV) show the apostrophe.
  After verification: a name that itself starts with an apostrophe and then one of those
  characters (`'+a.tif`) gets one more, so it is no longer merged with `+a.tif` when read back
  (Batch tables, `summary.csv`); a name that is only a signed number (`-5`) is no longer
  marked, in every writer alike. In a hand-made file `'=a` is read as the sample `=a`, unless
  the same column also holds a bare `=a`: then both are kept as typed and stay two samples
  (statistics readers, R, the Analyze tab).
* **Label files.** Exported labels store the photo's file name, not its full path. A label file
  can no longer make the app open or copy a file elsewhere on the computer: the photo is looked
  for beside the label file, in the folder chosen on Validate, and (for labels in the toolkit's
  own `out` folder) one folder up. Keep photos with their labels.
* **Compiled Excel workbook.** New `N_PLATES_SIZED_<mode>` columns after `N_PLATES` (the
  diameter statistics use only plates that have a size); later columns shift right.
* **Precise.** A bundled model file that is not the shipped one (SHA-256 pinned in
  `precise/weights_check.py`; the three hashes equal the files in the `v1.0.6` tag) is refused
  before loading; your own weights load as before with a one-line notice. Detection is unchanged.
  Not exercised with real model loading on the development machine (no torch there).
* **Photo web app.** The annotated plate is drawn as the desktop app draws it (numbered outlines
  at measured size, the dish circle the scale came from); the count banner and search-area ring
  are gone. Uploads over 30 MB or 60 megapixels are refused before decoding. The dish circle
  is red and dashed: the first version was an orange almost identical to the "classic detector
  only" outlines, so the key could not be read (found by verification). The title no longer
  makes the page scroll sideways on a phone.

### Legend key (the standing figure rule)

* `pip install .` now ships the legend-key module (it produced no keys before).
* The command-line overlay, the Fiji bundle's map, the Batch tab (button + legend text) and the
  photo web app's annotated plate have their legend key, legend text and, where there is a
  switch, the same key placed on the figure.
* With `plaque_stats/` itself on the import path (the Shiny app, the flat wheel) the measuring
  tools silently wrote no key files; fixed.
* Agreement figures mark points outside the limits of agreement with triangles as well as
  colour; keys and legend text follow.
* Agreement figure with a constant offset between the two methods (found by verification):
  every point was drawn as "outside the limits of agreement", because the limits have zero
  width and rounding put each point a hair outside. Now one line is drawn, labelled "mean bias
  = both 95% limits of agreement", no point is marked outside, and key and legend text list
  only what is drawn. The numbers were right before and are unchanged.
* Every figure the Measure editor saves was checked against its key (Save results, Export all,
  annotated figure, side-by-side, Fiji map): each key lists exactly the outline classes drawn.
  Two gaps fixed: saving a plate after erasing all its plaques left the old key and legend text
  beside a figure with no outlines (also in Batch), and "Legend key..." could not write JPEG
  although the figure can. The dashed orange dish circle and the red selection are on-screen
  aids, in no saved file and in no key; the tooltips say so.
* Found by the verification pass and fixed: Batch "Legend key..." gave two photos with the same
  stem (`x.tif`, `x.png`) one file name, so one plate's key and text were overwritten (the keys
  now carry the run's own names, `out_x_tif_legend_*` and `out_x_png_legend_*`, and the status
  line counts the files really written); the `-debug` overlay's key listed the red "rejected:
  small irregular outline" class although grey was painted over every red outline (red is now
  drawn last; a class with no visible pixel is not listed); `make_figure.py`'s legend text said
  "filled violin" for an entry its key draws as a rectangle (now "filled rectangles").
* Found by verification, R and Python: a key with sample and plate sections that needs two
  columns put the "plate" heading and the first plate at the foot of the first column and the
  other plates in a second column under no heading. Each section now stays under its heading
  (a section longer than a column goes on in the next one, one row down); entries, order and
  look are unchanged, and a one-column key is as before.
* Three more pictures without a key have one by default (not the last: the PlaqSeg overlay of
  the two-environment Precise run, `plaqseg_overlay_<name>.jpg`, still has none, as the
  review of 27 December found): a save from the `plaque_gui.py`
  click editor (and `--selftest`) writes `out_<name>_legend_key.*` and the legend text, with
  `--key-on-figure` to place it; the Precise engine's `precise_overlay_<name>.jpg` gets
  `precise_overlay_<name>_legend_key.jpg` (+ `.png`) and its legend text, listing only the
  circles on that picture; `make_figure.py` writes its key and text always (`--legend-key` is
  accepted and no longer needed). Pictures, CSVs and JSON are byte-identical to before (54
  files compared).
* Found by the documentation verifier: `measure_samples.py` (its normal, sensitive and
  dish-check pictures) and `plot_sensitive_violin.py` had no key. Each picture now gets
  `<picture>_legend_key.<its format>` (+ `.png`) and `<picture>_legend_text.txt`, and
  `--key-on-figure` places the same key on it. With the switch off their CSVs and pictures
  have the same checksums as before.

### Wrong answers that are now caught or explained

* A 16-bit TIFF that carries an orientation tag was read as an all-white image (0 plaques, "no
  dish found"); it is read correctly now.
* New plate warnings, shown in the app's flag line, Batch notes and on the command line: the
  image is nearly black / white / flat (for example 12-bit data in a 16-bit file), the dish is
  outside the pixel size the detector was tuned for (under 600 or over 2500 px across). The
  app and Batch (not the size command line, which does not read a scale from the file) also
  say when the mm scale was taken from the image file (which value, and a warning when it
  implies an implausible photo or X and Y differ).
* `--check-small` (size command line) says when the Small pass finds at least twice as many
  plaques as Standard and 10 or more extra.
* **A plate with zero plaques crashed `summarize_plates.py`, `compile_excel.py` and
  `make_figure.py`** on Batch output (a Batch of the 17 bundled plates was enough; present
  since November). Fixed; such a plate is a row with `N_PLAQUES = 0`.
* **`summarize_plates.py -r` kept one row when two run folders held a plate of the same name.**
  Both are kept now, named by their folder path (`runA/pl/Plate_1`), with a NOTE. A summary
  without such names is byte-identical to before. `--strict` (new) writes nothing and exits 3
  when a Batch run did not finish or names are shared.
* `make_figure.py` no longer "saves" a figure of 0 samples with exit 0 (exit 1, no file), and
  names the columns it needs when the CSV lacks one (exit 2) instead of a traceback.
* The size tool reads an image's declared size before decoding it: a warning from 100
  megapixels, a refusal above 1000 (a 111 KB file can declare gigabytes of pixels). The image
  library's own limit of about 179 megapixels for JPEG and HEIC is unchanged; above it the
  user now gets one plain line.
* A Batch that is stopped or fails no longer leaves combined tables that look finished.
* **Killing a command-line Batch left its four worker processes running and writing files**
  (new with this month's parallel Batch; found by verification). Workers now end with the
  parent; SIGTERM and Ctrl-C act as Cancel (no new plate, the run is marked unfinished, exit
  143 / 130, no traceback; a second signal stops at once).
* `python -m app.batch_measure --plate-mm` refuses nan, inf, zero and negative sizes (exit 2);
  it used to write wrong mm values with exit 0. In the Batch tab, Dish 0 still means "report
  pixels only".
* After a cancelled or failed re-run in the same results folder, the earlier run's per-plate
  files are set aside as `stale_...` at the start, so they cannot be taken for the new run's.
* macOS `._name` files on USB drives no longer fail a whole folder run; pictures that are not
  measured because of their name or format are listed.
* The Dish box accepts a decimal comma (`9,5` was read as 95), refuses over-long entries instead
  of dropping digits, and hints when the size is outside 30-200 mm.
* A TIFF tagged with a quarter turn (orientation 5 to 8) was read correctly but printed a raw
  OpenCV `[ERROR ...] imread_` line on the way; it is read without that line now (48
  synthetic TIFFs, every orientation: same pixels as before).

### Speed (identical results)

* **Batch measures up to four plates side by side** (folders of three or more images; not
  Precise, not the packaged app yet). `per_plate.csv` and `all_plaques.csv` are byte-identical
  to measuring one at a time on the 17 bundled plates in Current Standard, Current Auto and
  Published. Wall time on a busy 11-core machine: Standard 35-49 s -> 15-24 s, Auto
  81-134 s -> 33-51 s. It uses more memory while running than one plate at a time (on these
  plates in Standard: 1.1 GB in all against 0.3 GB, measured on 27 December before Measure
  and Batch stopped keeping a mask per plaque, see below; the 1.2-2.0 GB against 0.5-0.9 GB
  printed here before was not reproduced by the speed review). `--workers 1` (or `workers=1`) measures one at a time. A script
  that calls `batch_measure()` needs the usual `if __name__ == "__main__":` guard.
* **Small and Auto detection** no longer spend their time in pandas row functions: the contour
  filter runs the same expressions in a plain loop (17 plates, CPU seconds: command-line
  `-small` 64.8 -> 56.2, app Auto 111.4 -> 100.2; default and Published unchanged within
  noise). 246 outputs compared byte for byte, plus the frozen baseline.
* **Plaque brightness in the app** is computed on each plaque's bounding box instead of a
  full-image mask (727 plaques: 1.39 s -> 0.01 s of processor time in the fixing lane's
  measurement, the sum of the values identical to the last digit; the speed review's earlier
  prototype measured 3.03 s -> 0.09 s).
* **Analyze** runs the statistics, and "Export everything (ZIP)" the statistics, figures and
  files, off the UI thread; the ZIP draws the figure once and reuses the statistics on screen
  (shipped example, CPU: 9.3 s -> 6.4 s, one measurement each).
* **Save results / Export all** write in the background under a wait cursor.
* **Statistics web app:** a title, toggle or size change redraws without recomputing the
  statistics (12 samples x 8 plates x 200 plaques, CPU: 7.3 s -> 1.5 s); the result is reused
  only when the data and every statistical choice are the same. Tukey and Games-Howell are
  computed once per analysis instead of twice, and the figure is not rendered an extra time to
  learn its saved size. 322 output files compared with the version before: identical apart
  from timestamps.

### Desktop app

* **Batch:** progress by plate, a Cancel button (no new plate is started; plates being measured
  finish; the combined tables are not written), and when the results folder cannot be written
  the app says so before measuring and offers another folder (Batch and Compare). Results of an
  earlier run are cleared by a new run and marked as old when the folder or settings change.
* **Measure:** after a Standard detection a background Small pass adds one information line when
  it finds at least twice as many plaques and 10 or more extra (on large haloed plaques the Small
  pass also outlines dark centres, so more is not always better). It changes no number. It runs
  in a process of its own and is stopped when you start other work (the first version held up
  the next image or Batch for 10-50 s; found by verification, measured delay now 0.02 s);
  `PLAQUE_NO_SMALL_CHECK` set to any non-empty value switches it off; the packaged app does
  not make this check. What it found has its own line. A dark, bright or flat photo is
  named as the cause on Measure, Batch and Compare instead of the "choose Small or Auto" hint.
  The toolbar takes two rows instead of three at the default window size (plate image
  21 % -> 29 % of the window); labels, scale bar and Select / Deselect all moved under More.
  (Measured with the macOS fonts. With the wider fonts of the Linux test machines a small
  window, 1024 x 700, needs a third row; nothing is cut off.)
* **Remembered between launches:** window size, last folder, dish size, engine, plaque size and
  the key switches. Because a remembered dish size or plaque size changes every mm value, the
  window names the remembered measuring settings at launch; View > Reset to defaults clears them.
* **Analyze:** "Figure size" presets for a single column (85 mm) and a double column (174 mm),
  from the engine's one preset table, used by the desktop app, the web app and the command
  line. **A preset figure is never saved wider than its column**: when long names would push
  it past the column it is drawn again narrower, and very long names wrap or stand upright
  (found on CI: under matplotlib 3.11 text is about 2 % longer and a 12-sample figure came out
  174.6 mm wide; a 128-character name gave 253 mm before, 172 mm now). Figures that already
  fitted are byte-identical. Shipped example: 84.0 x 81.5 mm with 6.0 pt as the smallest
  text; 172.0 x 113.5 mm with 6.75 pt. Both apps say when a single column is too narrow (12
  or more samples). A "Statistical unit" control (Auto / Per plate / Per plaque), as the web
  apps have; Auto is the default and changes nothing. The sentence on screen reads exactly
  as in the exported report ("Diameter in T4 was 2.00 ± 0.05 mm"). The width box steps by
  0.2 in.
* Help starts with "Start here". The editor's menu is called "More" everywhere.
* **Editor:** the toolbar takes two rows in a 1024 x 700 window too; "Detect area" runs in the
  background (the tool is disabled meanwhile; Undo as before); a failed save or an unreadable
  Fiji table gives one sentence with the technical text behind "Show Details", and three saves
  that failed silently (cropped plate, ground-truth labels, paired Fiji CSV) now report it; on a
  pale lawn (brighter than grey 104) outlines on screen get a thin dark edge. Saved figures are
  unchanged: 316 saved files on the 17 bundled plates compared with the version before.
* Closing or quitting with unsaved Measure edits asks Save / Discard / Cancel.
* Flagged rows are tinted, the diameter is the second column, plate warnings are one short line
  with the rest behind "more", and a damaged image gets one plain sentence (details on request).
* Analyze: an empty-state panel names the three CSV columns and offers "Open a CSV" / "Try the
  example"; the figure is in view after Analyze with the result and the spread caution above it
  (plot options moved below the figure); wait cursor during Analyze and ZIP export; the Report
  has headings; table columns are not cut off.
* Canvas: trackpad scrolling zooms smoothly and pinch zooms; each tool has its own cursor; Esc
  cancels the action in progress.
* **Memory: the editor of every photo opened in a session was kept until the app closed**
  (about 37 MB each; 1.4 GB of resident memory after 36 photos). The previous photo's editor
  is now destroyed when the next one opens (36 photos: 231 MB in use instead of 660 MB; the
  speed review measured 237 MB at the first photo and 205 MB at the last, with the number of
  widgets constant. The "0.6 GB resident" printed here before did not reproduce: resident
  memory also counts pages the system has not taken back yet); a result that arrives late for a replaced photo is dropped. Batch, Compare and
  the Fiji dialogs were checked and keep nothing per run. A table's right-click menu is
  released after use.
* **Two buttons did nothing when clicked** (since November; found by verification): "Save
  paired CSV..." on Fiji agreement and "Save results (CSV)..." on Validate. Both save again.
* "Save results" and "Export all" that fail say what happened in one sentence (with "Show
  Details...") and offer another folder; a photo folder that cannot be written is asked about
  before anything is written, as in Batch. Measure, Batch and Compare each show their own
  remembered settings on the tab (dismissible) instead of one status-bar line. Compare clears
  the results of an earlier run when a new one starts and marks them when an input changes.
  Help has "What changed for my results" (UPGRADING).
* A rare crash inside Qt's event delivery is explained and closed off. Three test runs crashed
  this way on 2026-12-24. Cause: Python's cyclic garbage collector runs on whichever thread
  allocates, and on a measuring thread it could destroy Qt objects (a dropped table model, an
  old figure canvas) while a signal to them was being delivered. The app now collects on the
  GUI thread only (`app/main_gc.py`; reproduction: 16 of 16 crashes before, 0 of 12 after).
  The unmodified app was never seen to crash this way; with a Batch running, redrawing the
  Analyze or agreement figure did hand old canvases to a worker thread (0 after the change).
  A weakness of the first version of that collector, found on CI with Python 3.12: it followed
  Python's young-object counter only, and that counter drops when older objects are freed, so
  after a large release garbage could stay uncollected while the app was idle (memory only; no
  crash, no wrong result). The collector now also sweeps the youngest generation every ten
  seconds.
* The training store migrates older catalogs instead of writing rows under the wrong header, and
  reports a store that cannot be written.

### Statistics, web apps, R

* Power is always computed with the integral (verified against two independent routes and R),
  no longer through SciPy's noncentral t; values moved by at most 8e-12.
* Legend text of the statistics figures: a violin's entry now reads "filled rectangles", the
  mark its key draws (it said "filled violin"; Python and R). Only the `_legend_text.txt`
  files change.
* The statistics tools remove the formula mark (the leading apostrophe) when they read a
  table, so a study saved by the desktop app shows the same sample names in the web app and
  on the command line.
* A figure no longer depends on what else the program did: `figure.dpi`, text hinting or
  `savefig.pad_inches` set elsewhere in the process changed the saved size.
* The statistics web app no longer uses pyplot (no figure state shared between sessions).
* A perfectly reversed data set no longer crashes the ICC interval.
* Agreement, degenerate data (reversed, constant offset, every pair mean equal): one tolerance
  relative to the data decides "this is zero" instead of exact `== 0` tests, so near-degenerate
  data read like degenerate data. A zero-width ICC interval is reported as "no interval could
  be estimated" with the reason (the stats CSV has empty `icc_lo` / `icc_hi` there instead of
  two equal numbers), and a proportional-bias slope is not reported when every pair mean is
  the same. Ordinary data: every statistic and output file identical (12 data sets compared).
* Agreement input: cells reading NA, N/A, NaN, null or - are missing values (the pair is
  dropped and counted) instead of making the column "not numeric"; a header-only file says it
  has no data rows.
* Agreement web app: the result sentence and the downloads are above the figure; `/guide/`
  serves only the guide (it served the app's whole folder); the guide's example picture is
  redrawn from the 100-plaque validation set.
* Web apps: text boxes redraw after you stop typing; result line and downloads above the figure;
  the agreement app accepts two pasted columns; uploads are limited to 20 MB.
* R: plate means no longer hide each other, the legend text explains brackets and stars, the
  sidebar scrolls on its own, no server path is shown.
* "Figure size" presets (85 mm single column, 174 mm double column, Custom) in the Python web
  app and R, with text of at least 6 pt and a legend key in the same font; a preset records
  `size_scale` in `run_config_<metric>.json` (Python; the R app writes no run record). The
  width control now goes down to 3 in.
* The pip-installed statistics app serves its Interactive guide (only that file).

### Security and packaging

* Version files are read as text, never executed. GitHub Actions run with read-only permission
  and are pinned to commit SHAs. Four committed records no longer carry a local path.
  Precise does not go online or install packages by itself. The photo web app deletes photo
  copies after measuring.
* **Batch no longer writes, renames or deletes through symbolic links inside its results
  folder** (found by verification: a link planted there made Batch overwrite the file it
  pointed to). Such a link is refused before anything is written, temporary files have
  unpredictable names, and the tab offers another folder. A results folder that is itself a
  link still works. Not covered: hard links, a link planted while a run is in progress, and
  the Fiji bundle export.
* File names that a spreadsheet would run as a formula (`=...`, `+...`, `-...`, `@...`) are
  written as text (leading apostrophe) in `per_plate.csv` and `all_plaques.csv`; folder and
  file names on disk keep the real name. A photo named like one of Batch's own files
  (`per_plate.csv.tif`) no longer breaks the run: it gets its own folder name and a note.
* The size tool refuses to write when a file it would write in the output folder is a symbolic
  link (it wrote through the link before, changing the file it points to). The output folder
  itself may be a link: it is the folder you chose. Not covered: `-debug` step pictures and
  the `--upstream-exact` temporary file.
* The Analyze tab shows file, column and sample names as plain text everywhere (a file named
  like HTML was rendered as HTML in two messages). The label store's guard against network
  paths also catches mixed slashes (`\/server/share`). **Not verified on Windows.**
* An Excel workbook that would unpack to more than 200 MB is refused before it is parsed
  (statistics and agreement tools, web and command line): an .xlsx is a zip, and a few KB
  can declare gigabytes.
* Windows launchers quote dropped file names. **Not verified on Windows.**
* Source installs include SciPy (Analyze and Fiji agreement need it).
* **Still open from the security review and its verification** (none is known to be exploited;
  each needs a file or folder an attacker has already placed on this computer, or is a
  packaging hygiene point):
  - the macOS release build installs the latest PyInstaller / PySide6 / torch / ultralytics
    instead of pinned versions, and the web app's Dockerfile clones `main`; the declared
    floors (Pillow >= 9, OpenCV >= 4.6, torch >= 2.0) admit versions with known
    vulnerabilities (from the reviewer's memory; to be checked with `pip-audit`);
  - `run_metadata.json` and `run_config_*.json` record full local paths (your user name
    travels with a shared results folder);
  - the Windows web-app launchers `taskkill /F` whatever listens on port 8000 / 8010, not only
    an old instance of the app;
  - the detector's model file is checked against its pinned SHA-256 and then opened again by
    path (a swap in between is not detected);
  - symbolic links: the Fiji bundle export, the size tool's `-debug` pictures and
    `--upstream-exact` temporary file, the turbidity tool's tables, figures and overlays
    (the Compare tab's files other than `run_metadata.json` and the keys), the ViralPlaque
    tables, `agreement.py --make-example`, and any file whose place is chosen in a save
    dialog still write through a link; hard links and a link planted while a run is in
    progress are not detected anywhere;
  - full local paths are also written to the turbidity tool's and Compare's `errors.csv`,
    Batch's `per_plate.csv` row for a photo that failed, the Precise summary files and the
    error cell of `measure_samples.py`'s `SUMMARY.csv`;
  - the web apps refuse an upload above their limit (30 MB for photos, 20 MB for tables)
    only after the whole file has been stored, so the limit does not protect the disk (put
    a limit in the proxy in front of a shared server); the statistics and agreement apps
    answer requests that name another host or origin;
  - the turbidity tool has no megapixel check: a picture whose header declares 1600
    megapixels ends in an OpenCV error instead of the refusal sentence;
  - the training store keeps an exact copy of each photo, location and owner tags included;
  - Windows, by reading only: `find_python.bat` calls `conda run` without `call`, and a `&`
    in a dropped file name is not quoted (`docs/WINDOWS_CHECKLIST.md`);
  - the agreement tools' readers do not take the formula apostrophe off a name;
  - `ULTRALYTICS_SAFE_LOAD` handling for third-party weights is left as it was (owner's call).

### Documentation

* The automatic-statistics rule is described as the engine applies it (parametric below 8 plates
  per group, otherwise by Shapiro-Wilk at 0.05 / m; unequal variances choose Welch, never a rank
  test). Plaque size, QC flags, the convex-hull definition of `DIAMETER_MM`, the two meanings of
  `TRANSMITTANCE`, the exposure dependence of `OD`, and what the Toolkit-vs-Fiji file does and
  does not record are documented. New: `docs/START_HERE.md`, `docs/COUNT_GROUND_TRUTH.md`.
* New `docs/UPGRADING.md`: what changed for existing results, by question. The guides name the
  app's menus, colours and line types as they are now ("More", dash-dot watershed outlines,
  triangles outside the limits of agreement), document Batch cancel / progress / `--workers`,
  remembered settings, `--check-small`, exit codes, formula-safe names and using your own
  Precise weights; nine screenshots were regenerated from the app (`docs/make_screenshots.py`).
  The Toolkit-on-Fiji slope is quoted as 0.985 (it was rounded to 0.98).
* After the documentation verifier's pass: the user guide has one section, "Legend key and
  legend text", that says for every tool where the key and the text are, what "Place key on
  figure" does and what its default is; control and file names corrected in both `GUIDE.html`
  files and the statistics READMEs (`report_<metric>.md`, `run_config_<metric>.json`, "Place
  key on figure"); the Fiji agreement screenshot was regenerated; `docs/UPGRADING.md` carries
  the dash-dot outlines, the new Batch files and the new script files; the photo web app's
  texts call Precise in-house and not validated, as the README does.

### After the whole-tool review of 27 December 2026 (fixes from its first four areas; see the top of this entry)

**Statistics: files and commands that were read wrongly without a message**

* **Thousands separators.** What a comma or a point means is decided once per column, in the
  Python engine and the R app alike, and never guessed:
  commas are thousands separators only where the column itself proves it (`1,234,567`,
  `1,210.5`, or a `950.5` in the same column); they are decimal commas where the column
  proves that (`1,5`, `12,25`, `0,532`) or another number column of the same file does (the
  note names that column); a column that could mean either, such as `1,210` beside `950`, is
  refused before any file is written, with the cells named and both readings shown. A whole
  number without a mark proves nothing. The same holds for points in semicolon files
  (`1.210` beside `950,5` is 1210). No file that was read correctly before is read
  differently now; some are refused instead (next section).
* **`--replicate` and `--metric` must name a column** (see "Numbers that change"). A column
  called `plate` or `replicate` that was not used is named in the console and the report. A
  long-format file (one column that names the measurement, one column of numbers) is refused
  instead of being pooled across measurements, in the engine, the web app, the R app and the
  desktop Analyze tab, whatever the number column is called (`value`, `number`, `result`);
  rows without a metric name are refused instead of being counted in. **Still pooled, found
  by the last verifier:** a long file whose number column is itself named after a
  measurement (`diameter_mm`, `area`, `count`, `titer`), a metric column with an unusual
  name whose entries are not the toolkit's own measurement names (`type` = diameter / area),
  and the Light build's Add CSV(s) / Import (it has no statistics engine). **Refused though
  nothing is wrong with them:** a file with a label column called `measurement`,
  `parameter`, `variable`, `measure`, `quantity` or `metrics` beside a number column whose
  name the rule does not know, and the toolkit's own grey-value and transmittance columns
  (`MEAN_GRAY`, `TRANSMITTANCE`) beside a label column that holds a measurement word
  (`class` = turbidity / clear); the message's advice to rename the number column is wrong
  for that last case. Renaming the label column, or its values, frees the file.
* **`--config run_config_<metric>.json` repeats the run it came from.** It used to reset the
  log axis, points, frame and other switches, and failed on long-format files. The output
  folder still comes from `--out` or the default, never from the config file (one line says
  so); keys the program does not know are named.
* **A file that is not UTF-8** is read as Windows-1252, with a note. It used to be read with
  replacement characters, so two sample names that differed only in an accented letter became
  one sample.
* **An infinite value** (`inf`, `1e999`) is dropped and counted like any other cell that is
  not a number; it used to stop the run after four of its files were written.
* **Samples without any spread** (every value the same) get a plain warning in the console,
  the report and the sentence; the test result itself is as before.
* **Grouped mode** names every group or subgroup it leaves out, with the reason (no control,
  too few plates).
* **Two measurements whose names differ only in punctuation** (`sig+`, `sig-`) no longer write
  to the same files: the second gets `_2`.
* **`--make-example`** keeps a `TEMPLATE.csv` or example file that you have changed.
* With a logarithmic axis the report and the legend text say that means and tests are on the
  untransformed values. Means and medians below 0.1 are written with two significant digits
  (the sentence read "0.00 ± 0.00"). A p-value just under a threshold is no longer printed as
  the threshold ("0.050000" with a star is now "0.0499999"). The R app follows the engine in
  all four.
* Tukey's test evaluates each pair once (p-values identical bit for bit; about half the time
  with many samples), and a redraw with another title, colour or size reuses the violin
  shapes (same picture).

**Writers that followed a symbolic link**

* The statistics command line, `summarize_plates.py`, the agreement tool, the click editor
  (`plaque_gui.py`) and Measure's "Save results" / "Export all" refuse to write through a
  symbolic link planted in the output folder: they stop before anything is written and name
  the link. The training store writes its catalog through a temporary folder with a random
  name. (The size command line and Batch already refused.)
* A name that a spreadsheet would run as a formula also gets its leading apostrophe in
  Validate's per-plate table and in the ViralPlaque tables.
* "Compare vs Fiji" and the editor's message line show file names as plain text.
* The statistics app's example data, when it has to be made, goes into a private folder that
  is removed at exit (it was a fixed, shared folder in the temporary directory).
* The desktop app, Batch, Validate and the click editor refuse a picture that declares more
  than 1000 megapixels before decoding it, with its size and the limit (only the size command
  line did).
* The photo web app says "Working… please wait." while it measures, and a second click does
  not start a second measurement.

**Statistics in the desktop Analyze tab, and what the last checks added**

* **The Analyze tab read numbers by its own, older rules.** Load study, Add CSV(s) and Import
  now read thousands separators, decimal commas and Windows-1252 text as the statistics
  engine does: `1,210` was read as 1.21 without a message; it is 1210 where the file proves
  it, and a column that could mean either is refused with the engine's sentence. The tab was
  compared with the command line on 468 loads of the engine's 117 test tables: no value
  differs (eight negative values are refused by the tab only). **The Light build (no SciPy, so no engine) still reads by the old rules.**
* A long file with two diameter or two area measurements (mean and maximum) was loaded with
  both as one, every plaque counted twice (48 diameters from 24 plaques); it is refused by
  name. A long file of areas only is no longer offered as diameters.
* The `run_config_<metric>.json` inside "Export everything (ZIP)" named the ZIP as its output
  folder, so repeating the run failed; it repeats now (27 bundles replayed: result CSVs byte
  for byte).
* Samples without spread are shown once, as a warning, in the Analyze tab and the statistics
  web app; the web app names a plate column that is not used and how to use it.
* Loading 200 000 plaques in the Analyze tab takes about 2.9 s of processor time, against
  0.9 s before these checks, on the window's thread (the speed work had brought it down
  from 5-9 s).
* `measure_samples.py` also refuses to write `SUMMARY.csv` and the dish-check pictures
  through a symbolic link (exit code 1).
* Batch's memory estimate was re-measured up to 100 megapixels and keeps 13 % in hand there
  (2 % before).
* The macOS build's own window test now fails a full build that lacks SciPy.

**Memory, and waits in the window**

* **Memory no longer grows with the number of plaques.** The size tool, Measure and Batch kept
  one mask the size of the whole photo for every plaque. One plate with 300 plaques (peak
  memory of the process, measured on synthetic photos): size tool at 8 megapixels 2.6 GB ->
  0.2 GB, at 24 megapixels 6.7 GB -> 0.4 GB; Measure and Batch at 8 megapixels 2.5 GB ->
  0.2-0.3 GB, at 24 megapixels about 6 GB -> 0.3-0.7 GB (a bright photo needs the upper
  figure). Every measured value is the same: the outputs of the size tool, Batch, Measure,
  Analyze and Compare were compared file by file by the fixers and again by the verifiers,
  and the frozen v1.1.0 baseline matches. `plaque_turbidity.py` (the Compare tab's engine)
  still keeps a mask per plaque.
* **Batch chooses how many plates to measure side by side from the photos' size and the
  computer's memory** (at most four, as before): for four or more photos, 8 GB of memory
  gives four at a time up to 24 megapixels, two at 60 and one at 150. An explicit
  `--workers` / `workers=` is used as given. Before, four plates side by side needed
  10.5 GB for 8-megapixel photos with 300 plaques each and 7.6-9.3 GB for 24-megapixel
  photos with 111 plaques; now 0.8-0.9 GB and, with 300 plaques, 1.3-1.8 GB.
* **The first Analyze and the first Fiji-agreement result no longer freeze the window** while
  SciPy loads (first Analyze: longest freeze 2.4 s -> under 0.2 s; first agreement result
  1.3 s -> 0.2 s). SciPy is loaded in the background once the window is shown; the app holds
  about 70 MB more from the start. A detection started in the first second after the window
  appears is 0.15-0.4 s slower while that load runs.
* A statistics table of 780 pairs is shown in about 0.05 s (1.4-2.1 s before). Drawing the
  figure for 40 samples still holds the window for about 0.7 s.
* Checking a photo's size no longer switches off the image library's protection against
  oversized pictures for a moment (another photo opened at that instant could slip past it).

**Other tools and files**

* `measure_samples.py` leaves a photo unmeasured when its result file is a symbolic link, gives
  the full reason on the console and in `SUMMARY.csv`, measures the other photos and ends
  with exit code 1 (it was 0, and the link's target was overwritten).
* Turning a plate in Measure, and Compare's `run_metadata.json` and saved legend keys, are no
  longer written through a symbolic link: the box names the link, and turning offers another
  folder.
* `--uitest` leaves the statistics check out where SciPy is not part of the build, as
  `--smoke` does; `PLAQUE_SMOKE_REQUIRE_STATS=1` makes a missing SciPy a failure in both.

**Packaging**

* **Packaged macOS and Light builds could not save a figure as SVG, PDF or EPS**, so "Export
  everything" failed and the Compare tab showed no figures or keys (also true of the v1.1.0
  build files; the published v1.1.0 installer itself was not opened). The build files now
  collect every matplotlib backend. Checked in macOS test builds without the Precise engine;
  **not verified on Windows.**
* **The macOS / Linux launchers and setup scripts were not marked executable** in the
  repository, so the documented first step was refused. They are now
  (`Plaque Toolkit.command`, `Plaque Toolkit.sh`, `setup.command`, `setup.sh`,
  `build_macos.sh`).
* `build_macos.sh` tests the window and the figure export before it accepts a build, and says
  which environment and packages it needs. Its advice never contains `conda create ... -y`
  for an environment that may exist.
* `environment.yml` and `requirements.txt` include `shiny`, which the statistics and agreement
  browser apps need. An existing `plaque` environment needs
  `conda env update -n plaque -f environment.yml` once.
* Windows: the statistics, agreement and labelling launchers look for a Python that has the
  packages they need (`plaque_stats/find_stats_python.bat`) and say what to install when there
  is none; `Run R App.bat` uses the newest installed R, or the one `PLAQUE_RSCRIPT` names;
  `build_app.ps1` is written for Windows PowerShell 5.1. **None of this has been run on
  Windows:** `docs/WINDOWS_CHECKLIST.md` lists what to run before a release.
* The `plaque-stats` package includes its licence text.

### Found by the second run of the review (27 December 2026), not fixed

Twelve areas were reviewed on the build of this entry (reports with every reproduction:
`_research/loop-2026-12/review4/reports/`, kept outside the repository's tracked files). They
found 182 faults: 3 serious, 34 important, 145 smaller. **None is fixed here**, except one
sentence of documentation, marked below. "Also in v1.1.0" means the released version has the
same fault; where nothing is said the fault is in a text or a figure that v1.1.0 did not have.
The three serious ones were reproduced by the supervisor as well.

**Validation evidence and accuracy** (report `metrology.md`)

* With a wide, plain, near-black margin all round the dish, the dish circle can sit about 100 px
  outside the rim, and every mm value is then 12-20 % too small. Shown on bundled plates with
  a border added: Plate_10 with a border of grey level 3, 40 to 150 px wide, gives a dish of
  1311 px instead of 1121 and a median diameter of 5.04 mm instead of 5.90; a pure black
  border, a border with a gradient, and the plate as shipped are measured correctly. A "dish
  looks elliptical" warning was printed in the supervisor's failing runs, but not in all of
  the reviewer's. No photograph with a wide margin is in the repository, so how often real
  photos are affected is not known: look at the dish circle on the overlay. (**serious**;
  also in v1.1.0, default and `--published`)
* The archived validation figures and reports predate the current tool: superseded ICC interval,
  no legend key, and the README says they match. (confirmed in part; also in v1.1.0)
* The documents give two accounts of how the Fiji scale was set, and the check they cite for an
  exact calibration shares the tool's own scale. (confirmed in part; also in v1.1.0)
* and 9 smaller ones (rough edges, inconsistencies, weak tests, polish).

**Desktop app: Measure, Validate, Compare** (report `desk-measure.md`)

* Detect area adds the plaque it finds twice: two rows and two outlines for one plaque, so the
  count is one too high and the saved CSV carries the duplicate. (**serious**; also in v1.1.0)
* Validate shows a size error equal to the whole plaque diameter (6.16 mm) when the label file
  carries no mm scale: null sizes are read as 0 mm. (also in v1.1.0)
* Measure's Save results and Export all silently replace the results of another photo with the
  same name and a different extension. (also in v1.1.0)
* and 8 smaller ones (rough edges, inconsistencies, weak tests, polish).

**Size tool and the command-line measuring scripts** (report `size.md`)

* add_scale.py scales from the small-plaque pass, so on 4 of 17 bundled plates the bar is 4-5 %
  too long and on one it is a pixel bar. (**serious**; also in v1.1.0)
* Files the toolkit's own helper scripts leave beside the photos are measured as extra plates by
  the next folder run. (also in v1.1.0)
* measure_samples.py lets two photos with the same name and different extensions in one sample
  folder overwrite each other's results. (also in v1.1.0)
* CHANGELOG says add_scale.py has a --no-small option (audit PT-53 marks it fixed), but the
  command refuses it, so the wrong scale has no opt-out.
* and 15 smaller ones (rough edges, inconsistencies, weak tests, polish).

**Turbidity, OD and titer (`plaque_turbidity.py`, the Compare tab)** (report `turbidity.md`)

* --group-by-prefix merges different phages when a file name holds both '_' and '-'
  (lambda_vir-1 and lambda_cI857-1 both become phage 'lambda'). (also in v1.1.0)
* Replicates kept in sub-folders become separate phages (rep1__T4), and with --group-by-prefix
  the phages are the folders, pooling T4 with T7. (not in v1.1.0)
* A PNG with an EXIF orientation tag gives a wrong TRANSMITTANCE silently under --multiscale and
  for 16-bit input (0.591 vs 0.905 for one picture); worse than item 8. (not in v1.1.0; known
  before, worse than listed)
* The QC summary says all plates passed while plaques are brighter than the blank (TURBIDITY
  clamped to 0) or the lawn OD is zero or negative (TURBIDITY blank). (also in v1.1.0)
* The desktop Compare tab ticks 'Group replicates by name prefix' by default, so the turbidity-1
  merge (lambda_vir-1 + lambda_cI857-1 = lambda) needs no flag there. (also in v1.1.0)
* and 11 smaller ones (rough edges, inconsistencies, weak tests, polish).

**Desktop app: Analyze, Batch, Fiji agreement** (report `desk-analysis.md`)

* Compare vs Fiji auto-align multiplies Fiji's diameters by the fitted scale, so a 5 %
  calibration difference is reported as about 0 mm, unsaid. (confirmed in part; also in v1.1.0)
* Auto-align fails on fuller plates (from about 40 plaques, always at 200+): 2 to 6 wrong pairs
  and a message telling the user to choose auto-align. (also in v1.1.0)
* On bundled large/Plate_6 auto-align gives 35 right and 2 wrong pairs for one Fiji row order,
  with no 'probably wrong' line and Save enabled. (also in v1.1.0)
* and 16 smaller ones (rough edges, inconsistencies, weak tests, polish).

**Web apps and the agreement tool** (report `web.md`)

* Agreement tool reads a thousands separator as a decimal comma: "1,210" beside 950 becomes
  1.21, verdict and numbers wrong, command line silent. (not in v1.1.0)
* Agreement reader: data rows with more fields than the header (decimal commas in a comma file
  or the paste box) shift the columns silently. (also in v1.1.0)
* Statistics reader (web upload and command line): rows longer than the header shift columns;
  plates become samples, p 4.7e-05 becomes 0.586, no warning. (also in v1.1.0)
* and 14 smaller ones (rough edges, inconsistencies, weak tests, polish).

**R app** (report `rapp.md`)

* R app keeps rows with a blank plate cell in the figure, n and summaries but not in the plate
  means, with no note (Python drops and counts them). (also in v1.1.0)
* Legend key download fails when the value column or metric name contains a slash (e.g. PFU/mL);
  figure downloads work.
* Mann-Whitney is run when one of two samples has a single plate: R prints p = 0.333 and a
  bracket beside 'No test can be run'; Python gives n/a. (not in v1.1.0)
* and 14 smaller ones (rough edges, inconsistencies, weak tests, polish).

**The same data through different tools** (report `consistency.md`)

* The statistics CLI, Python app and R app ignore QC_FLAG: one stacked Auto table gives group
  means 3.08/2.57 mm there and 3.48/2.82 mm in the Analyze tab. (not in v1.1.0)
* and 11 smaller ones (rough edges, inconsistencies, weak tests, polish).

**Figures and the legend-key rule** (report `figures.md`)

* plot_sensitive_violin.py --metric draws another metric under the label 'Plaque diameter (mm)'
  and overwrites <mode>_diameter_violin.png without a word. (also in v1.1.0)
* The PlaqSeg overlay (plaqseg_overlay_<name>.jpg, two-environment Precise route) is written
  with no legend key, no legend text and no switch.
* and 12 smaller ones (rough edges, inconsistencies, weak tests, polish).

**Precise engine, click editor, labelling** (report `ml.md`)

* Click editor: switching Sensitive on or off brings back every plaque the user removed, and
  Save writes them. (also in v1.1.0)
* Precise counts a large plaque twice on a plate of mostly small ones when the detectors'
  centres differ by more than the median small radius (stand-in detector). (confirmed in part;
  also in v1.1.0)
* plaqseg_overlay_<tag>.jpg from the two-environment Precise run has no legend key, though the
  changelog says the last pictures without one were fixed.
* The classifier gate's on-against-off result is measured on its own training plates with a
  threshold (0.7) tuned on them, not the shipped 0.5. (also in v1.1.0)
* The Precise overlay draws every plaque as a ring of one fixed radius while its key is titled
  Outlines. (also in v1.1.0)
* and 16 smaller ones (rough edges, inconsistencies, weak tests, polish).

**Documentation** (report `docs.md`)

* The paste-ready Methods paragraph said overlapping plaques were excluded from size
  statistics; the build keeps them unless the user removes them. **The two sentences are
  corrected in this build** (`docs/PAPER_METHODS.md`, `docs/MANUSCRIPT_METHODS_AND_AI.md`:
  choose "removed" or "kept"); the tool is unchanged. (also in v1.1.0)
* "Standard does not find plaques under about 2.5 mm" is false in millimetres: the gate is 30 px
  and a third of Standard detections on the bundled plates are smaller. (not in v1.1.0)
* The validation Methods sentences call the gold standard built by correcting the engine's own
  detection "blinded".
* and 11 smaller ones (rough edges, inconsistencies, weak tests, polish).

**The test suite (this area's findings were not checked by a second reviewer)** (report `tests.md`)

* No test protects the frozen size numbers: three changes to the mm formulas change the bundled
  plates' default and Published CSVs and every test passes. (not checked by a second reviewer)
* Nothing checks a turbidity value: OD, transmittance, normalised turbidity, the core option and
  the per-phage plate mean and SD can be changed and 162 tests pass. (not checked by a second
  reviewer)
* and 8 smaller ones (rough edges, inconsistencies, weak tests, polish).

### Known issues / owner decisions (from this loop's reviews)

* **Licence statements (owner's decision, nothing changed).** The bundled detector weights
  (`small.pt`, `nano.pt`) carry the detector library's AGPL-3.0 stamp while `LICENSING.md` says
  the toolkit ships no AGPL code; and the Light build's video library includes GPL-licensed
  x265. The packaging review's proposed sentences are in its report.
* **Windows.** Nine launchers were rewritten and none has been run on Windows
  (`docs/WINDOWS_CHECKLIST.md`).
* **Statistics, left as they are (owner's decisions):** in grouped mode the automatic choice is
  always Welch; the result tables have no statistic / degrees-of-freedom columns; the R app
  shows p = n/a where Python gives 0 for two samples without spread, and prints 1.000 where
  Python prints "> 0.999"; a label column of comma pairs (`1,2`) settles `d,ddd` as decimals.
* **Speed, left as it is:** Batch starts its process pool from three photos, though it only
  pays from about six; the web apps serve one visitor's computation at a time; drawing the
  figure for 40 samples holds the Analyze window about 0.7 s.
* **The turbidity lane** (branch `claude/l12-turbidity`, 20 items, not merged) changes exit
  codes (1 when a photo could not be measured, 2 for a bad `-p`), blanks `POLARITY_OK` on
  runs without a blank, adds 12 columns to `qc.csv` and two new tables, and prints SATURATED
  for all 17 bundled plates at its 0.1 % line (rim glare): that threshold, and the exit
  code, are the owner's to settle before it is merged.
* **Which edge is the dish?** The tool's circle sits on the outermost edge of the dish in the
  photo (an independent rim fit agrees within 0.9 %), while the Dish box's tooltip says to enter
  the agar base (often ~85 mm). What users should enter is being decided; nothing was changed.
* The bundled `Test_plates/small` plates are measured with `-p 55` in the frozen baseline; a
  review argues they are the same 90 mm dishes as `large`. Treat their mm values as fixture
  values, not physical sizes, until this is settled.
* Standard and Small outline the same plaque differently (see `docs/ENGINES.md`); do not mix
  them in one dataset.
* Count accuracy cannot be claimed from this repository (`docs/COUNT_GROUND_TRUTH.md`).
* "Place key on figure" starts off on Measure, Batch and the photo web app, and on in the
  Compare, Analyze, agreement and statistics figures.
* Saved desktop figures do not draw the dish circle (the photo web app's annotated image does,
  with a key entry). Whether they should is the owner's call; it would change every overlay.
  On screen the desktop's dish circle is still orange, close to the detect-area outline's
  orange; the web app's red is taken on the desktop by the selected outline.
* The dish size is remembered between launches (named at launch). Whether it should be is the
  owner's call.
* The packaged app measures Batch plates one at a time until a real build is tested with the
  process pool (`multiprocessing.freeze_support()` in `plaque_app.py`).
* A script that sets matplotlib's `rcParams` before calling the statistics engine no longer
  changes its figures (a `matplotlibrc` file still does). Whether scripts should be able to
  restyle the engine's figures that way is the owner's call.
* A very long x- or y-axis title is cut off at the figure edge instead of wrapped.
* With sample names of more than about a hundred characters (found by verification; none seen
  at 40): the footnote is printed over the violins, "n = plaques, N = plates" over the key in
  grouped figures, a single-column figure becomes 400-700 mm tall, and the standalone key of
  a preset figure is not wrapped to the column. Use short display names.
* A key the statistics figure places below the plot in several columns (the figure chooses
  that column count) still flows from column to column without keeping a section together.
* With coloured violins the R app draws plates as grey circles and squares where Python draws
  coloured circles; without a plate column R draws a box where Python draws a bar (R's own
  sentence says so).
* The Precise engine's own overlay has its key and legend text but no "place key on figure"
  switch (it would have to be passed through `precise/run_precise.py` and `pipeline.py`), and
  its key was checked with made-up detections only: no real Precise run was possible on the
  machine used (no torch).
* A name that is only a signed number (`-5`) is no longer written with the formula apostrophe
  (a spreadsheet reads it as a number, not a formula; this made every writer agree). If such
  names should still be marked, that is the owner's call.
* `README.md` calls Precise in-house and not validated; `docs/VALIDATION_RESULTS.md` says it is
  "validated here, on these plates". Which sentence stands is the owner's call.
* With fonts wider than macOS's (seen on the Linux test machines) the editor's toolbar needs
  a third row in a small window instead of folding the extra buttons into "More".
* The statistics engine draws every figure without pyplot (no global figure state), so it is
  safe in the Analyze tab's worker thread and in a web server with several sessions; outputs
  compared with the version before: identical. Two figures drawn at the same moment from two
  threads are not tested.

---

## Unreleased — click-through 2026-11 (branch `claude/clickthrough-2026-11`, on top of 1.3.0)

Six testers used the apps the way a user would (desktop Measure/Batch/Compare, desktop Analyze,
the Python web apps, the R Shiny app, the statistics engine, detection) and reported about 150
findings; fixers then worked through them one area at a time, each fix with a regression test
that fails on the old code. This entry grows as each area is merged. `plaque_size_tool.py`
default and `--published` CSVs and the turbidity `plaques_all.csv` / `per_phage.csv` stay
byte-identical to the frozen v1.1.0 baseline (`releases/v1.1.0/run_baseline.sh`).

### Numbers that change

* **Titer 95 % interval (`qc.csv`: `PFU_PER_ML_CI95_LO` / `_HI`; Compare tab).** These columns
  did not exist in 1.1.0; the unreleased audit build computed them as n ± 1.96·√n. They are now
  the exact (Garwood) Poisson limits, which are wider and asymmetric at low counts (a plate with
  0 plaques gets an upper limit instead of 0–0). `PFU_PER_ML` itself is unchanged.
* **R Shiny app, unequal spread.** With **Variances: auto** (the new default control) the app
  runs Welch ANOVA + Games-Howell when Levene's test rejects equal variances, as the Python
  engine does; before, it ran classic ANOVA + Tukey regardless. Choose **equal** to get the old
  test. Data read with decimal commas (`1,5`) are now read as 1.5, not 15.
* **R Shiny app, statistical unit.** A file with no plate column, or UPPER-CASE headers, used to
  be tested per plaque while the report said "per plate". The unit is now detected
  case-insensitively and the report names the unit that was actually tested.
  A sample with a single plate no longer switches the whole analysis to per-plaque statistics:
  the plate stays the unit, that sample's comparisons are n/a, and the omnibus test covers the
  samples that can be tested (as in the Python engine).
* **Statistics engine (`plaque_stats.py`), test choice with 8 or more plates per sample.** When
  the plate means look normal but Levene's test rejects equal variances, **auto** now runs Welch
  ANOVA + Games-Howell; before, it switched to Kruskal-Wallis. Below 8 plates per sample (the
  usual case) nothing changes, and the shipped example gives the same p-values and summary
  numbers as before (`tests/test_ct_r1_stats_engine.py::test_gate_*`). The R app follows the
  same rule.
* **Statistics engine, files that were read wrongly.** Sample names such as `None`, `NA`, `nan`,
  `007`, `1.0` or `phage #3` used to be dropped, renamed or cut at the `#`; they are now kept as
  typed, so analyses of such files gain the samples they were missing. `--unit replicate` on a
  file without a plate column used to test plaques while saying "plate"; it is now an error. A
  sample with a single plate no longer switches the whole analysis to per-plaque statistics:
  the plate stays the unit and that sample's comparisons are n/a.
* **Statistics engine, effect-size label.** For Kruskal-Wallis, `epsilon_squared` now holds
  H/(N−1); the value that used to be under that name is reported as `eta_squared_H`.
* **Desktop app, engines Current and Sensitive: plaque sizes and the mm scale.** (Published in
  the app and on the command line, the command-line default, and Precise are unchanged.)
  * The app used to run these two engines with the small-plaque threshold only, which outlines
    any plaque wider than about 50 px roughly 30 px too small, and outlines a plaque that has a
    dark centre and a paler halo at the dark centre. A new **Plaque size** choice (Standard /
    Small / Auto) replaces that. **Standard is the default**: the standard pass, the same as the
    command-line default and the path validated against manual tracing. Old app → Standard,
    plaques / median: `sample.tif` 42 / 2.81 mm → 16 / 5.97 mm; Plate_6 96 / 1.87 mm → 48 /
    3.79 mm; Plate_8 27 / 3.89 mm → 19 / 5.57 mm. **Standard does not find plaques under about
    2.5 mm**: a plate of small plaques can come out with few or no plaques (bundled Plate_11:
    38 → 0), and the app then says "No plaques found with Plaque size: Standard. If the plate
    has small plaques, choose Small or Auto and detect again." Choose **Small** for the old
    behaviour. The default lives in one place (`DEFAULT_PLAQUE_SIZE` in `app/engine_api.py`).
  * **Auto** (not the default) runs both thresholds and gives every plaque the standard (halo)
    edge where it can: the standard outline where the standard pass finds the plaque; touching
    halos divided between their plaques (`SOURCE` = `split`, flag `SPLIT`); plaques only the
    small pass finds added as they are. A haloed plaque whose halo could not be separated keeps
    its dark-centre outline and is flagged **`CORE?`**; a split piece that overlaps its
    neighbours too much to size within 5 % is flagged **`NO_SIZE`**. Both are **counted but
    left out of every size summary** (the Measure median and mean, Batch `median_diam_mm` /
    `mean_diam_mm` with a new `n_sized` column, and what the Analyze tab imports), and the app
    says "sizes from N of M plaques". Old app → Auto, plaques / plaques sized / median:
    `sample.tif` 42 / 42 / 2.81 mm → 41 / 21 / 5.93 mm; Plate_6 96 / 96 / 1.87 mm → 89 / 62 /
    3.16 mm; Plate_8 27 / 27 / 3.89 mm → 27 / 22 / 5.39 mm.
    **Known limits of Auto (measured in the second test round; treat Auto sizes as
    provisional and check them against Standard or manual tracing before publishing):**
    the ±5 % rule for split pieces was fitted on its own sweep (`validation/split_sweep/`) and
    fails outside it (neighbours at 90°, unequal neighbours: 6–16 % short); a 1 % change of
    exposure can move a plaque between the standard, split, small and `CORE?` classes (19
    changes of "is it sized" over 12 runs on 6 bundled plates); 30–50 % of the plaques on the
    bundled haloed plates are left out of the size summary (Plate_6 30 %, Plate_2 50 %,
    `sample.tif` 49 %; 0–21 % on the other 15 bundled plates; this sentence said "a quarter to a
    third" until the benchmark was finished on all six of its plates on 27 December 2026, and
    whether they are left out at random was not tested); the halo
    thresholds were set on the bundled plates only. The same benchmark run, for every mode: a
    ±1 % change of exposure moved a plate's median of the sized plaques by at most 6.0 % in Auto,
    8.3 % in Standard and 14.1 % in Small; over all 13 perturbations of the benchmark the shift
    was, for Auto, Standard and Small in that order, 1.1 %, 0.3 % and 2.0 % at the median and
    5.0 %, 6.0 % and 32.7 % at the 90th percentile.
    It also showed single plaques from the standard and small passes outlined 24 % and 60 % too
    small in the benchmark's split scenes, most of them flagged OK: these are not split pieces,
    and this has not been looked into yet. A simpler rule (size only standard-pass
    outlines) was scored on a frozen benchmark (`validation/detection_benchmark/`) and did not
    beat the current rule, so the rule is unchanged. Whether the halo or the dark centre is the
    right edge for a given phage is the experimenter's call.
  * **A limit of the standard pass itself, now warned about (all engines, command line
    included; no number changes):** on synthetic plates a haloed plaque about 140 px or wider is
    outlined at its dark centre, and the bundled plates enlarged 2× show the same drop in
    median. The app and the command line now warn "plaques wider than about 135 px (X mm at
    this image's scale) may be outlined at their dark centre; photograph at lower magnification
    or resize the image". The synthetic limit has not been measured against manual tracing.
  * The dish, and so the mm scale, now comes from the standard pass. On four bundled plates the
    old dish was a threshold halo 4–5 % too wide (Plate_8, 11, 14, 17), so every mm size on them
    grows by about that much; Plate_2, which had no dish, now gets one.
  * In Small mode a plaque that was outlined twice (core and halo) is counted once (Plate_6:
    96 → 89 plaques).
  * Detections whose centre lies outside the dish are dropped and counted in the flag line
    (none on the bundled plates).
  * `TURBIDITY_REL` is relative to the clearest plaque on the plate, so it moves when Auto adds
    plaques.
* **Fiji agreement, ICC 95 % interval.** The interval is now the exact McGraw & Wong F interval
  instead of a bootstrap, which was too narrow at small n (83–90 % coverage at 5–10 pairs). On the
  shipped validation file (n = 100): 0.963–0.982 → **0.949–0.986**. No interval is given below
  5 pairs. The ICC itself (0.974), r, CCC, the bias (−0.028 mm) and the 95 % limits of agreement
  (−0.146 to +0.089 mm) are unchanged.
* **Fiji agreement, interval of the limits of agreement.** Bland & Altman's 1999 standard error
  replaces the √(3/n) approximation: half-width 0.0206 → 0.0204 mm on the shipped file.
* **Fiji agreement, pasted columns.** A header such as `AREA_MM2`, a row-number column, `.62`,
  `1,234.5` or a non-numeric line used to shift or change the pairs without notice; they are now
  read correctly or refused with the line named.
* **Compare tab: plaque counts and titers.** Compare now has the same **Plaque size** choice as
  Measure and Batch and finds exactly the plaques they find for the same engine and plaque size
  (before, Compare always used the standard pass while the other tabs used the small one, so the
  same plates gave different counts on different tabs). With the shared default (Standard)
  Compare's counts and titers are what they were. With **Auto** or **Small** the counts on plates
  of small plaques rise, and titers with them: five bundled small-plaque plates at 10⁻⁶ / 100 µL,
  Standard → Auto: 33 → 46, 15 → 47, 0 → 38, 1 → 37, 16 → 41 plaques (0 → 3.8 × 10⁸ PFU/mL on
  the third). `CORE?` / `NO_SIZE` plaques count toward the titer but are left out of size and
  turbidity summaries ("Sizes and turbidity from N of M plaques"). The command-line
  `plaque_turbidity.py` is unchanged unless you pass the new `--multiscale`. All three tabs
  read one default (`DEFAULT_PLAQUE_SIZE` in `app/engine_api.py`).
* **Compare no longer searches sub-folders** (Batch never did); both tabs say how many
  sub-folders were not searched. The command-line tool still searches them.
* **Statistics, 8 or more plates per sample (Python engine and R app).** The normality check
  that decides between parametric and rank tests is now Bonferroni-corrected across samples.
  Before, normal equal-variance data were sent to Kruskal-Wallis in 15 % of runs with 3 samples
  and 27 % with 5; now 5–6 %. Samples whose smallest Shapiro p lies between 0.05/m and 0.05
  therefore get a parametric test. Below 8 plates nothing changes.
* **Rank tests.** Plate means are rounded to 12 significant digits before ranking, so means that
  are equal on paper count as ties (R and Python then agree); rank-test rows no longer show a
  parametric CI, Cohen's d or Hedges' g (the difference of medians is given instead).
* **Log axis with hidden values.** The drawn plate means, bar and whisker are computed from the
  values that are drawn; the statistics still use every value, and the caption says so.
* **Files.** A line starting with `#` is a comment only before the header row, so samples named
  `#1` are data everywhere (statistics engine, R app, Analyze tab). Text such as `NA` or `-` in a
  value cell is counted as "not a number".
* **Agreement wording.** The Koo & Li grade is given for the ICC's 95 % interval ("moderate to
  excellent"), not the point estimate; no verdict is printed below 5 pairs.
* **The app's "Small" is not the command line's `-small`.** The app takes the dish from the
  standard pass and counts a plaque outlined twice once; `-small` does neither. On the bundled
  plates (dishes 90 mm large / 55 mm small) the two agree on 11 of 18 plates; they differ on
  Plate_6 (app 89 plaques / 1.92 mm vs `-small` 96 / 1.87), Plate_8 (27 / 4.08 vs 27 / 3.89),
  Plate_12 (19 / 3.40 vs 20 / 3.24), Plate_14 (21 / 3.67 vs 21 / 3.52), Plate_17 (0.95 vs
  0.91 mm), Plate_11 (0.75 vs 0.72 mm), Plate_3 / Plate_4 (one plaque each) and Plate_2 (the app
  finds a dish, `-small` does not). The tooltip now says so; neither behaviour changed.
* **No millimetre scale, no millimetres.** When no dish is found, the app's per-plaque files
  leave the mm columns empty instead of writing 0.0, and the Analyze tab refuses such a plate
  ("this plate has no millimetre scale"). Before, a tightly cropped photo could enter the
  statistics as plaques of 0.0 mm. The command-line files are frozen and still write 0.0, so on a
  plate without a dish the app's Published CSV and `plaque_size_tool.py --published` differ in
  those cells only.
* **Agreement sentence.** The verb now follows the lower limit of the ICC's 95 % interval
  ("agreed closely / well / moderately", "did not agree reliably"), so it can no longer
  contradict the grade beside it; a significant proportional or systematic bias is named next to
  the verb; below 5 pairs only the bias, its SD and range are given; the percentage bias is left
  out when the mean of the two methods is near zero. Intervals are written "a to b". The
  numbers, including every number for the shipped validation file, are unchanged.
* **Zero or negative sizes** in a size column now raise a warning (they stay in the analysis;
  the omnibus CSV's `n_warnings` goes up by one). No test or p-value changes.
* **QC flags.** A round plaque that is only large is flagged `LARGE?`; `MERGED?` is for a shape
  far from round (low solidity or an elongated outline). `EDGE` is measured against the lawn
  edge (0.93 of the dish radius), so it now fires for plaques at the rim. New flags `NESTED`
  (an outline inside another) and `BRIGHT` (brighter than its surroundings: a bubble or glare,
  not a plaque). `TINY` now means an outline under 12 px across (too few pixels for a reliable
  size), not "found only by the small pass" (the `SOURCE` column says that). Batch
  `per_plate.csv` gains `n_split` and `n_core`. No measurement column changes.

### Desktop app: Compare and Batch tabs

* Compare no longer crashes the app on macOS (the worker threads get a 16 MB stack; the 512 KB
  default overflowed under matplotlib), and an engine error or a bad folder shows a message
  instead of closing or hanging the window. Inputs are checked before a run starts (folder
  contents, dilution ≥ 1, volume > 0, both titer boxes or none).
* Compare shows a per-plate table (count, PFU/mL with its 95 % interval, countable 30–300),
  removes its own stale figures before drawing new ones, and draws histograms on shared bins
  with plain-language axis labels. Figures and their **legend keys** are written as PNG, SVG and
  PDF, with **Legend key…**, **Place key on figure** and **Open output folder**.
* Batch numbers plaques top-to-bottom like the Measure tab, lists images in natural order
  (`plate2` before `plate10`), shows whole counts and blanks instead of `nan`, reports
  `file: reason` for every image it could not read, and adds `n_edge` / `n_overlap` /
  `n_merged` per plate.
* The turbidity QC overlay labels each plaque with its `PLATE_INDEX` from `plaques_all.csv`.

### Desktop app: Measure tab

* One export path: the CSV, the figure and the provenance record all use the engine flags of the
  result on screen and the editor's current calibration. Edited results say `(edited)`.
* One figure style for the canvas and the saved figure, a **Labels** choice (numbers, numbers +
  mm, none), a **legend key** with **Place key on figure**, and PDF/SVG saves.
* Leaving unsaved edits asks first; calibration can be undone; redo and Ctrl+Z work; a failed
  open keeps the previous image; Precise shows "(not installed)" when it is not.
* Pixel mode works without a mm scale; Add/Draw are guarded at the image edge; the image fits
  the view after a resize; small windows scroll instead of overlapping.
* The QC column has tooltips and a tint, and `LARGE?` (see above).

### Desktop app: Analyze tab

* **Export everything (ZIP)** contains exactly the samples, order, 2nd-factor tags, colours and
  statistics shown on screen. Sample names such as `None`, `NA`, `007` or `phage #3` no longer
  close the app or vanish from the ZIP (before, the ZIP could report a different test and
  p-value from the screen).
* The **Legend key…** button works when clicked.
* **Save study / Load study** reproduce the study exactly (names as typed, sample order, empty
  plates and samples); the tab asks before replacing or closing an unsaved study; its own Long
  export loads.
* **Imported plate files** need a diameter-in-mm column, or you choose the column (µm / px
  columns are never offered); semicolon files and decimal commas are read; JSON, binary files
  and diameters ≤ 0 are refused; an empty file becomes a zero-plaque plate only if you confirm.
* Plates are numbered plate1, plate2… within each sample (the file name is kept as the source);
  plates can be renamed, samples reordered, and adding the same measured plate twice asks first.
* New **Variances** (Auto / Equal / Unequal-Welch) and **Compare** (All pairs / vs one sample,
  Dunnett) options; Brackets offers **Letters**; Median offers only IQR, 95 % CI or none; log Y
  with values ≤ 0 explains itself and offers to hide them.
* Statistical warnings (for example a sample with one plate) appear next to the result; the
  Summary shows plate-level mean, SD and SEM; a sentence under the figure says what the bar,
  whisker, n and N are; the Report lists the test choice, power, plate-to-plate variation and
  any rows left out.
* The palette colours the plates; controls with no effect in the current mode are greyed;
  "Transparency" is now "Opacity".
* Figures save at the chosen size with one DPI for every format; a typed extension wins and
  names with dots keep them. Errors clear on the next action; a failed analysis removes the old
  results; the figure is no longer squeezed into a second scroll box.

### Detection in the desktop app (`plaque_gui.py`, Measure / Batch / Validate)

* **Plaque size: Auto / Standard / Small** on the Measure and Batch tabs (replaces Batch's "Small
  plaques" box). Changing it marks the result on screen as out of date. The table's `SOURCE`
  column says which pass found each plaque; `run_metadata.json` records the choice. On the
  command line the same code is opt-in: `--multiscale` gives exactly the app's Auto result
  (same plaques, `SOURCE` values and, with `--qc`, flags; ignored, with a note, under
  `--published`). The shared code is the new `plaque_scales.py`; the default command-line run
  never loads it.
* `pip install` now includes `plaque_qc` and `plaque_scales` (without them `--qc` and
  `--multiscale` failed outside a checkout); `tests/test_packaging_modules.py` checks that every
  module the command-line tools import is packaged.
* **Dish warnings.** The app and the command line say when the dish looks wrong (far smaller than
  the image, far off-centre, or more than 2 % cut off by the frame) instead of silently reporting
  millimetres from it. Warnings go to the flag line / stdout and `run_metadata.json`, never
  into a CSV.
* **Precise** reports `n_outside_roi` and `max_det`; its two-environment runner honours
  `PLAQSEG_WEIGHTS` and `PLAQSEG_IMGSZ`. Which plaques Precise keeps, and its mm scale, are
  unchanged.
* The app's Published path is pinned by a fixture recorded before these changes
  (`tests/fixtures/ct_r1_published_app_pin.json`: three bundled plates and `sample.tif`).

### Fiji agreement, Validate and Help (desktop tabs, `agreement.py` CLI)

* **Pasted columns** are read line by line (headers, row numbers, decimal commas, one-line
  lists); unequal lists are refused with both counts; a preview shows the pairs as read.
* **One sentence everywhere.** The desktop tab, the CLI and the web app build the paste-ready
  sentence from the same code, including the proportional-bias statement and the interval of
  the limits. Below 20 pairs the report adds a 95 % prediction interval for one new difference;
  the limits of agreement themselves stay bias ± 1.96 SD at every sample size.
* **Legend key** for the agreement figure (Legend key…, text starter, Place key on figure; key
  files beside each CLI figure), one colour for points within the limits, and the figure no
  longer changes after other plots have been drawn.
* A note explains an ICC interval that is wide because the two methods differ by a systematic
  offset. Identical or constant columns and fewer than 3 pairs are refused in plain words.
* **Compare vs Fiji** aligns pixel-unit Fiji results (scale searched from 0.005× to 200×), reads
  tab and semicolon tables and XM/YM headers, and will not save a match of fewer than half the
  plaques.
* **Validate** scores only plaque label files, lists unusable ones as failed with the reason,
  disables Precise when it is not installed, and gains **Save results (CSV)…** and a paste-ready
  sentence.
* Result tables show 4 significant digits (p as `< 0.001`); copy and sort use the full values.
* **About** lists all seven tabs; Help documents' table-of-contents and cross-document links work.
* Agreement CLI: an unknown `--tool` / `--manual` column is a one-line message listing the
  numeric columns.

### Second test round (same branch): what it changed

Six fresh testers re-ran every round-1 finding on the fixed build (about 100 of 148 confirmed
fixed, the rest partly) and reported 81 new ones; the entries below are the fixes for those.

* **The size rule reaches every file and tool.** The app's per-plate CSVs
  (`data-green-*.csv` from "Save results" and Batch) now end with `QC_FLAG` / `QC_REASON` for
  every engine; `--multiscale` always writes them; `summarize_plates.py`, `compile_excel.py`
  and `make_figure.py` take sizes only from plaques whose size is used and say "sizes from N of M
  plaques" (`N_SIZED` column). Flags are recognised however a spreadsheet re-saved them (case,
  spaces, header spelling). Before this, the same plate gave 62 plaques at 3.63 mm or 89 at
  3.13 mm depending on which saved file was imported into Analyze.
* **Plaques whose size is not used are visible.** On the canvas, the saved figure and the key
  they are drawn dotted and labelled "7 (core)" / "23 (split)"; the flag line counts the current
  plaques by `SOURCE` ("15 auto (standard pass), 12 split, 14 small (10 of them outlined at the
  dark centre only)") and follows edits; `per_plate.csv` has `n_sized`, `n_core`, `n_no_size`,
  which add up to `n_plaques`; drawing round a dark-centre plaque replaces it instead of adding
  a second one.
* **Plate warnings** on Measure, Batch and Compare and in `run_metadata.json`: no dish found
  (sizes then stay blank instead of 0.0 mm); fewer than half of the plaques sized; a quarter or
  more of the plaques under 16 px across (single sizes are uncertain at that size: about ±30 %
  against manual tracing in `validation/tiny_plaques.csv`); the large-plaque limit above.
* **Legend keys for Batch and turbidity overlays** (key image and text beside every overlay,
  "Place key on figure" honoured); overlay labels scale with the image.
* **Measure editing.** A Dish-size change is its own undo step; undo after Save marks the plate
  unsaved; only Select / pan grabs the scale bar; the parameter rows fold on short windows.
* **Analyze tab.** A sample named `#3 phage` survives Save / Load; Load study refuses text, zero
  and negative sizes; a table holding several images becomes one plate per image; each plate
  remembers how many plaques were left out and why (tree, Report, ZIP, study file); the Report
  follows Center / Error-bar changes without re-running; the ZIP report uses the tab's control
  names; the Compare reference follows a rename; choices that cannot be combined with Dunnett are
  greyed, and a refused combination keeps the last valid result; the size a figure is really
  saved at is reported; controls wrap in narrow windows.
* **Statistics engine.** Every report branch now says what actually ran (Dunnett after a
  rejected normality check; no "Welch is safer" after a fallback from Welch); every p is written
  "p < 0.001", never "p = < 0.001"; options that do nothing in grouped mode say so; the grouped
  table's interval is labelled "unadjusted"; Kruskal-Wallis and Dunn p are labelled asymptotic
  and Mann-Whitney exact where it is; the plate-bootstrap interval of the median is called
  approximate below 10 plates (it covers 73–90 % there); TOST and the power sentence state that
  they are per comparison. New: `--detect DIFF` (plates needed to detect a difference you name)
  and a sensitivity line comparing equal and unequal variances. Long sample names no longer
  squeeze the plot (labels wrap, or are shortened when the key names every sample); the engine
  no longer changes matplotlib settings for the rest of the program.
* **Python web apps.** Agreement app: the two method columns are guessed as a pair of the same
  quantity; an area picked against a diameter shows a warning and switches the downloads off
  until it is changed or "Compare anyway" is ticked (before, such a file was reported as "did
  NOT agree", ICC 0.16); a line under the pickers says what is compared; the on-screen table has
  the rows of the ZIP report, including the prediction interval below 20 pairs; the default
  sentence is word for word the command-line tool's; the key download and the key in the ZIP
  share file names. Statistics app: no command-line option name appears on screen or in the ZIP
  report; the Variances choices say what "auto" can detect; subgroup choices that cannot work
  are refused; a line under the preview states the figure's real size; `$` and `\` in labels
  print as typed; a new optional **Difference to detect** box gives the plates needed.
* **R Shiny app.** A sample with zero spread falls back to ANOVA + Tukey with a note instead of
  "Welch ANOVA p = n/a"; sample names such as `NA`, `None` and `#1` are kept; quoted decimal
  commas are read; with more than 5 samples the figure shows one row of stars against the first
  sample, and a key placed below makes the figure taller instead of squeezing the plot; a colour
  theme chosen after a paper style says that it replaced the style's colours, and clearing the
  custom palette restores the earlier colours; the user's own variance choice is a note, not a
  warning. `tests/test_ct_r1_parity.py` now compares R and Python on 126 cases (test chosen,
  unit, exact-or-asymptotic method, omnibus and pairwise p) with no exceptions.
* **A frozen detection benchmark** (`validation/detection_benchmark/`): the second-round
  tester's synthetic plates and perturbations, kept so that any future change to detection or
  sizing is scored on scenes it was not tuned on. Its absolute numbers are pessimistic compared
  with the real Fiji pairs and are for comparing rules, not for quoting accuracy.

### Third test round (same branch): what it changed

Three testers followed the same data across tools instead of sitting in one tab. One plate gave
the same count, sized set, median and mean on all 14 routes (Measure, both saved CSVs, three
Batch files, Compare, Analyze through every import, the command line and the three summary
tools); one data set gave the same test, unit and numbers to 6 digits through the command line,
the desktop Analyze tab, the Python web app and the R app; the three agreement front-ends matched
an independent calculation. All five second-round blockers were confirmed fixed. The fixes for
what they found:

* **Plates without a scale** (see "Numbers that change"); Measure's `run_metadata.json` records
  the plate warnings and the sized counts for the plaques on screen; a Dish-size change marks the
  plate unsaved; the no-dish warning is one sentence on every tab.
* **Legend key on a plate figure** is placed beside the image (below or to the right), never over
  plaques, on the Measure figure, Batch overlays and turbidity overlays.
* **Validate** names the plaque size it scored with, counts scored and failed plates, and says
  plainly when a label file's photo is missing (the bundled `validation/ground_truth` labels name
  photos that are not in the repository).
* **`compile_excel.py`** reads a relative `--root` from the current folder and works when only
  one mode's files exist.
* **Agreement, one engine for three front-ends.** The reader (comma, semicolon, tab, decimal
  commas, dropped rows reported), the column-role guess (a pair of one quantity; file order when
  no name gives a hint, so the bias sign cannot flip between front-ends) and every word of the
  sentence now live in the shared engine. Web app: "Convert area" and "Compare anyway" reset with
  each file and column pair, "Convert area" on columns that are not areas is gated like a mixed
  pair, a blocked download explains itself, and each figure has an "open full size" link. Desktop:
  a blank line inside a pasted column keeps its place as a missing value instead of shifting the
  pairs; 3 against 2 values gets the unequal-counts message.
* **Statistics front-ends.** The web app offers a value column with a few non-numeric cells again
  (before, a dirty diameter column made it silently analyse the area column) and reports the
  cells it dropped; the Sensitivity line appears in every report and screen, also when a sample
  has a single plate; the web screen shows why its test was chosen; the desktop Analyze tab gets
  an optional **Difference to detect** field; a table without a plate column is explained instead
  of being treated as one plate per sample; p-values too small to resolve are explained; one
  default figure size (8 × 5.2 in) for the command line, desktop and web app, and the web app
  states the size of the file it serves. The desktop's "hide values ≤ 0" box is gone: size
  columns with such values are refused on loading, so it could never act.
* On a small window the Measure tab folds its results column behind a "Results" button so the
  image keeps a usable height.
* **R Shiny app: the same figure as the other front-ends. The default figure changed
  (deliberately):** plates under grey violins are blue, orange and bluish green (Okabe-Ito, as in
  Python); the n label reads "n = 70 plaques / N = 3 plates"; the value is printed beside each bar;
  with many or long sample names the key goes below the plot and the figure grows (the app states
  the new size). With the median as centre the app draws the median of all plaques with an IQR or
  no whisker, and the sentence, legend text and caption say so (the Python bootstrap interval of
  the median is not offered in R). On a log axis, values ≤ 0 are removed from every drawn layer,
  not only from the note. R warns about zero or negative sizes, says "n/a" instead of "Inf" when no
  sample has any spread, and writes Mann–Whitney / Kruskal–Wallis as Python does. The R-vs-Python
  parity test now also compares the centre values (98 more cases). Remaining difference: under
  coloured violins R chooses plate colours that stay clear of the sample colours, so they can
  differ from Python's.

### Fourth test round (targeted re-check)

One tester re-ran every third-round finding on the merged build and spot-checked the main
routes for regressions: the plate without a scale is refused on every route, sizes agree across
all routes, the four statistics front-ends agree to 6 digits, the three agreement front-ends give
the same numbers and sentence, the legend key sits beside the plate, and the frozen command-line
outputs still match their v1.1.0 hashes. No wrong number or disagreement between screens was
found. Three wording fixes: the legend text names the dotted "size not used" outline "cyan", as
drawn (it said "bluish green"); a desktop note starts its sentence with a capital; the R sentence
says "1 plate", not "1 plates".

### Statistics engine and CLI (`plaque_stats/plaque_stats.py`)

* **Reading files.** Labels are kept exactly as typed; comma, semicolon and tab files and decimal
  commas are read; every dropped row is counted and reported ("N rows dropped: reason"). A
  mistyped `--order` or `--value` name is an error instead of a silently smaller analysis.
* **New options.** `--equal-var auto|yes|no` (Welch ANOVA + Games-Howell on request),
  `--posthoc dunnett --control NAME` (each sample against one control, with simultaneous 95 %
  intervals), `--equivalence-margin` (TOST), `--annotate letters` (compact letter display),
  `--log-y-drop-nonpositive`. `--no-box` is removed (it did nothing).
* **Every report now says more.** The pairwise table adds the difference with its 95 % interval
  and Hedges' g; a power sentence says what difference the design can detect and how many plates
  a given difference needs; one line gives the share of variance that lies between plates; the
  post-hoc test is named; the "Test choice" paragraph is written from what actually ran.
* **Spread note** (same rule and wording as the R app): no warning from the raw SD ratio; a
  neutral note under 5 plates per sample on the classic path; a warning only when a
  Bonferroni-adjusted F test on the extreme pair is significant.
* **With `--center median`** the error bar is IQR or a bootstrap 95 % interval of the median
  (seeded, resampling plates); median with SD or SEM is refused with a plain message.
* **Figures.** The n label reads "n = 70 plaques / N = 3 plates". With more than 5 samples the
  automatic annotation is one row of stars above each sample for its comparison with the first
  sample (marked "ref."; the caption and the report say so, and how many pairs are in the
  table) instead of a stack of brackets; `--annotate all` / `adjacent` keep bracket lines. Tick
  labels tilt when they would collide; titles and captions wrap; log axes get plain-number
  ticks and a sane lower limit, and refuse values ≤ 0 unless told to drop them (the count is
  then stated). A key with many rows goes below the plot in several columns and the saved
  figure grows taller than the chosen height, so the plot keeps its size.
  **The default figure changed**: plate points take their colours from the chosen palette
  (Okabe-Ito by default) instead of a fixed plate palette, and when colours run out the marker
  shape changes so no two plates look alike. When a palette has fewer colours than samples the
  repeats get a hatch (violins) or another marker (points) and the report says so. The shipped
  3-sample example renders byte-identically before and after the many-sample changes.
* The power sentence never advises fewer than 3 plates per sample and is marked as a rough
  guide.
* **Legend key.** Fixed colour words for every shipped palette; the text starter ends with what
  the violins, points, bar and whisker are, what the brackets, stars or letters mean and the
  star thresholds with the test's name; `make_figure.py` still runs without the key module.
* Errors the engine raises for bad input are `StatsError` (a `ValueError`), so an app that
  embeds the engine can show them instead of exiting.

### Python web apps (`plaque_stats/app_py.py`, `plaque_stats/agreement/app_py.py`)

* A second file with different columns, an unreadable file or an unusual one shows a plain
  message instead of ending the session; a failed upload clears the old results. Semicolon files
  and decimal commas are read, and a line under the upload says how the file was read and how
  many rows were used.
* **Statistics app.** A LONG file with UPPER-CASE headers is no longer analysed with all its
  metrics pooled; "per plate" without a plate column is refused; Replicate "(none)" means none.
  Samples are picked and ordered from a list of the names in the data (a typo can no longer
  drop a sample). New **Variances**, **Compare to** (Dunnett) and **Brackets** (including
  letters) controls; median offers only IQR, CI or none; a box hides values ≤ 0 on a log axis.
  A status line under the figure says which test ran, on what, with n, and what the bar and
  whisker show. The preview is exactly the PNG download; the ZIP matches the screen and
  includes the input file, a dated report and no server paths.
* **Agreement app.** Every figure has a **legend key** download, a legend text starter and one
  **Place key on figure** switch; the key files are in the ZIP. Diameter columns are chosen
  first; area columns are labelled as areas in mm² unless converted (before, the shipped
  validation file loaded as area against area but was labelled "plaque diameter (mm)"); id
  columns are never guessed as measurements. The same column twice, too few pairs or identical
  columns give a plain message; the ICC interval reads "n/a (needs 5 pairs)" when it cannot be
  computed. The "Both" preview is readable at 1024 px and on a phone.

### R Shiny app (`plaque_stats/app.R`)

* **Variances** control (auto / equal / unequal) with Welch ANOVA + Games-Howell; Mann-Whitney,
  n = 1 groups and star thresholds now match the Python engine.
* **Spread note.** No warning from the raw SD ratio. When classic ANOVA + Tukey ran with fewer
  than 5 plates in any group, a neutral note says the equal-spread assumption cannot be checked;
  a warning appears only when a Bonferroni-adjusted F test on the extreme pair is significant.
* Files: semicolon and tab delimiters, decimal commas, cp1252, UPPER-CASE headers; empty,
  header-only, binary and `.xlsx` files give a plain message instead of a blank app; the number
  of dropped rows is reported.
* **The default figure changed** (deliberately): the mean/median line is drawn, brackets sit
  above the data and clear of the n labels, points take their sample's colour when there are no
  replicates, the jitter is seeded so points do not move between redraws, PNGs have a white
  background under the key, and a log axis says how many non-positive values it dropped.
* Paste-ready sentence quotes plate means ± SEM with the test, the post-hoc and exact p;
  the Statistics tab has formatted p-values and a **Download statistics** button.
* Paper style: the status line says what was applied and what was ignored; a style that names
  none of the loaded samples changes nothing.
* Legend key: plates get unique colour + shape pairs (24 tested); two samples never share a
  colour. Known limits: a PDF asked for in a font the PDF device lacks falls back to the default
  sans and says so; a key too large for the figure is not placed and the app says so (the
  stand-alone key is complete).
* `Run R App.bat` installs `jsonlite` and `zip`.
* **Same answer in R and Python.** `tests/test_ct_r1_parity.py` runs the R app's statistics and
  the Python engine on 8 data sets × 9 option combinations and requires the same test, the same
  unit and the same p-values (omnibus to 1e-6, pairwise to 1e-5).

---

## 1.3.0 — unreleased: paper style for the R Shiny app (branch `claude/paper-style`, on top of 1.2.0)

The R Shiny app (`plaque_stats/app.R`) reads the `paper_style.json` that CFU Plot Studio 0.4.0
writes, so one style file gives every figure of a paper the same strain colours and font. See
README → "One style for the whole paper (R Shiny app)". **No measurement or statistic
changes**: this release touches the R app's figure styling only, and with every input at its
default the figure is byte-identical to 1.2.0 (`tests/test_paper_style.py` renders the default
violin, the composed figure with the key, the coloured/framed variant and the stand-alone key
files with the 1.2.0 `app.R` and with this one, in separate R processes, and compares the SVGs
byte for byte).

* **Colours keyed by sample NAME.** A per-session colour registry (`extend_colour_registry()`,
  `registry_colours()`, the same semantics as CFU Plot Studio) replaces the positional palette
  in `style_map()`: loading another CSV keeps every name's colour and gives a new name the first
  colour of the current theme no other name uses; choosing another theme or typing custom hex
  reassigns the loaded names in level order (names not loaded keep theirs). The legend key and
  text starter follow, as they are built from the same map.
* **Font family and the shared look.** New sidebar inputs **Font** (Default sans, Arial,
  Helvetica, Times New Roman, Serif, Custom…), **Base font size**, **Axis colour** and **Axis
  line width**, threaded through `theme_classic()`, the n row, the significance brackets
  (`stat_pvalue_manual(..., family =)` reaches `geom_bracket`), the key placed on the figure and
  the key files, so figure and key share one font and size. `resolve_font_family()` checks a
  named font with systemfonts and falls back to the default sans when the machine lacks it; the
  app says so once (notification) and in the status line.
* **Paper style on start.** `paper_style_path()`: `CFU_PAPER_STYLE` if set, else
  `paper_style.json` beside `app.R`. Read after the first flush with jsonlite through an explicit
  allowlist: `font_family`/`font_family_custom` → Font, `font_size` → Base font size,
  `axis_color` → Axis colour, `axis_line_width` → Axis line width, `sample_palette` → merged
  into the registry by name (names the data lacks are kept; the violins are then coloured by
  sample even under the grey SuperPlot default). `title_size`, `time_palette`, `plot_title`,
  `legend_position`, `x_angle`, `download_width`, `y_min`, … are ignored. The status line says
  `Paper style: <path>, saved <when>` or `No paper style (looked for <path>)`; an unreadable file
  says so and applies nothing. `plaque_stats/paper_style.json` is git-ignored.
* Tests: `tests/test_paper_style.py` drives `tests/r_paper_style_check.R` (shiny::testServer;
  skipped without R or the app's packages, as the legend key test is): byte-identical defaults
  vs commit 176656b (skipped with a note when the commit is absent), name-keyed colours across
  two files, the Times New Roman fixture, a fixture asking for a font this machine lacks, and no
  file at all. Fixtures in `tests/fixtures/` are real CFU Plot Studio 0.4.0 output.
* Not yet: the Python front-ends (`plaque_stats.py`, `app_py.py`, the Analyze tab) do not read
  the paper style.

---

## 1.2.0 — unreleased: legend key (branch `claude/legend-key`, on top of the 2026-10 audit)

Every figure that colours its samples, plates or phages now ships a **legend key**: a
stand-alone key image (same formats as the figure; names stay text in SVG/PDF), a
**legend text starter** sentence, and a **Place key on figure** switch. See README →
"Legend key". **No measurement or statistic changes**: this release touches figure export
and annotation only. `plaque_stats` (the statistics engine) goes to 1.1.0.

* One helper, `plaque_stats/legend_key.py`, draws the stand-alone key, the on-figure key
  and the text starter. Each figure builds its key from the same colour dict it is drawn
  from and carries it (`fig.legend_key`), so callers never hold a copy.
* Figure changes (appearance only): the violin SuperPlot's in-plot legend is now the key,
  so when the violins are coloured by sample (or there are no plates and the points carry
  the sample colour) the samples are listed too; with grey violins and plates (the default)
  it is the same plate legend as before. In the Analyze tab the old "legend" checkbox is now
  "Place key on figure", beside Save figure. The grouped plot's key matches its marks when
  there are no replicates (translucent points, no outline).
* R Shiny app (`plaque_stats/app.R`): the key replaces ggplot's plate legend (placed beside
  the plot by "Place key on figure"). Fixed on the way: with violins coloured by sample AND
  plates, the plate fill scale silently replaced the sample colours of the violins (two
  `scale_fill_manual` calls); each violin is now drawn in its own mapped colour, and more
  than nine plates recycle the plate palette instead of erroring.

### Every figure, and whether it has a key

| Figure | Where it is made | Encodes samples/groups? | Key |
|---|---|---|---|
| Violin SuperPlot | `plaque_stats.plot_violin` — Analyze tab (screen, Save figure, ZIP), Plaque Stats CLI, Plaque Stats web app (`plaque_stats/app_py.py`) | samples (violin / point colour), plates (plate-mean colour) | **yes** — button, text box, switch; files in every bundle |
| Grouped control-comparison plot | `plaque_stats.plot_grouped` — same three places | 2nd-factor values (colour), control marked | **yes** |
| Sample violin figure | `make_figure.py` | samples (violin colour) | **yes** — `--legend-key`, `--key-on-figure` |
| Overlaid histograms `hist_<metric>.png` | `plaque_turbidity.write_plots` — CLI batch and Compare turbidity tab | phages (bar colour) | **yes** — always written in the batch output; text starter in the tab |
| Box plots `compare_<metric>.png` | `plaque_turbidity.write_plots` | no — one style, the phage is the x label | none needed |
| Sensitive-mode violin | `plot_sensitive_violin.py` | no — every violin the same blue, samples are x labels | none needed |
| Stats / pairwise table images | `plaque_stats.save_stats_table`, `save_pairwise_table` | no — tables | none needed |
| Fiji agreement (method comparison + Bland–Altman) | `app/agreement.py` (Fiji agreement tab), `plaque_stats/agreement/agreement.py` (CLI + web app) | no samples — point/line classes (within/outside limits, bias, ±1.96 SD) already have their own in-figure key | none needed |
| Annotated plates, side-by-side comparison | `plaque_gui.annotate_plaques` / `save_figure` / `save_comparison`, editor export, `plaque_size_tool` `out_*` images, web app (`webapp/app.py`) download, Precise overlays, dish-check JPEGs | no samples — outline colour marks auto vs manual detection on a single plate | none needed |
| Editor canvases | `plaque_gui` editor, `app/canvas_editor.py`, `app/plaque_canvas.py` | interactive, not exported figures | none needed |
| R Shiny app violin | `plaque_stats/app.R` (ggplot2) | samples (violin colour), plates (plate-mean colour) | **yes** — the R twin of the helper inside `app.R` (`style_map` → `key_entries` → `key_plot` / `text_starter`); Legend key download (ZIP of PNG/SVG/PDF + text), text starter with Copy, Place key on figure |

---

## Unreleased — the 2026-10 audit (branch `claude/audit-2026-10`)

A second audit, this time of the desktop app, the statistics packages, the Precise/ML
engine, the web app, packaging and every document, plus a fresh pass over the engines.
Every change is traceable to a finding in [`AUDIT-2026-10.md`](AUDIT-2026-10.md)
(PT-23 … PT-85). Before any change, v1.1.0 was frozen in
[`releases/v1.1.0/`](releases/v1.1.0/MANIFEST.md) and every fix was checked against it:
**every `data-green-*.csv` in every engine mode, and every turbidity measurement file, is
byte-identical to v1.1.0 on the bundled plates.**

### Numbers that change

None of these touches `plaque_size_tool.py --published` output.

* **Turbidity, 16-bit input (PT-27).** Detection now runs on the same 8-bit conversion
  `plaque_size_tool.py` uses, so both tools find the same plaque set on a 16-bit TIFF
  (1.1.0 could differ by 10 plaques on one plate; 1.0.x matched). 8-bit input is unchanged.
* **Turbidity with `--blank` plus `--flat`/`--dark` (PT-28).** The flat/dark correction is
  applied to the blank in its own frame before alignment; previously it cancelled out of
  every OD whenever the blank dish was not exactly where the sample dish is. Blank-only and
  lawn-relative runs are unchanged.
* **Desktop app, Batch tab, Published (PT-33).** No longer runs the engine with `-small`
  unless the new "Small plaques" box is ticked; Batch Published now equals the Measure tab
  and the CLI cell for cell (it differed on every bundled plate).
* **Desktop app and editor, Published `DIAMETER_MM` (PT-30).** Uses the Published rounding
  (diameter from the 2-dp area), as the CLI does: 0.01 mm on about 3 % of plaques.
* **Precise (PT-36).** PlaqSeg boxes cut by an internal tile edge are dropped (they
  double-counted a plaque straddling a seam and added a spurious small diameter).
  `PLAQSEG_KEEP_EDGE=1` restores the old behaviour.
* **Statistics (PT-41, PT-42, PT-44).** LONG files with several metrics now require
  `--value <metric>` (they were pooled across metrics); Welch's ANOVA + Games–Howell replace
  ANOVA + Tukey when Levene rejects equal variances; grouped control comparisons are
  Holm-adjusted within each group (raw p kept as `p_raw`).

* **Precise, dense plates (PlaqSeg cap).** The detector kept at most 300 boxes per tile call
  (an ultralytics default); the cap is now 1,000 (`PLAQSEG_MAX_DET`). Counts on tiles with more
  than 300 candidate plaques can rise. Found on the VACVPlaque benchmark.
* **Precise, blue-lawn plates.** The blue pen-label mask is ignored when it would cover more than
  30 % of the dish (it is then the lawn colour); phage plates with a small pen label are unaffected.

### Output files that change (columns added, no cell changed)

* `summary.csv`: `MM_CALIBRATED`; plates in natural order (`Plate_2` before `Plate_10`);
  dish-less plates show blank mm cells instead of averaged zeros.
* `qc.csv`: `NATIVE_MAX`, `FULL_SCALE`, `FLAT_APPLIED`, `DARK_APPLIED`; with
  `--dilution`/`--volume-ul` also `PFU_PER_ML_CI95_LO/HI` and `COUNT_IN_RANGE_30_300`.
* `run_metadata.json`: `run_id`, `n_failed`, `previous_runs`, per-image `error`.
* `summary_<tag>.json` (Precise): `settings`, `yolo`, `library_versions`, `toolkit_version`.
* `pairwise`/grouped CSVs: `p_raw`; agreement stats: `ba_slope`, `ba_slope_p`,
  `loa_ci_halfwidth`.

### Added

* `plaque_size_tool.py -o/--out`; `summarize_plates.py -r/--recursive` (also reads the
  app's `data_<plate>.csv` and the Batch tab's `out_batch/<plate>/`); `--order` on
  `compile_excel.py`, `plot_sensitive_violin.py`, `make_figure.py` (PT-22); `--no-small` on
  `measure_samples.py`, `run_viralplaque.py`; `run_viralplaque.py --plate`. (This line also
  named `add_scale.py`. The review of December 2026 found that `add_scale.py` has no such
  option and refuses it, and that its scale comes from the small-plaque pass: see that
  entry's "not fixed" list.)
* The Batch tab's "Small plaques" checkbox.
* **Per-plaque QC flags** (`plaque_qc.py`): `EDGE` (touches the image border or dish rim),
  `MERGED?` (far larger than the plate's median, or irregular), `TINY` (only exists because of
  `-small`/`--sensitive`), `OVERLAP`, `LOW_CONF` (Precise classifier score). Opt-in on the CLI
  (`plaque_size_tool.py --qc` adds `QC_FLAG`/`QC_REASON`; the default CSV is unchanged) and always
  present as `QC_FLAG` in the app's table, `data_<plate>.csv` and the Batch tab's `all_plaques.csv`.
* Provenance (`run_metadata.json`) from the editor's Save and the app's Export all, with
  `edited: true` when hand edits are present.
* `tests/test_audit_2026_10.py`: 32 regression tests (85 in total).
* `releases/v1.1.0/`: the frozen record of the previous release and its outputs.
* `validation/benchmarks/`: an external benchmark on the public VACVPlaque dataset (converter,
  YOLO training-set exporter, results), `PLAQSEG_WEIGHTS` / `PLAQSEG_IMGSZ` / `PLAQSEG_MAX_DET`
  overrides so alternative or fine-tuned detector weights run through the unchanged pipeline, and
  a `DIAMETER_PXL` column in the Precise CSV. See `validation/benchmarks/vacvplaque_benchmark.md`.

### Fixed

* Same-named images in different sub-folders of a `-d` batch no longer overwrite each
  other (named `<subfolder>__<stem>` on collision); the same for turbidity plate labels.
* A corrupt file no longer aborts a `-d` batch: it is recorded in `run_metadata.json`, the
  rest is measured, and the run exits non-zero. Provenance is flushed after every image and
  earlier runs in the same folder are kept under `previous_runs` instead of overwritten.
* `-p 0` / `-p 90mm` are rejected (they produced all-zero mm columns / a traceback).
* Every walker skips the toolkit's own output folders and files (a second run ingested
  `out/out_<plate>.tif` as a plate).
* Turbidity: a named `--dark`/`--flat` that cannot be read stops the run (it used to drop
  both silently and record them as applied); references of another size are fitted per
  plate (mixed-size folders crashed); zero-plaque runs write header-only CSVs (the app's
  Compare tab raised on the 1-byte files); the console no longer reports "polarity passed"
  in lawn-relative mode; `FRAC_SATURATED` is per channel; `--dilution < 1` is rejected
  (it is the reciprocal factor); a Sensitive measurement earlier in the app session no
  longer leaks its size gates into a "Published" turbidity batch.
* `cv2.imwrite` failures (non-ASCII paths on Windows) can no longer pass silently: a
  checked writer encodes with the same encoder and raises if the file is not written.
* App: Precise never shows another engine's plaques under its label; Orient works on an
  `out/<stem>_oriented.png` copy so exported labels validate (they scored 0 % recall);
  the pasted-Fiji parser takes the value, not the row number; "Compare vs Fiji" on an
  uncalibrated plate uses pixel diameters instead of 0 mm; an editor error can no longer
  leave the Measure tab locked; the frozen build no longer launches itself as "python".
* Editor: a drag released over a button no longer adds a plaque; Undo restores the
  Sensitive state as well as the plaques.
* Statistics: groups with one plate report "n/a" instead of crashing or "ns"; a Tukey p
  that underflows to 0 is significant in bracket selection; the two-group sentence quotes
  plate means ± SEM when the test ran on plate means; the browser app's replicate selector
  no longer defaults to the group column; "p 0.958" → "p = 0.958".
* Agreement: columns are matched by whole tokens and never the same column twice (the
  CLI compared the **area** columns in a "diameters" report on the repo's own validation
  file); the chosen pair is always printed; proportional bias and limits-of-agreement
  confidence intervals are reported.
* Precise: engine globals are restored after its PST passes; the smoke gate writes to a
  temp folder (it wrote inside the `.app` that was then uploaded); `run_precise.py`
  explains a missing `plaqseg` env instead of a raw `ModuleNotFoundError`.
* Packaging: the macOS bundle ships the licence texts and reads its version from
  `_version.py` (it said 1.0.0); installers say 1.1.0; `pip install .` includes
  `provenance.py` and the other run-time modules; `pillow-heif` and `openpyxl` declared.
* `label_store`: ids cannot collide (digest in the id, refuse to overwrite); stored labels
  keep the image's name and digest, not the user's absolute path.
* Web app: temp folders are purged between requests.
* Helper scripts: `run_viralplaque.py` records a failed/timed-out ImageJ run as
  `count = None` with a note (not 0) and no longer hard-codes a 100 mm dish;
  `measure_samples.py` flags a dish-less plate `NO DISH` and keeps errors in their own
  column; `compile_excel.py` / `plot_sensitive_violin.py` give a clear message on an empty
  tree; `scalebar.py` relabels a bar it had to shorten; `heic_to_tiff.py` honours EXIF
  orientation and no longer claims the engines cannot read HEIC.
* Documentation: the real test suite is described (not "21 checks"); `PUBLICATION.md`
  describes the test rule the code uses; `TURBIDITY_REL` is defined correctly in the HTML
  guides; the Precise ground truth is reported from the 9-plate scoring in `validation/`
  (precision 0.95, recall 0.53), and the engine-vs-itself sizing claim is relabelled; the
  de-dup rule, the dish rule, the classifier default, the seven app tabs, the version
  citations and the `qc.csv` columns are stated as the code has them.

### Known issues / owner decisions

See `AUDIT-2026-10.md` → "Owner decisions": the release bump, `TURBIDITY_REL` (PT-17),
the sRGB luma order (PT-80), the negative-control figures (PT-63), the weights licence
(PT-68/PT-16), the web app's deployment pin, and the still-open items from 2026-09
(PT-1 default flip, PT-7 table date, PT-8, PT-12 column rename).

---

## 1.1.0 — 2026-10-13

The 2026-09 audit release. Every change below is traceable to a finding in
[`AUDIT-2026-09.md`](AUDIT-2026-09.md).

### Numbers that change

* **Turbidity OD on 16-bit input (PT-2).** `plaque_turbidity.py` used to truncate a
  16-bit linear TIFF to 8 bits and then apply an inverse-sRGB gamma unconditionally.
  Such input is now read at native depth and linearised according to what the file
  actually is, which corrects errors of **0.53–0.89 OD**. Runs on ordinary 8-bit
  sRGB photographs are unaffected. Any previously recorded OD from a 16-bit linear
  capture should be re-measured.
* **Agreement report wording (PT-4).** The "paste-ready" manuscript sentence is now
  derived from the statistics instead of hard-coding "closely agreed / highly
  correlated". Reports whose statistics did not support the old adjectives now read
  differently. No statistic changed — only the sentence describing it.

**No size-measurement number changes in this release.** `plaque_size_tool.py`'s
default (Current) and `--published` outputs are byte-for-byte identical to 1.0.x on
the bundled `Test_plates` set, in both modes; this was verified by diffing every
`data-green-*.csv` against the pre-audit code.

### Added

* `--upstream-exact` on `plaque_size_tool.py` (PT-1): a bit-for-bit reproduction of
  the *original* upstream read path — red-channel `ImageStat` brightness gate, lossy
  temp-file dimming, no EXIF transpose — for reproducing a number the upstream tool
  itself produced. Implies `--published`. Opt-in; the Published default is unchanged
  and the decision to flip it belongs to the maintainer (see AUDIT-2026-09.md →
  "Owner decisions"). Documented in `docs/UPSTREAM_EXACT.md`.
* `run_metadata.json` beside every size CSV (PT-9), written by the new
  `provenance.py` from both `plaque_size_tool.py` and `app/batch_measure.py`:
  engine name, the settings used, toolkit version, library versions, and a per-image
  digest, count, brightness and mm/px. Purely additive — no measurement column moved.
* A real automated test suite (`tests/`, pytest) covering PT-1 through PT-6 and PT-9,
  plus a `Tests` GitHub Actions workflow that runs it and `--smoke` (PT-7, partial).
* `find_python.bat` (PT-5): runtime interpreter resolution for every Windows launcher.
* `_version.py` (PT-13): the single source of truth for the version.

### Changed

* Zero-plaque plates now always write a header-only CSV and stay in `summary.csv`
  with `N_PLAQUES = 0` (PT-3). Previously they wrote nothing and vanished from the
  summary, biasing every mean count and titer upward and silently defeating the
  negative-control protocol.
* `--precise-smoke` is a gate that can actually fail (PT-6): it now requires
  `n_final >= PRECISE_SMOKE_MIN` (default 1) *and* that the overlay was written, and
  exits non-zero otherwise. `build_macos.sh` checks both the exit status and the
  verdict line.
* Every launcher resolves Python at run time instead of hard-coding the author's own
  `C:\Users\...` path (PT-5).
* Versions reconciled to `1.1.0` across `pyproject.toml`, `setup.py`, `app/__init__.py`,
  the engine modules and `CITATION.cff` (PT-13). `pyproject.toml` gained a real
  `[project]` table.
* `plaque_turbidity.py`'s `run_metadata.json` now reports the toolkit version that
  produced the data rather than a stale hand-maintained module string (PT-9/PT-13).
* The matplotlib floor is `>=3.9` in `requirements.txt` and `environment.yml` too, not
  just in `pyproject.toml`/`setup.py` (PT-10). On 3.5–3.8 the turbidity comparison
  plots raised `TypeError` inside a broad `except` and were silently skipped while the
  run still reported success.

### Also in this release (landed on `main` after v1.0.6, before the audit)

These changes predate the audit and are not covered by the audit's measurement-identity
check above. None of them touch `plaque_size_tool.py` or `plaque_turbidity.py` (verified with
`git log -- plaque_size_tool.py plaque_turbidity.py`).

* **Analyze tab**: an in-app, publication-grade plotting workbench.
* **`plaque_stats`**: a grouped control-comparison mode (second factor vs a control), case-insensitive
  column auto-detection with a warning when replicate == subgroup, per-violin *n* and
  mean/median value labels (toggleable), and the stats/comparison guides surfaced inside the
  running tools. The standalone (no-Python) build now bundles `GUIDE.html`, and the launchers
  free their port before starting.
* **Agreement tool** (`plaque_stats/agreement`): tool-vs-manual method comparison with rigorous
  agreement statistics, a browser app, download-all, built-in area→diameter conversion,
  legible regression equation and line keys on both panels, and clean p-value formatting
  (`p < 0.001`). The real *n* = 100 tool-vs-Fiji dataset and a tiny-plaque check (*n* = 20) are
  archived under `validation/` with regenerated figures and reports; the sub-0.5 mm
  resolution floor is documented.
* **Web app** (`webapp/`): a browser measurement app (Precise engine online) with a Hugging Face
  Spaces deploy.
* **Labelling pipeline** (`labelling/`, `label_store.py`): app export → ingester → training store,
  a Fiji helper, and docs; the Full build bundles `label_store` so the installed app auto-files
  ground truth.
* **Docs and citation**: classifier-training methodology (OnePetri + LOO/hard-negative loops),
  genuinely educational interactive HTML guides, PlaqSeg (Carbon16/PlaqSegDesktop `app-v0.2.1`)
  cited as the Precise engine's detector, and co-author Jolene Ramsey (PI) added to
  `CITATION.cff` and `.zenodo.json`.
* **Privacy**: the author's sample plate photos were removed from the repository. This rewrote
  the public history, so the `v1.0.1`–`v1.0.6` tags are not ancestors of `main`.

### Known issues

See `AUDIT-2026-09.md` for the full disposition of all 22 findings, including the
ones deliberately left open (PT-8, PT-11, PT-12, PT-14 through PT-22) and the
maintainer decisions that are not the toolkit's to make.

---

## 1.0.x and earlier

Not tracked in this file. See the git history and `docs/HOW_IT_WAS_BUILT.md`.
