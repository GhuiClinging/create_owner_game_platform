# D36 重复 partial 修复实施报告

- 日期：2026-11-09
- 范围：`pi_factory/`、`templates/`、`docs/contracts/`、`docs/`、`decisions/00`、`tests/`
- 结论：已实施；全量测试通过；未新跑真实生产任务（下一单验证 `success + audio-audition` 路径）

## 1. 背景

两次真实任务（Cocos `teenpattie2zf5zus27ww`、Unity `teenpattih3ronjj6e1e9`）均以
`DISPATCHER_NOT_SUCCESS` / `status=partial` 结束。pi 进程 `exit=0`、`agent_settled`、
`last_stop_reason=stop`，是 agent 按模板自评 partial。重复原因：headless AVD 无法人工试听音频、
商店图截图区无机器检查、最终构建后未重跑验收、运行中仓库提交导致合同指纹漂移、Cocos 缺
manifest 未被旧门禁拦截。

## 2. 实施内容

### 2.1 合同启动快照

- 新增 `pi_factory/run_inputs.py`：`create_snapshot` 复制 3 份合同、模板、`design-pools.json`、
  `registry.json`、脱敏后的 `environment.resolved.json`、pipeline 脚本与 README、Unity 变体生成器与
  契约 `PlatformEvents.cs`
  （Cocos 另含 `fusion-input.md`）到 `evidence/run-inputs/`，写 `manifest.json`
  （source/snapshot/SHA/bytes/sourcePath/git HEAD/dirty）。
- `pi_factory/prompt.py`：`render_prompt()` 增加 `prompt_prefix`。
- `pi_factory/dispatcher.py`：
  - `dispatch_run` 先建快照，再以快照 contracts/模板路径与 SHA 写 `engine.json`（新增 `runInputs`），
    以快照模板渲染并在 `prompt.md` 顶部前置合同快照指令；pools/registry 快照 SHA 必须与
    本次实际读取一致，否则启动前报错。
  - `dispatch_resume` 与任务结束都校验 manifest 自身 SHA、每个快照文件 SHA、合同 `(文件名, SHA)`；
    旧任务无 `runInputs` 保持旧行为。
  - `_post_run_evidence_checks` 记录 `evidence_checks.repo_drift`（不改变状态，成功/partial
    与其它终态都留痕）；`engine.json` 存在但 `contracts` 非法/为空时判 `evidence_failed`。

### 2.2 音频人工项

- `read_production_result` 新增 `human_acceptance_items` / `audio_verification` 及非法标记。
- `status=success` 且含 `audio-audition` 时要求 `audioVerification` 五项全 true；否则
  `evidence_failed`。未知 id、字段超限/缺失同样判 `evidence_failed`。
- `_run_entry` 与 stdout payload 带人工项；`success + 合法人工项` 仍 exit 0。

### 2.3 海报截图区

- `pi_factory/design.py` 改为“截图区建议约 22%–38%（视觉建议，不作为 partial/失败判定依据）”。
- 两份模板 §7.11、`docs/contracts/证据格式.md` §5、`decisions/00` §26 同步；`posters.py` 未新增
  面积检查。

### 2.4 控制台

- `probe.human_acceptance_items()`；任务表 `success ⏳`；结果面板“待人工验收: <id> — <description>”。
- `success` 仍不可 resume；人工验收不回写状态。

### 2.5 模板/文档

- 两份模板 §7.3 音频程序化检查 + 人工项；§7.8/§7.9（Cocos）/ §7.9/§7.10（Unity）最终版本复验；
  §7.11/§7.12 海报建议；`production-result.json` 示例；§8 完成判定与回复。
- 证据树新增 `run-inputs/`；`docs/输出与证据布局.md`、`docs/整体设计.md`、`docs/控制台设计.md`、
  `README.md`、`current.md` 同步；新增 `docs/D36-重复partial修复方案.md`；`decisions/00` §11/§12/
  §13/§13b/§17/§26 + 新增 §34。
- `templates/PLACEHOLDERS.md`：占位符仍 Cocos 19/70、Unity 18/91；Cocos 字节锁更新为
  `a3a57e50…`。覆盖矩阵 386 条 0 MISSING（`tools/prompt_contracts_coverage.py` 重生成）。

## 3. 测试与证据

