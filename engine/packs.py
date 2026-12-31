"""学科包（subject pack）加载与校验。

一个学科包 = 一套知识点 + 一套题 + 元信息，放在 packs/<pack_id>/ 下：
    pack.json      知识点与包元信息
    questions.json 题目列表

通用系统不内置任何具体学科内容，示例包和用户自己的包走同一套格式。
"""

from __future__ import annotations

import json
from pathlib import Path

from . import paths


class PackError(ValueError):
    pass


def _read_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


QUESTION_TYPES = ("single", "multi", "judge")


def _validate_answer(qid: str, q: dict, options: list) -> None:
    qtype = q.get("type") or "single"
    if qtype not in QUESTION_TYPES:
        raise PackError(f"{qid}: 不支持的题型 {qtype}（可用：single / multi / judge）")
    ans = q.get("answer")
    if qtype == "multi":
        if not isinstance(ans, list) or not ans:
            raise PackError(f"{qid}: 多选题的 answer 必须是非空下标列表，例如 [0, 2]")
        if any(isinstance(a, bool) or not isinstance(a, int) or not (0 <= a < len(options)) for a in ans):
            raise PackError(f"{qid}: 多选题 answer 里有非法选项下标")
        if len(set(ans)) != len(ans):
            raise PackError(f"{qid}: 多选题 answer 有重复下标")
    else:
        if isinstance(ans, bool) or not isinstance(ans, int) or not (0 <= ans < len(options)):
            raise PackError(f"{qid}: answer 必须是合法选项下标")


def validate_pack(pack: dict, questions: list[dict]) -> None:
    pid = pack.get("id")
    if not pid or not isinstance(pid, str):
        raise PackError("pack.json 缺少 id")
    if not pack.get("name"):
        raise PackError(f"{pid}: 缺少 name")
    kps = pack.get("kps")
    if not isinstance(kps, list) or not kps:
        raise PackError(f"{pid}: kps 必须是非空列表")

    kp_ids = []
    for kp in kps:
        if not kp.get("id") or not kp.get("title"):
            raise PackError(f"{pid}: 存在缺少 id/title 的知识点")
        kp_ids.append(kp["id"])
    if len(set(kp_ids)) != len(kp_ids):
        raise PackError(f"{pid}: 知识点 id 有重复")
    kp_set = set(kp_ids)
    for kp in kps:
        for p in kp.get("prerequisites") or []:
            if p not in kp_set:
                raise PackError(f"{pid}: 知识点 {kp['id']} 的前置 {p} 不存在")

    if not isinstance(questions, list) or not questions:
        raise PackError(f"{pid}: questions.json 必须是非空列表")
    qids = set()
    for q in questions:
        qid = q.get("id")
        if not qid:
            raise PackError(f"{pid}: 存在缺少 id 的题目")
        if qid in qids:
            raise PackError(f"{pid}: 题目 id 重复：{qid}")
        qids.add(qid)
        if q.get("kp_id") not in kp_set:
            raise PackError(f"{pid}: 题目 {qid} 的 kp_id 不存在：{q.get('kp_id')}")
        if not q.get("stem"):
            raise PackError(f"{pid}: 题目 {qid} 缺少题干")
        if q.get("type") == "judge" and not q.get("options"):
            q["options"] = ["正确", "错误"]
        options = q.get("options")
        if not isinstance(options, list) or len(options) < 2:
            raise PackError(f"{pid}: 题目 {qid} 至少要有 2 个选项")
        _validate_answer(qid, q, options)


def normalize_question(q: dict) -> dict:
    """补齐默认字段：题型默认 single、难度档默认 1、多选答案排好序。"""
    out = dict(q)
    qtype = out.get("type") or "single"
    out["type"] = qtype
    out.setdefault("tier", 1)
    if qtype == "multi":
        out["answer"] = sorted(out["answer"])
    return out


def load_packs() -> dict[str, dict]:
    """读取 packs 目录下的全部学科包，返回 {pack_id: {meta..., kps, questions}}。"""
    result: dict[str, dict] = {}
    root = Path(paths.PACKS_DIR)
    if not root.exists():
        return result
    for sub in sorted(root.iterdir()):
        if not sub.is_dir() or sub.name.startswith((".", "_")):
            continue
        pack_file = sub / "pack.json"
        q_file = sub / "questions.json"
        if not pack_file.exists() or not q_file.exists():
            continue
        pack = _read_json(pack_file)
        questions = _read_json(q_file)
        validate_pack(pack, questions)
        questions = [normalize_question(q) for q in questions]
        pack = dict(pack)
        pack.setdefault("id", sub.name)
        pack.setdefault("description", "")
        pack.setdefault("subject", "")
        pack["questions"] = questions
        result[pack["id"]] = pack
    return result


def public_pack(pack: dict) -> dict:
    """给前端用的包摘要（不含答案与题目）。"""
    return {
        "id": pack["id"],
        "name": pack["name"],
        "subject": pack.get("subject", ""),
        "description": pack.get("description", ""),
        "version": pack.get("version", ""),
        "kp_count": len(pack.get("kps", [])),
        "question_count": len(pack.get("questions", [])),
    }