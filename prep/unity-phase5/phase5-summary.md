# D26 · Phase 5 执行记录（文档回填与回归）

> 日期：2026-10-27｜状态：**完成**
> 依据：[`docs/D26-Unity引擎接入基线.md`](../../docs/D26-Unity引擎接入基线.md) §8–§11
> 正式报告：[`reports/D26-Unity引擎接入.md`](../../reports/D26-Unity引擎接入.md)

## 1. 完成内容

| 文件 | 变更 |
|---|---|
| `decisions/00-生产约束清单.md` §27 | Phase 1–5 完成状态；Phase 4 任务/哈希；Phase 4 两项项目级 Editor 补齐；Phase 5 文档回填；Phase 6 待实施 |
| `docs/D26-Unity引擎接入基线.md` | v1.14；Phase 5 完成；报告已写；Phase 6 待实施；公共骨架上收结论 |
| `README.md` | 顶部状态、当前阶段、D26 段落同步到 Phase 4/5 |
| `AGENTS.md` | 项目说明、D26 文档索引、Unity pipeline 状态同步 |
| `docs/整体设计.md` | 顶部状态、Unity 数据流、不变量 20、组件状态、文档索引同步 |
| `docs/输出与证据布局.md` | Phase 4 完成；新增「Unity 任务差异（Phase 4 已验证）」 |
| `docs/控制台设计.md` | v1.9；Phase 4/5 状态；v1.7 的 Phase 4 措辞更新 |
| `docs/开发前准备-TODO.md` | 状态更新到 Phase 1–5 完成、Phase 6 待实施 |
| `pipeline/README.md` | Unity 脚本已为生产执行者；Phase 4/5 状态 |
| `docs/D26-Unity引擎接入Phase4实施方案.md` | v1.1，标记已执行 |
| `current.md` | 当前阶段、最近完成、下一步、测试记录同步 |
| `reports/D26-Unity引擎接入.md` | 新增正式报告（Phase 0–5 结论、证据、边界、风险） |

Phase 5 本身未改生产代码、模板、pipeline、Editor、配置或 Phase 4 交付产物；Phase 5 后审查修复
`0f8a7f1`/`8df5102`/`88665d5` 修改了 `verify-bundle` 与 `environment`（Phase 4 交付物未变），当时全量为
877 passed / 35 skipped / 384 subtests；2026-10-27 证据落盘修复后为 878 passed / 35 skipped /
384 subtests，当前 pipeline SHA `30ba67e4…`，见 `regression-final.txt`。

## 2. 回归

| 检查 | 结果 | 证据 |
|---|---|---|
| Unity preflight | **46/46**，failed=[] | `preflight-unity.json` |
| Cocos preflight | **42/42**，failed=[] | `preflight-cocos.json` |
| 全量 pytest | Phase 5 当时 **876 passed / 35 skipped / 381 subtests**（112.44 s）；Phase 5 后审查修复后 **877 passed / 35 skipped / 384 subtests**；2026-10-27 证据落盘修复后 **878 passed / 35 skipped / 384 subtests** | `regression.txt`、`regression-final.txt` |
| Cocos dry-run | `ok=true`、`engine=cocos`、`zip_name=blackjack…zip`（无 `-unity`）、任务目录未创建 | `dry-run-cocos.json` |
| 基线 SHA | Phase 5 当时与 Phase 4 前一致（diff 0 行）；Phase 5 后审查修复更新为 `30f82a08…`；2026-10-27 证据落盘修复后当前为 `30ba67e4…` | `hashes.txt`、`hashes-diff.txt`、`regression-final.txt` |
| 文档状态扫描 | 0 条遗留 Phase 4/5 待实施表述（排除 Phase 3 历史方案） | `docs-consistency.txt` |
| git whitespace | `git diff --check` 无输出 | `git-diff-check.txt` |

## 3. 未改/边界

- 公共 pipeline/Editor/模板未改；Phase 4 的 launcher activity 重注入与 Strip Engine Code 仍在项目内。
- Phase 5 评估：暂不上收公共骨架，列入 Phase 6/后续；需要独立变更与回归。
- 只覆盖 `gomoku` / STRATEGY / LANDSCAPE；其它品类/方向未验证。
- 2026-10-27 修复轮已提交 `bfed48a`；未 push。

## 4. 证据

- `prep/unity-phase5/{preflight-unity.json,preflight-cocos.json,dry-run-cocos.json,regression.txt,hashes.txt,hashes-diff.txt,docs-consistency.txt,git-diff-check.txt}`
- Phase 4 报告：`prep/unity-phase4/phase4-report.md`
- 正式报告：`reports/D26-Unity引擎接入.md`
