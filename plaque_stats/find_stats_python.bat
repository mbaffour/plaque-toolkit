@echo off
rem ============================================================================
rem  find_stats_python.bat  --  find a Python that can run the statistics,
rem  agreement and labelling launchers (Windows).  L12 packaging-3.
rem
rem  Usage (from another .bat; no setlocal here, the caller needs PYCMD):
rem
rem      call "%~dp0find_stats_python.bat" "pandas,scipy,matplotlib,shiny"
rem      if not defined PYCMD ( pause & exit /b 1 )
rem      %PYCMD% "%~dp0plaque_stats.py" ...
rem
rem  Argument 1 = the packages the program needs, with commas and no spaces.
rem  Sets PYCMD = a command prefix, or leaves it empty after saying what to do.
rem
rem  Order (the first one that can import those packages wins):
rem    1. %PLAQUE_PY%      your own choice: used as it is, not tested
rem    2. the conda environment "plaqueapp", then "plaque" (the one that
rem       environment.yml creates), in the usual install folders
rem    3. conda / mamba run -n plaqueapp, then -n plaque
rem    4. py -3
rem    5. python on PATH
rem
rem  It lives in this folder, not beside the toolkit's find_python.bat, because
rem  this folder is also copied and used on its own (sync_to_downloads.ps1).
rem ============================================================================

set "PT_NEEDS=%~1"
if not defined PT_NEEDS set "PT_NEEDS=pandas,scipy,matplotlib"
set "PYCMD="

if defined PLAQUE_PY if exist "%PLAQUE_PY%" set PYCMD="%PLAQUE_PY%"
if defined PYCMD goto :pt_found

echo Looking for a Python that has: %PT_NEEDS%
echo This can take some seconds...

for %%E in (plaqueapp plaque) do for %%B in (
    "%USERPROFILE%\Miniconda3"
    "%USERPROFILE%\Anaconda3"
    "%USERPROFILE%\miniforge3"
    "%USERPROFILE%\mambaforge"
    "%LOCALAPPDATA%\Continuum\miniconda3"
    "%LOCALAPPDATA%\Continuum\anaconda3"
    "%ProgramData%\Miniconda3"
    "%ProgramData%\Anaconda3"
    "%ProgramData%\Miniforge3"
    "%CONDA_PREFIX%"
) do call :pt_try_exe "%%~B\envs\%%E\python.exe"

for %%C in (conda mamba) do for %%E in (plaqueapp plaque) do call :pt_try_conda %%C %%E
call :pt_try_path "py -3" py
call :pt_try_path "python" python
if defined PYCMD goto :pt_found

echo.
echo *** No Python with the packages this needs was found: %PT_NEEDS% ***
echo Tried: the conda environments plaqueapp and plaque, py -3, and python on PATH.
echo.
echo With conda, run these two commands once, in the toolkit's main folder. Leave the
echo first one out if you already have the environment "plaque":
echo     conda env create -f environment.yml
echo     conda run -n plaque python -m pip install -r "%~dp0requirements.txt"
echo.
echo Without conda, run this once:
echo     py -3 -m pip install -r "%~dp0requirements.txt"
echo.
echo Or set PLAQUE_PY to the python.exe you want to use. Then start this again.
echo.
exit /b 1

:pt_found
echo Using Python: %PYCMD%
exit /b 0

rem --- the three tests. They set PYCMD only when the import worked. ------------
:pt_try_exe
if defined PYCMD exit /b 0
if not exist "%~1" exit /b 0
"%~1" -c "import %PT_NEEDS%" >nul 2>nul
if "%errorlevel%"=="0" set PYCMD="%~1"
exit /b 0

rem "call": conda is usually conda.bat, and a .bat started without it never comes back.
:pt_try_conda
if defined PYCMD exit /b 0
where %1 >nul 2>nul
if errorlevel 1 exit /b 0
call %1 run --no-capture-output -n %2 python -c "import %PT_NEEDS%" >nul 2>nul
if "%errorlevel%"=="0" set "PYCMD=call %1 run --no-capture-output -n %2 python"
exit /b 0

:pt_try_path
if defined PYCMD exit /b 0
where %2 >nul 2>nul
if errorlevel 1 exit /b 0
%~1 -c "import %PT_NEEDS%" >nul 2>nul
if "%errorlevel%"=="0" set "PYCMD=%~1"
exit /b 0
