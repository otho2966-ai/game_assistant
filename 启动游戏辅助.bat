@echo off
chcp 65001 >nul 2>nul
cd /d "%~dp0"
where pythonw >nul 2>nul
if errorlevel 1 (
    echo pythonw not found, starting with python...
    python game_assistant_v2.py
    pause
    exit /b
)
python check_env.py --quiet >nul 2>nul
if errorlevel 1 (
    python check_env.py
    echo.
    echo 缺少依赖，请先按上面的 pip install 命令安装，再重新启动。
    pause
    exit /b 1
)
start "" pythonw game_assistant_v2.py
