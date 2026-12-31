import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import mastery  # noqa: E402


def att(correct, days_ago=0):
    ts = (datetime.now().astimezone() - timedelta(days=days_ago)).isoformat(timespec="seconds")
    return {"correct": 1 if correct else 0, "created_at": ts}


class MasteryTest(unittest.TestCase):
    def test_empty_is_new(self):
        m = mastery.kp_mastery([])
        self.assertEqual(m["status"], "new")
        self.assertIsNone(m["score"])

    def test_one_correct_is_not_mastered(self):
        # 至少要 2 次作答才评「已掌握」
        m = mastery.kp_mastery([att(True)])
        self.assertEqual(m["status"], "consolidating")
        self.assertEqual(m["score"], 1.0)

    def test_two_correct_is_mastered(self):
        m = mastery.kp_mastery([att(True, 2), att(True, 1)])
        self.assertEqual(m["status"], "mastered")

    def test_recent_wrong_drags_score_down(self):
        # 时间顺序：对 对 错（最近一次错）→ 权重 1 + 0.8 命中 / 2.44 ≈ 0.59 → 待攻克
        m = mastery.kp_mastery([att(True, 3), att(True, 2), att(False, 1)])
        self.assertEqual(m["status"], "weak")
        self.assertLess(m["score"], 0.60)

    def test_middle_band_is_consolidating(self):
        # 对 错 对 → 最近三题权重 1, .8, .64：命中 1.64 / 2.44 ≈ 0.67
        m = mastery.kp_mastery([att(True, 3), att(False, 2), att(True, 1)])
        self.assertEqual(m["status"], "consolidating")

    def test_mastered_but_stale_is_due(self):
        now = datetime.now().astimezone()
        old = (now - timedelta(days=30)).isoformat(timespec="seconds")
        attempts = [{"correct": 1, "created_at": old}, {"correct": 1, "created_at": (now - timedelta(days=29)).isoformat(timespec="seconds")}]
        m = mastery.kp_mastery(attempts, now=now)
        self.assertEqual(m["status"], "due")
        self.assertTrue(m["stale"])

    def test_summarize_and_recommend(self):
        kps = [
            {"id": "k1", "title": "一", "prerequisites": []},
            {"id": "k2", "title": "二", "prerequisites": ["k1"]},
        ]
        mmap = {
            "k1": mastery.kp_mastery([att(True, 2), att(True, 1)]),
            "k2": mastery.kp_mastery([att(False, 1)]),
        }
        s = mastery.summarize(kps, mmap)
        self.assertEqual(s["mastered"], 1)
        self.assertEqual(s["weak"], 1)
        rec = mastery.recommend(kps, mmap)
        self.assertEqual(rec["kp_id"], "k2")


if __name__ == "__main__":
    unittest.main()