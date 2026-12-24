"""Improvement loop 2026-12, lane "agreement": one test (or a few) per finding. The statistics of the
shipped examples are pinned below as they were BEFORE the lane's changes: none of them may move.
"""
import io
import math
import os
import re
import socket
import subprocess
import sys
import zipfile

import numpy as np
import pandas as pd
import pytest

import test_ct_r1_web as R1
from test_ct_r1_web import browser_page, _idle, _download      # noqa: F401  (fixture + helpers)

B, ag = R1.B, R1.ag
ROOT = R1.ROOT
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from app import agreement as dag          # noqa: E402  the desktop copy of the shared core

AG_DIR = R1.AG_DIR
CLI = os.path.join(AG_DIR, "agreement.py")
BOTH = pytest.mark.parametrize("mod", [ag, dag], ids=["cli", "desktop"])

# (file, tool column, reference column) -> values computed by the code before this lane
FROZEN = {
    ("plaque_stats/agreement/example_agreement.csv", "toolkit_mm", "manual_mm"):
        dict(n=120, bias=-0.027224999999999996, icc=0.9893288827208697, icc_lo=0.9765432340263164,
             icc_hi=0.9942163205362531, slope=0.9912264515813924, loa_lo=-0.12800611367186399,
             loa_hi=0.073556113671864, ccc=0.9892401743350075, r=0.9915917000962488),
    ("validation/paired_toolkit_vs_fiji.csv", "diam_tool_mm", "diam_fiji_mm"):
        dict(n=100, bias=-0.02844900000000001, icc=0.9743432483079868, icc_lo=0.9492795693701401,
             icc_hi=0.9854649785297379, slope=0.9846425343158969, loa_lo=-0.14565328366494346,
             loa_hi=0.08875528366494342, ccc=0.9740908038041612, r=0.9788270521032845),
}


def _shipped(mod, key):
    path, tool, manual = key
    df, _ = ag.read_paired(os.path.join(ROOT, path))
    t, m, _r, _d = ag.pair_values(df, tool, manual)
    return mod.full_stats(t, m)


@BOTH
@pytest.mark.parametrize("key", sorted(FROZEN), ids=["paired" if k[0][0] == "v" else "example" for k in sorted(FROZEN)])
def test_shipped_numbers_did_not_move(mod, key):
    s = _shipped(mod, key)
    for name, want in FROZEN[key].items():
        assert s[name] == pytest.approx(want, rel=1e-9), name


# =========================================================================== 1. SCI-S3
@BOTH
def test_sci_s3_reversed_reference_has_no_interval_and_no_crash(mod):
    s = mod.full_stats([1, 2, 3, 4, 5, 6], [6, 5, 4, 3, 2, 1])
    assert math.isnan(s["icc_lo"]) and math.isnan(s["icc_hi"]) and s["icc"] == pytest.approx(-1.5)
    sent = mod.report_sentence(s, "mm", "diameters")
    assert "did not appear to agree reliably with" in sent
    assert ("ICC(A,1) = -1.500 (no interval could be estimated: every plaque has the same mean of the "
            "two methods, so the F interval is undefined; ANOVA-based values can fall outside -1 to 1), "
            "and Lin's") in sent                                   # L12 V-web-2: says why
    assert "95% CI" not in sent.split("Bland-Altman")[0] and "nan" not in sent


def test_sci_s3_web_cell_gives_the_true_reason():
    s = ag.full_stats([1, 2, 3, 4, 5, 6], [6, 5, 4, 3, 2, 1])
    cell = B.icc_cell(s)
    assert "same mean of the two methods" in cell and "offset" not in cell


# =========================================================================== 2. SCI-S4
OUT_T, OUT_M = [1.64, 1.27, 1.04, 1.02, 1.81, 1.91], [1.61, 1.73, 1.54, 1.94, 1.82, 1.0]
CLAUSE = "(ANOVA-based limits can fall outside -1 to 1)"


