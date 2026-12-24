# D23 — CASINO 图标品类元素

- 日期：2026-10-22
- 范围：仅 `CASINO` 品类（blackjack / slots / teen-patti）的 `icon.png` 与 Android launcher
- 依据：`decisions/00-生产约束清单.md` §24；方案 D23
- 状态：**开发验收 A1–A9 通过**；生产验收 B1–B4 待用户触发真实 CASINO 任务后核对

## 一、目标与结果

在**不改变已分配 icon 构图**、不新增 icon 轴、不改 `design-pools.json` 的前提下，为 CASINO 图标增加
“赌场元素层”：

- 4 种构图各一条配方；**所有构图都必须出现成年女性角色**，按构图分级表达（胸像 / 手部 / 侧影 / 微缩人物）；
- 每张 icon ≥3 类品类元素（牌 / 筹码 / 金币 / 赌场光 / 牌桌），且本玩法专属元素进入主视觉；
- slots 的主视觉必须是本作转轮真实符号，牌只作小面积氛围；
- 赌场金只用于金币/筹码（色相 35°–55°），并从 icon 负面词剔除 `gold`/`metallic`；
- 新增 `evidence/casino-icon.json` v1 + 48/96 缩略图 + 只读检查器 `pi_factory.icons`。

结果：

- CASINO 设计块 **42 → 54 行**（≤60）；非 CASINO 四游戏 golden **逐字节不变**。
- 占位符仍 **19 个 / 73 处**；未新增占位符。
- `design-pools.json`、`design-identity.json` schema、公共 pipeline、商店图规则**均未改**。
- 删除 `categories.CASINO.icon` 即回到原行为。

## 二、实现

### P1 注册表（`registry.json` / `pi_factory/registry.py`）

- `categories.CASINO.icon` 12 键：`intensity`、`character`（mode/gender/roles/expression）、`min_kinds`、
  `game_motif_min_icons`、`compositions`（4 条）、`accent`、`readability`、`fragment`、`negative`、
  `forbidden_extra`、`launcher`、`evidence`。
- `icon` 只能与 `store_poster` 同时存在；`CATEGORY_KEYS` 增加 `icon`。
- 加载期严格校验：未知键/缺键、intensity、character mode/gender/roles/expression（恰好等于 4 个 composition id）、
  min_kinds、game_motif_min_icons、compositions 数量/重复/kebab/plan、accent hue/gold/strip、readability、
  thumbnail_px、fragment/negative、forbidden_extra、launcher densities/must_match、evidence 固定路径；
  失败一律 `REGISTRY_INVALID`，不消耗 LRU/日名额。
- `Registry.icon_specs` + `icon_spec(registry, game)`：合并 `store_poster.motifs` / `store_poster.forbidden` /
  `games[].store_motifs`，返回 15 键副本；未配置品类返回 `None`。
- `registry show` 增加 `icon_specs`。

### P2 设计方向小节（`pi_factory/design.py`）

- 新增 `_icon_lines(icon_spec, pools, store)`：校验 spec 的 composition id 与 `design-pools.json` 的
  `icon_compositions` 完全一致，否则 `DESIGN_VALUE_INVALID`；渲染 12 行。
- `direction_block(..., icon_spec=None)`：在“商店呈现”之后、`_store_poster_lines` 之前插入；
  `icon_spec=None` 路径输出与改动前完全一致。
- `design allocate` CLI 增加 `_game_icon_spec()` 并传入。
- CASINO 块 54 行；非 CASINO golden 22 行不变；小节内无 8 个反查前缀。

### P3 调用方

`prompt.py` 的 `render`、dispatcher dry-run、dispatcher 正式 run、`design allocate` CLI 共 4 处均传
`icon_spec=registry.icon_spec(registered, game)`。

### P4 模板（`templates/交付ZIP生产Prompt-v3.md`，6 处条件改动，下列 5 组）

