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



rem --- Find a Python that has what this needs (find_stats_python.bat; set PLAQUE_PY
rem     to choose one yourself). It says what to do when there is none.
call "%~dp0find_stats_python.bat" "pandas,scipy,matplotlib,shiny"
if not defined PYCMD (
    pause
    exit /b 1
)

rem Always use port 8000, and free it first so a leftover server from a previous run
rem can't keep serving the OLD app. Only the listener on this exact port is stopped.
set "PLAQUE_PORT=8000"
for /f "tokens=5" %%P in ('netstat -ano ^| findstr "127.0.0.1:8000" ^| findstr LISTENING') do taskkill /F /PID %%P >nul 2>nul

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

echo install the packages it needs, then start it again:

echo     %PYCMD% -m pip install shiny openpyxl

echo.

pause

endlocal

