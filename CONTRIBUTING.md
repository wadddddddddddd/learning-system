# 贡献指南

感谢愿意改进学习系统！这个项目坚持**零第三方依赖、本地优先、单文件数据**，提交 PR 前请先读一下下面的约定。

## 开发环境

- Python 3.10+（CI 覆盖 3.10 / 3.11 / 3.12 / 3.13）
- 不需要 `pip install` 任何运行依赖

```bash
git clone https://github.com/wadddddddddddd/learning-system.git learning-system
cd learning-system
python server.py                # http://127.0.0.1:8787，本机免登录
python -m unittest discover -s tests -v
```

提交前请确认全量测试通过，并顺手跑一次浏览器冒烟（需要本机 Chrome 与 Node 22+）：

```bash
# 先启动一个测试实例（建议用临时数据目录，别动正式数据）
python server.py --port 8790 --data-dir /tmp/ge-demo
GE_URL=http://127.0.0.1:8790 node tests/e2e/cdp_smoke.mjs
```

## 目录速览

| 路径 | 作用 |
| --- | --- |
| `server.py` | HTTP 服务、鉴权/CSRF/安全头、路由 |
| `engine/` | 业务逻辑、SQLite、学科包、掌握度、等级经验 |
| `web/` | 原生 HTML/CSS/JS 前端（无构建步骤，注意 CSP 不允许内联脚本） |
| `packs/` | 示例学科包与建包模板 `_template/` |
| `tests/` | unittest 单测 + HTTP 路由测试 + `e2e/` CDP 冒烟 |
| `docs/` | 数据格式、掌握度规则、部署、FAQ |

## 代码约定

- 只用 Python 标准库；数据库改动必须新增一条迁移（`engine/db.py` 的 `MIGRATIONS`），不要修改已经发布的旧迁移，并提升 `SCHEMA_VERSION`。
- 备份 JSON 格式改动必须提升 `BACKUP_VERSION`，同时兼容旧版本或在导入时给出明确错误。
- 前端用 `esc()` 转义所有拼进 `innerHTML` 的动态文本；不写内联 `<script>` / `onclick`（会被 CSP 拦截）。
- 新增可点击控件时，请保证键盘可达（`<button>` 或带 `role`/`tabindex`）；界面改动请同时检查 1440px 与 390px 宽度。
- 错误信息面向用户用中文短句，不把堆栈返回给浏览器；细节打印到终端日志。

## 测试要求

- 修 bug：加一条能复现 bug 的测试。
- 新 API：在 `tests/test_http.py` 补路由层测试（含未登录 / CSRF 场景，如果路径受保护）。
- 新增/修改题目或学科包：确认 `packs.validate_pack` 能通过，示例包测试不依赖随机顺序。

## 提交信息与 PR

- 提交信息建议用 `type(scope): 摘要`，例如 `fix(server): reject cross-site POST without CSRF token`。
- 一个 PR 只做一件事；界面改动请附前后对比或移动端截图。
- 提交前检查 `git status`：**绝对不要提交 `data/`、`*.db`、真实学生名单/成绩、口令、日志**。
- 不要为了“更专业”引入框架或第三方库；如果确实需要，请先在 Issue 里讨论。

## 学科包贡献

欢迎把原创或你有权分发的学科包放到 `packs/` 或通过 Issue 分享。要求：

- 遵守 `docs/DATA_FORMAT.md`，ID 唯一，答案完整，解析准确；
- 不要上传受版权保护的题库原文或真实学生数据；
- 至少包含 1 个知识点与 1 道题，建议同时提供讲义字段（`mnemonic / points / pitfalls / lecture`）。

## 报告安全问题

请**不要**在公开 Issue 里贴漏洞细节或真实数据，按 [SECURITY.md](SECURITY.md) 私密报告。
