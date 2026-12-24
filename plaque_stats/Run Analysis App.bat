@echo off

setlocal

cd /d "%~dp0"

title Plaque Stats - Analysis App



echo ==================================================

echo    Plaque Stats and Violins  -  Browser App

echo ==================================================

echo.

echo This starts the app and opens it in your web browser at:

echo     http://127.0.0.1:8000

echo.

echo Keep THIS window open while you work. Press Ctrl+C (or just

echo close the window) when you are finished, to stop the app.

echo.



rem --- Find a Python interpreter --------------------------------------------

rem --- resolve the env interpreter portably (no hard-coded paths -- PT-5) ---

set "PYEXE="

if defined PLAQUE_PY if exist "%PLAQUE_PY%" set "PYEXE=%PLAQUE_PY%"

if not defined PYEXE for %%B in ("%USERPROFILE%\Miniconda3" "%USERPROFILE%\Anaconda3" "%USERPROFILE%\miniforge3" "%USERPROFILE%\mambaforge" "%ProgramData%\Miniconda3" "%ProgramData%\Anaconda3") do (

    if not defined PYEXE if exist "%%~B\envs\plaqueapp\python.exe" set "PYEXE=%%~B\envs\plaqueapp\python.exe"

)

if exist "%PYEXE%" (

    set "PYCMD="%PYEXE%""

    echo Using Python: "%PYEXE%"

    goto :run

)



echo Default plaqueapp Python not found at:

echo     "%PYEXE%"

echo Trying 'conda run -n plaqueapp' instead...

where conda >nul 2>nul

if not errorlevel 1 (

    set "PYCMD=conda run --no-capture-output -n plaqueapp python"

    goto :run

)



echo conda not found either; falling back to 'python' on your PATH...

where py >nul 2>nul

if not errorlevel 1 (

    set "PYCMD=py -3"

    goto :run

)

set "PYCMD=python"



:run

echo.

rem Free port 8000 first so a leftover server of THIS app from a previous run
rem can't keep serving the OLD app. Any other program on the port is left running (L12 SEC-S13).
set "PLAQUE_PORT=8000"
set "PT_APP=%~dp0app_py.py"
powershell -NoProfile -Command "Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_.OwningProcess); if ($p.CommandLine -and ($p.CommandLine.ToLower().Contains($env:PT_APP.ToLower()) -or $p.CommandLine -match '-m\s+plaque_stats_launch')) { Stop-Process -Id $p.ProcessId -Force } else { Write-Host 'Port 8000 is used by another program, which was left running.' } }"

rem Prefer the launcher module; fall back to 'shiny run' if it isn't importable.

%PYCMD% -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('plaque_stats_launch') else 1)"

if not errorlevel 1 (

    echo Launching via the plaque_stats_launch helper...

    %PYCMD% -m plaque_stats_launch

    goto :end

)



echo Launching via 'shiny run'...

%PYCMD% -m shiny run --launch-browser --port 8000 "%~dp0app_py.py"



:end

echo.

echo The app has stopped. If you saw errors above and it never opened,

echo make sure the 'plaqueapp' conda env has shiny installed:

echo     pip install shiny openpyxl

echo.

pause

endlocal

