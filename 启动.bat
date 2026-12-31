@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 学习系统 ...
start "" "http://127.0.0.1:8787"
python server.py --port 8787
pause
