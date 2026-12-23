@echo off
setlocal
set "ROOT=%~dp0"
if exist "%ROOT%.venv\Scripts\pythonw.exe" (
    start "" "%ROOT%.venv\Scripts\pythonw.exe" -m openpod.gui %*
) else (
    start "" pythonw -m openpod.gui %*
)
