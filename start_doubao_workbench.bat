@echo off
chcp 65001 >/dev/null
cd /d D:\code\game_assistant
echo 启动豆包工作台（独立窗口）...
python -m doubao_bot.workbench
pause
