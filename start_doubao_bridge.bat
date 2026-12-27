@echo off
chcp 65001 >/dev/null
cd /d D:\code\game_assistant
echo 启动豆包 OpenAI 兼容桥 http://127.0.0.1:19000/v1
python -m doubao_bot.proxy --host 127.0.0.1 --port 19000
pause
