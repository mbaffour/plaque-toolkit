"""L12 batch 4 (second verification wave), lane r4: the R app and the formula mark.

V-analysis-1: the R app drew plate-mean bars and whiskers when the statistical unit was "per plaque".
The tests read what is DRAWN (bar, whisker ends, value label, n label) from the built ggplot of the R
app (shiny::testServer) and from the artists of the figure plaque_stats.run() makes, the reference.
The R app has one factor only, so there is no grouped figure to compare.

tests/fixtures/l12_r4_unequal.csv: the verifier's synthetic file (numpy default_rng 20261224; samples
with 3, 5, 8 and 4 plates of 5 to 59 plaques each).
"""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plaque_stats"))

import plaque_stats as ps  # noqa: E402

FX = os.path.join(ROOT, "tests", "fixtures")
APP = os.path.join(ROOT, "plaque_stats", "app.R")


@pytest.fixture(scope="module")
def rscript():
    exe = shutil.which("Rscript")
    if not exe:
        pytest.skip("R not installed")
    pkgs = 'c("shiny","ggplot2","dplyr","tidyr","readr","DT","ggpubr","svglite","jsonlite")'
    ok = subprocess.run([exe, "-e", "q(status = !all(sapply(%s, requireNamespace, quietly = TRUE)))" % pkgs],
                        capture_output=True)
    if ok.returncode != 0:
        pytest.skip("the R app's packages are not installed")
    return exe


# ---------------------------------------------------------------- V-analysis-1: the drawn values
FIGURE_FILES = {
    "unequal": os.path.join(FX, "l12_r4_unequal.csv"),
    "example": os.path.join(ROOT, "plaque_stats", "example_data_wide.csv"),
    "oneplate": os.path.join(FX, "ct_r1_E_oneplate_group.csv"),
}
UNITS = ("auto", "replicate", "plaque")
MARKS = (("mean", "sem"), ("mean", "sd"), ("mean", "ci95"), ("mean", "iqr"), ("mean", "none"),
         ("median", "iqr"), ("median", "none"))
CASES = [(u, c, e) for u in UNITS for c, e in MARKS]

R_DRAWN = r'''
a <- commandArgs(trailingOnly = TRUE)
Sys.setenv(CFU_PAPER_STYLE = file.path(tempdir(), "no_paper_style.json"))
suppressMessages(suppressWarnings(source(a[1], chdir = TRUE)))
cases <- lapply(jsonlite::fromJSON(a[3], simplifyVector = FALSE), unlist)
out <- list()
shiny::testServer(shinyApp(ui, server), {
  raw(read_plaque_table(a[2])$df)
  session$setInputs(group = "group", replicate = "replicate", value = "diameter_mm", order = "",
                    unit = "auto", param = "auto", equal_var = "auto", show_points = TRUE,
                    vfill = "auto", center = "mean", error = "auto", show_n = TRUE, frame = FALSE,
                    show_sig = TRUE, annotate = "auto", log_y = FALSE, title = "", ylab = "",
                    xlab = "", palette_name = "", palette = "", width = 8, height = 5.2, dpi = 300,
                    place_key = TRUE, font_family = "sans", font_family_custom = "",
                    base_size = 14, axis_color = "#33413c", axis_line_width = 0.6)
  for (cs in cases) {
    session$setInputs(unit = cs[[1]], center = cs[[2]], error = cs[[3]])
    g <- build_main(); b <- ggplot2::ggplot_build(g)
    groups <- levels(dat()$group)
    res <- setNames(lapply(groups, function(x) list()), groups)
    for (i in seq_along(g$layers)) {
      geom <- class(g$layers[[i]]$geom)[1]; d <- b$data[[i]]
      for (r in seq_len(nrow(d))) {
        if (geom == "GeomErrorbar") {
          k <- groups[round(as.numeric(d$x[r]))]
          res[[k]]$lo <- d$ymin[r]; res[[k]]$hi <- d$ymax[r]
        } else if (geom == "GeomSegment" && identical(tolower(d$colour[r]), "#12211d")) {
          k <- groups[round((as.numeric(d$x[r]) + as.numeric(d$xend[r])) / 2)]
          res[[k]]$cen <- d$y[r]
        } else if (geom == "GeomLabel") {
          res[[groups[round(as.numeric(d$x[r]))]]]$value <- d$label[r]
        } else if (geom == "GeomText" && grepl("^n ?=", d$label[r])) {
          res[[groups[round(as.numeric(d$x[r]))]]]$n <- d$label[r]
        }
      }
    }
    out[[paste(cs, collapse = "_")]] <<- list(marks = res, sentence = figure_sentence_text(),
                                              key_text = output$key_text)
  }
})
cat(jsonlite::toJSON(out, auto_unbox = TRUE, digits = NA), "\n")
'''

