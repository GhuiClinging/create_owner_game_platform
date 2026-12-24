# D21-B 阶段一样张说明（sample-notes）

- 日期：2026-10-21
- 范围：**只出样张**，未改任何代码 / 模板 / 配置 / 文档（`git status` 中只有未跟踪的本目录）
- 依据：D21-B 方案 §1；规则草案见本文 §8
- 产物：`reports/D21B-evidence/samples/`（10 张 1024×500 + 掩码 + 对比图 + 缩略图 + `metrics.json`）

## 1. 做法概述

| 步骤 | 实现 |
|---|---|
| 主视觉层生成 | 与生产同一模型：`openrouter/openai/gpt-5.4-image-2`，经 pi-image-gen 的 `generateImage()`；`quality=high`；提示词按“风格片段 + 金色元素 + 配色角色 + 纯色键背景 + 无文字”拼装 |
| 色键 | SAFFRON FROST `#00B140`（绿）；TIDEPATTI `#FF00FF`（品红） |
| 抠图 | `compose.py::key_image`：HSV 色相窗 + 从边框 floodfill + 去溢色（键色通道压到另一通道水平）+ 1px 收边 + 0.6px 羽化 |
| 赌场金调色 | `compose.py::gold_grade`：仅对 10°–70° 暖金像素，色相向 45° 压缩 55%、饱和度 +16%、亮度 +4%；筹码/白色不受影响 |
| 合成 | 背景（压暗 0.52 + 模糊 6px + 暗角）→ 截图后方主视觉 → 真实截图（LANCZOS 等比、水平、原样）→ 前景主视觉 → 文案（标题 1 行 + 短句 1 行，标题带 2px 描边） |
| 度量 | `measure.py`，公式与方案 §2.6 完全一致；`metrics.json` 由脚本计算，非目测 |

## 2. 源截图登记（全部来自 `evidence/runtime/`）

| 样张 | 源截图（相对路径 `samples/sources/<task>/<file>`，已随样张提交） | screenshotRect |
|---|---|---|
| saffron 01 | `02-lobby.png` | 340,104,990,394 |
| saffron 02 | `F1-simmer-01-table.png` | 200,158,820,434 |
| saffron 03 | `F2-sizzle-01-table.png` | 48,168,668,444 |
| saffron 04 | `F3-pot-01-table.png` | 192,112,832,397 |
| saffron 05 | `S2-shop.png` | 217→240,52,830,315（见 §7 迭代） |
| tidepatti 01 | `02-lobby.png` | 340,104,990,394 |
| tidepatti 02 | `03-tide-awaiting-decision.png` | 200,158,820,434 |
| tidepatti 03 | `06-tide-settlement.png` | 48,168,668,444 |
| tidepatti 04 | `03-tide-awaiting-decision.png` | 192,112,832,397 |
| tidepatti 05 | `23-wardrobe.png` | 240,52,830,315 |

逐张的 `sourceScreenshot` / `screenshotRect` / `coreRect` / `textRects` 见 `layout.json`；
源截图在 `samples/sources/`，`verify-samples.py` 会按 `layout.json` 的相对路径解析。

## 3. 生图记录

- 总调用 **49 次**：成功 **14 张**（含 1 张链路测试），失败 **35 次**，全部失败均为
  `OpenRouter request failed because of a network error`（同一提示词重试可成功，属上游抖动/限流）。
- 成功出图成本合计 **$1.553**（provider 回传 billing，见 `prep/scratch/d21b/logs/generations.jsonl`）。
- 每次调用的提示词全文、输出路径、耗时、billing 都在 `prep/scratch/d21b/logs/generations.jsonl`（JSONL，一次一行）。

最终采用的层与提示词（全文，均含 `no text, no letters, no numbers`）：

**SAFFRON FROST（clay-toy / rose-rouge）**

