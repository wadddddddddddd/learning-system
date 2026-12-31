"""把 web/ 与 packs/ 作为数据文件装进 share/learning-system，供非 editable 安装使用。"""

from pathlib import Path

from setuptools import setup

ROOT = Path(__file__).resolve().parent
data_files = []
for folder in ("web", "packs"):
    base = ROOT / folder
    if not base.exists():
        continue
    for path in sorted(base.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        dest = Path("share") / "learning-system" / path.parent.relative_to(ROOT)
        data_files.append((str(dest), [str(path.relative_to(ROOT))]))

setup(data_files=data_files)
