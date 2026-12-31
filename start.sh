#!/usr/bin/env sh
# 学习系统启动脚本（Linux / macOS）
set -eu
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  PY=python
fi

export LEARNING_SYSTEM_PORT="${LEARNING_SYSTEM_PORT:-8787}"
echo "学习系统：http://127.0.0.1:${LEARNING_SYSTEM_PORT}"
echo "局域网/服务器部署请先设置 LEARNING_SYSTEM_PASSWORD，再传 --host 0.0.0.0"
exec "$PY" server.py --port "$LEARNING_SYSTEM_PORT" "$@"