1. `coin-pile`（1536×768）：`soft clay toy diorama, rounded shapes, tactile material, gentle studio light; a low heap of polished metallic gold casino coins with bright specular highlights, each coin a thick rounded clay disc with a raised rim, piled along the bottom of the frame; a few rich casino chips with white edge stripes mixed into the heap, chips and glow accents in rose rouge, crimson velvet, soft pink highlights tones; isolated on a flat solid #00B140 background, generous empty margin on all sides, no text, no letters, no numbers, no logos, no watermark, no border, no frame`
2. `chip-towers`（v2，768×1536）：`soft clay toy diorama, rounded shapes, tactile material, gentle studio light; three tall stacked casino chip towers of different heights standing separately side by side, each tower a neat clean column of thick clay chips with bright white edge stripes, rose rouge, crimson velvet and soft pink chips, polished metallic gold casino coins with bright specular highlights scattered around their bases; isolated on a flat solid #00B140 background, generous empty margin on all sides, objects use only rose rouge, crimson velvet, soft pink and metallic gold, no blue, no green, no purple; no text, no letters, no numbers, no logos, no watermark, no border, no frame`
3. `card-fan`（v2，1536×768）：`soft clay toy diorama, rounded shapes, tactile material, gentle studio light; exactly three oversized poker card backs fanned in a wide arc from a single pivot at the bottom, each card thick and fully visible with rounded corners, ornate embossed filigree on the backs in rose rouge, crimson velvet and soft pink with polished metallic gold rims, clean silhouette against empty space; isolated on a flat solid #00B140 background, generous empty margin on all sides, objects use only rose rouge, crimson velvet, soft pink and metallic gold, no blue, no green, no purple; no card faces, no letters, no numbers, no text, no logos, no watermark, no border, no frame`
4. `felt-table`（v2，1536×768）：`soft clay toy diorama, rounded shapes, tactile material, gentle studio light; a low curved padded velvet rim of a casino card table sweeping along the bottom of the frame, thick rounded clay edge in rose rouge and crimson velvet with soft pink highlights, a row of rose rouge casino chips with bright white edge stripes resting on the rim, a few polished metallic gold casino coins with bright specular highlights beside them; isolated on a flat solid #00B140 background, objects use only rose rouge, crimson velvet, soft pink and metallic gold, no blue, no green, no purple; no text, no letters, no numbers, no logos, no watermark, no border, no frame`
5. `coin-a`（金币雨/爆发用的单个金币）：从 `coin-pile` 抠图层裁出（157×96），再剔除非金色阴影像素（保留金色/高光）。

**TIDEPATTI（painterly-cinematic / glacier-white-cyan）**

1. `coin-pile`（1536×768）：同结构，风格片段换 `thick painterly strokes, cinematic lighting, dramatic depth, oil finish`，配色片段换 `glacier white, pale cyan, misty blue, crystal sheen tones`，色键 `#FF00FF`，并加 `no warm brown, no sepia, no red, no green`。
2. `chip-towers`（v2，768×1536）、3. `card-fan`（v2，1536×768）、4. `felt-table`（v2，1536×768）：同上替换风格/配色/色键。
5. `coin-rain`（v2，768×1536，唯一成功的一张整层金币雨）。
6. `coin-a`：从 `coin-pile` 裁出（190×123）+ 去阴影。

**未能生成、改用合成替代的两类元素**

- `saffron-coin-rain`：连续 3 轮 × 3 次重试全部 network error，未成功；
- `saffron-jackpot-burst` / `tidepatti-jackpot-burst`：6 次尝试（含 1024×1024 与 1536×1024 两种尺寸）全部 network error，未成功。

替代方案（已在样张中实施，阶段二需写进规则或另行生成）：

- **金币雨**：用 `coin-a`（单枚金币）按确定性随机（位置/缩放 22–76px/旋转 ±35°/翻转/亮度）铺在截图上方区域；
- **奖池爆发**：`compose.py::glow` 程序化径向金光 + 光束（色 255,196,86），叠 `coin-a` 放射状撒币。

## 4. 迭代记录

