# D25 验证阶段：商店五图「整张一次生图」vs 当前分层

- 日期：2026-10-22
- 范围：**只出样张，不改生产代码/配置/模板**；未跑真实生产任务、未生成 ZIP。
- 结论：**V1（纯整张一次生图）通过门禁，建议进入生产改造**；但 UI 是重绘而非像素原样，且 3 张 ARCADE 出现了环境道具字，生产规则需要明确处理。

## 1. 方法

| 项 | 做法 |
|---|---|
| 模型 | `openrouter/openai/gpt-5.4-image-2`（系统固定） |
| 生成方式 | 每张海报 **一次** `image_generate`，源截图作为 Image 1，`n=1` |
| 生成尺寸 | `1600x784`（1024×500 低于模型最小面积，且 500 非 16 倍数，不能直接请求） |
| 本地处理 | 居中裁到 `1024:500` 比例 → LANCZOS 缩放到 `1024×500`；不叠加任何像素 |
| 文本 | 标题/短句由同一次生图烘焙，逐字使用现有海报的标题/短句（CASINO ≤6 词；ARCADE/PUZZLE 沿用现有短句，≤12 词） |
| 质量参数 | **省略 `quality`**：带 `quality="high"` 时当前 OpenRouter 生图端点稳定 network error（短提示词也失败）；去掉后同模型/尺寸/参考图正常 |
| 并行 | 3 个类别并行、每类内部顺序执行；失败自动重试最多 3 次 |

### 1.1 验证集

| 类别 | 基线任务 | 现有海报 | 风格/配色 | 选它的原因 |
|---|---|---|---|---|
| CASINO | `output/26-10-22/teenpattigibprgs74atr/` | `delivery-staging/screenshots/01..05.png` | `paper-cut-layers` / `copper-teal`，赌场金例外 | 当前问题最重，且验证“更突出 CASINO” |
| ARCADE | `output/26-10-19/goldminerqu0prdqjpeng/` | `delivery-staging/outer/screenshots/01..05.png` | `painterly-cinematic` / `dune-ochre` | 现有质量较好，验证是否回退 |
| PUZZLE | `output/26-10-13/puzzlefilmtkq0ad9t/` | `delivery-staging/screenshots/01..05.png` | 该任务早于 D15；按现有海报反推“紫/青幻想水晶 3D” | 唯一竖屏，验证不拉伸 |

- **CASINO 严格同源**：5 张源截图、标题、短句与现有 `store-poster-motifs.json` 完全一致。
- ARCADE/PUZZLE 按“同一场景类型 + 现有标题/短句”选取源截图，不是基线逐像素同源；因此这两类看整体完成度/保真/品类首读，CASINO 看严格同题对比。

### 1.2 源截图与标题/短句

**CASINO（严格同源）**

| # | 源截图 | 标题 | 短句 |
|---|---|---|---|
| 01 | `05-cards-seen.png` | `MARWAR COURT` | `Three cards decide the court` |
| 02 | `01-lobby.png` | `MARWAR COURT` | `Rajasthan's royal card table` |
| 03 | `08-settlement.png` | `MARWAR COURT` | `Claim the mirrored hall prize` |
| 04 | `03-table.png` | `MARWAR COURT` | `Blind, see, raise, show` |
| 05 | `10-chapters.png` | `MARWAR COURT` | `Five chapters of the durbar` |

**ARCADE**

| # | 源截图 | 标题 | 短句 |
|---|---|---|---|
| 01 | `device-24-lobby-final.png` | `COYOTE MESA 1849` | `Seven posts on one dusty trail. Light them all.` |
| 02 | `device-20-mine-midrun.png` | `SWING, DROP, HAUL` | `Tap to drop the hook. Heavy ore pays slow - pick your moment.` |
| 03 | `device-04-mine-prospector-play.png` | `PROSPECTOR RUN` | `Four claims, a clock on every one. Clear them all.` |
| 04 | `device-07-mine-until-quit-assay-blitz.png` | `ASSAY BLITZ` | `One bell, one shaft, double pay and a fast hook.` |
| 05 | `device-13-campaigns.png` | `FIVE STANDING CAMPAIGNS` | `Haul orders, supply rounds, vigils and the long survey.` |

**PUZZLE（竖屏）**

| # | 源截图 | 标题 | 短句 |
|---|---|---|---|
| 01 | `runtime-01-lobby.png` | `PRISM RELIC` | `Match the rune crystals, wake the vault` |
| 02 | `runtime-mode-relic-run-start.png` | `RELIC RUN` | `Score attack - reach 1200 points in 24 moves` |
| 03 | `runtime-mode-starfall-start.png` | `STARFALL TRIAL` | `Gather the rune order before the star sand runs out` |
| 04 | `runtime-activities-after-claim.png` | `ASTRAL ALTAR` | `Five local activities, real rewards` |
| 05 | `runtime-mode-endless-result.png` | `ENDLESS DESCENT` | `Descend as deep as the vault allows` |

