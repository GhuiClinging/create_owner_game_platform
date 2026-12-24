# D21 — CASINO 商店图元素强化

- 日期：2026-10-21
- 范围：仅 `CASINO` 品类（blackjack / slots / teen-patti）的五张商店图
- 依据：`decisions/00-生产约束清单.md` §23；本报告对应方案 D21
- 状态：**开发验收 A1–A8 全部通过**；生产验收 B1–B9 待用户触发真实 CASINO 任务后人工核对

## 一、目标与结果

CASINO 商店图由“真实截图 + 一条文案”升级为**重度营销构图**：金币雨、筹码塔等赌场元素大面积出现，
同时截图仍是主体、原样贴入。实现方式是把规则放进 `{{设计方向}}` 的「商店图品类元素」小节，模板只加
通用指向：

- **非 CASINO 任务的设计块逐字节不变**（golden 回归）。
- 占位符仍 **19 个 / 73 处**，未新增占位符。
- Icon 规则（模板 §6.3）、`design-pools.json`、`design-identity.json` schema、公共 pipeline、
  设计分配/差值/容量逻辑**均未改**。
- 删除 `categories.CASINO.store_poster` 与三个 `store_motifs` 即可回退，无需改代码。

## 二、实现

### P1 注册表（`registry.json` / `pi_factory/registry.py`）

- `registry.json`：`updated_at` → `2026-10-21`；`categories.CASINO.store_poster` 增加
  `intensity=heavy`、`hero_motifs`（金币雨 / 筹码塔）、`motifs`（5 类）、`min_kinds=3`、
  `coverage={motif_min:0.40, screenshot_min:0.30, screenshot_max:0.55}`、`forbidden`（4 条）；
  blackjack / slots / teen-patti 各加 `store_motifs`。
- `Game` 末尾新增 `store_motifs: tuple[str, ...] = ()`，现有 `Game(**data)` 调用不受影响。
- `Registry` 新增 `store_posters: Mapping[str, Mapping]`（默认空，只收录配置了 `store_poster` 的品类）。
- `load_registry()` 严格校验：未知键、`intensity`、motif 列表、`forbidden`、`min_kinds`、`coverage`
  三键/范围/`screenshot_min < screenshot_max`/`motif_min + screenshot_min ≤ 1.2`、
  `games[].store_motifs` 只能出现在有 `store_poster` 的品类。失败一律 `REGISTRY_INVALID`，
  **在加载期报错，不消耗 LRU 或当日名额**。
- 新增 `store_poster_spec(registry, game) -> dict | None`，返回 8 键合并副本
  `{category, intensity, hero_motifs, motifs, game_motifs, min_kinds, coverage, forbidden}`；
  未配置品类返回 `None`。
- `registry show` 附带 `store_posters` 与每个游戏的 `store_motifs`（只读展示）。

### P2 设计方向块与调用方（`design.py` / `prompt.py` / `dispatcher.py`）

- `direction_block(allocation, pools, *, orientation, store_poster=None)`：在“商店呈现”行之后、
  “生图提示片段”之前插入 11 行小节；`None` 时输出与改动前完全一致。
- 小节内容全部由 spec 渲染：品类/强度、海报版式 `plan`、主元素、品类元素库、玩法专属、量化
  （≥N 类 / 面积 ≥x% / 截图 y%–z% / 核心区不遮挡）、五张互不相同且按风格族配色、截图原样贴入、
  金币=游戏内虚拟币、禁止项、证据路径。总块 **33 行**（≤60）。
- 小节内不出现 `布局原型：`/`题材：`/`风格：`/`配色：`/`字体：`/`命名风格：`/`成长系统：`/`商店呈现：`
  等反查前缀，`_ids_from_prompt` 8 轴反查正常。
- 调用方 4 处均改为 `store_poster=registry.store_poster_spec(...)`：
  `prompt.py` render、dispatcher dry-run、dispatcher 正式 run、`design allocate` CLI
  （新增 `_game_store_poster()`，与 `_game_orientation()` 同构）。
- `resume` 沿用已落盘 `prompt.md`，旧任务不迁移。

### P3 模板（`templates/交付ZIP生产Prompt-v3.md`）

