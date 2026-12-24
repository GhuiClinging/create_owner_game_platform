# D39 玩法蓝图与 slots 定制方案

状态：**Phase 0 / Phase 1 / Phase 2 已实施（2026-11-12）；Phase 3 已完成（2026-11-13，dispatcher 横屏 `slotspe3hstpplly3` + 竖屏 `slotsj1r45q1n5ze5` 双试点通过）；Phase 4 待实施**
日期：2026-11-12
依据：`/Users/openclaw/Downloads/linkcat升级任务记录/linkcat升级任务记录.md` 第 1 条（slots 玩法质量）
关联：`templates/交付ZIP生产Prompt-v3.md`、`templates/交付ZIP生产Prompt-v3-unity.md`、`registry.json`、
`pi_factory/design.py`、`pi_factory/registry.py`、`pi_factory/prompt.py`、`pi_factory/engines.py`、
`docs/contracts/生图合同.md`、`docs/contracts/证据格式.md`

> 本文只做方案设计，不改代码。第二个问题（自定义包名/游戏名入口）不在本方案范围。

---

## 1. 背景

当前 slots 生产包实测出现两类问题：

1. **游戏画面**：背景是一台带空转轮窗的老虎机，符号却是 3×3 个独立小方卡浮在窗口上，
   尺寸偏小、自带卡片边框、与机器框体不对齐；参考图（`mela-spin-remastered-final.jpg`）
   的转轮窗、格子框体、符号、摇杆是一体化设计。
2. **商店五图/icon**：slots 的五图出现扑克牌扇面，icon 的品类片段也要求 playing cards；
   而 slots 玩法本身没有扑克牌。

用户提出的升级思路是：像 Cocos / Unity 两份模板一样，为注册表里的每个玩法分别设计更细的
玩法定制 prompt，先拿 slots 试点。

---

## 2. 根因拆解

### 2.1 1A 游戏画面：通用模板缺少玩法级画面契约

当前通用模板要求“生图 + 完整大厅 + 三模式 + 动画”，但没有定义老虎机的：

- 转轮窗几何（窗口 bbox、3×3 格子、间距）；
- 素材分层（背景板 / 机器柜体 / 转轮背板 / 转轮条 / 框体 / 符号 / 摇杆 / HUD / FX）；
- 符号放置规则（必须在窗内、按格对齐、不得自带方卡边框、不得烘焙进背景）；
- 摇杆交互（真实点击区、下拉动画、一次点击只触发一次旋转）；
- 符号与机器的风格一致性（同配色、同线稿、同材质、同光照）。

agent 只能自由发挥，于是出现“背景画了空窗、符号做成方卡浮在上面”的结果。

### 2.2 1B 商店图：品类级数据在要求扑克牌

`registry.json` 的 CASINO 品类配置：

- `store_poster.motifs` 含 **“扑克牌扇面”**；
- `store_poster.compositions` 含 **`card-fan-stack`（巨型牌扇）**，五图第 4 张固定用该构图；
- `icon.fragment` 写的是 **“recognizable playing cards, casino chips…”**；
- `games[].store_motifs`（slots 的真实符号/转轮框体/JACKPOT 金币）只是“至少 N 张要包含”的
  叠加项，不是排除项。

`pi_factory/design.py:1648` 的 `_store_poster_lines()` 与 `:1856` 的 `_icon_lines()` 会把这些
品类元素直接渲染进「设计方向」块。模型是照做的，所以 slots 五图必然出现扑克牌。

**结论：1B 是数据模型问题，不是 prompt 问题。** 必须在数据层给每个游戏加“品类元素覆盖/排除”，
不能只靠玩法 prompt 与设计方向打架。

---

## 3. 目标与非目标

### 3.1 目标

1. slots 产出的玩法画面满足：
   - 9 个符号全部在转轮窗内，3 列 × 3 行对齐；
   - 符号没有独立方卡边框，格线来自机器框体；
   - 符号与机器同画风/同配色/同光照；
   - 摇杆可点，点击后触发一次旋转；
   - 非限时模式 30 秒不操作不得自动旋转或结算。
2. slots 商店五图与 icon 不再出现扑克牌/牌扇/轮盘/骰子，元素与玩法本身呼应。
3. 新增的“玩法定制层”可复用、可校验、可回滚，不复制整份引擎模板。
4. 非 slots 游戏行为与 D38 一致（无专属蓝图时输出通用回退块）。

### 3.2 非目标

- 不改 Android 合同、ZIP 结构、两层解压复验、字体/音频/生图合同；
- 不改商店五图尺寸、整张一次生图、亮度门禁、icon 签名与名称标签；
- 不做第二个问题（自定义包名/游戏名入口）；
- 不在本阶段引入 VLM 自动视觉评分（作为后续可选增强）。

