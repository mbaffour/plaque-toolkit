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


# ------------------------------------------- packaging-3: the statistics and labelling launchers
# Read by cmd.exe's rules, not run: NOT VERIFIED ON WINDOWS.
HELPER = "plaque_stats/find_stats_python.bat"
STATS_LAUNCHERS = {              # launcher -> the program it starts
    "plaque_stats/Run Analysis App.bat": "plaque_stats/app_py.py",
    "plaque_stats/Run CLI (example).bat": "plaque_stats/plaque_stats.py",
    "plaque_stats/Make Example + Template Data.bat": "plaque_stats/plaque_stats.py",
    "plaque_stats/agreement/Run Agreement (tool vs manual).bat": "plaque_stats/agreement/agreement.py",
    "plaque_stats/agreement/Run Agreement App (browser).bat": "plaque_stats/agreement/app_py.py",
    "labelling/Import Fiji labels.bat": "summarize_plates.py",       # both labelling tools reach
    "labelling/Ingest labels into training store.bat": "summarize_plates.py",   # it via label_store
}


def _code_lines(rel):
    return [x.strip() for x in _read(rel).splitlines()
            if x.strip() and not x.strip().lower().startswith("rem ")]


@pytest.mark.parametrize("rel", sorted(STATS_LAUNCHERS))
def test_stats_launchers_ask_the_helper_for_what_their_program_imports(rel):
    lines = _code_lines(rel)
    (i,) = [k for k, x in enumerate(lines) if "find_stats_python.bat" in x]
    path, needs = re.match(r'call "%~dp0([^"]+)" "([a-z,]+)"$', lines[i]).groups()
    target = os.path.normpath(os.path.join(ROOT, os.path.dirname(rel), path.replace("\\", os.sep)))
    assert target == os.path.join(ROOT, *HELPER.split("/")) and os.path.isfile(target)
    assert lines[i + 1:i + 5] == ["if not defined PYCMD (", "pause", "exit /b 1", ")"]
    assert min(k for k, x in enumerate(lines) if "%PYCMD%" in x) > i
    assert not any("plaqueapp" in x for x in lines)         # no launcher settles on one name itself
    top = ast.parse(_read(STATS_LAUNCHERS[rel])).body
    imported = {a.name.split(".")[0] for n in top if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module.split(".")[0] for n in top if isinstance(n, ast.ImportFrom) and n.module}
    third_party = imported & {"pandas", "scipy", "matplotlib", "shiny"}
    assert third_party and third_party <= set(needs.split(","))


def test_stats_python_helper_tries_each_place_in_order_and_tests_it():
    text = "\n".join(_code_lines(HELPER))
    order = ['if exist "%PLAQUE_PY%" set PYCMD="%PLAQUE_PY%"',
             "for %%E in (plaqueapp plaque) do for %%B in (",
             "for %%C in (conda mamba) do for %%E in (plaqueapp plaque) do call :pt_try_conda",
             'call :pt_try_path "py -3" py', 'call :pt_try_path "python" python',
             "*** No Python with the packages this needs was found"]
    where = [text.index(x) for x in order]
    assert where == sorted(where)
    # every candidate must import the packages before it is chosen; none is taken on its name
    assert text.count('-c "import %PT_NEEDS%"') == 3
    assert text.count('if "%errorlevel%"=="0" set') == 3
    # conda is usually conda.bat: started without "call" it never returns to the launcher
    assert "call %1 run" in text and 'set "PYCMD=call %1 run' in text
    # the environment it names is the one environment.yml creates
    assert "\nname: plaque\n" in _read("environment.yml")
    assert "conda run -n plaque python -m pip install -r" in text


def test_environment_yml_has_every_package_the_launchers_ask_for():
    """The launchers name the environment that environment.yml creates: without shiny in it, the two
    browser apps stopped on the documented setup and printed a pip command. The file is read; the
    environment itself was not built."""
    listed = dict(re.findall(r"(?m)^      - ([A-Za-z][\w-]*)([<>=][^\s#]*)", _read("environment.yml")))
    asked = {}
    for rel in STATS_LAUNCHERS:
        (names,) = re.findall(r'find_stats_python\.bat" "([a-z,]+)"', _read(rel))
        asked[rel] = names.split(",")
    assert sum("shiny" in v for v in asked.values()) == 2       # the two browser launchers
    missing = {rel: [n for n in v if n not in listed] for rel, v in asked.items()}
    assert {rel: v for rel, v in missing.items() if v} == {}
    # the same floor as the plaque-stats package's own "app" extra
    assert listed["shiny"] == ">=1.0" and '"shiny>=1.0"' in _read("plaque_stats/pyproject.toml")


def _bats():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not d.startswith((".", "_research")) and d != "dist"]
        for f in sorted(files):
            if f.lower().endswith(".bat"):
                yield os.path.relpath(os.path.join(base, f), ROOT)


