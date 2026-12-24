# D4 报告 · `pi_factory/dispatcher.py`（任务编排与 pi 拉起）

- 日期：2026-10-12
- 范围：正式开发第四步 —— 串行锁、D1/D2/D3 编排、环境注入、拉起 pi、事件/证据落盘、兜底 watchdog、失败续跑
- 依据：`decisions/00-生产约束清单.md` §13（流程与调度约束）、§13b（dispatcher 定稿）、§8（pi 调用参数）、
  §11（输出与证据布局）；`prep/S1-冒烟报告.md`、`prep/S4-冒烟报告.md`
- 结论：**通过**（离线 72 例全绿，全套 **170 例 OK、0 skip**；真实 registry/environment/template 只读预检零写入；未做真实端到端生产，留 D5；含六轮 OCR review 修复，见 §七～§十二）
- 提交状态：**已提交并已推送**（`84a7317`，含六轮 OCR review 修复）

## 一、交付物

| 文件 | 说明 |
|---|---|
| `pi_factory/dispatcher.py` | 新增：`run` / `resume` 两个子命令与编排实现 |
| `tests/test_dispatcher.py` | 新增：72 个离线用例（stub pi + 临时世界；含六轮 review 修复用例） |
| `decisions/00-生产约束清单.md` | 新增 §13b（D4 定稿）；§11 系统侧文件补 `pi-stderr.log` |
| `docs/输出与证据布局.md` | 补 `pi-stderr.log` 行 |
| `docs/整体设计.md` | dispatcher 状态 ✅ + 数据流补充 |
| `prep/S4-冒烟报告.md` | 新增：`--session-id` 续会话冒烟 |
| `prep/scratch/d4-tests.txt`、`d4-dryrun.txt` | 证据（gitignored） |

## 二、设计落地（对照 §13b）

| 项 | 实现 |
|---|---|
| 串行锁 | `FactoryLock`：`fcntl.flock(LOCK_EX\|LOCK_NB)`；拿不到**立即失败**（`DISPATCHER_LOCKED`，退出码 3）；锁文件内容仅诊断（task_id/phase/pid/时间），无陈锁逻辑；进程退出内核自动释放 |
| 编排 | `dispatch_run`：`registry.pick` → `identity.prepare_identity` → `prompt.render_prompt` → 拉起 pi；全部复用 D1–D3，不重写规则 |
| pi 命令 | `build_pi_argv` 与 §8 逐字一致（`-p --mode json --provider/--model/--thinking --session-dir --session-id --name --approve --no-context-files --no-extensions -e ×3`，提示词为末参） |
| 环境注入 | `build_child_environment`：`JAVA_HOME`/`ANDROID_HOME`/`PATH` 取自 environment.json |
| 事件落盘 | 两个读线程按 **LF** 二进制切分，**原样字节**写 `pi-events.jsonl`；`stderr` 原样写 `pi-stderr.log`；边读边写（避免管道塞满卡住 pi） |
| 只读解析 | `EventScan`：`session` / `agent_settled(aborted)` / `message_end.stopReason` / `auto_retry_end` / `tool_execution_end` / `usage`；坏行只计数不中断 |
| 成功判定 | **不只看退出码**：`exit==0` ∧ `agent_settled` ∧ `aborted==false` ∧ `production-result.json.status=="success"` |
| 看门狗 | wall 默认 6h（`--timeout 0` 关闭）→ `SIGTERM`→宽限 30s→`SIGKILL`，记 `timed_out`/`kind`；idle 默认 45m（`--idle-timeout 0` 关闭）**只告警不杀**，告警写入 run-summary + stderr |
| 运行摘要 | `append_run_summary`：`runs[]` **追加式**；命令只记 argv 结构 + 提示词 `{sha256,bytes}`（不落全文）；含 env 路径、退出码、session、事件统计、超时、production-result 摘要、status、error |
| 续跑 | `dispatch_resume`：定位任务目录（`--day` 消歧）→ 校验 `prompt.md` 与会话文件（首行 header `id==任务编号`）→ 复用同一 `--session-id` 命令、**重发 prompt.md 原文** → 追加 runs[] |
| 退出码 | 0 成功 / 1 失败 / 2 用法错误 / 3 锁占用 |
| 错误码 | `DISPATCHER_LOCKED`、`DISPATCHER_PI_NOT_FOUND`、`DISPATCHER_PI_VERSION`、`DISPATCHER_PI_FAILED`、`DISPATCHER_TIMEOUT`、`DISPATCHER_NO_RESULT`、`DISPATCHER_NOT_SUCCESS`、`DISPATCHER_RESUME_NOT_FOUND`、`DISPATCHER_RESUME_STATE_INVALID`、`DISPATCHER_IO_ERROR`、`DISPATCHER_INTERNAL_ERROR` |
| 边界 | 不改写事件流、不改 pi 产物、不自动验收/上传/清理；`partial`/`blocked` 如实登记且退出码 1（待人工验收） |

