# D21-B — CASINO 商店图「双主体」强化

- 日期：2026-10-21
- 范围：仅 `CASINO` 品类（blackjack / slots / teen-patti）的五张商店图
- 依据：`decisions/00-生产约束清单.md` §23b；方案 D21-B（阶段一已出样张，用户确认后进入阶段二）
- 状态：**开发验收 A1–A10 全部通过**；生产验收 B1–B9 待用户触发真实 CASINO 任务后核对

## 一、目标与结果

D21 的「商店图品类元素」只有元素种类与面积下限，实际产出出现三个问题：金币被压在截图后面当背景纹理、
`motifCoverage` 只统计面积（暗色纹理也能“刷”过去）、金币被配色负面词（clay-toy 的 `metallic`、
glacier-white-cyan 的 `heavy gold`）压成粉色/灰蓝色。D21-B 把它升级为**双主体**：

- 真实截图区与赌场主视觉区**并列为两个主体**，主视觉必须是**前景层**（压住截图边框、不得模糊压暗）；
- **金币一律金属金色**（色相 35°–55°），这是配色硬约束在 CASINO 商店图上的唯一例外；
- 主视觉生图时从负面词里**剔除 `gold` / `metallic`**；
- 截图面积上限从 55% 降到 42%，文案只保留标题 1 行 + ≤6 词短句；
- 五张各用一个固定构图配方（01–05），证据升级到 v2（含掩码），并新增只读检查器 `pi_factory.posters`。

**非 CASINO 任务的设计块与 D21 golden 逐字节相同**；占位符仍 **19 个 / 73 处**；Icon 规则（模板 §6.3）、
`design-pools.json`、`design-identity.json` schema、公共 pipeline、设计分配/差值/容量逻辑均未改。

## 二、实现

### P1 注册表 v2（`registry.json` / `pi_factory/registry.py`）

- `categories.CASINO.store_poster` 升级为 13 键：`intensity`、`positioning`、`hero_motifs`、`required_hero_kinds`、
  `motifs`、`min_kinds`、`game_motif_min_posters`、`coverage`（6 键）、`prominence`（3 键）、`accent`、`copy`、
  `compositions`（5 条）、`forbidden`。删除旧字段 `coverage.motif_min`（现视为未知键）。
- 严格校验（失败一律 `REGISTRY_INVALID`，加载期报错、不消耗 LRU/日名额）：缺键/未知键、`positioning` 只能
  `co-hero`、`required_hero_kinds` 每项必须被 `motifs` 中某词条包含、`coverage` 六键且在 (0,1]、
  `screenshot_min < screenshot_max`、`hero_min + screenshot_min ≤ 1.2`、`prominence` 三键 >0 且 `opacity ≤ 1`、
  `accent.hue_range` 两个递增整数 0–360、`gold_share_min ∈ (0,1]`、`negative_strip` 非空、`gold_fragment` 非空、
  `copy.title_lines == 1`、`tagline_max_words ∈ 1..12`、`compositions` 正好 5 条且 id 为 kebab-case 且不重复、
  `game_motif_min_posters ∈ 1..5`。
- `store_poster_spec()` 返回含全部新键 + `category` + `game_motifs` 的合并副本。

### P2 设计方向小节（`pi_factory/design.py`）

- `_strip_negative(negative, strip_terms)`：按 `,`/`;` 切条、删掉含剔除词（不区分大小写）的词条、保持顺序拼接；
  风格与配色负面词分别处理再以 `; ` 合并。
- `_store_poster_lines(store_poster, pools, store, style, palette)` 重写为 **20 行**（D21 为 11 行）：
  定位 / 海报版式（仅约束标题字形与边框装饰）/ 五张构图配方 / 主视觉必含 / 玩法专属 / 量化 / 显著度 / 赌场金 /
  主视觉生图片段 / 主视觉生图负面词 / 文案 / 做法 / 禁止 / 证据。整块（含原有 22 行）**42 行 ≤ 60**。
