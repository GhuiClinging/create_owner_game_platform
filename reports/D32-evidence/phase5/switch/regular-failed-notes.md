# 切换后常规任务 1：超时失败（任务级工具挂起）

- 任务：`puzzleqzdfz49yqfcq`（puzzle / portrait，默认自动选择）
- 时间：2026-11-04 23:46:19 → 2026-11-05 05:46:21（6h wall）
- 结果：`DISPATCHER_TIMEOUT`（`pi exceeded wall timeout after 21600.195s`）
- `agent_runtime`：`source=repo`、`bin=/Users/openclaw/workspace/pi/bin/pi`、
  `manifest_sha256=00fd244f…`、`version=0.86.1`
- 失败原因：最后一条事件是 `tool_execution_start`，命令为
  `find ~/Library -name "libcocos.so" ...`；该命令 6h 未返回，期间只有 dispatcher idle 告警。
  这是 agent 在排查游戏 native crash 时执行了家目录宽泛检索（AGENTS.md 明确禁止），
  **不是运行时/扩展加载失败**。`extension_error=0`。
- 产物：`acceptance.apk` 18,772,958 B 已生成，但无 `production-result.json`、无外层 ZIP；
  未完成打包/复验。
- 处理：不复用该任务（native crash + 宽泛检索已偏离收尾）；另起一次常规任务
  `--game teen-patti` 验证生产配置。失败证据保留在本目录。
