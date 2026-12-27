The figures and tables of "Run CLI (example).bat" land here
-----------------------------------------------------------
(and those of your own command-line runs with --out results; the browser app does not write here:
use its download buttons). <metric> is the measurement, e.g. diameter_mm. Each run writes:
  violin_<metric>.png / .svg / .pdf      the Violin SuperPlot figure
  violin_<metric>_legend_key.*           the legend key of the figure, as a picture
  violin_<metric>_legend_text.txt        the same in words, to start a figure legend from
  summary_by_group_<metric>.csv          n, mean, SD, SEM, 95% CI, median, IQR ...
  summary_by_replicate_<metric>.csv      the per-plate means the statistics use
  omnibus_test_<metric>.csv              the overall test
  pairwise_tests_<metric>.csv            every pairwise comparison
  stats_table_<metric>.*                 slide-ready descriptive-stats table
  pairwise_table_<metric>.*              slide-ready table of the pairwise comparisons
  report_<metric>.md                     plain-language + paste-ready sentence
  run_config_<metric>.json               every setting + package versions; give it back with
                                         --config to repeat the run
With --subgroup the files are grouped_<metric>.*, grouped_summary_<metric>.csv,
control_comparisons_<metric>.csv, grouped_report_<metric>.md and run_config_<metric>.json.
SVG and PDF keep text EDITABLE in Inkscape / Illustrator.
(The browser app also lets you download PNG / SVG / PDF straight from the Plot tab.)