- `pytest tests pipeline -q`：**1294 passed / 45 skipped / 508 subtests**（156.85s）。
- 新增/更新用例：
  - `tests/test_run_inputs.py` 12 例（快照/SHA/manifest/漂移/损坏/越界/非 git、verify create、
    嵌套脱敏、null byte、读根限制）。
  - `tests/test_dispatcher.py` 18 例（快照与 prompt 前缀、resume 缺快照、合法音频人工项 exit 0、
    缺 audioVerification/某项 false/未知 id → evidence_failed、partial 人工项白名单、快照篡改、
    pipeline extras、fusion 前缀、contracts 非法门禁、旧任务跳过；2026-11-09 阻断修复新增
    partial 音频失败/缺 evidence、结束快照缺失/损坏、旧 engine 无 runInputs 共 5 例）。
  - `tests/test_prompt.py` 3 例（prefix 前置/哈希、非法 `{{` 拒绝、无 prefix 兼容）。
  - `tests/test_console_probe.py` 2 例（人工项提取、运行终态覆盖 production success）。
- 只读回归：
  - `python3 -m pi_factory.prompt show --engine cocos` / `--engine unity`：`complete=true`，
    `missing=[]`，`unknown=[]`。
  - `python3 -m pi_factory.posters check output/26-11-09/teenpattih3ronjj6e1e9 --strict`：
    `violations=[]`，`warnings=[]`。

## 4. 未完成/后续

- 未在 D36 后重跑真实生产；下一单使用新模板验证 `success + audio-audition`、`run-inputs` 快照、
  控制台 ⏳ 展示。
- 两个历史任务仍为 `partial`（Cocos 图鉴 14/20、外层 ZIP 未复验；Unity 最终 APK 的
  Trial/Endless 未重跑、4 张海报截图区偏大）；按用户口径，这些不属于本次自动修复范围。
- `humanAcceptanceItems` 白名单目前只有 `audio-audition`；未来新增人工项需扩展 dispatcher 常量、
  合同与控制台文案。

## 5. 合并前审查修复（2026-11-09）

对 `d36-repeat-partial-fix` 做了 10 角度代码审查 + 补充扫描；15 项（另 4 项低优先级并入）
已修复；当时全量 **1294 passed / 45 skipped / 508 subtests**：

- 快照/提示词：`fusion-input.md` 明确指向快照根目录（不再误列在 `contracts/` 下）；合同清单从
  快照 entries 派生；额外快照 pipeline 脚本/README、Unity 变体生成器与契约 `PlatformEvents.cs`；pools/registry 快照 SHA
  必须与本次实际读取一致；任务结束调用 `verify_snapshot` 校验副本；`engine.json.template`
  指向快照模板。
- 门禁：`success` 只要提供 `audioVerification` 五项必须全 true；`partial` 也校验人工项结构与
  白名单；`description` 先 strip 再判 200 字符；人工项只进入 `success` 的 run-summary。
- 健壮性/安全：`create_snapshot` 写失败统一 `RunInputsError`；`read_snapshot` 捕获路径解析异常；
  `verify_snapshot` 兼容 `create_snapshot` 返回值；`_redact` 嵌套/`*_key` 密钥；`detect_drift`
  限制读取根并流式哈希。
- 控制台：dispatcher 的 `evidence_failed` 等运行终态优先于 production-result 的 `success`；
  结果面板只在 `success` 展示人工项，且不再读取非当前任务目录。
- 文档：`decisions/00` §11 模板 SHA、§34；`current.md` 测试记录；`docs/整体设计.md` 海报面积；
  `docs/D36` 验收命令与快照清单。

## 6. 阻断修复（2026-11-09 复审）

针对合并前复审的 3 个阻断项：

- `_post_run_evidence_checks`：engine.json 声明 `runInputs` 而 run-inputs manifest 缺失/损坏 → 记入
  `problems` 并判 `evidence_failed`；旧任务无 `runInputs` 保持跳过。
- `partial` + `audio-audition` 不再强制五项全 true（`success` 仍强制）；仍要求 `audioVerification`
  与 `evidence`；`docs/contracts/证据格式.md` 同步。
- 控制台 `task_status` 对 `partial` + `evidence_failed` 应用 last_run 终态覆盖；`success` 行为不变；
  进度看板仍按文档以 production-result 为权威。

新增 5 个 dispatcher 回归 + 1 个 console probe 回归；全量 **1300 passed / 45 skipped / 508 subtests**
（176.37s），控制台 `.venv` **183 tests OK**。
