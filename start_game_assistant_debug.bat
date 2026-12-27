@echo off
chcp 65001 >/dev/null
cd /d "%~dp0"
echo Starting game_assistant_v2.py (debug console)...
python game_assistant_v2.py
echo.
echo Exited. Check _crash.log if there was an error.
pause