@BOTH
def test_sci_s4_a_limit_below_minus_one_is_kept_and_explained(mod):
    s = mod.full_stats(OUT_T, OUT_M)
    assert s["icc_lo"] == pytest.approx(-1.1862288049010088) and s["icc_hi"] == pytest.approx(0.43663593168781134)
    sent = mod.report_sentence(s, "mm", "diameters")
    assert "(95% CI -1.186 to 0.437): poor agreement, graded on the interval (Koo & Li 2016) " + CLAUSE in sent
    assert sent.count(CLAUSE) == 1
    assert CLAUSE not in mod.report_sentence(_shipped(mod, sorted(FROZEN)[0]), "mm", "diameters")


# =========================================================================== 3. UXA-11
def _outliers(mod):
    rng = np.random.default_rng(1)
    f = rng.uniform(0.5, 2.5, 30); t = f + rng.normal(0, .03, 30); t[3] += .25; t[17] -= .2
    return mod.full_stats(list(t), list(f))


def _same_path(path, marker):
    from matplotlib.markers import MarkerStyle
    m = MarkerStyle(marker)
    want = m.get_path().transformed(m.get_transform())
    return path.vertices.shape == want.vertices.shape and np.allclose(path.vertices, want.vertices)


@BOTH
@pytest.mark.parametrize("which", ["both", "scatter", "bland"])
def test_uxa11_outside_points_are_triangles_and_both_keys_say_so(mod, which):
    from matplotlib import colors as mcolors
    s = _outliers(mod)
    fig = mod.make_figure(s) if which == "both" else mod.make_panel(s, which)
    out_colour = mod.FIG_STYLE["outside"]["colour"].upper()
    for ax in fig.axes:                                  # every panel: drawn marker per colour
        seen = {mcolors.to_hex(c.get_facecolor()[0]).upper(): c.get_paths()[0] for c in ax.collections}
        assert len(seen) == 2
        for colour, path in seen.items():
            assert _same_path(path, "^" if colour == out_colour else "o")
    key = mod._lk.from_figure(fig)
    assert [e["marker"] for e in key["entries"] if e["kind"] == "marker"] == ["o", "^"]
    for legend in (fig.legends[0], mod._lk.key_figure(key).legends[0]):     # embedded, stand-alone
        assert [h.get_marker() for h in legend.legend_handles[:2]] == ["o", "^"]
    text = mod._lk.text_starter(key)
    assert "within the limits of agreement (bluish green, filled circles" in text
    assert "outside the 95% limits of agreement (dark red, filled triangles (up) with white outline)" in text


