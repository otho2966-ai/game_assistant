@echo off
cd /d "%~dp0"
del /q stop.flag 2>/dev/null
del /q pause.flag 2>/dev/null
echo stop.flag / pause.flag removed.
pause