---

## 4. 决策记录

用户已确认 5 个决策全部按推荐执行：

| # | 决策 | 取值 |
|---|---|---|
| D1 | 玩法蓝图形态 | `gameplay-profiles/slots.json` 结构化 JSON → 渲染 Markdown（不是纯 Markdown，也不是完整模板） |
| D2 | 转轮规格 | **3 转轮 × 3 行**，5 条支付线 |
| D3 | 美术管线 | **分层资产**：背景 / 机器柜体 / 转轮背板 / 转轮条 / 框体 / 符号 / 摇杆 / HUD / FX |
| D4 | 验收严格度 | 试点期硬失败：符号必须在窗内、不得浮动方卡、商店图/icon 不得扑克 |
| D5 | 商店/icon 覆盖位置 | 蓝图放规则（构图/片段/禁用元素），`registry.json` 放元素清单（`store_motifs_exclude` / `icon_motifs_exclude`） |

---

## 5. 方案总览

不采用“每个玩法一份完整 prompt”，而是在引擎模板和设计方向之间新增一层**玩法蓝图**：

```
L0 红线 + contracts                 （现有，最高优先级）
L1 引擎模板 Cocos / Unity           （现有，只加一个 {{玩法蓝图}} 占位符）
L2 玩法蓝图 slots.json → 渲染块      （新增，引擎无关，slots 试点）
L3 设计方向 8 轴 + 商店/icon 覆盖     （现有，增加 per-game override）
L4 任务参数 / 环境                   （现有）
```

冲突裁决更新为：

> **红线 > 任务级（设计方向 + 玩法蓝图 + 任务参数）> 合同 > 模板其余部分**

### 5.1 为什么用模块而不是完整模板

| 方案 | 问题 |
|---|---|
| 每玩法一份完整模板 | `2 引擎 × 7 玩法 = 14 份`；红线/合同/证据规则复制 14 份；D35 刚收敛的双模板重复问题会重新出现 |
| 玩法模块 + 引擎模板 | 最多 7 份玩法模块，引擎无关；通用规则只维护一份 |
| 结构化 JSON → 渲染 | 同一份数据可驱动 prompt、商店图/icon 覆盖、证据检查器 |

本方案采用后两者组合。

---

## 6. 玩法蓝图数据模型

### 6.1 文件位置与命名

```
gameplay-profiles/
└── slots.json
```

- 文件名 = 注册表游戏 id（kebab-case）。
- 注册表 `games[].gameplay_profile` 可选；缺省取 `games[].id`。
- 没有对应文件的游戏输出通用回退块，行为不变。

### 6.2 Schema（schemaVersion 1）

```json
{
  "schemaVersion": 1,
  "id": "slots",
  "label": "Slots",
  "gameIds": ["slots"],
  "summary": "…",
  "mechanics": {
    "grid": {"reels": 3, "rows": 3, "cellOrder": "left-to-right, top-to-bottom"},
    "paylines": [{"id": "top", "label": "上线", "cells": [[0,0],[1,0],[2,0]]}],
    "symbols": {
      "count": 8,
      "roles": ["5 个题材低/中值符号", "1 个题材高值符号", "1 个 Wild", "1 个 Scatter"],
      "rules": ["…"],
      "defaultPayouts": {"low": 2, "mid": 5, "high": 15, "wild": 25, "scatter": 5}
    },
    "bet": {"levels": [10, 25, 50, 100], "unit": "每线", "lines": 5, "total": "每线 × 5"},
    "spin": {"trigger": "…", "sequence": "…", "noAuto": "…"},
    "win": {"evaluation": "…", "settlement": "…"},
    "freeSpins": {"trigger": "…", "count": 10, "playerAction": "…"},
    "modes": [{"id": "classic", "label": "Classic Run", "goal": "…", "end": "…", "progression": "…"}],
    "cashOut": "…"
  },
  "screen": {
    "layers": ["bg_scene", "machine_body", "reel_back", "reel_strip ×3", "reel_frame", "lever", "hud", "fx"],
    "geometry": {
      "landscape": {"reelWindow": [0.22, 0.2, 0.56, 0.6], "cellGap": 0.012, "leverHotspot": [0.8, 0.42, 0.1, 0.22]},
      "portrait": {"reelWindow": [0.1, 0.18, 0.8, 0.5], "cellGap": 0.012, "leverHotspot": [0.86, 0.55, 0.12, 0.18]}
    },
    "rules": ["…"],
    "forbidden": ["…"]
  },
  "art": {
    "assets": ["…"],
    "generationOrder": ["…"],
    "styleMatch": ["…"],
    "forbidden": ["…"]
  },
  "store": {
    "motifs": ["…"],
    "compositions": [{"id": "…", "label": "…", "plan": "…"}],
    "forbiddenElements": ["…"],
    "icon": {"fragment": "…", "negative": "…", "forbidden": ["…"], "forbiddenElements": ["…"]}
  },
  "acceptance": {
    "logic": ["…"],
    "runtime": ["…"],
    "visual": ["…"],
    "evidence": {"file": "evidence/slots-gameplay.json", "fields": ["reelWindow", "symbolCells", "leverHotspot", "symbolSet", "paylines", "modes", "screenshot"]}
  }
}
```