## 三、测试记录（离线；证据 `prep/scratch/d4-tests.txt`）

命令：`/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m unittest discover -s tests -v`
结果：**Ran 170 tests — OK**（identity 21 + registry 35 + prompt 42 + **dispatcher 72**）。

| 分组 | 用例数 | 覆盖 |
|---|---|---|
| pi 命令/环境 | 2 | argv 与 §8 逐字一致；`JAVA_HOME`/`ANDROID_HOME`/`PATH` 注入 |
| 锁 | 2 | 非阻塞互斥、fail-fast（退出码 3）；持有者诊断；释放后可重取 |
| run | 11 | 成功（事件/诊断原样落盘 + run-summary + session_file）；摘要脱敏（提示词不落全文、sha256 一致）；aborted→失败；未 settled / 无 production-result→`NO_RESULT`；partial→非成功；wall 超时杀进程并记录；idle 告警不杀；锁占用不碰输出；`--dry-run` 零写入；pi 版本不符；非 UTF-8 配置→机器 JSON |
| 事件透传 | 1 | 字节级原样（CRLF、无尾 LF、坏行、JSON 内 U+2028 不误切）；解析计数正确 |
| resume | 5 | 追加 runs[] 且复用同一会话文件；缺任务目录；缺 prompt.md / 缺会话；多日目录消歧；拒绝越界任务编号 |
| 辅助 | 3 | 多日目录消歧；会话文件 header 匹配；production-result 容错解析 |
| review 修复 | 5 | OSError→机器 JSON（`DISPATCHER_IO_ERROR`）；负数超时→用法错误；版本前缀→精确；`--day` 格式校验；join 超时→`read_errors` 告警 |
| review 修复 2 | 18 | 缺 `aborted`→失败；`read_errors`→`evidence_failed`；stale production-result→非成功；锁先于预检；`_terminate_group` 回收；先 poll 后判超时；库层负数不秒杀；相对 `--pi-bin` 绝对化；summary 损坏不覆盖；版本带尾串/非零退出；缺键→`DISPATCHER_INTERNAL_ERROR`；NaN/inf 拒绝；flock errno；holder 写失败释放锁；软链逃逸拒绝；`game_id` 以 summary 为准；事件追加+偏移 |
| review 修复 3 | 10 | 读线程卡住改终止进程组（不 close 阻塞管道）；`_terminate_group` 用 `pid` + 有界 wait；sink 打不开不启动子进程；证据打不开文案 `failed to run pi`；summary 写失败保留本轮 entry（`summary_written`）；损坏 summary 启动 pi 前报 `DISPATCHER_IO_ERROR`；配置预检先于记账（`DISPATCHER_PI_FAILED`）；用法错误先于取锁（exit 2）；KeyboardInterrupt/SIGTERM 转机器 JSON；残差兜底用例改造 |
| review 修复 4 | 5 | 尾部事件不丢（join 先于 sink 关闭）；stubborn 进程组宽限后补 SIGKILL（不能靠 `proc.wait` 判定）；读线程写盘失败置 abort 立即终止 pi；预检强化（非空字符串 + `google_api_key_path` + `_app_spec`）；`pi_failed` message 附带真实原因；另修 macOS `killpg` EPERM 语义（清理不被炸） |
| review 修复 5 | 4 | `run_pi` 中断全覆盖（活动段 popen/读线程/看门狗转 interrupted；清理段 `_sigterm_deferred` 延迟 SIGTERM，清理不被半途打断）+ `proc=None` 守卫（红测暴露）；`_execute_pi` 中断兜底合成结果照常登记；idle 告警打印 OSError 只尽力（不再误判启动失败）；`resolve_pi_bin` PATH 分支绝对化 + 可执行校验 |
| review 修复 6 | 3 | 信号两层兜底：活动段 `_signals_as_interrupt`（SIGTERM/SIGINT → _Interrupted）+ 外层 `_signals_deferred` 覆盖边界与整个清理段（清理期 Ctrl-C/SIGTERM 一律延迟，避免孤儿 pi 与串行锁提前释放）；resume 的 prompt.md 按字节读取（保 `\r\n` 原文）且非 UTF-8 → `DISPATCHER_RESUME_STATE_INVALID`；`resolve_pi_bin` 改 `abspath`（不 resolve 符号链接，保 shim 的 argv[0] 分派） |

