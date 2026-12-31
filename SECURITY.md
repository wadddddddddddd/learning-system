# 安全策略

## 支持范围

| 版本 | 是否接收安全修复 |
| --- | --- |
| 0.3.x | ✅ |
| < 0.3.0 | ❌ |

## 报告漏洞

请**不要**在公开 Issue 里报告安全问题，也不要附带真实学生信息、成绩或个人口令。

请通过 GitHub 仓库的 **Security → Report a vulnerability**（私密安全通告）提交，内容包括：

- 受影响的版本与运行方式（本机 / 局域网 / Docker / 反向代理）；
- 复现步骤或概念验证（请使用虚构数据）；
- 可能的影响与建议的修复方式（如有）。

维护者会在 3 个工作日内确认收到，并在确认后协调修复与披露时间。仓库地址：https://github.com/wadddddddddddd/learning-system 。

## 安全设计说明

- **默认只监听 `127.0.0.1`**，本机访问免登录。
- **绑定非本机地址（如 `--host 0.0.0.0`）必须设置访问口令**（`LEARNING_SYSTEM_PASSWORD` 或 `--password`，至少 8 位）；如果确实需要匿名开放，必须显式传 `--allow-anonymous`，风险自负。
- 登录会话保存在进程内存，Cookie 为 `HttpOnly; SameSite=Strict`，24 小时过期；重启服务后所有会话失效。反向代理 HTTPS 时请传 `X-Forwarded-Proto: https`，Cookie 会自动加 `Secure`。
- 所有 `POST` 请求校验 CSRF 双提交 Cookie（`ge_csrf` + `X-CSRF-Token`）和 `Origin`/`Referer` 与 `Host` 的一致性；请求体上限 4 MB。
- 统一响应安全头：`Content-Security-Policy`、`X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`Permissions-Policy`。
- 异常只向浏览器返回通用 500 文案，堆栈只打印在终端日志；静态文件服务会解析并校验路径不能逃出 `web/` 目录。
- **不要把带口令的服务直接暴露到公网**：公网部署请放在 Caddy / Nginx 等 HTTPS 反向代理之后，并限制来源 IP 或再加一层认证。
- 数据默认存本机 `data/growth.db`（Docker 模式为 `/data/growth.db`）。真实学生名单与成绩属于未成年人个人信息，请自行遵守当地法律法规，不要上传到公开仓库或第三方网盘。
- 已知限制：当前是**单教师单机工具**定位，没有多租户/多账号隔离；同一个访问口令能查看全部本地数据。多用户学生端在路线图中。
