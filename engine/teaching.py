"""教学四库桥接层（只读）：总题库 / 资料库 / 知识库 / 教学档案库。

四库目录默认从 ``data/teaching.json`` 读取::

    {
      "root": "D:/我的教学资料",
      "class_dir": "D:/我的教学资料/英语教学档案/00_班级资料/五年级/五年级涡河西路1班"
    }

也可以用环境变量 ``LEARNING_SYSTEM_TEACHING_ROOT`` 覆盖根目录。
真实学生姓名、成绩只在本机读取，不会写回仓库或上传。
"""

from __future__ import annotations

import json
import posixpath
import random
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from . import paths

LIBRARIES = (
    {
        "id": "questions",
        "name": "总题库",
        "dir": "英语教学总题库",
        "role": "千人千卷取题的仓库",
        "desc": "总题库 Excel、答案批次、资料库抽题与题型补全表。",
    },
    {
        "id": "reference",
        "name": "资料库",
        "dir": "资料库",
        "role": "参考书架",
        "desc": "教材包、试卷合集、课程标准与外来静态资料。",
    },
    {
        "id": "knowledge",
        "name": "知识库",
        "dir": "英语教学知识库",
        "role": "知识点体系",
        "desc": "知识点主表、知识库规则、例句与双向互证清单。",
    },
    {
        "id": "archive",
        "name": "教学档案库",
        "dir": "英语教学档案",
        "role": "办公桌",
        "desc": "班级资料、成绩分析、学生档案与跨班资产。",
    },
)
_LIB_BY_ID = {item["id"]: item for item in LIBRARIES}
_XLSX_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_OPT_PREFIX = re.compile(r"^\s*[A-Da-d]\s*[\.、．\)]\s*")
_CACHE: dict = {}
_TTL_CACHE: dict = {}


class TeachingError(Exception):
    """教学四库 / 教学中心接口的可读错误。"""


# --------------------------------------------------------------------------- #
# 配置与路径
# --------------------------------------------------------------------------- #
def _config() -> dict:
    cfg_path = paths.env("TEACHING_CONFIG")
    candidate = Path(cfg_path) if cfg_path else Path(paths.DATA_DIR) / "teaching.json"
    try:
        if candidate.is_file():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        pass
    return {}


