# -*- coding: utf-8 -*-
"""成长 RPG 引擎（只读）

从本地教学资料根目录读取知识库、总题库、千人千卷数据与最新出卷结果，
计算班级总览和每个学生的角色状态（等级、经验、五维职业、主副本、技能树）。
不写回原始文件，也不把学生姓名或成绩提交到仓库。
"""
from __future__ import annotations

import ast
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from . import paths, teaching


def _sheet_records(path: Path, sheet_name: str | None = None) -> list[dict]:
    """用标准库读取 xlsx 工作表，返回按表头名组织的行字典列表。"""
    rows = teaching._xlsx_rows(path, sheet_name)
    if not rows:
        return []
    header = rows[0]
    cols = {str(v).strip(): k for k, v in header.items() if v is not None and str(v).strip()}
    out: list[dict] = []
    for raw in rows[1:]:
        rec = {}
        for name, col in cols.items():
            val = raw.get(col, "")
            rec[name] = val if val != "" else None
        out.append(rec)
    return out

# ----------------------------------------------------------------------------
# 常量 / 规则（游戏引擎的“规则配置”）
# ----------------------------------------------------------------------------
LEVELS = [
    {"lv": 1, "name": "起步", "min": 0, "max": 45},
    {"lv": 2, "name": "筑基", "min": 45, "max": 60},
    {"lv": 3, "name": "进阶", "min": 60, "max": 75},
    {"lv": 4, "name": "冲刺", "min": 75, "max": 100},
]
LEVEL_THRESHOLDS = [45, 60, 75, 85]
EXP_RULE = {"1": 10, "2": 20, "3": 30}
DIM_ORDER = ["语音", "词汇", "语法", "交际", "读写"]
CLASS_BY_DIM = {
    "语音": "音律游侠",
    "词汇": "词汇猎人",
    "语法": "语法术士",
    "交际": "交际骑士",
    "读写": "书页贤者",
}


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def find_root() -> Path | None:
    """使用教学中心同一套根目录配置：data/teaching.json 或环境变量。"""
    return teaching._root()


@dataclass
class Source:
    id: str
    name: str
    path: str
    kind: str
    status: str = "connected"
    records: int | str = 0
    modified: str = ""
    note: str = ""
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "name": self.name, "path": self.path, "kind": self.kind,
            "status": self.status, "records": self.records, "modified": self.modified,
            "note": self.note, "detail": self.detail,
        }


