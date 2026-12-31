"""业务逻辑层：学习者视角 / 教学者视角共用同一个知识层与掌握度规则。

HTTP 层（server.py）只负责把这里的函数结果转成 JSON。
"""

from __future__ import annotations

import json
import random
import re
from datetime import datetime, timedelta

from . import db, growth, mastery, packs

_PACK_CACHE: dict[str, dict] | None = None


class ServiceError(Exception):
    """可以原样展示给用户的业务错误。"""


def get_packs() -> dict[str, dict]:
    global _PACK_CACHE
    if _PACK_CACHE is None:
        _PACK_CACHE = packs.load_packs()
    return _PACK_CACHE


def reload_packs() -> None:
    global _PACK_CACHE
    _PACK_CACHE = packs.load_packs()


def _pack(pack_id: str | None) -> dict:
    all_packs = get_packs()
    if pack_id:
        if pack_id not in all_packs:
            raise ServiceError(f"找不到学科包：{pack_id}")
        return all_packs[pack_id]
    if not all_packs:
        raise ServiceError("packs/ 目录下没有可用的学科包，请先按 docs/DATA_FORMAT.md 添加")
    return next(iter(all_packs.values()))


def _profile(conn) -> dict:
    row = conn.execute("SELECT * FROM profiles ORDER BY id LIMIT 1").fetchone()
    if row is None:
        cur = conn.execute("INSERT INTO profiles(name, created_at) VALUES(?,?)", ("学习者", db.now_iso()))
        row = conn.execute("SELECT * FROM profiles WHERE id=?", (cur.lastrowid,)).fetchone()
    return dict(row)


def _question_map(pack: dict) -> dict[str, dict]:
    return {q["id"]: q for q in pack["questions"]}


def _kp_map(pack: dict) -> dict[str, dict]:
    return {k["id"]: k for k in pack["kps"]}


def _answer_list(q: dict) -> list[int]:
    if q.get("type") == "multi":
        return list(q["answer"])
    return [q["answer"]]


def _parse_given(raw, qtype: str):
    """把数据库里的 given 字段还原成前端用的结构（单选 int / 多选 list）。"""
    if raw is None or raw == "":
        return None
    if qtype == "multi":
        try:
            v = json.loads(raw)
            if isinstance(v, list):
                return sorted(int(x) for x in v)
        except (TypeError, ValueError):
            pass
        try:
            return sorted(int(x) for x in str(raw).split(",") if str(x).strip() != "")
        except ValueError:
            return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _favorite_ids(conn, pack_id: str) -> set[str]:
    rows = conn.execute("SELECT question_id FROM favorites WHERE pack_id=?", (pack_id,)).fetchall()
    return {r["question_id"] for r in rows}


# --------------------------------------------------------------------------- #
# 元信息
# --------------------------------------------------------------------------- #

def meta() -> dict:
    with db.open_db() as conn:
        profile = _profile(conn)
        classes = [dict(r) for r in conn.execute(
            "SELECT c.*, (SELECT COUNT(*) FROM students s WHERE s.class_id=c.id) AS student_count "
            "FROM classes c ORDER BY c.id"
        ).fetchall()]
    return {
        "profile": profile,
        "packs": [packs.public_pack(p) for p in get_packs().values()],
        "classes": classes,
    }


# --------------------------------------------------------------------------- #
# 学习者视角
# --------------------------------------------------------------------------- #

def _attempts_for(conn, pack_id: str, subject_type: str, subject_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM attempts WHERE pack_id=? AND subject_type=? AND subject_id=? ORDER BY created_at",
        (pack_id, subject_type, subject_id),
    ).fetchall()
    return [dict(r) for r in rows]


