# 维护阶段：command-guard 诊断路径误伤（2026-11-06）

> 范围：只修 command-guard 对合法诊断路径的误阻断；不改 dispatcher、模板、agent 运行时、
> pipeline 或控制台。对应问题 5。
> 证据目录：`reports/2026-11-06-维护阶段-command-guard诊断路径误伤-evidence/`

## 1. 问题

`command-guard` 按“禁止根是否出现”阻断检索，`~/Library` 整个根在禁止列表中。以下合法诊断
形式会被直接阻断：

```bash
find ~/Library -maxdepth 3 -name "*.log"
find ~/Library -maxdepth 4 -iname "*licens*"
```

agent 可以改用精确子路径继续，但也可能因为被阻断而放弃排查、提前判定任务失败。

需要澄清：`find ~/Library/Logs/Unity ...`、`find ~/Library/Android/sdk ...` 这类精确子路径
**本来就不会被阻断**；本次修的是“从 `~/Library` 根开始、但带明确深度上限”的命令形式。

## 2. 根因

### 2.1 已确认：根目录粒度 + 不看 maxdepth

- `forbiddenRoots()` 把 `${home}/Library` 作为禁止根；
- `rootPattern()` 只判断根后是否为空白/分隔符/结束，不判断后续是否有 `-maxdepth`；
- `forbiddenRootInCommand()` 只做 `isBroadRead()` + 根匹配，`-maxdepth` 不参与决策。

因此 `find ~/Library -maxdepth 3 ...` 被当成 `find ~/Library ...` 整根扫描。Node 直接调用
`evaluateToolCall()` 的结果见 `guard-probe.txt`：

| 命令 | 结果 |
|---|---|
| `find ~/Library -name "*.log"` | block |
| `find ~/Library -maxdepth 3 -name "*.log"` | **allow（修复后）** |
| `find ~/Library -maxdepth 4 -name "*.log"` | block |
| `find ~/Library/Logs/Unity -name "*.log"` | allow |
| `find ~/Library/Logs/Unity -maxdepth 2 -type f` | allow |

### 2.2 已确认：整行注释里的 `find` / `~` 造成额外误伤

在 `output/26-11-05/teenpattiypmv0eew4clr/evidence/pi-events.jsonl` 第 53673–53676 行，
一次 `python3 - <<'PY'` 图像分析命令被阻断，原因文本是“检测到对 `/Users/openclaw` 的宽泛检索”。
该命令实际没有执行 `find`：

- Python 注释中的 `# find columns ...`、`# find the teal ...` 被 `SEARCH_PATTERNS` 当成命令；
- 注释中的 `teal ~ (51,225,196)` 被 `normalizeCommand()` 展开为 `/Users/openclaw`，
  随后被 `rootPattern(home)` 命中。

该任务最终仍产出了 `teenpattiypmv0eew4clr-unity.zip`（108 MB），所以这次没有直接导致失败，
但确实是一次真实的误阻断。

### 2.3 待验证

- `-maxdepth 3` 是否覆盖所有合法诊断：Unity 许可证日志通常在 `~/Library/Logs/Unity/<file>`，
  按层级是 3 层；未在本机核对具体文件，也未在慢机器压测。
- depth 3 扫描的实际耗时：未主动在真实家目录做基准；有 3600s 默认超时与 dispatcher 2h
  工具看门狗兜底。
- agent 是否真的会因该阻断放弃排查：当前 `output/`、`state/` 中只检索到上述一次 guard
  阻断记录，没有找到任务失败证据。

## 3. 变更

### 3.1 `~/Library` 有界只读 find 例外

`agent/extensions/command-guard/index.js` 新增：

- `MAX_BOUNDED_FIND_DEPTH = 3`；
- `isBoundedLibraryFind()`：单条 `find`、起点解析为 `${home}/Library`、显式
  `-maxdepth 0..3`、不含 `-exec` / `-execdir` / `-ok` / `-okdir` / `-delete` / `-L` / `-H`；
- `isBoundedLibraryFindCommand()`：只允许单条前台命令组；管道后仅允许
  `head` / `tail` / `grep` / `wc` / `sort` / `uniq` / `cut` / `tr`，且管道阶段本身
  不得命中宽泛检索（例如 `grep -r`）；后台 `&` 不放行；
- `forbiddenRootInCommand()` 在原有根匹配前检查该例外；其余命令继续走原逻辑。

只放行 `~/Library`，不扩大到 `~/Documents`、`~/Downloads`、`~/workspace` 或 `/`。
无 `-maxdepth` 的整根扫描（含原始 `find ~/Library -name libcocos.so` 事故命令）继续阻断。

### 3.2 整行注释不参与匹配

`stripCommentLines()` 在 `normalizeCommand()` 之后去掉整行 `#` 注释，再做
`isBroadRead()`、`rootPattern()` 与点段匹配。非注释行上的真实 `find ~/Library` 仍会阻断；
`CODE_WALK_PATTERN` 对非注释行的 `os.walk` 仍然生效。

### 3.3 阻断文案

`blockedReason()` 对 `~/Library` 给出精确的可执行提示：

- 单条只读 `find` + `-maxdepth 3` 以内；
- 更推荐 `find ~/Library/Logs/Unity -maxdepth 2 ...`；
- 含 `-exec`/`-delete` 或与其他命令串联仍会阻断。

## 4. 验证

| 项 | 结果 |
|---|---|
| `node --check agent/extensions/command-guard/index.js` | 通过 |
| `tests/test_command_guard.py` + `tests/test_command_guard_e2e.py` | **95 passed / 4 subtests**（单测 88 + E2E 7） |
| `pytest tests pipeline -q` | **1242 passed / 45 skipped / 478 subtests** |
| `preflight --engine cocos` | **63/63 ok**，退出 0 |
| `preflight --engine unity` | **73/73 ok**，退出 0 |
| `run --game slots --dry-run --engine cocos` | 退出 0、`ok=true` |
| `agent/MANIFEST.sha256` | **7,773 行** / SHA `06bdae57…` |
| `config/environment.json` | `pi.manifest_sha256` 已同步 |
| 回放记录中的注释 heredoc 命令 | allow（修复前 block） |
| 原始 `find ~/Library -name "*.log"` | 仍 block |

证据：`guard-probe.txt`、`test-command-guard.txt`、`preflight-cocos.json`、`preflight-unity.json`、
`dry-run.json`。

## 5. 边界与后续

- 本例外只覆盖 `~/Library` 的单条只读 `find`；`grep -r ~/Library`、`mdfind -onlyin ~/Library`、
  `du ~/Library`、`tar/rsync/zip -r ~/Library` 等仍按原规则阻断。
- 行内注释、普通字符串中的 `find`、`bash -c` / `eval` 动态拼接仍可能误判或绕过；
  这是启发式护栏的既有边界，不承诺完整 shell 沙箱。
- 模板仍保持“优先具体子目录 + `-maxdepth`”的更严格检索边界；本次不放宽生产提示词。
- 未在真实生产任务中验证；部署后建议观察 `pi-stderr.log` 是否仍有 `command-guard` 误伤。