测试全程使用临时 `output/`、`state/`、registry、environment 与 stub `pi`，**仓库零副作用**；identity 触网部分统一打桩。

## 四、真实环境只读预检（证据 `prep/scratch/d4-dryrun.txt`）

| 项目 | 结果 |
|---|---|
| `resolve_pi_bin()` / `check_pi_version()` | ✅ `/opt/homebrew/bin/pi`，`0.86.1`（版本锁通过） |
| `run --dry-run`（真实 registry/environment/template，临时 output/state） | ✅ 选 `slots`、编号 `slots…`、参考图 `01-landscape-nebula-jackpots.png`、渲染 17537 字符 |
| 临时目录写入 | ✅ 零写入（dry-run 不记账、不建目录、不拉起 pi） |
| 仓库 `state/`、`output/` | ✅ 近 30 分钟无改动 |

## 五、S4 冒烟（`prep/S4-冒烟报告.md`）

`--session-dir` + `--session-id <任务编号>`：首次创建会话（header `id==任务编号`），再次调用**追加到同一会话文件**、不新建；
会话文件首行是 session header，可作 resume 存在性校验；会话文件 ≠ 事件流，成功判定仍走 `pi-events.jsonl`。

## 六、影响面与范围

- **受影响**：新增 `run`/`resume` 编排入口；`evidence/` 新增 `pi-stderr.log`（已同步布局文档）。
- **不受影响**：D1/D2/D3 模块与全部既有用例（98 例不回归）；错误码体系为新增独立族；模板、registry.json、environment.json 未改。
- **范围**：只实现 §13b 所列；未重写选/记/渲染/包名规则；未做自动验收/上传/清理；未做真实端到端生产。
- **未做（D5）**：集成联调 + 首次真实任务端到端试跑（人工验收）；真实续跑演练。
  > 后续：D5 已于 2026-10-13 完成并通过人工验收（含 6 段失败 resume 续跑演练与判定契约修正），
  > 见 `reports/D5-真实端到端首跑与验收.md`。
- **风险与缓解**：wall 6h 为兜底而非控制手段（pi 自身管理命令超时）；idle 只告警避免误杀 Cocos/Gradle 长静默期；续跑重发 prompt.md 原文（若 D5 观察到代理重做再另案讨论）。

## 七、OCR review 修复（2026-10-12）

外部 `ocr_review`（open-code-review v1.12.13 / openrouter · z-ai/glm-5.3）审查 `pi_factory/dispatcher.py`，
报 2 medium + 3 low，全部**先只读复现/定位、再补红测试、后修复**。

| # | 严重度 | 位置（修复前） | 根因 | 修复 |
|---|---|---|---|---|
| ① | medium | `main` except 链（:1181） | 只捕获 4 个自定义异常；`FactoryLock`/`Popen`/`prompt_path.read_text`/写摘要的 `OSError` 无人兜底 → traceback、stdout 无 JSON | `main` 增 `except OSError` → `DISPATCHER_IO_ERROR`（退出码 1） |
| ⑤ | medium | `--timeout`/`--idle-timeout`（:1117-1128） | `type=float` 不校验；负数被当"启用"，`elapsed>=负数` 恒真 → 首 tick 即 SIGKILL；idle 负数每 0.1s 刷告警 → `idle_warnings` 无界增长 | argparse 类型 `_non_negative_seconds`（`<0` → 用法错误退出码 2） |
| ② | low | `check_pi_version`（:306） | `startswith` 前缀匹配，`0.86.10` 误通过 | 取首个 token **精确相等** |
| ④ | low | `resolve_task_dir`（:997） | `--day` 未校验，绝对路径/`..` 经 `Path` 拼接逃逸输出根 | `DAY_DIR_PATTERN=^\d{2}-\d{2}-\d{2}$` 守卫，否则 `DISPATCHER_RESUME_STATE_INVALID`（退出码 2） |
| ③ | low | 读线程 `join`（:555-556） | join 超时后 `with` 关闭 sink，读线程仍可能写 → 静默丢字节、无告警 | join 超时后写入 `read_errors` 告警；超时值抽为 `READER_JOIN_TIMEOUT_SECONDS`（保持 5.0）；**不采纳**无限 join（pi 的孙进程可能持有管道致永久挂死） |

### 红 → 绿

