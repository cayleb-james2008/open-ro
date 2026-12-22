@echo off
rem Runs Open-Ro:  .\ro start
rem It uses the Python on this computer. When there is none it fetches its own copy into the .openro folder of this user.
setlocal
set "PRIVATE=%OPENRO_HOME%"
if not defined PRIVATE set "PRIVATE=%USERPROFILE%\.openro"
set "MINE=%PRIVATE%\python\python.exe"
set "TEST=import sys; sys.exit(sys.version_info < (3, 9))"
rem An update that was cut off at the wrong moment left the program in the folder of the version before.
if not exist "%~dp0openro\" if exist "%~dp0.version-before\openro\" move "%~dp0.version-before\openro" "%~dp0openro" >nul
if exist "%MINE%" goto mine
py -3 -c "%TEST%" >nul 2>nul
if not errorlevel 1 goto py
python -c "%TEST%" >nul 2>nul
if not errorlevel 1 goto python
rem A newer PowerShell leaves this behind for every program it starts, and the older one cannot work with it.
set "PSModulePath="
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0openro\get-python.ps1" "%PRIVATE%"
if errorlevel 1 exit /b 1
rem Start and end are on one line, because an update can replace this file while it runs.
:mine
"%MINE%" "%~dp0openro" %* & call exit /b %%errorlevel%%
:py
py -3 "%~dp0openro" %* & call exit /b %%errorlevel%%
:python
python "%~dp0openro" %* & call exit /b %%errorlevel%%
