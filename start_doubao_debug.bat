@echo off
chcp 65001 >nul
if "%DOUBAO_EXE%"=="" set "DOUBAO_EXE=D:\programs\Doubao\app\Doubao.exe"
echo 启动豆包（CDP 调试端口 9222）...
start "" "%DOUBAO_EXE%" --remote-debugging-port=9222 --remote-allow-origins=http://127.0.0.1:9222 >nul 2>&1
exit /b 0
