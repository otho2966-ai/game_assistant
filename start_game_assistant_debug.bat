@echo off
chcp 65001 >nul 2>nul
cd /d "%~dp0"
echo Starting game_assistant_v2.py (debug console)...
python check_env.py
echo.
python game_assistant_v2.py
echo.
echo Exited. Check _crash.log if there was an error.
pause
