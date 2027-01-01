# 学习系统 Learning System

**一个本地优先的学习与教学系统：学习者和教学者共用一套知识库、一套掌握度规则。围绕「因材施教 · 千人千卷」的一线实践，把总题库、资料库、知识库、教学档案库接到同一套本地系统里，再往上长成绩系统、可打印错题单、一人一卷的个性化出卷和班级成长 RPG。**

同一份学科包，切到「学习」视角看到的是“我这个知识点掌握到哪了、下一步练什么”；切到「教学」视角看到的是“全班在这个知识点上的分布、谁薄弱、一键组卷”；切到「教学中心」页则把本地教学四库、三场考试成绩、错题回炉单和千人千卷组卷放在一个工作台里；切到「成长RPG」页则把同一批教学数据变成班级角色图鉴——等级、经验、技能树、职业与副本进度一目了然。本机使用免登录、无云端依赖、不需要联网、零第三方依赖，`python server.py` 就能跑。

> 当前版本 **v0.5.0**（2027-01-01）：新增**成长 RPG · 班级角色图鉴**（`/rpg.html`）：直接复用教学四库、千人千卷与最新阶段卷战报数据，展示学生等级 / 经验槽 / 五维职业 / 知识点技能树 / 副本解锁进度 / 班级掌握度总览，并修复了题池被统计报告文件误选的问题。v0.4 的**教学中心页**（`/teaching.html`：教学四库、成绩系统、可打印错题单、千人千卷自动组卷）与 v0.3.1 的访问口令门禁、CSRF / Origin 校验、安全响应头、SQLite 迁移、Docker、CI 全部保留。

---

## 快速开始

环境要求：Python 3.10+（只用标准库，**零第三方依赖**）。CI 覆盖 Python 3.10 / 3.11 / 3.12 / 3.13。

```bash
python server.py
# 打开 http://127.0.0.1:8787
```

- 首次启动会自动建库并写入**演示数据**（2 个示例学科包、2 个示例班级、24 名虚构学生、少量个人练习记录），打开就能看到完整界面。
- 想空库启动：`python server.py --no-seed --db /path/to/empty.db`。
- 想清空重来：停服务后删掉 `data/growth.db`（连同 `growth.db-wal`、`growth.db-shm`）再启动。
- 常用参数：

```bash
python server.py --port 9000             # 换端口
python server.py --data-dir /path/data   # 换数据目录
python server.py --db /path/growth.db    # 直接指定数据库文件
python server.py --no-seed               # 不写演示数据
python server.py --version
```

Windows 可直接双击 `启动.bat`；Linux / macOS 用 `./start.sh`。

### 局域网 / 手机平板访问（必须设置访问口令）

绑定到非本机地址（如 `--host 0.0.0.0`）时，服务**强制要求访问口令**，不再允许裸奔：

```bash
# Linux / macOS
export LEARNING_SYSTEM_PASSWORD='换成你自己的至少8位口令'
python server.py --host 0.0.0.0 --port 8787

# Windows PowerShell
$env:LEARNING_SYSTEM_PASSWORD='换成你自己的至少8位口令'
python server.py --host 0.0.0.0 --port 8787
```

- 首次用浏览器打开会看到「需要访问口令」登录页；登录后 24 小时内免重复输入，顶栏有「退出」按钮。
- 口令只存在进程内存中，重启服务后所有会话失效；命令行 `--password` 也能用，但推荐环境变量，避免留在命令历史里。
- 会话 Cookie 为 `HttpOnly; SameSite=Strict`；所有 `POST` 都校验 CSRF 双提交令牌与 `Origin`/`Referer` 同源。
- 如果确认是完全可信的内网且确实不想设口令，必须显式加 `--allow-anonymous`（会打印警告），**切勿直接暴露到公网**。
- 公网/校园网访问请按 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) 配 HTTPS 反向代理（Caddy / Nginx 示例）。

### 安装成命令

```bash
pip install .
learning-system          # 等价于 python server.py，数据默认放用户数据目录
```

### Docker