## 2. 生成结果

| 项 | 结果 |
|---|---|
| 成功 | **15/15** 张 1600×784 raw |
| 尝试 | 24 次（成功 15 + 网络失败 9） |
| 失败 | CASINO 5、ARCADE 1、PUZZLE 3；均为 `OpenRouter ... network error`，重试后成功 |
| 成本 | **$0.679598**（provider 回传 billing 合计；约 $0.045/张） |
| 耗时 | 3 类并行，含重试约 15–25 分钟 |
| 本地后处理 | 15/15 final = raw 的纯裁切+缩放，独立重算 **MAE = 0.0** |

## 3. 逐张评级

评级口径：

- **A**：UI 布局、模式名、按钮、关键数值保留且可读；
- **B**：可辨认，有轻微重采样/小字变软，但没有错模式、错按钮、错关键数值；
- **C**：透视/弯曲/拉伸，或 UI 被改写、数值变化、补出不存在的玩法。

OCR 仅 advisory：tesseract 对风格化标题误读严重（如把 `MARWAR` 读成 `MARMAR`），因此以人工 `read` 回读为准。

### 3.1 CASINO

| # | 保真 | 审美 | 比旧图好 | 说明 |
|---|---|---|---|---|
| 01 | A | 5 | 是 | Lobby/Stake/Hand/Pot/三家金额/按钮/牌面 Q-A-6 保留；文字略软但可读。旧图金币与筹码是抠图贴片，V1 是一体化赌桌。 |
| 02 | A | 5 | 是 | 2,755 Mohurs、Chapter II·Copper Bazaar 2/6、Chapters/Shop、三种模式、PLAY/RULES 保留。旧图金币巨大且压住界面，V1 层次清楚。 |
| 03 | A | 5 | 是 | 结算 Hands 5 / won 4 / chips 230·130 / High Card 14 / Purse 2,855 / Reward +400 全部保留。旧图有黄色几何碎片与漂浮筹码，V1 干净。 |
| 04 | A | 5 | 是 | 牌桌按钮 FOLD/SEE CARDS/BLIND 20/RAISE 30/SHOW 与三家金额保留。旧图牌扇抠图边缘生硬，V1 自然。 |
| 05 | B | 5 | 是 | 五个章节名/进度/奖励保留；小字略软。旧图筹码塔像贴纸，V1 统一且章节面板更清楚。 |

**CASINO 主导度**：5/5 在 256×125 第一眼是赌场；金币/筹码前景明确；金色为金属金。整图暖金占比 **26.2%–42.6%**（见 §5）。

### 3.2 ARCADE

| # | 保真 | 审美 | 比旧图好 | 说明 |
|---|---|---|---|---|
| 01 | A | 4 | 是 | HUD/节点/金额/按钮保留。旧图金框内截图偏小，V1 截图更大更清晰。 |
| 02 | A | 4 | 是 | HUD 55s/475-1250、钩子/矿石保留。环境木牌 `KEEP OUT` 为额外文字。 |
| 03 | A | 4 | 是 | HUD 47s/190-950、按钮/矿石保留；V1 比旧图更有纵深。 |
| 04 | A | 4 | 是 | HUD 43s/562-1250、按钮/矿石保留。钟面 `DOUBLE PAY` 为额外文字。 |
| 05 | B | 4 | 是 | Campaign 卡片/进度/奖励保留；小字略软。账本 `HAUL ORDERS` 为额外文字。 |

**额外文字**：3 张有环境道具字，均拼写正确、主题相符，不是标题/短句或营销文案。若严格要求“零额外文字”，需重生成或修改规则。

### 3.3 PUZZLE

| # | 保真 | 审美 | 比旧图好 | 说明 |
|---|---|---|---|---|
| 01 | B | 4 | 是 | 面板内 117/150 relics、157、1、PRISM RELIC、AURORA WAKE SEASON、三种模式、PLAY 保留；小字略软。旧图屏幕倾斜，V1 竖直、无拉伸。 |
| 02 | A | 4 | 是 | RELIC RUN、24 moves、0/1200、棋盘、SHUFFLE/HINT 保留。 |
| 03 | A | 4 | 是 | STARFALL TRIAL、87S、0/3、0/14 等计数、棋盘、按钮保留。 |
| 04 | B | 5 | 是 | ASTRAL ALTAR 五个活动名/进度/奖励保留；小字略软。旧图手机框倾斜且有透明角，V1 竖直、无变形。 |
| 05 | A | 4 | 是 | ENDLESS DESCENT、swaps 6/score 375/depth 2、RUN BANKED 统计保留。 |

## 4. 门禁结果

