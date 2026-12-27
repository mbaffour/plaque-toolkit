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

rem --- Find a Python that has what this needs (find_stats_python.bat; set PLAQUE_PY
rem     to choose one yourself). It says what to do when there is none.
call "%~dp0..\find_stats_python.bat" "pandas,scipy,matplotlib,shiny"
if not defined PYCMD (
    pause
    exit /b 1
)

rem Free port 8010 if a server from a previous run is still bound to it — otherwise the
rem browser keeps showing the OLD app. Only the listener on this exact port is stopped.
for /f "tokens=5" %%P in ('netstat -ano ^| findstr "127.0.0.1:8010" ^| findstr LISTENING') do taskkill /F /PID %%P >nul 2>nul
echo Launching...
%PYCMD% -m shiny run --launch-browser --port 8010 "%~dp0app_py.py"

echo.
echo The app has stopped. If it never opened, install the packages it needs:
echo     %PYCMD% -m pip install shiny openpyxl
echo.
pause
endlocal