- 先补 5 个测试（①②④⑤ 走 CLI 端到端；③ 用 `run_pi(popen=…)` 注入假进程 + monkeypatch 超时常量）。
- 修复前红态：`tests.test_dispatcher` → **FAILED (failures=7, errors=2)**（存档 `prep/scratch/d4-review-prefix-tests.txt`）。
- 修复后：`tests.test_dispatcher` **Ran 29 tests — OK**；全套 **Ran 127 tests — OK**（存档 `prep/scratch/d4-review-postfix-tests.txt`、`d4-tests.txt`）。

### 修复后复验（存档 `prep/scratch/d4-review-postfix-repro.txt`）

```
① --state-dir=普通文件 → exit 1 {"code":"DISPATCHER_IO_ERROR","message":"FileExistsError: ..."}（原 traceback）
② pi 版本 0.86.10     → exit 1 {"code":"DISPATCHER_PI_VERSION", ...}（原前缀放行）
④ --day /etc          → exit 2 {"code":"DISPATCHER_RESUME_STATE_INVALID","message":"invalid --day (expected YY-MM-DD)"}
⑤ --timeout -1        → exit 2 argument --timeout: must be >= 0 (0 disables)（原首 tick 即 SIGKILL）
③ 读线程 join 超时     → read_errors 落 "evidence may be truncated"（单测覆盖）
```

### 影响面与范围

- **受影响**：CLI 失败路径输出形态（traceback → 机器 JSON，退出码不变）；负数超时由"可用"变为用法错误；版本锁收紧；`--day` 非 `YY-MM-DD` 被拒。
- **不受影响**：事件/摘要 schema 不变（`read_errors` 字段原本就有）；真实 pi 输出 `0.86.1`、合法 `--day`、`0`/正超时语义、D1–D3 与既有用例均不受影响。
- **范围**：仅 5 处局部改动 + 5 个新测试；未重构 `run_pi`/`_pump_stream`、未采纳无限 join、未在库函数层加超时校验、未加功能。
- 唯一新增错误码：`DISPATCHER_IO_ERROR`（已同步 `decisions/00` §13b）。

## 八、第二轮 OCR review 修复（2026-10-12）

`ocr_review` 第二次审查（配的 `z-ai/glm-5.3` 连续两次中途失败，改用受支持模型 `openai/gpt-5.6-sol`）
报 6 high + 13 medium，**一轮全修**。

### 修复清单（按域）

| 域 | 问题 → 修复 |
|---|---|
| 判定/证据 | H1 缺 `aborted` 被强转 false → 仅显式布尔有效；H2 `read_errors` 被忽略 → `evidence_failed`（`DISPATCHER_IO_ERROR`）、`aborted is not False`；H3 resume 沿用旧 `production-result.json` → 按 sha256+mtime 判新鲜，`fresh=False` 即非成功；M11 summary 损坏被静默覆盖 → 报 `DISPATCHER_IO_ERROR` 并保留原文件；M7 `popen` 失败无留痕/证据被截断 → sink 后置打开 + 合成失败条目写入 summary |
| 锁/顺序 | H4 锁在预检之后 → 锁先行（持锁一律 exit 3）；M8 flock 所有 `OSError` 都算锁占用 → 仅 `EACCES/EAGAIN`；M9 holder 写失败泄漏 fd/锁 → 先 `release()` 再抛 |
| 进程/线程 | H5 无 `try/finally` → 异常路径终止/回收子进程并关闭管道；M4 join 超时后仍可能写已关闭 sink → 终止进程组 + 关闭管道 + 有界再 join + `read_errors` 告警；M13 `ProcessLookupError` 不 `wait()` → 回收直接子进程；M10 先判超时后 `poll()` → 先 `poll()` |
| 输入/边界 | M1/M2 版本首 token 匹配 + 忽略退出码 → 精确相等 + `returncode==0`；M3 其它可达异常 → resume 读非 UTF-8 转 `RESUME_STATE_INVALID`、`TimeoutExpired`→`PI_VERSION`、`main` 残差兜底 `DISPATCHER_INTERNAL_ERROR`；M5 `nan/inf` 绕过 → 有限非负校验 + 库层 `>0` 判定；M6 相对 `--pi-bin` → 绝对化；M12 前缀反查 game → 优先 run-summary `game_id` |
| 路径安全 | H6 `<output_root>/<day>` 软链逃逸 → `resolve(strict=True)` + `relative_to(resolved_root)` 包含性校验 |

### 红 → 绿