### 6.3 加载期校验

新增 `pi_factory/gameplay.py`：

- `profile_path(game_id, directory=None)`：返回 `gameplay-profiles/<id>.json` 或 `None`；
- `load_profile(game_id)`：读 JSON + `validate_profile()`；
- `profile_for_game(game)`：`game.gameplay_profile or game.id`；
- `validate_profile(raw)`：校验必需小节/字段/类型/bbox 范围/modes ≥3/compositions ≥5；
- `render_block(profile, orientation)`：渲染 Markdown；
- `render_block_for_game(game, orientation)`：无蓝图时返回通用回退块；
- `check(task_dir, game_id)`：校验 `slots-gameplay.json`；
- `forbidden_hits(values, forbidden)`：供 `posters.py` / `icons.py` 复用。

错误码族 `GAMEPLAY_*`；注册表加载时把 `GameplayError` 转成 `REGISTRY_INVALID`。

---

## 7. slots 蓝图内容

### 7.1 玩法机制（机器可判定）

| 项 | 取值 |
|---|---|
| 转轮 | 3 转轮 × 3 行 |
| 支付线 | 5 条：上 / 中 / 下 / 右下斜 / 右上斜 |
| 符号 | 8 个：5 个题材低/中值 + 1 个高值 + 1 个 Wild + 1 个 Scatter；名称从本任务题材派生 |
| 赔付 | 每线押注倍数：low 2× / mid 5× / high 15× / wild 25× / scatter 5× |
| 押注 | 10 / 25 / 50 / 100 每线；5 条线；总押注 = 每线 × 5 |
| 旋转 | SPIN 按钮或摇杆触发；摇杆下拉 → 三列左→右停止 → 中奖线高亮 → 赢分计数 |
| 免费旋转 | 3 个 Scatter 触发 10 次；每次仍需玩家按 SPIN |
| 模式 1 | Classic Run：20 次旋转，目标最高总赢；可 Cash Out |
| 模式 2 | Time Attack：60 秒，目标最高总赢；计时归零或 Cash Out 结束 |
| 模式 3 | Endless：余额做到起始 10×；破产或达标结束；每线 10–100 可调 |
| 结算 | 先判完成条件，再判失败条件；Cash Out 需确认 |

**禁止**：自动旋转、定时器/AI 替玩家按 SPIN、一次点击触发多次旋转。

### 7.2 画面与资产分层

图层顺序（后→前）：

```
bg_scene → machine_body（空转轮窗）→ reel_back → reel_strip ×3
→ reel_frame（3×3 框体）→ lever（idle/pulled）→ hud → fx
```

几何契约（归一化）：

- 横屏：`reelWindow [0.22, 0.20, 0.56, 0.60]`、`cellGap 0.012`、`leverHotspot [0.80, 0.42, 0.10, 0.22]`；
- 竖屏：`reelWindow [0.10, 0.18, 0.80, 0.50]`、`cellGap 0.012`、`leverHotspot [0.86, 0.55, 0.12, 0.18]`。

硬规则：

- 9 个符号格全部在 `reelWindow` 内，3 列 × 3 行对齐，间距一致；
- 符号外层不得有独立方卡/边框/阴影卡片；格线只由 `reel_frame` 提供；
- 转轮窗内不得烘焙符号；符号必须是可替换的独立资源；
- 摇杆点击区域 ≥ 44pt，点击后必须有下拉动画并触发一次旋转；
- 竖屏按纵向分区重排，不得把横屏整体缩小/旋转/留黑边。

### 7.3 生图顺序

1. 先生成 `machine_body`：明确要求转轮窗为空、矩形、居中，摇杆在位；read-back 确认。
2. 以 `machine_body` 作 Image 1 风格参考，生成符号/转轮条/框体/摇杆，保持同配色、同线稿、
   同材质、同光照；符号 48–64px 可辨。
3. HUD 文字/数字用真实 UI 文本，不烘焙进图。
4. 所有素材登记 `evidence/material-sources.md`。

