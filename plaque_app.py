"""Entry point for the unified Plaque Toolkit desktop app.

  python plaque_app.py                  -> launch the GUI
  python plaque_app.py --help | --version
  python plaque_app.py --smoke          -> headless self-test (packaging acceptance gate)
  python plaque_app.py --uitest         -> headless construct-the-GUI self-test
  python plaque_app.py --precise-smoke  -> run the in-process Precise pipeline on the
                                           bundled sample image (self-contained gate)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)   # so `import plaque_size_tool` / `import app...` resolve when frozen

# L12 SEC-S10: ultralytics' documented switches -- no online check, update check or telemetry, and
# no pip auto-install. Set BEFORE ultralytics is first imported; a value you set yourself wins.
os.environ.setdefault("YOLO_OFFLINE", "true")
os.environ.setdefault("YOLO_AUTOINSTALL", "false")


def _precise_smoke(extra=None):
    """Run Precise IN-PROCESS on the bundled sample image and print PRECISE_SMOKE OK/FAIL.

    This is the acceptance gate for the SELF-CONTAINED build: it proves torch +
    ultralytics + the YOLO weights + the classifier all load and run inside the frozen
    exe with no conda env. Exit 0 on success."""
    from app import engine_api
    try:
        from precise.pipeline import torch_inprocess_available
    except Exception as e:
        print("PRECISE_SMOKE FAIL  (cannot import precise.pipeline:", e, ")")
        return 1
    if not torch_inprocess_available():
        print("PRECISE_SMOKE FAIL  (torch/ultralytics not importable in this interpreter)")
        return 1
    img = extra or engine_api.resource_path("sample.tif")
    # Write the gate's outputs to a temp folder: next to sample.tif they landed INSIDE the
    # frozen .app bundle that build_macos.sh then packaged and uploaded (AUDIT-2026-10.md).
    import tempfile
    out_dir = os.environ.get("PLAQUE_SMOKE_OUT") or tempfile.mkdtemp(prefix="precise_smoke_")
    try:
        from precise.pipeline import run_inprocess
        s = run_inprocess(img, plate_mm=100, out_dir=out_dir, clf=True, blob=False)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("PRECISE_SMOKE FAIL  (run_inprocess raised:", e, ")")
        return 1
    # PT-6: this is a BUILD ACCEPTANCE GATE (build_macos.sh fails the build on a
    # non-zero exit, and it is the only Precise check in CI). The old condition was
    # `n >= 0` on a count -- always true -- followed by an unconditional `return 0`,
    # so a build that loaded torch but detected nothing shipped as green.
    # A working Precise engine MUST find plaques on the bundled sample.
    min_n = int(os.environ.get("PRECISE_SMOKE_MIN", "1"))
    n = int(s.get("n_final", 0))
    overlay = s.get("overlay")
    problems = []
    if n < min_n:
        problems.append("n_final=%d < required %d" % (n, min_n))
    if not overlay or not os.path.exists(overlay):
        problems.append("overlay not written (%r)" % overlay)
    ok = not problems
    print("PRECISE_SMOKE", "OK" if ok else "FAIL",
          "| n_final=%d | n_plaqseg=%s | overlay=%s" % (n, s.get("n_plaqseg"), overlay))
    if not ok:
        print("PRECISE_SMOKE FAIL reasons: " + "; ".join(problems))
        print("  The Precise engine loaded but produced nothing usable on the bundled "
              "sample. Do NOT ship this build.")
        return 1
    return 0


USAGE = """Plaque Toolkit desktop app.
usage: plaque_app.py                      open the app
       plaque_app.py --smoke [IMAGE]      self-test without a window
       plaque_app.py --uitest             self-test that builds the window off screen
       plaque_app.py --precise-smoke [IMAGE]  self-test of the Precise engine
       plaque_app.py --help | --version"""

MODES = ("--smoke", "--precise-smoke", "--uitest")
# options Qt itself takes (value follows), still passed through to QApplication
QT_VALUE_OPTIONS = ("-platform", "-style", "-stylesheet", "-geometry")


def _unknown_argument(argv):
    """The first argument the app does not understand, or None. File paths (a photo dropped on
    the program) and macOS's -psn_* are let through as before."""
    skip = False
    for a in argv:
        if skip:
            skip = False
        elif a in QT_VALUE_OPTIONS:
            skip = True
        elif a.startswith("-psn_") or (not a.startswith("-") and os.path.exists(a)):
            continue
        else:
            return a
    return None


def main():
    argv = sys.argv[1:]
    # L12 ROB-F12: answer these BEFORE any GUI import; anything unknown used to open the window
    if "-h" in argv or "--help" in argv:
        print(USAGE)
        return 0
    if "--version" in argv:
        from _version import __version__
        print("Plaque Toolkit " + __version__)
        return 0
    if not (argv and argv[0] in MODES):
        bad = _unknown_argument(argv)
        if bad is not None:
            print("Unknown argument: %s\n%s" % (bad, USAGE), file=sys.stderr)
            return 2
    if argv and argv[0] == "--smoke":
        from app.engine_api import smoke
        return smoke(argv[1] if len(argv) > 1 else None)
    if argv and argv[0] == "--precise-smoke":
        return _precise_smoke(argv[1] if len(argv) > 1 else None)
    if argv and argv[0] == "--uitest":
        os.environ["QT_QPA_PLATFORM"] = "offscreen"   # construct the GUI with no display
        from app.ui import uitest
        return uitest()
    from app.ui import launch
    return launch()


if __name__ == "__main__":
    sys.exit(main())