- 先补/扩 18 个用例（含 fake popen/假时钟/软链/summary 损坏等）。
- 修复前：`tests.test_dispatcher` → **FAILED (failures=17, errors=5)**（`prep/scratch/d4-review2-prefix-tests.txt`）。
- 修复后：`tests.test_dispatcher` **Ran 47 tests — OK**；全套 **Ran 145 tests — OK**（`prep/scratch/d4-review2-postfix-tests.txt`、`d4-tests.txt`）。

### 修复后复验（`prep/scratch/d4-review2-postfix-repro.txt`）

```
① pi 版本 '0.86.1 extra'      → exit 1 DISPATCHER_PI_VERSION
② pi --version 非零退出        → exit 1 DISPATCHER_PI_VERSION
③ --timeout nan / --idle-timeout inf → exit 2（有限非负校验）
④ 软链日目录逃逸（resume）      → exit 1 DISPATCHER_RESUME_STATE_INVALID
⑤ state-dir 为普通文件         → exit 1 DISPATCHER_IO_ERROR（原 traceback）
```

### 影响面与范围

- **受影响**：判定更严（缺 `aborted`/证据截断/resume 未重写结果 → 失败或 `evidence_failed`）；持锁时一律 exit 3；
  `run_pi` 异常路径会终止进程组；超时参数更严；`--pi-bin` 绝对化；事件/诊断改**追加**写入（run-summary 记 `events.offset`）。
- **不受影响**：合法 run 的接受集合与产物不变；`runs[]` 结构（仅新增 `events.offset`、`production_result.fresh`）；
  D1–D3、模板、注册表、环境基线。
- **范围**：仅 `dispatcher.py` 局部改动（新增 `DISPATCHER_INTERNAL_ERROR`、status `evidence_failed`）+
  18 个测试；未重构读线程模型、未无限 join、未做 run 路径的 symlink 加固（另案）。
- **新增错误码**：`DISPATCHER_INTERNAL_ERROR`（已同步 `decisions/00` §13b）。

## 九、第三轮 OCR review 修复（2026-10-12）

`ocr_review` 第三次审查（模型 `anthropic/claude-sonnet-5.5`；8 条：1 high / 5 medium / 2 low），**一轮全修**。

### 修复清单（按域）

| 域 | 问题 → 修复 |
|---|---|
| 进程/线程 | 读线程阻塞时 `BufferedReader.close()` 与 `read1` 抢内部锁 → **永久挂住**（4s 超时实验确认）→ 删除 close 兜底，改为「读线程仍卡住 → 终止进程组关写端 → 有界再 join → 仍卡住才记 `read_errors`」，同时覆盖 pi 正常退出后孙进程持管道的场景；`_terminate_group` 改用 `proc.pid`（组长回收后 `getpgid` 抛错会漏杀孙进程；实验确认 `killpg(pid)` 仍有效）且所有 `wait` 有界；`popen` 移入 `try`（`proc=None` 守卫）→ 证据文件打不开时不留孤儿进程/泄漏管道 |
| 证据留痕 | `_read_last_run` 不再静默返回 `{}`：损坏/结构非法 → `DISPATCHER_IO_ERROR`，且发生在启动 pi **之前**；`append_run_summary` 失败不再丢本轮 entry（stdout 仍带 `run` 载荷，新增 `summary_written` 布尔）；`_execute_pi` 文案 `failed to start pi` → `failed to run pi` |
| 配置预检 | `models`/`extensions`/`android` 缺键或非法在记账之后才暴露（实验：LRU/参考图记账已推进、任务目录已建）→ 新增 `_validate_pi_config`，锁内、`registry.pick` **之前**调用，失败统一 `DISPATCHER_PI_FAILED` |
| 输入/中断 | 用法错误（非法 `--day`/task_id）晚于取锁与版本预检 → 前移到 `_command`（用法错误一律退出码 2）；`KeyboardInterrupt`/SIGTERM 直穿（stdout 无 JSON）→ `main` 包 `_sigterm_as_interrupt` 并兜底转 `DISPATCHER_INTERNAL_ERROR` 机器 JSON |

### 红 → 绿

- 先补 10 个新用例，并改造/适配 4 个既有用例（残差兜底用例改造、进程组用例补丁目标、join 超时用例打桩 `_terminate_group`、越界 task_id 期望码 1→2）。
- 修复前：`tests.test_dispatcher` → **FAILED (failures=11, errors=3)**（`prep/scratch/d4-review3-prefix-tests.txt`）。
- 修复后：**Ran 57 tests — OK**；全套 **Ran 155 tests — OK**（`prep/scratch/d4-review3-postfix-tests.txt`、`d4-tests.txt`）。

### 修复后复验（`prep/scratch/d4-review3-postfix-repro.txt`）

