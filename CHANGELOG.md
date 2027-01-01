# Changelog

本项目的所有重要改动都会记录在这里。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [0.5.0] - 2027-01-01

新增「成长 RPG · 班级角色图鉴」页，把教学四库、千人千卷数据与最新阶段卷战报接成角色化视图；同时修复自动题池误选统计报告的问题。

### Added

- **成长 RPG 引擎**（`engine/rpg.py`）：仅用标准库读取知识点主表/知识卡/规则明细/术语词源、总题库、千人千卷七类 JSON（名单、属性维度、题级 kp 明细、小贴士、阶段与难度权重、板块配额、kp 短名表）与自动题池、班级最新 `_月考卷_*` 战报；组装班级总览、等级分布、职业分布、学生角色、知识点技能树、副本解锁链与班级成长记录。
- **成长 RPG 页**（`/rpg.html`、`web/rpg.js`、`web/rpg.css`）：独立静态页，适配严格 CSP，顶栏可返回学习系统与教学中心。
- **状态接口**：`GET /api/rpg/state`（60 秒内存缓存，`?refresh=1` 强制刷新）；与其它接口共用访问口令、安全头与鉴权。
- **入口**：学习系统顶栏新增「成长RPG」，教学中心页顶栏新增「成长RPG →」。
- **测试**：新增 `tests/test_rpg.py` 7 项，全部测试由 48 项增至 55 项。

### Fixed

- **题池误选**：教学中心与成长 RPG 选择自动题池时跳过文件名含「报告」的文件，并校验 JSON 内确有含 `qid` / `stem` 的题目列表；避免统计报告被当成题池导致题量为 0。
- 成长 RPG 引擎支持显式指定资料根目录，不再串读全局环境变量指向的其他资料。

## [0.4.0] - 2027-01-01

新增「教学中心」页与教学四库桥接层，让开源版真正服务「因材施教 · 千人千卷」的一线实践。

### Added

- **教学四库桥接**（`engine/teaching.py`）：只读接入本地 `英语教学总题库`、`资料库`、`英语教学知识库`、`英语教学档案` 四个目录；零第三方依赖解析 xlsx / json，统计题量、知识点、规则与班级信息；支持逐级目录浏览与原文件打开（路径穿越防护）。
- **教学中心页**（`/teaching.html`）：顶栏新增「教学中心」入口；含教学四库、成绩系统、错题单、千人千卷出卷四个模块。
- **成绩系统**：读取班级 `三场考试对比_月考_期中_诊断卷.xlsx` 合并入引擎统计，展示月考 / 期中 / 诊断卷均分、最高、最低、逐人成绩与班次变化、三档得分率、班级薄弱知识点排行。
- **错题单**：按学生薄弱考点从自动题池抽 8 题生成可打印 A4 回炉单，附原有诊断单 PDF 链接。
- **千人千卷出卷**：按学生薄弱考点一人一卷（默认 20 题）、逐人重排选项顺序、附逐人答案键；页面列出已审核的期末综合卷归档（教师卷 / 学生卷 / 答案键 / 印前审核记录）。
- **配置方式**：`data/teaching.json`（已 gitignore）或 `LEARNING_SYSTEM_TEACHING_ROOT`；真实学生姓名和成绩只在本地读取，不写入仓库。
- **测试**：新增 `tests/test_teaching.py` 7 项，全部测试增至 48 项。

## [0.3.1] - 2026-12-31

项目正式定名为「学习系统 / Learning System」，GitHub 仓库改为 `learning-system`。

### Changed

- 界面、README、部署文档与命令行输出统一改为「学习系统 / Learning System」。
- Python 包名改为 `learning-system`，新增 `learning-system` 命令与环境变量 `LEARNING_SYSTEM_*`。
- 用户数据目录改为 `LearningSystem`（源码目录直接运行时仍使用项目内 `data/`）。

### Compatibility

- 保留 `growth-engine` 命令别名，以及 `GROWTH_ENGINE_*` 环境变量旧名，v0.3.0 的部署脚本无需修改即可启动。
- JSON 备份的 `format` 字段仍为 `growth-engine-backup`，旧备份可直接导入。
- 数据格式、学科包和界面功能与 v0.3.0 完全兼容。