1. §6.2 末尾追加条件句：含「商店图品类元素」小节时五张逐张满足，元素/面积/禁止项优先于“人物等元素”
   默认描述，但真实截图、不伪造玩法、竖屏不拉伸仍有效。
2. §7 证据树新增 `store-poster-motifs.json  # 仅当设计方向含「商店图品类元素」时生成`；在
   `design-identity.json` schema 后给出固定 schema（`posters` 固定 5 项，面积比由脚本计算）。
3. §7.11 追加逐张自查项（主元素、种类数、面积比、核心区、五张互不相同、合规四项 false）。

三处均为条件触发；新增文字不含 `{{…}}`，占位符仍 **19 个 / 73 处**。

### P4 测试

改动代码前先用旧代码生成 golden（`history=[]`、固定分配）：

- `tests/fixtures/direction_block_golden/{gold-miner,ludo,gomoku,puzzle}.txt`（各 22 行）。

新增 12 个测试函数（含 31 个新增 subtest）：

| 文件 | 覆盖 |
|---|---|
| `tests/test_registry.py` | 真实注册表 CASINO spec / 三游戏 motifs / 其余 `None`；21 类非法 `store_poster` schema；`store_motifs` 无品类配置、空/非字符串；合并副本；未配置品类返回 `None` |
| `tests/test_design.py` | 非 CASINO 四游戏与 golden **逐字节相同**；`store_poster=None` 等同不传参；三个 CASINO 小节标题/海报说明/主元素/玩法专属/量化/禁止/证据、33 行、8 轴反查 |
| `tests/test_prompt.py` | 模板含指向句与 `store-poster-motifs.json`；`EXPECTED_COUNTS` 仍为 19 个 / 73 处 |
| `tests/test_dispatcher.py` | dry-run blackjack 含小节、gomoku 不含；dry-run 零写入（output/state 均未创建） |

### P5 文档

`decisions/00` §23、`templates/PLACEHOLDERS.md`（D21 行）、`docs/输出与证据布局.md`（条件证据）、
`docs/整体设计.md`（数据流支路 + 不变量 15）、`current.md`、本报告。

## 三、验收（A：开发）

| # | 标准 | 结果 | 证据 |
|---|---|---|---|
| A1 | `pytest tests -q` 全绿、0 失败；新增用例数进报告 | **通过**：528 passed / 25 skipped / 182 subtests；新增 12 个测试函数（+31 subtest） | 本报告 §四；`tests/` |
| A2 | 非 CASINO 四游戏 `direction_block` 与 golden 逐字节相同 | **通过** | `tests/test_design.py::PromptBlockTests::test_direction_block_golden_non_casino`；`tests/fixtures/direction_block_golden/` |
| A3 | CASINO 三游戏方向块含完整小节、≤60 行、8 轴反查正确 | **通过**：33 行、8 轴一致 | 单测；`reports/D21-evidence/design-allocate-blackjack.json` |
| A4 | `prompt show` 19 个占位符 / 73 处、无缺失/未知 | **通过** | `reports/D21-evidence/prompt-show.json` |
| A5 | dry-run：三个 CASINO 含小节、gomoku 不含；零写入 | **通过** | `reports/D21-evidence/dry-run-{blackjack,slots,teen-patti,gomoku}.json`；`prompt-{blackjack,gomoku}.md` |
| A6 | 非法 `store_poster` 加载期报错，不消耗 LRU/日名额 | **通过** | `tests/test_registry.py::LoadTests::test_invalid_store_poster_schemas` |
| A7 | P5 文档全部同步 | **通过** | git diff |
| A8 | 未触及 Icon / `design-pools.json` / identity schema / pipeline | **通过** | git diff 范围审查（见 §六） |

补充证据说明：

- `design allocate --game blackjack` 输出 `direction_block` 33 行、含小节、可被 `_ids_from_prompt` 解析。
- `prompt render --stdout --game blackjack` 第 40 行起为小节；`gomoku` 渲染结果不含该小节（仅保留模板
  通用指向句与 schema 说明，属预期）。

## 四、测试输出

```text
$ /opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests -q
528 passed, 25 skipped, 182 subtests passed in 53.05s
```

新增用例明细：