```
① 持锁 + 非法 --day / task_id → exit 2 DISPATCHER_RESUME_STATE_INVALID（修复前 3）
② summary 损坏 + resume → exit 1 DISPATCHER_IO_ERROR，pi-events.jsonl 未变（pi 未拉起）
③ 缺 extensions → exit 1 DISPATCHER_PI_FAILED，registry-usage.json 未生成、output 无任务目录
④ 孙进程持管道：run_pi elapsed=0.72s、read_errors=[]、孙进程已回收（修复前永久挂住）
```

### 影响面与范围

- **受影响**：读线程真卡住时现在会终止整个进程组（已 setsid/重定向的 daemon 不受影响）；`resume` 对损坏 summary
  直接 `DISPATCHER_IO_ERROR`；配置非法在记账前 `DISPATCHER_PI_FAILED`；用法错误一律 exit 2（task_id 由 exit 1 改为 2）；
  KeyboardInterrupt/SIGTERM 输出机器 JSON；stdout 新增 `summary_written` 字段。
- **不受影响**：合法 run/resume 的接受集合与产物；`runs[]` 结构；D1–D3、模板、注册表、环境基线。
- **范围**：仅 `dispatcher.py` 局部改动 + 10 个新用例（另改造/适配 4 个）；未重构读线程模型、未新增错误码、
  未改 `run` 路径的软链策略、未做 dry-run 配置校验（另案）。

## 十、第四轮 OCR review 修复（2026-10-12）

`ocr_review` 第四次审查（模型 `anthropic/claude-sonnet-5.5`；5 条：1 high / 3 medium / 1 low），**一轮全修**；
另发现并修复 1 条本轮新引入的 macOS 语义缺陷（`killpg` EPERM）。

### 修复清单（按域）

| 域 | 问题 → 修复 |
|---|---|
| 证据生命周期（high） | `with` 关闭 sink 发生在 `finally` 的 join **之前** → pi 退出后读线程仍在排空的**尾部事件**会丢（可能含 `agent_settled`），或写入已关闭文件被记 `read_errors`，成功运行被误判 → 把「终止/回收 + join 读线程」整体移入 `with` **内部**的 `try/finally`，保证 join 完成后才关 sink |
| 进程组终止 | 组长已回收时 `proc.wait(timeout)` 立即返回 → 忽略 SIGTERM 的孙进程（gradle/adb 等）永远等不到 SIGKILL → 改为宽限期内轮询「组长是否回收 + `killpg(pid, 0)` 是否还有人」，到点补 SIGKILL |
| 读线程失败 | sink 写失败（磁盘满/IO）后读线程直接退出、不再排空管道 → pi 写满 64KB 管道永久阻塞（`--timeout 0` 时永不退出）→ 写失败时置 `state["abort"]`，看门狗据此立即终止进程组 |
| 配置预检 | `_validate_pi_config` 用 `str(...)` 强转放行 `None`/数字/空串（`-e None`、PATH 含 `None/bin`）；`google_api_key_path` 与 `_app_spec` 的 `int(...)` 仍晚于记账 → 非空字符串校验 + 补 `google_api_key_path` + 前置 `_app_spec`，失败统一 `DISPATCHER_PI_FAILED` |
| 错误可见性（low） | `pi_failed` 的 stdout message 只有 `exit_code=None` → message 附带 `read_errors[0]` 真实原因 |
| macOS 语义（本轮新引入，自查） | 成员被 SIGKILL 后 macOS 的 `killpg(pid, 0)` **持续**返回 `EPERM`（非 `ESRCH`）→ 会把清理流程炸出异常 → `_signal_group` 同时容忍 `PermissionError`；实测 SIGKILL 后 0/0.01/0.1/0.3/1.0s 均为 EPERM |

### 红 → 绿

- 先补 5 个用例（尾部事件、stubborn 进程组、写盘失败 abort、EPERM 容忍、预检强化）+ 扩展 2 个既有用例 + 更新 1 个用例断言（`killpg` 首调与 SIGKILL 补发）。
- 修复前：`tests.test_dispatcher` → **FAILED (failures=7)**（`prep/scratch/d4-review4-prefix-tests.txt`）；EPERM 用例单独先红（`prep/scratch/d4-review4-perm-prefix-tests.txt`）。
- 修复后：**Ran 62 tests — OK**；全套 **Ran 160 tests — OK**（`prep/scratch/d4-review4-postfix-tests.txt`、`d4-tests.txt`）。

### 修复后复验（`prep/scratch/d4-review4-postfix-repro.txt`）

