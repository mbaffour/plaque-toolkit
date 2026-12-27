"""Lane pack5 (December 2026): app specs, launchers, setup scripts and package metadata.

Nothing here builds an app or runs a .bat (CI is Linux): the specs are read as Python syntax, the
batch files by cmd.exe's own rules, and build_macos.sh is run in a temporary folder with stand-ins
for uname, conda and PyInstaller.
"""
import ast
import os
import re
import shutil
import stat
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


# ---------------------------------------------------------------- packaging-1: matplotlib backends
APP_SPECS = ["build/plaque_app.spec", "build/plaque_app_onedir.spec", "build/plaque_app_full.spec",
             "build/plaque_app_macos.spec"]
WEB_SPECS = ["plaque_stats/build_exe/plaque_stats_app.spec",
             "plaque_stats/agreement/build_exe/agreement_app.spec"]


@pytest.mark.parametrize("rel", APP_SPECS)
def test_app_specs_collect_every_matplotlib_backend(rel):
    """`hiddenimports += collect_submodules("matplotlib.backends")`, as code and not in a comment."""
    added = [ast.unparse(n.value) if hasattr(ast, "unparse") else ast.dump(n.value)
             for n in ast.parse(_read(rel)).body
             if isinstance(n, ast.AugAssign) and getattr(n.target, "id", "") == "hiddenimports"]
    assert any("collect_submodules" in a and "matplotlib.backends" in a
               and "backend_qtagg" not in a for a in added), rel


@pytest.mark.parametrize("rel", WEB_SPECS)
def test_web_app_specs_name_the_backends_of_the_formats_they_offer(rel):
    """The two browser apps save PNG, SVG and PDF only (no EPS): those three backends are named."""
    names = {n.value for n in ast.walk(ast.parse(_read(rel)))
             if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert {"matplotlib.backends.backend_" + b for b in ("agg", "svg", "pdf")} <= names


def _executable(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


def _run_build_macos(tmp_path, env):
    """build_macos.sh in a temporary folder on a pretend Mac, with only `env` added to a bare one."""
    shutil.copy(os.path.join(ROOT, "build_macos.sh"), str(tmp_path / "build_macos.sh"))
    _executable(tmp_path / "bin" / "uname", "#!/bin/sh\necho Darwin\n")
    base = {"PATH": "%s:/usr/bin:/bin" % (tmp_path / "bin"), "HOME": str(tmp_path)}
    base.update(env)
    return subprocess.run(["bash", str(tmp_path / "build_macos.sh"), "--no-dmg"], env=base,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                          timeout=120)


needs_bash = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="needs bash")


@needs_bash
@pytest.mark.parametrize("uitest_rc", [0, 1])
def test_macos_build_stops_when_the_app_cannot_export(tmp_path, uitest_rc):
    """A stand-in app that passes --smoke and --precise-smoke: --uitest alone decides the build."""
    app = tmp_path / "app_stub"
    _executable(app, '#!/bin/sh\necho "RAN $1"\n[ "$1" = --uitest ] && exit %d\n'
                     'echo "PRECISE_SMOKE OK"\nexit 0\n' % uitest_rc)
    _executable(tmp_path / "py", '#!/bin/sh\n[ "$1" = -c ] && exit 0\n'
                'd="dist/Plaque Toolkit.app/Contents/MacOS"\nmkdir -p "$d"\n'
                'cp "%s" "$d/Plaque Toolkit"\n' % app)
    r = _run_build_macos(tmp_path, {"PLAQUE_PY": str(tmp_path / "py")})
    assert "RAN --smoke" in r.stdout and "RAN --uitest" in r.stdout, r.stdout
    assert (r.returncode == 0) == (uitest_rc == 0), r.stdout
    assert ("ERROR: frozen --uitest failed" in r.stdout) == (uitest_rc != 0)


# ------------------------------------------------------------- packaging-2: scripts are executable
def _git_modes():
    if not shutil.which("git") or not os.path.exists(os.path.join(ROOT, ".git")):
        pytest.skip("not a git checkout")
    out = subprocess.run(["git", "ls-files", "-s", "-z"], cwd=ROOT, stdout=subprocess.PIPE)
    if out.returncode:
        pytest.skip("git cannot read this checkout")
    rows = [r.split("\t", 1) for r in out.stdout.decode("utf-8").split("\0") if r]
    return {path: meta.split()[0] for meta, path in rows}


def test_mac_and_linux_scripts_are_executable_in_git():
    """README and INSTALL say to double-click or run these: mode 100644 is "permission denied"."""
    modes = _git_modes()
    scripts = {p: m for p, m in modes.items() if p.endswith((".sh", ".command"))}
    assert {"Plaque Toolkit.command", "Plaque Toolkit.sh", "setup.command", "setup.sh",
            "build_macos.sh"} <= set(scripts)
    assert {p: m for p, m in scripts.items() if m != "100755"} == {}
    for p in scripts:
        assert _read(p).startswith("#!"), p
