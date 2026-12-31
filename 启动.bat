@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 成长引擎 ...
start "" "http://127.0.0.1:8787"
python server.py --port 8787
pause
