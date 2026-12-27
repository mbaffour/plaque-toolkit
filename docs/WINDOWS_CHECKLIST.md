# Windows checklist (before a release)

In December 2026 the Windows launchers of the statistics, agreement and labelling tools, the R
launcher, three build files and the `plaque-stats` package files were changed on a Mac. **None of
them has been run on Windows.** They were read, traced by hand and checked as text only. This page
lists what a person with a Windows PC should run before the next release, and two older suspicions
about the main launchers that can only be settled on Windows.

Do the checks on a checkout of the branch, in this order. Tick a line only after you have seen it.

## Environment

- [ ] `conda env create -f environment.yml` finishes; then
      `conda run -n plaque python -c "import shiny, scipy, pandas, matplotlib, PySide6"` prints nothing.
      (An environment made before 27 December 2026 has no `shiny`:
      `conda env update -n plaque -f environment.yml`.)

## Statistics and agreement launchers

All of these call the new `plaque_stats\find_stats_python.bat`.

- [ ] With only the `plaque` environment, each launcher below prints
      `Using Python: ...\envs\plaque\python.exe`.
- [ ] With conda on the PATH and the environment outside the usual folders, it prints
      `call conda run ...`, and the launcher still reaches "Press any key".
- [ ] On a PC without conda, after `py -3 -m pip install -r plaque_stats\requirements.txt`, it prints `py -3`.
- [ ] With no usable Python, it shows one message with the commands to run, then "Press any key".
- [ ] `plaque_stats\Run Analysis App.bat`: the browser opens on port 8000.
- [ ] `plaque_stats\agreement\Run Agreement App (browser).bat`: the browser opens on port 8010.
- [ ] `plaque_stats\Run CLI (example).bat`: writes `results` and opens the folder.
- [ ] `plaque_stats\Make Example + Template Data.bat`: ends without "... was unexpected at this time".
- [ ] `plaque_stats\agreement\Run Agreement (tool vs manual).bat`: the same, and its results folder opens.
- [ ] `labelling\Import Fiji labels.bat` and `labelling\Ingest labels into training store.bat`:
      drop a labels file on each; it is read and the window waits.

## R launcher (`plaque_stats\Run R App.bat`)

- [ ] Two R versions installed, no variable set: "Using Rscript:" shows the newer one.
- [ ] After `setx PLAQUE_RSCRIPT "C:\Program Files\R\R-<older>\bin\Rscript.exe"`, started again from
      Explorer: it shows the older one. (To undo: `setx PLAQUE_RSCRIPT ""`.)
- [ ] The variable set to a path that does not exist: it says so and uses the newest R.
- [ ] With an R that lacks a package (for example ggpubr): the message shows the R path, its
      version and the `setx` line, and the window waits.
- [ ] An empty folder `C:\Program Files\R\R-9.9.9` (needs administrator rights) is ignored.

R keeps its packages per minor version, so the newest R on a PC may lack packages an older R has.
That is what `PLAQUE_RSCRIPT` is for.

## Builds

- [ ] `build\plaque_app_onedir.spec` (Light): build it, start the app, load a plate, run Measure and
      save a figure as SVG, PDF and EPS; Compare shows 4 figures with their legend keys.
- [ ] `build\plaque_app.spec` (one file): the same with the single .exe.
- [ ] Both specs now collect every matplotlib backend, the Tk one included. Look for Tcl/Tk
      (`tcl*`, `tk*`, `_tkinter`) in the built folder and note the size against the last release.
- [ ] `plaque_stats\build_exe\build_app.ps1`: in Windows PowerShell 5.1, from the toolkit folder,
      `$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile("$PWD\plaque_stats\build_exe\build_app.ps1",[ref]$null,[ref]$e); $e.Count`
      prints 0; then run the README's build command.
- [ ] `py -3 -m pip wheel --no-deps .\plaque_stats` gives a wheel that holds
      `dist-info/licenses/LICENSE` (seen on macOS).
- [ ] `Original Plaque Size Tool (1 plate).bat` (a comment changed): drop one photo; it measures as before.

## Two older suspicions about the main launchers (not changed; found by reading)

**1. A launcher may stop after the first dropped photo.** `find_python.bat` stores
`conda run --no-capture-output -n plaque python` in `PYCMD`, and the launchers run it without
`call`. If `conda` on the PATH is `conda.bat` (not `Scripts\conda.exe`), a .bat started from a .bat
without `call` does not come back. It needs all of: `PLAQUE_PY` not set, no `envs\plaque\python.exe`
in the usual folders, and `conda` resolving to `conda.bat`. A standard install with the environment
in the usual folder is not affected.

- [ ] Move the environment out of the usual folders (or use a conda installed elsewhere), confirm
      that the first line of `where conda` ends in `conda.bat`, then drop two photos on
      `Measure Plaques.bat`. If only the first is measured and the window closes, the fault is real;
      the fix is to test the environment and store `call conda run ...` in `PYCMD`.

**2. A dropped file whose name contains `&`.** The launchers quote the dropped name, but Windows
splits the command line at `&` before the launcher starts when no part of the path has a space.

- [ ] Make `C:\ptt` with a harmless photo named `a&calc&b.jpg`. Drag it onto `Measure Plaques.bat`,
      answer the questions and let the window finish. If Calculator opens afterwards, the answer is
      yes. Control: the same file in `C:\pt t` (with a space) must not open it.

Until these two are checked, treat both as possible.
