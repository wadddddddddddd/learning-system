import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import db, growth, packs, paths, seed, service  # noqa: E402


class V02FeatureTest(unittest.TestCase):
    """v0.2 新功能：等级经验、多题型、背题、讲义、收藏、重置、班级管理。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._old_db = paths.DB_PATH
        paths.DB_PATH = Path(cls._tmp.name) / "test_v02.db"
        service.reload_packs()
        assert seed.seed_if_empty()
        cls.meta = service.meta()
        cls.pack_id = "demo-english"
        cls.class_id = next(c["id"] for c in cls.meta["classes"] if c["pack_id"] == cls.pack_id)
        cls.qmap = {q["id"]: q for q in service.get_packs()[cls.pack_id]["questions"]}

    @classmethod
    def tearDownClass(cls):
        paths.DB_PATH = cls._old_db
        cls._tmp.cleanup()

    def setUp(self):
        service.reset_learner({"pack_id": self.pack_id, "confirm": "RESET"})

    def _answer(self, qid, answer):
        return service.submit_answer({"pack_id": self.pack_id, "question_id": qid, "answer": answer})

    # ---------- 示例包与题型 ---------- #
    def test_demo_packs_have_new_question_types_and_lecture_fields(self):
        for pid in ("demo-english", "demo-math"):
            pack = service.get_packs()[pid]
            types = {q["type"] for q in pack["questions"]}
            self.assertEqual(types, {"single", "multi", "judge"})
            self.assertGreaterEqual(len(pack["questions"]), 30)
            for kp in pack["kps"]:
                self.assertTrue(kp.get("mnemonic"))
                self.assertTrue(kp.get("points"))
                self.assertTrue(kp.get("pitfalls"))
            for q in pack["questions"]:
                if q["type"] == "multi":
                    self.assertIsInstance(q["answer"], list)
                    self.assertGreaterEqual(len(q["answer"]), 2)
                if q["type"] == "judge":
                    self.assertEqual(q["options"], ["正确", "错误"])

    def test_multi_and_judge_grading(self):
        multi = next(q for q in self.qmap.values() if q["type"] == "multi")
        partial = multi["answer"][:1]
        wrong = self._answer(multi["id"], partial)
        self.assertFalse(wrong["correct"])
        self.assertEqual(wrong["given"], partial)
        self.assertEqual(wrong["correct_answer"], multi["answer"])

        right = self._answer(multi["id"], multi["answer"])
        self.assertTrue(right["correct"])
        self.assertEqual(right["type"], "multi")

        # 多选传单个整数应被拒绝
        with self.assertRaises(service.ServiceError):
            self._answer(multi["id"], multi["answer"][0])

        judge = next(q for q in self.qmap.values() if q["type"] == "judge")
        ok = self._answer(judge["id"], judge["answer"])
        self.assertTrue(ok["correct"])
        self.assertEqual(ok["type"], "judge")

    def test_answer_rejects_out_of_range_multi(self):
        multi = next(q for q in self.qmap.values() if q["type"] == "multi")
        with self.assertRaises(service.ServiceError):
            self._answer(multi["id"], [0, 99])
        with self.assertRaises(service.ServiceError):
            self._answer(multi["id"], [])

    def test_pack_validation_rejects_bad_multi(self):
        pack = {"id": "bad", "name": "坏包", "kps": [{"id": "k1", "title": "点"}]}
        bad_multi = [{"id": "q1", "kp_id": "k1", "type": "multi", "stem": "题干", "options": ["A", "B", "C"], "answer": 0}]
        with self.assertRaises(packs.PackError):
            packs.validate_pack(pack, bad_multi)

        dup_multi = [{"id": "q1", "kp_id": "k1", "type": "multi", "stem": "题干", "options": ["A", "B", "C"], "answer": [0, 0]}]
        with self.assertRaises(packs.PackError):
            packs.validate_pack(pack, dup_multi)

        bad_judge = [{"id": "q1", "kp_id": "k1", "type": "judge", "stem": "题干", "answer": 0}]
        packs.validate_pack(pack, bad_judge)
        self.assertEqual(bad_judge[0]["options"], ["正确", "错误"])

        bad_type = [{"id": "q1", "kp_id": "k1", "type": "essay", "stem": "题干", "options": ["A", "B"], "answer": 0}]
        with self.assertRaises(packs.PackError):
            packs.validate_pack(pack, bad_type)

    # ---------- 等级与经验 ---------- #
    def test_level_rules(self):
        self.assertEqual(len(growth.LEVEL_XP), 10)
        self.assertEqual(len(growth.LEVEL_TITLES), 10)
        self.assertEqual(growth.LEVEL_XP, sorted(growth.LEVEL_XP))
        lv0 = growth.level_info(0)
        self.assertEqual(lv0["level"], 0)
        self.assertEqual(lv0["to_next"], growth.LEVEL_XP[1])
        self.assertFalse(lv0["is_max"])
        mid = growth.level_info(growth.LEVEL_XP[3] + 10)
        self.assertEqual(mid["level"], 3)
        self.assertGreater(mid["progress"], 0)
        top = growth.level_info(99999)
        self.assertTrue(top["is_max"])
        self.assertEqual(top["level"], 9)
        self.assertEqual(top["to_next"], 0)

    def test_xp_correct_10_wrong_1_and_overview_fields(self):
        q1 = next(q for q in self.qmap.values() if q["type"] == "single")
        right = self._answer(q1["id"], q1["answer"])
        self.assertEqual(right["xp_gain"], growth.XP_CORRECT)
        self.assertEqual(right["xp"], 10)
        wrong_ans = (q1["answer"] + 1) % len(q1["options"])
        wrong = self._answer(q1["id"], wrong_ans)
        self.assertEqual(wrong["xp_gain"], growth.XP_WRONG)
        self.assertEqual(wrong["xp"], 11)

        ov = service.learner_overview(self.pack_id)
        self.assertEqual(ov["xp"], 11)
        self.assertEqual(ov["level"]["xp"], 11)
        self.assertEqual(ov["level"]["level"], 0)
        self.assertEqual(len(ov["level"]["ladder"]), 10)
        self.assertEqual(len(ov["trend"]), 14)
        self.assertEqual(ov["trend"][-1]["total"], 2)
        self.assertEqual(ov["trend"][-1]["correct"], 1)
        self.assertEqual(ov["trend"][-1]["wrong"], 1)
        self.assertEqual(ov["correct_total"], 1)
        self.assertEqual(ov["accuracy"], 0.5)
        self.assertEqual(ov["favorites_count"], 0)
        kp = next(k for k in ov["kps"] if k["id"] == q1["kp_id"])
        self.assertTrue(kp["mnemonic"])
        self.assertTrue(kp["points"])
        self.assertTrue(kp["pitfalls"])
        self.assertGreaterEqual(kp["question_count"], 1)

    # ---------- 练习 / 背题 / 讲义 ---------- #
    def test_practice_default_count_and_public_fields(self):
        data = service.learner_practice(self.pack_id)
        self.assertEqual(len(data["items"]), 10)
        self.assertEqual(len({it["id"] for it in data["items"]}), 10)
        for it in data["items"]:
            self.assertNotIn("answer", it)
            self.assertNotIn("explanation", it)
            self.assertIn(it["type"], {"single", "multi", "judge"})
            self.assertIn("favorite", it)
            self.assertIn("tier", it)

    def test_recite_shows_answers_without_recording_attempts(self):
        data = service.learner_recite(self.pack_id)
        self.assertEqual(len(data["items"]), len(self.qmap))
        for it in data["items"]:
            self.assertIn("answer", it)
            self.assertIn("explanation", it)
        ov = service.learner_overview(self.pack_id)
        self.assertEqual(ov["attempt_total"], 0)

        only_kp = service.learner_recite(self.pack_id, kp_id="e5", count=2)
        self.assertEqual(len(only_kp["items"]), 2)
        self.assertTrue(all(it["kp_id"] == "e5" for it in only_kp["items"]))

    def test_lecture_and_wrong_items(self):
        q1 = next(q for q in self.qmap.values() if q["type"] == "single")
        wrong_ans = (q1["answer"] + 1) % len(q1["options"])
        self._answer(q1["id"], wrong_ans)
        lec = service.learner_lecture(self.pack_id, q1["kp_id"])
        self.assertTrue(lec["kp"]["mnemonic"])
        self.assertTrue(lec["kp"]["points"])
        self.assertTrue(lec["kp"]["pitfalls"])
        self.assertEqual(lec["mastery"]["status"], "weak")
        self.assertEqual(len(lec["wrong_items"]), 1)
        self.assertEqual(lec["wrong_items"][0]["id"], q1["id"])

    # ---------- 错题本 / 收藏 / 重置 ---------- #
    def test_wrongbook_and_favorites(self):
        q1 = next(q for q in self.qmap.values() if q["type"] == "single")
        wrong_ans = (q1["answer"] + 1) % len(q1["options"])
        self._answer(q1["id"], wrong_ans)
        wb = service.learner_wrongbook(self.pack_id)
        self.assertEqual(len(wb["items"]), 1)
        item = wb["items"][0]
        self.assertEqual(item["type"], "single")
        self.assertEqual(item["correct_answer"], [q1["answer"]])
        self.assertEqual(item["given"], wrong_ans)
        self.assertFalse(item["favorite"])

        self.assertTrue(service.toggle_favorite({"pack_id": self.pack_id, "question_id": q1["id"], "on": True})["on"])
        fav = service.learner_favorites(self.pack_id)
        self.assertEqual(len(fav["items"]), 1)
        self.assertEqual(fav["items"][0]["correct_answer"], [q1["answer"]])
        self.assertEqual(service.learner_overview(self.pack_id)["favorites_count"], 1)
        self.assertTrue(service.learner_wrongbook(self.pack_id)["items"][0]["favorite"])

        # 重练答对后移出错题本，但收藏还在
        self._answer(q1["id"], q1["answer"])
        self.assertEqual(len(service.learner_wrongbook(self.pack_id)["items"]), 0)
        self.assertEqual(len(service.learner_favorites(self.pack_id)["items"]), 1)

        service.toggle_favorite({"pack_id": self.pack_id, "question_id": q1["id"], "on": False})
        self.assertEqual(len(service.learner_favorites(self.pack_id)["items"]), 0)

    def test_reset_requires_confirm_and_clears_state(self):
        q1 = next(q for q in self.qmap.values() if q["type"] == "single")
        self._answer(q1["id"], q1["answer"])
        service.toggle_favorite({"pack_id": self.pack_id, "question_id": q1["id"], "on": True})

        with self.assertRaises(service.ServiceError):
            service.reset_learner({"pack_id": self.pack_id, "confirm": "reset"})

        res = service.reset_learner({"pack_id": self.pack_id, "confirm": "RESET"})
        self.assertTrue(res["ok"])
        ov = service.learner_overview(self.pack_id)
        self.assertEqual(ov["attempt_total"], 0)
        self.assertEqual(ov["xp"], 0)
        self.assertEqual(ov["favorites_count"], 0)
        self.assertEqual(len(service.learner_favorites(self.pack_id)["items"]), 0)

    # ---------- 教学端：班级 / 名单 / 历史试卷 ---------- #
    def test_create_class_add_students_and_papers(self):
        cls = service.create_class({"name": "测试班", "pack_id": self.pack_id, "note": "单元测"})
        self.assertEqual(cls["name"], "测试班")
        self.assertEqual(cls["student_count"], 0)

        added = service.add_students({"class_id": cls["id"], "text": "01 张三\n李四\n03 王五"})
        self.assertEqual(added["added"], 3)

        ov = service.teacher_overview(cls["id"])
        self.assertEqual(ov["stats"]["students"], 3)
        names = [(s["seat_no"], s["name"]) for s in ov["students"]]
        self.assertEqual(names[0], ("01", "张三"))
        self.assertEqual(names[1][1], "李四")
        self.assertTrue(names[1][0])
        self.assertEqual(names[2], ("03", "王五"))

        # 重复导入同名不应重复建人
        again = service.add_students({"class_id": cls["id"], "text": "张三\n赵六"})
        self.assertEqual(again["added"], 1)
        self.assertEqual(service.teacher_overview(cls["id"])["stats"]["students"], 4)

        paper = service.create_paper({"class_id": cls["id"], "kp_ids": ["e1", "e2"], "count_per_kp": 2})
        listed = service.list_papers(cls["id"])
        self.assertEqual(len(listed["items"]), 1)
        row = listed["items"][0]
        self.assertEqual(row["id"], paper["id"])
        self.assertEqual(row["class_name"], "测试班")
        self.assertEqual(row["question_count"], len(paper["items"]))
        self.assertEqual(service.list_papers()["items"][0]["class_name"], "测试班")


if __name__ == "__main__":
    unittest.main()