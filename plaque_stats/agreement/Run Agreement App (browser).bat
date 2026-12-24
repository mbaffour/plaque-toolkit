@echo off
setlocal
cd /d "%~dp0"
title Agreement App - tool vs manual (browser)

echo ==================================================
echo   Agreement App  -  tool vs manual (browser GUI)
echo ==================================================
echo.
echo Opens in your web browser at  http://127.0.0.1:8010
echo Upload a paired CSV (tool + manual columns), see the figure
echo and all the statistics, and download everything.
echo.
echo Keep THIS window open while you work; press Ctrl+C (or close it)
echo to stop the app.
echo.

rem --- find a Python interpreter ------------------------------------------
rem --- resolve the env interpreter portably (no hard-coded paths -- PT-5) ---

set "PYEXE="

if defined PLAQUE_PY if exist "%PLAQUE_PY%" set "PYEXE=%PLAQUE_PY%"

if not defined PYEXE for %%B in ("%USERPROFILE%\Miniconda3" "%USERPROFILE%\Anaconda3" "%USERPROFILE%\miniforge3" "%USERPROFILE%\mambaforge" "%ProgramData%\Miniconda3" "%ProgramData%\Anaconda3") do (

    if not defined PYEXE if exist "%%~B\envs\plaqueapp\python.exe" set "PYEXE=%%~B\envs\plaqueapp\python.exe"

)
if exist "%PYEXE%" (
    set "PYCMD="%PYEXE%""
    goto :run
)
echo Default plaqueapp Python not found; trying 'conda run -n plaqueapp'...
where conda >nul 2>nul
if not errorlevel 1 (
    set "PYCMD=conda run --no-capture-output -n plaqueapp python"
    goto :run
)
echo conda not found; falling back to 'python' on your PATH...
where py >nul 2>nul

if not errorlevel 1 (

    set "PYCMD=py -3"

    goto :run

)

set "PYCMD=python"

:run
rem Free port 8010 if a server from a previous run is still bound to it — otherwise the
rem browser keeps showing the OLD app. Only this app's own earlier server is stopped (L12 SEC-S13).
set "PT_APP=%~dp0app_py.py"
powershell -NoProfile -Command "Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8010 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_.OwningProcess); if ($p.CommandLine -and ($p.CommandLine.ToLower().Contains($env:PT_APP.ToLower()))) { Stop-Process -Id $p.ProcessId -Force } else { Write-Host 'Port 8010 is used by another program, which was left running.' } }"
echo Launching...
%PYCMD% -m shiny run --launch-browser --port 8010 "%~dp0app_py.py"

echo.
echo The app has stopped. If it never opened, make sure 'plaqueapp' has shiny:
echo     pip install shiny openpyxl
echo.
pause
endlocal