- `test_registry.py`：`test_real_registry_store_poster`、`test_invalid_store_poster_schemas`（21 subtest）、
  `test_store_motifs_require_store_poster_category`、`test_invalid_store_motifs`（3 subtest）、
  `test_store_motifs_merge_into_spec`、`test_store_poster_spec_none_without_category_config`
- `test_design.py`：`test_direction_block_explicit_none_matches_omitted`、
  `test_direction_block_golden_non_casino`（4 subtest）、`test_direction_block_casino_store_poster_section`（3 subtest）
- `test_prompt.py`：`test_real_template_store_poster_pointer`
- `test_dispatcher.py`：`test_blackjack_dry_run_includes_store_poster_section`、
  `test_gomoku_dry_run_excludes_store_poster_section`

## 五、dry-run 与渲染证据

| 文件 | 内容 |
|---|---|
| `reports/D21-evidence/prompt-show.json` | 19 占位符、总出现 73、missing/unknown 均空 |
| `reports/D21-evidence/dry-run-*.json` | 四个游戏 dry-run 成功（exit 0），输出根与状态目录零写入 |
| `reports/D21-evidence/design-allocate-blackjack.json` | 33 行设计块、含「商店图品类元素」 |
| `reports/D21-evidence/prompt-blackjack.md` | 完整渲染提示词；第 40–50 行为该小节 |
| `reports/D21-evidence/prompt-gomoku.md` | 完整渲染提示词；无该小节 |

## 六、改动文件

- `registry.json`
- `pi_factory/registry.py`
- `pi_factory/design.py`
- `pi_factory/prompt.py`
- `pi_factory/dispatcher.py`
- `templates/交付ZIP生产Prompt-v3.md`
- `templates/PLACEHOLDERS.md`
- `decisions/00-生产约束清单.md`
- `docs/输出与证据布局.md`
- `docs/整体设计.md`
- `current.md`
- `tests/test_registry.py`、`tests/test_design.py`、`tests/test_prompt.py`、`tests/test_dispatcher.py`
- `tests/fixtures/direction_block_golden/*.txt`（新增）
- `reports/D21-CASINO商店图元素强化.md`、`reports/D21-evidence/*`（新增）

未改动：`design-pools.json`、`design-identity.json` schema、`pipeline/`、模板 §6.3 Icon 规则。

## 七、生产验收（B）

待用户在控制台触发一次真实 CASINO 任务后逐项核对：

| # | 标准 | 状态 |
|---|---|---|
| B1 | 五张 1024×500 PNG，原有交付检查照常通过 | 待生产 |
| B2 | 每张金币雨或筹码塔至少一个大面积出现 | 待生产 |
| B3 | 每张 ≥3 类元素；`motifCoverage ≥ 0.40`；`screenshotCoverage ∈ [0.30, 0.55]`；`coreAreaOccluded=false` | 待生产 |
| B4 | 截图真实运行画面原样贴入，无重绘/拉伸 | 待生产 |
| B5 | 五张主元素组合与构图互不相同，符合海报版式 | 待生产 |
| B6 | 金币/筹码按分配风格族与配色绘制 | 待生产 |
| B7 | 无真实货币符号/纸币/真钱暗示/真实品牌；`compliance` 四项 false | 待生产 |
| B8 | `store-poster-motifs.json` 字段完整、数值与图片一致；`reports/02` 有逐张自查 | 待生产 |
| B9 | Icon 按原规则产出，未强制加入赌场元素 | 待生产 |

## 八、风险与回退

- **生图成本上升**：每任务预计多 5–10 张素材，由 `costs.py` 照常统计；报告后续补实测增量。
  若超预期，可改为“复用 2–3 套生成层再重新组合”。
- **元素遮挡玩法**：靠面积比上限、核心区不遮挡、截图原样贴入三条约束；B4 不通过时优先下调
  `motif_min`，不放宽截图规则。
- **风格冲突**：规则要求按风格族配色绘制；不理想时只改 `registry.json` 参数/文案，不改代码。
- **回退**：删除 `categories.CASINO.store_poster` 与三个 `store_motifs`，设计块自动恢复原样；
  模板三处改动条件触发，可保留。golden 可作为回退后的逐字节校验基线。
