#!/usr/bin/env sh
# 成长引擎启动脚本（Linux / macOS）
set -eu
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  PY=python
fi

export GROWTH_ENGINE_PORT="${GROWTH_ENGINE_PORT:-8787}"
echo "成长引擎：http://127.0.0.1:${GROWTH_ENGINE_PORT}"
echo "局域网/服务器部署请先设置 GROWTH_ENGINE_PASSWORD，再传 --host 0.0.0.0"
exec "$PY" server.py --port "$GROWTH_ENGINE_PORT" "$@"