镜像以非 root 用户运行，数据卷 `/data`，内置 `HEALTHCHECK` 探活 `/api/health`：

```bash
docker build -t learning-system .
docker run -d --name learning-system \
  -p 127.0.0.1:8787:8787 \
  -e LEARNING_SYSTEM_PASSWORD='换成你自己的至少8位口令' \
  -v learning-system-data:/data \
  learning-system
```

不加 `-e LEARNING_SYSTEM_PASSWORD=...` 容器会启动失败并给出提示——这是有意设置的安全闸门。完整部署、备份恢复与 systemd 示例见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

---

## 教学四库与教学中心（v0.4 起）

教学中心页入口：启动服务后打开 **`http://127.0.0.1:8787/teaching.html`**，或点顶栏「教学中心」。成长 RPG 页入口：**`http://127.0.0.1:8787/rpg.html`**，或点顶栏「成长RPG」。两页共用同一份 `data/teaching.json` 与 `LEARNING_SYSTEM_TEACHING_ROOT` 配置。

### 四个库怎么接

在项目 `data/teaching.json`（已在 `.gitignore`，不会提交）里写明教学资料根目录，目录下放这四个文件夹：

```json
{
  "root": "D:/我的教学资料",
  "class_dir": "D:/我的教学资料/英语教学档案/00_班级资料/五年级/五年级涡河西路1班"
}
```

- `class_dir` 可省略：程序会自动在 `英语教学档案/00_班级资料` 下寻找带 `03_成绩分析` 的班级目录，并优先匹配学生成长系统里的班级名。
- 也可以用环境变量 `LEARNING_SYSTEM_TEACHING_ROOT` 覆盖 `root`。改完重启服务生效。

| 库 | 对应目录 | 页面能看到什么 |
| --- | --- | --- |
| **总题库** | `英语教学总题库/` | 总题库 Excel 题量 / 覆盖知识点、自动组卷题池（`_千人千卷数据/题池_*.json`）、全部 Excel 与文档只读浏览 |
| **资料库** | `资料库/` | 教材包、试卷合集、课程标准等资料分区；目录逐级浏览，原文件可点开 |
| **知识库** | `英语教学知识库/` | 知识点数、规则条数、例句数；按知识点列出规则规模 |
| **教学档案库** | `英语教学档案/` | 班级资料、成绩分析、学生档案、跨班资产；`_期末综合卷_*` 已审核归档卷直接可打开 |

### 往上长的三个教学模块

- **成绩系统**：读取班级 `03_成绩分析/三场考试对比_月考_期中_诊断卷.xlsx`，合并学生成长系统 `summary.json` 的入引擎统计，展示月考 / 期中 / 诊断卷逐人成绩、班次变化、三档得分率、班级薄弱知识点 Top 12。点学生姓名直接打开他的错题单。
- **错题单**：按学生最近三次入引擎的薄弱考点，从本地自动题池抽题（8 题）生成 A4 可打印回炉单；附该生档案里的诊断单 PDF 原件链接。
- **千人千卷出卷**：按每人薄弱考点从题池抽题（默认 20 题）、逐人重排选项顺序，同一学生同一份卷可复现；附逐人答案键与薄弱依据。页面上方同时列出档案库里已审核的 `_期末综合卷_*`（教师卷、学生卷、逐人答案键、印前审核记录）原文件。

### 成长 RPG · 班级角色图鉴（v0.5 新增）\n\n成长 RPG 页入口：**`http://127.0.0.1:8787/rpg.html`**，或点顶栏「成长RPG」。数据源与教学中心相同，额外读取 `_千人千卷数据` 中的名单、个人属性维度、题级知识点明细、小贴士、阶段与难度权重、板块配额、kp 短名表与自动题池，以及班级最新 `_月考卷_*` 下的 `组卷结果_*.json` 战报。\n\n- **班级图鉴**：班级总览、等级分布、职业分布、五维平均、最薄弱考点排行与知识点覆盖率；\n- **学生角色卡**：等级 / 经验槽 / 五维职业 / 当前副本 / 解锁链 / 已掌握·待巩固·待攻克·未测状态；\n- **技能树与考点详情**：全部知识点的掌握率、题库题量、自动题池原题、知识卡、规则明细与术语词源；\n- **班级成长记录**：自动扫描回炉卷、诊断、阶段成长卷等事件目录；\n- **接口**：`GET /api/rpg/state`（60 秒缓存，`?refresh=1` 强制刷新）；页面与接口都走同一套访问口令、安全头与 CSP。\n\n> 成长 RPG 不依赖任何第三方库，xlsx 读取复用教学中心的标准库解析器；题池文件按结构校验并自动排除 `*_报告.json`，避免把统计报告当成题目。\n\n> 公开仓库只带代码与脱敏测试数据；真实学生姓名、成绩只在本地通过 `data/teaching.json` 只读接入，不写回仓库，也不会上传。