### 7.4 禁止项

- 扑克牌面/花色、骰子、轮盘；
- 符号外层方卡、符号自带卡片边框、符号烘焙进背景；
- Emoji、扁平 UI 图标、大面积纯色块、简单渐变背景；
- 摇杆只是装饰、窗口空白无框体。

---

## 8. Prompt 集成

### 8.1 新增占位符

- `pi_factory/engines.py` 的 `TASK_PLACEHOLDERS` 增加 `"玩法蓝图"`；
- Cocos / Unity 模板 §1 在 `{{设计方向}}` 之后插入：

```markdown
**玩法蓝图（本玩法硬约束，与设计方向同级；逐项落地）：**

{{玩法蓝图}}
```

- 冲突裁决句改为：`红线 > 任务级（设计方向/玩法蓝图/任务参数）> 合同 > 本文其余部分`。
- §4.2 增加一句：若玩法蓝图给出图层/几何/资产规则，按蓝图执行。
- §7.2 增加一句：若玩法蓝图给出等待/结算条款与玩法证据，一并执行并写入 `reports/02`。

### 8.2 渲染

`pi_factory/prompt.py` 的 `build_values()` 增加：

```python
"玩法蓝图": gameplay.render_block_for_game(game, effective_orientation),
```

渲染块结构（约 2.5–3k 字符）：

```
【玩法蓝图（Slots｜slots｜本玩法硬约束，与设计方向同级）】
玩法规则（机器可判定）：…
画面与资产（解决“符号和机器不匹配”）：…
商店图 / icon 覆盖（本玩法专属）：…
验收（本玩法追加）：…
本蓝图与设计方向同级；与 §3 / §4 / §7 通用条款冲突时以本蓝图为准（红线除外）。
```

无蓝图时：

```
【玩法蓝图（通用）】
本玩法暂无专属蓝图；按 §3 / §4 / §7 通用条款执行。…
```

### 8.3 占位符计数变化

| 模板 | 现在 | 之后 |
|---|---|---|
| Cocos | 19 个 / 70 处 | **20 个 / 71 处** |
| Unity | 18 个 / 91 处 | **19 个 / 92 处** |

需同步：

- `tests/test_prompt.py` 的 `EXPECTED_COUNTS` / `EXPECTED_UNITY_COUNTS` / 总数断言；
- `COCOS_TEMPLATE_SHA256` 字节锁；
- `templates/PLACEHOLDERS.md`；
- `tools/prompt_contracts_coverage.py` 重算覆盖矩阵（0 MISSING）。

---

## 9. 商店图 / icon 覆盖

### 9.1 注册表新增字段

`registry.json` 的 `games[]`：

```json
{
  "id": "slots",
  "gameplay_profile": "slots",
  "store_motifs": ["本作转轮真实使用的符号放大特写（不得另造符号）", "转轮框体", "JACKPOT 金币喷涌"],
  "store_motifs_exclude": ["扑克", "牌扇", "轮盘", "骰"],
  "icon_motifs_exclude": ["playing-cards", "card-fan", "poker", "roulette", "dice"]
}
```

- `store_motifs_exclude` 仅允许用于有 `store_poster` 的品类；
- `icon_motifs_exclude` 仅允许用于有 `icon` 的品类；
- `gameplay_profile` 缺省 = 游戏 id。

### 9.2 合并规则

`pi_factory/registry.py`：

- `store_poster_spec()` 在品类 spec 基础上应用蓝图 `store` 覆盖：
  - `motifs` ← 蓝图 `store.motifs`（slots 不再含“扑克牌扇面”）；
  - `compositions` ← 蓝图 `store.compositions`（去掉 `card-fan-stack`，换成转轮窗/符号雨等；
    数量必须等于品类五图数、id 必须唯一 kebab-case）；
  - `forbidden_elements` ← 蓝图 `store.forbiddenElements` + `game.store_motifs_exclude`。
  - `use_profile=False`（历史复核）时忽略以上覆盖与两个 exclude。
- `icon_spec()` 应用蓝图 `store.icon` 覆盖：
  - `fragment` ← 蓝图 icon 片段（slots 改为 three large slot reels…）；
  - `negative` ← 品类负向词 + 蓝图 icon 负向词（保留 real money/brands/
    religious symbols/cigarettes/alcohol 等合规项）；
  - `forbidden` ← 蓝图 `store.icon.forbidden`（存在时替换品类 `forbidden_extra`，避免旧的
    “slots 的牌只作小面积氛围”与禁用元素冲突）；
  - `motifs` ← 蓝图 `store.motifs`；
  - `forbidden_elements` ← 蓝图 icon 禁用元素 + `game.icon_motifs_exclude` +
    蓝图 `store.forbiddenElements` + `game.store_motifs_exclude`（中英文都拦）。

