"""首次启动时写入演示数据（只写一次）。

包含：
- 本地学习者档案「学习者」+ 少量示例练习记录
- 每个学科包一个示例班级（24 名虚构学生 + 随机的练习记录）

所有数据都是程序生成的虚构数据（人名、成绩均为假），仅用于展示界面与规则。
删除 data/growth.db 即可清空。
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path

from . import db, packs

STUDENT_NAMES = [
    "王小明", "李思远", "张雨桐", "刘子涵", "陈嘉怡", "杨浩然",
    "赵欣怡", "黄一鸣", "周梓涵", "吴宇航", "徐若溪", "孙浩宇",
    "马诗涵", "朱晨曦", "胡佳琪", "郭俊熙", "何雨轩", "高梦瑶",
    "林致远", "罗心怡", "郑博文", "梁静怡", "谢俊杰", "唐语嫣",
]

LEARNER_PATTERN = {
    "demo-math": {
        "m1": [True, True, True],
        "m2": [True, True, True],
        "m3": [True, False, True],
        "m4": [False, False, True],
        "m5": [False, False],
        "m6": [True, True, True],
        "m7": [True, False],
        "m8": [],
    },
    "demo-english": {
        "e1": [True, True],
        "e2": [True, False, True],
        "e3": [True, True],
        "e4": [True],
        "e5": [False, False],
        "e6": [],
    },
}


def _seed_class(conn, pack: dict, now: datetime) -> None:
    rng = random.Random(f"growth-engine::seed::{pack['id']}")
    cur = conn.execute(
        "INSERT INTO classes(name, pack_id, note, created_at) VALUES(?,?,?,?)",
        (f"示例班级 · {pack.get('subject') or pack['name']}", pack["id"], "程序生成的虚构演示数据", db.now_iso()),
    )
    class_id = cur.lastrowid

    kps = pack["kps"]
    questions_by_kp: dict[str, list[dict]] = {}
    for q in pack["questions"]:
        questions_by_kp.setdefault(q["kp_id"], []).append(q)

    for idx, name in enumerate(STUDENT_NAMES):
        cur = conn.execute(
            "INSERT INTO students(class_id, name, seat_no) VALUES(?,?,?)",
            (class_id, name, f"{idx + 1:02d}"),
        )
        student_id = cur.lastrowid
        ability = rng.uniform(0.32, 0.96)
        diligence = rng.uniform(0.45, 1.0)

        for order, kp in enumerate(kps):
            if rng.random() > diligence:
                continue  # 这个知识点还没练过
            qs = questions_by_kp.get(kp["id"], [])
            if not qs:
                continue
            p_correct = max(0.05, min(0.97, ability - 0.045 * order + rng.uniform(-0.08, 0.08)))
            n = rng.randint(2, min(len(qs), 5))
            picked = rng.sample(qs, n)
            for j, q in enumerate(picked):
                correct = 1 if rng.random() < p_correct else 0
                ts = now - timedelta(days=rng.uniform(0.1, 20.0), hours=rng.uniform(0, 23))
                conn.execute(
                    "INSERT INTO attempts(pack_id, subject_type, subject_id, question_id, kp_id, correct, given, created_at)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    (pack["id"], "student", student_id, q["id"], kp["id"], correct, "", ts.isoformat(timespec="seconds")),
                )


def _seed_learner(conn, all_packs: dict[str, dict], now: datetime) -> None:
    for pack_id, pattern in LEARNER_PATTERN.items():
        pack = all_packs.get(pack_id)
        if not pack:
            continue
        q_by_kp: dict[str, list[dict]] = {}
        for q in pack["questions"]:
            q_by_kp.setdefault(q["kp_id"], []).append(q)
        for kp_id, results in pattern.items():
            qs = q_by_kp.get(kp_id, [])
            for j, correct in enumerate(results):
                if j >= len(qs):
                    break
                q = qs[j]
                ts = now - timedelta(days=(len(results) - j) * 2, hours=2)
                conn.execute(
                    "INSERT INTO attempts(pack_id, subject_type, subject_id, question_id, kp_id, correct, given, created_at)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    (pack_id, "learner", 1, q["id"], kp_id, 1 if correct else 0, "", ts.isoformat(timespec="seconds")),
                )


def seed_if_empty(db_path: Path | None = None) -> bool:
    db.init_db(db_path)
    with db.open_db(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM profiles").fetchone()["c"]
        if count > 0:
            return False
        now = datetime.now().astimezone()
        conn.execute(
            "INSERT INTO profiles(name, created_at) VALUES(?,?)",
            ("学习者", db.now_iso()),
        )
        all_packs = packs.load_packs()
        for pack in all_packs.values():
            _seed_class(conn, pack, now)
        _seed_learner(conn, all_packs, now)
        conn.commit()
    return True