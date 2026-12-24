# D12 报告 · 公共脚本迁入 pi 仓库（`pipeline/`，v1.2.1）

- 日期：2026-10-14 ｜ 范围：公共脚本三件套迁移、升 v1.2.1、锚点/文档/约束同步、a-to-b 旧副本删除
- 锚点：`pipeline/cocos_android_pipeline.py` **v1.2.1**，sha256
  `465e3bbaca02df23578bc7c100abb55f3c8fbbcbe65e23278d1b96cfd740b9b0`
- pi 侧提交：`ceaf662`（迁移 + 锚点 + 看板）+ `792c814`/`e3c89ba`（提交号回填）+ `4e4766f`（文档同步：README/整体设计/约束清单/AGENTS/PLACEHOLDERS/准备 TODO + 本报告），已推送 `origin/main`
- a-to-b 侧提交：`4cd3e66`（删除 `bundle/py/` 三文件；该仓库**无远端**，仅本地提交）

## 一、目标与结论

公共脚本原寄居 `a-to-b/bundle/py/`（外部仓库、无远端、工作树另有大量无关改动，管理不便）。
本次**真迁移**至本仓库仓库根 `pipeline/`，pi 成为唯一来源与唯一锚点；a-to-b 旧副本删除。
结论：迁移完成、验证全绿、两端提交就绪。

## 二、迁移清单

| 项 | 内容 |
|---|---|
| 迁入 | `pipeline/cocos_android_pipeline.py`（保留 100755）+ `test_cocos_android_pipeline.py`（17 例）+ `README.md` |
| 迁出 | `a-to-b/bundle/py/` 三文件删除（`4cd3e66`，−1532 行）；a-to-b 历史交付证据按脚本 SHA 锚定，不受影响 |
| 版本 | v1.2.0 → **v1.2.1**（= v1.2.0 + badging 最低 SDK 键名两代兼容） |
| 差异 | 相对源**仅版本相关改动**（脚本 docstring 变更记录 + 版本常量；README 两处）；单测逐字一致 |

## 三、v1.2.1 修复内容（携带自 D11 补丁）

`aapt2 dump badging` 的最低 SDK 行存在**两代键名**：build-tools 35 前 `sdkVersion:'23'`、
起 `minSdkVersion:'23'`（AOSP 改名提交 `d228691`，Bug 292216817；`android-14.0.0_r1` 仍为旧键名、
`android-15.0.0_r1` 已改）。原实现只认新键名，只装旧 build-tools 的环境会在**终检**
误报 `minSdkVersion 应为 23，实际 None` 并硬失败。

修复：`badging_value()` 新增"新键名未命中时回退旧键名"（+4 行；断言、期望值、错误文案均未动）。
**先红后绿**：新用例（假 aapt2 桩，覆盖 `34.0.0` 旧键名 / `35.0.0` 新键名 / 值不符仍拒 / 双键缺失仍拒）
在修复前以 `应为 23，实际 None` 失败，修复后全绿；单测 16→17。

## 四、锚点与文档同步

- `config/environment.json`：`pipeline.path` → `pipeline/cocos_android_pipeline.py`；`version`=1.2.1；
  `sha256`=`465e3bba…`；废除无消费方的外部 `repo`/`repo_head` 键。
- `decisions/00`：§19 增「位置」条；§15 基线版本更新；§14 说明 `pipeline/` 为独立 CLI（不属 `pi_factory` 包）。
- `docs/整体设计.md`：组件行、预检项数（→32）、§6 版本锚点、报告索引；`AGENTS.md`：目录约定 + 顶层包例外；
  `README.md`：目录说明 + 当前阶段；`templates/PLACEHOLDERS.md`：D12 行；`docs/开发前准备-TODO.md`：附注；
  `pi_factory/preflight.py`：注释；`current.md`：看板。
- 提示词 `{{公共脚本路径}}` 由 `pi_factory/prompt.py` 从配置注入 → **模板与占位符集合（17 个 / 70 处）零改动**。

## 五、验证

| 项 | 结果 | 证据 |
|---|---|---|
| 迁移一致性 | 逐文件 diff 仅版本相关改动；单测逐字一致 | `prep/scratch/D12-迁移/00-迁移验证.txt` |
| 单测 | `pipeline/` **17/17 OK**；`--version` = 1.2.1 | 同上 |
| 真实预检 | **32/32**（`pipeline.path`/`sha256`/`version`/`contract` 四项均过新锚点） | 同上 |
| pi 全量 | **287 例 OK** | 同上 |
| 提交后复核 | 预检 32/32、工作树干净 | 同上 |
| 残留审计 | 活配置/代码零旧路径；仅历史文档保留原记录 | 同上 |

## 六、不做 / 遗留

- 历史文档不回写：`reports/D11-*.md`、`docs/开发前准备-TODO.md` 正文、`decisions/00` 的 D 系列变更注记
  （保留当时事实；本次以附注/新条目方式更新）。
- 提示词模板本身未改（无需改）；`fusion_script_dir`（`a-to-b/shell_cocos_core` 融合脚本）不在本次范围。
- 后续：下一次真实生产即 D11 标准 + v1.2.1（`pipeline/`）的端到端验证。
