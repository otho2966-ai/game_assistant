@echo off
rem 单轮 dry-run：只截图/OCR/标注，不动鼠标
cd /d "%~dp0.."
python -m answer_bot.main --once --dry-run --source api
echo.
echo 查看 answer_bot\logs\last_annotated.png 与 run.log
pause
