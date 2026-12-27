@echo off
rem 控制台调试版：保留窗口，能看到 F9/F10 和 API 错误
rem 默认 dry-run，不动鼠标；确认无误后把 --dry-run 改成 --live
cd /d "%~dp0.."
echo Hotkey debug: F9=start, F10=pause. Close this window to exit.
python -m answer_bot.hotkey --dry-run --no-popup
pause