## [0.3.0] - 2026-12-31

首个「可开源部署」版本：功能与 v0.2 保持兼容，重点补齐安全、数据层、打包与仓库工程化。

### Added

- **访问口令门禁**：绑定非本机地址时强制要求访问口令（`--password` 或 `GROWTH_ENGINE_PASSWORD`，至少 8 位）；登录使用 HttpOnly + SameSite=Strict 会话 Cookie，24 小时有效；连续失败 10 次限流 5 分钟；支持退出登录。
- **远程安全**：所有 POST 校验 CSRF 双提交 Cookie + `X-CSRF-Token`，并校验 `Origin`/`Referer` 与 `Host` 一致；请求体大小上限 4 MB（413）；拒绝分块请求体；统一安全响应头（CSP、X-Frame-Options、nosniff、Referrer-Policy、Permissions-Policy）；静态目录防穿越；500 不泄露堆栈；隐藏 Python 版本。
- **健康检查** `GET /api/health`（公开、不含隐私数据），方便 Docker HEALTHCHECK 与反向代理探活。
- **数据层**：SQLite schema 版本与自动迁移（`PRAGMA user_version`，当前 schema v2）、WAL 模式、`busy_timeout=5000`、`synchronous=NORMAL`；旧数据库无损升级。
- **空库启动** `--no-seed`：不写演示班级和示例练习记录；`--data-dir` / `--db` 可指定数据位置。
- **JSON 备份恢复**：新增 `GET /api/learner/export` 与 `POST /api/learner/import`（replace / merge），前端「学习数据」弹窗新增「导入 JSON」，导出的备份可完整恢复作答记录、错题本与收藏。
- **登录界面**：启用访问口令时显示口令登录页，顶栏出现「退出」按钮。
- **打包与部署**：`pyproject.toml` + `pip install .` 提供 `growth-engine` 命令；`start.sh`（Linux/macOS）；Docker 镜像改为非 root 用户、数据卷 `/data`、内置 HEALTHCHECK；`.dockerignore`。
- **仓库工程化**：GitHub Actions（Python 3.10–3.13 单测矩阵 + Docker 构建/运行/健康检查冒烟）、Issue/PR 模板、`SECURITY.md`、`CONTRIBUTING.md`、`CODE_OF_CONDUCT.md`、英文 `README.en.md`、`docs/DEPLOYMENT.md`、`docs/FAQ.md`、CDP 浏览器冒烟脚本 `tests/e2e/cdp_smoke.mjs`。
- **测试**：新增 `tests/test_v03.py`（迁移、空库、导入导出）与 `tests/test_http.py`（路由、安全头、路径穿越、CSRF/Origin、请求体上限、鉴权流程），全部测试由 26 项增至 41 项。

### Changed

- 非本机地址匿名绑定改为必须显式加 `--allow-anonymous`（仅限完全可信的内网）。
- `server.py` 改用 `GrowthServer`（`daemon_threads`、线程安全会话表）。
- 前端样式版本更新到 `style.css?v=4`；`index.html` 无内联脚本，可直接配合严格 CSP。

## [0.2.0] - 2026-12-28

- 逐题模式 / 学测分离、单选 / 多选 / 判断三种题型、等级经验 Lv.0–Lv.9、专属讲义、背题模式、考点星图、错题本 + 收藏、学习统计、班级与名单管理、历史试卷。
- 万花筒色阶界面（中性 14 阶 + 8 色 × 10 阶 + 金属材质渐变），本地字体分包。

## [0.1.0] - 2026-12-28

- 首个可用版本：本地优先的学习与教学引擎，学科包加载与校验、掌握度规则（最近 5 次加权、衰减 0.8、21 天待复习）、练习 / 组卷 / 学情总览、SQLite 单文件存储。

[Unreleased]: https://github.com/wadddddddddddd/learning-system/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/wadddddddddddd/learning-system/releases/tag/v0.4.0
[0.3.1]: https://github.com/wadddddddddddd/learning-system/releases/tag/v0.3.1
[0.3.0]: https://github.com/wadddddddddddd/learning-system/releases/tag/v0.3.0
