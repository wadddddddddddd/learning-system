import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import db, paths, seed, service  # noqa: E402


class ServiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._old_db = paths.DB_PATH
        paths.DB_PATH = Path(cls._tmp.name) / "test.db"
        service.reload_packs()
        assert seed.seed_if_empty()
        cls.meta = service.meta()
        cls.pack_id = "demo-math"
        cls.class_id = next(c["id"] for c in cls.meta["classes"] if c["pack_id"] == cls.pack_id)

    @classmethod
    def tearDownClass(cls):
        paths.DB_PATH = cls._old_db
        cls._tmp.cleanup()

    def test_meta_has_demo_packs_and_classes(self):
        ids = {p["id"] for p in self.meta["packs"]}
        self.assertEqual(ids, {"demo-english", "demo-math"})
        self.assertTrue(any(c["pack_id"] == "demo-math" for c in self.meta["classes"]))

    def test_learner_overview(self):
        ov = service.learner_overview(self.pack_id)
        self.assertEqual(ov["stats"]["kp_total"], len(ov["kps"]))
        self.assertEqual(len(ov["kps"]), 8)
        self.assertIsNotNone(ov["recommend"])
        self.assertIn(ov["recommend"]["kp_id"], {k["id"] for k in ov["kps"]})

    def test_practice_hides_answers(self):
        data = service.learner_practice(self.pack_id, mode="smart", count=6)
        self.assertGreater(len(data["items"]), 0)
        self.assertLessEqual(len(data["items"]), 6)
        for item in data["items"]:
            self.assertNotIn("answer", item)
            self.assertNotIn("explanation", item)

    def test_submit_answer_updates_mastery(self):
        before = service.learner_overview(self.pack_id)
        total_before = before["attempt_total"]
        q = next(q for q in service.get_packs()[self.pack_id]["questions"] if q["id"] == "m8q1")
        res = service.submit_answer({"pack_id": self.pack_id, "question_id": q["id"], "answer": q["answer"]})
        self.assertTrue(res["correct"])
        self.assertEqual(res["kp"]["id"], "m8")
        after = service.learner_overview(self.pack_id)
        self.assertEqual(after["attempt_total"], total_before + 1)
        m8 = next(k for k in after["kps"] if k["id"] == "m8")
        self.assertEqual(m8["total"], 1)

    def test_submit_rejects_bad_answer(self):
        with self.assertRaises(service.ServiceError):
            service.submit_answer({"pack_id": self.pack_id, "question_id": "m1q1", "answer": 99})

    def test_teacher_overview_and_drawers(self):
        t = service.teacher_overview(self.class_id)
        self.assertEqual(t["stats"]["students"], 24)
        self.assertEqual(len(t["kps"]), 8)
        self.assertEqual(len(t["students"]), 24)
        self.assertEqual(len(t["weak_ranking"]), 8)

        kp_id = t["weak_ranking"][0]
        d = service.teacher_kp_detail(self.class_id, kp_id)
        self.assertEqual(len(d["students"]), 24)

        sid = t["students"][0]["id"]
        s = service.teacher_student_detail(sid)
        self.assertEqual(len(s["kps"]), 8)

    def test_create_paper(self):
        paper = service.create_paper({
            "class_id": self.class_id,
            "kp_ids": ["m4", "m5"],
            "count_per_kp": 2,
            "title": "单元小测",
        })
        self.assertEqual(paper["title"], "单元小测")
        self.assertEqual(len(paper["items"]), 4)
        self.assertEqual({it["kp_id"] for it in paper["items"]}, {"m4", "m5"})
        again = service.get_paper(paper["id"])
        self.assertEqual(len(again["items"]), 4)


if __name__ == "__main__":
    unittest.main()