_r_cache = {}


def r_drawn(rscript, tmp_path_factory, path):
    if path not in _r_cache:
        script = tmp_path_factory.mktemp("r_drawn") / "drawn.R"
        script.write_text(R_DRAWN)
        r = subprocess.run([rscript, str(script), APP, path, json.dumps(CASES)], capture_output=True,
                           text=True, timeout=600, cwd=os.path.dirname(APP))
        assert r.returncode == 0, r.stderr[-3000:]
        _r_cache[path] = json.loads(r.stdout.strip().splitlines()[-1])
    return _r_cache[path]


def py_drawn(path, unit, center, error, out):
    """{sample: marks} read from the artists of the figure run() draws, and its figure sentence."""
    seen = {}

    def keep(fig, base, args):
        seen["fig"] = fig
        fig.savefig(base + ".png", dpi=40)          # run() reads the written file back

    ps.run(dict(data=path, value="diameter_mm", out=str(out), unit=unit, center=center, error=error,
                formats=["png"]), save_figure=keep)
    ax = seen["fig"].axes[0]
    order = [t.get_text() for t in ax.get_xticklabels()]
    res = {g: {} for g in order}

    def at(x):
        return res[order[int(round(x)) - 1]]

    for line in ax.lines:
        x, y = [float(v) for v in line.get_xdata()], [float(v) for v in line.get_ydata()]
        if len(x) != 2 or line.get_zorder() not in (5, 6, 7):
            continue
        if y[0] == y[1] and x[0] != x[1]:
            at(sum(x) / 2)["cen"] = y[0]
        elif x[0] == x[1]:
            at(x[0]).update(lo=min(y), hi=max(y))
    for t in ax.texts:
        s = t.get_text()
        if re.match(r"n ?=", s):
            at(t.get_position()[0])["n"] = s
        elif re.match(r"-?\d+\.\d\d$", s):
            at(t.xy[0])["value"] = s
    return res


def py_sentence(path, unit, center, error):
    df = ps.read_table(path).rename(columns={"diameter_mm": "value"})[["group", "replicate", "value"]]
    order = list(dict.fromkeys(df["group"]))
    o = dict(unit=unit, center=center, error=error)
    ct = ps.center_table(df, order, o)
    return ps.figure_sentence(o, True, [v[3] for v in ct.values()])


def _numbers(label):
    return [int(v) for v in re.findall(r"\d+", label)]


@pytest.mark.parametrize("unit,center,error", CASES)
@pytest.mark.parametrize("name", list(FIGURE_FILES))
def test_r_draws_what_python_draws(rscript, tmp_path_factory, tmp_path, name, unit, center, error):
    path = FIGURE_FILES[name]
    r = r_drawn(rscript, tmp_path_factory, path)["%s_%s_%s" % (unit, center, error)]
    py = py_drawn(path, unit, center, error, tmp_path)
    assert set(r["marks"]) == set(py)
    for g, want in py.items():
        got = r["marks"][g]
        assert got["cen"] == pytest.approx(want["cen"], rel=1e-9), (g, "centre")
        # Python draws no whisker line of zero length; R draws one (invisible) at the centre
        lo, hi = want.get("lo", want["cen"]), want.get("hi", want["cen"])
        assert got.get("lo", got["cen"]) == pytest.approx(lo, rel=1e-9), (g, "low")
        assert got.get("hi", got["cen"]) == pytest.approx(hi, rel=1e-9), (g, "high")
        assert got["value"] == want["value"], (g, "value label")
        assert _numbers(got["n"]) == _numbers(want["n"]), (g, "n label")
    said = py_sentence(path, unit, center, error).replace("--unit plaque", "per plaque")
    assert r["sentence"] == said
    assert r["key_text"].endswith(said) or said in r["key_text"]