1. §4.3：CASINO 图标牌面允许 A/K/Q/J 角标与花色符号，禁止游戏名/标语/金额/其它文案。
2. §4.8：生成 `icon.png` 时追加「icon 生图片段」（正片 + 负面词），按分配构图选配方。
3. §6.3：含「icon 品类元素」小节时按其构图/人物/元素/可读性执行；1024×1024、按分配构图、应用到 Android 不变。
4. §7：证据树加 `casino-icon.json` / `icon-thumbnails/`，并给出 v1 固定 schema；§7.10 加五档 mipmap 与 APK 同源。
5. §7.11：加 icon 逐项自查。

`templates/PLACEHOLDERS.md` 增加 D23 行；占位符仍 19/73。

### P5 证据与检查器

- `evidence/casino-icon.json`（schemaVersion 1）：`iconComposition`、`character`（present/gender/role/expression）、
  `elements`、`gameMotifs`、`goldShare`、`readability`、`forbidden`（10 项）、`launcher`（五档 + matchesIcon/apkMatchesIcon）。
- `evidence/icon-thumbnails/48.png`、`96.png`。
- 新增 `pi_factory/icons.py`：`check <task_dir> [--strict] [--registry] [--output] [--require-apk]`。
  - 任务解析优先 `run-summary.json` 的 axes，回退 `prompt.md`；
  - 核对构图/人物表达式/元素数量/玩法专属/禁止项/可读性/缩略图；
  - 重算金色占比（色相 35°–55°，S/V ≥0.35；自报差 ≤0.02，且 ≥ `gold_share_min`）；
  - 五档 `mipmap-*/ic_launcher.png` 与 `icon.png` 同源（MAD ≤3.0）；APK 内对应尺寸同源；
  - 只读、不接 dispatcher；PIL 延迟 import；缺依赖 `ICON_DEPENDENCY_MISSING`。
- 单测 `tests/test_icons.py` 21 例，覆盖通过/默认 launcher/APK 不符/金占比/构图/人物/元素/禁止/缩略图/非 CASINO/依赖缺失/`--strict`。

### P6 样张与校准

4 种构图各 1 张（1024×1024），并生成 48/96 缩略图与 `metrics.json`：

| 构图 | 样张 | 主题/风格 | 金色占比 |
|---|---|---|---|
| character-portrait | `reports/D23-evidence/samples/sample-character-portrait-teenpatti.png` | Teen Patti / art-deco / warm-amber | 0.1208 |
| object-closeup | `reports/D23-evidence/samples/sample-object-closeup-blackjack.png` | Blackjack / glass-neon / neon-violet-cyan | 0.0603 |
| emblem | `reports/D23-evidence/samples/sample-emblem-slots.png` | Slots / painterly / aurora-teal-violet | 0.1833 |
| scene-miniature | `reports/D23-evidence/samples/sample-scene-miniature-blackjack.png` | Blackjack / retro-print / dark-wine | 0.1567 |

- **校准**：`gold_share_min` 由基线 0.12 下调为 **0.06**。原因：object-closeup 构图以手/牌为主，
  金色被霓虹高光稀释，实测 0.060；其余构图 0.12–0.18。0.12 会把合法的 object-closeup 误判。
- 48px 缩略图人工检查：character（人物+牌+筹码）、emblem（7+星+金冠）、scene（荷官+牌+金币）可辨；
  object-closeup 偏密（手部形态有模型波动），生产时可多候选/迭代。
- 样张迭代：object/emblem/scene 第一版金色不足，第二版强化“亮黄金属金、非铜/橙/品红、金币面积 ≥15%”后达标；
  旧图保存在 `reports/D23-evidence/samples/iterations/`。

样张总览：

![D23 samples contact sheet](D23-evidence/samples/contact-sheet.png)

48px 放大检查：

![D23 48px contact](D23-evidence/samples/thumbnails/contact-48-zoom.png)

### P7 文档

`decisions/00` §24、`docs/整体设计.md` 不变量 17、`docs/输出与证据布局.md` D23 规则、
`templates/PLACEHOLDERS.md` D23 行、`current.md`、本报告。