### 9.3 设计方向块

`pi_factory/design.py`：

- `_store_poster_lines()` 增加一行：
  `本玩法禁用元素（画面与证据都不得出现）：…`；
- `_icon_lines()` 增加一行：
  `本玩法禁用元素（elements/gameMotifs 都不得出现）：…`。

### 9.4 slots 五图构图

| # | id | 说明 |
|---|---|---|
| 01 | `lobby-machine` | 截图居中约 34%，机器柜体与真实符号环绕；金币/筹码前景；标题左上 |
| 02 | `reel-window-hero` | 截图居中约 34%，巨型转轮框在后方展开，框中是本作真实符号；标题右上 |
| 03 | `mode-triptych` | 截图居中约 32%，左侧三模式徽记，右侧机器与符号；标题上中 |
| 04 | `symbol-shower` | 截图低中心约 32%，真实符号从顶部倾泻，底部金币堆；标题左上 |
| 05 | `jackpot-burst` | 截图左侧约 32%，右侧 JACKPOT 金光与金币飞散；标题右上 |

### 9.5 校验

- `pi_factory/posters.py`：对 `heroKinds` + `gameMotifs` 做 `forbidden_elements` 大小写不敏感子串检查；
- `pi_factory/icons.py`：对 `elements` + `gameMotifs` 做同样检查；
- 命中即 `ERROR_COMPOSITION` / `ERROR_ELEMENTS`，判失败。

---

## 10. 证据与检查

### 10.1 slots-gameplay.json

```json
{
  "schemaVersion": 1,
  "taskId": "<任务编号>",
  "gameId": "slots",
  "reelWindow": [0.22, 0.20, 0.56, 0.60],
  "symbolCells": [[0.23, 0.21, 0.17, 0.18]],
  "leverHotspot": [0.80, 0.42, 0.10, 0.22],
  "symbolSet": ["<8 个本作真实符号>"],
  "paylines": [[[0, 0], [1, 0], [2, 0]]],
  "modes": ["Classic Run", "Time Attack", "Endless"],
  "screenshot": "evidence/runtime/slots-gameplay.png",
  "notes": "…"
}
```

校验规则：

- `reelWindow` / `symbolCells` / `leverHotspot` 为归一化 `[x, y, w, h]`；
- `reelWindow` / `leverHotspot` 必须匹配蓝图 `screen.geometry.<任务方向>`（每项差 ≤0.05）；
- `symbolCells` 固定 9 个，全部在 `reelWindow` 内且覆盖 3 列 × 3 行的 9 个唯一位置；
- `leverHotspot` 面积 ≥0.006 且宽高均 ≥0.05；
- `symbolSet` 去重数量 = 蓝图 `mechanics.symbols.count`；
- `paylines` 数量 = 蓝图支付线数，每个单元必须在网格内；
- `modes` 数量 = 蓝图模式数，且为非空字符串；
- `screenshot` 必须 resolve 在 `evidence/runtime/` 下且存在；`taskId` 必须等于任务目录名。

检查器（必须使用与摘要末行相同的 `PYTHONPATH` 与解释器）：

```bash
-m pi_factory.gameplay check <task_dir> --game slots --orientation LANDSCAPE
```

共享蓝图时加 `--profile <蓝图 id>`；历史 D38 任务复核时 `posters check` / `icons check` 加
`--legacy-spec`。

只校验几何/数量/路径一致性；画面是否真的“符号在窗内、无浮动方卡、摇杆可点、符号与机器同风格”
仍由 `reports/02` 的 read-back 逐项确认。

### 10.2 模板证据树

在 `casino-icon.json` / `icon-evidence.json` 之后增加条件行：

```
├── slots-gameplay.json                         # 仅当「玩法蓝图」要求时生成（字段见合同 §3.2）
```

### 10.3 合同

`docs/contracts/证据格式.md` 增加 §3.2 与 §5 的 slots 核对项。

---

## 11. 运行快照与 dispatcher

- `pi_factory/dispatcher.py` 在 `registry.pick` / 设计记账 / 包名预留**之前**调用
  `gameplay.profile_for_game()` 校验蓝图内容；显式 `gameplay_profile` 缺失或 `gameIds` 不含当前游戏 id 即失败；
- 选游戏后把 `gameplay.profile_path_for_game(game)` 加入 `extra_inputs["gameplay-profile.json"]`，
  进入 `evidence/run-inputs/` 快照；
