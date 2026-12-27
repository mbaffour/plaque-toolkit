@echo off
setlocal
cd /d "%~dp0"
title Ingest labels into the training store

echo ==================================================
echo   Ingest ground-truth labels into the training store
echo ==================================================
echo.
echo Drag a FOLDER of labels_*.json (or a single .json) onto this file,
echo or run it and type a path. Each is filed into  training_data\  with a
echo copy of its image + a catalog row, ready for retraining.
echo.

rem --- Find a Python that has what this needs (find_stats_python.bat; set PLAQUE_PY
rem     to choose one yourself). It says what to do when there is none.
call "%~dp0..\plaque_stats\find_stats_python.bat" "pandas"
if not defined PYCMD (
    pause
    exit /b 1
)

set "TARGET=%~1"
if "%TARGET%"=="" set /p "TARGET=Folder or labels_*.json to ingest: "
if "%TARGET%"=="" (
    echo Nothing given.
    pause
    goto :eof
)
%PYCMD% "%~dp0ingest_labels.py" "%TARGET%"
if errorlevel 1 (
    echo.
    echo *** Ingest failed - read the messages above. ***
)
echo.
pause
endlocal