- 小节内不出现 8 个反查前缀（`布局原型：`/`题材：`/`风格：`/`配色：`/`字体：`/`命名风格：`/`成长系统：`/`商店呈现：`），
  `_ids_from_prompt` 8 轴反查正常。`store_poster=None` 路径完全不变。
- `direction_block()` 调用处改传 `style` / `palette`（渲染片段用）；调用方（prompt / dispatcher dry-run / dispatcher run /
  `design allocate` CLI）无需改动。

### P3 模板 v3（`templates/交付ZIP生产Prompt-v3.md`，四处条件改动）

1. §4.3 生图约定：新增「若“设计方向”含「主视觉生图片段」，生成商店图主视觉层时以该片段（含其负面词）替代通用片段；
   其余素材仍用通用片段。」
2. §6.2 指向句补充「其构图配方与文案规定可覆盖海报版式方案中的侧栏要点、副标等文案元素」。
3. §7 证据树新增条件目录 `store-posters/`（主视觉掩码），`store-poster-motifs.json` schema 升到 v2。
4. §7.11 自查项改为逐项核对 v2 字段 + 256×125 缩略图测试 + “截图原样贴入”自比对（MAE ≤ 3）。

新增文字不含 `{{…}}`：占位符仍 **19 个 / 73 处**。

### P4 检查器（`pi_factory/posters.py`，新增）

- CLI：`python3 -m pi_factory.posters check <task_dir> [--strict] [--registry PATH] [--output PATH]`；只读、不接 dispatcher。
- 只依赖 PIL + numpy（函数内延迟 import），缺依赖返回 `POSTERS_DEPENDENCY_MISSING`；阈值来自 `registry.store_poster_spec()`。
- 重算指标（与阶段一 `measure.py` 同一套公式）：heroCoverage、screenshotCoverage、heroToScreenshotRatio、
  screenshotOcclusion、coreAreaOccluded、textCoverage、heroLumaRatio、heroSharpnessRatio、goldShare、
  overlapsScreenshotFrame、截图原样贴入 MAE。
- 检查项：1024×500、5 个配方按顺序且互不相同、自报值与重算值差 ≤ 0.02（否则 `POSTERS_METRICS_MISMATCH`）、
  各项阈值、`heroKinds` 含金币与筹码且 ≥ `min_kinds`、玩法专属出现在 ≥ `game_motif_min_posters` 张、
  短句 ≤ 6 词、合规四项全 false、`category`/`positioning` 与注册表一致。
- 输出 `{ok, task, posters, violations}`，违规带稳定错误码；`--strict` 有违规返回 1。

### P5 测试（新增 16 个测试函数）

| 文件 | 覆盖 |
|---|---|
| `tests/test_registry.py` | v2 真实配置加载（15 键、5 配方、校准值）；**54 个非法 schema 子用例**（缺键/未知键/旧 `motif_min`/positioning/compositions 数量与重复与 kebab/hue_range 越界反序/ratio 越界/copy 越界/required_hero_kinds 不在 motifs 等）；合并副本含全部新键 |
| `tests/test_design.py` | 三个 CASINO 游戏小节 20 行、块 42 行 ≤60、五配方按序、8 个反查前缀不出现、8 轴反查正确；`_strip_negative` 覆盖 clay-toy `metallic`、glacier `heavy gold`、cold-silver `warm gold` 且保留其余词条顺序；**非 CASINO 四游戏与 D21 golden 逐字节相同（golden 未改）** |
| `tests/test_prompt.py` | 占位符仍 19 个 / 73 处；模板含 §4.3 主视觉片段条款、§6.2 覆盖条款、`store-posters/`、schemaVersion 2、`positioning`、指标字段、缩略图测试字样 |
| `tests/test_dispatcher.py` | blackjack 的 dry-run 含小节（新标题）、gomoku 不含；dry-run 零写入 |
| `tests/test_posters.py`（新增，13 个用例） | 达标样本通过；主视觉压暗→亮度比不达标；主视觉虚化→清晰度比不达标；粉色金币→goldShare 不达标；遮挡核心区；自报数值不实；配方重复；短句超长；缺掩码；schema v1 拒绝；合规非 false；依赖缺失错误码；`--strict` 退出码 |