- `_post_run_evidence_checks()` 增加 gameplay 检查器：
  - 用 `profile["id"]` 加载蓝图、用任务游戏 id 校验证据 `gameId`，并传入任务方向；
  - 证据缺失/几何不合规 → `checkers` 记录（与 posters/icons 一致，不改变 `production-result.json` 的 status）；
  - 检查器异常（含蓝图损坏）只留痕，不中断 run-summary。
- `pi_factory/run_inputs.py` 不需要改核心逻辑，复用 `extra_inputs`。

---

## 12. 文件级改动清单

| 文件 | 改动 | 类型 |
|---|---|---|
| `gameplay-profiles/slots.json` | 新增 slots 蓝图 | 新增 |
| `pi_factory/gameplay.py` | 加载/校验/渲染/检查/CLI | 新增 |
| `pi_factory/engines.py` | `TASK_PLACEHOLDERS` 增加 `玩法蓝图` | 改 |
| `pi_factory/prompt.py` | `build_values` 注入蓝图；docstring 计数 | 改 |
| `templates/交付ZIP生产Prompt-v3.md` | 新增 `{{玩法蓝图}}` 小节 + 两处交叉引用 + 证据树 | 改 |
| `templates/交付ZIP生产Prompt-v3-unity.md` | 同上 | 改 |
| `pi_factory/registry.py` | `Game` 三个字段；解析；`store_poster_spec` / `icon_spec` 覆盖 | 改 |
| `registry.json` | slots 增加 `gameplay_profile` / 两个 exclude 列表 | 改 |
| `pi_factory/design.py` | 商店/icon 禁用元素行 | 改 |
| `pi_factory/posters.py` | 禁用元素校验 | 改 |
| `pi_factory/icons.py` | 禁用元素校验 | 改 |
| `pi_factory/dispatcher.py` | 快照 extra input + gameplay checker | 改 |
| `docs/contracts/证据格式.md` | §3.2 + §5 slots 核对 | 改 |
| `decisions/00-生产约束清单.md` | 新增 §38 D39 约束 | 改 |
| `templates/PLACEHOLDERS.md` | 计数与占位符表 | 改 |
| `tests/test_prompt.py` | 计数、字节锁 | 改 |
| `tests/test_gameplay.py` | 新增蓝图/渲染/检查测试 | 新增 |
| `tests/test_registry.py` / `tests/test_posters.py` / `tests/test_icons.py` | 覆盖与禁用元素用例 | 改 |
| `docs/整体设计.md` | 数据流与不变量补充 | 改 |
| `current.md` | 实施后更新 | 改 |

---

## 13. 测试计划

### 13.1 单元测试

- `gameplay.validate_profile()`：合法 slots 通过；缺字段/类型错/bbox 越界/modes <3/compositions <5 报错；
- `gameplay.render_block()`：包含转轮 3×3、5 条支付线、reelWindow、五图构图、禁用元素、证据字段；
- `gameplay.render_block_for_game()`：无蓝图返回通用回退块；
- `gameplay.check()`：9 格在窗内通过；格数不对/越界/摇杆过小/符号数不对/截图缺失报错；
- `registry.store_poster_spec()`：slots `motifs` 不含“扑克牌扇面”，`compositions` 不含 `card-fan-stack`；
- `registry.icon_spec()`：slots `fragment` 不含 playing cards，`forbidden_elements` 生效；
- `posters.py` / `icons.py`：slots 证据含“扑克”/`playing-cards` 判违规；非 slots 不受影响。

### 13.2 模板与渲染测试

- `tests/test_prompt.py`：Cocos 20/71、Unity 19/92；字节锁更新；`{{玩法蓝图}}` 渲染非空；
- `tools/prompt_contracts_coverage.py`：0 MISSING；
- `python3 -m pi_factory.prompt render --game slots --stdout`：检查蓝图块内容。

### 13.3 回归

- 非 slots 游戏（blackjack / teen-patti / gold-miner / ludo / gomoku / puzzle）渲染结果除新增通用回退块外
  与 D38 一致；`store_posters` / `icon_spec` 不变；
- 全量 `pytest tests pipeline` 通过；
- `preflight` / `dispatcher --dry-run` exit 0。

### 13.4 真实试点

1. 用 slots 跑 1 个真实生产（横屏；竖屏另跑 1 个）；
2. 检查玩法截图：
   - 9 个符号在窗内、3×3 对齐；
   - 无浮动方卡；
   - 摇杆可点且有下拉动画；
   - 符号与机器同风格；
3. 检查五图/icon：无扑克/牌扇/轮盘/骰子；
4. 检查 `slots-gameplay.json` 与检查器输出；
5. 若首轮不达标，按“只改一个变量”迭代 2–3 轮，再决定是否推广。

