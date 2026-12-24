# D35 Prompt 分层与精简方案（v4）

状态：**阶段 A、B、C 已实施（2026-11-06 / 2026-11-09）；三轮合并前审查 45 项已修（2026-11-09）**
日期：2026-11-06

> D37（2026-11-10）将 `casino-icon.json` 升为 v3，并为非 CASINO 新增 `icon-evidence.json` v1。当时的覆盖矩阵为 375 OK / 11 WAIVED / 0 MISSING，§15/§16 的 381/5 是 D35 当时的结果。D43 P4 按现行两份模板与合同重算为 **371 OK / 15 WAIVED / 0 MISSING**。[现行覆盖矩阵](contracts/coverage-v3-v4.tsv) · [重算测试](../tests/test_prompt_contracts_coverage.py#L156)

依据任务：`teenpattibgglvnoawx4h`（Cocos / CASINO / LANDSCAPE）实测
前置结论：见本会话对 `evidence/prompt.md` 与 `evidence/pi-sessions/*.jsonl` 的测量

---

## 1. 实测基线

### 1.1 规模

| 指标 | Cocos 模板 | 渲染后 prompt |
|---|---|---|
| 原始字符 | 25,894 | 35,465（62,376 bytes / 587 行） |
| 非空白字符 | 22,957 | 31,739 |
| 估算 token | ≈12.5k | ≈17.1k |

首次请求 `input=19,545` token（含系统提示与工具定义 ≈2.4k），与渲染 prompt 基本吻合。
Unity 模板 31,629 字符，结构同构，逐节差异主要是引擎路径与少量引擎专属句子。

### 1.2 各节体积（渲染后，原始字符）

| 区块 | 字符 | 占比 |
|---|---:|---:|
| 前言 | 236 | 0.7% |
| 一、任务参数（含设计方向 5,085 + 历史清单 2,107） | 9,763 | 27.5% |
| 二、产品身份与屏幕方向 | 1,057 | 3.0% |
| 三、游戏内容必须完整可玩 | 1,339 | 3.8% |
| 四、美术、动画和声音 | 4,083 | 11.5% |
| 五、Cocos 与 Android 工程要求 | 6,868 | 19.4% |
| 六、交付 ZIP | 2,036 | 5.7% |
| 七、必须实际执行的验收（含证据 schema 9,484） | 9,484 | 26.7% |
| 八、完成判定与回复 | 599 | 1.7% |

代码块 6,391 字符（占模板 24.7%），其中三个 JSON schema 3,517 字符。

### 1.3 运行侧对照（同一任务）

- 220 次 LLM 调用，上下文 p50 **236.5k**、峰值 **335.4k**；174 次 >100k。
- prompt 前缀合计约 **$0.023**，占 LLM 成本 **5%**；缓存复读 $0.228（52%）。
- 本次 run 失败于 provider `Connection error.` ×4（`stop_reason=error`），**与 prompt 长度无关**。

**结论：prompt 不是上下文瓶颈，也不是成本瓶颈。** 精简的目标是"规则更容易被遵守、更容易维护"，不是"省 token"。

---

## 2. 要解决的问题

### 2.1 重复

同一约束在多处出现，措辞略有出入：

| 约束 | 出现次数 | 位置 |
|---|---:|---|
| `casino-icon.json` | 7 | §1 设计方向、§4.3、§6.3、§7.1、§7.11、证据清单、JSON 字段说明 |
| `store-posters.json` | 6 | §1、§4.3、§6.2、§7.11、证据清单、字段说明 |
| 「整张一次生图」 | 5 | §1 商店图品类元素、§4.3、§6.2 |
| 「玩法名称标签」 | 9 | 设计方向块 5 处 + §4.3/§6.3/§7.11 |
| 「两层解压」 | 5 | §5、§7.9、§7.4 报告要求 |
| `1024×500` | 5 | §4.3、§6.2、§7.10 |
| 权限白名单三条 | 3 | §3.10、§5 末尾、§7.6 |

重复不会加深记忆，只会制造"措辞不一致时以哪条为准"的歧义。

### 2.2 没有优先级

渲染后 **86 处「必须」+ 85 处「不得」+ 21 处「禁止」**，全部平铺在同一层。模型遵守失败通常不是"读不完"，而是"分不清哪条不能让步"。flash 级模型（本轮为 `deepseek/deepseek-v4.1-flash-1017`）尤其明显。

### 2.3 双模板重复维护

Cocos / Unity 两份模板逐节同构，任何通用规则改动都要改两处。实际差异主要是引擎专属条目（Unity 多 `new-project`、启动条例外、PlayerSettings 措辞），但**通用规则（生图约定、验收 11 项、证据 schema）在两份模板中各存一份**；两份模板连引号风格都不一致（`"设计方向"` vs `“设计方向”`），是手工维护两份副本的直接痕迹。Unity 模板还缺 `{{融合输入约定路径}}` 一行。

---

## 3. 目标与非目标

**目标**

1. 每个约束**只定义一次**，验收处按编号引用。
2. 顶部有 **≤15 条红线**，冲突时优先级写死：`红线 > 任务级小节（设计方向/品类）> 通用条款`。
3. 静态合同外置到 `docs/contracts/`，prompt 只留"路径 + 读取时机"。
4. 渲染后 **35,465 → 22,000–25,000 字符**（≈11–12k token），**语义覆盖不减少**。
5. Cocos / Unity 共享同一套合同文件。

**非目标**

- 不改 `pi_factory/design.py` 生成的设计方向块（5,085 字符，任务专属）。
- 不改产物结构、验收标准、证据路径。
- 不新增占位符名称。合同路径由 `{{融合输入约定路径}}` 的同目录推导；Unity 模板当前没有引用该占位符，需补一行并把它接入 `UNITY_SPEC`（环境基线里 `fusion_input_contract` 已存在，Cocos 在用）。
- 不为省 token 而删除任何一条验收要求。

---

## 4. v4 结构

```
前言（无人值守声明）                          ~200
0. 红线 R01–R15                              ~1,500   ← 新增
1. 任务参数（包名/方向/设计方向/历史清单）      ~8,900
2. 内容与玩法要求                            ~1,300
3. 美术与生图（保留判定标准，参数移合同）       ~3,300
4. 构建与交付（只留四条命令 + 指针）           ~3,200
5. 交付 ZIP 结构                             ~1,300
6. 验收清单（11 项，字段级细则移合同）         ~4,200
7. 完成判定与回复                             ~550
合计                                        ~24,450
```

读取时机（写进红线 R15）：

| 阶段 | 必读 |
|---|---|
| 开工 | `docs/contracts/交付合同.md`（构建前再读一次） |
| 首次生图 | `docs/contracts/生图合同.md` |
| 写证据 | `docs/contracts/证据格式.md` |
| 验收 | `docs/contracts/验收清单.md` |

合同路径写法：`{{融合输入约定路径}}` 所在目录下的 `contracts/`。
Cocos 模板已有该占位符；Unity 模板需补一行 `* 合同目录：\`{{融合输入约定路径}}\` 同目录 \`contracts/\``，
并在 `pi_factory/engines.py` 的 `UNITY_SPEC.env_placeholders` 增加
`EnvPlaceholder("融合输入约定路径", ("fusion_input_contract",), path=True)`（值为环境基线已有字段）。

---

## 5. 红线层（草案）

| 编号 | 内容 |
|---|---|
| R01 | 公共脚本四步 `export → build → package → verify-bundle --rebuild` 不得跳过、不得替代、不得改写其管理的 Gradle 文件 |
| R02 | Android 合同：`APPLICATION_ID`=本任务包名；min 24 / compile 36 / target 36；权限恰好 `INTERNET`/`ACCESS_NETWORK_STATE`/`ACCESS_WIFI_STATE`；无 `com.android.vending.BILLING` |
| R03 | 验收截图必须来自模拟器/真机真实运行；不得用设计稿、网页预览、生图冒充 |
| R04 | 字体三角色必须引用工程内字体；库外字体零容忍；字体必须按字节进入 APK |
| R05 | 不得有假按钮；含玩家决策的玩法必须停在"等待玩家操作" |
| R06 | 禁止真实货币符号/真钱文案/真实赌场品牌/不存在的玩法道具 |
| R07 | 设计方向（布局/配色/风格/字体/题材/成长/命名/商店呈现）不得更改；冲突只登记 |
| R08 | 游戏名/模式名/活动名必须逐项避开完整禁止清单 JSON |
| R09 | 证据必须落在 `evidence/` 固定路径与文件名，且在 ZIP 外 |
| R10 | 两层 ZIP 不得含参考图、日志、keystore/证书、APK、本机绝对路径 |
| R11 | 构建类命令前台执行，bash `timeout ≥ 7200`；禁止 `nohup`/`&`/shell `timeout` 包装 |
| R12 | 检索限定在任务目录与给定工具链路径内；禁止家目录宽泛检索 |
| R13 | 生图：固定模型、不传 `model`/`quality`、每张必带风格与配色片段、raw 落盘 |
| R14 | 真正阻塞时完成不受影响部分，写 `production-result.json` 并列出恢复步骤 |
| R15 | 上述合同文件必须在对应阶段读取；未读即视为该阶段未完成 |

约 1,500 字符，每条一行，可被"最后读一遍"复核。

---

## 6. 搬迁清单

| 现状 | 字符（渲染） | 去向 | v4 保留 |
|---|---:|---|---|
| §5 流水线正文（Gradle 基准、`gradle.properties` 约束、可迁移性、融合输入兼容） | ~4,500 | `contracts/交付合同.md` | 四条命令 + 三条硬断言 + 指针 |
| §7 证据产物三个 JSON schema + 字段说明 | ~5,500 | `contracts/证据格式.md` | 目录树 + 每份文件 2–3 行要点 + 指针 |
| §7 验收 11 项的实施细则 | ~2,750 | `contracts/验收清单.md` | 11 项标题 + 判定标准一行 |
| §4.3 生图参数与重试/read-back 约定 | ~1,600 | `contracts/生图合同.md` | 判定标准（构图/可读性/禁止项） |
| §6 ZIP 结构与禁入项细则 | ~700 | `contracts/交付合同.md` | 结构树 + 禁入项一行 |
| 历史禁止清单摘要 | 2,107 | 保留摘要，但只留"禁止核心词" | 指向 JSON 的完整清单 |
| 重复条款 | ~2,800 | 合并为一处 | 引用编号 |

**幅度**：35,465 → ≈24,450 字符（-31%），首问 token 19,545 → ≈14,000。

**注意**：外置内容在读取时同样进入上下文，总 token 不会等比例下降（净降约 2–3k）。
真正的收益是：前缀更短、规则在正确时机出现、两份模板共用一份合同。

---

## 7. 去重清单

| 约束 | 保留位置 | 其余位置改法 |
|---|---|---|
| 整张一次生图（含 `1600×784`、`1024:500`、不传 `quality`、3 次重试） | §4.3（生图合同） | §1/§6.2 写"按 §4.3" |
| `store-posters.json` / `casino-icon.json` 字段 | 证据格式合同 | §4/§6/§7 只引用文件名 |
| 权限白名单 + 无计费 | 交付合同 | §3.10/§7.6 写"见 R02" |
| 两层解压 `verify-bundle --rebuild` | §5 命令 | §7.9 写"见 §5" |
| 玩法名称标签 | 设计方向块（唯一来源） | §4.3/§6.3/§7.11 写"按设计方向块" |
| 超时基线 | §5（一处） | §1 检索边界末尾删除重复段 |
| 不得用本地文字/贴图修复 | §4.3 | §1/§6.2 删除 |
| 历史禁止清单 | JSON 文件 | 摘要只留核心词 |

---

## 8. 合同文件

新增 `docs/contracts/`（与 `融合输入约定.md` 同目录）：

| 文件 | 内容 | 体积 | 读取时机 |
|---|---|---:|---|
| `交付合同.md` | Gradle 基准模板、`gradle.properties` 约束、bundle 布局、ZIP 禁入项、路径可迁移、融合输入兼容边界 | ~5,000 | 开工 + 构建前 |
| `生图合同.md` | 模型与参数、片段拼接、raw/prompt 落盘、read-back、重试策略、本地处理边界 | ~2,000 | 首次生图前 |
| `证据格式.md` | `design-identity` / `store-posters` / `casino-icon` / `production-result` 四个 schema + 字段规则 + 检查器命令 | ~4,500 | 写证据前 |
| `验收清单.md` | §7 的 11 项细则与证据要求 | ~2,500 | 验收阶段 |

合计约 14,000 字符，分 4 次读取，每次 2–5k。

证据格式合同可直接引用现有检查器，把"自报"变成"机器复核"：

```bash
python3 -m pi_factory.posters check <task_dir> --strict
python3 -m pi_factory.icons check <task_dir>
```

（`pi_factory/posters.py`、`pi_factory/icons.py` 已实现；prompt 只需指向命令。）

---

## 9. 防丢失：覆盖矩阵

精简最大的风险是"悄悄少了一条约束"。用脚本机械化核对：

```bash
python3 tools/prompt_contracts_coverage.py \
  --old templates/交付ZIP生产Prompt-v3.md templates/交付ZIP生产Prompt-v3-unity.md \
  --new templates/交付ZIP生产Prompt-v4.md docs/contracts/*.md \
  --out prep/scratch/prompt-coverage.tsv
```

逻辑：

1. 从旧模板抽取所有含 `必须/不得/禁止/只允许/固定/唯一` 的句子，编号 `C0001…`。
2. 归一化（占位符→`{{*}}`、去空白标点、统一全半角）。
3. 在新语料中做包含匹配 + `difflib.SequenceMatcher ≥ 0.6` 相似匹配。
4. 输出 `旧句 / 匹配位置 / 相似度`，未匹配标 `MISSING`。

**验收标准：`MISSING` 必须为 0**，或每条都在白名单里注明"已合并至 R0x / 已删除，理由"。

产物冻结为 `docs/contracts/coverage-v3-v4.tsv`，并由 `tests/test_prompt_contracts_coverage.py` 回归（v3 模板保留一个版本作基线）。

---

## 10. 代码与测试改动

| 文件 | 改动 |
|---|---|
| `templates/交付ZIP生产Prompt-v4.md` | 新增（Cocos）；`…-v4-unity.md` 同理 |
| `templates/交付ZIP生产Prompt-v3*.md` | 保留，作为覆盖基线 |
| `pi_factory/engines.py` | `COCOS_SPEC.template_name` / `UNITY_SPEC.template_name` 指向 v4；`UNITY_SPEC.env_placeholders` 增加 `融合输入约定路径` |
| `tests/test_prompt.py` | 更新 `COCOS_TEMPLATE_SHA256`(L23)、`EXPECTED_COUNTS`、`EXPECTED_UNITY_COUNTS`；30 条 `assertIn(…, template)` 改为"v4 或合同文件" |
| `templates/PLACEHOLDERS.md` | 同步占位符计数 |
| `docs/contracts/*.md` | 新增 4 份 |
| `tools/prompt_contracts_coverage.py` | 新增 |
| `tests/test_prompt_contracts_coverage.py` | 新增 |
| `current.md` | 按惯例更新当前态 |

没有新增占位符**名称**（Unity 只是补登已存在的环境字段）；`pi_factory/prompt.py` 逻辑不变。预检不依赖模板，无需改动。

**注意**：去重会减少 `{{最终输出目录}}`、`{{公共脚本路径}}` 等的出现次数，`EXPECTED_COUNTS` 必须同步——这是刻意的回归锁，不能跳过。

---

## 11. 实施阶段

| 阶段 | 内容 | 预计幅度 | 实测 | 可独立回滚 |
|---|---|---|---|---|
| A | 去重 + 历史摘要瘦身（不动结构） | -12% | **-3.0%（见 §11.1）** | 是 |
| B | 外置四份合同（§4.3/§5/§6/§7 细则） | -18% | **-26.8%（Cocos 模板，见 §11.2）** | 是 |
| C | 红线层 + 章节重排 | 结构变化，总量不变 | **+530 字符（红线段），见 §15** | 是 |

### 11.1 阶段 A 实测（2026-11-06）

原先 -12% 的估计**偏高**。对模板做近似重复句扫描（`SequenceMatcher > 0.72`）只找到 22 组高相似句，
其中绝大多数是四条命令的公共参数行与 JSON 字段名（必须重复），真正可无损合并的散文只有 462 字符。

| 项 | 改前 | 改后 | Δ |
|---|---:|---:|---:|
| Cocos 模板 | 25,894 | 25,432 | -462（-1.8%） |
| Unity 模板 | 31,629 | 31,261 | -368（-1.2%） |
| 历史摘要预算 | ≤30 行 / 2,105 字符（本次任务） | ≤24 行 / ≈1,530 | ≈-575 |
| 渲染后 prompt | 35,465 | ≈34,400 | ≈-1,060（**-3.0%**） |

具体改动：§2.4/§2.5 去重、§3.10 权限说明指向 §5、§4.2/§4.4 参考图要求合并、
§4.3 与 §6.2 的商店图规则归一（§6.2 改为引用）、§5 超时/日志/截图三段与 §7 重复句合并、
`design.history_digest` 行预算 30 → 24（`pi_factory/design.py`）。
测试：`COCOS_TEMPLATE_SHA256` 更新、`不传 quality` 断言改为 `不要传 quality 参数`；全量 **1133 tests OK（45 skipped）**。

**结论**：阶段 A 只能拿回约 1 千字符；**剩余目标必须由阶段 B 承担**。阶段 B 外置约 11.5k 字符、
保留约 6.3k 指针，预计渲染后降到 ≈22,800（-36%）。

每阶段完成后：

1. `python3 -m pi_factory.prompt show --engine cocos|unity`（占位符漂移）
2. `python3 -m pi_factory.prompt render … --stdout > prep/scratch/vN.md`，与上一版 diff
3. `coverage.tsv` 无 `MISSING`
4. `python3 -m unittest tests.test_prompt tests.test_engines -v`
5. 一个真实任务灰度：对比「约束违反项 / 时长 / 成本 / 上下文峰值」

阶段 C 完成后跑满两个引擎各 1 个真实任务，才切换生产模板。**注意：模板是原地改写（同名 v3），合并后下一次生产立即使用新模板，不存在单独的“切换”步骤。** 2026-11-09 已有真实任务：Cocos `teenpattie2zf5zus27ww` 使用 b9bac9a 版模板（结果 partial），Unity `teenpattih3ronjj6e1e9` 使用最终模板（审查时仍在运行）；最终版 Cocos 模板尚无真实任务。

---

## 12. 风险与回滚

| 风险 | 缓解 |
|---|---|
| agent 不读合同文件 | R15 + `production-evidence-manifest.json` 记录合同路径与 SHA-256；`evidence/engine.json` 的 `contracts` 指纹同时固化版本 |
| 删改导致约束丢失 | 覆盖矩阵 + 冻结基线 |
| 模板 SHA / 计数回归锁失败 | 每阶段同步更新测试常量（刻意设计） |
| 双模板再次漂移 | 通用规则全部在合同文件；新增 `tools` 检查两份模板同节差异 |
| 灰度任务质量下降 | v3 已原地改写，回退只能 `git revert`；`tests/fixtures/d35-baseline/` 保留精简前副本用于 diff 与覆盖重算，不再声称“一行回退” |

---

## 13. 明确不改

- 设计方向块（`design.py` 生成，5,085 字符，任务专属，逐项硬约束）。
- 生图提示词片段与品类配方（属于设计方向变量）。
- 四个证据 JSON 的字段与检查器逻辑（只搬位置，不改 schema）。
- 验收标准本身（只搬细则，不改判定）。
- 无人值守声明与阻塞处理语义。

---

## 14. 阶段 B 实测（2026-11-09）

| 项 | 改前 | 改后 | Δ |
|---|---:|---:|---:|
| Cocos 模板 | 25,432 | 18,618 | **-6,814（-26.8%）** |
| Unity 模板 | 31,261 | 22,130 | **-9,131（-29.2%）** |
| 渲染后 prompt（Cocos，含历史摘要） | ≈34,400 | ≈27,600 | **-20%（相对最初 35,465 为 -22%）** |

外置到 `docs/contracts/`（按阶段读取，共约 17k 字符）：

| 文件 | 内容 | 读取时机 |
|---|---|---|
| `生图合同.md` | 模型/参数、片段拼接、整张一次生图、read-back、素材来源 | 首次生图前 |
| `证据格式.md` | 四个 JSON schema、字段规则、字段级验收清单、检查器命令 | 写证据前 + 验收 |
| `交付合同-cocos.md` | Gradle 基准、`gradle.properties`、bundle 布局、路径可迁移、融合兼容 | 开工 + 构建前 |
| `交付合同-unity.md` | Editor 骨架、Export Project 布局、Android 合同、图标、平台边界 | 开工 + 导出前 |

**覆盖矩阵**：`tools/prompt_contracts_coverage.py` 对比阶段 B 前的模板（git HEAD）与「模板 + 合同」，
共抽 352 条硬约束：**349 OK / 3 WAIVED / 0 MISSING**。WAIVED 为「不得复用历史产出的布局组合套路」（Cocos/Unity 各一次）
与已修正相对基准的 `RES_PATH`/`NATIVE_DIR` 旧句；理由写在 `docs/contracts/coverage-waivers.tsv`，
`tests/test_prompt_contracts_coverage.py` 按当前模板+合同重算。

**与方案的三处偏离（有意）**：

1. **不新建 v4 文件**：v3 就是当前生产模板，git 提供回滚基线；避免仓库里同时存在两份“活模板”。
2. **验收 11 项仍留在 prompt 末尾**：它是最后一步、最需要新鲜度；外置仅省约 1.9k 字符，风险偏高，留待阶段 C 评估。
3. **Unity 用 `{{公共脚本路径}}` 定位 `docs/contracts/`**：`test_unity_template_has_no_cocos_only_terms`
   明确禁止 Unity 模板出现 `融合输入约定路径`，因此不沿用 Cocos 的锚点，也不新增占位符。

**测试**：全量 **1137 tests OK（45 skipped）**；Cocos 字节锁更新为 `7a72ca0e…`。

---

## 15. 阶段 C 实测（2026-11-09）

红线层与结构清理已实施。

| 项 | 阶段 B 后 | 阶段 C 后 | Δ |
|---|---:|---:|---:|
| Cocos 模板 | 18,618 | 19,463 | +845 |
| Unity 模板 | 22,130 | 23,203 | +1,073 |
| 渲染后 prompt（Cocos） | ≈27,600 | ≈28,444 | +844（相对最初 35,465 仍约 **-19.8%**） |

字符数上升是预期代价：红线层约 1,050 字符，换来冲突时的明确优先级；二次审查又补入 R15 合同指纹与 R06 指路，最终净增约 +845（Cocos）/ +1,073（Unity）。

**改动**

1. 顶部新增 `## 零、红线（优先级最高）`：R01–R15，每条一行、只给判定并指向细则位置；
   裁决句写死「与后文或合同冲突时以本节为准」。
2. §2 精简：删除与 §1/红线重复的条目，Cocos 7 条→6 条、Unity 9 条→8 条；
   回补三处易丢措辞（类别/方向不可改、`category`/`orientation`/`code` 一致、禁止核心词）。
3. §5.11 融合输入兼容 → `交付合同-cocos.md` §6 指针；§6.6 ZIP 禁入项 → 交付合同 §8/§9 指针。
4. 占位符 `{{屏幕方向}}`、`{{类别}}` 各减 1（取值仍在 §1）：Cocos **19 个 / 70 处**、Unity **18 个 / 91 处**。

**验证**

- 用最初基线（`tests/fixtures/d35-baseline/` 的 v3）复核最终「模板 + 合同」：386 条硬约束
  **381 OK / 5 WAIVED / 0 MISSING**；`coverage-v3-v4.tsv` 已按最终状态重生成，另存 `coverage-B-C.tsv`（297 条，0 MISSING）。
- 全量 **1254 passed / 45 skipped / 505 subtests**（`pytest tests pipeline`；仅 `tests` 为 1100 passed / 45 skipped / 469 subtests）；Cocos 字节锁见 `tests/test_prompt.py`。三轮审查修复后为 **1264 / 45 / 508**（见 §16）。
- 阶段 C 没有做的事：验收 11 项仍内联（C3 未采纳）；章节未重新编号，只更新了 §2 内部引用。

---

## 16. 三轮合并前审查修复（2026-11-09）

三轮审查共 45 项，全部已修；第三轮（`35162ed`）的要点：

1. **注册表 gameId 下发**：`design.direction_block` 新增 `game_id`，设计方向块首行给出
   「注册表游戏 id：…（证据 JSON 的 gameId 必须逐字使用此值）」；`prompt.py` / `design allocate` 同步传入。
2. **证据清单硬门禁**：dispatcher 在 `success` / `partial` 后读取 `production-evidence-manifest.json`，
   逐条核对 `contracts` 的路径与 SHA-256；缺失、不可读或不符一律改判 `evidence_failed`。
   posters / icons 检查结果记入 `evidence_checks.checkers`（不阻断），icons 仅 Cocos 且存在
   `casino-icon.json` 时执行。历史证据读取（`read_engine_evidence`）用 `strict_contracts=False`，
   容忍合同改名/新增。
3. **合同目录锚点**：`engines.contracts_anchor` 只认文档化布局（Cocos `fusion_input_contract` 的
   `docs/` 同级 `contracts/`；Unity `unity_pipeline.path` 的 `pipeline/` 上两级 `docs/contracts/`），
   配置了锚点但目录不存在时不再静默回退仓库根。
4. **覆盖工具补盲**：新增硬值 token 审计（ABI/权限/CLI 参数/尺寸/SDK 版本/文件名）与 6–11 字短约束
   存在性审计；Cocos 模板按 `交付zip生产prompt-v\d+\.md` 识别，避免 Unity 基线被误判覆盖。
5. **console / engine.json 容错**：`_manifest_contracts_ok` 区分「无 engine.json / 无 contracts 键」
   （legacy 放行）与「不可读 / 结构非法 / 指纹不符」（失败）；`engine.json.contracts` 校验引擎文件集。
6. **文档与模板事实修正**：`证据格式.md` 的 `zipPath` 绝对路径例外、自报容差（goldShare ≤0.02、
   contrastRatio ≤3.0、capHeightRatio ≤0.035 advisory）、`gameId` 逐字规则；Unity 模板 badging
   文件名统一为 `apk-badging*.{txt,json}`；`coverage-waivers.tsv` 修正 §2.5→§2.4、融合文档 §3→§4，
   新增 minSdk ≥22 豁免（pipeline 要求恰好 24）。

**验证**：覆盖矩阵 386 条 **381 OK / 5 WAIVED / 0 MISSING**；全量 **1264 passed / 45 skipped /
508 subtests**（`pytest tests pipeline`）。
