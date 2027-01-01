import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
from engine import db, paths, seed, service, teaching  # noqa: E402


def _make_xlsx(path: Path, rows: list[list[str]], sheet_name: str = "Sheet1") -> None:
    """生成一个只含 inlineStr 的极简 xlsx，供标准库解析测试用。"""
    def col_letter(i):
        s = ""
        i += 1
        while i:
            i, rem = divmod(i - 1, 26)
            s = chr(65 + rem) + s
        return s

    cells = []
    for r_idx, row in enumerate(rows, start=1):
        cs = []
        for c_idx, value in enumerate(row):
            ref = f"{col_letter(c_idx)}{r_idx}"
            text = str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            cs.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
        cells.append(f'<row r="{r_idx}">{"".join(cs)}</row>')
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(cells)}</sheetData></worksheet>'
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   f'<sheets><sheet name="{sheet_name}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '</Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)


class TeachingFixtureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name) / "教学资料"
        cls.root = root
        # 总题库
        qdir = root / "英语教学总题库"
        qdir.mkdir(parents=True)
        _make_xlsx(
            qdir / "_总题库_20261130.xlsx",
            [
                ["kp_id", "板块", "知识点", "知识点年级学期", "前置kp_id", "题型", "可独立命题", "卷册", "单元", "大题", "题干"],
                ["K1", "语法", "一般现在时", "五上", "—", "单选", "是", "5上", "U1", "选择", "He ___ to school."],
                ["K1", "语法", "一般现在时", "五上", "—", "单选", "是", "5上", "U1", "选择", "She ___ English."],
                ["K2", "语音", "字母组合", "五上", "—", "单选", "是", "5上", "U2", "辨音", "选出不同类的一项。"],
            ],
            "总题库",
        )
        # 知识库
        kdir = root / "英语教学知识库"
        kdir.mkdir(parents=True)
        (kdir / "_知识库数据.json").write_text(json.dumps({
            "K1": {"kp": "K1", "name": "一般现在时", "rules": [
                {"text": "第三人称单数动词加 s", "sec": "核心语法"},
                {"text": "否定句用 doesn't", "sec": "核心语法"},
            ], "examples": [{"text": "He plays football."}]},
            "K2": {"kp": "K2", "name": "字母组合", "rules": [{"text": "ee 发 /i:/", "sec": "语音"}], "examples": []},
        }, ensure_ascii=False), encoding="utf-8")
        # 资料库
        rdir = root / "资料库"
        (rdir / "教材包").mkdir(parents=True)
        (rdir / "README.md").write_text("# 资料库\n", encoding="utf-8")
        # 教学档案库：班级 + 学生成长系统 + 题池 + 已审核期末卷
        adir = root / "英语教学档案"
        cdir = adir / "00_班级资料" / "五年级" / "测试班"
        (cdir / "03_成绩分析").mkdir(parents=True)
        _make_xlsx(
            cdir / "03_成绩分析" / "三场考试对比_月考_期中_诊断卷.xlsx",
            [
                ["姓名", "月考(接手初)", "月考班次", "期中", "期中班次", "班次变化↑", "诊断卷", "★得分率", "★★得分率", "★★★得分率", "备注"],
                ["小甲", "80", "2", "92", "1", "1", "60", "80", "60", "50", ""],
                ["小乙", "70", "3", "75", "2", "1", "55", "70", "55", "45", "诊断卷未录"],
            ],
        )
        sdata = adir / "01_跨班资产" / "学生成长系统" / "data"
        sdata.mkdir(parents=True)
        (sdata / "summary.json").write_text(json.dumps({
            "updated": "2026-12-20", "class": "测试班",
            "exam_stats": {"D20261204": {"入引擎人数": 2, "题次": 40, "对": 20, "正确率": 50.0}},
            "kp_rows": [{"kp_id": "K1", "名称": "一般现在时", "作答人次": 20, "正确率": 50, "已掌握人数": 1, "薄弱人数": 1}],
            "students": {
                "S1": {"student_id": "S1", "姓名": "小甲", "组别": "第1组", "题次": 20, "对": 12, "错": 8,
                       "正确率": 60.0, "已掌握": 1, "薄弱": 1,
                       "薄弱清单": [{"kp_id": "K1", "名称": "一般现在时", "attempts": 3, "accuracy": 40.0}]},
                "S2": {"student_id": "S2", "姓名": "小乙", "组别": "第2组", "题次": 20, "对": 8, "错": 12,
                       "正确率": 40.0, "已掌握": 0, "薄弱": 2,
                       "薄弱清单": [{"kp_id": "K2", "名称": "字母组合", "attempts": 3, "accuracy": 30.0}]},
            },
        }, ensure_ascii=False), encoding="utf-8")
        (sdata / "students.json").write_text(json.dumps({
            "count": 2, "students": [
                {"student_id": "S1", "姓名": "小甲", "学号": "01", "组别": "第1组"},
                {"student_id": "S2", "姓名": "小乙", "学号": "02", "组别": "第2组"},
            ],
        }, ensure_ascii=False), encoding="utf-8")
        (sdata / "exams.json").write_text(json.dumps({
            "exams": [{"exam_id": "E1", "名称": "期中", "日期": "2026-11-25", "类型": "期中", "状态": "已判", "覆盖人数": 2}]
        }, ensure_ascii=False), encoding="utf-8")
        pool_dir = adir / "01_跨班资产" / "_千人千卷数据"
        pool_dir.mkdir(parents=True)
        pool = {
            "s1": [
                {"qid": "q1", "stem": "He ___ to school.", "opts": ["A. go", "B. goes", "C. went"], "ans": "B",
                 "kp": "K1", "kp_name": "一般现在时", "sec": "语法", "book": "5上", "unit": "U1", "src": "fixture"},
                {"qid": "q2", "stem": "She ___ English.", "opts": ["A. like", "B. likes", "C. liked"], "ans": "B",
                 "kp": "K1", "kp_name": "一般现在时", "sec": "语法", "book": "5上", "unit": "U1", "src": "fixture"},
            ],
            "s2": [
                {"qid": "q3", "stem": "选出不同类的一项。", "opts": ["A. see", "B. tea", "C. green"], "ans": "B",
                 "kp": "K2", "kp_name": "字母组合", "sec": "语音", "book": "5上", "unit": "U2", "src": "fixture"},
                {"qid": "q4", "stem": "ee 的发音是？", "opts": ["A. /i:/", "B. /e/", "C. /æ/"], "ans": "A",
                 "kp": "K2", "kp_name": "字母组合", "sec": "语音", "book": "5上", "unit": "U2", "src": "fixture"},
            ],
        }
        (pool_dir / "题池_总题库自动_20261217.json").write_text(json.dumps(pool, ensure_ascii=False), encoding="utf-8")
        final_dir = cdir / "_期末综合卷_20261217"
        final_dir.mkdir(parents=True)
        (final_dir / "教师专属卷_A4.pdf").write_bytes(b"%PDF-1.4 fixture")
        cls.old_env = os.environ.get("LEARNING_SYSTEM_TEACHING_ROOT")
        os.environ["LEARNING_SYSTEM_TEACHING_ROOT"] = str(root)

    @classmethod
    def tearDownClass(cls):
        if cls.old_env is None:
            os.environ.pop("LEARNING_SYSTEM_TEACHING_ROOT", None)
        else:
            os.environ["LEARNING_SYSTEM_TEACHING_ROOT"] = cls.old_env
        cls.tmp.cleanup()

    def test_overview_reads_four_libraries(self):
        ov = teaching.overview()
        self.assertTrue(ov["configured"])
        self.assertEqual([x["id"] for x in ov["libraries"]], ["questions", "reference", "knowledge", "archive"])
        libs = {x["id"]: x for x in ov["libraries"]}
        self.assertTrue(all(x["available"] for x in ov["libraries"]))
        self.assertEqual(libs["questions"]["total"], 3)
        self.assertEqual(libs["questions"]["kp_count"], 2)
        self.assertEqual(libs["questions"]["pool_total"], 4)
        self.assertEqual(libs["knowledge"]["rule_total"], 3)
        self.assertEqual(libs["archive"]["class_name"], "测试班")
        self.assertEqual(ov["class_info"]["students"], 2)
        self.assertEqual(ov["class_info"]["exams"], 1)

    def test_library_browse_and_traversal_blocked(self):
        data = teaching.list_library("questions", "")
        self.assertEqual(data["type"], "dir")
        names = [e["name"] for e in data["entries"]]
        self.assertIn("_总题库_20261130.xlsx", names)
        with self.assertRaises(teaching.TeachingError):
            teaching.list_library("questions", "../资料库")
        with self.assertRaises(teaching.TeachingError):
            teaching.resolve_file("questions", "../资料库/README.md")

    def test_scores_merge_students(self):
        sc = teaching.scores()
        self.assertEqual(len(sc["rows"]), 2)
        self.assertEqual(sc["rows"][0]["name"], "小甲")
        self.assertEqual(sc["rows"][0]["midterm"], 92)
        self.assertEqual(sc["rows"][0]["student_id"], "S1")
        self.assertEqual([c["avg"] for c in sc["exam_cards"]], [75, 83.5, 57.5])

    def test_wrong_sheet_and_personalized_paper(self):
        ws = teaching.wrong_sheet("S1")
        self.assertEqual(ws["student"]["name"], "小甲")
        self.assertTrue(ws["questions"])
        self.assertEqual(ws["questions"][0]["answer_letter"] in ("A", "B", "C"), True)
        listing = teaching.paper_list()
        self.assertEqual(listing["student_count"], 2)
        self.assertEqual(len(listing["formal_artifacts"]), 1)
        self.assertEqual(listing["formal_artifacts"][0]["name"], "教师专属卷_A4.pdf")
        p1 = teaching.make_paper("S1")
        p2 = teaching.make_paper("S2")
        self.assertEqual(p1["total"], 4)
        self.assertEqual(len(p1["answer_key"]), 4)
        q1 = [q["kp"] for q in p1["questions"]]
        q2 = [q["kp"] for q in p2["questions"]]
        self.assertEqual(q1[0], "K1")  # 小甲最弱 K1，第一题优先 K1
        self.assertEqual(q2[0], "K2")  # 小乙最弱 K2，第一题优先 K2
        self.assertTrue(all(q["answer_letter"] == q["answer_text"][0] for q in p1["questions"]))

    def test_data_status_and_bad_student(self):
        status = teaching.data_status()
        self.assertTrue(status["configured"])
        self.assertTrue(all(x["exists"] for x in status["libraries"].values()))
        with self.assertRaises(teaching.TeachingError):
            teaching.make_paper("不存在")


class TeachingHttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / "教学资料"
        # 复用上面的 fixture 构建方式：直接调用 TeachingFixtureTest 的类方法不方便，这里建最小目录
        (cls.root / "英语教学总题库").mkdir(parents=True)
        (cls.root / "英语教学知识库").mkdir()
        (cls.root / "资料库").mkdir()
        (cls.root / "英语教学档案").mkdir()
        cls.old_env = os.environ.get("LEARNING_SYSTEM_TEACHING_ROOT")
        os.environ["LEARNING_SYSTEM_TEACHING_ROOT"] = str(cls.root)
        cls.old_db = paths.DB_PATH
        paths.DB_PATH = Path(cls.tmp.name) / "http.db"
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
        cls.tmp.cleanup()

    def _get(self, path):
        url = f"http://127.0.0.1:{self.port}{path}"
        try:
            with urllib.request.urlopen(url, timeout=10) as res:
                return res.status, res.read(), dict(res.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def test_teaching_page_and_api(self):
        code, raw, headers = self._get("/teaching.html")
        self.assertEqual(code, 200)
        self.assertIn("教学中心", raw.decode("utf-8"))
        code, raw, _ = self._get("/api/teaching/overview")
        self.assertEqual(code, 200)
        data = json.loads(raw.decode("utf-8"))
        self.assertIn("libraries", data)
        self.assertEqual(len(data["libraries"]), 4)
        code, raw, _ = self._get("/api/teaching/scores")
        self.assertEqual(code, 200)
        self.assertIn("rows", json.loads(raw.decode("utf-8")))
        code, raw, _ = self._get("/api/teaching/file?library=questions&path=../../etc/passwd")
        self.assertEqual(code, 400)

    def test_teaching_routes_require_auth_when_enabled(self):
        old_password = self.httpd.password
        old_auth = self.httpd.auth_enabled
        self.httpd.password = "secret123"
        self.httpd.auth_enabled = True
        try:
            code, raw, _ = self._get("/api/teaching/overview")
            self.assertEqual(code, 401)
            data = json.loads(raw.decode("utf-8"))
            self.assertTrue(data.get("auth_required"))
        finally:
            self.httpd.password = old_password
            self.httpd.auth_enabled = old_auth


if __name__ == "__main__":
    unittest.main()
