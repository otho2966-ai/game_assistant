@echo off
chcp 65001 >/dev/null
cd /d "%~dp0"
where pythonw >/dev/null 2>/dev/null
if errorlevel 1 (
    echo pythonw not found, starting with python...
    python game_assistant_v2.py
) else (
    start "" pythonw game_assistant_v2.py
)