def _paren_faults(lines):
    """An unquoted, unescaped ) in an `echo` inside a ( block ) ends the block early: cmd.exe
    then stops the whole file with "... was unexpected at this time", even when the block's
    condition is false."""
    depth, faults = 0, []
    for line in lines:
        s = line.strip()
        if s.lower().startswith("rem"):
            continue
        plain = re.sub(r"\^.", "", re.sub(r'"[^"]*"?', "", s))
        if s.lower().lstrip("@").startswith("echo"):
            if depth and ")" in plain:
                faults.append(s)
        else:
            depth += plain.count("(") - plain.count(")")
    return faults if depth == 0 else faults + ["blocks do not balance"]


def test_no_batch_message_closes_its_block_early():
    assert _paren_faults(["if errorlevel 1 (", "echo a (b).", ")"]) == ["echo a (b)."]
    assert {rel: _paren_faults(_read(rel).splitlines()) for rel in _bats()
            if _paren_faults(_read(rel).splitlines())} == {}


def test_batch_jumps_go_to_labels_that_exist():
    for rel in _bats():
        lines = _code_lines(rel)
        labels = {x[1:].split()[0].lower() for x in lines if x.startswith(":")} | {"eof"}
        used = {m.lower() for x in lines for m in re.findall(r"(?i)\bgoto\s+:?(\w+)", x)}
        used |= {m.lower() for x in lines for m in re.findall(r"(?i)\bcall\s+:(\w+)", x)}
        assert used <= labels, rel


# ----------------------------------------------------- packaging-8: Windows PowerShell 5.1 syntax
def test_powershell_scripts_use_no_powershell_7_operator():
    """The README calls `powershell` (5.1). `?.`, `?[`, `??`, `&&` and `||` exist only in 7 and make
    5.1 refuse the whole file. NOT VERIFIED ON WINDOWS: there is no PowerShell here."""
    scripts = [os.path.relpath(os.path.join(base, f), ROOT)
               for base, dirs, files in os.walk(os.path.join(ROOT, "plaque_stats"))
               for f in files if f.endswith(".ps1")]
    assert "plaque_stats/build_exe/build_app.ps1" in [s.replace(os.sep, "/") for s in scripts]
    for rel in scripts:
        for line in _read(rel).splitlines():
            code = "" if line.strip().startswith("#") else re.sub(r"\"[^\"]*\"|'[^']*'", "''", line)
            assert not [op for op in ("?.", "?[", "??", "&&", "||") if op in code], (rel, line)
    build = _read("plaque_stats/build_exe/build_app.ps1")
    # single quotes: in double quotes PowerShell would print the variable's value, which is empty here
    assert "throw 'No Python interpreter found. Set $env:PLAQUE_PY to your python.exe.'" in build
    assert build.isascii()             # 5.1 reads a file without a BOM in the Windows code page


# --------------------------------------------------------- packaging-9: any installed R version
def test_r_launcher_takes_the_newest_installed_r_then_the_path():
    """NOT VERIFIED ON WINDOWS: read, not run."""
    lines = _code_lines("plaque_stats/Run R App.bat")
    text = "\n".join(lines)
    search = [x for x in lines if x.startswith("for /d")]
    assert search == ['for /d %%R in ("%ProgramFiles%\\R\\R-*" "%ProgramFiles(x86)%\\R\\R-*") '
                      'do call :newer "%%~R"']
    assert text.index("for /d") < text.index("R-4.5.0") < text.index("where Rscript") < text.index("*** R was not found")
    new = lines[lines.index(":newer"):]
    assert new[1] == 'if not exist "%~1\\bin\\Rscript.exe" exit /b 0'
    # three digits for the major and the minor number: 4.10 is newer than 4.9
    assert 'set "RVER=%RMAJ:~-3%.%RMIN:~-3%.%RPAT%"' in new
    assert 'if defined RBEST if "%RVER%" LEQ "%RBEST%" exit /b 0' in new
    assert lines[lines.index(":newer") - 1] == "goto :eof"             # never fallen into


def test_r_launcher_lets_the_user_choose_the_r_and_says_which_one_it_used():
    """R packages belong to one R version: the newest R may lack what an older one has.
    NOT VERIFIED ON WINDOWS: read, not run."""
    rel = "plaque_stats/Run R App.bat"
    raw = [x.strip() for x in _read(rel).splitlines() if x.strip()]
    header = raw[:next(i for i, x in enumerate(raw) if x.startswith("echo "))]
    assert any(x.startswith("rem ") and "PLAQUE_RSCRIPT" in x for x in header)
    lines = _code_lines(rel)
    # the user's choice comes first, and ends the search
    i = lines.index('if defined PLAQUE_RSCRIPT if exist "%PLAQUE_RSCRIPT%" set "RSCRIPT=%PLAQUE_RSCRIPT%"')
    assert lines[i - 1] == 'set "RSCRIPT="' and lines[i + 1] == "if defined RSCRIPT goto :haveR"
    assert lines[i + 2].startswith("if defined PLAQUE_RSCRIPT echo ") and '"%PLAQUE_RSCRIPT%"' in lines[i + 2]
    assert i + 2 < next(k for k, x in enumerate(lines) if x.startswith("for /d"))
    # the message after an error: which R, its version, and the variable's name
    j = lines.index("if errorlevel 1 (")
    assert lines[j - 1].startswith('"%RSCRIPT%" -e ')
    block = lines[j + 1:lines.index(")", j)]
    assert any(x.startswith("echo ") and '"%RSCRIPT%"' in x for x in block)
    assert '"%RSCRIPT%" --version' in block
    assert any('setx PLAQUE_RSCRIPT "' in x and "Rscript.exe" in x for x in block)