---

## 安全与数据层（v0.3 新增）

| 能力 | 说明 |
| --- | --- |
| **默认只绑本机** | `127.0.0.1:8787`，默认免登录 |
| **访问口令门禁** | 非本机绑定必须设 `LEARNING_SYSTEM_PASSWORD`（≥8 位）；登录失败 10 次限流 5 分钟；会话 24h 过期 |
| **CSRF / Origin** | 所有 POST 校验 `ge_csrf` Cookie + `X-CSRF-Token` 一致，且 `Origin`/`Referer` 与 `Host` 一致 |
| **请求安全** | 请求体上限 4 MB（413）、拒绝分块请求体、静态路径穿越防护、统一安全头（CSP / X-Frame-Options / nosniff / Referrer-Policy / Permissions-Policy）、500 不泄堆栈 |
| **健康检查** | `GET /api/health` 公开、不含隐私数据，返回版本与 schema 版本 |
| **Schema 迁移** | SQLite `PRAGMA user_version` 记录版本（当前 v2），启动自动把旧库无损迁移；WAL + `busy_timeout=5000` + `synchronous=NORMAL` |
| **JSON 备份恢复** | 导出当前学科包作答与收藏；导入校验格式/版本/题号/时间，事务内覆盖或合并；前端「学习数据」弹窗可一键导入 |
| **空库启动** | `--no-seed`，不写演示班级和示例记录 |

> 定位说明：v0.3 是**单教师单机工具**，没有多账号/多租户隔离；知道访问口令的人能看到本机全部数据。真正的学生账号与学生端练习在路线图中。

---

## 功能一览

| 模块 | 说明 |
| --- | --- |
| **逐题模式 · 学测分离** | 答题时只反馈对错、经验与知识点状态；做完一组（或点「结束本组看解析」）才统一展开正确答案、解析和未作答题目 |
| **三种题型** | 单选 `single`、多选 `multi`（选全才对）、判断 `judge`（自动补「正确/错误」选项）；带 `tier` 难度档，优先抽基础题 |
| **等级与经验** | 答对 +10、答错 +1，只涨不退；Lv.0–Lv.9 十档称号，首页等级横幅可点开完整阶梯 |
| **专属讲义** | 每个知识点可配口诀 / 要点 / 易错 / 补充讲解；考点薄弱时点亮「专属讲义」，附该考点错题回顾，可打印 / 存 PDF |
| **背题模式** | 驾考宝典式：直接看答案与解析，「记住了 / 没记住」队列循环，不写作答记录、不影响掌握度与经验 |
| **考点星图** | 按前置关系拓扑分层画 SVG 节点图，按掌握状态着色（红薄绿熟），点节点开考点抽屉 |
| **错题本 + 收藏** | 做错的题自动进错题本（可选错题重练），任何题卡右上角 ☆ 一键收藏，重练答对后自动出错题本但收藏保留 |
| **学习统计** | 近 14 天答题趋势柱图（绿对红错）、总正确率、活跃天数、掌握度分布条、最近错题 |
| **学习数据** | 导出 / 导入 JSON 备份、重新扫描学科包、重置本学科包学习进度（需输入 RESET 确认） |
| **班级与名单** | 新建班级（绑定学科包）、批量粘贴名单（支持「01 张三」学号格式）、同名自动去重 |\n| **成长 RPG · 班级角色图鉴** | 从教学四库 / 千人千卷 / 阶段卷战报自动生成班级角色图鉴：等级经验、五维职业、技能树、副本与解锁链、班级薄弱排行、数据源体检 |
| **历史试卷** | 组卷后保留历史列表，随时重新打开打印 / 存 PDF；学情表支持导出 CSV |
| **教学四库** | 总题库 / 资料库 / 知识库 / 教学档案库只读接入：统计卡、逐级目录浏览、原文件点开（PDF / XLSX / Markdown 等） |
| **成绩系统** | 月考、期中、诊断卷三场逐人对比：均分 / 最高 / 最低、班次变化、三档得分率、入引擎正确率、班级薄弱知识点排行 |
| **错题单** | 按薄弱考点从自动题池抽题生成 A4 可打印错题回炉单，附学生原有诊断单 PDF 原件链接 |
| **千人千卷出卷** | 按学生薄弱考点一人一卷、逐人重排选项顺序、附逐人答案键；已审核的期末综合卷归档直接打开 |

