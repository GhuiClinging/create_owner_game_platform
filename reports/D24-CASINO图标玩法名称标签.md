# D24：CASINO 图标「玩法名称」标签

- 日期：2026-10-22
- 范围：`CASINO`（blackjack / slots / teen-patti）的 `icon.png` 与 Android launcher
- 依据：`decisions/00-生产约束清单.md` §25（D24，修订 §24 的第 4、7 条）
- 结论：实现、测试、4 张样张与样例验收全部通过；已提交 `51db814`（实现）、`4a80ab1`（文档）、`28f7b68`（报告与证据），样张仍待你确认

## 1. 目标

在 D23「赌场元素层」之上增加一个用户指定元素：**图标底部烘焙玩法名称**（参考截图 `3 / Patti`）。
文字是**玩法名**（BLACKJACK / SLOTS / 3 PATTI），不是本局随机生成的游戏标题；来自注册表白名单，
不由模型自由生成、不取 `names.en`、不加版本/后缀/副标。

## 2. 七项冻结决定

| # | 决策 |
|---|---|
| 1 | 文字 = 玩法名白名单：`blackjack→BLACKJACK`、`slots→SLOTS`、`teen-patti→3 PATTI`；全大写 ASCII、单行、≤14 字符。`3` 是三张牌张数，不是金额。 |
| 2 | 四种构图（角色头像 / 物件特写 / 徽章 / 场景微缩）都必须有标签，不因构图或题材省略。 |
| 3 | 位置固定：底部居中深色牌匾，高 13%–22%、宽 55%–88%、中心 ±6%、下边缘距底 ≥8%；各构图预留约 18% 底部标签带；外框可有细金边，文字区内不加其它金色装饰。 |
| 4 | 随本局 `font_trio.headings` 气质，粗体、字距 ≥2%、字高 ≥10%（1024 下 ≥102px）、金色渐变 + 深色描边、对比度 ≥3.0；标签金色计入 `goldShare`。 |
| 5 | 标签是 icon 内唯一文字；完整游戏标题、版本后缀、标语、金额、RTP 一律禁止；仍不得烘焙圆角。 |
| 6 | 拼写靠「逐字给定 + 产出方 `read` 图复核（`spellingVerified=read-back`）+ 人工看样张」；OCR 只作 advisory。 |
| 7 | 验收 = `casino-icon.json` v2 + `pi_factory.icons check --strict` + 人工看 96/48 缩略图；D23 的 v1 证据按设计失败。 |

## 3. 实现

### 3.1 配置与下发（`registry.json` / `pi_factory/registry.py`）

`categories.CASINO.icon.label`（10 键）：
`required`、`source`、`texts`、`placement`（zone/height_range/width_range/center_tolerance/bleed_max）、
`typography`（font_role/cap_height_min/cap_height_tolerance）、`contrast_min`、`gold_share_min`、
`plate_share_min`、`max_chars`。

- 加载期严格校验（键集合、布尔、枚举、区间、文本正则 `^[A-Z0-9]+(?: [A-Z0-9]+)?$`、文本互不重复），
  失败 `REGISTRY_INVALID`，不消耗 LRU/日名额。
- games 解析后交叉校验：`texts` 必须**恰好覆盖**该品类每款游戏；新增 CASINO 游戏漏配直接失败。
- `icon_spec()` 按本局返回 `label`（含 `text`），并把逐字要求追加进 `fragment` / `negative`：
  `… the words "3 PATTI" in bold bright-gold capitals on a dark bottom ribbon, spelled letter-for-letter …`、
  `… any text other than "3 PATTI", misspelled or extra letters`。生图提示词因此自动带正确文字。
- `label.required=false` 是配置级 kill switch：设计块不出标签行、`icon_spec()` 不追加片段、检查器跳过标签。

### 3.2 设计方向块（`pi_factory/design.py`）

「icon 品类元素」小节 12 → **15 行**：新增 3 行（标签文字/位置/尺寸、标签排版、标签验收）；
4 条构图配方就地加「底部预留约 18% 名称标签带」；可读性行改「不烘焙圆角；除玩法名称标签外无任何文字」；
证据行升 schemaVersion 2。CASINO 块 54 → **57 行**（≤60）；`icon_spec=None` 时仍 42 行、非 CASINO golden 逐字节不变。

### 3.3 模板（`templates/交付ZIP生产Prompt-v3.md`，7 处条件改动）

§4.3 牌面例外句加标签；§4.8 片段要求「逐字照抄」；§6.3「不得烘焙文字」加标签例外；§7.10 证据清单加 `label`；
§7.11 icon 自查加标签项；§7 正文与 JSON 样例升 v2 并加 `label` / `forbidden.otherText`。
**占位符仍 19 个 / 73 处**（`prompt show` 无 missing / unresolved）。

### 3.4 证据 v2（`casino-icon.json`）

新增必填 `label`：`text`、`zone=bottom-center`、归一化 `bbox`、`capHeightRatio`、`contrastRatio`、
`fontRole=headings`、`spellingVerified=read-back`；`forbidden` 由 10 项增至 11 项（新增 `otherText`）；
`schemaVersion=2`。另仍需 `evidence/icon-thumbnails/48.png`、`96.png`。

### 3.5 检查器（`pi_factory/icons.py`，只读）

新增错误码 `ICON_LABEL_INVALID` / `ICON_LABEL_LAYOUT` / `ICON_LABEL_CONTRAST`：