def _group_by_kp(attempts: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for a in attempts:
        out.setdefault(a["kp_id"], []).append(a)
    return out


def _q_counts(pack: dict) -> dict[str, int]:
    counts: dict[str, int] = {}
    for q in pack["questions"]:
        counts[q["kp_id"]] = counts.get(q["kp_id"], 0) + 1
    return counts


def _learner_state(conn, pack: dict) -> dict:
    profile = _profile(conn)
    attempts = _attempts_for(conn, pack["id"], "learner", profile["id"])
    by_kp = _group_by_kp(attempts)
    mmap = mastery.kp_mastery_map(pack["kps"], by_kp)
    return {"profile": profile, "attempts": attempts, "by_kp": by_kp, "mmap": mmap}


def _daily_trend(attempts: list[dict], days: int = 14) -> list[dict]:
    today = datetime.now().date()
    buckets = {}
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        buckets[d] = {"date": d.isoformat(), "label": f"{d.month}/{d.day}", "total": 0, "correct": 0}
    for a in attempts:
        try:
            d = datetime.fromisoformat(a["created_at"]).date()
        except (TypeError, ValueError):
            continue
        if d in buckets:
            buckets[d]["total"] += 1
            if a.get("correct"):
                buckets[d]["correct"] += 1
    out = []
    for d in sorted(buckets):
        row = buckets[d]
        row["wrong"] = row["total"] - row["correct"]
        out.append(row)
    return out


def learner_overview(pack_id: str | None) -> dict:
    pack = _pack(pack_id)
    with db.open_db() as conn:
        st = _learner_state(conn, pack)
        favs = _favorite_ids(conn, pack["id"])
    qc = _q_counts(pack)
    kps = []
    for kp in pack["kps"]:
        m = st["mmap"][kp["id"]]
        kps.append({
            "id": kp["id"],
            "title": kp["title"],
            "summary": kp.get("summary", ""),
            "prerequisites": kp.get("prerequisites") or [],
            "question_count": qc.get(kp["id"], 0),
            "mnemonic": kp.get("mnemonic", ""),
            "points": kp.get("points") or [],
            "pitfalls": kp.get("pitfalls") or [],
            "lecture": kp.get("lecture", ""),
            **m,
        })
    attempts = st["attempts"]
    correct_total = sum(1 for a in attempts if a.get("correct"))
    xp = growth.xp_from_attempts(attempts)
    return {
        "pack": packs.public_pack(pack),
        "learner": {"id": st["profile"]["id"], "name": st["profile"]["name"]},
        "stats": mastery.summarize(pack["kps"], st["mmap"]),
        "kps": kps,
        "recommend": mastery.recommend(pack["kps"], st["mmap"]),
        "attempt_total": len(attempts),
        "correct_total": correct_total,
        "accuracy": round(correct_total / len(attempts), 4) if attempts else None,
        "xp": xp,
        "level": growth.level_info(xp),
        "trend": _daily_trend(attempts),
        "favorites_count": len(favs & {q["id"] for q in pack["questions"]}),
    }


def _public_question(pack: dict, q: dict, fav_ids: set[str] | None = None) -> dict:
    kp = _kp_map(pack).get(q["kp_id"], {})
    return {
        "id": q["id"],
        "kp_id": q["kp_id"],
        "kp_title": kp.get("title", ""),
        "type": q.get("type", "single"),
        "tier": q.get("tier", 1),
        "stem": q["stem"],
        "options": q["options"],
        "favorite": bool(fav_ids and q["id"] in fav_ids),
    }


def _question_sort(pack: dict, attempts: list[dict]):
    last_by_q: dict[str, str] = {}
    times_by_q: dict[str, int] = {}
    for a in attempts:
        qid = a["question_id"]
        times_by_q[qid] = times_by_q.get(qid, 0) + 1
        if qid not in last_by_q or a["created_at"] > last_by_q[qid]:
            last_by_q[qid] = a["created_at"]

    def key(q):
        return (q.get("tier", 1), times_by_q.get(q["id"], 0), last_by_q.get(q["id"], ""))

    return key, times_by_q, last_by_q


def learner_practice(pack_id: str | None, kp_id: str | None = None, mode: str = "smart", count: int = 10) -> dict:
    pack = _pack(pack_id)
    count = max(1, min(int(count or 10), 50))
    kpm = _kp_map(pack)
    if kp_id and kp_id not in kpm:
        raise ServiceError(f"找不到知识点：{kp_id}")
    with db.open_db() as conn:
        st = _learner_state(conn, pack)
        favs = _favorite_ids(conn, pack["id"])

    qsort, times_by_q, last_by_q = _question_sort(pack, st["attempts"])
    latest_correct: dict[str, bool] = {}
    for a in st["attempts"]:
        qid = a["question_id"]
        if qid not in latest_correct or a["created_at"] >= last_by_q.get(qid, ""):
            latest_correct[qid] = bool(a["correct"])

    by_kp: dict[str, list[dict]] = {}
    for q in pack["questions"]:
        by_kp.setdefault(q["kp_id"], []).append(q)

    picked: list[dict] = []
    title = ""

    if mode == "wrong":
        title = "错题重练"
        pool = [q for q in pack["questions"] if q["id"] in latest_correct and not latest_correct[q["id"]]]
        pool.sort(key=lambda q: last_by_q.get(q["id"], ""), reverse=True)
        if kp_id:
            pool = [q for q in pool if q["kp_id"] == kp_id]
        picked = pool[:count]
    elif kp_id:
        title = kpm[kp_id]["title"]
        pool = sorted(by_kp.get(kp_id, []), key=qsort)
        picked = pool[:count]
    else:
        title = "智能练习"
        status_rank = {"weak": 0, "consolidating": 1, "new": 2, "due": 3, "mastered": 4}
        ordered_kps = sorted(
            pack["kps"],
            key=lambda k: (status_rank.get(st["mmap"][k["id"]]["status"], 9),
                           st["mmap"][k["id"]]["score"] if st["mmap"][k["id"]]["score"] is not None else 1.0),
        )
        pools = {kp["id"]: sorted(by_kp.get(kp["id"], []), key=qsort) for kp in ordered_kps}
        focus = ordered_kps[:3]
        while len(picked) < count:
            progressed = False
            for kp in focus:
                pool = pools.get(kp["id"]) or []
                if pool:
                    picked.append(pool.pop(0))
                    progressed = True
                    if len(picked) >= count:
                        break
            if not progressed:
                rest = [kp for kp in ordered_kps if pools.get(kp["id"])]
                if not rest:
                    break
                picked.append(pools[rest[0]["id"]].pop(0))

    return {
        "pack": packs.public_pack(pack),
        "mode": mode,
        "kp_id": kp_id,
        "title": title,
        "items": [_public_question(pack, q, favs) for q in picked],
    }


def learner_recite(pack_id: str | None, kp_id: str | None = None, count: int = 0) -> dict:
    """背题模式：直接给出题目、正确答案与解析，按薄弱程度和未做过优先排序。"""
    pack = _pack(pack_id)
    kpm = _kp_map(pack)
    if kp_id and kp_id not in kpm:
        raise ServiceError(f"找不到知识点：{kp_id}")
    with db.open_db() as conn:
        st = _learner_state(conn, pack)
        favs = _favorite_ids(conn, pack["id"])
    qsort, _times, _last = _question_sort(pack, st["attempts"])
    kp_status = {k["id"]: st["mmap"][k["id"]]["status"] for k in pack["kps"]}
    status_rank = {"weak": 0, "consolidating": 1, "new": 2, "due": 3, "mastered": 4}
    kp_order = {k["id"]: i for i, k in enumerate(pack["kps"])}

    pool = [q for q in pack["questions"] if (not kp_id or q["kp_id"] == kp_id)]
    pool.sort(key=lambda q: (
        kp_order.get(q["kp_id"], 0) if kp_id else status_rank.get(kp_status.get(q["kp_id"], "new"), 9),
        kp_order.get(q["kp_id"], 0),
        qsort(q),
    ))
    if count and count > 0:
        pool = pool[:max(1, min(int(count), 300))]
    items = []
    for q in pool:
        pub = _public_question(pack, q, favs)
        pub["answer"] = q["answer"]
        pub["explanation"] = q.get("explanation", "")
        items.append(pub)
    return {
        "pack": packs.public_pack(pack),
        "kp_id": kp_id,
        "title": ("背题 · " + kpm[kp_id]["title"]) if kp_id else "背题模式",
        "items": items,
    }


def submit_answer(payload: dict) -> dict:
    pack = _pack(payload.get("pack_id"))
    qid = payload.get("question_id")
    qm = _question_map(pack)
    if qid not in qm:
        raise ServiceError(f"找不到题目：{qid}")
    q = qm[qid]
    qtype = q.get("type", "single")
    options_len = len(q["options"])
    raw_answer = payload.get("answer")

    if qtype == "multi":
        if not isinstance(raw_answer, list) or not raw_answer:
            raise ServiceError("多选题的 answer 必须是非空选项下标列表")
        if any(isinstance(x, bool) or not isinstance(x, int) or not (0 <= x < options_len) for x in raw_answer):
            raise ServiceError("answer 必须是合法的选项下标")
        answer = sorted(set(raw_answer))
        correct = answer == sorted(q["answer"])
        given_str = json.dumps(answer)
        correct_echo = sorted(q["answer"])
    else:
        if isinstance(raw_answer, bool) or not isinstance(raw_answer, int) or not (0 <= raw_answer < options_len):
            raise ServiceError("answer 必须是合法的选项下标")
        answer = raw_answer
        correct = answer == q["answer"]
        given_str = str(answer)
        correct_echo = q["answer"]

    with db.open_db() as conn:
        profile = _profile(conn)
        conn.execute(
            "INSERT INTO attempts(pack_id, subject_type, subject_id, question_id, kp_id, correct, given, created_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (pack["id"], "learner", profile["id"], qid, q["kp_id"], 1 if correct else 0, given_str, db.now_iso()),
        )
        conn.commit()
        attempts = _attempts_for(conn, pack["id"], "learner", profile["id"])
    kp = _kp_map(pack).get(q["kp_id"], {})
    m = mastery.kp_mastery([a for a in attempts if a["kp_id"] == q["kp_id"]])
    xp_gain = growth.XP_CORRECT if correct else growth.XP_WRONG
    xp = growth.xp_from_attempts(attempts)
    return {
        "correct": correct,
        "given": answer,
        "correct_answer": correct_echo,
        "explanation": q.get("explanation", ""),
        "type": qtype,
        "xp_gain": xp_gain,
        "xp": xp,
        "level": growth.level_info(xp),
        "kp": {
            "id": q["kp_id"],
            "title": kp.get("title", ""),
            "score": m["score"],
            "status": m["status"],
            "status_label": m["status_label"],
            "total": m["total"],
        },
    }


def _wrong_items(pack: dict, attempts: list[dict], kp_id: str | None = None) -> list[dict]:
    qm = _question_map(pack)
    kpm = _kp_map(pack)
    latest: dict[str, dict] = {}
    wrong_times: dict[str, int] = {}
    for a in attempts:
        qid = a["question_id"]
        if a["correct"] == 0:
            wrong_times[qid] = wrong_times.get(qid, 0) + 1
        if qid not in latest or a["created_at"] >= latest[qid]["created_at"]:
            latest[qid] = a
    items = []
    for qid, a in latest.items():
        if a["correct"] == 1 or qid not in qm:
            continue
        q = qm[qid]
        if kp_id and q["kp_id"] != kp_id:
            continue
        kp = kpm.get(q["kp_id"], {})
        qtype = q.get("type", "single")
        items.append({
            "id": qid,
            "kp_id": q["kp_id"],
            "kp_title": kp.get("title", ""),
            "type": qtype,
            "tier": q.get("tier", 1),
            "stem": q["stem"],
            "options": q["options"],
            "answer": q["answer"],
            "correct_answer": _answer_list(q),
            "given": _parse_given(a.get("given"), qtype),
            "explanation": q.get("explanation", ""),
            "wrong_times": wrong_times.get(qid, 0),
            "last_at": a["created_at"],
        })
    items.sort(key=lambda x: x["last_at"], reverse=True)
    return items


def learner_wrongbook(pack_id: str | None) -> dict:
    pack = _pack(pack_id)
    with db.open_db() as conn:
        st = _learner_state(conn, pack)
        favs = _favorite_ids(conn, pack["id"])
    items = _wrong_items(pack, st["attempts"])
    for it in items:
        it["favorite"] = it["id"] in favs
    return {"pack": packs.public_pack(pack), "items": items}


def learner_lecture(pack_id: str | None, kp_id: str) -> dict:
    """专属讲义：口诀、要点、易错、错题回顾。"""
    pack = _pack(pack_id)
    kp = _kp_map(pack).get(kp_id)
    if kp is None:
        raise ServiceError(f"找不到知识点：{kp_id}")
    with db.open_db() as conn:
        st = _learner_state(conn, pack)
    m = st["mmap"][kp["id"]]
    wrongs = _wrong_items(pack, st["attempts"], kp_id=kp_id)[:6]
    prereq_titles = [
        _kp_map(pack).get(pid, {}).get("title", pid) for pid in (kp.get("prerequisites") or [])
    ]
    attempts = st["by_kp"].get(kp["id"], [])
    return {
        "pack": packs.public_pack(pack),
        "kp": {
            "id": kp["id"],
            "title": kp["title"],
            "summary": kp.get("summary", ""),
            "mnemonic": kp.get("mnemonic", ""),
            "points": kp.get("points") or [],
            "pitfalls": kp.get("pitfalls") or [],
            "lecture": kp.get("lecture", ""),
            "prerequisites": kp.get("prerequisites") or [],
            "prerequisite_titles": prereq_titles,
        },
        "mastery": m,
        "attempt_total": len(attempts),
        "wrong_items": wrongs,
    }


def toggle_favorite(payload: dict) -> dict:
    pack = _pack(payload.get("pack_id"))
    qid = payload.get("question_id")
    if qid not in _question_map(pack):
        raise ServiceError(f"找不到题目：{qid}")
    on = bool(payload.get("on"))
    with db.open_db() as conn:
        if on:
            conn.execute(
                "INSERT OR IGNORE INTO favorites(pack_id, question_id, created_at) VALUES(?,?,?)",
                (pack["id"], qid, db.now_iso()),
            )
        else:
            conn.execute("DELETE FROM favorites WHERE pack_id=? AND question_id=?", (pack["id"], qid))
        conn.commit()
    return {"ok": True, "question_id": qid, "on": on}


def learner_favorites(pack_id: str | None) -> dict:
    pack = _pack(pack_id)
    qm = _question_map(pack)
    kpm = _kp_map(pack)
    with db.open_db() as conn:
        rows = conn.execute(
            "SELECT question_id, created_at FROM favorites WHERE pack_id=? ORDER BY id DESC", (pack["id"],)
        ).fetchall()
    items = []
    for r in rows:
        q = qm.get(r["question_id"])
        if not q:
            continue
        items.append({
            "id": q["id"],
            "kp_id": q["kp_id"],
            "kp_title": kpm.get(q["kp_id"], {}).get("title", ""),
            "type": q.get("type", "single"),
            "tier": q.get("tier", 1),
            "stem": q["stem"],
            "options": q["options"],
            "answer": q["answer"],
            "correct_answer": _answer_list(q),
            "explanation": q.get("explanation", ""),
            "favorite": True,
            "created_at": r["created_at"],
        })
    return {"pack": packs.public_pack(pack), "items": items}


def reset_learner(payload: dict) -> dict:
    if payload.get("confirm") != "RESET":
        raise ServiceError("重置需要二次确认")
    pack = _pack(payload.get("pack_id"))
    with db.open_db() as conn:
        cur = conn.execute(
            "DELETE FROM attempts WHERE pack_id=? AND subject_type='learner'", (pack["id"],)
        )
        conn.execute("DELETE FROM favorites WHERE pack_id=?", (pack["id"],))
        conn.commit()
    return {"ok": True, "deleted_attempts": cur.rowcount}


# --------------------------------------------------------------------------- #
# 学习数据备份 / 恢复（JSON）
# --------------------------------------------------------------------------- #

BACKUP_FORMAT = "growth-engine-backup"
BACKUP_VERSION = 1
MAX_IMPORT_ATTEMPTS = 50000
MAX_IMPORT_FAVORITES = 5000


def export_learner(pack_id: str | None) -> dict:
    """导出当前学科包的学习者作答记录与收藏，可被 import_learner 完整恢复。"""
    pack = _pack(pack_id)
    with db.open_db() as conn:
        profile = _profile(conn)
        attempts = conn.execute(
            "SELECT question_id, kp_id, correct, given, created_at FROM attempts "
            "WHERE pack_id=? AND subject_type='learner' AND subject_id=? ORDER BY id",
            (pack["id"], profile["id"]),
        ).fetchall()
        favorites = conn.execute(
            "SELECT question_id, created_at FROM favorites WHERE pack_id=? ORDER BY id",
            (pack["id"],),
        ).fetchall()
    return {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "exported_at": db.now_iso(),
        "pack_id": pack["id"],
        "pack_name": pack.get("name", ""),
        "profile_name": profile["name"],
        "attempts": [dict(r) for r in attempts],
        "favorites": [dict(r) for r in favorites],
    }


def _normalize_backup_time(value, index: int, kind: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ServiceError(f"{kind}第 {index} 条缺少合法的 created_at")
    try:
        dt = datetime.fromisoformat(value.strip())
    except ValueError:
        raise ServiceError(f"{kind}第 {index} 条的 created_at 不是合法时间：{value!r}")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return dt.isoformat(timespec="seconds")


def import_learner(payload: dict, mode: str = "replace") -> dict:
    """恢复 JSON 备份。默认 replace：覆盖当前 profile 在该学科包下的作答与收藏。"""
    if not isinstance(payload, dict):
        raise ServiceError("备份内容必须是一个 JSON 对象")
    if payload.get("format") != BACKUP_FORMAT:
        raise ServiceError("不是学习系统导出的备份文件（format 不匹配）")
    if payload.get("version") != BACKUP_VERSION:
        raise ServiceError(f"不支持的备份版本：{payload.get('version')!r}")
    if mode not in ("replace", "merge"):
        raise ServiceError("导入模式只能是 replace 或 merge")
    pack = _pack(payload.get("pack_id"))
    qm = _question_map(pack)

    raw_attempts = payload.get("attempts") or []
    raw_favorites = payload.get("favorites") or []
    if not isinstance(raw_attempts, list) or not isinstance(raw_favorites, list):
        raise ServiceError("备份里的 attempts / favorites 必须是列表")
    if len(raw_attempts) > MAX_IMPORT_ATTEMPTS:
        raise ServiceError(f"备份里的作答记录超过上限（{MAX_IMPORT_ATTEMPTS} 条）")
    if len(raw_favorites) > MAX_IMPORT_FAVORITES:
        raise ServiceError(f"备份里的收藏超过上限（{MAX_IMPORT_FAVORITES} 条）")

    attempts: list[tuple] = []
    skipped_attempts = 0
    for i, item in enumerate(raw_attempts, 1):
        if not isinstance(item, dict):
            raise ServiceError(f"作答记录第 {i} 条必须是对象")
        qid = item.get("question_id")
        if qid not in qm:
            skipped_attempts += 1
            continue
        correct = item.get("correct")
        if isinstance(correct, bool):
            correct = int(correct)
        if correct not in (0, 1):
            raise ServiceError(f"作答记录第 {i} 条的 correct 只能是 0 或 1")
        given = item.get("given", "")
        if given is None:
            given = ""
        if not isinstance(given, str):
            given = json.dumps(given, ensure_ascii=False)
        if len(given) > 500:
            raise ServiceError(f"作答记录第 {i} 条的 given 过长")
        created_at = _normalize_backup_time(item.get("created_at"), i, "作答记录")
        attempts.append((qid, qm[qid]["kp_id"], correct, given, created_at))

    favorites: list[tuple] = []
    seen_fav: set[str] = set()
    skipped_favorites = 0
    for i, item in enumerate(raw_favorites, 1):
        if isinstance(item, str):
            qid = item
            created_at = db.now_iso()
        elif isinstance(item, dict):
            qid = item.get("question_id")
            created_at = _normalize_backup_time(item.get("created_at") or db.now_iso(), i, "收藏")
        else:
            raise ServiceError(f"收藏第 {i} 条格式不合法")
        if qid not in qm:
            skipped_favorites += 1
            continue
        if qid in seen_fav:
            skipped_favorites += 1
            continue
        seen_fav.add(qid)
        favorites.append((pack["id"], qid, created_at))

    with db.open_db() as conn:
        profile = _profile(conn)
        if mode == "replace":
            conn.execute(
                "DELETE FROM attempts WHERE pack_id=? AND subject_type='learner' AND subject_id=?",
                (pack["id"], profile["id"]),
            )
            conn.execute("DELETE FROM favorites WHERE pack_id=?", (pack["id"],))
        for qid, kp_id, correct, given, created_at in attempts:
            conn.execute(
                "INSERT INTO attempts(pack_id, subject_type, subject_id, question_id, kp_id, correct, given, created_at)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (pack["id"], "learner", profile["id"], qid, kp_id, correct, given, created_at),
            )
        fav_added = 0
        for pack_id, qid, created_at in favorites:
            cur = conn.execute(
                "INSERT OR IGNORE INTO favorites(pack_id, question_id, created_at) VALUES(?,?,?)",
                (pack_id, qid, created_at),
            )
            fav_added += cur.rowcount
        conn.commit()
    return {
        "ok": True,
        "mode": mode,
        "pack_id": pack["id"],
        "added_attempts": len(attempts),
        "added_favorites": fav_added,
        "skipped_attempts": skipped_attempts,
        "skipped_favorites": skipped_favorites,
    }


def health() -> dict:
    """健康检查：给 Docker / 反向代理探活用，不返回任何隐私数据。"""
    from . import __version__

    with db.open_db() as conn:
        conn.execute("SELECT 1").fetchone()
        version = db.get_user_version(conn)
    return {"status": "ok", "version": __version__, "schema_version": version}


# --------------------------------------------------------------------------- #
# 教学者视角
# --------------------------------------------------------------------------- #

def _class_and_students(conn, class_id: int) -> tuple[dict, list[dict]]:
    cls = conn.execute("SELECT * FROM classes WHERE id=?", (class_id,)).fetchone()
    if cls is None:
        raise ServiceError(f"找不到班级：{class_id}")
    students = [dict(r) for r in conn.execute(
        "SELECT * FROM students WHERE class_id=? ORDER BY seat_no, id", (class_id,)
    ).fetchall()]
    return dict(cls), students


def create_class(payload: dict) -> dict:
    name = (payload.get("name") or "").strip()
    pack_id = payload.get("pack_id")
    if not name:
        raise ServiceError("请填写班级名称")
    pack = _pack(pack_id)
    note = (payload.get("note") or "").strip()
    with db.open_db() as conn:
        cur = conn.execute(
            "INSERT INTO classes(name, pack_id, note, created_at) VALUES(?,?,?,?)",
            (name, pack["id"], note, db.now_iso()),
        )
        conn.commit()
        class_id = cur.lastrowid
    return {"id": class_id, "name": name, "pack_id": pack["id"], "note": note, "student_count": 0}


def add_students(payload: dict) -> dict:
    class_id = int(payload.get("class_id") or 0)
    text = payload.get("text") or ""
    if not class_id:
        raise ServiceError("缺少 class_id")
    lines = [ln.strip() for ln in str(text).replace("\r", "\n").split("\n") if ln.strip()]
    if not lines:
        raise ServiceError("请粘贴学生名单，一行一个")
    with db.open_db() as conn:
        cls = conn.execute("SELECT * FROM classes WHERE id=?", (class_id,)).fetchone()
        if cls is None:
            raise ServiceError(f"找不到班级：{class_id}")
        existing_rows = conn.execute("SELECT name, seat_no FROM students WHERE class_id=?", (class_id,)).fetchall()
        existing_names = {r["name"] for r in existing_rows}
        max_no = 0
        for r in existing_rows:
            try:
                max_no = max(max_no, int(str(r["seat_no"]).strip()))
            except (TypeError, ValueError):
                pass
        next_no = max_no + 1
        added = 0
        skipped = 0
        for line in lines:
            m = re.match(r"^(\d+)[\s\.、,，:：\-]+(.+)$", line)
            if m:
                seat_no = m.group(1).zfill(2)
                name = m.group(2).strip()
            else:
                seat_no = f"{next_no:02d}"
                name = line
            if not name:
                continue
            if name in existing_names:
                skipped += 1
                continue
            next_no += 1
            existing_names.add(name)
            conn.execute("INSERT INTO students(class_id, name, seat_no) VALUES(?,?,?)", (class_id, name, seat_no))
            added += 1
        conn.commit()
    return {"ok": True, "added": added, "skipped": skipped}


def teacher_overview(class_id: int) -> dict:
    if not class_id:
        raise ServiceError("缺少 class_id")
    pack_id = None
    with db.open_db() as conn:
        cls, students = _class_and_students(conn, int(class_id))
        pack_id = cls["pack_id"]
        pack = _pack(pack_id)
        attempts = [dict(r) for r in conn.execute(
            "SELECT * FROM attempts WHERE pack_id=? AND subject_type='student' ORDER BY created_at",
            (pack_id,),
        ).fetchall()]
    pack = _pack(pack_id)
    student_ids = {s["id"] for s in students}
    attempts = [a for a in attempts if a["subject_id"] in student_ids]

    by_student: dict[int, dict[str, list[dict]]] = {s["id"]: {} for s in students}
    for a in attempts:
        by_student.setdefault(a["subject_id"], {}).setdefault(a["kp_id"], []).append(a)

    kps = pack["kps"]
    per_student_mastery: dict[int, dict[str, dict]] = {}
    for s in students:
        per_student_mastery[s["id"]] = mastery.kp_mastery_map(kps, by_student.get(s["id"], {}))

    student_rows = []
    kp_students: dict[str, list[tuple[dict, dict]]] = {kp["id"]: [] for kp in kps}
    for s in students:
        mm = per_student_mastery[s["id"]]
        scores = [m["score"] for m in mm.values() if m["score"] is not None]
        counts = {"mastered": 0, "consolidating": 0, "weak": 0, "new": 0, "due": 0}
        for m in mm.values():
            counts[m["status"]] = counts.get(m["status"], 0) + 1
        weakest = None
        for kp in kps:
            m = mm[kp["id"]]
            kp_students[kp["id"]].append((s, m))
            if m["score"] is not None and m["status"] in ("weak", "consolidating"):
                if weakest is None or m["score"] < weakest["score"]:
                    weakest = {"id": kp["id"], "title": kp["title"], "score": m["score"], "status": m["status"]}
        stu_attempts = sum(len(v) for v in by_student.get(s["id"], {}).values())
        student_rows.append({
            "id": s["id"],
            "name": s["name"],
            "seat_no": s.get("seat_no", ""),
            "attempts": stu_attempts,
            "mastered": counts["mastered"],
            "consolidating": counts["consolidating"],
            "weak": counts["weak"],
            "new": counts["new"],
            "avg_score": round(sum(scores) / len(scores), 4) if scores else None,
            "weakest_kp": weakest,
        })

    kp_rows = []
    for kp in kps:
        pairs = kp_students[kp["id"]]
        dist = {"mastered": 0, "consolidating": 0, "weak": 0, "new": 0, "due": 0}
        scores = []
        for _s, m in pairs:
            dist[m["status"]] = dist.get(m["status"], 0) + 1
            if m["score"] is not None:
                scores.append(m["score"])
        avg = round(sum(scores) / len(scores), 4) if scores else None
        n = len(students) or 1
        kp_rows.append({
            "id": kp["id"],
            "title": kp["title"],
            "summary": kp.get("summary", ""),
            "avg_score": avg,
            "mastered_rate": round(dist["mastered"] / n, 4),
            "weak_count": dist["weak"],
            "new_count": dist["new"],
            "distribution": dist,
        })

    ranked = sorted(kp_rows, key=lambda k: (k["avg_score"] if k["avg_score"] is not None else 2.0, -k["weak_count"]))
    for i, row in enumerate(ranked, 1):
        row["weak_rank"] = i

    all_scores = [r["avg_score"] for r in student_rows if r["avg_score"] is not None]
    total_pairs = len(students) * max(1, len(kps))
    mastered_pairs = sum(r["mastered"] for r in student_rows)
    attempted_pairs = sum(1 for s in students for kp in kps if per_student_mastery[s["id"]][kp["id"]]["total"] > 0)

    return {
        "class": cls,
        "pack": packs.public_pack(pack),
        "stats": {
            "students": len(students),
            "avg_score": round(sum(all_scores) / len(all_scores), 4) if all_scores else None,
            "mastered_rate": round(mastered_pairs / total_pairs, 4) if students else 0,
            "coverage": round(attempted_pairs / total_pairs, 4) if students else 0,
            "weak_incidents": sum(r["weak"] for r in student_rows),
        },
        "kps": kp_rows,
        "weak_ranking": [r["id"] for r in ranked],
        "students": student_rows,
    }


def teacher_kp_detail(class_id: int, kp_id: str) -> dict:
    with db.open_db() as conn:
        cls, students = _class_and_students(conn, int(class_id))
        pack = _pack(cls["pack_id"])
        kp = _kp_map(pack).get(kp_id)
        if kp is None:
            raise ServiceError(f"找不到知识点：{kp_id}")
        attempts = [dict(r) for r in conn.execute(
            "SELECT * FROM attempts WHERE pack_id=? AND subject_type='student' AND kp_id=? ORDER BY created_at",
            (pack["id"], kp_id),
        ).fetchall()]
    student_ids = {s["id"] for s in students}
    by_student: dict[int, list[dict]] = {}
    for a in attempts:
        if a["subject_id"] in student_ids:
            by_student.setdefault(a["subject_id"], []).append(a)
    rows = []
    for s in students:
        m = mastery.kp_mastery(by_student.get(s["id"], []))
        rows.append({"student_id": s["id"], "name": s["name"], "seat_no": s.get("seat_no", ""), **m})
    status_rank = {"weak": 0, "consolidating": 1, "new": 2, "due": 3, "mastered": 4}
    rows.sort(key=lambda r: (status_rank.get(r["status"], 9), r["score"] if r["score"] is not None else 1.0))
    dist = {"mastered": 0, "consolidating": 0, "weak": 0, "new": 0, "due": 0}
    scores = []
    for r in rows:
        dist[r["status"]] += 1
        if r["score"] is not None:
            scores.append(r["score"])
    return {
        "kp": {
            "id": kp["id"],
            "title": kp["title"],
            "summary": kp.get("summary", ""),
            "mnemonic": kp.get("mnemonic", ""),
            "points": kp.get("points") or [],
            "pitfalls": kp.get("pitfalls") or [],
        },
        "class": cls,
        "pack": packs.public_pack(pack),
        "avg_score": round(sum(scores) / len(scores), 4) if scores else None,
        "distribution": dist,
        "students": rows,
    }


def teacher_student_detail(student_id: int) -> dict:
    with db.open_db() as conn:
        stu = conn.execute("SELECT * FROM students WHERE id=?", (int(student_id),)).fetchone()
        if stu is None:
            raise ServiceError(f"找不到学生：{student_id}")
        stu = dict(stu)
        cls = dict(conn.execute("SELECT * FROM classes WHERE id=?", (stu["class_id"],)).fetchone())
        pack = _pack(cls["pack_id"])
        attempts = [dict(r) for r in conn.execute(
            "SELECT * FROM attempts WHERE pack_id=? AND subject_type='student' AND subject_id=? ORDER BY created_at DESC",
            (pack["id"], stu["id"]),
        ).fetchall()]
    by_kp = _group_by_kp(attempts)
    mmap = mastery.kp_mastery_map(pack["kps"], by_kp)
    qm = _question_map(pack)
    recent = []
    for a in attempts[:30]:
        q = qm.get(a["question_id"], {})
        recent.append({
            "question_id": a["question_id"],
            "stem": q.get("stem", ""),
            "kp_title": _kp_map(pack).get(a["kp_id"], {}).get("title", ""),
            "correct": bool(a["correct"]),
            "created_at": a["created_at"],
        })
    return {
        "student": stu,
        "class": cls,
        "pack": packs.public_pack(pack),
        "kps": [{"id": kp["id"], "title": kp["title"], "summary": kp.get("summary", "")} for kp in pack["kps"]],
        "mastery": mmap,
        "summary": mastery.summarize(pack["kps"], mmap),
        "attempt_total": len(attempts),
        "recent": recent,
    }


def create_paper(payload: dict) -> dict:
    class_id = payload.get("class_id")
    kp_ids = payload.get("kp_ids") or []
    count_per_kp = int(payload.get("count_per_kp") or 2)
    count_per_kp = max(1, min(count_per_kp, 10))
    if not class_id or not kp_ids:
        raise ServiceError("请选择班级和至少一个知识点")
    with db.open_db() as conn:
        cls, _students = _class_and_students(conn, int(class_id))
        pack = _pack(cls["pack_id"])
        kpm = _kp_map(pack)
        unknown = [k for k in kp_ids if k not in kpm]
        if unknown:
            raise ServiceError(f"找不到知识点：{', '.join(unknown)}")
        by_kp: dict[str, list[dict]] = {}
        for q in pack["questions"]:
            by_kp.setdefault(q["kp_id"], []).append(q)
        picked: list[dict] = []
        rng = random.SystemRandom()
        for kp_id in kp_ids:
            pool = list(by_kp.get(kp_id, []))
            rng.shuffle(pool)
            picked.extend(pool[:count_per_kp])
        if not picked:
            raise ServiceError("所选知识点下没有题目")
        title = payload.get("title") or ("练习卷 · " + "、".join(kpm[k]["title"] for k in kp_ids[:3]) + ("…" if len(kp_ids) > 3 else ""))
        cur = conn.execute(
            "INSERT INTO papers(class_id, title, kp_ids, question_ids, created_at) VALUES(?,?,?,?,?)",
            (int(class_id), title, json.dumps(kp_ids, ensure_ascii=False), json.dumps([q["id"] for q in picked]), db.now_iso()),
        )
        paper_id = cur.lastrowid
        conn.commit()
    return get_paper(paper_id)


def get_paper(paper_id: int) -> dict:
    with db.open_db() as conn:
        row = conn.execute("SELECT * FROM papers WHERE id=?", (int(paper_id),)).fetchone()
        if row is None:
            raise ServiceError(f"找不到试卷：{paper_id}")
        paper = dict(row)
        cls = dict(conn.execute("SELECT * FROM classes WHERE id=?", (paper["class_id"],)).fetchone())
        pack = _pack(cls["pack_id"])
    qm = _question_map(pack)
    kpm = _kp_map(pack)
    items = []
    for i, qid in enumerate(json.loads(paper["question_ids"]), 1):
        q = qm.get(qid)
        if not q:
            continue
        items.append({
            "no": i,
            "id": qid,
            "kp_id": q["kp_id"],
            "kp_title": kpm.get(q["kp_id"], {}).get("title", ""),
            "type": q.get("type", "single"),
            "tier": q.get("tier", 1),
            "stem": q["stem"],
            "options": q["options"],
            "answer": q["answer"],
            "explanation": q.get("explanation", ""),
        })
    return {
        "id": paper["id"],
        "title": paper["title"],
        "created_at": paper["created_at"],
        "class": cls,
        "kp_ids": json.loads(paper["kp_ids"]),
        "items": items,
    }


def list_papers(class_id: int | None = None) -> dict:
    with db.open_db() as conn:
        sql = (
            "SELECT p.*, c.name AS class_name FROM papers p LEFT JOIN classes c ON c.id=p.class_id "
        )
        if class_id:
            rows = conn.execute(sql + "WHERE p.class_id=? ORDER BY p.id DESC LIMIT 30", (int(class_id),)).fetchall()
        else:
            rows = conn.execute(sql + "ORDER BY p.id DESC LIMIT 30").fetchall()
    items = []
    for r in rows:
        try:
            qn = len(json.loads(r["question_ids"]))
        except (TypeError, ValueError):
            qn = 0
        items.append({
            "id": r["id"],
            "title": r["title"],
            "class_id": r["class_id"],
            "class_name": r["class_name"] or "",
            "question_count": qn,
            "created_at": r["created_at"],
        })
    return {"items": items}