---

## 界面预览

界面采用「万花筒」风格：霞鹜文楷 GB 字体、深海蓝 / 青绿不对称主横幅、彩虹顶条与底线、目录式浅色 pastel 卡片配彩色方块编号与左侧色条。样式 token 完整分层，改主题只需调 `web/style.css` 顶部变量：

- `--n-0 … --n-950`：14 档暖墨中性阶（纸白 / 米 / 银灰 / 墨黑）；
- `--c-red/orange/amber/green/teal/blue/purple/magenta-50…900`：八色各 10 档明暗；
- `--metal-silver`、`--groove`、`--sheen` 等材质渐变：金属银块、内凹进度槽、顶部高光。

字体已本地分包打包在 `web/fonts/`（SIL OFL 1.1 开源协议，离线可用，浏览器只加载当前页面用到的字片）。以下截图来自 v0.2，v0.3 在核心布局上保持一致，只新增了登录页与「导入 JSON」入口：

| 学习视角（等级横幅 / 知识点 / 五个 tab） | 教学视角（薄弱排行 / 组卷 / 历史试卷 / 学情表） |
| --- | --- |
| ![学习视角](docs/screenshots/learner-v02.png) | ![教学视角](docs/screenshots/teacher-v02.png) |

| 逐题练习（答题时不露答案） | 组末复盘（统一展开解析） |
| --- | --- |
| ![逐题练习](docs/screenshots/feedback-v02.png) | ![组末复盘](docs/screenshots/result-v02.png) |

| 专属讲义（薄弱考点点亮，可打印） | 考点星图 |
| --- | --- |
| ![专属讲义](docs/screenshots/lecture.png) | ![考点星图](docs/screenshots/starmap.png) |

| 背题模式 | 学习统计 |
| --- | --- |
| ![背题模式](docs/screenshots/recite.png) | ![学习统计](docs/screenshots/stats.png) |

| 错题本 + 收藏 | 一键组卷 |
| --- | --- |
| ![错题本](docs/screenshots/wrongbook.png) | ![一键组卷](docs/screenshots/paper-v02.png) |

![移动端 390px](docs/screenshots/mobile-v02.png)

---

## 两个视角

| 视角 | 能看到什么 | 能做什么 |
| --- | --- | --- |
| **学习** | 等级与经验、已掌握 / 待巩固 / 待攻克 / 未开始、每个知识点的掌握度与最近作答、下一步建议、错题本、收藏、星图、统计 | 智能练习 / 按考点练习 / 错题重练（学测分离）、背题模式、看专属讲义（薄弱考点）、收藏题目、导出/导入数据、重置进度 |
| **教学** | 班级平均掌握度、最薄弱考点排行、学生学情表、最近组卷历史 | 点考点看全班明细与讲义速览、点学生看个人详情、勾选知识点一键组卷（可打印 / 存 PDF）、新建班级、导入名单、导出学情 CSV |
| **教学中心** | 教学四库统计与目录、三场考试成绩、错题单、千人千卷组卷与已审核归档卷 | 浏览总题库 / 资料库 / 知识库 / 教学档案库、看成绩、按学生生成错题单与一人一卷并打印 / 存 PDF |\n| **成长 RPG** | 班级角色图鉴：等级 / 经验槽、五维职业、知识点技能树、副本进度、班级掌握度总览、数据源连接状态 | 按角色浏览学生状态、按知识点查看题库与题池原题、查看班级成长记录与数据体检 |

