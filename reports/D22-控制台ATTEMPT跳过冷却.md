# D22 报告 · 控制台 ATTEMPT：跳过 dispatcher 冷却

- 日期：2026-10-21
- 范围：TUI 增加可点击键位 **`a ATTEMPT`**；冷却中向本控制台 spawn 的 dispatcher 发 `SIGUSR1`，
  dispatcher 立即结束冷却、开始下一轮 attempt。
- 依据：`decisions/00-生产约束清单.md` §13b（D7）、§18（控制台）、§23c（D22 新增）。
- 结论：**通过**——目标单测 74 例 OK、TUI 27 例 OK、全量 pytest **564 passed / 27 skipped / 226 subtests**；
  未跑真实生产（本次改动不需要真实 provider 调用）。

## 一、问题与边界

D7 的冷却由 dispatcher 在 `_supervised_attempts()` 内 `time.sleep(cooldown)` 完成，整个监督序列
（含冷却）持有 `state/factory.lock`。控制台不能在冷却中再 spawn 一个 dispatcher；若用
“SIGTERM 停止 + 立即 resume”绕过，会重置 attempt 序号/监督预算并写入 `interrupted` 语义，不是
“跳过冷却”。

因此本方案只做一件事：**控制台发一个控制信号，dispatcher 在自己的冷却窗口内决定跳过**。
ATTEMPT **不**强制重试 `timed_out`/`interrupted`/`partial`/`blocked`，不突破 `--max-attempts`/12h 预算，
不改变 D7 证据谓词、锁、成本账本或 `run-summary.json` schema。

## 二、实现

| 层 | 文件 | 行为 |
|---|---|---|
| dispatcher | `pi_factory/dispatcher.py` | 新增 `_SkipCooldown` + `_CooldownSkipControl`；监督序列安装 `SIGUSR1` handler，仅冷却 `sleep` 的 armed 窗口内把信号转成异常；窗口外忽略；`supervision.history[]` 追加 `cooldown_skipped` |
| 子进程监督 | `pi_factory/console/supervisor.py` | 新增 `skip_cooldown()`：仅对本控制台未结束、未停止的子进程发 `SIGUSR1`；无子进程/已结束/无 `SIGUSR1` 返回 False |
| 只读探测 | `pi_factory/console/probe.py` | 新增 `parse_cooldown_skip_line()`，识别 dispatcher 的 skip 确认行 |
| TUI | `pi_factory/console/app.py` | 新增 `a ATTEMPT` binding/action；冷却中发信号并置请求态；skip 行清倒计时；非冷却/外部进程/停止中只提示；状态行显示“按 a ATTEMPT” |
| 帮助 | `pi_factory/console/dialogs.py` | `a` 行与 ATTEMPT 边界说明 |
| 文档 | `decisions/00` §23c、`docs/控制台设计.md` v1.6、`docs/整体设计.md`、`README.md`、`current.md` | 契约、键位、证据与进度 |

关键输出：

```text
dispatcher: attempt 1/5 ended status=pi_failed (provider_error); cooling down 480s before the next attempt
dispatcher: cooldown skipped by operator request after attempt 1/5; starting the next attempt immediately
```

- 不重复追加 `run-summary.json`：失败 attempt 的条目在冷却前已落盘，跳过只影响等待。
- `supervision.history[0].cooldown_skipped == true` 可在 stdout 机器 JSON 中核对（旧消费方忽略未知键）。
- 控制台只发信号，不写文件；冷却倒计时仍是基于 stderr 的估算，权威判定在 dispatcher armed 窗口。

## 三、行为与边界

| 场景 | 行为 |
|---|---|
| 冷却中按 `a` / 点击 Footer `ATTEMPT` | 发 `SIGUSR1`；dispatcher 立即进入下一轮 attempt |
| 冷却窗口外收到 `SIGUSR1` | handler 直接返回，进程继续（绝不被默认动作杀死） |
| 重复点击 / 重复信号 | TUI 请求态防重；dispatcher 每次冷却只接受一次跳过 |
| 外部进程持锁 / 子进程已结束 / 停止中 | 只提示，不发信号（与停止同边界） |
| `timed_out`/`interrupted`/`partial`/`blocked` | 按 D7 本就不重试，没有冷却；ATTEMPT 提示“不在冷却中” |
| attempt 用尽 / 预算耗尽 | dispatcher 已决定退出，没有冷却可跳过；需要时用 `r` 续跑 |
| 非 POSIX / 非主线程 | `install()` 静默降级为普通 sleep；不影响生产 |

## 四、测试

| 测试 | 覆盖 |
|---|---|
| `tests/test_retry.py::RetryRunTests::test_operator_skip_cooldown` | 注入 `_SkipCooldown`：attempt 2 立即开始、stderr 确认行、run-summary 仅 2 条 |
| `tests/test_retry.py::RetryRunTests::test_sigusr1_skips_cooldown_end_to_end` | 监督循环真实安装 handler，冷却中发真实 `SIGUSR1` → attempt 2；退出后恢复原 handler |
| `tests/test_retry.py::CooldownSkipControlTests` | 窗口外信号忽略；armed 窗口内信号抛 `_SkipCooldown` |
| `tests/test_console_probe.py::ParseLineTest::test_cooldown_skip_line` | skip 行解析且不误匹配 `cooling down` |
| `tests/test_console_supervisor.py::SkipCooldownTest` | stub dispatcher 收到 SIGUSR1 后输出 `cooldown_skipped`；无子进程/已结束/已退出未标记返回 False |
| `tests/test_console_app.py::test_attempt_now_sends_signal_only_while_cooling` | 冷却中发信号、非冷却不发、状态行提示 |
| `tests/test_console_app.py::test_attempt_now_clears_on_skip_line` | skip 确认行清空倒计时/请求态 |
| `tests/test_console_app.py::test_modal_blocks_app_shortcuts` | 模态框屏蔽 `a` |

执行与结果（2026-10-21）：

```text
/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m unittest \
  tests.test_retry tests.test_console_probe tests.test_console_supervisor -q
→ Ran 74 tests ... OK

.venv/bin/python -m unittest tests.test_console_app -q
→ Ran 27 tests ... OK

/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests -q
→ 564 passed, 27 skipped, 226 subtests passed in 97.58s
```

（conda 无 textual，`tests/test_console_app.py` 的 27 例在 pytest 中跳过；已用 `.venv` 单独跑通。）

## 五、不做与回退

- 不做：外部 dispatcher 的 ATTEMPT、force resume、新 CLI 参数、控制文件、Web 界面、多任务并发。
- 回退：删除 `a` binding/action、`supervisor.skip_cooldown()`、`probe.parse_cooldown_skip_line()`、
  dispatcher `_CooldownSkipControl` 即恢复原状；无数据/配置/schema 迁移。
