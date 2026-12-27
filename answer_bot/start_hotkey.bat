@echo off
rem ============================================================
rem  F9  = 开始新一轮（当前轮还在跑时会排队）
rem  F10 = 暂停（当前轮会在 API 前/鼠标移动前停止）
rem  只截当前屏幕，不管最前面是 WPS 还是 Chrome
rem
rem  想先 dry-run：把下面的 --live 改成 --dry-run
rem ============================================================
cd /d "%~dp0.."
start "" pythonw -m answer_bot.hotkey --live