视角切换只是顶栏的一个开关，不是账号类型——同一个人白天教书、晚上学习；教学中心页从顶栏「教学中心」进入，成长 RPG 页从顶栏「成长RPG」进入，专门服务于因材施教与千人千卷的一线实践。

---

## 目录结构

```text
学习系统/
├── server.py              # 入口：标准库 HTTP 服务 + 鉴权/CSRF/安全头 + JSON API + 静态文件
├── engine/
│   ├── paths.py           # 路径约定（环境变量可覆盖，安装后回退 share/learning-system 与用户数据目录）
│   ├── packs.py           # 学科包加载与校验（single / multi / judge）
│   ├── mastery.py         # 掌握度规则（纯函数，两个视角共用）
│   ├── growth.py          # 等级与经验规则（Lv.0–Lv.9）
│   ├── db.py              # SQLite 存储层：schema 版本迁移、WAL、busy_timeout
│   ├── seed.py            # 演示数据（仅首次启动写入，可用 --no-seed 跳过）
│   ├── service.py         # 业务逻辑：学习 / 背题 / 讲义 / 收藏 / 教学 / 组卷 / 备份恢复
│   ├── teaching.py        # 教学四库桥接：总题库 / 资料库 / 知识库 / 教学档案库 / 成绩 / 错题单 / 千人千卷\n│   └── rpg.py             # 成长 RPG 引擎：角色图鉴 / 技能树 / 副本 / 题池 / 战报（仅标准库）
├── web/                   # 前端（原生 HTML/CSS/JS，无构建步骤，兼容严格 CSP）
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   ├── teaching.html / teaching.js / teaching.css   # 教学中心页\n│   └── rpg.html / rpg.js / rpg.css                  # 成长 RPG 页
├── packs/                 # 学科包（通用系统不内置具体学科，示例包可整包替换）
│   ├── demo-math/
│   ├── demo-english/
│   └── _template/         # 自己建包的骨架（含多选 / 判断 / 讲义字段示例）
├── tests/                 # unittest：掌握度 / 服务层 / v0.2 / v0.3 / 教学中心 / 成长RPG / HTTP 路由；e2e/CDP 冒烟
├── docs/
│   ├── DATA_FORMAT.md     # 学科包格式说明
│   ├── MASTERY_RULES.md   # 掌握度 / 等级 / 学测分离规则
│   ├── DEPLOYMENT.md      # 本机 / 局域网 / Docker / HTTPS 反代 / systemd / 备份恢复
│   ├── FAQ.md             # 常见问题
│   └── screenshots/       # 界面截图
├── .github/               # GitHub Actions CI（3.10–3.13 + Docker 冒烟）、Issue / PR 模板
├── data/growth.db         # 本机数据（自动生成，已在 .gitignore 中）
├── pyproject.toml / setup.py
├── Dockerfile / .dockerignore
├── start.sh / 启动.bat
├── CHANGELOG.md / CONTRIBUTING.md / SECURITY.md / CODE_OF_CONDUCT.md / README.en.md
├── LICENSE
└── requirements.txt
```

---

## 添加自己的学科包

在 `packs/` 下新建文件夹（例如 `packs/my-subject/`），放两个文件：

- `pack.json`：包元信息 + 知识点列表（`id / title / summary / prerequisites`），可选讲义字段（`mnemonic / points / pitfalls / lecture`）
- `questions.json`：题目列表（`id / kp_id / type / tier / stem / options / answer / explanation`）

最小示例见 `packs/_template/`，完整字段和校验规则见 [docs/DATA_FORMAT.md](docs/DATA_FORMAT.md)。放好后刷新页面（或「学习数据 → 重新扫描学科包」，或 `POST /api/packs/reload`），工具栏的「学科包」下拉里就会出现它。

