@echo off
cd /d "%~dp0"
type nul > stop.flag
echo stop.flag created. Delete it to allow future runs.
pause