# =========================================================================== 4. ROB-F12
def _cli(tmp_path, *args):
    return subprocess.run([sys.executable, "-B", CLI] + list(args), cwd=str(tmp_path),
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("arg,msg", [("nonexist.csv", "there is no file nonexist.csv"),
                                     ("adir", "is a folder, not a data file")])
def test_rob_f12_a_wrong_path_is_one_sentence(tmp_path, arg, msg):
    (tmp_path / "adir").mkdir()
    r = _cli(tmp_path, arg, "--out", "o")
    assert r.returncode == 1 and "Traceback" not in r.stderr
    assert len(r.stderr.strip().splitlines()) == 1 and msg in r.stderr
    assert not (tmp_path / "o").exists()


def test_rob_f12_an_output_path_that_is_a_file_is_one_sentence(tmp_path):
    (tmp_path / "o").write_text("x")
    r = _cli(tmp_path, os.path.join(AG_DIR, "example_agreement.csv"), "--out", "o")
    assert r.returncode == 1 and "Traceback" not in r.stderr and "cannot use o" in r.stderr


# =========================================================================== 5. UXA-19
@BOTH
def test_uxa19_the_sentence_rounds_the_slope_like_the_figure(mod):
    s = _shipped(mod, ("validation/paired_toolkit_vs_fiji.csv", "diam_tool_mm", "diam_fiji_mm"))
    assert "a regression slope of 0.985 (1.0 = no proportional bias)" in mod.report_sentence(s, "mm")
    fig = mod.make_figure(s)
    assert "y = 0.985 x" in fig.axes[0].texts[0].get_text()


def test_uxa19_compared_line_names_the_columns():
    assert B.compared_text("toolkit_mm", "manual_mm", False, "mm") == "Compared: toolkit_mm (mm) vs manual_mm (mm)"


# =========================================================================== 6. SEC-S8
@pytest.mark.parametrize("rel", ["plaque_stats/agreement/agreement.py", "app/agreement.py"])
def test_sec_s8_no_version_file_is_ever_run(tmp_path, rel):
    """A planted _version.py, on sys.path and in the folders above a copy of the module, is read as
    text at most: its code never runs."""
    pkg = tmp_path / "top" / "mid" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "agreement_copy.py").write_text(open(os.path.join(ROOT, rel), encoding="utf-8").read(),
                                           encoding="utf-8")
    flag = tmp_path / "RAN"
    evil = "open(%r, 'w').write('x')\n__version__ = '9.9.9'\n" % str(flag)
    for d in (pkg, tmp_path / "top" / "mid", tmp_path / "top", tmp_path):
        (d / "_version.py").write_text(evil)
        (d / "plaque_size_tool.py").write_text("")
    code = "import agreement_copy as a; print(a.version_label())"
    r = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(pkg), capture_output=True, text=True,
                       timeout=120)
    assert r.returncode == 0, r.stderr
    assert not flag.exists()
    assert r.stdout.strip() == "Plaque Toolkit 9.9.9 (agreement.py)"      # read, not run


@BOTH
def test_sec_s8_the_checkout_still_reports_the_toolkit_version(mod):
    from _version import __version__
    assert mod.version_label() == "Plaque Toolkit %s (agreement.py)" % __version__


# =========================================================================== 7. SEC-S4 / SEC-S16
def test_sec_s4_the_size_limit_is_stated():
    B.check_size(B.MAX_UPLOAD_MB * 1024 * 1024)
    with pytest.raises(ValueError, match=r"it is 45\.0 MB and this app reads at most 20 MB"):
        B.check_size(45 * 1024 * 1024)


@pytest.mark.parametrize("given,want", [("..\\..\\evil.csv", "input_evil.csv"), ("../a/b.csv", "input_b.csv"),
                                        ("C:\\x\\", "input_data.csv"), (None, "input_data.csv"),
                                        ("pairs.csv", "input_pairs.csv")])
def test_sec_s16_the_zip_entry_has_no_path_parts(given, want):
    df = pd.read_csv(os.path.join(AG_DIR, "example_agreement.csv"))
    opts = {"label_tool": "a", "label_manual": "b", "title": "", "unit": "mm", "what": "diameters",
            "show_key": True, "show_stats": True, "convert_area": False}
    z = zipfile.ZipFile(io.BytesIO(B.zip_bytes(df, "toolkit_mm", "manual_mm", opts, given, b"raw")))
    assert [n for n in z.namelist() if n.startswith("input_")] == [want]


def _my_port():
    for p in range(9300, 9320):
        with socket.socket() as so:
            try:
                so.bind(("127.0.0.1", p))
                return p
            except OSError:
                pass
    raise RuntimeError("no free port in 9300-9319")


@pytest.fixture
def web(browser_page, tmp_path, monkeypatch):
    monkeypatch.setattr(R1, "_free_port", _my_port)
    return browser_page(os.path.join(AG_DIR, "app_py.py"), tmp_path)


def test_sec_s4_browser_a_large_upload_is_refused(web, tmp_path):
    page, _srv = web
    big = tmp_path / "big.csv"
    big.write_text("toolkit_mm,manual_mm\n" + "1.000,1.000\n" * 1800000)       # ~21.6 MB
    page.set_input_files("#file", str(big))
    page.wait_for_function("() => document.getElementById('messages').innerText.includes('at most 20 MB')",
                           timeout=90000)
    assert page.query_selector("#fig img") is None