一个学科包就是一个学科域：法硕、考研政治、小学英语……各自一个包，不要硬塞进同一张知识点表。

## 掌握度是怎么算的

每个知识点只看**最近 5 次作答**、越近权重越高（衰减 0.8）：

- 加权正确率 ≥ 85% 且累计作答 ≥ 2 次 → **已掌握**
- ≥ 60% → **待巩固**
- < 60% → **待攻克**
- 已掌握但超过 21 天没再练 → **待复习**

等级经验、学测分离、背题/收藏/星图等规则见 [docs/MASTERY_RULES.md](docs/MASTERY_RULES.md)。改阈值只需要改 `engine/mastery.py` / `engine/growth.py` 顶部的几个常量。

---

## 测试

```bash
python -m unittest discover -s tests -v
```

当前共 **55 项**测试：

- 掌握度规则 7 项（`tests/test_mastery.py`）
- 基础服务 7 项（`tests/test_service.py`）
- v0.2 功能 12 项（`tests/test_v02.py`：多题型判分、等级经验、背题、讲义、错题本/收藏/重置、班级名单、历史试卷、包校验）
- v0.3 数据层 7 项（`tests/test_v03.py`：schema 迁移、旧库升级、未来版本拒绝、空库启动、JSON 导入导出、非法备份校验）
- HTTP 路由层 8 项（`tests/test_http.py`：健康检查与安全头、静态路径穿越、查询参数 400、CSRF/Origin、请求体 413、HTTP 导入导出、非本机绑定必须口令、登录/退出/会话）
- v0.4 教学中心 7 项（`tests/test_teaching.py`：四库统计、目录浏览与路径穿越拦截、成绩合并、错题单、千人千卷抽题与答案键、HTTP 路由、开启口令时的鉴权）\n- v0.5 成长 RPG 7 项（`tests/test_rpg.py`：四库与战报解析、角色等级/经验/技能树、题池统计报告过滤、缓存与强刷、空目录降级、页面与状态接口、鉴权）

浏览器端到端冒烟（需要 Node 22+ 与本机 Chrome，先起一个测试实例）：

```bash
python server.py --port 8790 --data-dir /tmp/ge-demo
GE_URL=http://127.0.0.1:8790 node tests/e2e/cdp_smoke.mjs
# 带口令模式：
GE_URL=http://127.0.0.1:8791 GE_PASSWORD='test-pass-1234' node tests/e2e/cdp_smoke.mjs
```

## 数据与隐私

- 所有数据都在本机 `data/growth.db`（SQLite 单文件），不会上传到任何地方。
- 演示数据里的班级、学生姓名、成绩全部是程序生成的虚构数据。
- 真实学生名单、成绩属于个人/未成年人信息，**不要提交进公开仓库**，也不要直接暴露到公网。
- `data/` 已在 `.gitignore` 中；备份有两种方式：
  1. 界面「学习数据 → 导出 JSON / 导入 JSON」（按学科包恢复作答与收藏）；
  2. 备份整库：停服务后复制 `data/` 目录，或 `sqlite3 data/growth.db ".backup 'backup.db'"`（WAL 模式下不要直接复制运行中的 `.db` 文件）。

## 后续计划（欢迎贡献）

当前版本聚焦**学习与教学核心闭环**。下面是接下来准备补齐的方向，欢迎一起参与：

- [ ] CSV / Excel 导入知识点与题目（配合 `docs/DATA_FORMAT.md` 字段）
- [ ] 学生账号与学生端练习（老师看全班、学生只看自己）
- [ ] 更多题型：填空、主观题
- [ ] PWA / 离线、无障碍与 i18n
- [ ] Release 自动化与公开镜像构建

## License

代码采用 [MIT](LICENSE)。`web/fonts/` 内嵌的霞鹜文楷 GB（LXGW WenKai GB）字体子集采用 [SIL Open Font License 1.1](web/fonts/OFL.txt) 协议，允许随项目自由分发。
