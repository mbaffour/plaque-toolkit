#!/usr/bin/env bash
# ====================================================================
#  build_macos.sh - build the macOS "Plaque Toolkit.app" bundle.
#
#  MUST be run ON a Mac: PyInstaller cannot cross-compile, so a Windows or
#  Linux machine cannot produce a .app. Run this on macOS with a conda env that
#  has torch (CPU) + ultralytics + scikit-image (the Mac equivalent of the Windows
#  'plaqueapp' env). Override the env name with  PLAQUE_ENV=<name>  if yours differs.
#
#  What it does:
#    1. (re)generates app/resources/icon.icns from icon.png using macOS sips+iconutil
#    2. runs PyInstaller with build/plaque_app_macos.spec  -> dist/Plaque Toolkit.app
#    3. smoke-tests the frozen app headlessly (engine, window + figure export, Precise)
#    4. optionally builds a .dmg (create-dmg if installed, else hdiutil)
#
#  Like the Windows Full build, this BUNDLES torch/ultralytics + the model weights,
#  so the frozen .app runs the "Precise" engine in-process — no conda env needed at
#  run time on the user's Mac.
#
#  Usage:
#    ./build_macos.sh              # build the .app (+ .dmg if a dmg tool exists)
#    ./build_macos.sh --no-dmg     # skip the .dmg
# ====================================================================
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "ERROR: build_macos.sh must run on macOS (PyInstaller cannot cross-compile)." >&2
  exit 1
fi

MAKE_DMG=1
[[ "${1:-}" == "--no-dmg" ]] && MAKE_DMG=0

# Pick the runner: prefer conda/mamba run on the torch-equipped build env, else PLAQUE_PY.
# The build env must have torch (CPU) + ultralytics + scikit-image; override with PLAQUE_ENV.
ENV="${PLAQUE_ENV:-plaqueapp}"
# L12 packaging-x2: environment.yml creates 'plaque', which has neither PyInstaller nor the Precise
# packages. These are the packages .github/workflows/build-macos.yml installs; numpy<2 goes last.
# "conda create" is not printed for an environment that exists, and never with -y: conda would then
# delete an existing environment of that name without asking.
build_env_help() {   # $1 = exists | missing | unknown (no conda to ask)
  if [[ "$1" == exists ]]; then
    echo "  The build needs these packages in it (pip leaves the ones that are already there):" >&2
  else
    echo "  environment.yml does not create a build environment: its 'plaque' is for running the app, without" >&2
    echo "  PyInstaller, torch, torchvision, ultralytics and scikit-image. Create the build environment once with:" >&2
    [[ "$1" == unknown ]] && echo "  (leave the first line out if you already have an environment '$ENV')" >&2
    echo "    conda create -n $ENV python=3.11" >&2
  fi
  echo "    conda run -n $ENV python -m pip install pyinstaller PySide6 opencv-python pillow pillow-heif \\" >&2
  echo "      'pandas>=1.3,<3' imutils 'matplotlib>=3.9' scikit-image scipy torch torchvision ultralytics" >&2
  echo "    conda run -n $ENV python -m pip install 'numpy<2'" >&2
  echo "  Or set PLAQUE_PY to a python that has these packages, or PLAQUE_ENV to another environment's name." >&2
}
RUN=()
if [[ -n "${PLAQUE_PY:-}" && -x "${PLAQUE_PY}" ]]; then
  # Module name is "PyInstaller" (capital P). Python's -m lookup is case-sensitive even where
  # the filesystem is not, so "python -m pyinstaller" fails ("No module named pyinstaller").
  RUN=("$PLAQUE_PY" -m PyInstaller)
