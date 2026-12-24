# 维护阶段：command-guard 命令护栏（2026-11-05）

> 后续加固（覆盖扩展、真实 pi E2E、dispatcher 工具级看门狗）见
> [`reports/2026-11-05-维护阶段-工具看门狗与护栏加固.md`](2026-11-05-维护阶段-工具看门狗与护栏加固.md)。
> 长构建超时基线见
> [`reports/2026-11-05-维护阶段-长构建超时基线.md`](2026-11-05-维护阶段-长构建超时基线.md)。


## 1. 背景

2026-11-04 的常规任务 `puzzleqzdfz49yqfcq` 在排查游戏 native crash 时执行了
`find ~/Library -name "libcocos.so" ...`。该命令 6 小时未返回，触发 dispatcher wall 超时
（`DISPATCHER_TIMEOUT`），整次 attempt 失败，且没有可复用的 `production-result.json`。
证据见 `reports/D32-evidence/phase5/switch/regular-failed-notes.md`。

根因有两点：

1. **提示词缺少检索边界**：dispatcher 以 `--no-context-files` 启动 pi，全局/项目 `AGENTS.md`
   不进入上下文；任务提示词只给了路径，没有禁止家目录宽泛检索。
2. **bash 默认无超时**：pi 的 bash 工具 `timeout` 可选且无默认值，单条命令可以无限挂起；
   dispatcher 的 idle 超时只告警不杀（45m），wall 上限 6h。

## 2. 变更

### 2.1 提示词硬约束

`templates/交付ZIP生产Prompt-v3.md` 与 `templates/交付ZIP生产Prompt-v3-unity.md` 的
“目录约定”增加「检索边界（硬约束）」：只允许在任务输出目录、生产工程目录与提示词给出的
工具链绝对路径内检索；禁止 `find ~`、`find ~/Library`、`grep -r ~/...`、`rg ~/workspace`、
`du ~`、`find /` 等宽泛递归检索；检索需限定目录并加 `-maxdepth`，bash 命令需显式设置超时。
占位符数量不变（Cocos 19 / 73、Unity 18 / 94）；Cocos 模板字节锁更新为 `d4fd1c4c…`。

### 2.2 新扩展 `agent/extensions/command-guard/`

- `index.js`：监听 pi `tool_call` 事件。
  - 命中 `find` / `grep -r|-R` / `rg` / `du` / `tree` / `ls -R`，且搜索根为家目录、
    `~/Library`、`~/Documents`、`~/Downloads`、`~/Desktop`、`~/Movies`、`~/Music`、
    `~/Pictures`、`~/Public`、`~/.Trash`、`~/.cache`、`~/workspace` 根、`/`、`/Users`、
    `/System`、`/Volumes` 时，返回 `{block: true, reason}`。
  - 允许具体工具链子目录（例如 `find ~/Library/Android/sdk -name aapt2`）。
  - pi 内置 `find` / `grep` 工具的 `path` 命中上述根时同样阻断。
  - 未显式设置 `timeout` 的 bash 命令注入默认 **3600 秒**；`PI_BASH_DEFAULT_TIMEOUT_SECONDS`
    可覆盖，设为 `0` 关闭注入。
- `package.json`（ESM）与 `README.md`。
- `tests/test_command_guard.py`：23 例，覆盖阻断、放行、引号/`$HOME`/`cd` 组合、内置工具路径
  与超时注入。

### 2.3 接入

- `config/environment.json` 新增 `extensions.command_guard`。
- `pi_factory/dispatcher.py` 的 `EXTENSION_KEYS` 增加 `command_guard`，`build_pi_argv` 会追加
  `-e .../command-guard/index.js`。
- `tests/test_dispatcher.py` / `tests/test_preflight.py` / `tests/test_agent_runtime.py` 同步夹具与
  RPC 冒烟扩展列表。
- 重新生成 `agent/MANIFEST.sha256`：**7,773 行** /
  SHA `f20499406c122bdd160c0c985916e5e993ba5f6253ab8ca9f7a638abcc1cfe4b`；
  `config/environment.json` 的 `pi.manifest_sha256` 同步。

## 3. 验证

| 项 | 结果 |
|---|---|
| `pytest tests pipeline -q` | **1121 passed / 41 skipped / 452 subtests**（最终工作树；基线 1097） |
| `tests/test_command_guard.py` | **23 passed** |
| `preflight`（默认 Cocos） | **63/63 全绿**（新增 `extension.command_guard`） |
| `preflight --engine unity` | **73/73 全绿** |
| RPC 冒烟 | 4 个扩展加载成功，无 `extension_error` |
| `node --check` | `index.js` 语法通过 |

证据目录：

- `reports/2026-11-05-维护阶段-command-guard-evidence/`（`preflight-cocos.json`、
  `preflight-unity.json`、`test-command-guard.txt`、`pytest-final.txt`）。
- `prep/scratch/maintenance-baseline/`（`pytest.txt` 基线、`pytest-after-guard.txt` 等临时产物）。

## 4. 边界与后续

- 规则是**软/硬双保险**：提示词说明边界，扩展在工具调用层阻断；不会阻断任务输出目录、
  `~/Library/Android/sdk` 等具体工具链路径。
- 默认超时只作用于**未显式设置 timeout** 的 bash 命令；agent 仍可按需设置更长超时。
- 未改动 Cocos/Unity pipeline、交付合同、任务选择、成本与证据 schema。
- 后续观察：真实生产任务若触发阻断，pi 事件流中会出现带 `command-guard` 原因的 tool result；
  下一次真实任务后抽查 `evidence/pi-events.jsonl` 即可确认护栏是否生效。
