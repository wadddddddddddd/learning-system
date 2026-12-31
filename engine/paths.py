"""路径约定：所有路径都可以用环境变量覆盖，不依赖任何个人目录。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _share_dir() -> Path:
    return Path(sys.prefix) / "share" / "growth-engine"


def _default_resources(name: str) -> Path:
    """优先用项目目录里的 web/ packs/；通过 pip 安装后回退到 share/growth-engine。"""
    local = BASE_DIR / name
    if local.exists():
        return local
    installed = _share_dir() / name
    if installed.exists():
        return installed
    return local


def _user_data_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "GrowthEngine"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "GrowthEngine"
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "growth-engine"


PACKS_DIR = Path(os.environ.get("GROWTH_ENGINE_PACKS", _default_resources("packs")))
WEB_DIR = Path(os.environ.get("GROWTH_ENGINE_WEB", _default_resources("web")))

if os.environ.get("GROWTH_ENGINE_DATA"):
    DATA_DIR = Path(os.environ["GROWTH_ENGINE_DATA"])
elif (BASE_DIR / "web").exists():
    # 源码目录直接运行：数据放在项目里的 data/（已在 .gitignore 忽略）
    DATA_DIR = BASE_DIR / "data"
else:
    DATA_DIR = _user_data_dir()

DB_PATH = Path(os.environ.get("GROWTH_ENGINE_DB", DATA_DIR / "growth.db"))