# --------------------------------------------------- packaging-x2: what the macOS build needs
def _asks_for_the_workflows_packages(out):
    """The printed pip lines name the packages the macOS workflow installs, numpy<2 last."""
    flow = _read(".github/workflows/build-macos.yml")
    asked = flow[flow.index("pip install pyinstaller"):flow.index("# Pin numpy<2")]
    for name in re.findall(r"[A-Za-z][\w-]+", asked.replace("pip install", "")):
        assert name in out, name
    assert out.index("ultralytics\n") < out.index("pip install 'numpy<2'")


@needs_bash
@pytest.mark.parametrize("env_name", ["plaqueapp", "mine"])
@pytest.mark.parametrize("have_conda", [False, True])
def test_macos_build_without_its_environment_says_how_to_create_it(tmp_path, have_conda, env_name):
    """No conda, or a conda that has no such environment. Never with -y: conda then deletes an
    environment of that name without asking (found by the verifier of the first round)."""
    if have_conda:
        _executable(tmp_path / "bin" / "conda", "#!/bin/sh\nexit 1\n")
    elif any(shutil.which(c, path="/usr/bin:/bin") for c in ("conda", "mamba", "micromamba")):
        pytest.skip("conda is in the system folders")
    r = _run_build_macos(tmp_path, {} if env_name == "plaqueapp" else {"PLAQUE_ENV": env_name})
    assert r.returncode == 1 and not (tmp_path / "dist").exists()
    assert ("there is no environment '%s'" % env_name if have_conda else "no conda/mamba found") in r.stdout
    assert ("leave the first line out if you already have" in r.stdout) == (not have_conda)
    assert "conda env create" not in r.stdout and "environment.yml does not create" in r.stdout
    assert "    conda create -n %s python=3.11\n" % env_name in r.stdout
    assert not re.search(r"(^|\s)(-y|--yes)\b", r.stdout)
    _asks_for_the_workflows_packages(r.stdout)


@needs_bash
@pytest.mark.parametrize("env_name", ["plaqueapp", "plaque"])
def test_macos_build_never_says_to_create_an_environment_that_exists(tmp_path, env_name):
    """A conda whose environment is there but has no PyInstaller: only what to install into it."""
    _executable(tmp_path / "bin" / "conda",
                '#!/bin/sh\necho "$*" >> "%s"\n[ "$1 $2 $3" = "run -n %s" ] || exit 1\n'
                'case "$*" in *PyInstaller*|*pyinstaller*) exit 1;; esac\nexit 0\n'
                % (tmp_path / "calls", env_name))
    r = _run_build_macos(tmp_path, {"PLAQUE_ENV": env_name})
    assert r.returncode == 1 and not (tmp_path / "dist").exists()
    assert "ERROR: the environment '%s' has no PyInstaller" % env_name in r.stdout
    assert "create" not in r.stdout and "there is no environment" not in r.stdout
    assert not re.search(r"(^|\s)(-y|--yes)\b", r.stdout)
    assert "    conda run -n %s python -m pip install pyinstaller " % env_name in r.stdout
    _asks_for_the_workflows_packages(r.stdout)
    # the script itself only looks: every conda call it makes is a "run"
    assert all(x.startswith("run -n ") for x in (tmp_path / "calls").read_text().splitlines())


# --------------------------------------------------------------- packaging-10: wording and licence
def test_plaque_stats_package_folder_holds_the_toolkits_licence():
    """setuptools takes LICENSE from the project folder by itself, unless license-files is set."""
    assert _read("plaque_stats/LICENSE") == _read("LICENSE")
    keys = [x.split("=")[0].strip() for x in _read("plaque_stats/pyproject.toml").splitlines()
            if "=" in x and not x.lstrip().startswith("#")]
    assert "license-files" not in keys


def test_original_tool_launcher_states_the_documented_difference():
    text = _read("Original Plaque Size Tool (1 plate).bat")
    assert "0.04" not in text and "up to 0.5 mm" in text and "docs\\UPSTREAM_EXACT.md" in text
    assert "**0.5 mm**" in _read("docs/UPSTREAM_EXACT.md")
    assert '-p %PLATE% %SMALL% --published' in text            # what it runs is unchanged
