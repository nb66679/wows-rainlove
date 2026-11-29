@echo off
chcp 936 >nul
cd /d "%~dp0"
call :findpython || exit /b 1
%PY% -B setup_mod.py uninstall
if errorlevel 1 pause
exit /b %errorlevel%

:findpython
set "PY="
where python >nul 2>nul
if not errorlevel 1 set "PY=python"
if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if defined PY exit /b 0
echo.
echo Python 3 was not found in PATH.
echo Install it from https://www.python.org/downloads/windows/
echo and tick "Add python.exe to PATH" during setup.
echo.
pause
exit /b 1