def _root() -> Path | None:
    cfg = _config()
    candidates = [
        paths.env("TEACHING_ROOT"),
        cfg.get("root"),
        str(Path.home() / "纳戒"),
        "C:/纳戒",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        p = Path(candidate).expanduser()
        if p.is_dir():
            return p
    return None


def _library_dir(lib_id: str) -> Path | None:
    meta = _LIB_BY_ID.get(lib_id)
    root = _root()
    if not meta or not root:
        return None
    return root / meta["dir"]


def _rel_archive_class() -> Path | None:
    cfg = _config()
    archive = _library_dir("archive")
    if not archive:
        return None
    configured = cfg.get("class_dir")
    if configured:
        p = Path(configured)
        if p.is_dir():
            return p
    base = archive / "00_班级资料"
    if not base.is_dir():
        return None
    candidates: list[Path] = []
    try:
        for grade in sorted(base.iterdir()):
            if not grade.is_dir() or grade.name.startswith("."):
                continue
            for cls in sorted(grade.iterdir()):
                if cls.is_dir() and (cls / "03_成绩分析").is_dir():
                    candidates.append(cls)
    except OSError:
        return None
    if not candidates:
        return None
    wanted = str(cfg.get("class_name") or "").strip()
    if not wanted:
        # 优先匹配学生成长系统 summary.json 里的班级名，避免同年级多个班时选错
        direct = archive / "01_跨班资产" / "学生成长系统" / "data" / "summary.json"
        summary = _read_json(direct) if direct.is_file() else {}
        if isinstance(summary, dict):
            wanted = str(summary.get("class") or "").strip()
    if wanted:
        for c in candidates:
            if c.name == wanted:
                return c
    return candidates[0]


def _student_data_dir() -> Path | None:
    archive = _library_dir("archive")
    if not archive:
        return None
    direct = archive / "01_跨班资产" / "学生成长系统" / "data"
    if (direct / "summary.json").is_file():
        return direct
    # 兼容不同目录名：在 01_跨班资产 下浅层找 summary.json
    base = archive / "01_跨班资产"
    if base.is_dir():
        try:
            for p in base.glob("*/data/summary.json"):
                return p.parent
        except OSError:
            pass
    return None


def _class_dir() -> Path | None:
    return _rel_archive_class()


def _rel_to_archive(target: Path) -> str:
    archive = _library_dir("archive")
    if not archive:
        return ""
    try:
        return target.resolve().relative_to(archive.resolve()).as_posix()
    except ValueError:
        return ""


# --------------------------------------------------------------------------- #
# 读取本机表格（零第三方依赖）
# --------------------------------------------------------------------------- #
def _xlsx_rows(path: Path, sheet_name: str | None = None) -> list[dict]:
    """用标准库读取 xlsx 第一个（或指定）工作表，返回 [{列字母: 值}]。"""
    stat = path.stat()
    key = ("xlsx", str(path), stat.st_mtime_ns, stat.st_size, sheet_name)
    if key in _CACHE:
        return _CACHE[key]
    with zipfile.ZipFile(path) as zf:
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {r.attrib.get("Id"): r.attrib.get("Target", "") for r in rels}
        sheets: list[tuple[str, str]] = []
        for s in wb.find(_XLSX_NS + "sheets"):
            rid = s.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
            target = rel_map.get(rid, "")
            if target.startswith("/"):
                part = target.lstrip("/")
            else:
                part = posixpath.normpath(posixpath.join("xl", target))
            sheets.append((s.attrib.get("name", ""), part))
        if not sheets:
            return []
        if sheet_name is None:
            chosen = sheets[0][1]
        else:
            matches = [part for name, part in sheets if name == sheet_name]
            chosen = matches[0] if matches else None
        if not chosen:
            raise TeachingError(f"工作簿里没有工作表：{sheet_name}")

        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot.findall(_XLSX_NS + "si"):
                shared.append("".join(t.text or "" for t in si.iter(_XLSX_NS + "t")))

        root = ET.fromstring(zf.read(chosen))
        rows: list[dict] = []
        for row in root.iter(_XLSX_NS + "row"):
            vals: dict[str, str] = {}
            for c in row.findall(_XLSX_NS + "c"):
                ref = c.attrib.get("r", "")
                m = re.match(r"([A-Z]+)", ref)
                if not m:
                    continue
                col = m.group(1)
                ctype = c.attrib.get("t")
                v = c.find(_XLSX_NS + "v")
                is_el = c.find(_XLSX_NS + "is")
                if ctype == "s" and v is not None and v.text is not None:
                    try:
                        val = shared[int(v.text)]
                    except (ValueError, IndexError):
                        val = ""
                elif ctype == "inlineStr" and is_el is not None:
                    val = "".join(t.text or "" for t in is_el.iter(_XLSX_NS + "t"))
                elif v is not None:
                    val = v.text or ""
                else:
                    val = ""
                if val != "":
                    vals[col] = val
            if vals:
                rows.append(vals)
    _CACHE[key] = rows
    return rows


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _fmt_int(n: int | float | None) -> str:
    if n is None:
        return "—"
    try:
        return f"{int(round(float(n))):,}"
    except (TypeError, ValueError):
        return str(n)


def _to_num(value):
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text or text in ("—", "-", "缺考", "未录"):
        return None
    try:
        num = float(text)
        return int(num) if num.is_integer() else round(num, 1)
    except ValueError:
        return None


def _to_int(value):
    num = _to_num(value)
    return int(num) if num is not None else None


# --------------------------------------------------------------------------- #
# 四库统计
# --------------------------------------------------------------------------- #
def _question_stats() -> dict:
    base = _library_dir("questions")
    if not base:
        return {"available": False, "metrics": [], "summary": "未接入"}
    bank_file = base / "_总题库_20261130.xlsx"
    if not bank_file.is_file():
        candidates = sorted(base.glob("_总题库*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
        bank_file = candidates[0] if candidates else None
    total = 0
    kp_count = 0
    sheet_count = 0
    if bank_file:
        try:
            rows = _xlsx_rows(bank_file, "总题库")
            data = rows[1:] if rows else []
            data = [r for r in data if (r.get("A") or "").strip() and (r.get("K") or "").strip()]
            total = len(data)
            kp_count = len({r.get("A", "").strip() for r in data if r.get("A", "").strip()})
            sheet_count = len(list(base.glob("*.xlsx")))
        except (OSError, zipfile.BadZipFile, ET.ParseError, TeachingError):
            total = 0
    # 自动组卷题池（千人千卷脚本使用的 JSON 题池）
    pool_total = 0
    pool_kps = 0
    pool = _load_pool()
    if pool.get("questions"):
        pool_total = len(pool["questions"])
        pool_kps = len({q.get("kp") for q in pool["questions"] if q.get("kp")})
    metrics = []
    if total:
        metrics.append({"label": "总题库", "value": _fmt_int(total), "unit": "题"})
        metrics.append({"label": "覆盖知识点", "value": _fmt_int(kp_count), "unit": "个"})
    if pool_total:
        metrics.append({"label": "自动组卷题池", "value": _fmt_int(pool_total), "unit": "题"})
    summary = "、".join(
        s for s in [
            f"总题库 {_fmt_int(total)} 题" if total else "",
            f"自动组卷题池 {_fmt_int(pool_total)} 题（覆盖 {pool_kps} 个知识点）" if pool_total else "",
            f"{sheet_count} 份 Excel 资料" if sheet_count else "",
        ] if s
    ) or "目录已接入，暂未读到总题库工作簿"
    return {
        "available": True,
        "metrics": metrics,
        "summary": summary,
        "total": total,
        "kp_count": kp_count,
        "pool_total": pool_total,
        "pool_kps": pool_kps,
        "main_file": bank_file.name if bank_file else "",
    }


def _knowledge_data() -> dict:
    base = _library_dir("knowledge")
    if not base:
        return {}
    path = base / "_知识库数据.json"
    key = ("kb", str(path), path.stat().st_mtime_ns if path.is_file() else 0)
    if key in _CACHE:
        return _CACHE[key]
    data = _read_json(path) if path.is_file() else None
    if not isinstance(data, dict):
        data = {}
    _CACHE[key] = data
    return data


def knowledge_summary() -> dict:
    base = _library_dir("knowledge")
    kb = _knowledge_data()
    if not base:
        return {"available": False, "metrics": [], "summary": "未接入", "kps": []}
    kps = []
    rule_total = 0
    example_total = 0
    sections: Counter = Counter()
    for kp_id, item in kb.items():
        if not isinstance(item, dict):
            continue
        rules = item.get("rules") or []
        examples = item.get("examples") or []
        rule_total += len(rules)
        example_total += len(examples)
        for r in rules:
            if isinstance(r, dict):
                sections[r.get("sec") or "未分类"] += 1
        kps.append({
            "kp": item.get("kp") or kp_id,
            "name": item.get("name") or "",
            "rules": len(rules),
            "examples": len(examples),
        })
    kps.sort(key=lambda x: (x["kp"] == "", x["kp"]))
    metrics = []
    if kb:
        metrics = [
            {"label": "知识点", "value": _fmt_int(len(kps)), "unit": "个"},
            {"label": "知识库规则", "value": _fmt_int(rule_total), "unit": "条"},
            {"label": "例句", "value": _fmt_int(example_total), "unit": "条"},
        ]
    summary = (
        f"{len(kps)} 个知识点 · {_fmt_int(rule_total)} 条规则 · {_fmt_int(example_total)} 条例句"
        if kb else "目录已接入，暂未读到 `_知识库数据.json`"
    )
    return {
        "available": True,
        "metrics": metrics,
        "summary": summary,
        "rule_total": rule_total,
        "example_total": example_total,
        "sections": sections.most_common(8),
        "kps": kps,
    }


def _reference_stats() -> dict:
    base = _library_dir("reference")
    if not base:
        return {"available": False, "metrics": [], "summary": "未接入", "top": []}
    try:
        children = [p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name not in ("node_modules",)]
    except OSError:
        children = []
    readme = base / "README.md"
    has_readme = readme.is_file()
    top = [p.name for p in sorted(children, key=lambda x: x.name)[:12]]
    metrics = [{"label": "资料分区", "value": _fmt_int(len(children)), "unit": "个"}]
    if has_readme:
        metrics.append({"label": "说明文件", "value": "有", "unit": ""})
    summary = f"{len(children)} 个资料分区" + (" · 已建 README" if has_readme else "")
    return {"available": True, "metrics": metrics, "summary": summary, "top": top}


def _load_student_data() -> dict:
    data_dir = _student_data_dir()
    if not data_dir:
        return {}
    summary = _read_json(data_dir / "summary.json") or {}
    students_meta = _read_json(data_dir / "students.json") or {}
    exams = _read_json(data_dir / "exams.json") or {}
    return {"dir": data_dir, "summary": summary, "students_meta": students_meta, "exams": exams}


def _load_scores_table() -> dict:
    class_dir = _class_dir()
    if not class_dir:
        return {}
    analysis = class_dir / "03_成绩分析"
    candidates = [analysis / "三场考试对比_月考_期中_诊断卷.xlsx"]
    if analysis.is_dir():
        candidates.extend(sorted(analysis.glob("*三场考试对比*.xlsx")))
    path = next((p for p in candidates if p.is_file()), None)
    if not path:
        return {}
    try:
        rows = _xlsx_rows(path)
    except (OSError, zipfile.BadZipFile, ET.ParseError, TeachingError):
        return {}
    if not rows:
        return {}
    header = rows[0]
    out = []
    for row in rows[1:]:
        name = (row.get("A") or "").strip()
        if not name or name in ("合计", "平均分", "平均"):
            continue
        out.append({
            "name": name,
            "monthly": _to_num(row.get("B")),
            "monthly_rank": _to_int(row.get("C")),
            "midterm": _to_num(row.get("D")),
            "midterm_rank": _to_int(row.get("E")),
            "rank_change": _to_int(row.get("F")),
            "diagnostic": _to_num(row.get("G")),
            "diag_1": _to_num(row.get("H")),
            "diag_2": _to_num(row.get("I")),
            "diag_3": _to_num(row.get("J")),
            "note": (row.get("K") or "").strip(),
        })
    return {"path": path, "header": header, "rows": out}


def _archive_stats() -> dict:
    base = _library_dir("archive")
    if not base:
        return {"available": False, "metrics": [], "summary": "未接入"}
    data = _load_student_data()
    summary = data.get("summary") or {}
    exams_meta = (data.get("exams") or {}).get("exams") or []
    students = summary.get("students") or {}
    class_dir = _class_dir()
    metrics = []
    if students:
        metrics.append({"label": "班级学生", "value": _fmt_int(len(students)), "unit": "人"})
    if exams_meta:
        metrics.append({"label": "考试记录", "value": _fmt_int(len(exams_meta)), "unit": "场"})
    if summary.get("exam_stats"):
        metrics.append({"label": "入引擎场次", "value": _fmt_int(len(summary["exam_stats"])), "unit": "场"})
    if class_dir and not metrics:
        try:
            metrics.append({"label": "班级文件", "value": _fmt_int(sum(1 for _ in class_dir.iterdir())), "unit": "项"})
        except OSError:
            pass
    name = (summary.get("class") or (class_dir.name if class_dir else "") or "教学档案库")
    parts = [str(name)]
    if students:
        parts.append(f"{len(students)} 名学生")
    if exams_meta:
        parts.append(f"{len(exams_meta)} 场考试")
    return {
        "available": True,
        "metrics": metrics,
        "summary": " · ".join(parts),
        "class_name": name,
    }


def _library_card(meta: dict) -> dict:
    lib_id = meta["id"]
    root = _root()
    base = _library_dir(lib_id)
    available = bool(base and base.is_dir())
    card = {
        "id": lib_id,
        "name": meta["name"],
        "role": meta["role"],
        "desc": meta["desc"],
        "available": available,
        "metrics": [],
        "summary": "未接入本地目录",
        "root_label": f"{root.name if root else '教学资料'}/{meta['dir']}",
    }
    if not available:
        return card
    try:
        if lib_id == "questions":
            card.update(_question_stats())
        elif lib_id == "knowledge":
            card.update(knowledge_summary())
            card.pop("kps", None)
        elif lib_id == "reference":
            card.update(_reference_stats())
        elif lib_id == "archive":
            card.update(_archive_stats())
    except Exception as exc:  # 单个库坏了不影响总览
        card["summary"] = f"读取失败：{exc}"
    return card


def overview() -> dict:
    root = _root()
    libraries = [_library_card(meta) for meta in LIBRARIES]
    class_info = None
    if root:
        data = _load_student_data()
        summary = data.get("summary") or {}
        class_dir = _class_dir()
        exams_meta = (data.get("exams") or {}).get("exams") or []
        class_info = {
            "name": summary.get("class") or (class_dir.name if class_dir else ""),
            "students": len(summary.get("students") or {}),
            "exams": len(exams_meta),
            "engine_sessions": len(summary.get("exam_stats") or {}),
            "updated": summary.get("updated") or "",
        }
    modules = [
        {"id": "libraries", "name": "教学四库", "desc": "总题库 · 资料库 · 知识库 · 教学档案库"},
        {"id": "scores", "name": "成绩系统", "desc": "月考 / 期中 / 诊断卷对比与班级学情"},
        {"id": "wrong", "name": "错题单", "desc": "按薄弱考点生成可打印回炉单"},
        {"id": "papers", "name": "千人千卷出卷", "desc": "一人一卷、选项重排、逐人答案键"},
    ]
    configured = bool(root and root.is_dir())
    return {
        "configured": configured,
        "root_label": root.name if root else "",
        "libraries": libraries,
        "class_info": class_info,
        "modules": modules,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }


# --------------------------------------------------------------------------- #
# 四库目录浏览与文件定位
# --------------------------------------------------------------------------- #
def library_meta(lib_id: str) -> dict:
    meta = _LIB_BY_ID.get(lib_id)
    if not meta:
        raise TeachingError("未知的资料库")
    return meta


def list_library(lib_id: str, rel_path: str = "") -> dict:
    meta = library_meta(lib_id)
    root = _library_dir(lib_id)
    if not root or not root.is_dir():
        raise TeachingError(f"{meta['name']} 尚未接入本地目录")
    clean = (rel_path or "").replace("\\", "/").strip("/")
    if any(part == ".." for part in clean.split("/") if part):
        raise TeachingError("路径不合法")
    root_resolved = root.resolve()
    target = (root_resolved / clean).resolve() if clean else root_resolved
    try:
        target.relative_to(root_resolved)
    except ValueError:
        raise TeachingError("路径不在该资料库内")
    if not target.exists():
        raise TeachingError("目录或文件不存在")
    if target.is_file():
        rel = target.relative_to(root_resolved).as_posix()
        return {
            "library": {"id": lib_id, "name": meta["name"]},
            "path": rel,
            "type": "file",
            "file": {"name": target.name, "size": target.stat().st_size},
        }
    entries = []
    total = 0
    try:
        items = list(target.iterdir())
    except OSError as exc:
        raise TeachingError(f"无法读取目录：{exc}")
    for p in sorted(items, key=lambda x: (not x.is_dir(), x.name.lower())):
        if p.name.startswith(".") or p.name in ("node_modules", "__pycache__"):
            continue
        total += 1
        try:
            stat = p.stat()
            entries.append({
                "name": p.name,
                "is_dir": p.is_dir(),
                "size": 0 if p.is_dir() else stat.st_size,
                "mtime": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                "ext": "" if p.is_dir() else p.suffix.lower().lstrip("."),
            })
        except OSError:
            continue
    rel = target.relative_to(root_resolved).as_posix()
    return {
        "library": {"id": lib_id, "name": meta["name"]},
        "path": "" if rel == "." else rel,
        "type": "dir",
        "total": total,
        "truncated": total > 400,
        "entries": entries[:400],
    }


def resolve_file(lib_id: str, rel_path: str) -> Path:
    meta = library_meta(lib_id)
    root = _library_dir(lib_id)
    if not root or not root.is_dir():
        raise TeachingError(f"{meta['name']} 尚未接入本地目录")
    clean = (rel_path or "").replace("\\", "/").strip("/")
    if not clean or any(part == ".." for part in clean.split("/")):
        raise TeachingError("路径不合法")
    root_resolved = root.resolve()
    target = (root_resolved / clean).resolve()
    try:
        target.relative_to(root_resolved)
    except ValueError:
        raise TeachingError("路径不在该资料库内")
    if not target.is_file():
        raise TeachingError("文件不存在")
    return target


# --------------------------------------------------------------------------- #
# 成绩系统
# --------------------------------------------------------------------------- #
def _student_meta_map() -> dict:
    data = _load_student_data()
    meta = data.get("students_meta") or {}
    out = {}
    for item in meta.get("students") or []:
        if isinstance(item, dict) and item.get("student_id"):
            out[item["student_id"]] = item
    return out


def _summary_students() -> dict:
    data = _load_student_data()
    return (data.get("summary") or {}).get("students") or {}


def _class_name() -> str:
    data = _load_student_data()
    summary = data.get("summary") or {}
    return summary.get("class") or (_class_dir().name if _class_dir() else "")


def _exam_stat_cards(rows: list[dict]) -> list[dict]:
    specs = [
        ("monthly", "第一次月考（接手初）"),
        ("midterm", "期中考试"),
        ("diagnostic", "诊断卷"),
    ]
    cards = []
    for key, label in specs:
        values = [r.get(key) for r in rows if isinstance(r.get(key), (int, float))]
        if not values:
            cards.append({"key": key, "name": label, "count": 0, "avg": None, "max": None, "min": None})
            continue
        cards.append({
            "key": key,
            "name": label,
            "count": len(values),
            "avg": round(sum(values) / len(values), 1),
            "max": max(values),
            "min": min(values),
        })
    return cards


def scores() -> dict:
    students = _summary_students()
    meta_map = _student_meta_map()
    table = _load_scores_table()
    rows = []
    if table:
        for raw in table["rows"]:
            sid = next((k for k, v in meta_map.items() if v.get("姓名") == raw["name"]), "")
            if not sid:
                sid = next((k for k, v in students.items() if v.get("姓名") == raw["name"]), "")
            sm = students.get(sid) or {}
            rows.append({
                **raw,
                "student_id": sid,
                "group": (meta_map.get(sid) or {}).get("组别") or sm.get("组别") or "",
                "engine_accuracy": sm.get("正确率"),
                "engine_attempts": sm.get("题次"),
                "weak_count": sm.get("薄弱"),
            })
    else:
        for sid, sm in sorted(students.items()):
            rows.append({
                "student_id": sid,
                "name": sm.get("姓名") or "",
                "group": sm.get("组别") or "",
                "monthly": None, "monthly_rank": None,
                "midterm": None, "midterm_rank": None, "rank_change": None,
                "diagnostic": None, "diag_1": None, "diag_2": None, "diag_3": None,
                "note": "",
                "engine_accuracy": sm.get("正确率"),
                "engine_attempts": sm.get("题次"),
                "weak_count": sm.get("薄弱"),
            })
    rows.sort(key=lambda r: (r.get("midterm_rank") is None, r.get("midterm_rank") or 9999, r.get("name") or ""))
    data = _load_student_data()
    summary = data.get("summary") or {}
    exams_meta = []
    for ex in (data.get("exams") or {}).get("exams") or []:
        exams_meta.append({
            "exam_id": ex.get("exam_id"),
            "name": ex.get("名称"),
            "date": ex.get("日期"),
            "type": ex.get("类型"),
            "status": ex.get("状态"),
            "covered": ex.get("覆盖人数"),
            "in_engine": ex.get("是否入引擎"),
            "note": ex.get("备注") or "",
        })
    engine_stats = []
    for key, item in (summary.get("exam_stats") or {}).items():
        engine_stats.append({"date": key, **item})
    kp_rows = summary.get("kp_rows") or []
    return {
        "class_name": _class_name(),
        "updated": summary.get("updated") or "",
        "source": table["path"].name if table else "学生成长系统 summary.json",
        "exam_cards": _exam_stat_cards(rows),
        "rows": rows,
        "exams_meta": exams_meta,
        "engine_exam_stats": engine_stats,
        "kp_rows": kp_rows,
        "student_count": len(students) or len(rows),
        "notice": "成绩与姓名只在本机读取，不写入仓库。",
    }


# --------------------------------------------------------------------------- #
# 题池、错题单与千人千卷
# --------------------------------------------------------------------------- #
def _looks_like_pool(raw) -> bool:
    if isinstance(raw, dict):
        for items in raw.values():
            if isinstance(items, list) and items and isinstance(items[0], dict) and ("qid" in items[0] or "stem" in items[0]):
                return True
    if isinstance(raw, list):
        return bool(raw and isinstance(raw[0], dict) and ("qid" in raw[0] or "stem" in raw[0]))
    return False


def _pool_path() -> Path | None:
    archive = _library_dir("archive")
    if not archive:
        return None
    base = archive / "01_跨班资产" / "_千人千卷数据"
    if not base.is_dir():
        return None
    preferred = base / "题池_总题库自动_20261217.json"
    if preferred.is_file() and _looks_like_pool(_read_json(preferred)):
        return preferred
    # 兼容其他目录命名：按修改时间倒序找真正含题目的题池，跳过统计报告和空文件
    for pattern in ("*题池*.json", "*.json"):
        candidates = sorted(base.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        for candidate in candidates:
            if "报告" in candidate.name or not candidate.is_file():
                continue
            if _looks_like_pool(_read_json(candidate)):
                return candidate
    return None


def _load_pool() -> dict:
    path = _pool_path()
    if not path:
        return {}
    stat = path.stat()
    key = ("pool", str(path), stat.st_mtime_ns, stat.st_size)
    if key in _CACHE:
        return _CACHE[key]
    raw = _read_json(path)
    questions = []
    if isinstance(raw, dict):
        for key_name, items in raw.items():
            if isinstance(items, list):
                for q in items:
                    if isinstance(q, dict) and q.get("qid"):
                        q = dict(q)
                        q.setdefault("_sheet", key_name)
                        questions.append(q)
    elif isinstance(raw, list):
        questions = [q for q in raw if isinstance(q, dict) and q.get("qid")]
    data = {"path": path, "questions": questions}
    _CACHE[key] = data
    return data


def _clean_option(text: str) -> str:
    return _OPT_PREFIX.sub("", str(text or "")).strip()


def _weak_list(student: dict) -> list[dict]:
    weak = student.get("薄弱清单") or student.get("最弱3考点") or []
    out = []
    for item in weak:
        if isinstance(item, dict) and item.get("kp_id"):
            out.append(item)
    out.sort(key=lambda x: (x.get("accuracy") is None, x.get("accuracy", 100)))
    return out


def _shuffle_question(q: dict, rng: random.Random) -> dict:
    opts_raw = [str(x) for x in (q.get("opts") or [])][:4]
    texts = [_clean_option(x) for x in opts_raw]
    ans = str(q.get("ans") or "").strip().upper()
    correct_old = None
    if ans and "A" <= ans[0] <= "D":
        idx = ord(ans[0]) - 65
        if 0 <= idx < len(texts):
            correct_old = idx
    order = list(range(len(texts)))
    rng.shuffle(order)
    new_opts = []
    new_answer_idx = None
    for new_i, old_i in enumerate(order):
        new_opts.append(f"{chr(65 + new_i)}. {texts[old_i]}")
        if old_i == correct_old:
            new_answer_idx = new_i
    answer_letter = chr(65 + new_answer_idx) if new_answer_idx is not None else ""
    answer_text = new_opts[new_answer_idx] if new_answer_idx is not None else ""
    return {
        "qid": q.get("qid"),
        "stem": q.get("stem") or "",
        "opts": new_opts,
        "answer_letter": answer_letter,
        "answer_text": answer_text,
        "kp": q.get("kp") or "",
        "kp_name": q.get("kp_name") or "",
        "sec": q.get("sec") or "",
        "book": q.get("book") or "",
        "unit": q.get("unit") or "",
        "src": q.get("src") or "",
    }


def _pick_questions(student_id: str, weak: list[dict], count: int = 20) -> list[dict]:
    pool = _load_pool().get("questions") or []
    if not pool:
        return []
    pool_by_kp: dict[str, list[dict]] = defaultdict(list)
    for q in pool:
        if q.get("kp"):
            pool_by_kp[str(q["kp"])].append(q)
    rng = random.Random(f"learning-system|teaching|{student_id}")
    kp_order: list[str] = []
    for item in weak:
        kp = item.get("kp_id") or item.get("kp")
        if kp and kp in pool_by_kp and kp not in kp_order:
            kp_order.append(str(kp))
    used: set[str] = set()
    picked: list[dict] = []
    # 每个薄弱考点先取 1 题，第二轮再补 1 题，尽量分散
    for _round in range(2):
        for kp in kp_order:
            if len(picked) >= count:
                break
            candidates = [q for q in pool_by_kp.get(kp, []) if q.get("qid") not in used]
            if not candidates:
                continue
            q = rng.choice(candidates)
            used.add(str(q.get("qid")))
            picked.append(q)
    if len(picked) < count:
        rest = [q for q in pool if q.get("qid") not in used]
        rng.shuffle(rest)
        for q in rest[: count - len(picked)]:
            used.add(str(q.get("qid")))
            picked.append(q)
    return [_shuffle_question(q, rng) for q in picked]


def _diagnosis_files(student_id: str) -> list[dict]:
    archive = _library_dir("archive")
    class_dir = _class_dir()
    meta_map = _student_meta_map()
    meta = meta_map.get(student_id) or {}
    if not (archive and class_dir and meta):
        return []
    class_rel = _rel_to_archive(class_dir)
    folder_rel = str(meta.get("档案目录") or "").strip("/")
    out = []
    for name in meta.get("档案文件") or []:
        if not isinstance(name, str):
            continue
        rel = f"{class_rel}/{folder_rel}/{name}" if folder_rel else f"{class_rel}/{name}"
        if (archive / rel).is_file():
            out.append({"name": name, "path": rel})
    return out


def wrong_sheet(student_id: str) -> dict:
    students = _summary_students()
    student = students.get(student_id)
    if not student:
        raise TeachingError("找不到该学生")
    meta = _student_meta_map().get(student_id) or {}
    weak = _weak_list(student)
    pool = _load_pool().get("questions") or []
    pool_by_kp: dict[str, list[dict]] = defaultdict(list)
    for q in pool:
        if q.get("kp"):
            pool_by_kp[str(q["kp"])].append(q)
    rng = random.Random(f"wrong|{student_id}")
    picked: list[dict] = []
    used: set[str] = set()
    for item in weak:
        if len(picked) >= 8:
            break
        kp = item.get("kp_id") or item.get("kp")
        candidates = [q for q in pool_by_kp.get(str(kp), []) if q.get("qid") not in used]
        if not candidates:
            continue
        q = rng.choice(candidates)
        used.add(str(q.get("qid")))
        picked.append(q)
    if len(picked) < min(8, len(pool)):
        rest = [q for q in pool if q.get("qid") not in used]
        rng.shuffle(rest)
        picked.extend(rest[: 8 - len(picked)])
    questions = [_shuffle_question(q, rng) for q in picked]
    return {
        "student": {
            "student_id": student_id,
            "name": student.get("姓名") or meta.get("姓名") or "",
            "group": student.get("组别") or meta.get("组别") or "",
            "seat_no": meta.get("学号") or "",
            "class_name": _class_name(),
            "attempts": student.get("题次"),
            "correct": student.get("对"),
            "wrong": student.get("错"),
            "accuracy": student.get("正确率"),
            "mastered": student.get("已掌握"),
            "weak_count": student.get("薄弱"),
            "weak_list": weak,
        },
        "title": "英语错题回炉单",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "questions": questions,
        "diagnosis_files": _diagnosis_files(student_id),
        "notice": "按最近三次入引擎的薄弱考点，从本地自动题池抽题；打印后可直接回炉重练。",
    }


def _formal_paper_artifacts() -> list[dict]:
    class_dir = _class_dir()
    archive = _library_dir("archive")
    if not (class_dir and archive):
        return []
    dirs = sorted(
        [p for p in class_dir.iterdir() if p.is_dir() and p.name.startswith("_期末综合卷_")],
        key=lambda p: p.name, reverse=True,
    ) if class_dir.is_dir() else []
    if not dirs:
        return []
    folder = dirs[0]
    out = []
    for p in sorted(folder.iterdir(), key=lambda x: x.name):
        if not p.is_file() or p.suffix.lower() not in (".pdf", ".xlsx", ".json", ".md"):
            continue
        out.append({
            "name": p.name,
            "size": p.stat().st_size,
            "path": _rel_to_archive(p),
            "ext": p.suffix.lower().lstrip("."),
        })
    return out


def _paper_summary_cache_key() -> tuple:
    data = _load_student_data()
    s = data.get("summary") or {}
    pool = _load_pool()
    return (
        len(s.get("students") or {}),
        str(s.get("updated") or ""),
        str(pool.get("path") or ""),
        pool["path"].stat().st_mtime_ns if pool.get("path") and pool["path"].is_file() else 0,
    )


def paper_list() -> dict:
    students = _summary_students()
    meta_map = _student_meta_map()
    key = ("paper_list", _paper_summary_cache_key())
    cached = _CACHE.get(key)
    if isinstance(cached, dict) and cached.get("_ts", 0) > 0:
        import time as _time
        if _time.time() - cached["_ts"] < 60:
            return cached["data"]
    items = []
    for sid, student in sorted(students.items()):
        weak = _weak_list(student)
        qs = _pick_questions(sid, weak)
        items.append({
            "student_id": sid,
            "name": student.get("姓名") or (meta_map.get(sid) or {}).get("姓名") or "",
            "group": student.get("组别") or (meta_map.get(sid) or {}).get("组别") or "",
            "total": len(qs),
            "unique_qids": len({q["qid"] for q in qs}),
            "weak_count": len(weak),
            "top_kps": [{"kp": w.get("kp_id"), "name": w.get("名称"), "accuracy": w.get("accuracy")} for w in weak[:3]],
        })
    pool = _load_pool()
    data = {
        "class_name": _class_name(),
        "student_count": len(students),
        "pool_total": len(pool.get("questions") or []),
        "pool_file": pool["path"].name if pool.get("path") else "",
        "items": items,
        "formal_artifacts": _formal_paper_artifacts(),
        "notice": "每人按薄弱考点从自动题池抽题，并重排选项顺序；同一学生同一设备可复现。",
    }
    import time as _time
    _CACHE[key] = {"_ts": _time.time(), "data": data}
    return data


def make_paper(student_id: str) -> dict:
    students = _summary_students()
    student = students.get(student_id)
    if not student:
        raise TeachingError("找不到该学生")
    meta = _student_meta_map().get(student_id) or {}
    weak = _weak_list(student)
    qs = _pick_questions(student_id, weak)
    return {
        "student": {
            "student_id": student_id,
            "name": student.get("姓名") or meta.get("姓名") or "",
            "group": student.get("组别") or meta.get("组别") or "",
            "seat_no": meta.get("学号") or "",
            "class_name": _class_name(),
        },
        "title": "英语个性化练习卷（千人千卷）",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total": len(qs),
        "questions": qs,
        "weak_kps": [{"kp": w.get("kp_id"), "name": w.get("名称"), "accuracy": w.get("accuracy")} for w in weak],
        "answer_key": [
            {"no": i + 1, "qid": q["qid"], "answer": q["answer_letter"], "kp": q["kp"], "kp_name": q["kp_name"]}
            for i, q in enumerate(qs)
        ],
        "notice": "按薄弱考点从本地题池自动组卷：一人一卷、选项顺序重排、附逐人答案键；正式期末卷请使用档案库里已审核的 PDF 版本。",
    }


def data_status() -> dict:
    """测试 / 页面初始化用：返回四库接入状态与文件存在性。"""
    root = _root()
    return {
        "configured": bool(root and root.is_dir()),
        "root_label": root.name if root else "",
        "libraries": {
            meta["id"]: {
                "exists": bool(_library_dir(meta["id"]) and _library_dir(meta["id"]).is_dir()),
                "path_exists": (_library_dir(meta["id"]).is_dir() if _library_dir(meta["id"]) else False),
            }
            for meta in LIBRARIES
        },
    }
