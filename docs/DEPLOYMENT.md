# 部署指南

学习系统的定位是**单教师 / 单机本地工具**：数据是一个 SQLite 文件，默认只允许本机访问。下面按场景给出部署方式。

## 1. 本机运行（推荐）

需要 Python 3.10+，零第三方依赖。

```bash
python server.py
# 打开 http://127.0.0.1:8787
```

常用参数：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--host` | `127.0.0.1` | 监听地址；非本机地址必须配访问口令 |
| `--port` | `8787` | 端口 |
| `--password` | 空 | 访问口令（建议用环境变量 `LEARNING_SYSTEM_PASSWORD`，避免出现在命令历史里） |
| `--allow-anonymous` | 关 | 显式允许非本机地址免口令访问（仅限完全可信的内网） |
| `--no-seed` | 关 | 空库启动，不创建示例班级与示例练习记录 |
| `--data-dir` | 项目 `data/` 或系统用户数据目录 | 数据目录 |
| `--db` | `<data-dir>/growth.db` | 直接指定数据库文件 |

Windows 可双击 `启动.bat`；Linux / macOS 用 `./start.sh`。

## 2. 局域网 / 平板手机访问

```bash
# Linux / macOS
export LEARNING_SYSTEM_PASSWORD='换成你自己的至少8位口令'
python server.py --host 0.0.0.0 --port 8787

# Windows PowerShell
$env:LEARNING_SYSTEM_PASSWORD='换成你自己的至少8位口令'
python server.py --host 0.0.0.0 --port 8787
```

- 手机/平板与电脑连同一个 Wi-Fi，打开 `http://电脑的局域网IP:8787`，输入访问口令。
- 首次打开若系统防火墙弹窗，仅勾选「专用网络」。
- 不要在路由器上把 8787 端口映射到公网；公网访问请走下一节的 HTTPS 反向代理。
- 会话保存在内存里，重启服务后需要重新输入口令。

> 注意：本版本没有多用户账号隔离，口令只用于挡住陌生人；所有知道口令的人都能看到全部数据。

## 3. Docker

镜像默认以非 root 用户运行，数据卷为 `/data`，并内置 `HEALTHCHECK`（探活 `/api/health`）。

```bash
docker build -t learning-system .

docker run -d --name learning-system \
  --restart unless-stopped \
  -p 127.0.0.1:8787:8787 \
  -e LEARNING_SYSTEM_PASSWORD='换成你自己的至少8位口令' \
  -v learning-system-data:/data \
  learning-system
```

- 只映射到 `127.0.0.1` 时，通过本机浏览器或 SSH 隧道访问最安全；要让局域网访问把 `127.0.0.1:` 改成 `0.0.0.0:`，并确认口令足够强。
- 升级：`docker build -t learning-system .` 后重新创建容器，数据在命名卷 `learning-system-data` 里不会丢。
- 容器没设 `LEARNING_SYSTEM_PASSWORD` 会启动失败并在日志里提示，这是有意设计的安全闸门。
- 备份卷：`docker run --rm -v learning-system-data:/data -v "$PWD:/backup" alpine tar czf /backup/learning-system-data.tgz -C /data .`

## 4. HTTPS 反向代理（公网/校园网）

请把应用绑在 `127.0.0.1:8787`，由 Caddy / Nginx 处理 TLS，并保留 `Host` 与 `X-Forwarded-Proto` 头（CSRF 的 Origin 校验依赖 Host；`X-Forwarded-Proto: https` 会让登录 Cookie 自动加 `Secure`）。

### Caddy（自动 HTTPS）

```caddyfile
engine.example.com {
    reverse_proxy 127.0.0.1:8787
    header {
        Strict-Transport-Security "max-age=31536000"
    }
}
```

### Nginx

```nginx
server {
    listen 443 ssl http2;
    server_name engine.example.com;
    # ssl_certificate / ssl_certificate_key 按实际证书配置

    client_max_body_size 5m;

    location / {
        proxy_pass http://127.0.0.1:8787;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

部署前请确认：

1. `LEARNING_SYSTEM_PASSWORD` 足够强（建议 12 位以上随机串）；
2. 代理层保留 `Host` 头，否则所有 POST 会因 Origin 校验失败返回 403；
3. 若多人共用同一口令不合适，请不要公开部署——多用户版本尚未实现。

## 5. 作为系统服务运行（systemd 示例）

```ini
# /etc/systemd/system/learning-system.service
[Unit]
Description=Learning System
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/learning-system
Environment=LEARNING_SYSTEM_PASSWORD=换成强口令
Environment=LEARNING_SYSTEM_DATA=/var/lib/learning-system
ExecStart=/usr/bin/python3 /opt/learning-system/server.py --host 127.0.0.1 --port 8787
Restart=on-failure
User=growth

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now learning-system
```

## 6. 备份与恢复

### 方式 A：界面导出 / 导入 JSON（按学科包）

「学习数据 → 导出 JSON」会导出当前学科包的作答记录、错题本与收藏；「导入 JSON」可覆盖恢复。适合换电脑、重装或只恢复某一门学科。

### 方式 B：备份 SQLite 文件（整库，含班级、名单、试卷）

数据库启用 WAL 模式，**运行中直接复制 `growth.db` 可能漏掉 `growth.db-wal` 里的最新数据**，请用下面任一方式：

```bash
# 方式 1：停服务后复制 data/ 整个目录
systemctl stop learning-system
cp -a data data.backup-$(date +%F)
systemctl start learning-system

# 方式 2：在线热备份（需要 sqlite3 命令行）
sqlite3 data/growth.db ".backup 'growth-backup.db'"
```

恢复：停服务 → 用备份文件替换 `data/growth.db`（同时删掉旧的 `growth.db-wal` / `growth.db-shm`）→ 启动。服务启动时会自动把旧 schema 迁移到当前版本。

## 7. 常见部署问题

- **启动报「绑定到非本机地址必须设置访问口令」**：按提示设置 `LEARNING_SYSTEM_PASSWORD`，或加 `--password`；仅完全可信内网才考虑 `--allow-anonymous`。
- **页面打开但点按钮提示 CSRF 校验失败**：反向代理没有转发 `Host` 头，或者浏览器缓存了旧页面。先强制刷新；再检查代理配置里的 `proxy_set_header Host $host`。
- **登录后马上又回登录页**：确认是 HTTP 访问但代理传了 `X-Forwarded-Proto: https`（导致 Secure Cookie 发不出去），或者浏览器禁用了 Cookie。
- **Docker 容器一直重启**：`docker logs learning-system` 看是否是没设口令或数据卷权限问题。
- **端口被占用**：`python server.py --port 9000`，或找到占用 8787 的进程结束它。