# =========================================================================== 8. UXA-16 (web side)
def _example_cols():
    df = pd.read_csv(os.path.join(AG_DIR, "example_agreement.csv"))
    return df[["toolkit_mm", "manual_mm"]]


@pytest.mark.parametrize("sep,header", [("\t", False), ("\t", True), (",", True), (",", False),
                                        (" ", False), (";", False)])
def test_uxa16_a_paste_gives_the_numbers_of_the_file(sep, header):
    d = _example_cols()
    text = d.to_csv(index=False, sep=sep, header=header)
    df, note = B.read_pasted(text)
    s = B.compute(df, *B.guess_columns(df))
    assert s["n"] == 120                                   # no header: the first pair is not lost
    for k, v in FROZEN[("plaque_stats/agreement/example_agreement.csv", "toolkit_mm", "manual_mm")].items():
        assert s[k] == pytest.approx(v, rel=1e-9), k
    assert ("No header line" in note) is not header


def test_uxa16_decimal_commas_gaps_and_refusals(tmp_path):
    df, _ = B.read_pasted("1,24\t1,27\n0,98\t0,96\n1,51\t\n0,62\t0,60\n1,80\t1,84\n")
    s = B.compute(df, "tool", "reference")
    assert (s["n"], s["_dropped"]) == (4, 1) and s["mean_tool"] == pytest.approx((1.24 + .98 + .62 + 1.8) / 4)
    with pytest.raises(ValueError, match="could be decimal commas"):
        B.read_pasted("1,24\n0,98\n1,51\n")
    with pytest.raises(ValueError, match="nothing was pasted"):
        B.read_pasted("  \n")
    with pytest.raises(ValueError, match="at most 20 MB"):
        B.read_pasted("1\t2\n" * 6000000)


def test_uxa16_the_pasted_text_is_never_opened_as_a_file(tmp_path):
    secret = tmp_path / "secret.csv"
    secret.write_text("s3cret_a,s3cret_b\n1,2\n3,4\n5,7\n")
    for text in (str(secret), str(secret) + "\n"):
        with pytest.raises(ValueError) as ei:
            B.read_pasted(text)
        assert "s3cret" not in str(ei.value)


def test_uxa16_browser_paste_then_results(web):
    page, srv = web
    page.fill("#paste", _example_cols().to_csv(index=False, sep="\t", header=False))
    page.click("#load_paste")
    page.wait_for_selector("#fig img", timeout=90000)
    _idle(page, 2)
    assert "120 pairs used" in page.inner_text("#messages") and "Pasted values:" in page.inner_text("#messages")
    assert "Compared: tool (mm) vs reference (mm)" in page.inner_text("#compared_line")
    z = zipfile.ZipFile(io.BytesIO(_download(page, srv.port, "dl_key_both")))
    assert "agreement_diameters_legend_key.png" in z.namelist()
    key = z.read("agreement_diameters_legend_text.txt").decode()
    assert "filled triangles (up)" in key
    if os.environ.get("L12_SHOTS"):
        page.screenshot(path=os.path.join(os.environ["L12_SHOTS"], "web_paste.png"))


@pytest.mark.parametrize("text,msg", [("Plaque Toolkit Fiji\n1.24 1.27\n0.98 0.96\n1.51 1.55\n", "ONE column"),
                                      ("1,234.5\t2\n3\t4\n5\t6\n7\t9\n", "mixes numbers and text"),
                                      ("\u22121.2\t1\n3\t4\n5\t6\n7\t9\n", "mixes numbers and text")])
def test_uxa16_an_unclear_first_line_is_refused_not_guessed(text, msg):
    with pytest.raises(ValueError, match=msg):
        B.read_pasted(text)
