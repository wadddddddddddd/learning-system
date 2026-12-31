import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import db, paths, seed, service  # noqa: E402


class SchemaAndBackupTest(unittest.TestCase):
    """v0.3：schema 迁移、空库启动、JSON 备份/恢复。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = paths.DB_PATH
        paths.DB_PATH = Path(self._tmp.name) / "test_v03.db"
        service.reload_packs()

    def tearDown(self):
        paths.DB_PATH = self._old_db
        self._tmp.cleanup()

    def test_new_db_migrates_to_latest_and_enables_wal(self):
        version = db.init_db()
        self.assertEqual(version, db.SCHEMA_VERSION)
        self.assertEqual(db.schema_version(), db.SCHEMA_VERSION)
        conn = db.connect()
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"profiles", "classes", "students", "attempts", "papers", "favorites"} <= tables)
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
        finally:
            conn.close()

    def test_old_db_without_favorites_is_migrated(self):
        # 模拟 v0.2 旧库：表齐全但 user_version = 0，且没有 favorites 表
        path = Path(self._tmp.name) / "old.db"
        conn = sqlite3.connect(str(path))
        conn.executescript(db.MIGRATIONS[0][1])
        conn.commit()
        conn.close()

        self.assertEqual(db.schema_version(path), 0)
        version = db.init_db(path)
        self.assertEqual(version, 2)
        conn = sqlite3.connect(str(path))
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertIn("favorites", tables)
        finally:
            conn.close()

    def test_future_schema_refuses_to_open(self):
        path = Path(self._tmp.name) / "future.db"
        db.init_db(path)
        conn = sqlite3.connect(str(path))
        conn.execute("PRAGMA user_version = 999")
        conn.commit()
        conn.close()
        with self.assertRaises(RuntimeError):
            db.init_db(path)

    def test_no_seed_empty_start(self):
        db.init_db()
        with db.open_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 0)
        meta = service.meta()  # 懒建本地 profile，不写演示班级
        self.assertEqual(meta["classes"], [])
        self.assertEqual(meta["profile"]["name"], "学习者")

    def test_export_import_roundtrip_replace_and_merge(self):
        seed.seed_if_empty()
        pack_id = "demo-english"
        q = next(q for q in service.get_packs()[pack_id]["questions"] if q["type"] == "single")
        service.reset_learner({"pack_id": pack_id, "confirm": "RESET"})
        service.submit_answer({"pack_id": pack_id, "question_id": q["id"], "answer": q["answer"]})
        service.toggle_favorite({"pack_id": pack_id, "question_id": q["id"], "on": True})
        exported = service.export_learner(pack_id)
        self.assertEqual(exported["format"], service.BACKUP_FORMAT)
        self.assertEqual(exported["version"], 1)
        self.assertEqual(len(exported["attempts"]), 1)
        self.assertEqual(len(exported["favorites"]), 1)

        service.reset_learner({"pack_id": pack_id, "confirm": "RESET"})
        self.assertEqual(service.learner_overview(pack_id)["attempt_total"], 0)

        res = service.import_learner(exported, mode="replace")
        self.assertEqual(res["added_attempts"], 1)
        self.assertEqual(res["added_favorites"], 1)
        ov = service.learner_overview(pack_id)
        self.assertEqual(ov["attempt_total"], 1)
        self.assertEqual(ov["favorites_count"], 1)
        self.assertEqual(ov["correct_total"], 1)

        # merge 追加一条作答且收藏不重复
        res2 = service.import_learner(exported, mode="merge")
        self.assertEqual(res2["added_attempts"], 1)
        self.assertEqual(res2["added_favorites"], 0)
        self.assertEqual(service.learner_overview(pack_id)["attempt_total"], 2)
        self.assertEqual(service.learner_overview(pack_id)["favorites_count"], 1)

    def test_import_skips_unknown_questions_and_rejects_bad_backup(self):
        seed.seed_if_empty()
        pack_id = "demo-english"
        service.reset_learner({"pack_id": pack_id, "confirm": "RESET"})
        backup = {
            "format": "growth-engine-backup",
            "version": 1,
            "pack_id": pack_id,
            "attempts": [
                {"question_id": "no-such-q", "correct": 1, "given": "0", "created_at": "2026-12-30T10:00:00+08:00"},
                {"question_id": "e1q1", "correct": 0, "given": "1", "created_at": "2026-12-30T10:00:00+08:00"},
            ],
            "favorites": [{"question_id": "no-such-q"}, {"question_id": "e1q1", "created_at": "2026-12-30T10:00:00+08:00"}],
        }
        res = service.import_learner(backup)
        self.assertEqual(res["added_attempts"], 1)
        self.assertEqual(res["skipped_attempts"], 1)
        self.assertEqual(res["added_favorites"], 1)
        self.assertEqual(res["skipped_favorites"], 1)

        with self.assertRaises(service.ServiceError):
            service.import_learner({"format": "other", "version": 1, "pack_id": pack_id})
        with self.assertRaises(service.ServiceError):
            service.import_learner(dict(backup, version=99))
        bad = dict(backup, attempts=[{"question_id": "e1q1", "correct": 2, "created_at": "2026-12-30T10:00:00+08:00"}])
        with self.assertRaises(service.ServiceError):
            service.import_learner(bad)
        bad = dict(backup, attempts=[{"question_id": "e1q1", "correct": 1, "created_at": "not-a-date"}])
        with self.assertRaises(service.ServiceError):
            service.import_learner(bad)


if __name__ == "__main__":
    unittest.main()
