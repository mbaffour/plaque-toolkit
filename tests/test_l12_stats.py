"""L12 (2026-12 loop), lane "stats": the statistics engine, its web app and the R app.
"""
import contextlib
import io
import math
import os
import shutil
import subprocess
import sys

import pytest
from scipy import stats as st

import matplotlib
matplotlib.use("Agg")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "plaque_stats")
sys.path.insert(0, APP)

import plaque_stats as ps  # noqa: E402


# --------------------------------------------------------------------------- SCI-S2: power
# Recorded on SciPy 1.13 BEFORE the change (nct route): no value may move by more than 1e-9.
POWER_BEFORE = [
    (2, 0.0, 0.050000000001147876), (2, 0.05, 0.050115774196017024), (2, 0.3, 0.05415899453520438),
    (2, 0.8, 0.07918238751960711), (2, 1.5, 0.14869157915336434), (2, 3.0, 0.3874001285327233),
    (2, 5.0, 0.7191805363994934), (2, 10.0, 0.9927466604928827), (2, 20.0, 0.9999999967716455),
    (2, 50.0, 1.0), (2, 200.0, 1.0), (2, 10000.0, 1.0),
    (3, 0.0, 0.04999999999999977), (3, 0.05, 0.05026636327492452), (3, 0.3, 0.059618366790866344),
    (3, 0.8, 0.11932928311866405), (3, 1.5, 0.29319470030559697), (3, 3.0, 0.782554387058116),
    (3, 5.0, 0.9927759136279907), (3, 10.0, 0.9999999998908728), (3, 20.0, 1.0),
    (3, 50.0, 1.0), (3, 200.0, 1.0), (3, 10000.0, 1.0),
    (4, 0.0, 0.050000000000000065), (4, 0.05, 0.05041549746564739), (4, 0.3, 0.06506051881611372),
    (4, 0.8, 0.16011344094763214), (4, 1.5, 0.4299975561800336), (4, 3.0, 0.9389357455090219),
    (4, 5.0, 0.9999172954012734), (4, 10.0, 1.0), (4, 20.0, 1.0),
    (4, 50.0, 1.0), (4, 200.0, 1.0), (4, 10000.0, 1.0),
    (6, 0.0, 0.05000000000180864), (6, 0.05, 0.05070858404340171), (6, 0.3, 0.07584215751460013),
    (6, 0.8, 0.2410184275028963), (6, 1.5, 0.6495814802369018), (6, 3.0, 0.9964460963737413),
    (6, 5.0, 0.9999999946522112), (6, 10.0, 1.0), (6, 20.0, 1.0),
    (6, 50.0, 1.0), (6, 200.0, 1.0), (6, 10000.0, 1.0),
    (8, 0.0, 0.0500000000000816), (8, 0.05, 0.05099860884299522), (8, 0.3, 0.08661214888811972),
    (8, 0.8, 0.3197992737593643), (8, 1.5, 0.7965450101338422), (8, 3.0, 0.9998363527430565),
    (8, 5.0, 0.9999999999997771), (8, 10.0, 1.0), (8, 20.0, 1.0),
    (8, 50.0, 1.0), (8, 200.0, 1.0), (8, 10000.0, 1.0),
    (12, 0.0, 0.0500000000000012), (12, 0.05, 0.05157561639062206), (12, 0.3, 0.10829259243893205),
    (12, 0.8, 0.46575928830210167), (12, 1.5, 0.9393885629852997), (12, 3.0, 0.9999997707333483),
    (12, 5.0, 1.0), (12, 10.0, 1.0), (12, 20.0, 1.0),
    (12, 50.0, 1.0), (12, 200.0, 1.0), (12, 10000.0, 1.0),
    (15, 0.0, 0.050000000000000114), (15, 0.05, 0.05200745296956445), (15, 0.3, 0.1246978431422212),
    (15, 0.8, 0.5617848517410409), (15, 1.5, 0.977431889912583), (15, 3.0, 0.9999999986908902),
    (15, 5.0, 1.0), (15, 10.0, 1.0), (15, 20.0, 1.0),
    (15, 50.0, 1.0), (15, 200.0, 1.0), (15, 10000.0, 1.0),
    (30, 0.0, 0.050000000000000044), (30, 0.05, 0.05416591904029569), (30, 0.3, 0.2078517717755501),
    (30, 0.8, 0.8614225160229566), (30, 1.5, 0.9999119865087325), (30, 3.0, 1.0),
    (30, 5.0, 1.0), (30, 10.0, 1.0), (30, 20.0, 1.0),
    (30, 50.0, 1.0), (30, 200.0, 1.0), (30, 10000.0, 1.0),
    (60, 0.0, 0.050000000003672884), (60, 0.05, 0.05849506454806455), (60, 0.3, 0.37080224565565734),
    (60, 0.8, 0.9914811397005735), (60, 1.5, 0.9999999996949787), (60, 3.0, 1.0),
    (60, 5.0, 1.0), (60, 10.0, 1.0), (60, 20.0, 1.0),
    (60, 50.0, 1.0), (60, 200.0, 1.0), (60, 10000.0, 1.0),
    (200, 0.0, 0.050000000000008545), (200, 0.05, 0.07895538929265353), (200, 0.3, 0.8491491166340878),
    (200, 0.8, 0.9999999991313159), (200, 1.5, 1.0), (200, 3.0, 1.0),
    (200, 5.0, 1.0), (200, 10.0, 1.0), (200, 20.0, 1.0),
    (200, 50.0, 1.0), (200, 200.0, 1.0), (200, 10000.0, 1.0),
    (6000, 0.0, 0.05000000000000003), (6000, 0.05, 0.7818434105536554), (6000, 0.3, 1.0),
    (6000, 0.8, 1.0), (6000, 1.5, 1.0), (6000, 3.0, 1.0),
    (6000, 5.0, 1.0), (6000, 10.0, 1.0), (6000, 20.0, 1.0),
    (6000, 50.0, 1.0), (6000, 200.0, 1.0), (6000, 10000.0, 1.0),
]
NEEDED_BEFORE = [
    (0.05, None), (0.1, None), (0.13, 930), (0.2, 394), (0.3, 176), (0.5, 64),
    (0.8, 26), (1, 17), (1.5, 9), (2, 6), (3, 4), (5, 3),
    (8, 2), (40, 2),
]
DETECT_BEFORE = [
    (2, 5.65348926613171), (3, 3.0708922663636935), (4, 2.380754213271196),
    (6, 1.7955409206039807), (8, 1.506634227876229), (12, 1.1968119137532263),
    (15, 1.0597995839073995), (30, 0.7356210695976689), (60, 0.5157065593864604),
    (200, 0.28083645028758264), (6000, 0.051153746042725),
]


