# 学科包格式（DATA_FORMAT）

一个学科包 = 一个文件夹，放在 `packs/` 下，包含两个 JSON 文件：

```text
packs/<pack_id>/
├── pack.json        # 包元信息 + 知识点（含讲义内容）
└── questions.json   # 题目（单选 / 多选 / 判断）
```

文件夹名以下划线开头（如 `_template`）会被忽略，不会当成学科包加载。

---

## pack.json

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | string | 是 | 学科包唯一 id，建议用小写英文和连字符，如 `my-math` |
| `name` | string | 是 | 显示名称 |
| `subject` | string | 否 | 学科名，用于示例班级命名 |
| `description` | string | 否 | 一句话简介 |
| `version` | string | 否 | 版本号，如 `1.1` |
| `kps` | array | 是 | 知识点列表，不能为空 |

### 知识点（kps[]）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | string | 是 | 包内唯一，如 `m1` |
| `title` | string | 是 | 知识点名称 |
| `summary` | string | 否 | 一句话说明 |
| `prerequisites` | string[] | 否 | 前置知识点的 id 列表，必须都在本包内；同时用来画考点星图 |
| `mnemonic` | string | 否 | 记忆口诀（专属讲义第一块，薄弱考点时点亮） |
| `points` | string[] | 否 | 要点列表（讲义「要点」） |
| `pitfalls` | string[] | 否 | 易错点列表（讲义「易错点」） |
| `lecture` | string | 否 | 补充讲解段落（讲义「补充讲解」，可选） |

> 讲义字段都可省略；全部填上时，薄弱考点的「专属讲义」内容最完整。讲义只在考点状态为「待攻克」时点亮，可打印 / 存为 PDF。

示例：

```json
{
  "id": "my-math",
  "name": "我的数学包",
  "subject": "数学",
  "description": "示例说明",
  "version": "1.1",
  "kps": [
    {
      "id": "m1",
      "title": "用字母表示数",
      "summary": "列代数式",
      "prerequisites": [],
      "mnemonic": "数在字母前，乘号可省略",
      "points": ["字母可以表示未知数", "数字与字母相乘时数字写前面"],
      "pitfalls": ["1a 要写成 a", "带分数要化假分数"]
    },
    {"id": "m2", "title": "整式的加减", "summary": "合并同类项", "prerequisites": ["m1"]}
  ]
}
```

---

## questions.json

题目数组，每道题：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | string | 是 | 包内唯一题目 id |
| `kp_id` | string | 是 | 所属知识点 id，必须在 `pack.json` 的 kps 里 |
| `type` | string | 否 | 题型：`single`（单选，默认）、`multi`（多选）、`judge`（判断） |
| `tier` | integer | 否 | 难度档，默认 `1`；智能出题优先抽低档（`tier` 小的） |
| `stem` | string | 是 | 题干 |
| `options` | string[] | 单选/多选必填 | 至少 2 个选项；`judge` 可省略，自动补 `["正确", "错误"]` |
| `answer` | integer 或 integer[] | 是 | `single`/`judge`：正确选项下标（A=0、B=1……）；`multi`：正确选项下标组成的非空、无重复数组，如 `[0, 2]`（加载时自动升序） |
| `explanation` | string | 否 | 解析，在组末复盘、错题本、收藏、讲义错题回顾、试卷答案里展示 |

示例（三种题型）：

```json
[
  {
    "id": "m1q1",
    "kp_id": "m1",
    "type": "single",
    "tier": 1,
    "stem": "一支笔 x 元，买 3 支要多少元？",
    "options": ["3 + x", "3x", "x ÷ 3", "3 - x"],
    "answer": 1,
    "explanation": "单价 × 数量，写作 3x。"
  },
  {
    "id": "m1q2",
    "kp_id": "m1",
    "type": "multi",
    "tier": 2,
    "stem": "下面哪些写法是规范的？",
    "options": ["3x", "x3", "a ÷ b", "1a"],
    "answer": [0, 2],
    "explanation": "数字写在字母前；除法写成分数或除号，不写 1a。"
  },
  {
    "id": "m2q1",
    "kp_id": "m2",
    "type": "judge",
    "stem": "合并同类项只把系数相加减，字母和指数不变。",
    "answer": 0,
    "explanation": "正确。"
  }
]
```

---

## 校验规则

启动时会对每个学科包做校验，不合法会直接报错（指出哪个包、哪道题）：

- `id`、`name`、`kps` 必填；`kps` 不能为空。
- 知识点 `id` 不能重复；`prerequisites` 必须指向本包内存在的知识点。
- 题目 `id` 不能重复；`kp_id` 必须存在；`stem` 不能为空；`type` 只能是 `single` / `multi` / `judge`。
- `options` 至少 2 个；`judge` 不写 `options` 时自动补 `["正确", "错误"]`。
- `single` / `judge` 的 `answer` 必须是 `0 ~ len(options)-1` 的整数。
- `multi` 的 `answer` 必须是非空、无重复、全部落在合法下标范围内的整数数组。
- `tier` 缺省按 `1` 处理。

改完包文件后，可以重启服务，或在前端「学习数据 → 重新扫描学科包」/ 调用：

```bash
curl -X POST http://127.0.0.1:8787/api/packs/reload
```

---

## 设计约定

- **一个学科域一个包**：不同学科（如法硕、英语教学）不要塞进同一张知识点表，各自建包。
- **知识点粒度**：按教材目录往细切（章 → 节 → 考点），太粗会导致掌握度没有区分度。
- **题目与知识点多对一**：一道题只挂一个 `kp_id`（最核心的那个考点），避免统计口径混乱。
- **前置关系**：`prerequisites` 不只是排序依据，也是考点星图里的箭头；前置关系不要成环（成环时星图会按起点处理）。
- **版权**：只放自己编写或有权分发的题目；第三方题库、真题不要随包公开。
---

## 学习数据备份 JSON（Learning System Backup v1）

`GET /api/learner/export?pack_id=...` 导出的备份格式（前端「学习数据 → 导出 JSON」同源），可被 `POST /api/learner/import`（前端「导入 JSON」）完整恢复：

```json
{
  "format": "growth-engine-backup",
  "version": 1,
  "exported_at": "2026-12-31T10:00:00+08:00",
  "pack_id": "demo-english",
  "pack_name": "示例英语",
  "profile_name": "学习者",
  "attempts": [
    {"question_id": "e1q1", "kp_id": "e1", "correct": 1, "given": "0", "created_at": "2026-12-30T10:00:00+08:00"}
  ],
  "favorites": [
    {"question_id": "e1q1", "created_at": "2026-12-30T10:01:00+08:00"}
  ]
}
```

导入规则：

- 只接受 `format = "growth-engine-backup"` 且 `version = 1`；
- 默认 `mode = "replace"`：覆盖当前本地 profile 在该学科包下的作答记录与收藏；`mode = "merge"` 追加作答、收藏去重；
- 题目 id 必须存在于当前学科包，找不到的记录会被跳过并在返回里计入 `skipped_attempts / skipped_favorites`；
- `correct` 只能是 0/1，`created_at` 必须是合法 ISO 时间；不合法整批拒绝，不会写入一半；
- 上限：作答 50000 条、收藏 5000 条；请求体上限 4 MB。
