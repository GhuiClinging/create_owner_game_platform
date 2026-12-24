# D9 报告 · 注册新游戏 `gold-miner`（黄金矿工，ARCADE / LANDSCAPE）与参考图归档

- 日期：2026-10-13
- 范围：把**黄金矿工**加入游戏注册表（`registry.json`），并把它的大厅参考图目录从 1 张扩到 10 张；
  同步 `identity.GAME_TOKENS`、冻结约束、设计文档与真实注册表测试断言。
- 依据：`decisions/00-生产约束清单.md` §6、`docs/包名模块设计.md` §1 / §11；
  取值（类别/方向、数组位置、参考图命名、入库方式）均经用户审核确认。
- 结论：**通过**（`registry show` 7 款、`pick --dry-run` 零副作用、全量 237 例 OK、`preflight` 29/29 全绿）
- 提交：`fa4f9a8`（已推送 `origin/main`）

## 一、变更内容

| 文件 / 位置 | 改动 |
|---|---|
| `registry.json` | `games` 数组在 `teen-patti` 之后插入 `gold-miner`（`ARCADE` / `LANDSCAPE` + 玩法描述 + 参考图目录）；`deferred_categories` 移除已激活的 `ARCADE`；`updated_at` / `frozen_at` → `2026-10-13` |
| `pi_factory/identity.py` | `GAME_TOKENS` 增 `"gold-miner": "goldminer"` |
| `tests/test_registry.py` | `RealRegistryTests` 的 id 列表断言 → 7 项；补 `categories["ARCADE"] == "LANDSCAPE"` 断言 |
| `decisions/00-生产约束清单.md` | §6 标题 `6 款`→`7 款`；表中插入 `gold-miner / ARCADE / LANDSCAPE`；补新增说明与"ARCADE 已激活"口径 |
| `docs/包名模块设计.md` | §1 玩法词清单加 `goldminer`；§9 游戏映射行补记；§11 补修订记录一行 |
| `docs/整体设计.md` | 版本行、`preflight` 项（28→29）、注册表组件状态、`reports/` 索引（加 D9）回填 |
| `docs/开发前准备-TODO.md` | 附"正式开发阶段"状态注补 D9 |
| `README.md` | "当前阶段"段补注册结论 |
| `current.md` | 看板更新（进行中 / 最近完成 / 测试记录 / 关键决策变更），并裁剪超出约 10 条的旧条目 |
| 参考图库（仓库外） | `…/reference-images/lobby/gold-miner/`：**移动**入库 9 张新图（`02`–`10`），保留原图 `01-lobby-reference.png` |

注册条目（最终值）：

```json
{
  "id": "gold-miner",
  "name_en": "Gold Miner",
  "name_zh": "黄金矿工",
  "category": "ARCADE",
  "orientation": "LANDSCAPE",
  "gameplay": "黄金矿工（Gold Miner）：摆动钩爪/钻头抓取金矿、宝石与道具，在限时内达成关卡目标金额，含炸药、幸运草等消耗品与逐关难度递增（街机式采矿过关）。",
  "reference_dir": "/Users/openclaw/Library/LinkCatLocalGameFactory/reference-images/lobby/gold-miner"
}
```

## 二、关键取值与理由

| 决策点 | 取值 | 理由 |
|---|---|---|
| 类别 / 方向 | `ARCADE` / `LANDSCAPE` | `categories` 已声明 `ARCADE → LANDSCAPE`，与 1024×600 横屏参考图一致；`CASUAL` 在冻结映射里是 `PORTRAIT`，会与参考图冲突（模板 §2.2 判冲突）；顺带激活此前"保留但无游戏"的 ARCADE |
| 数组位置 | `teen-patti` 之后 | 保持"按类别分组"的数组序（CASINO×3 → ARCADE → CARD → STRATEGY → PUZZLE），且 `games[-1]` 仍是 `puzzle`（PORTRAIT），只需改一处断言 |
| 任务编号前缀 | `goldminer` | `registry.task_prefix` 去连字符；符合 `^[a-z0-9]+$` |
| 玩法词 | `goldminer` | 与 `id` 一致的合法写法；长度 9，与最紧的 `blackjack`/`teenpatti` 同级 |
| 参考图命名 | `<序号>-<方向>-<kebab>.png` | 沿用 `slots/` 既有约定；两位序号决定"未用优先"的字典序，`01` 最先被选中 |
| 入库方式 | 9 张**移动**（原图保留原名） | 用户确认；`output/game_lobby_references/` 已清空并删除，避免两份副本 |

> **注册新游戏必须同时改 `identity.GAME_TOKENS`**：该表是硬编码白名单，缺失时 `identity prepare`
> 直接抛 `IDENTITY_UNKNOWN_GAME`（不消耗候选、不建任务目录）。

## 三、包名长度预算核验

玩法词段长 = `len(玩法词) + 5` = **14**；末段上限 = `min(12, 40 − (首段 + 中间词 + 玩法词段 + 连接点))`：

| 组合 | 3 段最长 | 4 段最长（最紧 `iodev.android`） |
|---|---|---|
| `goldminer` | 33 | **40（末段上限 11）** |

与 `blackjack` / `teenpatti` 完全同档，**未触碰** 40 字符上限与末段 ≥ 8 的下限；
模块加载期 `_assert_generation_budget()` 覆盖新玩法词（违反即 import 时报错，不静默降级）。

## 四、验证证据（当前环境实测）

| 项目 | 命令 | 结果 |
|---|---|---|
| 注册表内容 | `python3 -m pi_factory.registry show` | 7 款；`gold-miner ARCADE LANDSCAPE refs=10`；`deferred_categories` 仅剩 `CASUAL` |
| 选择路径（只读） | `python3 -m pi_factory.registry pick --game gold-miner --dry-run` | 编号 `goldmineron9d3cwz0lxq`（前缀 `goldminer`）；选中 `01-lobby-reference.png`；`state/registry-usage.json` 与 `state/reference-usage.json` **未改动**（零副作用） |
| 全量单测 | `python3 -m unittest discover -s tests -t .` | `Ran 237 tests … OK` |
| 跑前预检 | `python3 -m pi_factory.dispatcher preflight` | `ok=true, checks=29, failed=0`（新增 `reference.gold-miner` 通过） |
| 参考图库 | `ls /Users/openclaw/Library/LinkCatLocalGameFactory/reference-images/lobby/gold-miner` | 10 个文件，权限 `644` |

## 五、未做 / 后续

- **未**产生真实生产任务：`gold-miner` 尚未跑过端到端（当前仅 `blackjack` 有生产记录），
  下次 `dispatcher run` 会按 LRU 正常轮换到它。
- **未**改 `dispatcher.py` / `preflight.py` / `templates/` / `config/environment.json`（本变更不需要）。
- **未**改 `reports/`、`prep/` 中"6 款"的历史陈述——那是各阶段当时的快照，保留原貌；
  仅回填 `docs/开发前准备-TODO.md` 附注、`README.md` 当前阶段、`docs/整体设计.md` 版本行这类
  "描述当前态"的位置。
- `state/identity.sqlite` 零迁移（新玩法词只在生成时参与拼装）。
