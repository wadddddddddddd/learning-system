import http.client
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
from engine import db, paths, seed, service  # noqa: E402


class _Client:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def cookie(self, name):
        for c in self.jar:
            if c.name == name:
                return c.value
        return ""

    def request(self, method, path, body=None, headers=None, csrf=True, origin=True):
        hdrs = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8") if not isinstance(body, bytes) else body
            hdrs.setdefault("Content-Type", "application/json")
        if csrf:
            hdrs.setdefault("X-CSRF-Token", self.cookie("ge_csrf"))
        if origin:
            hdrs.setdefault("Origin", self.base)
        req = urllib.request.Request(self.base + path, data=data, headers=hdrs, method=method)
        try:
            with self.opener.open(req, timeout=10) as res:
                raw = res.read()
                return res.status, dict(res.headers), raw
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def json(self, method, path, body=None, **kw):
        status, headers, raw = self.request(method, path, body=body, **kw)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            data = None
        return status, headers, data


class HttpTest(unittest.TestCase):
    """v0.3：HTTP 路由层（安全头 / CSRF / 鉴权 / 静态路径 / 导入导出）。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._old_db = paths.DB_PATH
        paths.DB_PATH = Path(cls._tmp.name) / "http.db"
        db.init_db()
        seed.seed_if_empty()
        service.reload_packs()
        cls.httpd = server.GrowthServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.client = _Client(cls.base)
        cls.client.request("GET", "/api/auth/status")  # 拿 CSRF cookie

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)
        paths.DB_PATH = cls._old_db
        cls._tmp.cleanup()

    def test_health_and_security_headers(self):
        status, headers, data = self.client.json("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["schema_version"], db.SCHEMA_VERSION)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertIn("default-src 'self'", headers.get("Content-Security-Policy", ""))
        self.assertNotIn("Python/", headers.get("Server", ""))

        status, headers, raw = self.client.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Learning System", raw)
        self.assertIn("text/html", headers.get("Content-Type", ""))

    def test_static_path_traversal_blocked(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        for bad in ("/%2e%2e/server.py", "/..%2fserver.py", "/%2e%2e%2fengine/db.py"):
            conn.request("GET", bad)
            res = conn.getresponse()
            res.read()
            self.assertIn(res.status, (400, 403, 404), bad)
        conn.close()

    def test_bad_query_int_returns_400_not_500(self):
        status, _, data = self.client.json("GET", "/api/learner/practice?count=abc")
        self.assertEqual(status, 400)
        self.assertIn("count", data["error"])

    def test_csrf_and_origin_checks(self):
        status, _, data = self.client.json("POST", "/api/packs/reload", {}, csrf=False)
        self.assertEqual(status, 403)
        status, _, data = self.client.json("POST", "/api/packs/reload", {}, origin=False, headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        status, _, data = self.client.json("POST", "/api/packs/reload", {})
        self.assertEqual(status, 200)

    def test_body_size_limit_returns_413(self):
        old = server.MAX_BODY
        server.MAX_BODY = 100
        try:
            payload = {"pad": "x" * 300}
            status, _, data = self.client.json("POST", "/api/packs/reload", payload)
            self.assertEqual(status, 413)
        finally:
            server.MAX_BODY = old

    def test_export_import_over_http(self):
        pack_id = "demo-math"
        st, _, backup = self.client.json("GET", f"/api/learner/export?pack_id={pack_id}")
        self.assertEqual(st, 200)
        self.assertEqual(backup["format"], "growth-engine-backup")
        q = next(q for q in service.get_packs()[pack_id]["questions"] if q["type"] == "single")
        st, _, _ = self.client.json("POST", "/api/learner/answer", {"pack_id": pack_id, "question_id": q["id"], "answer": q["answer"]})
        self.assertEqual(st, 200)
        before = len(self.client.json("GET", f"/api/learner/export?pack_id={pack_id}")[2]["attempts"])
        self.assertGreaterEqual(before, 1)

        st, _, res = self.client.json("POST", "/api/learner/import", {"backup": backup, "mode": "replace"})
        self.assertEqual(st, 200, res)
        after = len(self.client.json("GET", f"/api/learner/export?pack_id={pack_id}")[2]["attempts"])
        self.assertEqual(after, len(backup["attempts"]))

        st, _, res = self.client.json("POST", "/api/learner/import", {"backup": {"format": "x", "version": 1, "pack_id": pack_id}})
        self.assertEqual(st, 400)

    def test_cli_refuses_anonymous_public_bind_without_opt_in(self):
        self.assertEqual(server.main(["--host", "0.0.0.0", "--port", "1"]), 2)
        self.assertEqual(server.main(["--host", "0.0.0.0", "--password", "short"]), 2)


class AuthHttpTest(unittest.TestCase):
    """开启访问口令后的登录门禁。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._old_db = paths.DB_PATH
        paths.DB_PATH = Path(cls._tmp.name) / "auth.db"
        db.init_db()
        seed.seed_if_empty()
        service.reload_packs()
        cls.httpd = server.GrowthServer(("127.0.0.1", 0), server.Handler, password="test-pass-1234")
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)
        paths.DB_PATH = cls._old_db
        cls._tmp.cleanup()

    def test_auth_flow(self):
        c = _Client(self.base)
        st, _, data = c.json("GET", "/api/auth/status")
        self.assertEqual(st, 200)
        self.assertEqual(data, {"auth_enabled": True, "authenticated": False})
        # 未登录访问受保护数据 → 401
        st, _, data = c.json("GET", "/api/meta")
        self.assertEqual(st, 401)
        self.assertTrue(data.get("auth_required"))
        # 健康检查公开
        st, _, data = c.json("GET", "/api/health")
        self.assertEqual(st, 200)
        # 静态首页公开
        st, _, _ = c.request("GET", "/")
        self.assertEqual(st, 200)
        # 登录也要 CSRF
        st, _, _ = c.json("POST", "/api/auth/login", {"password": "test-pass-1234"}, csrf=False)
        self.assertEqual(st, 403)
        # 错口令
        st, _, data = c.json("POST", "/api/auth/login", {"password": "wrong-pass-1"})
        self.assertEqual(st, 401)
        # 对口令
        st, _, data = c.json("POST", "/api/auth/login", {"password": "test-pass-1234"})
        self.assertEqual(st, 200, data)
        self.assertTrue(c.cookie("ge_session"))
        st, _, data = c.json("GET", "/api/auth/status")
        self.assertTrue(data["authenticated"])
        st, _, data = c.json("GET", "/api/meta")
        self.assertEqual(st, 200)
        self.assertIn("packs", data)
        # 退出后回到 401
        st, _, _ = c.json("POST", "/api/auth/logout", {})
        self.assertEqual(st, 200)
        st, _, data = c.json("GET", "/api/meta")
        self.assertEqual(st, 401)

    def test_login_body_too_large_still_rejected(self):
        c = _Client(self.base)
        c.request("GET", "/api/auth/status")
        old = server.MAX_BODY
        server.MAX_BODY = 50
        try:
            st, _, _ = c.json("POST", "/api/auth/login", {"password": "x" * 100})
            self.assertEqual(st, 413)
        finally:
            server.MAX_BODY = old


if __name__ == "__main__":
    unittest.main()