| 轮次 | 问题（由 metrics 发现） | 处理 |
|---|---|---|
| R1 | 首张 `goldShare=0.025`、`heroLumaRatio=0.57`、`heroSharpnessRatio=0.51`、核心区被压 | 发现 `Image.fromarray` 后 `ImageDraw.floodfill` 静默不写入，alpha 全 255 → 改 `.copy()` |
| R2 | 抠图正常后 hero 仅 14.8%（层按内容 bbox 裁切后变小） | 重设五套构图尺寸；引入 `crop`（层内裁剪）、`bright`、`UnsharpMask` |
| R3 | 绒面桌层压在金币上，`goldShare≈0` | 调整绘制顺序：绒面桌最先、金币堆在后；绒面桌只取底部 18% |
| R4 | `goldShare` 0.14–0.23（画家风金币偏橙、偏灰） | 新增 `gold_grade`（色相 45° 收敛 + 饱和 +16%）；同时修正 `hsv_to_rgb` 扇区条件写错导致的红蓝互换 |
| R5 | 金币雨层生成失败 | 先用金币堆小簇做雨（看起来像“葡萄串”），后改单枚金币 `coin-a` |
| R6 | 单枚金币自带蓝色投影，雨里出现蓝色方块 | 裁切后按“只保留金色/高光”剔除非金像素；spray 改为直接读 RGBA（不再二次 key） |
| R7 | 体积变小后 hero 掉到 0.25–0.29 | 调雨密度/尺寸与底部金币堆，最终 10/10 达到草案阈值 |

每轮之间都用 `measure.py` 复算，指标值以 `metrics.json` 为准。

## 5. 指标表（`metrics.json` 汇总，全部由脚本计算）

草案阈值：hero ≥30%、hero/截图 ≥0.8、截图 28%–42%、遮挡 ≤15%、核心区零遮挡、文案 ≤15%、
亮度比 ≥0.9、清晰度比 ≥0.7、金色占比 ≥25%、压住截图边框、原样贴入 MAE ≤3。

| 样张 | 配方 | hero | 截图 | hero/截图 | 遮挡 | 核心区 | 文案 | 亮度比 | 清晰度比 | 金色 | 压边框 | MAE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| saffron-frost/01 | split-half | 32.0% | 36.8% | 0.87 | 0.0% | 无 | 4.7% | 1.14 | 1.22 | 48.3% | 是 | 0.005 |
| saffron-frost/02 | coin-rain-front | 31.9% | 33.4% | 0.95 | 5.4% | 无 | 4.7% | 2.24 | 1.93 | 64.4% | 是 | 0.008 |
| saffron-frost/03 | jackpot-burst | 32.4% | 33.4% | 0.97 | 12.1% | 无 | 4.7% | 2.14 | 2.49 | 55.5% | 是 | 0.032 |
| saffron-frost/04 | card-fan-stack | 43.6% | 35.6% | 1.22 | 3.7% | 无 | 4.3% | 1.93 | 3.62 | 38.6% | 是 | 0.011 |
| saffron-frost/05 | treasure-pedestal | 34.5% | 30.3% | 1.14 | 0.0% | 无 | 2.9% | 1.08 | 1.54 | 34.3% | 是 | 0.188 |
| tidepatti/01 | split-half | 40.1% | 36.8% | 1.09 | 0.0% | 无 | 3.3% | 1.08 | 2.42 | 37.7% | 是 | 0.005 |
| tidepatti/02 | coin-rain-front | 34.5% | 33.4% | 1.03 | 5.7% | 无 | 3.3% | 1.50 | 3.63 | 61.1% | 是 | 0.000 |
| tidepatti/03 | jackpot-burst | 35.4% | 33.4% | 1.06 | 12.3% | 无 | 3.3% | 1.62 | 7.31 | 49.8% | 是 | 0.045 |
| tidepatti/04 | card-fan-stack | 48.6% | 35.6% | 1.37 | 5.5% | 无 | 3.1% | 1.66 | 5.40 | 25.7% | 是 | 0.019 |
| tidepatti/05 | treasure-pedestal | 40.7% | 30.3% | 1.34 | 1.0% | 无 | 2.1% | 1.74 | 4.13 | 26.2% | 是 | 0.012 |

结论：**10/10 达到草案阈值**（`metrics.json.summary = {n:10, ok:10, fail:0}`）。
其中最贴近阈值的三项：tidepatti/04 金色 25.7%（阈 25%）、saffron/01 hero/截图 0.87（阈 0.8）、
tidepatti/03 遮挡 12.3%（阈 15%）。

## 6. 缩略图测试（256×125）

见 `thumbnails.png`。逐张第一眼：