### P6 文档

`decisions/00` §23b、`templates/PLACEHOLDERS.md`（D21-B 行）、`docs/输出与证据布局.md`（`store-posters/` 与 v2、
检查器）、`docs/整体设计.md`（不变量 16）、`current.md`、本报告。

## 三、阶段一样张结论

10 张样张（`reports/D21B-evidence/samples/`）在**校准阈值下的检查器里全部通过**（见 §四 A7），
全部指标、逐张源截图、生图提示词全文、迭代记录与校准建议见
`reports/D21B-evidence/samples/sample-notes.md`。样张阶段的三点已知偏差（金币雨/爆发用合成、
6 张文案压主视觉、tidepatti 04 金色贴线）在 `sample-notes.md` §7 如实记录，未在阶段二中隐藏。

## 四、验收（A：开发，agent 自查）

| # | 标准 | 结果 | 证据 |
|---|---|---|---|
| A1 | `pytest tests -q` 全绿、0 失败，新增用例数写进报告 | **通过**：`544 passed / 25 skipped / 218 subtests`（D21 基线 528/25/182；**新增 16 个测试函数**，其中 test_posters 13 个、test_design 3 个，另 test_registry 非法 schema 子用例扩到 54 个） | 本报告 §二 P5；`reports/D21B-evidence/pytest-d21b.txt` |
| A2 | 非 CASINO 四游戏设计块与 D21 golden 逐字节相同 | **通过**：golden 文件未改动，`test_direction_block_golden_non_casino` 通过 | `tests/fixtures/direction_block_golden/`（git diff 未触及） |
| A3 | CASINO 三游戏小节完整、总行数 ≤60、8 轴反查正确 | **通过**：小节 20 行、整块 42 行；三个 `design allocate --game` 输出含完整小节，五配方顺序一致 | `reports/D21B-evidence/design-allocate-{blackjack,slots,teen-patti}.json`、`design-block-check.json` |
| A4 | 主视觉负面词不含 `gold`/`metallic`；通用生图片段不变 | **通过**：teen-patti 渲染的 `主视觉生图负面词` 行无 `gold`/`metallic`，末尾追加 `text, letters, numbers, currency symbols, banknotes`；通用片段行 `生图提示片段…正/负` 未改 | `reports/D21B-evidence/prompt-teen-patti.md`；`test_store_poster_negative_strip_in_block` |
| A5 | `prompt show` 19 个占位符 / 73 处，无缺失/未知 | **通过**：`placeholders=19`、`total_occurrences=73`、`missing=[]`、`unknown=[]` | `reports/D21B-evidence/prompt-show.json` |
| A6 | dry-run：三个 CASINO 含小节，gomoku 不含；dry-run 不写文件 | **通过**：4 个 dry-run `ok=true`、`dry_run=true`；小节存在性由 `design-block-check.json`（渲染后的 prompt）与 dispatcher 单测共同证明；单测断言 output/state 未创建 | `reports/D21B-evidence/dry-run-*.json`、`design-block-check.json` |
| A7 | `posters check` 对 10 张样张全通过；D21 旧证据判违规 | **通过（附说明）**：saffron-frost / tidepatti 各 5 张 `ok=true`（`--strict` 退出码 0）；D21 旧证据为 schemaVersion 1、无掩码，检查器判 `POSTERS_EVIDENCE_INVALID`（违规）。显著度与 goldShare 的判定能力由 `tests/test_posters.py` 的压暗/虚化/粉色金币三个用例覆盖 | `reports/D21B-evidence/posters-check-{saffron-frost,tidepatti,d21-legacy}.json` |
| A8 | 阈值等于校准值，报告注明来源 | **通过**：hero 0.28 / hero÷截图 0.78 / 截图 0.28–0.42 / 遮挡 0.15 / 文案 0.10 / 亮度 0.97 / 清晰度 0.70 / 不透明度 0.90 / 金色 0.23；来源 `sample-notes.md` §9（10 张最小值留 10% 余量） | `registry.json`、本文 §五 |
| A9 | 未触及 Icon 规则、`design-pools.json`、`design-identity` schema、`pipeline/` | **通过**：`git diff --name-only` 只有 registry/design/template/tests（+ 新增 posters.py、test_posters.py）；`design-pools.json`、`pipeline/`、golden 目录均无改动 | `git diff --stat`；`reports/D21B-evidence/pytest-d21b.txt` |
| A10 | §2.8 列出的文档全部同步 | **通过**：decisions §23b、PLACEHOLDERS D21-B 行、输出与证据布局、整体设计不变量 16、本报告、current.md | `git diff --stat` |

