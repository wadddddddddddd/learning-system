import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
from engine import db, paths, rpg, seed, service, teaching  # noqa: E402


def _col_letter(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, rem = divmod(i - 1, 26)
        s = chr(65 + rem) + s
    return s


def _make_workbook(path: Path, sheets: list[tuple[str, list[list[str]]]]) -> None:
    """生成只含 inlineStr 的极简多表 xlsx，供标准库解析测试用。"""
    def esc(text: str) -> str:
        return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    path.parent.mkdir(parents=True, exist_ok=True)
    overrides = []
    rels = []
    sheet_entries = []
    with zipfile.ZipFile(path, "w") as z:
        for idx, (name, rows) in enumerate(sheets, start=1):
            cells = []
            for r_idx, row in enumerate(rows, start=1):
                cs = []
                for c_idx, value in enumerate(row):
                    ref = f"{_col_letter(c_idx)}{r_idx}"
                    cs.append(f'<c r="{ref}" t="inlineStr"><is><t>{esc(value)}</t></is></c>')
                cells.append(f'<row r="{r_idx}">{"".join(cs)}</row>')
            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(cells)}</sheetData></worksheet>'
            )
            z.writestr(f"xl/worksheets/sheet{idx}.xml", sheet_xml)
            overrides.append(
                f'<Override PartName="/xl/worksheets/sheet{idx}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
            rels.append(
                f'<Relationship Id="rId{idx}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{idx}.xml"/>'
            )
            sheet_entries.append(
                f'<sheet name="{esc(name)}" sheetId="{idx}" r:id="rId{idx}"/>'
            )
        z.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            + "".join(overrides) + '</Types>',
        )
        z.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        )
        z.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{"".join(sheet_entries)}</sheets></workbook>',
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(rels) + '</Relationships>',
        )


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def build_fixture(root: Path) -> None:
    """造一套带报告干扰文件的最小教学四库数据，供 RPG 引擎与教学中心共用。"""
    # 1. 知识库
    kdir = root / "英语教学知识库"
    _make_workbook(kdir / "_知识点主表.xlsx", [("知识点主表", [
        ["kp_id", "名称", "板块", "年级学期", "前置kp_id", "通用规则模板"],
        ["K1", "一般现在时", "语法", "五上", "—", "主语三单时动词加 s / es"],
        ["K2", "字母组合 ee", "语音", "五上", "K1", "ee 通常发长音 /i:/"],
    ])])
    _make_workbook(kdir / "_知识点知识库.xlsx", [
        ("知识点知识卡", [
            ["kp_id", "板块", "知识点", "年级学期", "常见题型", "知识规则条数",
             "知识规则摘要（原文摘录）", "例词例句条数", "例词例句摘要（原文摘录）",
             "通用规则模板（小贴士候选）", "题库题量", "来源文件数", "说明"],
            ["K1", "语法", "一般现在时", "五上", "单选", "2", "三单加 s", "1", "He plays.", "看主语", "2", "1", ""],
            ["K2", "语音", "字母组合 ee", "五上", "辨音", "1", "ee 发 /i:/", "1", "see", "长音 i:", "1", "1", ""],
        ]),
        ("规则明细", [
            ["kp_id", "类型", "内容", "单元"],
            ["K1", "规则", "第三人称单数动词加 s", "U1"],
            ["K1", "规则", "否定句用 doesn't", "U1"],
            ["K2", "规则", "ee 发 /i:/", "U2"],
        ]),
        ("术语词源", [
            ["术语", "英文 / 词根", "为什么这么叫", "一句话记忆点", "例句", "适用范围", "课堂怎么讲", "对应kp_id"],
            ["第三人称单数", "third-person singular", "he/she/it", "非你非我非复数", "He runs.", "一般现在时", "手势数人称", "K1"],
        ]),
    ])
    # 2. 总题库
    _make_workbook(root / "英语教学总题库" / "_总题库_20261130.xlsx", [("总题库", [
        ["kp_id", "板块", "知识点", "知识点年级学期", "前置kp_id", "题型", "可独立命题", "卷册", "单元", "大题", "题干", "难度"],
        ["K1", "语法", "一般现在时", "五上", "—", "单选", "是", "5上", "U1", "选择", "He ___ to school.", "易"],
        ["K1", "语法", "一般现在时", "五上", "—", "单选", "是", "5上", "U1", "选择", "She ___ English.", "中"],
        ["K2", "语音", "字母组合 ee", "五上", "—", "单选", "是", "5上", "U2", "辨音", "选出 ee 发音不同的一项。", "易"],
    ])])
    # 3. 档案库
    adir = root / "英语教学档案"
    cdir = adir / "00_班级资料" / "五年级" / "测试班"
    (cdir / "03_成绩分析").mkdir(parents=True)
    sdata = adir / "01_跨班资产" / "学生成长系统" / "data"
    _write_json(sdata / "summary.json", {
        "updated": "2026-12-20", "class": "测试班", "students": {},
    })
    _write_json(sdata / "students.json", {
        "count": 2, "students": [
            {"student_id": "S1", "姓名": "小甲", "学号": "01", "组别": "第1组"},
            {"student_id": "S2", "姓名": "小乙", "学号": "02", "组别": "第2组"},
        ],
    })
    pool_dir = adir / "01_跨班资产" / "_千人千卷数据"
    _write_json(pool_dir / "名单_2人_20261214.json", [
        {"name": "小甲", "sid": "01", "group": "第1组", "total": 80},
        {"name": "小乙", "sid": "02", "group": "第2组", "total": 70},
    ])
    _write_json(pool_dir / "个人属性维度_20261214.json", {
        "小甲": {"dims": [["语音", 1], ["词汇", 3], ["语法", 4], ["交际", 2], ["阅读", 2]]},
        "小乙": {"dims": [["语音", 2], ["词汇", 2], ["语法", 1], ["交际", 3], ["阅读", 2]]},
    })
    _write_json(pool_dir / "题级kp明细_20261214.json", {
        "小甲": {"K1": {"rate": 90, "n": 4}, "K2": {"rate": 40, "n": 3}},
        "小乙": {"K1": {"rate": 55, "n": 4}, "K2": {"rate": 35, "n": 4}},
    })
    _write_json(pool_dir / "小贴士_20261214.json", {
        "小甲": {"kp": "K2", "kp_name": "字母组合 ee", "rate": 40, "n": 3, "tip": "ee 通常发 /i:/"},
        "小乙": {"kp": "K1", "kp_name": "一般现在时", "rate": 55, "n": 4, "tip": "三单别忘加 s"},
    })
    _write_json(pool_dir / "逐人阶段与难度权重_20261214.json", {
        "小甲": {"low": 0.4, "mid": 0.4, "high": 0.2},
        "小乙": {"low": 0.6, "mid": 0.3, "high": 0.1},
    })
    _write_json(pool_dir / "逐人板块配额_by属性_20261214.json", {
        "小甲": {"语音": 2, "语法": 4}, "小乙": {"语音": 3, "语法": 2},
    })
    _write_json(pool_dir / "kp短名_20261214.json", {
        "names": {"K1": "一般现在时", "K2": "字母组合 ee"},
        "block": {"K1": "语法", "K2": "语音"},
        "next": {"K1": "K2"},
    })
    pool = {
        "s1": [
            {"qid": "q1", "stem": "He ___ to school.", "opts": ["A. go", "B. goes", "C. went"], "ans": "B",
             "kp": "K1", "kp_name": "一般现在时", "sec": "语法", "book": "5上", "unit": "U1", "src": "fixture"},
            {"qid": "q2", "stem": "She ___ English.", "opts": ["A. like", "B. likes", "C. liked"], "ans": "B",
             "kp": "K1", "kp_name": "一般现在时", "sec": "语法", "book": "5上", "unit": "U1", "src": "fixture"},
        ],
        "s2": [
            {"qid": "q3", "stem": "选出 ee 发音不同的一项。", "opts": ["A. see", "B. bed", "C. green"], "ans": "B",
             "kp": "K2", "kp_name": "字母组合 ee", "sec": "语音", "book": "5上", "unit": "U2", "src": "fixture"},
        ],
    }
    _write_json(pool_dir / "题池_总题库自动_20261214.json", pool)
    # 干扰文件：统计报告，比题池更新，且也带列表字段，但不含题目
    time.sleep(0.01)
    _write_json(pool_dir / "题池_总题库自动_20261214_报告.json", {
        "generated": "2026-12-17", "bank": "总题库", "reasons": ["field check"], "kp": ["K1"],
    })
    # 最新阶段卷
    exam_dir = cdir / "_月考卷_20261214"
    _write_json(exam_dir / "组卷结果_20261214.json", {
        "exam": "阶段成长卷",
        "papers": {"小甲": {"name": "小甲"}, "小乙": {"name": "小乙"}},
        "battle": {
            "小甲": {"lv": 2, "lv_name": "筑基", "rate": 66.6, "thr": 60, "exp_max": 300,
                     "pass_exp": 200, "n": 30, "need_right": 18, "capped": False,
                     "dungeon": "一般现在时", "unlock": "字母组合 ee", "src": "诊断"},
            "小乙": {"lv": 1, "lv_name": "起步", "rate": 52.0, "thr": 60, "exp_max": 100,
                     "pass_exp": 60, "n": 25, "need_right": 15, "capped": False,
                     "dungeon": "一般现在时", "unlock": "字母组合 ee", "src": "估"},
        },
        "battle_state": {"小甲": "full", "小乙": "two"},
        "battle_gap": {"小甲": 6.6, "小乙": 12.0},
    })


class RpgEngineFixtureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / "教学资料"
        build_fixture(cls.root)
        cls.old_env = os.environ.get("LEARNING_SYSTEM_TEACHING_ROOT")
        os.environ["LEARNING_SYSTEM_TEACHING_ROOT"] = str(cls.root)
        teaching._CACHE.clear()
        rpg.clear_cache()

    @classmethod
    def tearDownClass(cls):
        if cls.old_env is None:
            os.environ.pop("LEARNING_SYSTEM_TEACHING_ROOT", None)
        else:
            os.environ["LEARNING_SYSTEM_TEACHING_ROOT"] = cls.old_env
        teaching._CACHE.clear()
        rpg.clear_cache()
        cls.tmp.cleanup()

    def setUp(self):
        teaching._CACHE.clear()
        rpg.clear_cache()

    def test_build_reads_lessons_and_students(self):
        world = rpg.RPGEngine().build()
        self.assertEqual(world["world_name"], "成长 RPG · 班级角色图鉴")
        self.assertEqual(world["class_name"], "测试班")
        totals = world["totals"]
        self.assertEqual(totals["students"], 2)
        self.assertEqual(totals["kp_nodes"], 2)
        self.assertEqual(totals["kb_rules"], 3)
        self.assertEqual(totals["kb_cards"], 2)
        self.assertEqual(totals["question_bank"], 3)
        self.assertEqual(totals["pool_questions"], 3)
        self.assertEqual(totals["sources_connected"], totals["sources_total"])
        self.assertEqual(totals["level_dist"]["1"], 1)
        self.assertEqual(totals["level_dist"]["2"], 1)
        self.assertEqual(totals["estimated_students"], 1)
        self.assertEqual(totals["battle_states"].get("full"), 1)

        ov = world["class_overview"]
        self.assertEqual(ov["kp_covered_by_bank"], 2)
        self.assertEqual(ov["kp_covered_by_pool"], 2)

        kp_map = {k["code"]: k for k in world["kp_nodes"]}
        self.assertEqual(kp_map["K1"]["bank_count"], 2)
        self.assertEqual(len(kp_map["K1"]["pool_questions"]), 2)
        self.assertEqual(len(kp_map["K2"]["pool_questions"]), 1)
        self.assertEqual(len(kp_map["K1"]["kb_rules"]), 2)
        self.assertEqual(kp_map["K1"]["card"]["name"], "一般现在时")

        students = {s["name"]: s for s in world["students"]}
        self.assertEqual(set(students), {"小甲", "小乙"})
        a = students["小甲"]
        self.assertEqual(a["lv"], 2)
        self.assertEqual(a["lv_name"], "筑基")
        self.assertEqual(a["cur_exp"], 200)
        self.assertEqual(a["dungeon_code"], "K1")
        self.assertEqual(a["unlock_code"], "K2")
        self.assertEqual([x["code"] for x in a["next_kps"]], ["K2"])
        self.assertEqual(a["state"], "full")
        self.assertEqual(a["tip"]["kp"], "K2")
        self.assertEqual(a["cls"]["name"], "语法术士")  # 语法 4 分，最强维度
        kps = {k["code"]: k for k in a["kps"]}
        self.assertEqual(kps["K1"]["status"], "mastered")
        self.assertEqual(kps["K2"]["status"], "danger")
        self.assertTrue(kps["K1"]["is_dungeon"])
        self.assertTrue(kps["K2"]["is_unlock"])
        self.assertEqual(a["tested_count"], 2)
        self.assertEqual(a["mastered_count"], 1)
        self.assertEqual(a["danger_count"], 1)
        self.assertEqual(a["strong_kp"]["code"], "K1")

        b = students["小乙"]
        self.assertEqual(b["lv"], 1)
        self.assertEqual(b["cur_exp"], 52)
        self.assertEqual(b["next_kps"][0]["code"], "K2")
        self.assertEqual(b["src"], "估")

        self.assertEqual(len(world["history"]), 1)
        self.assertEqual(world["history"][0]["kind"], "阶段成长卷")

    def test_pool_selection_ignores_report_files(self):
        engine = rpg.RPGEngine()
        qd = engine.load_qianren_data()
        self.assertEqual(qd["pool_count"], 3)
        self.assertTrue(qd["pool_path"].endswith("题池_总题库自动_20261214.json"))
        self.assertNotIn("报告", qd["pool_path"])

        # 教学中心页的题池选择也走同一套校验
        pool_path = teaching._pool_path()
        self.assertIsNotNone(pool_path)
        self.assertEqual(pool_path.name, "题池_总题库自动_20261214.json")
        self.assertEqual(len(teaching._load_pool()["questions"]), 3)

    def test_cache_and_force_refresh(self):
        first = rpg.get_state()
        second = rpg.get_state()
        self.assertEqual(first["totals"]["students"], 2)
        self.assertIs(second, first)
        third = rpg.get_state(force=True)
        self.assertIsNot(third, first)
        self.assertEqual(third["totals"]["pool_questions"], 3)

    def test_empty_root_reports_not_configured(self):
        old = os.environ.get("LEARNING_SYSTEM_TEACHING_ROOT")
        os.environ["LEARNING_SYSTEM_TEACHING_ROOT"] = str(Path(self.tmp.name) / "不存在")
        # _root 还有配置/home 兜底，这里只测显式传入空目录时不崩溃
        try:
            empty = Path(self.tmp.name) / "空目录"
            empty.mkdir(exist_ok=True)
            world = rpg.RPGEngine(root=empty).build()
            self.assertEqual(world["totals"]["students"], 0)
            self.assertEqual(world["totals"]["kp_nodes"], 0)
            self.assertEqual(world["totals"]["pool_questions"], 0)
        finally:
            if old is None:
                os.environ.pop("LEARNING_SYSTEM_TEACHING_ROOT", None)
            else:
                os.environ["LEARNING_SYSTEM_TEACHING_ROOT"] = old
            teaching._CACHE.clear()
            rpg.clear_cache()


class RpgHttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / "教学资料"
        build_fixture(cls.root)
        cls.old_env = os.environ.get("LEARNING_SYSTEM_TEACHING_ROOT")
        os.environ["LEARNING_SYSTEM_TEACHING_ROOT"] = str(cls.root)
        cls.old_db = paths.DB_PATH
        paths.DB_PATH = Path(cls.tmp.name) / "http.db"
        teaching._CACHE.clear()
        rpg.clear_cache()
        db.init_db()
        seed.seed_if_empty()
        service.reload_packs()
        cls.httpd = server.GrowthServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        paths.DB_PATH = cls.old_db
        if cls.old_env is None:
            os.environ.pop("LEARNING_SYSTEM_TEACHING_ROOT", None)
        else:
            os.environ["LEARNING_SYSTEM_TEACHING_ROOT"] = cls.old_env
        teaching._CACHE.clear()
        rpg.clear_cache()
        cls.tmp.cleanup()

    def _get(self, path):
        url = f"http://127.0.0.1:{self.port}{path}"
        try:
            with urllib.request.urlopen(url, timeout=10) as res:
                return res.status, res.read(), dict(res.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def test_rpg_page_and_state_api(self):
        code, raw, _ = self._get("/rpg.html")
        self.assertEqual(code, 200)
        text = raw.decode("utf-8")
        self.assertIn("成长 RPG", text)
        self.assertIn("/api/rpg/state", self._get("/rpg.js")[1].decode("utf-8"))

        code, raw, _ = self._get("/api/rpg/state")
        self.assertEqual(code, 200)
        data = json.loads(raw.decode("utf-8"))
        self.assertEqual(data["class_name"], "测试班")
        self.assertEqual(data["totals"]["students"], 2)
        self.assertEqual(data["totals"]["pool_questions"], 3)
        self.assertEqual(data["world_name"], "成长 RPG · 班级角色图鉴")

        code, raw, _ = self._get("/api/rpg/state?refresh=1")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw.decode("utf-8"))["totals"]["students"], 2)

    def test_rpg_and_teaching_pages_no_thesis_terms(self):
        code, raw, _ = self._get("/")
        self.assertEqual(code, 200)
        self.assertNotIn("论文", raw.decode("utf-8"))
        code, raw, _ = self._get("/app.js")
        self.assertEqual(code, 200)
        js = raw.decode("utf-8")
        self.assertIn("/rpg.html", js)
        self.assertNotIn("论文", js)
        self.assertNotIn("thesis", js.lower())
        for path in ("/teaching.html", "/teaching.js", "/teaching.css"):
            code, raw, _ = self._get(path)
            self.assertEqual(code, 200, path)
            self.assertNotIn("论文", raw.decode("utf-8"))
            self.assertNotIn("thesis", raw.decode("utf-8").lower())

    def test_rpg_route_requires_auth_when_enabled(self):
        old_password = self.httpd.password
        old_auth = self.httpd.auth_enabled
        self.httpd.password = "secret123"
        self.httpd.auth_enabled = True
        try:
            code, raw, _ = self._get("/api/rpg/state")
            self.assertEqual(code, 401)
            data = json.loads(raw.decode("utf-8"))
            self.assertTrue(data.get("auth_required"))
        finally:
            self.httpd.password = old_password
            self.httpd.auth_enabled = old_auth


if __name__ == "__main__":
    unittest.main()
