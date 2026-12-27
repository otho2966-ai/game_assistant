@echo off
cd /d "%~dp0"
type nul > pause.flag
echo pause.flag created. Delete it to resume.
pause
