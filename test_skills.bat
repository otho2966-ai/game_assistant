@echo off
REM 测试技能函数独立运行

echo ====================================
echo 测试游戏辅助软件技能函数
echo ====================================
echo.

echo [测试1] 延迟功能
python skill_function\delay.py 1
echo.

echo [测试2] 按键功能
python skill_function\keypress.py enter
echo.

echo [测试3] 点击功能
python skill_function\click.py 500 500
echo.

echo [测试4] 输入文字功能
python skill_function\input_text.py "Hello"
echo.

echo ====================================
echo 测试完成
echo ====================================
pause