- 文字逐字等于注册表值；`zone`、`fontRole`、`spellingVerified` 合法；
- `bbox` 归一化、在图内、高 13%–22%、宽 55%–88%、水平居中 ±6%、下边缘 ≥92%；
- 自报字高 ≥10% 且 ≤ bbox 高度；
- **像素重算**（新增 `label_metrics()`）：框内暗色牌匾 ≥0.55、金色字占比 ≥0.05、
  对比度（金色 p95 亮度 vs 牌匾 p50 亮度）≥3.0 且与自报差 ≤3.0；
- 字高实测（金色掩码垂直跨度）与自报差 >0.035 只出 `ICON_LABEL_CAP_MISMATCH` warning
  —— 牌匾金边会干扰掩码，故字高不做硬门禁（正式门禁是 bbox 高度 + 自报下限 + 金色/对比度实测）；
- OCR：检测到 `tesseract` 才跑，不一致只出 `ICON_LABEL_OCR_MISMATCH` warning；`--ocr` 升级为违规，
  `--no-ocr` 关闭；缺二进制静默跳过。
- 非 CASINO 仍 `{"ok":true,"skipped":"no-icon-spec"}`。

## 4. 样张（4 种构图各 1 张）

![D24 四构图样张与 48/96 缩略图](D24-evidence/samples/contact-sheet.png)

| 构图 | 玩法 | 标签 | 整体金占比 | 标签金占比 | 牌匾占比 | 对比度 | 实测字高 |
|---|---|---|---|---|---|---|---|
| character-portrait | teen-patti | `3 PATTI` | 0.2040 | 0.3132 | 0.666 | 13.93 | 0.133 |
| object-closeup | blackjack | `BLACKJACK` | 0.0878 | 0.2710 | 0.666 | 15.48 | 0.125 |
| emblem | slots | `SLOTS` | 0.1674 | 0.1754 | 0.705 | 16.79 | 0.161 |
| scene-miniature | blackjack | `BLACKJACK` | 0.1687 | 0.2156 | 0.758 | 14.71 | 0.175 |

- 四张均**一次生成即拼写正确**（`3 PATTI` / `BLACKJACK` / `SLOTS` / `BLACKJACK`），无需重试；
  生成器与参数见 `reports/D24-evidence/samples/prompts/`、`*.pi.json`。
- 四张都满足检查器门禁：把样张分别装配成 4 个样例任务（`samples/tasks/*`，含 icon、五档 mipmap、
  48/96 缩略图、证据），`icons check` 结果全部 `ok=true`，仅有「缺 acceptance.apk」warning
  （`samples/check-*.json`、`samples/metrics.json`）。
- 48px：标签已糊成字形块（设计接受，验收看 96px；Play 商店取 512px）。96px：`3 PATTI` / `SLOTS` 可辨，
  `BLACKJACK` 偏紧但可读。

## 5. 验证

- `pytest tests -q`：**617 passed / 27 skipped / 312 subtests**（icon 检查器 41 条用例（新增 20）、
  registry 新增 28 条 label 非法 schema 子用例、design/dispatcher/prompt 断言）。
- 三款 CASINO `design allocate`：**57 行**且含标签小节；gomoku：**22 行**不含；
  证据 `reports/D24-evidence/design-allocate-*.json`。
- `prompt show`：19 占位符 / 73 处，missing / unresolved 为空。
- 非 CASINO 四份 golden 文件逐字节不变。
- 检查器负例：文字不符/大小写不符/`spellingVerified` 非 `read-back`/zone 错/未贴底/高度越界/偏心/
  字高过小/字高超 bbox/对比度自报不符/文字非金色/无暗色牌匾/`otherText=true`/缺 `label`/v1 证据 —— 均命中预期错误码。

## 6. 校准与已知限制

- `contrast_min=3.0`、`gold_share_min=0.05`、`plate_share_min=0.55`、`cap_height_min=0.10`（容差 0.035）、
  `max_chars=14`。下限按合成图标（3 PATTI 0.074 / BLACKJACK 0.134 / SLOTS 0.072）与 4 张样张（0.18–0.31）取 0.05。
- **OCR 不可靠**：实测 tesseract 对用户参考图只识出 `Patti¥` / `Fall ,`，故只作 advisory；
  拼写正确性最终靠产出方读图复核 + 人工。
- 字高为自报值（受 bbox 上限约束），像素实测只作 warning —— 牌匾金边会污染金色掩码的垂直跨度。
- 标签是烘焙位图；不改 launcher 生成方式、不引入自适应图标。
- 若后续要改文案（如 `TEEN PATTI` 或 Title case `3 Patti`），只改 `label.texts` 与对应断言/样张。

## 7. 生产验收（待执行）

1. 控制台触发一次真实 CASINO 任务（三种玩法任一）。
2. 任务结束执行：
   ```bash
   python3 -m pi_factory.icons check output/<日期>/<任务编号> --strict
   ```
3. 重点看 `reports/02` 的 icon 标签自查、`casino-icon.json.label`、五档 mipmap 与 APK 内图标同源。

## 8. 文件

- 代码：`pi_factory/registry.py`、`pi_factory/design.py`、`pi_factory/icons.py`、`registry.json`
- 模板：`templates/交付ZIP生产Prompt-v3.md`
- 测试：`tests/test_registry.py`、`tests/test_design.py`、`tests/test_icons.py`、`tests/test_prompt.py`、`tests/test_dispatcher.py`
- 决策/文档：`decisions/00-生产约束清单.md` §25、`docs/整体设计.md` 不变量 18、`docs/输出与证据布局.md`、`current.md`
- 证据：`reports/D24-evidence/`（`design-allocate-*`、`prompt-show.json`、`samples/`）

## 9. 回退

- 配置级：`categories.CASINO.icon.label.required=false` → 设计块回到 54 行、片段不追加、检查器跳过标签。
- 彻底回退：git revert 本次提交（D23 的 icon 规则保持可用）。
