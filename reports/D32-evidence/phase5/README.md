# D32 阶段 5 证据

> 状态：**试点已通过（2026-11-04，`teenpattiflegx2fmb5cy`）**。迁移、清单重生成、预检、RPC 冒烟与
> 真实 Cocos 试点均完成；生产切换、常规任务与回滚演练待执行。

## 当前证据

| 文件 | 内容 |
|---|---|
| `environment.txt` | 时间、分支、HEAD、Python/Node/pi、清单行数与 SHA |
| `git-status.txt` | 提交、status、扩展文件数、`pi-extensions` 是否残留、清单校验 |
| `pilot/pilot-config.json` | 试点配置（worktree 绝对路径，无凭据） |
| `pilot/preflight-cocos.json` | 试点预检：Cocos 59 项全绿 |
| `pilot/fingerprint.json` | 试点配置指纹：`source=repo`、新清单 SHA |
| `rpc-smoke/rpc-summary.json` | 三扩展 RPC 冒烟：5 命令、无 extension_error |
| `rpc-smoke/rpc-stderr.log` | RPC 冒烟 stderr |

## 试点证据

| 文件 | 内容 |
|---|---|
| `pilot/dispatcher-stdout.json` | 试点 dispatcher 机器 JSON：`status=success`、`source=repo` |
| `pilot/waiter.log` / `STARTED` / `DONE` | 试点等待、启动与完成记录（21:39:58 → 23:31:58，exit 0） |
| `pilot/run-summary-agent-runtime.json` | 试点 `agent_runtime`：`source=repo`、新清单 SHA |
| `pilot/pilot-summary.json` | 任务、包名、耗时、ZIP/APK SHA、事件计数、成本 |
| `pilot/production-result.json` | 试点任务结果：`status=success` |
| `pilot/zip-sha256.txt` | 外层 ZIP / bundle.zip / acceptance.apk SHA-256 |
| `pilot/verify-bundle.txt` | `verify-bundle` 与 `verify-bundle --rebuild` 通过证据 |
| `pilot/events-summary.json` | `agent_start=2`、`agent_settled=1`、`tool_execution_start=381`、`extension_error=0` |
| `pilot/cost-summary.json` | 试点成本：$1.32；`image_unpriced=1`（与历史任务同量级） |
| `pilot/preflight-after.json` | 试点后预检：Cocos 59 项全绿 |

## 切换证据

| 文件 | 内容 |
|---|---|
| `switch/preflight-cocos.json` / `preflight-unity.json` | 主 checkout 切换分支预检：Cocos 59 / Unity 69 全绿 |
| `switch/fingerprint.json` | 切换分支指纹：`source=repo`、主 `bin/pi`、新清单 SHA |
| `switch/post-merge-preflight-cocos.json` | 合入 `main` 后预检：59 项全绿 |
| `switch/post-merge-fingerprint.json` | 合入后指纹：`source=repo` |
| `final-preflight-cocos.json` / `final-preflight-unity.json` | 最终合并后预检：Cocos 59 / Unity 69 全绿 |
| `final-unit-tests.txt` | 最终 main checkout 全量测试：891 tests OK（38 skipped） |
| `fresh-clone.log` / `fresh-clone-bin-pi-version.txt` | 新克隆 `bin/pi --version = 0.86.1`、清单 SHA 新值 |

## 回滚证据

| 文件 | 内容 |
|---|---|
| `rollback/fingerprint-system-pi.json` | 显式系统 pi：`source=explicit`、`manifest_sha256=null` |
| `rollback/preflight-system-pi.json` | 显式系统 pi：59 项 ok、`agent_runtime.manifest` skipped（warn） |
| `rollback/preflight-config-fallback.json` | 去掉 `pi.runtime`：`source=path`、manifest skipped（warn） |

## 常规任务证据

| 文件 | 内容 |
|---|---|
| `switch/regular-failed-*` | 常规任务 1 `puzzleqzdfz49yqfcq`：6h wall 超时；最后事件 `find ~/Library` 挂起；`source=repo`、`extension_error=0`；无 production-result |
| `switch/regular2-*` | 常规任务 2 `teenpattie7tdrjnwtnaa`：成功；`source=repo`；ZIP 22,075,076 B / `9d19fe95…`；复验两次通过；`extension_error=0`；成本 $1.47 |
| `fresh-clone.log` / `fresh-clone-bin-pi-version.txt` | 新克隆 `bin/pi --version = 0.86.1`；清单 SHA 新值；仅需 Node |