```
① stubborn 孙进程（忽略 SIGTERM、组长已回收）：旧逻辑组仍存活；新逻辑 0.53s 内组清空
② extensions.web_search=null / version_code='not-int' → exit 1 DISPATCHER_PI_FAILED，零记账零目录
③ pi 启动/sink 失败 → error.message 带 “failed to run pi: [Errno 21] …”
④ 读线程写盘失败 → 立即终止 pi（单测 test_reader_write_failure_aborts_run）
⑤ pi 尾部事件不丢（单测 test_tail_events_survive_watchdog_exit）
```

### 影响面与范围

- **受影响**：清理顺序改为「先 join 读线程再关 sink」（成功判定更可靠、尾部事件不丢）；stubborn 进程组必被 SIGKILL；
  读线程写盘失败立即终止 pi；配置预检更严（非空字符串/坏整数一律 `DISPATCHER_PI_FAILED`）；`pi_failed` message 带原因；
  macOS `killpg` EPERM 不再中断清理。
- **不受影响**：合法 run/resume 的接受集合、`runs[]` 结构、错误码集合（无新增）、D1–D3 与文档/模板。
- **范围**：仅 `dispatcher.py` 局部改动 + 5 个新用例（另扩展 2 个、更新 1 个断言）；未重构读线程模型、未改 pi 命令、未做 dry-run 配置校验。

## 十一、第五轮 OCR review 修复（2026-10-12）

`ocr_review` 第五次审查（模型 `anthropic/claude-sonnet-5.5`；3 条：2 medium / 1 low），**一轮全修**；
另由红测试暴露 1 条重构残留缺陷（`proc=None` 守卫）。

### 修复清单

| 域 | 问题 → 修复 |
|---|---|
| 中断覆盖（medium） | `run_pi` 的 `_sigterm_as_interrupt` 只包住看门狗：`popen`/读线程启动/`finally` 清理窗口内的 SIGTERM 会让 `_Interrupted` 直穿（无 summary、清理半途、main 报 `DISPATCHER_INTERNAL_ERROR`）→ 活动段整体入 guard 转 `interrupted`；清理段新增 `_sigterm_deferred`（只记录不抛），清理结束后置 `interrupted`；`_execute_pi` 补中断兜底合成 interrupted 结果并照常登记 |
| 误判启动失败（medium） | 看门狗 idle 告警 `print(…, file=sys.stderr)` 遇 stderr 关闭/EPIPE 抛 `OSError` → 直穿后被 `_execute_pi` 误判为「pi 启动失败」，丢失真实 `scan`/`events_offset`/`idle_warnings` → 打印就地 `contextlib.suppress(OSError)`（告警仍在本轮 `idle_warnings` 与 summary 里） |
| PATH 相对条目（low） | `resolve_pi_bin` 的 PATH 分支直接返回 `shutil.which` 结果（PATH 含相对条目时为相对路径）→ pi 以 `cwd=任务目录` 启动时二次解析失败 → 与显式分支一致：`resolve(strict=True)` 绝对化 + `X_OK` 校验 |
| 红测暴露（自查） | `popen` 期间被中断时 `proc` 仍为 `None`，但收尾处直接 `proc.returncode` → `AttributeError` 直穿（正是本轮要修的直穿类缺陷）→ 加 `proc is None` 守卫（`exit_code=None` + `interrupted=True`） |

### 红 → 绿

- 先补 5 个用例（`popen` 窗口 SIGTERM / 清理窗口 SIGTERM / idle 告警打印 EPIPE / PATH 相对条目绝对化 / `_execute_pi` 中断兜底）。
- 修复前：**FAILED (failures=1, errors=4)**（`prep/scratch/d4-review5-prefix-tests.txt`）。
- 修复后：**Ran 67 tests — OK**；全套 **Ran 165 tests — OK**（`prep/scratch/d4-review5-postfix-tests.txt`、`d4-tests.txt`）。

### 修复后复验（`prep/scratch/d4-review5-postfix-repro.txt`）

```
① PATH='bin:…'（相对条目，无 --pi-bin）→ resume 真实 CLI exit 0 success（对照：旧行为 'bin/pi' 以 cwd=任务目录 exec → FileNotFoundError）
② 真实 dispatcher 进程 + SIGTERM（活动期）→ exit 1 纯机器 JSON（status=interrupted / DISPATCHER_PI_FAILED）、stderr 无 Traceback、
   run-summary 已写且首条 status=interrupted、pi.interrupted=true
③ stderr EPIPE 的 idle 告警不直穿（单测）  ④ popen/清理窗口 SIGTERM 均转 interrupted（单测）  ⑤ _execute_pi 中断兜底（单测）
```

