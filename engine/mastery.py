"""掌握度判定规则（纯函数，无副作用）。

所有视角共用这一套规则：
- 学习者视角：某个知识点（kp）在「我」身上的掌握度
- 教学者视角：同一个知识点在班里每个学生身上的掌握度

规则摘要：
1. 只看每个知识点最近的 WINDOW 次作答，越近权重越高（DECAY 衰减）。
2. 加权正确率 >= 85% 且累计作答 >= 2 次 → 已掌握
   >= 60% → 待巩固
   < 60%  → 待攻克
3. 已掌握之后超过 STALE_DAYS 天没再练 → 待复习（提示该复习了）。
"""

from __future__ import annotations

from datetime import datetime, timedelta

DECAY = 0.80
WINDOW = 5
MASTERED_THRESHOLD = 0.85
CONSOLIDATING_THRESHOLD = 0.60
MIN_ATTEMPTS_FOR_MASTERED = 2
STALE_DAYS = 21

STATUS_LABELS = {
    "new": "未开始",
    "weak": "待攻克",
    "consolidating": "待巩固",
    "mastered": "已掌握",
    "due": "待复习",
}

STATUS_ORDER = ["weak", "consolidating", "new", "due", "mastered"]


def _parse(ts: str) -> datetime:
    try:
        return datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return datetime.now()


def kp_mastery(attempts: list[dict], now: datetime | None = None) -> dict:
    """计算单个知识点的掌握度。

    attempts: [{"correct": bool, "created_at": "2026-12-28T10:00:00+08:00"}, ...]
    返回: {score, status, status_label, total, recent_correct, stale, last_at}
    """
    if not attempts:
        return {
            "score": None,
            "status": "new",
            "status_label": STATUS_LABELS["new"],
            "total": 0,
            "recent_correct": 0,
            "stale": False,
            "last_at": None,
        }

    ordered = sorted(attempts, key=lambda a: a.get("created_at") or "", reverse=True)
    recent = ordered[:WINDOW]
    weights = [DECAY ** i for i in range(len(recent))]
    weight_sum = sum(weights)
    hits = sum(w for w, a in zip(weights, recent) if a.get("correct"))
    score = round(hits / weight_sum, 4) if weight_sum else 0.0

    total = len(ordered)
    recent_correct = sum(1 for a in recent if a.get("correct"))

    if score >= MASTERED_THRESHOLD and total >= MIN_ATTEMPTS_FOR_MASTERED:
        status = "mastered"
    elif score >= CONSOLIDATING_THRESHOLD:
        status = "consolidating"
    else:
        status = "weak"

    stale = False
    if status == "mastered":
        base = now or datetime.now()
        last = _parse(ordered[0].get("created_at"))
        if last.tzinfo is not None and base.tzinfo is None:
            last = last.replace(tzinfo=None)
        if base - last > timedelta(days=STALE_DAYS):
            stale = True
            status = "due"

    return {
        "score": score,
        "status": status,
        "status_label": STATUS_LABELS[status],
        "total": total,
        "recent_correct": recent_correct,
        "stale": stale,
        "last_at": ordered[0].get("created_at"),
    }


def kp_mastery_map(kps: list[dict], attempts_by_kp: dict[str, list[dict]], now: datetime | None = None) -> dict[str, dict]:
    """批量计算，返回 {kp_id: mastery}。kps 用来保证没有作答记录的知识点也出现。"""
    out = {}
    for kp in kps:
        out[kp["id"]] = kp_mastery(attempts_by_kp.get(kp["id"], []), now=now)
    return out


def summarize(kps: list[dict], mastery_map: dict[str, dict]) -> dict:
    """汇总一组知识点的掌握情况。"""
    counts = {"mastered": 0, "consolidating": 0, "weak": 0, "new": 0, "due": 0}
    scores = []
    for kp in kps:
        m = mastery_map.get(kp["id"]) or kp_mastery([])
        counts[m["status"]] = counts.get(m["status"], 0) + 1
        if m["score"] is not None:
            scores.append(m["score"])
    attempted = len(scores)
    avg = round(sum(scores) / attempted, 4) if attempted else None
    return {
        "kp_total": len(kps),
        "mastered": counts["mastered"],
        "consolidating": counts["consolidating"],
        "weak": counts["weak"],
        "new": counts["new"],
        "due": counts["due"],
        "avg_score": avg,
    }


def recommend(kps: list[dict], mastery_map: dict[str, dict]) -> dict | None:
    """推荐下一个该练的知识点。

    优先级：待攻克 → 待复习 → 待巩固 → 新知识点（前置已掌握/待巩固优先）→ 已掌握里正确率最低的。
    """
    if not kps:
        return None

    by_id = {kp["id"]: kp for kp in kps}
    ready = set()
    for kp in kps:  # 按包内顺序，前置一般在前面
        m = mastery_map.get(kp["id"], {})
        prereqs = kp.get("prerequisites") or []
        if all(p in ready for p in prereqs):
            ready.add(kp["id"])

    def rank(kp):
        m = mastery_map.get(kp["id"], {})
        status = m.get("status", "new")
        score = m.get("score")
        locked = kp["id"] not in ready
        return (
            1 if locked else 0,
            STATUS_ORDER.index(status) if status in STATUS_ORDER else 99,
            score if score is not None else 1.0,
        )

    best = sorted(kps, key=rank)[0]
    m = mastery_map.get(best["id"], {})
    status = m.get("status", "new")
    score = m.get("score")
    reasons = {
        "weak": f"最近正确率 {int(round((score or 0) * 100))}%，先把这块补上",
        "due": f"已掌握但超过 {STALE_DAYS} 天没练，复习一下防忘",
        "consolidating": f"正确率 {int(round((score or 0) * 100))}%，再练几题就稳了",
        "new": "还没开始，按顺序拿下它",
        "mastered": "全部掌握得不错，挑正确率最低的保持手感",
    }
    return {
        "kp_id": best["id"],
        "kp_title": best.get("title", best["id"]),
        "status": status,
        "status_label": STATUS_LABELS.get(status, status),
        "score": score,
        "reason": reasons.get(status, ""),
    }


def status_from_rate(acc: float, attempts: int) -> str:
    """根据正确率直接给状态（用于试卷/汇总类场景）。"""
    if attempts == 0:
        return "new"
    if acc >= MASTERED_THRESHOLD and attempts >= MIN_ATTEMPTS_FOR_MASTERED:
        return "mastered"
    if acc >= CONSOLIDATING_THRESHOLD:
        return "consolidating"
    return "weak"