> 2026-11-13 进展（手工包）：`luckyrajap7c2n9w5zy6h`（Lucky Raja）与 `goldenpalacespinsh4m6r8t2v5xk`
> 两个手工直发 slots 包已按蓝图五图顺序产出，`posters check --strict` / `icons check --strict` 均 ok，
> AVD 确认转轮滚动、SPIN 触发与 3×3 对齐；两者均为横屏手工包，未产出 `slots-gameplay.json`。

> 2026-11-13 进展（dispatcher 真实试点，Phase 3 验收）：
>
> | 方向 | 任务 | 游戏 / 包名 | 结果 |
> |---|---|---|---|
> | LANDSCAPE | `slotspe3hstpplly3` | Sugar & Soot / `net.game.zslotszrpa.cpdjbmkct` | success（attempt 2，首轮 provider 连接错误后由操作员跳过冷却） |
> | PORTRAIT | `slotsj1r45q1n5ze5` | AURELITH / `org.game.pslotssaer.limarwur` | success（attempt 1，10,195s，$1.84） |
>
> 两包均产出 `evidence/slots-gameplay.json` 并通过 `python3 -m pi_factory.gameplay check <task_dir>
> --game slots --orientation <方向>`（9 格在窗内且 3×3、`leverHotspot` 与蓝图一致、8 符号 / 5 线 / 3 模式）。
> `posters check --strict` 5/5 ok（仅亮度 advisory 与 OCR 提示）、`icons check --strict` 0 violation；
> 五图与 icon 目视确认无扑克/牌扇/轮盘/骰子，均使用本作真实符号与转轮框体；两层
> `verify-bundle --rebuild` 通过。AVD 截图确认 3×3 集成转轮窗（`41-game.png`）、无浮动方卡、
> 摇杆下拉并触发单次旋转（`05-lever-spin.png`）、30 秒不操作画面不变（`27/28-idle-*.png` 同 hash）、
> 三模式可进可结算。竖屏三模式因 R08 禁用名清单改名为 DAWN RUN / EMBER CLOCK / DEEP GROVE，
> 规则（20 次旋转 / 60 秒 / 10× 余额）不变。已知限制：免费旋转未在运行现场命中
> （约 0.8–1.1%/spin，逻辑测试覆盖）；`audio-audition` 为唯一人工验收项；竖屏转轮窗底部有约 100px
> 暗色窗台、摇杆底座偏暗，属已知视觉小问题。

---

## 14. 实施阶段

| 阶段 | 内容 | 完成标准 | 状态 |
|---|---|---|---|
| Phase 0 | 商店/icon per-game 覆盖 + 禁用元素校验 | slots 五图/icon 不再要求扑克；非 slots 不变；测试通过 | **已实施（2026-11-12）** |
| Phase 1 | 玩法蓝图模块 + `{{玩法蓝图}}` + slots 蓝图 | 渲染块正确；占位符/字节锁/覆盖矩阵同步；测试通过 | **已实施（2026-11-12）** |
| Phase 2 | `slots-gameplay.json` + 检查器 + 合同/决策/文档 | 检查器单测通过；证据树/合同同步 | **已实施（2026-11-12）** |
| Phase 3 | 真实 slots 试点（横屏/竖屏） | 画面/五图/icon 达到验收标准 | **已完成（2026-11-13 dispatcher 横屏 `slotspe3hstpplly3` + 竖屏 `slotsj1r45q1n5ze5` 双试点验收通过）** |
| Phase 4 | 推广到其他玩法 | 每个玩法一份蓝图；非 slots 无回归 | **范围变更（2026-11-24）：其余 5 个玩法已删除（`decisions/00` §45），只剩 teen-patti 一个候选；未实施** |

> Phase 0 实际改动：新增 `gameplay-profiles/slots.json`（`store` 小节）、`pi_factory/gameplay.py`
> （Phase 0 加载器）、`registry.json` 的 `gameplay_profile` / `store_motifs_exclude` /
> `icon_motifs_exclude`、`registry.store_poster_spec` / `icon_spec` 覆盖、`design.py` 禁用元素并入
> 「禁止」行、`posters.py` / `icons.py` 禁用元素校验、`docs/contracts/证据格式.md` 禁用元素条款、
> `tests/test_gameplay.py` 与相关用例。未改模板/占位符/字节锁（Phase 1 再做）。

