@echo off

setlocal

cd /d "%~dp0"

title Plaque Stats - R-Shiny App

rem To choose the R yourself, set PLAQUE_RSCRIPT to its Rscript.exe. Without it, the newest R is used;
rem R packages are installed for one R version at a time, so an older R may be the one that has them.



echo ==================================================

echo    Plaque Stats - R-Shiny App (app.R)

echo ==================================================

echo.

echo This opens the R version of the app in your web browser.

echo (Prefer no-setup? Use "Run Analysis App.bat" - the Python app.)

echo.



rem L12 packaging-9: the newest R-x.y.z folder under either Program Files, whatever its version;
rem then Rscript on the PATH.
set "RSCRIPT="
if defined PLAQUE_RSCRIPT if exist "%PLAQUE_RSCRIPT%" set "RSCRIPT=%PLAQUE_RSCRIPT%"
if defined RSCRIPT goto :haveR
if defined PLAQUE_RSCRIPT echo PLAQUE_RSCRIPT names a file that does not exist: "%PLAQUE_RSCRIPT%". Looking for another R...
set "RBEST="
for /d %%R in ("%ProgramFiles%\R\R-*" "%ProgramFiles(x86)%\R\R-*") do call :newer "%%~R"
if defined RSCRIPT goto :haveR
rem the one place it looked before, kept as a fallback
set "RSCRIPT=C:\Program Files\R\R-4.5.0\bin\Rscript.exe"
if exist "%RSCRIPT%" goto :haveR



echo No R found in the Program Files folders; trying Rscript on PATH...

where Rscript >nul 2>nul

if not errorlevel 1 (

    set "RSCRIPT=Rscript"

    goto :haveR

)



echo.

echo *** R was not found on this PC. ***

echo To use the R app, install R from https://cran.r-project.org/ then, in R, run:

echo     install.packages(c("shiny","ggplot2","dplyr","tidyr","readr","DT","ggpubr","scales","svglite","jsonlite","zip"))

echo Or just use the Python app instead:  "Run Analysis App.bat"

echo.

pause

goto :eof



:haveR

echo Using Rscript:

echo     "%RSCRIPT%"

echo (First run only: this needs the R packages listed in README.md.)

echo.

"%RSCRIPT%" -e "shiny::runApp('.', launch.browser=TRUE)"

if errorlevel 1 (

    echo.

    echo *** The R app exited with an error. ***

    echo     Most often this means an R package is missing - see the hint above.
    echo     The R that was used, and its version:
    echo     "%RSCRIPT%"
    "%RSCRIPT%" --version
    echo     Each R version has its own packages. To use another R that has them, run this once in a
    echo     command window, with that R's folder in place of R-x.y.z, then start this file again:
    echo         setx PLAQUE_RSCRIPT "C:\Program Files\R\R-x.y.z\bin\Rscript.exe"

)

echo.

echo The R app has stopped.

pause

endlocal

goto :eof


rem --- keep folder %1 when its version is higher than the best so far ----------
rem The numbers are padded to three digits, so that 4.10 counts as newer than 4.9.
:newer
if not exist "%~1\bin\Rscript.exe" exit /b 0
set "RMIN=00"
for /f "tokens=2,3* delims=-." %%a in ("%~nx1") do set "RMAJ=00%%a" & set "RMIN=00%%b" & set "RPAT=%%c"
rem no minor number: not a release folder (R-devel)
if "%RMIN%"=="00" exit /b 0
set "RVER=%RMAJ:~-3%.%RMIN:~-3%.%RPAT%"
if defined RBEST if "%RVER%" LEQ "%RBEST%" exit /b 0
set "RBEST=%RVER%"
set "RSCRIPT=%~1\bin\Rscript.exe"
exit /b 0
