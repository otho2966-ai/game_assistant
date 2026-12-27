@echo off
chcp 65001 >nul
echo 将关闭豆包并用调试端口 9222 重新启动（未发送的草稿可能丢失）。
if "%DOUBAO_EXE%"=="" set "DOUBAO_EXE=D:\programs\Doubao\app\Doubao.exe"
taskkill /IM Doubao.exe /F >nul 2>&1
timeout /t 2 /nobreak >nul
start "" "%DOUBAO_EXE%" --remote-debugging-port=9222 --remote-allow-origins=http://127.0.0.1:9222 >nul 2>&1
timeout /t 5 /nobreak >nul
curl -s --max-time 4 http://127.0.0.1:9222/json/version
echo.
echo 如果上面显示了 Chrome/147 等 JSON，说明调试端口已就绪。
pause