else
  for c in conda mamba micromamba; do
    if command -v "$c" >/dev/null 2>&1; then RUN=("$c" run -n "$ENV" pyinstaller); break; fi
  done
  if [[ ${#RUN[@]} -gt 0 ]] && ! "${RUN[0]}" run -n "$ENV" python -c "import PyInstaller" >/dev/null 2>&1; then
    if "${RUN[0]}" run -n "$ENV" true >/dev/null 2>&1; then
      echo "ERROR: the environment '$ENV' has no PyInstaller." >&2
      build_env_help exists
    else
      echo "ERROR: there is no environment '$ENV'." >&2
      build_env_help missing
    fi
    exit 1
  fi
fi
if [[ ${#RUN[@]} -eq 0 ]]; then
  echo "ERROR: no conda/mamba found and PLAQUE_PY not set, so the build environment '$ENV' cannot be found." >&2
  build_env_help unknown
  exit 1
fi
echo "Using runner: ${RUN[*]}  (env: ${ENV})"

# --- 1. icon.icns from icon.png (best-effort; spec falls back to no icon) ---
PNG="app/resources/icon.png"
ICNS="app/resources/icon.icns"
if [[ -f "$PNG" ]] && command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1; then
  echo "Generating $ICNS from $PNG ..."
  ICONSET="$(mktemp -d)/icon.iconset"; mkdir -p "$ICONSET"
  for s in 16 32 64 128 256 512; do
    sips -z $s $s     "$PNG" --out "$ICONSET/icon_${s}x${s}.png"     >/dev/null
    sips -z $((s*2)) $((s*2)) "$PNG" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o "$ICNS" || echo "  (iconutil failed; building without a custom icon)"
else
  echo "  (skipping icns generation; sips/iconutil or icon.png not available)"
fi

# --- 2. PyInstaller build ---------------------------------------------------
echo "Building the .app with PyInstaller ..."
"${RUN[@]}" --noconfirm build/plaque_app_macos.spec

APP="dist/Plaque Toolkit.app"
if [[ ! -d "$APP" ]]; then
  echo "ERROR: build did not produce $APP" >&2
  exit 1
fi
echo "Built: $APP"

# --- 3. smoke-test the frozen app (headless) --------------------------------
# Hard acceptance gate. --smoke exercises the Fast engine (cv2/numpy). --precise-smoke loads
# torch + torchvision + ultralytics + the YOLO/classifier weights IN-PROCESS and runs the full
# Precise pipeline on the bundled sample. Because THIS build bundles Precise, a failing
# --precise-smoke means the ML stack was mis-collected (dylib/op/lib), so FAIL the build rather
# than ship a .dmg whose headline Precise engine is broken. (Mirrors the Windows Full gate.)
BIN="$APP/Contents/MacOS/Plaque Toolkit"
if [[ ! -x "$BIN" ]]; then
  echo "ERROR: frozen binary not found or not executable: $BIN" >&2
  exit 1
fi
echo "Smoke-testing the frozen app (Fast engine) ..."
# PLAQUE_SMOKE_REQUIRE_STATS=1: this build carries the statistics stack, so a missing SciPy must fail.
if ! QT_QPA_PLATFORM=offscreen PLAQUE_SMOKE_REQUIRE_STATS=1 "$BIN" --smoke; then
  echo "ERROR: frozen --smoke failed." >&2
  exit 1
fi
echo "SMOKE OK"
# L12 packaging-1: --smoke writes only a PNG, so it passed on an app that could not save SVG or PDF.
# --uitest builds the window and runs the Analyze tab's "Export everything" (every format + legend keys).
echo "Testing the window and the figure export of the frozen app ..."
if ! QT_QPA_PLATFORM=offscreen PLAQUE_SMOKE_REQUIRE_STATS=1 "$BIN" --uitest; then
  echo "ERROR: frozen --uitest failed: the window, the Fiji export or the Analyze export does not work." >&2
  echo "       If the message above names matplotlib.backends, check build/plaque_app_macos.spec." >&2
  exit 1
fi
echo "UITEST OK"
echo "Smoke-testing the BUNDLED Precise engine (torch + PlaqSeg, in-process) ..."
# PT-6: check BOTH the exit status and the reported verdict. --precise-smoke now
# returns non-zero when the engine finds nothing on the bundled sample; matching the
# printed line as well means an exe that exits 0 for an unrelated reason still fails
# this gate.
PRECISE_OUT="$(QT_QPA_PLATFORM=offscreen "$BIN" --precise-smoke 2>&1)" && PRECISE_RC=0 || PRECISE_RC=$?
echo "$PRECISE_OUT"
if [[ "$PRECISE_RC" -ne 0 ]] || ! grep -q "PRECISE_SMOKE OK" <<<"$PRECISE_OUT"; then
  echo "ERROR: frozen --precise-smoke failed — the bundled Precise engine is broken." >&2
  echo "       Check the torch/torchvision/ultralytics/skimage collect_all + model datas in" >&2
  echo "       build/plaque_app_macos.spec." >&2
  exit 1
fi
echo "PRECISE SMOKE OK"

# --- 4. .dmg (optional) -----------------------------------------------------
if [[ "$MAKE_DMG" -eq 1 ]]; then
  DMG="dist/Plaque Toolkit.dmg"
  rm -f "$DMG"
  if command -v create-dmg >/dev/null 2>&1; then
    echo "Building DMG with create-dmg ..."
    create-dmg --volname "Plaque Toolkit" --app-drop-link 450 120 \
      "$DMG" "$APP" || echo "  (create-dmg failed; app bundle is still usable)"
  else
    echo "Building DMG with hdiutil ..."
    STAGE="$(mktemp -d)"; cp -R "$APP" "$STAGE/"; ln -s /Applications "$STAGE/Applications" || true
    hdiutil create -volname "Plaque Toolkit" -srcfolder "$STAGE" -ov -format UDZO "$DMG" \
      || echo "  (hdiutil failed; app bundle is still usable)"
  fi
  [[ -f "$DMG" ]] && echo "DMG: $DMG"
fi

echo
echo "Done. Drag '$APP' to /Applications (or share the .dmg)."
echo "Note: the Precise engine is bundled in the .app — no extra conda env needed to run it."