- saffron 01：左侧粉红筹码塔 + 顶部金币雨，右侧游戏大厅 —— “赌场金币 + 游戏画面”，两者各占一半；
- saffron 02：金币从顶部成片落下、底部一大堆，中间牌桌 —— 第一眼是“金币雨”，第二眼看到牌桌；
- saffron 03：右侧金色爆发 + 筹码塔，左侧牌桌 —— 第一眼金光，牌桌偏左但清晰；
- saffron 04：巨大牌扇框住中间牌桌，底部金币筹码 —— 第一眼“大牌 + 金币”，牌桌居中；
- saffron 05：截图立在金币山上、两侧筹码塔 —— 第一眼“奖杯式陈列”，双主体均衡；
- tidepatti 01：左侧蓝白筹码塔与金币，右侧大厅 —— 赌场元素与画面均衡；
- tidepatti 02：顶部金币雨、底部筹码金币，中间牌桌 —— 金币雨最抢眼；
- tidepatti 03：右侧金色放射、左侧结算面板 —— 结算面板较暗，金光更抢眼；
- tidepatti 04：巨大牌背 + 金币筹码，中间牌桌 —— 框式构图，牌桌是视觉中心之一；
- tidepatti 05：金币山 + 两侧筹码塔 + 顶部衣柜界面 —— 双主体感最强。

总体：10 张都能在 256px 宽下读出“赌场元素 + 游戏画面”，没有一张退化成纯背景纹理；
但 02/03 两张的“金光/金币”略强于截图（hero/截图 0.95–1.06，接近均衡上限）。

## 7. 偏差、未达标与取舍（如实记录）

1. **两类整层素材生成失败**（§3）：金币雨与奖池爆发改用“单枚金币复用 + 程序化金光”。样张里
   金币雨是独立金币逐枚摆放，**不是**一张生成的金币雨图；金光爆发是脚本绘制的径向渐变。
2. **文案与金币重叠**：saffron 01/02、tidepatti 01/02/04 的标题或短句压在金币上，靠 2px 深色描边
   保证可读。规则草案只说“文案面积 ≤15%”，未限制“文案不得压主视觉”；若要更干净，需要在设计块
   里加一条留白区约束。
3. **“三张牌扇形”只在 04 出现**：04 的牌扇层是三张牌背扇形；“中央奖池筹码堆”出现在 01/05，
   因此“玩法专属元素 ≥2 张”满足，但不是每张都有。
4. **tidepatti/04 金色 25.7%**，几乎贴线；若要更稳，建议把该配方的金币堆再放大一档。
5. **截图可读性**：截图占比 30.3%–36.8%，最小时宽度约 590px（原始 2424px 的 24%），
   缩略图 256px 下仍能辨认界面结构，但文本细节不可读——与用户已接受的 42% 上限一致。

## 8. 规则草案全文（阶段二将写进代码，与本文件同步）

### 五构图配方（01–05 依次固定）

| 张 | id | 构图 |
|---|---|---|
| 01 | `split-half` | 一侧巨型筹码塔群加金币瀑布，约占半幅；另一侧放截图；筹码塔前缘压住截图边框 |
| 02 | `coin-rain-front` | 金币雨从顶部贯穿全幅，落在截图前方（避开核心玩法区），底部金币堆积 |
| 03 | `jackpot-burst` | 画面一侧奖池金光爆发，筹码和金币向四周飞散，碎片越过截图边框 |
| 04 | `card-fan-stack` | 超大扑克牌扇在截图后方展开，上下超出截图边缘；截图前下方叠筹码堆和金币 |
| 05 | `treasure-pedestal` | 截图像奖杯立在金币与筹码堆成的山顶上，两侧筹码塔收边 |

### 元素

- 每张主视觉必须同时有**金币**和**筹码**两类前景元素，再从品类元素库（金币、筹码、扑克牌扇面、
  奖池爆发光效、牌桌绒面边缘）至少取 1 类，合计 ≥3 类。
- 玩法专属元素进入 ≥2 张主视觉：teen-patti = 三张牌扇形、中央奖池筹码堆。

### 量化（初值）