class RPGEngine:
    def __init__(self, root: Path | None = None):
        resolved = Path(root) if root else find_root()
        self.root = resolved if resolved is not None else Path(".")
        self.configured = resolved is not None
        self.sources: list[Source] = []
        self.scan_log: list[str] = []
        self.world: dict[str, Any] = {}

    # ------------------------- 基础工具 -------------------------
    def rel(self, p: Path) -> str:
        try:
            return str(p.relative_to(self.root))
        except Exception:
            return str(p)

    def mtime(self, p: Path) -> str:
        try:
            return datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        except Exception:
            return ""

    def add_source(self, sid: str, name: str, path: Path, kind: str, records=0, note="", detail="", status="connected"):
        self.sources.append(Source(
            id=sid, name=name, path=str(path), kind=kind, status=status,
            records=records, modified=self.mtime(path) if path.exists() else "",
            note=note, detail=detail,
        ))

    def read_json(self, path: Path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _class_dir(self):
        """优先沿用教学配置的班级目录；显式传入其他 root 时只在该 root 内解析。"""
        if self.root == teaching._root():
            cd = teaching._class_dir()
            if cd:
                return cd
        base = self.root / "英语教学档案" / "00_班级资料"
        if not base.is_dir():
            return None
        candidates = []
        try:
            for grade in sorted(base.iterdir()):
                if not grade.is_dir() or grade.name.startswith("."):
                    continue
                for cls in sorted(grade.iterdir()):
                    if cls.is_dir() and (cls / "03_成绩分析").is_dir():
                        candidates.append(cls)
        except OSError:
            return None
        return candidates[0] if candidates else None

    def _class_name(self) -> str:
        class_dir = self._class_dir()
        if self.root == teaching._root():
            name = teaching._class_name()
            if name:
                return name
        if class_dir:
            summary = class_dir.parent.parent.parent / "01_跨班资产" / "学生成长系统" / "data" / "summary.json"
            try:
                data = self.read_json(summary)
                if isinstance(data, dict) and data.get("class"):
                    return str(data["class"])
            except Exception:
                pass
            return class_dir.name
        return ""
    # ------------------------- 连接 1：知识库 -------------------------
    def load_kp_master(self):
        base = self.root / "英语教学知识库"
        path = base / "_知识点主表.xlsx"
        detail_path = base / "_知识点知识库.xlsx"
        nodes: dict[str, dict] = {}
        cards: dict[str, dict] = {}
        rules_by_kp: dict[str, list] = {}
        terms_by_kp: dict[str, list] = {}
        kb_rules = 0
        kb_cards = 0
        if path.is_file():
            try:
                rows = _sheet_records(path, "知识点主表")
                for r in rows:
                    code = r.get("kp_id")
                    if not code:
                        continue
                    code = str(code).strip()
                    raw_pre = r.get("前置kp_id")
                    pre_codes = re.findall(r"[A-Z]\d+", str(raw_pre or ""))
                    nodes[code] = {
                        "code": code,
                        "name": str(r.get("名称") or code).strip(),
                        "block": str(r.get("板块") or "其他").strip(),
                        "grade": str(r.get("年级学期") or "").strip(),
                        "prereq": pre_codes,
                        "rule": str(r.get("通用规则模板") or "").strip(),
                        "type": "kp",
                    }
                self.add_source("kp_master", "知识点主表", path, "Excel",
                                len(nodes), f"{len(nodes)} 个知识点节点（含前置关系 / 通用规则模板）")
                self.scan_log.append(f"OK 知识点主表：{len(nodes)} 个 kp 节点")
            except Exception as e:
                self.add_source("kp_master", "知识点主表", path, "Excel", 0, f"读取失败：{e}", status="error")
        else:
            self.add_source("kp_master", "知识点主表", path, "Excel", 0, "文件不存在", status="missing")

        if detail_path.is_file():
            try:
                def num(v):
                    try:
                        return int(float(str(v).strip())) if v not in (None, "", "—") else 0
                    except Exception:
                        return 0

                try:
                    card_rows = _sheet_records(detail_path, "知识点知识卡")
                except Exception:
                    card_rows = []
                for r in card_rows:
                    code = r.get("kp_id")
                    if not code:
                        continue
                    code = str(code).strip()
                    cards[code] = {
                        "block": str(r.get("板块") or "").strip(),
                        "name": str(r.get("知识点") or "").strip(),
                        "grade": str(r.get("年级学期") or "").strip(),
                        "common_types": str(r.get("常见题型") or "").strip(),
                        "rule_count": num(r.get("知识规则条数")),
                        "rule_summary": str(r.get("知识规则摘要（原文摘录）") or "").strip(),
                        "example_count": num(r.get("例词例句条数")),
                        "example_summary": str(r.get("例词例句摘要（原文摘录）") or "").strip(),
                        "template": str(r.get("通用规则模板（小贴士候选）") or "").strip(),
                        "bank_count": num(r.get("题库题量")),
                        "source_files": num(r.get("来源文件数")),
                        "note": str(r.get("说明") or "").strip(),
                    }
                    kb_cards += 1

                try:
                    rule_rows = _sheet_records(detail_path, "规则明细")
                except Exception:
                    rule_rows = []
                for r in rule_rows:
                    code = r.get("kp_id")
                    content = r.get("内容")
                    if not code or not content:
                        continue
                    rules_by_kp.setdefault(str(code).strip(), []).append({
                        "type": str(r.get("类型") or "规则").strip(),
                        "content": str(content).strip(),
                        "unit": str(r.get("单元") or "").strip(),
                    })
                    kb_rules += 1

                try:
                    term_rows = _sheet_records(detail_path, "术语词源")
                except Exception:
                    term_rows = []
                for r in term_rows:
                    term = r.get("术语")
                    if not term:
                        continue
                    rec = {
                        "term": str(term).strip(),
                        "en": str(r.get("英文 / 词根") or "").strip(),
                        "why": str(r.get("为什么这么叫") or "").strip(),
                        "memory": str(r.get("一句话记忆点") or "").strip(),
                        "example": str(r.get("例句") or "").strip(),
                        "scope": str(r.get("适用范围") or "").strip(),
                        "how": str(r.get("课堂怎么讲") or "").strip(),
                    }
                    codes = re.findall(r"[A-Z]\d+", str(r.get("对应kp_id") or ""))
                    for c in (codes or [""]):
                        terms_by_kp.setdefault(c, []).append(rec)

                self.add_source("kb_detail", "知识点知识库", detail_path, "Excel",
                                kb_rules, f"{kb_rules} 条规则明细 / {kb_cards} 张知识卡 / 术语词源 {sum(len(v) for v in terms_by_kp.values())} 条 / 通用规则模板")
                self.scan_log.append(f"OK 知识点知识库：{kb_cards} 张知识卡 / {kb_rules} 条规则明细")
            except Exception as e:
                self.add_source("kb_detail", "知识点知识库", detail_path, "Excel", 0, f"读取失败：{e}", status="error")
        else:
            self.add_source("kb_detail", "知识点知识库", detail_path, "Excel", 0, "文件不存在", status="missing")

        # 建立前置/后继边
        for code, n in nodes.items():
            n["children"] = []
        for code, n in nodes.items():
            for pre in n["prereq"]:
                if pre in nodes:
                    nodes[pre]["children"].append(code)
        return nodes, kb_rules, kb_cards, cards, rules_by_kp, terms_by_kp
    # ------------------------- 连接 2：总题库 -------------------------
    def load_question_bank(self):
        base = self.root / "英语教学总题库"
        path = base / "_总题库_20261130.xlsx"
        if not path.is_file() and base.is_dir():
            cands = sorted(base.glob("_总题库*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
            path = cands[0] if cands else path
        if not path.is_file():
            self.add_source("question_bank", "英语教学总题库", path, "Excel", 0, "文件不存在", status="missing")
            return 0, {}, {}, {}
        try:
            rows = _sheet_records(path, "总题库")
            count = 0
            by_block: dict[str, int] = {}
            per_kp: dict[str, int] = {}
            samples: dict[str, list] = {}
            for r in rows:
                code = r.get("kp_id")
                if not code:
                    continue
                count += 1
                code = str(code).strip()
                per_kp[code] = per_kp.get(code, 0) + 1
                b = str(r.get("板块") or "其他")
                by_block[b] = by_block.get(b, 0) + 1
                if len(samples.get(code, [])) < 3:
                    stem = str(r.get("题干") or "").strip()
                    if stem:
                        samples.setdefault(code, []).append({
                            "stem": stem[:260],
                            "type": str(r.get("题型") or "").strip(),
                            "diff": str(r.get("难度") or "").strip(),
                            "unit": str(r.get("单元") or "").strip(),
                            "book": str(r.get("卷册") or "").strip(),
                        })
            self.add_source("question_bank", "英语教学总题库", path, "Excel", count,
                            f"全量题目仓库 · 按知识点 / 板块分布 · 覆盖 {len(per_kp)} 个知识点")
            self.scan_log.append(f"OK 总题库：{count} 道题 / {len(per_kp)} 个知识点")
            return count, by_block, per_kp, samples
        except Exception as e:
            self.add_source("question_bank", "英语教学总题库", path, "Excel", 0, f"读取失败：{e}", status="error")
            return 0, {}, {}, {}
    # ------------------------- 连接 3：千人千卷数据 -------------------------
    def load_qianren_data(self):
        archive = self.root / "英语教学档案"
        base = archive / "01_跨班资产" / "_千人千卷数据"
        out: dict[str, Any] = {}
        specs = {
            "roster": ("名单_*.json", "班级名单", "名单（姓名/学号/组别/上次总分）"),
            "attrs": ("个人属性维度_*.json", "个人属性维度", "五维属性档位 1–4"),
            "detail": ("题级kp明细_*.json", "题级知识点明细", "逐人逐 kp 得分率与题量"),
            "tips": ("小贴士_*.json", "专属小贴士", "最弱考点的一句话通用规则"),
            "stage": ("逐人阶段与难度权重_*.json", "阶段与难度权重", "low/mid/high 阶段"),
            "quota": ("逐人板块配额*.json", "逐人板块配额", "按属性浮动的题型题量"),
            "kpshort": ("kp短名_*.json", "kp 短名表", "短名 / 板块 / 解锁链"),
        }
        for key, (pattern, name, note) in specs.items():
            cands = sorted(
                [p for p in base.glob(pattern) if p.is_file()],
                key=lambda p: p.stat().st_mtime, reverse=True,
            ) if base.is_dir() else []
            p = cands[0] if cands else (base / pattern)
            if not cands:
                self.add_source(key, name, p, "JSON", 0, "文件不存在", status="missing")
                continue
            try:
                j = self.read_json(p)
                records = len(j) if hasattr(j, "__len__") else 0
                if key == "kpshort" and isinstance(j, dict):
                    records = len(j.get("names", {}))
                out[key] = j
                self.add_source(key, name, p, "JSON", records, note)
                self.scan_log.append(f"OK {name}：{records} 条")
            except Exception as e:
                self.add_source(key, name, p, "JSON", 0, f"读取失败：{e}", status="error")

        # 题池：取 _千人千卷数据 下最新的一份真正题池文件（排除统计报告 / 空文件）
        def _looks_like_pool(obj):
            if not isinstance(obj, dict):
                return False
            for items in obj.values():
                if isinstance(items, list) and items and isinstance(items[0], dict) and ("stem" in items[0] or "qid" in items[0]):
                    return True
            return False

        pool_files = sorted(
            [p for p in base.glob("题池_*.json") if p.is_file() and "报告" not in p.name],
            key=lambda p: p.stat().st_mtime, reverse=True,
        ) if base.is_dir() else []
        pool_path = None
        pool = None
        for candidate in pool_files:
            try:
                parsed = self.read_json(candidate)
            except Exception:
                continue
            if _looks_like_pool(parsed):
                pool_path = candidate
                pool = parsed
                break
        if pool_path and pool_path.exists():
            try:
                n = sum(len(v) for v in pool.values() if isinstance(v, list) and v and isinstance(v[0], dict)) if isinstance(pool, dict) else len(pool)
                out["pool"] = pool
                out["pool_count"] = n
                out["pool_path"] = str(pool_path)
                self.add_source("pool", "千人千卷题池", pool_path, "JSON", n,
                                f"8 个板块的抽题池（{pool_path.name}）")
                self.scan_log.append(f"OK 题池：{n} 题（{pool_path.name}）")
            except Exception as e:
                self.add_source("pool", "千人千卷题池", pool_path, "JSON", 0, f"读取失败：{e}", status="error")
        else:
            self.add_source("pool", "千人千卷题池", base / "题池_*.json", "JSON", 0, "未找到题池", status="missing")
        return out
    # ------------------------- 连接 4：班级 & 最新出卷 -------------------------
    def load_class_exam(self):
        class_dir = self._class_dir()
        if not class_dir:
            self.add_source("exam_result", "最新出卷结果", Path("英语教学档案/00_班级资料"), "JSON", 0, "未找到班级目录", status="missing")
            return {"_history": []}, None
        exam_dirs = sorted([d for d in class_dir.glob("_月考卷_*") if d.is_dir()])
        exam_dir = exam_dirs[-1] if exam_dirs else None
        res: dict[str, Any] = {}
        if exam_dir:
            jsons = sorted(exam_dir.glob("组卷结果_*.json"))
            if jsons:
                try:
                    j = self.read_json(jsons[-1])
                    res = j
                    papers = len(j.get("papers", {}) or {})
                    battle = len(j.get("battle", {}) or {})
                    self.add_source("exam_result", "最新出卷结果（含 RPG 战报数据）", jsons[-1], "JSON",
                                    battle, f"{papers} 份个人卷 · battle 战报字段 {battle} 人")
                    self.scan_log.append(f"OK 出卷结果：{papers} 份卷 / {battle} 份战报")
                except Exception as e:
                    self.add_source("exam_result", "最新出卷结果", jsons[-1], "JSON", 0, f"读取失败：{e}", status="error")
            # 相关产物
            for sid, label, pat in [
                ("exam_keys", "逐人答案键", "逐人答案键_*.xlsx"),
                ("exam_pdf", "学生卷 PDF", "*学生卷*_A4_*.pdf"),
                ("exam_audit", "出卷前审核报告", "出卷前审核报告_*.md"),
            ]:
                fs = sorted(exam_dir.glob(pat))
                if fs:
                    f = fs[-1]
                    rec = len(j.get("papers", {})) if sid == "exam_keys" and isinstance(j, dict) else f.stat().st_size
                    self.add_source(sid, label, f, f.suffix.replace(".", "").upper(),
                                    rec if sid == "exam_keys" else f.stat().st_size,
                                    "与本次成长卷同批产出" if sid != "exam_pdf" else "学生卷（A4 / 47 人）")
        else:
            self.add_source("exam_result", "最新出卷结果", class_dir / "_月考卷_*", "JSON", 0, "未找到出卷目录", status="missing")

        # 班级活动历史（文件夹即“副本记录”）
        history = []
        if class_dir.exists():
            for d in class_dir.glob("**/*"):
                try:
                    if not d.is_dir():
                        continue
                    nm = d.name
                    if re.search(r"(回炉_|诊断语篇写作_|_月考卷_|诊断卷_|诊断补全|诊断讲评)", nm):
                        relp = str(d.relative_to(class_dir))
                        # 跳过过深的内部子目录，只收一级/二级事件目录
                        if relp.count("\\") > 2:
                            continue
                        files = [x for x in d.rglob("*") if x.is_file()]
                        if not files:
                            continue
                        m = re.search(r"(20\d{6})", nm)
                        date = m.group(1) if m else datetime.fromtimestamp(d.stat().st_mtime).strftime("%Y%m%d")
                        kind = "回炉卷" if "回炉" in nm else ("阶段成长卷" if "月考卷" in nm else "诊断")
                        history.append({
                            "name": nm, "kind": kind,
                            "date": f"{date[:4]}-{date[4:6]}-{date[6:8]}",
                            "files": len(files), "path": relp,
                        })
                except Exception:
                    continue
        # 去重：只保留一级事件目录（按 path 长度/名称）
        seen = set()
        uniq = []
        for h in sorted(history, key=lambda x: (x["date"], x["files"]), reverse=True):
            key = (h["name"], h["date"])
            if key in seen:
                continue
            seen.add(key)
            uniq.append(h)
        res["_history"] = uniq[:12]
        if uniq:
            self.add_source("history", "班级成长记录目录", class_dir, "Folder", len(uniq),
                            "回炉卷 / 诊断 / 阶段成长卷等学习事件（按目录自动发现）")
        return res, exam_dir

    # ------------------------- 组装世界状态 -------------------------
    def build(self) -> dict[str, Any]:
        self.sources = []
        self.scan_log = []
        nodes, kb_rules, kb_cards, kb_card_map, kb_rules_map, kb_terms_map = self.load_kp_master()
        bank_count, bank_by_block, bank_per_kp, bank_samples = self.load_question_bank()
        qd = self.load_qianren_data()
        exam, exam_dir = self.load_class_exam()

        roster = qd.get("roster", []) or []
        attrs = qd.get("attrs", {}) or {}
        detail = qd.get("detail", {}) or {}
        tips = qd.get("tips", {}) or {}
        kpshort = qd.get("kpshort", {}) or {}
        short_names = kpshort.get("names", {}) if isinstance(kpshort, dict) else {}
        short_block = kpshort.get("block", {}) if isinstance(kpshort, dict) else {}
        short_next = kpshort.get("next", {}) if isinstance(kpshort, dict) else {}
        battle = exam.get("battle", {}) if isinstance(exam, dict) else {}
        bstate = exam.get("battle_state", {}) if isinstance(exam, dict) else {}
        bgap = exam.get("battle_gap", {}) if isinstance(exam, dict) else {}

        # 千人千卷题池：按知识点归组，题库详情抽屉里直接可看题与解析
        def parse_opts(v):
            if isinstance(v, list):
                return [str(x) for x in v]
            if isinstance(v, str) and v.strip().startswith("["):
                try:
                    x = ast.literal_eval(v)
                    if isinstance(x, list):
                        return [str(y) for y in x]
                except Exception:
                    pass
            return []

        pool_by_kp: dict[str, list] = {}
        raw_pool = qd.get("pool", {}) or {}
        if isinstance(raw_pool, dict):
            for sec, items in raw_pool.items():
                if not isinstance(items, list):
                    continue
                for q in items:
                    if not isinstance(q, dict):
                        continue
                    code = str(q.get("kp", "")).strip()
                    if not code:
                        continue
                    pool_by_kp.setdefault(code, []).append({
                        "stem": str(q.get("stem", "") or "").strip(),
                        "opts": parse_opts(q.get("opts")),
                        "ans": str(q.get("ans", "") or "").strip(),
                        "explain": str(q.get("explain", "") or "").strip(),
                        "diff": str(q.get("diff", "") or "").strip(),
                        "src": str(q.get("src") or "").strip(),
                        "section": str(sec),
                    })

        # 用短名补充/覆盖主表名称（短名更适合上屏）
        for code, nm in short_names.items():
            if code in nodes:
                nodes[code]["short"] = nm
        for code, b in short_block.items():
            if code in nodes:
                nodes[code]["block"] = b

        # 名字 -> code 反查
        name_to_code: dict[str, str] = {}
        for code, n in nodes.items():
            name_to_code.setdefault(n.get("short", ""), code)
            name_to_code.setdefault(n.get("name", ""), code)
        for code, nm in short_names.items():
            name_to_code.setdefault(nm, code)

        def kp_lookup(s: str):
            s = (s or "").strip()
            if not s:
                return None
            if s in name_to_code:
                return name_to_code[s]
            for code, n in nodes.items():
                for cand in (n.get("short", ""), n.get("name", "")):
                    if cand and (cand in s or s in cand):
                        return code
            return None

        # 学生对象
        students = []
        for r in roster:
            name = r.get("name", "")
            a = attrs.get(name, {}).get("dims", []) if isinstance(attrs.get(name), dict) else []
            b = battle.get(name, {}) if isinstance(battle, dict) else {}
            d = detail.get(name) if isinstance(detail, dict) else None
            t = tips.get(name, {}) if isinstance(tips, dict) else None

            # 职业：最强维度
            cls = {"dim": "", "name": "冒险者", "score": 0}
            for dim, val in a:
                if val > cls["score"]:
                    cls = {"dim": dim, "name": CLASS_BY_DIM.get(dim, "冒险者"), "score": val}

            lv = int(b.get("lv", 1) or 1)
            rate = float(b.get("rate", 0) or 0)
            thr = float(b.get("thr", 0) or 0)
            exp_max = int(b.get("exp_max", 0) or 0)
            pass_exp = int(b.get("pass_exp", 0) or 0)
            n = int(b.get("n", 0) or 0)
            capped = bool(b.get("capped", False)) or lv >= 4
            next_lv = min(4, lv + 1)
            next_lv_name = {1: "起步", 2: "筑基", 3: "进阶", 4: "冲刺"}[next_lv]
            cur_exp = round(exp_max * rate / 100)
            dungeon = b.get("dungeon", "") or ""
            unlock = b.get("unlock", "") or ""
            dungeon_code = kp_lookup(dungeon)
            unlock_code = kp_lookup(unlock)

            # 解锁候选：主表前置图里的后继 -> 短名表 next
            next_kps = []
            # 优先用出卷战报里的官方解锁链（短名表 next），其次回退到主表前置图的后继
            if dungeon_code and short_next.get(dungeon_code) in nodes:
                nx = short_next[dungeon_code]
                next_kps.append({"code": nx, "name": nodes[nx].get("short") or nodes[nx].get("name")})
            elif dungeon_code and dungeon_code in nodes:
                for ch in nodes[dungeon_code].get("children", []):
                    nm = nodes[ch].get("short") or nodes[ch].get("name")
                    next_kps.append({"code": ch, "name": nm})
            if not next_kps and unlock_code:
                next_kps.append({"code": unlock_code, "name": nodes.get(unlock_code, {}).get("short") or unlock})

            # 技能树节点（全量 55 个）
            kp_list = []
            for code, node in nodes.items():
                rec = (d or {}).get(code) if isinstance(d, dict) else None
                if rec:
                    rrate = rec.get("rate")
                    rn = rec.get("n", 0)
                    if rrate is None:
                        status = "unknown"
                    elif rrate >= 85:
                        status = "mastered"
                    elif rrate >= 60:
                        status = "training"
                    else:
                        status = "danger"
                else:
                    rrate, rn, status = None, 0, "untested"
                kp_list.append({
                    "code": code,
                    "name": node.get("short") or node.get("name") or code,
                    "full_name": node.get("name") or code,
                    "block": node.get("block") or "其他",
                    "rate": rrate,
                    "n": rn or 0,
                    "status": status,
                    "is_dungeon": code == dungeon_code,
                    "is_unlock": code == unlock_code,
                    "prereq": node.get("prereq", []),
                    "children": node.get("children", []),
                })

            tested = [k for k in kp_list if k["rate"] is not None]
            mastered = [k for k in tested if k["status"] == "mastered"]
            training = [k for k in tested if k["status"] == "training"]
            danger = [k for k in tested if k["status"] == "danger"]
            # 最强考点
            strong_kp = max(tested, key=lambda k: (k["rate"], k["n"]), default=None) if tested else None

            students.append({
                "name": name,
                "sid": r.get("sid", ""),
                "group": r.get("group", ""),
                "prev": r.get("total", 0),
                "dims": a,
                "cls": cls,
                "lv": lv, "lv_name": b.get("lv_name", "") or next(_l["name"] for _l in LEVELS if _l["lv"] == lv),
                "rate": round(rate, 1), "src": b.get("src", "诊断"),
                "thr": thr, "exp_max": exp_max, "pass_exp": pass_exp,
                "need_right": int(b.get("need_right", 0) or 0), "n": n,
                "capped": capped,
                "cur_exp": cur_exp,
                "next_lv": next_lv, "next_lv_name": next_lv_name,
                "dungeon": dungeon, "unlock": unlock,
                "dungeon_code": dungeon_code, "unlock_code": unlock_code,
                "next_kps": next_kps,
                "state": bstate.get(name, ""), "gap": float(bgap.get(name, 0) or 0),
                "tip": t or None,
                "kps": kp_list,
                "tested_count": len(tested),
                "mastered_count": len(mastered),
                "training_count": len(training),
                "danger_count": len(danger),
                "strong_kp": strong_kp,
            })

        # 汇总
        lv_dist: dict[str, int] = {str(i): 0 for i in (1, 2, 3, 4)}
        for s in students:
            lv_dist[str(s["lv"])] = lv_dist.get(str(s["lv"]), 0) + 1
        est_count = sum(1 for s in students if s["src"] == "估")
        battle_states: dict[str, int] = {}
        for s in students:
            battle_states[s["state"]] = battle_states.get(s["state"], 0) + 1

        # 知识点级汇总：班级掌握度 + 挂载知识卡 / 规则明细 / 术语 / 题库 / 题池
        kp_class_stats: dict[str, dict] = {}
        for code, node in nodes.items():
            rates: list[float] = []
            mastered = training = danger = 0
            for s in students:
                for k in s["kps"]:
                    if k["code"] == code:
                        if k["rate"] is not None:
                            rates.append(float(k["rate"]))
                            if k["status"] == "mastered":
                                mastered += 1
                            elif k["status"] == "training":
                                training += 1
                            elif k["status"] == "danger":
                                danger += 1
                        break
            avg_rate = round(sum(rates) / len(rates), 1) if rates else None
            node["card"] = kb_card_map.get(code)
            node["kb_rules"] = kb_rules_map.get(code, [])
            node["terms"] = kb_terms_map.get(code, [])
            node["bank_count"] = bank_per_kp.get(code, 0)
            node["bank_samples"] = bank_samples.get(code, [])
            node["pool_questions"] = pool_by_kp.get(code, [])
            kp_class_stats[code] = {
                "tested": len(rates),
                "avg_rate": avg_rate,
                "mastered": mastered,
                "training": training,
                "danger": danger,
            }
            node["class_stats"] = kp_class_stats[code]

        # 班级五维平均
        dim_avg: dict[str, float] = {}
        for dim in DIM_ORDER:
            vals = [float(v) for s in students for d, v in (s.get("dims") or []) if d == dim]
            dim_avg[dim] = round(sum(vals) / len(vals), 2) if vals else 0

        # 班级薄弱考点排行（按平均正确率升序）
        weak_kps = []
        for code, st in kp_class_stats.items():
            if st["avg_rate"] is None or st["tested"] < 3:
                continue
            n = nodes[code]
            weak_kps.append({
                "code": code,
                "name": n.get("short") or n.get("name") or code,
                "full_name": n.get("name") or code,
                "block": n.get("block") or "其他",
                "avg_rate": st["avg_rate"],
                "tested": st["tested"],
                "danger": st["danger"],
                "mastered": st["mastered"],
                "pool_count": len(pool_by_kp.get(code, [])),
                "bank_count": bank_per_kp.get(code, 0),
            })
        weak_kps.sort(key=lambda x: (x["avg_rate"], -x["danger"], -x["tested"]))
        weak_kps = weak_kps[:12]

        tested_students = [s for s in students if s["tested_count"] > 0]
        untested_students = [s["name"] for s in students if s["tested_count"] == 0]
        cls_dist: dict[str, int] = {}
        for s in students:
            nm = s["cls"]["name"]
            cls_dist[nm] = cls_dist.get(nm, 0) + 1
        class_overview = {
            "dim_avg": dim_avg,
            "cls_dist": cls_dist,
            "weak_kps": weak_kps,
            "tested_students": len(tested_students),
            "untested_students": untested_students,
            "kp_tested": sum(1 for st in kp_class_stats.values() if st["tested"] > 0),
            "kp_covered_by_bank": sum(1 for c in nodes if bank_per_kp.get(c, 0) > 0),
            "kp_covered_by_pool": sum(1 for c in nodes if len(pool_by_kp.get(c, [])) > 0),
        }

        # 数据源完整性
        ok_sources = sum(1 for s in self.sources if s.status == "connected")
        pool_count = qd.get("pool_count", 0)

        world = {
            "generated_at": now_iso(),
            "root": str(self.root),
            "configured": self.configured,
            "world_name": "成长 RPG · 班级角色图鉴",
            "class_name": self._class_name(),
            "exam": {
                "name": exam.get("exam", "") if isinstance(exam, dict) else "",
                "dir": str(exam_dir) if exam_dir else "",
            },
            "rules": {
                "levels": LEVELS,
                "thresholds": LEVEL_THRESHOLDS,
                "exp_rule": EXP_RULE,
                "class_by_dim": CLASS_BY_DIM,
                "blocks": ["语音", "词汇", "语法", "交际", "阅读"],
                "state_labels": {"full": "三行+经验槽", "mid": "三行", "two": "两行", "one": "单行", "micro": "单行（紧）", "skip": "未印"},
            },
            "totals": {
                "students": len(students),
                "kp_nodes": len(nodes),
                "kb_rules": kb_rules,
                "kb_cards": kb_cards,
                "question_bank": bank_count,
                "pool_questions": pool_count,
                "sources_connected": ok_sources,
                "sources_total": len(self.sources),
                "level_dist": lv_dist,
                "estimated_students": est_count,
                "battle_states": battle_states,
            },
            "kp_nodes": [
                {
                    "code": c, "name": n.get("short") or n.get("name") or c,
                    "full_name": n.get("name") or c, "block": n.get("block") or "其他",
                    "grade": n.get("grade", ""), "prereq": n.get("prereq", []),
                    "children": n.get("children", []), "rule": n.get("rule", ""),
                    "card": n.get("card"), "kb_rules": n.get("kb_rules", []),
                    "terms": n.get("terms", []), "bank_count": n.get("bank_count", 0),
                    "bank_samples": n.get("bank_samples", []),
                    "pool_questions": n.get("pool_questions", []),
                    "class_stats": n.get("class_stats", {}),
                } for c, n in nodes.items()
            ],
            "class_overview": class_overview,
            "bank_by_block": bank_by_block,
            "history": exam.get("_history", []) if isinstance(exam, dict) else [],
            "students": students,
            "sources": [s.as_dict() for s in self.sources],
            "scan_log": self.scan_log,
        }
        self.world = world
        return world


_CACHE: dict[str, Any] = {"ts": 0.0, "state": None}
CACHE_TTL = 60


def clear_cache() -> None:
    _CACHE["ts"] = 0.0
    _CACHE["state"] = None


def get_state(force: bool = False) -> dict:
    """返回扫描后的世界状态；默认缓存 60 秒，force=True 强制重扫。"""
    now = time.time()
    if not force and _CACHE.get("state") is not None and now - float(_CACHE.get("ts") or 0) < CACHE_TTL:
        return _CACHE["state"]
    world = RPGEngine().build()
    world["_served_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _CACHE["state"] = world
    _CACHE["ts"] = now
    return world


def _register_matches(world: dict, name: str):
    return next((s for s in world["students"] if s["name"] == name), None)


def main():
    import argparse
    ap = argparse.ArgumentParser(description="成长 RPG · 班级角色状态构建")
    ap.add_argument("--root", default=None, help="教学资料根目录（默认读 data/teaching.json 或环境变量）")
    ap.add_argument("--student", default=None, help="命令行查看某个学生摘要")
    ap.add_argument("--out", default=None, help="可选：把状态快照写到指定 JSON 文件（不要提交到仓库）")
    args = ap.parse_args()
    eng = RPGEngine(Path(args.root) if args.root else None)
    w = eng.build()
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(w, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[成长RPG] root={w['root']} 生成时间={w['generated_at']}")
    print(f"[成长RPG] 学生={w['totals']['students']} 知识点={w['totals']['kp_nodes']} 题库={w['totals']['question_bank']} 题池={w['totals']['pool_questions']} 数据源={w['totals']['sources_connected']}/{w['totals']['sources_total']}")
    for src in w["sources"]:
        print(f"  - {src['status']:9s} {src['name']}: {src['records']} | {src['note']}")
    if args.student:
        s = _register_matches(w, args.student)
        if s:
            print(json.dumps({k: s[k] for k in ("name", "sid", "lv", "lv_name", "rate", "src", "cur_exp", "exp_max", "dungeon", "unlock", "next_kps", "tested_count", "mastered_count")}, ensure_ascii=False, indent=1))
        else:
            print("未找到学生:", args.student)


if __name__ == "__main__":
    main()