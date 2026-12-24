"""L12 lane analyze3: the statistics engine draws without pyplot, the desktop ZIP needs no
attribute swapping, and one definition of the journal figure sizes.

Synthetic inputs with a fixed seed and the shipped example only."""
import contextlib
import functools
import io
import os
import subprocess
import sys
import threading

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import matplotlib
import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from plaque_stats import plaque_stats as ps  # noqa: E402

EXAMPLE = os.path.join(ROOT, "plaque_stats", "example_data_long.csv")


def _wide():
    """The shipped example as group / replicate / diameter_mm."""
    ex = pd.read_csv(EXAMPLE)
    return ex.rename(columns={"value": "diameter_mm"}).drop(columns="metric")


def _grouped():
    rng = np.random.default_rng(3)
    rows = []
    for g, m in (("P1", 1.0), ("P2", 1.5)):
        for sub, k in (("hostA", 0.0), ("hostB", 0.4)):
            for rep in ("1", "2", "3"):
                rows += [(g, sub, rep, round(float(v), 3)) for v in rng.normal(m + k, 0.1, 12)]
    return pd.DataFrame(rows, columns=["group", "subgroup", "replicate", "diameter_mm"])


def _run(df, out, **extra):
    args = dict(data=df.copy(), value="diameter_mm", out=str(out), dpi=80, formats=["png", "svg"])
    args.update(extra)
    with contextlib.redirect_stdout(io.StringIO()):
        return ps.run(args)


def _no_pyplot(monkeypatch):
    import matplotlib.pyplot as plt

    def used(*a, **k):
        raise AssertionError("the engine used pyplot")
    for name in ("figure", "subplots", "close", "gcf", "gca"):
        monkeypatch.setattr(plt, name, used)
    return plt


# --------------------------------------------------------------------------- 1: no pyplot
@pytest.mark.parametrize("grouped", [False, True])
def test_the_engine_draws_without_pyplot(monkeypatch, tmp_path, grouped):
    plt = _no_pyplot(monkeypatch)
    before = plt.get_fignums()
    extra = dict(subgroup="subgroup", control="hostA") if grouped else {}
    _run(_grouped() if grouped else _wide(), tmp_path, **extra)
    assert plt.get_fignums() == before
    stem = "grouped_diameter_mm" if grouped else "violin_diameter_mm"
    names = os.listdir(tmp_path)
    assert {stem + ".png", stem + ".svg", stem + "_legend_key.png"} <= set(names)
    if not grouped:                                                     # the two table images too
        assert {"stats_table_diameter_mm.png", "pairwise_table_diameter_mm.png"} <= set(names)


def test_figures_drawn_in_two_threads_are_the_same_as_drawn_one_at_a_time(monkeypatch, tmp_path):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    monkeypatch.setitem(matplotlib.rcParams, "svg.hashsalt", "x")
    df = _wide()
    order = list(dict.fromkeys(df["group"]))
    _, posthoc, _, _ = ps.run_stats(df.rename(columns={"diameter_mm": "value"}), order, "auto", "auto")
    tidy = df.rename(columns={"diameter_mm": "value"})

    def png():
        fig = ps.plot_violin(tidy, order, dict(ps.DEFAULTS), "diameter_mm", posthoc)
        assert type(fig.canvas).__name__ == "FigureCanvasAgg" and fig.canvas.manager is None
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=80)
        return buf.getvalue()
    alone = png()
    made = []
    threads = [threading.Thread(target=lambda: made.append(png())) for _ in range(2)]
    # rc_context is process-wide, so the threads take turns; no pyplot state is shared
    for t in threads:
        t.start()
        t.join()
    assert made == [alone, alone]


# --------------------------------------------------------------------------- 2: no swapping
def test_importing_and_running_the_engine_never_imports_pyplot(tmp_path):
    code = ("import sys; sys.path.insert(0, %r); import plaque_stats as ps; "
            "ps.run(dict(data=%r, value='diameter_mm', group='group', out=%r, dpi=60, formats=['png','pdf','svg'])); "
            "print('pyplot' if 'matplotlib.pyplot' in sys.modules else 'no pyplot')"
            % (os.path.join(ROOT, "plaque_stats"), EXAMPLE, str(tmp_path)))
    out = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip().splitlines()[-1] == "no pyplot"


@pytest.mark.parametrize("grouped", [False, True])
def test_run_takes_computed_statistics_a_figure_and_a_save_rule(monkeypatch, tmp_path, grouped):
    df = (_grouped() if grouped else _wide()).rename(columns={"diameter_mm": "value"})
    name = "grouped_stats" if grouped else "run_stats"
    real, calls = getattr(ps, name), []
    monkeypatch.setattr(ps, name, functools.wraps(real)(lambda *a, **k: (calls.append(1), real(*a, **k))[1]))
    order = list(dict.fromkeys(df["group"]))
    if grouped:
        computed = ps.Computed(ps.grouped_stats, df, order, ["hostA", "hostB"], "hostA", "auto",
                               unit="auto", return_info=True)
        args = dict(value="value", subgroup="subgroup", control="hostA")
    else:
        computed = ps.Computed(ps.run_stats, df, order, "auto", "auto")
        args = dict(value="value")
    calls.clear()
    drawn, saved = [], []

    def draw():
        fig, ax = ps._new_figure((2.0, 2.0))
        drawn.append(fig)
        return fig

    def save(fig, base, a):
        saved.append(fig)
        fig.savefig(base + ".png", dpi=a["dpi"])

    def go(out, **kw):
        with contextlib.redirect_stdout(io.StringIO()):
            return ps.run(dict(args, data=df.copy(), out=str(out), dpi=50, formats=["png"],
                               legend_key=False), **kw)
    res = go(tmp_path / "a", computed=computed, draw=draw, save_figure=save)
    assert calls == [] and saved == drawn and len(drawn) == 1
    assert res["figure_size_in_final"] == [2.0, 2.0]                     # the hook's file was read
    go(tmp_path / "b", computed=computed)
    assert calls == []
    # the same tables as computed afresh
    go(tmp_path / "c")
    assert calls == [1]
    for n in os.listdir(tmp_path / "c"):
        if n.endswith(".csv"):
            assert (tmp_path / "c" / n).read_bytes() == (tmp_path / "b" / n).read_bytes(), n
    # other data than the statistics were made for: they are computed again, not reused
    df.loc[0, "value"] += 0.5
    go(tmp_path / "d", computed=computed)
    assert calls == [1, 1]
    with pytest.raises(TypeError):
        ps.run(dict(args, data=df, out=str(tmp_path / "e")), computed)   # keyword only


def test_the_desktop_zip_swaps_no_engine_attribute():
    from app import study_jobs
    for gone in ("off_pyplot", "replaced", "_ThreadPlt", "Computed"):
        assert not hasattr(study_jobs, gone), gone
    src = open(os.path.join(ROOT, "app", "study_tab.py"), encoding="utf-8").read()
    assert "setattr(ps" not in src and "study_jobs.replaced" not in src