| 门禁 | 要求 | 结果 | 判定 |
|---|---|---|---|
| 结构 | 15/15 `1024×500`；raw→final 纯缩放；5 源/5 构图 | 15/15，MAE 0.0，源/构图全去重 | 通过 |
| 保真 | 每类 A+B ≥4/5，C=0 | CASINO 5/5、ARCADE 5/5、PUZZLE 5/5；C=0 | 通过 |
| 文字 | 标题/短句 5/5 read-back | 15/15 标题、15/15 短句；OCR 不可靠 | 通过 |
| CASINO 主导 | ≥4/5 首读赌场；金色下限 | 5/5；暖金最小 0.262 | 通过 |
| 审美 | 平均 ≥4，无 ≤2；CASINO ≥4/5 更好，其他 ≥3/5 更好 | CASINO 5.0、ARCADE 4.0、PUZZLE 4.2；15/15 更好 | 通过 |
| 额外文字 | 零额外文字 | ARCADE 3 张有环境道具字 | **附保留通过** |

**总判定：`pass-with-caveats`。**

## 5. 金色占比口径

旧 D21-B 的严格金色掩码（色相 35°–55°、S≥0.45、V≥0.5）只统计“亮而饱和”的金色，在整张海报上只剩 **1.05%–7.23%**，不能代表整图赌场金主导度。

本验证使用**暖金代理**（PIL HSV 色相 20°–63°、S≥0.30、V≥0.30，整图占比）：

| # | 暖金占比 | 严格金色 |
|---|---|---|
| 01 | 26.2% | 3.15% |
| 02 | 33.9% | 4.93% |
| 03 | 39.3% | 7.23% |
| 04 | 30.3% | 1.05% |
| 05 | 42.6% | 5.19% |

**建议生产阈值**：暖金 ≥ **0.20**（样张最小 0.262，留约 24% 余量）；若要更严格可用 0.23（留约 10% 余量）。

## 6. 结论与生产建议

1. **V1 可以进入生产改造**：CASINO 的提升最明显，ARCADE/PUZZLE 也没有回退，15/15 在保真与审美上均优于或等于旧图。
2. **UI 不是像素原样**：V1 是模型重绘的 UI；A/B 只保证“可辨认、无错模式/按钮/关键数值”，旧 `MAE ≤3` 不适用。生产必须保留逐张 `read` 回读；若出现 C，重生成，连续 3 次不过则阻塞。
3. **`quality` 参数先不要传**：当前 OpenRouter 端点对 `quality="high"` 稳定 network error；省略后正常。生产模板应省略，等上游修复后再评估。
4. **额外文字需定规则**：建议允许“≤2 个单词、拼写正确、无数字/承诺”的环境道具字（提升真实感），或明确禁止并重生成；不能既禁止又不检查。
5. **V2 未运行**：V1 没有 C，按计划未做“整张背景 + 单次贴真实截图”的 CASINO 对照。若后续要求像素级 UI 保真，仍需 V2。
6. **建议的 CASINO 生产参数**：截图区 22%–38%，赌场主导；暖金 ≥0.20；金币/筹码前景；≥3 类元素；玩法专属 ≥2 张；标题/短句逐字；256×125 首读赌场。

## 7. 产物

| 文件 | 内容 |
|---|---|
| `compare-casino.png` / `compare-arcade.png` / `compare-puzzle.png` | 源截图 \| 当前分层 \| V1，逐张 5 行 |
| `compare-overview.png` | 3 类别 × 当前五图 / V1 五图总览 |
| `thumbnails-256x125.png` | 当前 vs V1 的 256×125 缩略图 |
| `metrics.json` | 生成、尺寸、raw→final、金色、OCR、逐张人工评级 |
| `manual-ratings.json` | 人工 A/B/C、审美分、额外文字、逐张说明 |
| `gate.json` | 门禁判定与 caveats |
| `final/<game>/01..05.png` | V1 最终 1024×500 |
| `raw/<game>/01..05.png` | V1 原始 1600×784 |
| `prompts/<game>/01..05.txt` | 每张完整提示词 |
| `sources/`、`baseline/` | 源截图与现有海报副本 |
| `logs/generations.jsonl` | 每次尝试、耗时、billing、错误 |

复现脚本：`../tools/{make_jobs.py,gen.mjs,fit.py,measure.py,boards.py,build_check_fixtures.py}`。

## 8. CASINO 女性角色样张（A11）

为验证新增的可选女性角色，用 CASINO 01/04 的同一整张生图提示词追加角色约束，生成 2 张：

- 01：成年女性 host，左侧前景，手持牌扇；纸艺风格，不遮挡 UI，不抢金币+筹码；标题/短句正确。
- 04：成年女性 player，右侧前景，持牌；纸艺风格，不遮挡 UI，不抢主视觉；标题/短句正确。

2/2 通过：成年、非真人、无性暗示、风格一致、CASINO 首读成立。详见
`reports/D25-evidence/character-samples/notes.md`。
