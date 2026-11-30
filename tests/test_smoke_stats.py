"""`plaque_app.py --smoke` also runs one statistics analysis and one agreement computation, and
fails when either errors (the frozen macOS app's build gate then proves the statistics stack
works inside the bundle; CI 2026-11, after SciPy 1.17 broke every analysis unnoticed)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

pytest.importorskip("cv2")
from app import engine_api  # noqa: E402


def test_smoke_stats_and_agreement_run():
    assert "p = " in engine_api._smoke_stats()
    assert "ICC" in engine_api._smoke_agreement()


@pytest.mark.parametrize("first", ["flat", "package"])
def test_smoke_stats_whichever_way_the_engine_was_imported_first(first):
    """CI 2026-11: with the engine FILE already imported as the top-level module 'plaque_stats'
    (tests and the standalone app put plaque_stats/ on sys.path), `from plaque_stats import
    plaque_stats` raised ImportError and the smoke failed. A fresh interpreter for each order."""
    import subprocess
    pre = ("sys.path.insert(0, os.path.join(ROOT, 'plaque_stats')); import plaque_stats; "
           "assert hasattr(plaque_stats, 'run_stats')" if first == "flat" else
           "from plaque_stats import plaque_stats")
    code = ("import os, sys; ROOT = %r; sys.path.insert(0, ROOT); %s; "
            "from app import engine_api; print(engine_api._smoke_stats())" % (ROOT, pre))
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                       timeout=300, env={**os.environ, "MPLBACKEND": "Agg"})
    assert r.returncode == 0, r.stderr[-3000:]
    assert "p = " in r.stdout


@pytest.mark.parametrize("which",["_smoke_stats", "_smoke_agreement"])
def test_smoke_fails_when_the_statistics_fail(monkeypatch, capsys, which):
    def boom():
        raise RuntimeError("simulated statistics failure")
    monkeypatch.setattr(engine_api, which, boom)
    assert engine_api.smoke() == 1
    out = capsys.readouterr().out
    assert "simulated statistics failure" in out and "SMOKE FAIL" in out


def _smoke_without_scipy(monkeypatch, capsys, require):
    import importlib.util
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec",
                        lambda name, *a, **k: None if name == "scipy" else real(name, *a, **k))

    def missing():
        raise ImportError("No module named 'scipy'")
    monkeypatch.setattr(engine_api, "_smoke_stats", missing)
    monkeypatch.setattr(engine_api, "_smoke_agreement", missing)
    if require:
        monkeypatch.setenv("PLAQUE_SMOKE_REQUIRE_STATS", "1")
    else:
        monkeypatch.delenv("PLAQUE_SMOKE_REQUIRE_STATS", raising=False)
    code = engine_api.smoke(None)          # the bundled sample images, as --smoke runs it
    return code, capsys.readouterr().out


def test_smoke_reports_statistics_as_absent_on_a_build_without_scipy(monkeypatch, capsys):
    """Release review 2026-11: the Lite / onedir Windows specs exclude SciPy on purpose; their
    smoke must say the statistics are not in the build, not fail."""
    code, out = _smoke_without_scipy(monkeypatch, capsys, require=False)
    assert code == 0, out
    assert out.count("not in this build (SciPy is not bundled)") == 2 and "SMOKE OK" in out


def test_smoke_fails_without_scipy_when_the_build_must_carry_statistics(monkeypatch, capsys):
    """build_macos.sh sets PLAQUE_SMOKE_REQUIRE_STATS=1: there a missing SciPy fails the gate."""
    code, out = _smoke_without_scipy(monkeypatch, capsys, require=True)
    assert code == 1 and "SMOKE FAIL" in out, out