## 五、阈值与校准来源

| 指标 | D21 初值 | D21-B 校准值 | 来源 |
|---|---|---|---|
| heroCoverage | — | 0.28 | 样张最小 0.319 × 0.9 |
| heroToScreenshotRatio | — | 0.78 | 样张最小 0.87 × 0.9 |
| screenshotCoverage | 0.30–0.55 | 0.28–0.42 | 用户拍板区间 |
| screenshotOcclusion | — | 0.15 | 样张最大 0.123 |
| textCoverage | — | 0.10 | 样张最大 0.047，留 2 倍余量 |
| heroLumaRatio | — | 0.97 | 样张最小 1.08 × 0.9 |
| heroSharpnessRatio | — | 0.70 | 保持初值（该比值随截图缩放波动大） |
| goldShare | — | 0.23 | 样张最小 0.257 × 0.9 |
| heroOpacityMin | — | 0.90 | 方案规定 |

## 六、已知限制与后续

1. **B1–B9 未验证**：本报告只覆盖开发验收；生产 agent 的真实产出需在控制台触发一次 CASINO 任务后核对
   （`posters check --strict` 必须为 0）。
2. **样张与生产不完全同路径**：阶段一键模时 `saffron-coin-rain` / 两个 `jackpot-burst` 共 12 次生成全部
   `network error`，样张的金币雨/爆发用“单枚金币复用 + 程序化金光”替代；阶段二规则**没有**放宽这一点，
   生产 agent 仍需自行生成主视觉层（若上游持续失败，按模板“生图工具不可用时必须明确报告阻塞”处理）。
3. **D21 旧证据无法重算**：v1 无掩码，检查器只能判证据非法；若需要“旧图显著度不达标”的直接证据，
   需在 D21 任务目录补掩码（本次未做）。
4. **`coreRect` 口径**：样张按“截图内缩 10% 宽 / 12% 高 / 10% 高”执行；D21-B 未把该口径写进规则，
   检查器只能校验“是否压核心区”，校验不了“标得是否合理”。

## 七、复现

```bash
PY=/opt/homebrew/Caskroom/miniconda/base/bin/python3
cd /Users/openclaw/workspace/pi
$PY -m pytest tests -q                                    # 544 passed / 25 skipped / 218 subtests
$PY -m pi_factory.prompt show                             # 19 个 / 73 处
$PY -m pi_factory.prompt render --package com.test.d21b --game teen-patti --stdout   # 设计块
$PY -m pi_factory.design allocate --game blackjack        # 设计块（含 store poster 小节）
$PY -m pi_factory.dispatcher run --game slots --dry-run   # 跑前只读编排
$PY -m pi_factory.posters check <task_dir> --strict       # 商店图验收
$PY reports/D21B-evidence/verify-samples.py               # 用 10 张样张重建验收目录并跑检查器
```