hero ≥30%；hero/截图 ≥0.8；截图 28%–42%；遮挡 ≤15% 且核心区零遮挡；文案 ≤15%；
亮度比 ≥0.9；清晰度比 ≥0.7；金色占比 ≥25%；必须压住截图边框。

### 显著度

主视觉不得模糊、不得压暗，不透明度 ≥90%；可加轮廓光与背景区分。

### 赌场金

金币一律金属金（色相 35°–55°，带高光），不受本任务配色限制；筹码可用配色但加白色边条；
绘制手法仍遵守风格族（黏土风 = 黏土质感的金属金币）；纹样可呼应游戏内货币，颜色不必一致。

### 主视觉生图片段

- 正：`<风格 image_fragment>`；`polished metallic gold casino coins with bright specular highlights, rich casino chips with white edge stripes`；`chips and glow accents in <配色 image_fragment> tones`；`isolated on a flat solid <色键> background`
- 负：删掉风格与配色负面词中含 `gold`、`metallic` 的词条，再追加 `text, letters, numbers, currency symbols, banknotes`

### 文案

只保留游戏标题 1 行 + 英文短句 1 行（≤6 词）；不得有信息胶囊、要点列表、数值标签、页码、角标说明、屏幕名注释。

### 合成顺序

背景层（可压暗、虚化）→ 真实截图像素原样贴入（等比、水平；不重绘、不旋转、不拉伸、不送生图）→
主视觉层（纯色底生成后抠图，保存 alpha）→ 文案。生成的图层内不得有文字。

### 禁止

真实货币符号与纸币；real cash / win money / 赢真钱 / 提现 / 兑换；真实赌场品牌或 logo；
游戏中不存在的玩法道具作为主元素（轮盘、骰盅等）。

## 9. 校准建议（阈值取“样张最小值再留 10% 余量”）

| 指标 | 初值 | 10 张实测最小值 | 建议校准值 | 说明 |
|---|---|---|---|---|
| heroCoverage | 0.30 | 0.319 | **0.28** | 0.319×0.9≈0.287，向下取 0.28 |
| heroToScreenshotRatio | 0.80 | 0.87 | **0.78** | 0.87×0.9≈0.783 |
| screenshotCoverage | 0.28–0.42 | 0.303–0.368 | **0.28–0.42（不变）** | 用户已拍板区间 |
| screenshotOcclusion | ≤0.15 | 最大 0.123 | **≤0.15（不变）** | 已有 18% 余量 |
| coreAreaOccluded | false | 全部 false | **false（不变）** | — |
| textCoverage | ≤0.15 | 最大 0.047 | **≤0.10** | 收紧一档，仍留 2 倍余量 |
| heroLumaRatio | ≥0.90 | 1.08 | **≥0.97** | 1.08×0.9≈0.97 |
| heroSharpnessRatio | ≥0.70 | 1.22 | **≥0.70（不变）** | 该比值随截图缩放波动大，不建议收紧 |
| goldShare | ≥0.25 | 0.257 | **≥0.23** | 0.257×0.9≈0.231；与“明显金色”诉求的折中 |
| overlapsScreenshotFrame | true | 全部 true | **true（不变）** | — |
| pixelMae | ≤3 | 最大 0.19 | **≤3（不变）** | 截图确为原样贴入 |

若认为 `hero_min=0.28` 偏低，可保留 0.30；但那样 saffron/01（0.319）与 tidepatti/02（0.345）的余量
会变薄，生产时更容易因层差异掉线。

## 10. 复现

```bash
PY=/opt/homebrew/Caskroom/miniconda/base/bin/python3
cd /Users/openclaw/workspace/pi
$PY prep/scratch/d21b/compose.py                 # 生成 10 张 + masks + layout.json
$PY prep/scratch/d21b/measure.py reports/D21B-evidence/samples/layout.json
$PY prep/scratch/d21b/make_boards.py             # 对比图 + 缩略图
```

- 工作目录 `prep/scratch/d21b/`（gitignored）：`layers/`（抠图前的原始生成层）、`logs/generations.jsonl`
  （全部生图尝试）、`compose.py`、`measure.py`、`make_boards.py`。
- 样张目录**未提交 git**，等你确认后再决定是否随 D21-B 报告一起提交。
