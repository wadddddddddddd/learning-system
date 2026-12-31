"""SQLite 存储层。

设计原则：本地优先、单文件库、零第三方依赖。
data/growth.db 不进仓库（见 .gitignore），删掉它 = 重置全部本机数据。

Schema 版本用 SQLite 内置的 ``PRAGMA user_version`` 记录：
- 每次启动自动把旧库按顺序迁移到最新版本（迁移脚本必须幂等）；
- 新库直接一次建到最新版本。
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import paths

SCHEMA_VERSION = 2

# 迁移脚本按顺序追加，不要修改已经发布过的旧脚本。
MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS profiles (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS classes (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            pack_id    TEXT NOT NULL,
            note       TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS students (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
            name     TEXT NOT NULL,
            seat_no  TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS attempts (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            pack_id      TEXT NOT NULL,
            subject_type TEXT NOT NULL CHECK (subject_type IN ('learner', 'student')),
            subject_id   INTEGER NOT NULL,
            question_id  TEXT NOT NULL,
            kp_id        TEXT NOT NULL,
            correct      INTEGER NOT NULL,
            given        TEXT DEFAULT '',
            created_at   TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_attempts_subject ON attempts(subject_type, subject_id, pack_id);
        CREATE INDEX IF NOT EXISTS idx_attempts_kp ON attempts(pack_id, kp_id);

        CREATE TABLE IF NOT EXISTS papers (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            class_id     INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
            title        TEXT NOT NULL,
            kp_ids       TEXT NOT NULL,
            question_ids TEXT NOT NULL,
            created_at   TEXT NOT NULL
        );
        """,
    ),
    (
        2,
        """
        CREATE TABLE IF NOT EXISTS favorites (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            pack_id     TEXT NOT NULL,
            question_id TEXT NOT NULL,
            created_at  TEXT NOT NULL,
            UNIQUE(pack_id, question_id)
        );
        """,
    ),
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = Path(db_path or paths.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.OperationalError:
        pass
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


@contextmanager
def open_db(db_path: Path | None = None):
    """自动提交、回滚并关闭连接的上下文管理器（Windows 下必须显式关闭）。"""
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_user_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def schema_version(db_path: Path | None = None) -> int:
    conn = connect(db_path)
    try:
        return get_user_version(conn)
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> int:
    """建库并执行未应用的迁移，返回迁移后的 schema 版本。"""
    with open_db(db_path) as conn:
        current = get_user_version(conn)
        if current > SCHEMA_VERSION:
            raise RuntimeError(
                f"数据库 schema 版本为 {current}，高于当前程序支持的 {SCHEMA_VERSION}，请升级程序后再打开。"
            )
        for version, script in MIGRATIONS:
            if version <= current:
                continue
            conn.executescript(script)
            conn.execute(f"PRAGMA user_version = {int(version)}")
            conn.commit()
            current = version
    return current


def rows_to_dicts(rows) -> list[dict]:
    return [dict(r) for r in rows]