def test_S2_power_values_do_not_move():
    bad = [(n, d, ps._power_two_sample(d, n), want) for n, d, want in POWER_BEFORE
           if not abs(ps._power_two_sample(d, n) - want) <= 1e-9]
    assert not bad, bad
    assert [(d, ps.plates_needed(d)) for d, _ in NEEDED_BEFORE] == NEEDED_BEFORE
    for n, want in DETECT_BEFORE:
        assert ps.detectable_effect(n) == pytest.approx(want, rel=1e-9), n


def test_S2_a_finite_but_wrong_nct_is_not_believed(monkeypatch):
    """A SciPy whose nct returns a finite wrong number used to pass the guard."""
    monkeypatch.setattr(st.nct, "sf", lambda *a, **k: 0.3)
    monkeypatch.setattr(st.nct, "cdf", lambda *a, **k: 0.0)
    for n, d, want in POWER_BEFORE:
        assert ps._power_two_sample(d, n) == pytest.approx(want, abs=1e-9), (n, d)


# --------------------------------------------------------------------------- SCI-S1: the name of the interval
@pytest.mark.parametrize("plates,approx", [(8, True), (10, True), (12, True), (19, True), (20, False), (30, False)])
def test_S1_median_bootstrap_is_approximate_below_20_plates(plates, approx):
    o = ps._plot_opts(dict(ps.DEFAULTS, center="median", error="ci95"))
    fs = ps.figure_sentence(o, True, [plates, plates + 3])
    what = ps._what_values("median", "ci95", True, "replicate", plates)
    assert ("approximate (too narrow with fewer than about 20 plates" in fs) is approx, fs
    assert ("95 % CI of the median (plates resampled" in fs) is not approx, fs
    assert ("approximate, too narrow with fewer than about 20 plates" in what) is approx, what


# --------------------------------------------------------------------------- SEC-S8: no exec of _version.py
def test_S8_a_planted_version_file_is_not_run(tmp_path):
    """The layout of a synced copy: <folder>/_version.py + plaque_size_tool.py, <folder>/plaque_stats/."""
    pkg = tmp_path / "plaque_stats"
    pkg.mkdir()
    for n in ("plaque_stats.py", "legend_key.py"):
        shutil.copy(os.path.join(APP, n), str(pkg / n))
    marker = tmp_path / "ran.txt"
    (tmp_path / "plaque_size_tool.py").write_text("")
    (tmp_path / "_version.py").write_text("open(%r, 'w').write('ran')\n__version__ = \"9.8.7\"\n" % str(marker))
    r = subprocess.run([sys.executable, "-B", "-c", "import plaque_stats as p; print(p._toolkit_version())"],
                       cwd=str(pkg), capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, PYTHONPATH=""))
    assert r.returncode == 0, r.stderr
    assert not marker.exists()
    assert r.stdout.strip() == "Plaque Toolkit 9.8.7"


def test_S8_version_in_the_toolkit_is_unchanged():
    with open(os.path.join(ROOT, "_version.py"), encoding="utf-8") as fh:
        want = fh.read().split('__version__ = "')[1].split('"')[0]
    assert ps._toolkit_version() == "Plaque Toolkit " + want
