@echo off

setlocal

cd /d "%~dp0"

title Plaque Stats - Make Example + Template



echo ==================================================

echo    Make Example + Template Data

echo ==================================================

echo.

echo This writes three files into THIS folder so you can see the

echo expected data format:

echo     TEMPLATE.csv            (blank-ish template to copy into)

echo     example_data_wide.csv   (worked WIDE example, 3 phages x 3 plates)

echo     example_data_long.csv   (worked LONG example)
echo A file of that name that you have changed is kept, never overwritten.

echo.



rem --- Find a Python that has what this needs (find_stats_python.bat; set PLAQUE_PY
rem     to choose one yourself). It says what to do when there is none.
call "%~dp0find_stats_python.bat" "pandas,scipy,matplotlib"
if not defined PYCMD (
    pause
    exit /b 1
)

echo Running:  plaque_stats.py --make-example

echo.

%PYCMD% "%~dp0plaque_stats.py" --make-example

if errorlevel 1 (

    echo.

    echo *** Could not generate the example files - read the messages above. ***

    pause

    goto :eof

)



echo.

echo Done. The message above says which files were written or kept, in:

echo     "%~dp0"

echo Open TEMPLATE.csv in Excel to see the layout.

echo.

pause

endlocal

