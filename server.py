#!/usr/bin/env python3
"""学习系统 Learning System —— 本地优先的学习与教学引擎（零第三方依赖）。

启动：
    python server.py                      # http://127.0.0.1:8787（本机免登录）
    python server.py --port 9000
    python server.py --no-seed            # 空库启动，不写演示数据
    LEARNING_SYSTEM_PASSWORD=你的口令 python server.py --host 0.0.0.0   # 局域网访问（必须设口令）
"""

from __future__ import annotations

import argparse
import hmac
import ipaddress
import json
import mimetypes
import os
import secrets
import sys
import threading
import time
import traceback
from hmac import compare_digest
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from engine import __version__, db, paths, rpg, seed, service, teaching  # noqa: E402

MAX_BODY = int(paths.env("MAX_BODY", "4000000"))
SESSION_TTL = 24 * 3600
SESSION_COOKIE = "ge_session"
CSRF_COOKIE = "ge_csrf"
MIN_PASSWORD_LEN = 8

PUBLIC_API_GET = {"/api/health", "/api/auth/status"}
PUBLIC_API_POST = {"/api/auth/login", "/api/auth/logout"}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
}


class BodyTooLarge(service.ServiceError):
    pass


def is_loopback_host(host: str) -> bool:
    if host in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class GrowthServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, handler, *, password: str = "", allow_anonymous: bool = False):
        super().__init__(addr, handler)
        self.password = password
        self.auth_enabled = bool(password)
        self.allow_anonymous = allow_anonymous
        self.sessions: dict[str, float] = {}
        self.login_failures: dict[str, list[float]] = {}
        self.lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = "LearningSystem"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # ---------- 基础工具 ---------- #
    def log_message(self, fmt, *args):  # 安静一点，只打错误
        pass

    def send_error(self, code, message=None, explain=None):
        text = message or self.responses.get(code, ("Error",))[0]
        try:
            self._send(code, json.dumps({"error": text}, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")
        except Exception:
            pass

    def _cookies(self) -> SimpleCookie:
        jar = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except Exception:
            pass
        return jar

    def _cookie_value(self, name: str) -> str:
        morsel = self._cookies().get(name)
        return morsel.value if morsel else ""

    def _is_https(self) -> bool:
        return (self.headers.get("X-Forwarded-Proto") or "").lower() == "https"

    def _send(self, status: int, body: bytes, content_type: str, extra_headers: list[str] | None = None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.close_connection = True
        for key, value in SECURITY_HEADERS.items():
            self.send_header(key, value)
        if not self._cookie_value(CSRF_COOKIE):
            token = secrets.token_urlsafe(24)
            cookie = f"{CSRF_COOKIE}={token}; Path=/; SameSite=Strict; Max-Age=31536000"
            if self._is_https():
                cookie += "; Secure"
            self.send_header("Set-Cookie", cookie)
        for line in extra_headers or []:
            self.send_header("Set-Cookie", line)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, data, status: int = 200, extra_headers: list[str] | None = None):
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", extra_headers=extra_headers)

    def _error(self, status: int, message: str):
        self._json({"error": message}, status)

    def _query(self) -> dict[str, str]:
        qs = parse_qs(urlparse(self.path).query)
        return {k: v[-1] for k, v in qs.items() if v}

    def _body(self) -> dict:
        if (self.headers.get("Transfer-Encoding") or "").lower() == "chunked":
            raise service.ServiceError("不支持分块请求体，请发送 Content-Length")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise service.ServiceError("Content-Length 不合法")
        if length < 0:
            raise service.ServiceError("Content-Length 不合法")
        if length == 0:
            return {}
        if length > MAX_BODY:
            raise BodyTooLarge(f"请求体过大（上限 {MAX_BODY} 字节）")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise service.ServiceError("请求体不完整")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise service.ServiceError("请求体不是合法的 JSON")
        if not isinstance(data, dict):
            raise service.ServiceError("请求体必须是 JSON 对象")
        return data

    def _int(self, value, name: str) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            raise service.ServiceError(f"参数 {name} 必须是整数")

    # ---------- 鉴权 / CSRF ---------- #
    def _session_token(self) -> str:
        return self._cookie_value(SESSION_COOKIE)

    def _authenticated(self) -> bool:
        if not self.server.auth_enabled:
            return True
        token = self._session_token()
        if not token:
            return False
        with self.server.lock:
            exp = self.server.sessions.get(token)
            if exp is None:
                return False
            if exp < time.time():
                self.server.sessions.pop(token, None)
                return False
        return True

    def _origin_ok(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        source = self.headers.get("Origin") or self.headers.get("Referer")
        if not source:
            return True  # 非浏览器客户端（curl / 测试）；浏览器跨站 POST 一定会带 Origin
        try:
            parsed = urlparse(source)
        except ValueError:
            return False
        return parsed.scheme in ("http", "https") and parsed.netloc.lower() == host

    def _csrf_ok(self) -> bool:
        if not self._origin_ok():
            return False
        cookie = self._cookie_value(CSRF_COOKIE)
        header = self.headers.get("X-CSRF-Token") or ""
        return bool(cookie and header and compare_digest(cookie, header))

    def _require_auth(self) -> bool:
        if self._authenticated():
            return True
        self._json({"error": "需要登录后继续", "auth_required": True}, 401)
        return False

    def _session_cookie(self, token: str, max_age: int) -> str:
        cookie = f"{SESSION_COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}"
        if self._is_https():
            cookie += "; Secure"
        return cookie

    def _client_ip(self) -> str:
        return self.client_address[0] if self.client_address else "unknown"

    def _login_rate_limited(self) -> bool:
        now = time.time()
        ip = self._client_ip()
        with self.server.lock:
            stamps = [t for t in self.server.login_failures.get(ip, []) if now - t < 300]
            self.server.login_failures[ip] = stamps
            return len(stamps) >= 10

    def _record_login_failure(self) -> None:
        ip = self._client_ip()
        with self.server.lock:
            self.server.login_failures.setdefault(ip, []).append(time.time())

    def _handle_login(self, body: dict):
        if not self.server.auth_enabled:
            return self._error(400, "当前是本机免登录模式，未启用访问口令")
        if self._login_rate_limited():
            return self._error(429, "登录尝试次数过多，请 5 分钟后再试")
        password = body.get("password")
        if not isinstance(password, str) or not compare_digest(password.encode("utf-8"), self.server.password.encode("utf-8")):
            self._record_login_failure()
            return self._error(401, "访问口令不正确")
        token = secrets.token_urlsafe(32)
        with self.server.lock:
            self.server.sessions[token] = time.time() + SESSION_TTL
            self.server.login_failures.pop(self._client_ip(), None)
        return self._json({"ok": True, "auth_enabled": True},
                          extra_headers=[self._session_cookie(token, SESSION_TTL)])

    def _handle_logout(self):
        token = self._session_token()
        if token:
            with self.server.lock:
                self.server.sessions.pop(token, None)
        return self._json({"ok": True}, extra_headers=[self._session_cookie("", 0)])

    # ---------- 静态文件 ---------- #
    def _serve_static(self, path: str):
        root = Path(paths.WEB_DIR).resolve()
        raw_rel = unquote(path).lstrip("/")
        if "\x00" in raw_rel or "\\" in raw_rel:
            return self._error(400, "bad path")
        rel = raw_rel or "index.html"
        target = (root / rel).resolve()
        if not target.is_relative_to(root):
            return self._error(403, "forbidden")
        if target.is_dir():
            target = (target / "index.html").resolve()
            if not target.is_relative_to(root):
                return self._error(403, "forbidden")
        if not target.is_file():
            # 前端是 hash 路由，未知路径回退到首页；带后缀的缺失资源返回 404
            if "." not in rel.rsplit("/", 1)[-1]:
                target = root / "index.html"
            else:
                return self._error(404, "not found")
        suffix = target.suffix.lower()
        if suffix in (".woff2", ".woff", ".ttf", ".otf"):
            ctype = {".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf"}[suffix]
        else:
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)

    def _serve_teaching_file(self, lib_id: str, rel_path: str):
        target = teaching.resolve_file(lib_id, rel_path)
        size = target.stat().st_size
        if size > 80 * 1024 * 1024:
            return self._error(413, "文件超过 80MB，请直接在本地打开")
        suffix = target.suffix.lower()
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if suffix in (".md", ".txt", ".json", ".csv"):
            ctype = "text/plain; charset=utf-8"
        elif suffix == ".pdf":
            ctype = "application/pdf"
        inline = suffix in (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".txt", ".md")
        disp = "inline" if inline else "attachment"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.send_header("Content-Disposition", f"{disp}; filename*=UTF-8''{quote(target.name)}")
        for key, value in SECURITY_HEADERS.items():
            self.send_header(key, value)
        self.end_headers()
        self.close_connection = True
        if self.command != "HEAD":
            with open(target, "rb") as fh:
                while True:
                    chunk = fh.read(64 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

    # ---------- GET ---------- #
    def do_GET(self):
        route = urlparse(self.path).path
        q = self._query()
        try:
            if not route.startswith("/api/"):
                return self._serve_static(route)
            if route == "/api/health":
                return self._json(service.health())
            if route == "/api/auth/status":
                return self._json({
                    "auth_enabled": bool(self.server.auth_enabled),
                    "authenticated": self._authenticated(),
                })
            if route not in PUBLIC_API_GET and not self._require_auth():
                return
            if route == "/api/meta":
                return self._json(service.meta())
            if route == "/api/learner/overview":
                return self._json(service.learner_overview(q.get("pack_id")))
            if route == "/api/learner/practice":
                return self._json(service.learner_practice(
                    q.get("pack_id"), kp_id=q.get("kp_id") or None,
                    mode=q.get("mode") or "smart",
                    count=self._int(q.get("count") or 10, "count"),
                ))
            if route == "/api/learner/recite":
                return self._json(service.learner_recite(
                    q.get("pack_id"), kp_id=q.get("kp_id") or None,
                    count=self._int(q.get("count") or 0, "count"),
                ))
            if route == "/api/learner/wrongbook":
                return self._json(service.learner_wrongbook(q.get("pack_id")))
            if route == "/api/learner/favorites":
                return self._json(service.learner_favorites(q.get("pack_id")))
            if route == "/api/learner/lecture":
                return self._json(service.learner_lecture(q.get("pack_id"), q.get("kp_id") or ""))
            if route == "/api/learner/export":
                return self._json(service.export_learner(q.get("pack_id")))
            if route == "/api/teacher/overview":
                return self._json(service.teacher_overview(self._int(q.get("class_id"), "class_id")))
            if route == "/api/teacher/kp":
                return self._json(service.teacher_kp_detail(
                    self._int(q.get("class_id"), "class_id"), q.get("kp_id") or ""))
            if route == "/api/teacher/student":
                return self._json(service.teacher_student_detail(self._int(q.get("student_id"), "student_id")))
            if route == "/api/teacher/papers":
                cid = q.get("class_id")
                return self._json(service.list_papers(self._int(cid, "class_id") if cid else None))
            if route == "/api/paper":
                return self._json(service.get_paper(self._int(q.get("id"), "id")))
            # ---------- 教学中心：教学四库 / 成绩 / 错题单 / 千人千卷 ---------- #
            if route == "/api/teaching/overview":
                return self._json(teaching.overview())
            if route == "/api/teaching/status":
                return self._json(teaching.data_status())
            if route == "/api/teaching/library":
                return self._json(teaching.list_library(
                    q.get("library") or q.get("id") or "", q.get("path") or ""))
            if route == "/api/teaching/file":
                return self._serve_teaching_file(q.get("library") or "", q.get("path") or "")
            if route == "/api/teaching/scores":
                return self._json(teaching.scores())
            if route == "/api/teaching/wrong-sheet":
                return self._json(teaching.wrong_sheet(q.get("student_id") or ""))
            if route == "/api/teaching/papers":
                return self._json(teaching.paper_list())
            if route == "/api/teaching/paper":
                return self._json(teaching.make_paper(q.get("student_id") or ""))
            # ---------- 成长 RPG：班级角色状态 ---------- #
            if route == "/api/rpg/state":
                force = (q.get("refresh") or "") in ("1", "true", "yes")
                return self._json(rpg.get_state(force=force))
            return self._error(404, "接口不存在")
        except (service.ServiceError, teaching.TeachingError) as e:
            return self._error(400, str(e))
        except Exception:
            traceback.print_exc()
            return self._error(500, "服务器内部错误，请查看终端日志")

    # ---------- POST ---------- #
    def do_POST(self):
        route = urlparse(self.path).path
        try:
            if not route.startswith("/api/"):
                return self._error(404, "接口不存在")
            if not self._csrf_ok():
                return self._error(403, "CSRF 校验失败，请刷新页面后重试")
            if route == "/api/auth/login":
                return self._handle_login(self._body())
            if route == "/api/auth/logout":
                return self._handle_logout()
            if route not in PUBLIC_API_POST and not self._require_auth():
                return
            body = self._body()
            if route == "/api/learner/answer":
                return self._json(service.submit_answer(body))
            if route == "/api/learner/favorite":
                return self._json(service.toggle_favorite(body))
            if route == "/api/learner/reset":
                return self._json(service.reset_learner(body))
            if route == "/api/learner/import":
                backup = body.get("backup")
                if backup is None:
                    backup = body
                mode = body.get("mode") or "replace"
                return self._json(service.import_learner(backup, mode=mode))
            if route == "/api/teacher/class":
                return self._json(service.create_class(body))
            if route == "/api/teacher/students":
                return self._json(service.add_students(body))
            if route == "/api/teacher/paper":
                return self._json(service.create_paper(body))
            if route == "/api/packs/reload":
                service.reload_packs()
                return self._json({"ok": True, "packs": [p["id"] for p in service.get_packs().values()]})
            return self._error(404, "接口不存在")
        except BodyTooLarge as e:
            return self._error(413, str(e))
        except service.ServiceError as e:
            return self._error(400, str(e))
        except Exception:
            traceback.print_exc()
            return self._error(500, "服务器内部错误，请查看终端日志")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="学习系统 Learning System")
    parser.add_argument("--host", default=paths.env("HOST", "127.0.0.1"),
                        help="监听地址，默认只绑本机 127.0.0.1")
    parser.add_argument("--port", type=int, default=int(paths.env("PORT", "8787")),
                        help="端口，默认 8787")
    parser.add_argument("--password", default="",
                        help="访问口令（建议改用环境变量 LEARNING_SYSTEM_PASSWORD）；绑定非本机地址时必填")
    parser.add_argument("--allow-anonymous", action="store_true",
                        help="显式允许无口令绑定到非本机地址（仅限完全可信的内网）")
    parser.add_argument("--no-seed", action="store_true",
                        help="空库启动，不写演示班级和示例练习记录")
    parser.add_argument("--data-dir", default="", help="覆盖数据目录（默认 项目/data 或系统用户数据目录）")
    parser.add_argument("--db", default="", help="直接指定 SQLite 数据库文件路径")
    parser.add_argument("--version", action="version", version="Learning System " + __version__)
    args = parser.parse_args(argv)

    if args.data_dir:
        paths.DATA_DIR = Path(args.data_dir).resolve()
        paths.DB_PATH = paths.DATA_DIR / "growth.db"
    if args.db:
        paths.DB_PATH = Path(args.db).resolve()
        paths.DATA_DIR = paths.DB_PATH.parent

    password = (args.password or paths.env("PASSWORD") or "").strip()
    loopback = is_loopback_host(args.host)
    if not loopback:
        if not password and not args.allow_anonymous:
            print(
                "错误：绑定到非本机地址（--host %s）必须设置访问口令。\n"
                "  推荐：LEARNING_SYSTEM_PASSWORD=至少8位的口令 python server.py --host %s\n"
                "  或加 --password 参数；如果确认是可信内网且不需要口令，请显式加 --allow-anonymous。" % (args.host, args.host),
                file=sys.stderr,
            )
            return 2
        if password and len(password) < MIN_PASSWORD_LEN:
            print(f"错误：访问口令至少需要 {MIN_PASSWORD_LEN} 个字符。", file=sys.stderr)
            return 2

    db.init_db()
    created = False
    if not args.no_seed:
        created = seed.seed_if_empty()
    service.reload_packs()

    httpd = GrowthServer((args.host, args.port), Handler, password=password, allow_anonymous=args.allow_anonymous)
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print("=" * 60)
    print("  学习系统 Learning System v" + __version__)
    print(f"  地址: http://{display_host}:{args.port}")
    print(f"  数据: {paths.DB_PATH}（schema v{db.schema_version()}）")
    print(f"  学科包: {', '.join(service.get_packs().keys()) or '（空）'}")
    if created:
        print("  首次启动：已写入演示数据")
    elif args.no_seed:
        print("  --no-seed：未写入演示数据")
    if httpd.auth_enabled:
        print("  访问口令：已启用（首次打开需输入口令，会话 24 小时有效）")
    elif not loopback and args.allow_anonymous:
        print("  ⚠ 已显式允许匿名访问：仅限完全可信的局域网，切勿暴露到公网！")
    else:
        print("  仅监听本机，免登录。")
    print("  按 Ctrl+C 停止。")
    print("=" * 60, flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