## 三、测试输出

```text
$ /opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests -q
597 passed, 27 skipped, 284 subtests passed in 113.26s
```

关键子集：

- `tests/test_registry.py`：真实 icon spec（15 键/4 配方/角色映射/合并副本）、55 个非法 schema 子用例、
  icon 无 store_poster、`show` 含 `icon_specs`。
- `tests/test_design.py`：CASINO icon 小节 12 行、块 54 行、4 配方按序、人物/金/可读性/禁止/证据、
  8 轴反查；`icon_spec=None` 与不传参逐字节相同；未知 composition → `DESIGN_VALUE_INVALID`。
- `tests/test_prompt.py`：模板 5 处新文本、`casino-icon.json`/`icon-thumbnails/`、A/K/Q/J 例外、
  五档 mipmap；占位符 19/73。
- `tests/test_dispatcher.py`：blackjack dry-run 含 icon 小节、gomoku 不含、零写入。
- `tests/test_icons.py`：21 例检查器。

## 四、证据

`reports/D23-evidence/`：

- `prompt-show.json`：19 占位符 / 73 处，missing/unknown 为空。
- `design-allocate-{blackjack,slots,teen-patti,gomoku}.json`：三款 CASINO 54 行含小节；gomoku 22 行不含。
- `samples/`：4 张 1024 样张、`thumbnails/`、`metrics.json`、`contact-sheet.png`、`prompts/`、`iterations/`。
- `icon-check-pass.json`：合成 CASINO 任务通过（构图/人物/元素/金占比/五档 mipmap/APK 全部同源）。
- `icon-check-historical-missing.json`：`teenpattibjxrxcerggt6`（D23 之前）因缺 `casino-icon.json` 判失败，
  证明检查器对旧任务不会误报为通过；该包此前已实测 APK launcher 为 Cocos 默认图标。

## 五、改动文件

- `registry.json`
- `pi_factory/registry.py`
- `pi_factory/design.py`
- `pi_factory/prompt.py`
- `pi_factory/dispatcher.py`
- `pi_factory/icons.py`（新增）
- `templates/交付ZIP生产Prompt-v3.md`
- `templates/PLACEHOLDERS.md`
- `decisions/00-生产约束清单.md`
- `docs/输出与证据布局.md`
- `docs/整体设计.md`
- `current.md`
- `tests/test_registry.py`、`tests/test_design.py`、`tests/test_prompt.py`、`tests/test_dispatcher.py`
- `tests/test_icons.py`（新增）
- `reports/D23-CASINO图标品类元素.md`、`reports/D23-evidence/`（新增）

未改动：`design-pools.json`、`design-identity.json` schema、`pipeline/`、商店图规则。

## 六、生产验收（B，待触发）

- B1 新 CASINO 任务生成 `evidence/casino-icon.json`、`evidence/icon-thumbnails/48.png`、`96.png`。
- B2 `icon.png` 与五档 mipmap、APK 内图标同源；`python3 -m pi_factory.icons check <task_dir> --strict` 通过。
- B3 `reports/02` 记录 icon 自查结论；`design-identity.storePresentation.icon` 与实际构图一致。
- B4 非 CASINO 任务无 `casino-icon.json`，提示词无 icon 小节。

已知限制：

- 人物/牌面/元素存在性仍依赖生成模型与人工复核；检查器只校验结构、尺寸、金色占比、launcher/APK 同源。
- object-closeup 的手部形态有模型波动；生产时可多候选或局部重生成。
- 当前只做 legacy mipmap，不引入 adaptive icon（foreground/background）。
- 金色检测对琥珀/暖色底较敏感；0.06 是样张校准值，后续可按 10 个 CASINO 包再校准。

## 七、回退

删除 `categories.CASINO.icon` → `icon_specs` 为空 → `icon_spec()` 返回 `None` → 设计块回到 42 行、
模板条件文本不触发、`icons.py` 跳过；`store_poster` / `store_motifs` 不动。彻底回退用 git revert。
