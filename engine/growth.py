"""等级与经验：沿用原版「答对 +10、答错 +1」的只涨不回退规则。

经验只来自真实作答记录（attempts），不设签到、不设倒计时。
等级 Lv.0–Lv.9 共十档，阈值可以按自己的学科调整。
"""

from __future__ import annotations

XP_CORRECT = 10
XP_WRONG = 1

LEVEL_XP = [0, 60, 150, 300, 500, 800, 1200, 1700, 2300, 3000]
LEVEL_TITLES = [
    "初识", "入门", "渐入佳境", "稳步积累", "小有心得",
    "融会贯通", "炉火纯青", "登堂入室", "游刃有余", "学有所成",
]


def xp_from_attempts(attempts: list[dict]) -> int:
    return sum(XP_CORRECT if a.get("correct") else XP_WRONG for a in attempts)


def level_info(xp: int) -> dict:
    """返回当前等级、称号、本级进度与下一档还差多少经验。"""
    xp = max(0, int(xp or 0))
    idx = 0
    for i, threshold in enumerate(LEVEL_XP):
        if xp >= threshold:
            idx = i
        else:
            break
    cur = LEVEL_XP[idx]
    is_max = idx >= len(LEVEL_XP) - 1
    nxt = None if is_max else LEVEL_XP[idx + 1]
    progress = 1.0 if is_max else round((xp - cur) / (nxt - cur), 4)
    return {
        "xp": xp,
        "level": idx,
        "title": LEVEL_TITLES[idx],
        "level_xp": cur,
        "next_xp": nxt,
        "to_next": 0 if is_max else nxt - xp,
        "progress": progress,
        "is_max": is_max,
        "ladder": [
            {"level": i, "xp": LEVEL_XP[i], "title": LEVEL_TITLES[i]}
            for i in range(len(LEVEL_XP))
        ],
    }