### 影响面与范围

- **受影响**：`run_pi` 的中断语义（活动段与清理段都不再直穿；清理必然完成；`popen` 窗口被中断时结果可用）；`_execute_pi` 中断也照常登记；idle 告警成为纯尽力诊断；`resolve_pi_bin` PATH 分支绝对化（仅影响 PATH 含相对条目/软链的场景）。
- **不受影响**：成功判定、错误码集合（无新增）、`runs[]` 结构、pi 命令、D1–D3。
- **范围**：仅 `dispatcher.py` 局部改动 + 5 个新用例；未改信号集合（SIGINT 语义保持「用户强中断」）。

## 十二、第六轮 OCR review 修复（2026-10-12）

`ocr_review` 第六次审查（模型 `anthropic/claude-sonnet-5.5`；4 条：3 medium / 1 low，其中 2 条为同一问题的两面），**一轮全修**。

### 修复清单

| 域 | 问题 → 修复 |
|---|---|
| 中断兜底缺口（medium ×2） | ① 活动段 `with` 退出与清理段安装之间有边界窗口，落入该窗口的 SIGTERM 会直穿并跳过清理；② 清理段只延迟 SIGTERM，第二次 Ctrl-C（SIGINT）会让 KeyboardInterrupt 穿出 —— 两者都会留下孤儿 pi（`start_new_session` 不随 dispatcher 退出）并让串行锁提前释放 → 改为两层结构：活动段 `_signals_as_interrupt`（SIGTERM/SIGINT → `_Interrupted`），**外层** `_signals_deferred` 全程兜底（只记录不抛）覆盖边界与整个清理段；清理结束后按 `interrupted` 登记；活动段 Ctrl-C 语义不变（立即中断） |
| resume 提示词（medium） | `prompt.md` 用 `read_text` 读取：通用换行把 `\r\n`/孤立 `\r` 改写为 `\n`，与「重发原文」及 run-summary 的 `sha256/bytes` 不一致；非 UTF-8 抛 `UnicodeDecodeError` 直穿到 main（`DISPATCHER_INTERNAL_ERROR` + traceback）→ 改字节读取后解码；`(OSError, UnicodeDecodeError)` 映射 `DISPATCHER_RESUME_STATE_INVALID` |
| pi 路径（low） | `resolve(strict=True)` 会跟随符号链接并把 argv[0] 换成目标路径，破坏 Volta/asdf 等按 `argv[0]` 分派的 shim → 两分支改 `os.path.abspath`（绝对化但不 resolve）+ `is_file`/`X_OK` 校验 |

### 红 → 绿

- 先补 5 个用例（SIGINT 清理期延迟、SIGINT 活动期仍立即中断（守护）、prompt CRLF 原文、prompt 非 UTF-8、符号链接 shim 名称保留）。
- 修复前：**FAILED (failures=2, errors=2)**（`prep/scratch/d4-review6-prefix-tests.txt`；守护例按预期通过）。
- 修复后：**Ran 72 tests — OK**；全套 **Ran 170 tests — OK**（`prep/scratch/d4-review6-postfix-tests.txt`、`d4-tests.txt`）。

### 修复后复验（`prep/scratch/d4-review6-postfix-repro.txt`）

```
① 真实 dispatcher + SIGINT（活动期）→ exit 1 纯机器 JSON（status=interrupted）、stderr 无 Traceback、run-summary 已写
② resume + CRLF prompt.md → summary 记录 sha256 == 文件字节 sha256（对照：LF 化后 sha256 不同）
③ PATH 相对条目 + 符号链接 shim（按 argv[0] 分派）→ exit 0 success；对照：resolve 到目标后执行 → exit 9
④ 清理期 SIGINT/SIGTERM 延迟与活动期 Ctrl-C 立即中断：单测覆盖
```

### 影响面与范围

- **受影响**：`run_pi` 中断语义补全（清理期 SIGINT 同样延迟；活动段行为不变）；resume 提示词按原文重发（含 CRLF）；
  `resolve_pi_bin` 不再跟随符号链接（仅影响 shim/软链场景）；`main` 的 Ctrl-C 也统一转 `_Interrupted`（仍机器 JSON + exit 1）。
- **不受影响**：成功判定、错误码集合（无新增）、`runs[]` 结构、pi 命令、D1–D3。
- **范围**：仅 `dispatcher.py` 局部改动 + 5 个新用例；未改 SIGKILL 宽限/超时参数。
