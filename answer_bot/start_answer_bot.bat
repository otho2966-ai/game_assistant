@echo off
rem 后台运行（不弹控制台）；真正移动鼠标
cd /d "%~dp0.."
start "" pythonw -m answer_bot.main --live