> Phase 1 实际改动：`pi_factory/gameplay.py` 补全 `validate_profile()`（mechanics/screen/art/
> store/acceptance）与 `render_block()` / `render_block_for_game()`；`engines.TASK_PLACEHOLDERS`
> 增加 `玩法蓝图`；Cocos/Unity 模板 §1 新增 `{{玩法蓝图}}` 小节与 §4.2/§7.2 交叉引用；
> `prompt.build_values()` 注入渲染块；dispatcher 把 `gameplay-profile.json` 加入 run-inputs 快照；
> `tests/test_prompt.py` / `tests/test_engines.py` / `tests/test_gameplay.py` 同步；覆盖矩阵重算
> 376 条 0 MISSING（`docs/contracts/coverage-d39.tsv`）。占位符计数：Cocos 20/71、Unity 19/92。

> Phase 2 实际改动：`pi_factory/gameplay.py` 增加 `check()` 与 `check` CLI，校验
> `evidence/slots-gameplay.json` 的 9 格在窗内/3×3、摇杆热区、符号/支付线/模式数量与截图路径；
> dispatcher 的 `_post_run_evidence_checks()` 把结果写入 `checkers`（不改变任务 status）；
> 双模板证据树增加 `slots-gameplay.json` 条件行，§7.11 增加核对命令；`docs/contracts/证据格式.md`
> 升 v1.2 并新增 §3.2 与 §5 slots 核对项；合并前审查后升 v1.3（几何/路径/任务 id/legacy-spec）；Cocos 字节锁同步（占位符计数不变）。

---

## 15. 风险与回滚

### 15.1 风险

| 风险 | 缓解 |
|---|---|
| 生图模型无法稳定生成透明符号 | 允许“色键底图 + 本地抠图”，或生成转轮条整图；在 `material-sources.md` 记录处理方式 |
| 3×3 在竖屏下偏小 | 竖屏 `reelWindow` 用 0.80×0.50，HUD 下移；必要时改用 3×3 + 更大的符号 |
| 符号与机器风格漂移 | 强制以 `machine_body` 作 Image 1 参考；read-back 检查同配色/线稿/光照 |
| 玩法蓝图块让 prompt 变长 | 控制在 3k 字符内；不复制通用条款 |
| 非 slots 回归 | 无蓝图时输出通用回退块；测试锁定渲染结果 |
| 检查器只校验自报几何 | 画面真伪仍由 `reports/02` read-back + 人工抽检；后续可加 VLM |

### 15.2 回滚

- 删除 `gameplay-profiles/` 与 `pi_factory/gameplay.py`；
- 移除 `{{玩法蓝图}}` 占位符与两处模板小节；
- 删除 `registry.json` 的三个新字段；
- 恢复 `store_poster_spec` / `icon_spec` 的 D38 行为；
- 已生成的 slots 证据不受影响。

---

## 16. 后续（不在本方案）

1. 为 blackjack / teen-patti / gold-miner / ludo / gomoku / puzzle 各写一份蓝图；
2. 引入 VLM 视觉 QA：生成→运行→截图→VLM 检查→修复；
3. 第二个问题：自定义包名/游戏名入口（TUI 窗口 + 覆盖自动生成逻辑）。

---

## 17. 合并前审查修复（2026-11-12）

- **时序**：蓝图内容校验前移到 `registry.pick` 之前，配置错误不再消耗日/LRU 名额、任务目录与包名。
- **解析**：显式 `gameplay_profile` 必须存在且 `gameIds` 包含当前游戏 id；`profile_for_game` 不再静默回退。
- **检查器**：`gameplay check` 增加 `--profile` / `--orientation`；证据几何与蓝图比对（差 ≤0.05）；
  `symbolCells` 覆盖唯一 3×3 位置；`paylines` 单元在网格内；`modes` 为非空字符串；`screenshot`
  resolve 后必须在 `evidence/runtime/`；`taskId` 不匹配判违规；`schemaVersion`/数值类型收紧。
- **兜底**：`GameplayError` 纳入 prompt/dispatcher 异常映射；post-run 与 posters/icons 检查器捕获
  蓝图构造异常，保持结构化输出与 run-summary。
- **覆盖**：`icon_spec` 的 `forbidden_elements` 并入蓝图商店禁用元素；`icon_spec.negative` 合并品类
  负向词；`store_poster_spec` 校验五图构图数量与 kebab 唯一 id。
- **历史复核**：`posters check` / `icons check` 增加 `--legacy-spec`，D38 任务不再被新覆盖误判。
- **渲染与文档**：`render_block` 渲染 `art.assets`，删除重复硬编码；`证据格式.md` 升 v1.3，同步
  decisions/PLACEHOLDERS/整体设计/输出布局/合同裁决句。
- **验证**：全量 pytest 与 preflight/dry-run 结果见 `current.md`；Phase 3 真实 slots 试点已于
  2026-11-13 完成（横屏 `slotspe3hstpplly3` + 竖屏 `slotsj1r45q1n5ze5`，见 §13.4 与 §14）。
