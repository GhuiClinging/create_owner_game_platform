# D55 长跑稳定性与多供应商容灾底层加固 — 分步实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在零改动 `linkcatserver`、不触碰 `agent/runtime` 第三方打包体的前提下，完成 D55 六大底层加固支柱（P0-1 / P0-2 / P0-3 / P1-2 / P2-1 / P2-2），消除 30 包长跑暴露的系统性根因，完成全量回归测试与两台 Mac mini 同步部署及 1 秒真实路由探活验收。

**Architecture:**
- 所有 Python 生产逻辑留在 `pi_factory/`（新建单一职责模块 `pi_factory/model_routing.py`，其余在对应既有模块内精准改造）；
- OCR 同形字归一化落于已在 `RULE_FILES` 中的 `pi_factory/playthrough_v4.py`，确保 `rules_digest()` 与版本归档自动同步；
- 生图扩展仅微调 `agent/extensions/image-gen/dist/{capabilities,errors,index}.js` 并通过 `tools/sync_agent_runtime.py manifest` 刷新 `MANIFEST.sha256` 与 `config/environment.json`；
- 全程使用 conda Python（`/opt/homebrew/Caskroom/miniconda/base/bin/python3`）和仓库内 `node` 跑 TDD 单元测试与全量回归。

**Tech Stack:** Python 3 (conda, `pytest`, `unittest`, SQLite3)、Node.js ≥ 22.19.0（`image-gen` 扩展单测）、Git、`launchctl`（双机 LaunchAgent 重启）。

**Spec:** [docs/D55-长跑稳定性与多供应商容灾底层加固方案.md](../../D55-长跑稳定性与多供应商容灾底层加固方案.md)

**Global Constraints:**
- 绝不修改 `linkcatserver` 仓库；绝不修改 `agent/runtime/` 打包体；不做 P1-1 与 P1-3；不放松 D52 海报/图标视觉与 R06 违禁词硬门禁。
- 绝不读取、打印、记录或提交任何密钥（`~/.pi/agent/auth.json`、`~/.linkcat/credentials.json`、`~/.linkcat/cloud-agent-token` 等）。
- 严格遵守单次 `write_file`/`edit_file` ≤ 100 行且 ≤ 4 KB 的分段写入规则。
- 未经用户明确许可，绝不执行高成本真实 `dispatcher run`/`resume`；实网验收仅做 1 token 只读路由探活。

**Review Focus:**
- **P0-1**：`models.json` 合并必须保留旧模型回滚条目与其他 provider，严禁读/打印 `apiKey`；`preflight` 原有检查名与顺序不变。
- **P0-2**：仅 `agent_end` 超大行豁免 `parse_errors` 与 `observe_gap()`，任何未知/非白名单超大行必须保持 fail-closed。
- **P0-3**：`NON_RETRYABLE_ERROR_RE` 始终高于 `TRANSIENT_ERROR_RE`，401/402/400/quota/context_length 绝不触发续跑。
- **P1-2**：仅 `state=='paused' AND stop_reason=='provider_error'` 允许自动恢复，SQLite 单事务 CAS 校验 `pausedAt` 与上限 6 次，绝不覆盖人工停止/暂停。
- **P2-1**：`I`/`L`/`1` 骨架容错仅限 `device_witness.matches()` ≥ 4 字符纯英文按钮词，严格保留词边界且绝不侵入数字/余额/牌面/R06。
- **P2-2**：穷举验证 32 像素对齐与 `long <= 3 * short` 不变量；`costs.py` 仅对 `isError` / 失败槽位采信 `unbilled_rejection` 且不虚增 `image_priced`。

---

## Task 1：P0-1 — OpenRouter 多供应商弹性路由基线、同步工具与双机防漂移

**Files:**
- Modify: `config/environment.json`（更新 `models.openrouter_routing` 指向 `~deepseek/deepseek-flash-latest`）
- Create: `pi_factory/model_routing.py`（SSOT 校验、只读巡检、原子合并同步、探活 `provider` 提取）
- Modify: `pi_factory/route_probe.py`（`probe()` 支持带入 `openrouter_routing` 路由体，并从 `credentials.resolve` 补缺密钥）
- Modify: `pi_factory/fleet_worker.py`（`build_capabilities()` 上报脱敏 `openrouterRouting` 状态摘要）
- Modify: `pi_factory/fleet_cli.py`（新增 `fleet routing check|sync [--dry-run]`；`command_doctor` 增补 `runtime.openrouter_routing` 本地与在线 worker 校验）
- Create: `tests/test_d55_model_routing.py`

- [ ] **Step 1: 编写失败测试 `tests/test_d55_model_routing.py`**
  覆盖：
  1. `desired_routing_spec()` 校验 `config/environment.json` 含 `supportsStrictMode: false`、`order` 7 大厂、`ignore: ["particle-ai"]`、`allow_fallbacks: true`、`max_price: {"prompt": 0.35, "completion": 1.5}`，且拒绝 `only + allow_fallbacks: false`；
  2. `inspect_local_models_routing()` 对缺失文件（`missing`）、旧覆盖（`drifted`）、非法 JSON（`invalid`）、完全匹配（`aligned`）返回准确状态，且返回值与日志不含任意模拟 `apiKey`；
  3. `sync_local_models_routing()` 原子写入新覆盖、生成 `.bak-*` 备份，并无损保留旧 `deepseek/deepseek-v4.1-flash` 条目与其他自定义 provider；
  4. `route_probe.probe()` 在传入/解析 `openrouter_routing` 时把 `provider` 对象写入请求 JSON；
  5. `fleet doctor`（coordinator 与 worker 两角色）准确在 `runtime.openrouter_routing` 反映本机和在线 worker 漂移。
  运行：`$PY -m pytest tests/test_d55_model_routing.py -q` → 预期失败（模块未创建）。

- [ ] **Step 2: 更新 `config/environment.json` 与实现 `pi_factory/model_routing.py`**
  - 更新 `config/environment.json` 的 `models.openrouter_routing`（保留旧模型回滚注释）。
  - 实现 `pi_factory/model_routing.py`：`desired_routing_spec`、`inspect_local_models_routing`、`sync_local_models_routing`、`openrouter_provider_payload`、`routing_digest`。

- [ ] **Step 3: 接线 `route_probe.py`、`fleet_worker.py`、`fleet_cli.py`**
  - `route_probe.probe()` 新增可选参数 `provider_routing: Mapping[str, Any] | None = None`（未传且目标为 OpenRouter 时自动从 `environment` 读取，不改变无密钥或自定义 URL 行为）。
  - `fleet_worker.build_capabilities()` 写入脱敏 `openrouterRouting`；`fleet_cli.py` 新增 `routing check|sync` 与 `doctor` 检查项 `runtime.openrouter_routing`。

- [ ] **Step 4: 运行测试并提交**
  运行：`$PY -m pytest tests/test_d55_model_routing.py tests/test_preflight.py tests/test_fleet_cli.py -q` → 预期全绿（且确认 `preflight` 原有检查项零破坏）。
  提交：`git add ... && git commit -m "feat(d55): add OpenRouter resilient multi-provider routing SSOT and drift guard"`

---

## Task 2：P0-2 — 超大 `agent_end` 事件行与结构性解析错误解耦

**Files:**
- Modify: `pi_factory/dispatcher.py`（`_EventScan` 增补 `oversized_lines`/`oversized_non_fatal`；`_pump_stream` 捕获超限行前 512 字节识别 `agent_end` 白名单）
- Modify: `pi_factory/costs.py`（`CostRecorder.advance_offset()`；`cost_relevant_event_line()` 跳过 `agent_end` 前缀；`iter_event_records()` 与 `backfill_task()` 有界流式跳过超大 `agent_end`）
- Create: `tests/test_d55_oversized_events.py`

- [ ] **Step 1: 编写失败测试 `tests/test_d55_oversized_events.py`**
  覆盖：
  1. `_pump_stream(..., max_line_bytes=256)` 遇到 >256 字节的 `{"type":"agent_end","messages":[...]}`：`scan.oversized_lines == 1`、`scan.oversized_non_fatal == 1`、`scan.parse_errors == 0`，前置 `ConnectionErrors` 耗尽后 `to_payload()["connectionRetriesExhausted"] is True`，`cost_recorder.accumulator.quality == "actual"`；
  2. 遇到 >256 字节的 `{"type":"message_end",...}` 或损坏前缀 `{"bad":...}`：严格 fail-closed，`scan.parse_errors == 1`，`connectionRetriesExhausted` 不置位，`cost_recorder` 降级 `lower_bound`；
  3. `costs.CostRecorder.prepare()` 与 `costs.backfill_task()` 扫描含超大 `agent_end`（即便正文内嵌 `"message_end"` / `"image_generate"` 字符串）的 JSONL 文件时不产生 `other_unpriced`，保持 `quality == "actual"`。
  运行：`$PY -m pytest tests/test_d55_oversized_events.py -q` → 预期失败。

- [ ] **Step 2: 实现 `dispatcher.py` 与 `costs.py` 解耦逻辑**
  - `dispatcher.py`：定义 `NON_FATAL_OVERSIZED_EVENT_TYPES = frozenset({"agent_end"})` 与 `_oversized_event_type(head: bytes) -> str | None`；`_pump_stream` 在丢弃缓冲前保存 `oversized_head = (buffer + segment_or_data)[:512]`；白名单命中时仅推进 `cost_recorder.advance_offset(end_offset)` 而不累加 `parse_errors`。
  - `costs.py`：增加 `_event_type_from_head(head: bytes)`、`CostRecorder.advance_offset(event_end_offset)`，以及 `iter_event_records()` / `backfill_task()` 逐块读取跳过超大 `agent_end` 行的实现。

- [ ] **Step 3: 运行测试并提交**
  运行：`$PY -m pytest tests/test_d55_oversized_events.py tests/test_costs.py tests/test_connection_recovery.py -q` → 预期全绿。
  提交：`git add ... && git commit -m "fix(d55): decouple oversized agent_end lines from parse_errors and cost gaps"`

---

## Task 3：P0-3 — 外层断连自愈与 `auto_retry_start` 解耦 + 瞬态错误正则补齐

**Files:**
- Modify: `pi_factory/connection_recovery.py`（补齐 `TRANSIENT_ERROR_RE` / `_STREAM_TERMINATED_RE` / `_UPSTREAM_5XX_RE`；`ConnectionErrors.observe()` 新增 `agent_settled` 直接瞬态收尾路径）
- Modify: `tests/test_connection_recovery.py`（补充 P0-3 真实流中断回归用例与不可重试护栏测试）

- [ ] **Step 1: 在 `tests/test_connection_recovery.py` 增补失败用例**
  覆盖：
  1. 完整复现真实日志事件序列：`message_end(assistant, error, "Upstream error from Particle AI: The model worker returned an invalid or incomplete stream.")` → `turn_end` → `agent_end` → `agent_settled`（全程无 `auto_retry_start` / `auto_retry_end`）：断言 `exhausted is True`、`failure_kind == "stream_terminated"`；
  2. 额外瞬态短语：`upstream idle timeout`、`bad gateway`、`gateway timeout`、`stream interrupted unexpectedly` 均命中 `is_transient_error()`；
  3. 不可重试硬护栏：`"Upstream error: 401 unauthorized"`、`"Upstream error: 402 insufficient quota"`、`"Upstream error: 400 invalid_request_error"`、`"Upstream error: prompt is too long (context_length)"` 在 `agent_settled` 时 **绝不** 置位 `exhausted`；
  4. 恢复清零护栏：先出现瞬态错误 `message_end`，随后出现正常 `message_end(stopReason="stop")` 再 `agent_settled`，`exhausted` 必须为 `False`；
  5. 叠加 P0-2 联合场景：超大 `agent_end` 被跳过后紧跟 `agent_settled`，`EventScan.to_payload()["connectionRetriesExhausted"]` 必须为 `True`。
  运行：`$PY -m pytest tests/test_connection_recovery.py -q` → 新增用例预期失败。

- [ ] **Step 2: 修改 `pi_factory/connection_recovery.py`**
  - 扩充 `TRANSIENT_ERROR_RE`、`_STREAM_TERMINATED_RE`、`_UPSTREAM_5XX_RE`，保持 `classify_transient_kind()` 顺序：`rate_limit` → `stream_terminated` → `upstream_5xx` → `connection_error`。
  - 在 `ConnectionErrors.observe()` 增加 `elif kind == "agent_settled":` 分支：仅当 `not self.exhausted and not self._saw_non_retryable and is_transient_error(self._last_error_message)` 时置位 `self.exhausted = True` 并记录 `failure_kind` 与 `last_error_excerpt`。

- [ ] **Step 3: 运行测试并提交**
  运行：`$PY -m pytest tests/test_connection_recovery.py tests/test_model_connection_retry.py tests/test_d55_oversized_events.py -q` → 预期全绿。
  提交：`git add ... && git commit -m "fix(d55): recover direct transient stream errors on agent_settled without auto_retry_start"`

---

## Task 4：P1-2 — 纯 `pi` 侧 `provider_error` 受控自动恢复（方案 1）

**Files:**
- Modify: `pi_factory/fleetdb.py`（`_set_batch_state` 在切入 `paused` 时为 `pausedFrom` 写入 `pausedAt`；新增原子 CAS 方法 `record_provider_probe_result()` 与 `auto_resume_provider_paused_batch()`）
- Modify: `pi_factory/fleetd.py`（`FleetService` 增加非阻塞后台探活调度 `_maybe_schedule_provider_auto_resume()`、默认常量 `180s / 180s / 2 / 6`、线程安全回收）
- Create: `tests/test_d55_provider_auto_resume.py`

- [ ] **Step 1: 编写失败测试 `tests/test_d55_provider_auto_resume.py`**
  覆盖：
  1. `paused(provider_error)` 在冷却期（< 180s）内不发起任何探活；
  2. 满冷却期后第 1 次 HTTP 200 探活仅更新 `stats.providerAutoResume.consecutiveSuccesses == 1`，批次保持 `paused`；
  3. 间隔满 180s 后第 2 次连续 HTTP 200 探活触发原子恢复：`state == "running"`、`stopReason is None`、`autoResumeCount == 1`、`consecutiveSuccesses == 0`、`failureWindow.consecutive == 0`、写入 `batch_auto_resumed` 事件；
  4. 第 1 次成功、第 2 次探活失败（HTTP 429/503）时 `consecutiveSuccesses` 归零，需重新连续成功 2 次；
  5. 达到 `maxAutoResumes == 6` 上限后写 `batch_auto_resume_exhausted` 并置 `exhausted: true`，后续 tick 不再探活；
  6. 排他护栏：人工 `pause_batch`（`stopReason=None`）、`auth_error`、`disk_low`、`consecutive_failures`、`prepare_failed`、`stop_loss:*`、以及 `spec.failure.autoResume.enabled == False` 均**永不**触发探活或恢复；
  7. 并发 CAS 竞态护栏：探活返回 HTTP 200 前，批次被人工 `stop_batch` 或人工 `resume + pause`（`pausedAt` 变更），CAS 事务静默放弃、绝不覆盖人工终态；
  8. 兼容验证：`fleet_cloud_sync` 快照投影在自动恢复后立即输出 `state="running", stopReason=None`（零改动 `linkcatserver`）。
  运行：`$PY -m pytest tests/test_d55_provider_auto_resume.py -q` → 预期失败。

- [ ] **Step 2: 实现 `fleetdb.py` 持久化时间戳与原子 CAS 方法**
  - `_set_batch_state()` 在切入 `BATCH_PAUSED` 时写入 `merged["pausedFrom"] = {"state": row["state"], "stopReason": row["stop_reason"], "pausedAt": now}`，并在进入 `paused(provider_error)` 时初始化/保留 `autoResumeCount`、清零 `consecutiveSuccesses`。
  - 实现 `record_provider_probe_result()`（单事务校验状态仍为 `paused(provider_error)` 且 `pausedAt` 匹配后更新探活记录）与 `auto_resume_provider_paused_batch()`（单事务 CAS 校验 `state`、`stop_reason`、`pausedAt`、`autoResumeCount < max_auto_resumes`，复用与 `resume_batch` 相同的目标态和 `failureWindow` 重置逻辑，并写 `batch_auto_resumed`）。

- [ ] **Step 3: 实现 `fleetd.py` 非阻塞探活调度与优雅退出**
  - 在 `FleetService.__init__` 初始化探活锁、在途状态、可注入 `probe_fn`（默认调用 `route_probe.probe` 并带入 P0-1 路由体与 `credentials.resolve(OPENROUTER)`）与 `clock`。
  - 在 `tick()` 尾部调用 `_maybe_schedule_provider_auto_resume()`，启动单次后台线程执行探活与 CAS 提交；`stop()` 等待在途探活线程回收（timeout 5s）。

- [ ] **Step 4: 运行测试并提交**
  运行：`$PY -m pytest tests/test_d55_provider_auto_resume.py tests/test_fleet_batch.py tests/test_fleet_cloud_sync.py -q` → 预期全绿。
  提交：`git add ... && git commit -m "feat(d55): add controlled fleetd auto-resume for provider_error pauses"`

---

## Task 5：P2-1 — 跨机 OCR 确定性归一化（西里尔/希腊同形字折叠 + 受控骨架匹配）

**Files:**
- Modify: `pi_factory/playthrough_v4.py`（新增 `fold_ocr_homoglyphs(text)` 并在 `norm(text)` 中调用；因其位于 `RULE_FILES`，`rules_digest()` 自动感知）
- Modify: `pi_factory/device_witness.py`（`field_search()` 折叠同形字；`matches()` 增加受控 `I`/`L`/`1` 竖线骨架匹配回退）
- Modify: `pi_factory/icons.py`（`_normalize_ocr_text()` 先折叠同形字）
- Create: `tests/test_d55_ocr_normalization.py`

- [ ] **Step 1: 编写失败测试 `tests/test_d55_ocr_normalization.py`**
  覆盖：
  1. `fold_ocr_homoglyphs`：`"МАP"`（混西里尔）、`"МАР"`（全西里尔）、`"ΜAP"`（希腊）均折叠为 `"MAP"`；保留中文（`"领取"`）、数字（`"1000"`）、标点不变；
  2. `device_witness.matches()` 正向：`matches("МАР", "MAP") is True`、`matches("МАP", "MAP") is True`、`matches("CIAIM", "CLAIM") is True`、`matches("C1AIM", "CLAIM") is True`、`matches("PIAY", "PLAY") is True`；
  3. `device_witness.matches()` 反向边界（严禁误放行）：`matches("CLAIMED", "CLAIM") is False`、`matches("EQUIPPED", "EQUIP") is False`、`matches("AII", "ALL") is False`（长度 < 4 禁用骨架）、`matches("IIIII", "CLAIM") is False`（超出混淆字符数上限）、`matches("I00", "100") is False`（含数字禁用骨架）；
  4. `device_witness.field_search()`：西里尔混合 `"СLАIМЕD"` 命中 `CLAIMED` 正则；
  5. `playthrough_v4.number()`：数字读取不受骨架容错影响，`"I00"` 依然抛 `ValueError`；
  6. `icons._normalize_ocr_text()`：`"SОLАR"`（含西里尔 `О`/`А`）归一化为 `"SOLAR"` 与预期一致。
  运行：`$PY -m pytest tests/test_d55_ocr_normalization.py -q` → 预期失败。

- [ ] **Step 2: 实现 A 层同形字折叠与 B 层受控骨架匹配**
  - `playthrough_v4.py`：新增 `fold_ocr_homoglyphs(text: str) -> str`（西里尔/希腊视觉同形映射表 + 全角 ASCII 归一），更新 `norm(text)` 调用该函数。
  - `device_witness.py`：在 `field_search()` 对文本先做 `rules.fold_ocr_homoglyphs()`；在 `matches()` 精确完整词未命中时按 4 条前置条件（纯 ASCII 字母/空格、含 `i/l` 词长 ≥ 4、骨架完整词边界、差异全落 `{i,l,1}` 且每词误差 `<= max(1, len(word)//4)`）执行骨架匹配。
  - `icons.py`：在 `_normalize_ocr_text()` 调用 `playthrough_v4.fold_ocr_homoglyphs()`。

- [ ] **Step 3: 运行测试并提交**
  运行：`$PY -m pytest tests/test_d55_ocr_normalization.py tests/test_playthrough_v4.py tests/test_icons.py -q` → 预期全绿。
  提交：`git add ... && git commit -m "fix(d55): add deterministic Cyrillic/Greek OCR folding and guarded control-word match"`

---

## Task 6：P2-2 — 生图扩展比例数学不变量修复 + 确权 `$0` 失败成本记账

**Files:**
- Modify: `agent/extensions/image-gen/dist/capabilities.js`（重构 `enforceOpenRouterPixelSize` 为构造性 32 像素网格求解器）
- Modify: `agent/extensions/image-gen/dist/errors.js`（新增 `unbilledRejectionBilling()` 并为本地预检与 HTTP 400/401/403/404/422/429 附加）
- Modify: `agent/extensions/image-gen/dist/generate.js` & `dist/index.js`（确保本地预检拒绝与 `image_generate_batch` 终态未扣费失败携带 `unbilled_rejection`）
- Modify: `agent/extensions/image-gen/VENDOR.md`（登记本次本地补丁记录）
- Regenerate: `agent/MANIFEST.sha256` & Modify `config/environment.json`（同步 `pi.manifest_sha256`）
- Modify: `pi_factory/costs.py`（`_is_unbilled_rejection()` 与 fail-closed 记账边界）
- Create: `tests/test_d55_image_gen_and_costs.py`

- [ ] **Step 1: 编写失败测试 `tests/test_d55_image_gen_and_costs.py`**
  覆盖：
  1. 通过 `node` 调用 `enforceOpenRouterPixelSize`：
     - 精确回归：`768x256` → `1728x576`、`1152x384` → `1728x576`、`256x768` → `576x1728`；
     - 穷举网格测试：遍历所有合法输入尺寸（步长 32 覆盖 `256..2048` 及关键非 32 对齐尺寸，凡 `ratio <= 3.0` 且 `pixels <= 2200000`），断言输出 100% 满足 `w%32==0`、`h%32==0`、`256<=w,h<=2048`、`786432<=w*h<=2200000`、`max(w,h) <= 3 * min(w,h)`；
  2. 通过 `node` 验证 `image-gen` 报错账单标记：本地尺寸拦截与模拟 HTTP 400/429 返回 `billing.source === "unbilled_rejection"` 且 `cost === 0`；模拟 HTTP 500、网络超时、响应后落盘失败均**不附带** `unbilled_rejection`；`image_generate_batch` 先 429 重试后成功时只含 1 条 `provider_reported`（无多余 `$0`）；
  3. Python `costs.py`：`image_generate(isError=True)` 含 `unbilled_rejection` 不增 `image_priced`、不增 `image_unpriced`、`quality == "actual"`；`image_generate_batch` 含 3 条成功 + 1 条失败 `unbilled_rejection` 记 `image_priced=3, image_unpriced=0, quality="actual"`；反向验证：`isError=False` 伪造 `unbilled_rejection`、无标记失败、超出 `failed` 数量的 `unbilled_rejection`、非零 `cost` 均 fail-closed 为 `lower_bound`。
  运行：`$PY -m pytest tests/test_d55_image_gen_and_costs.py -q` → 预期失败。

- [ ] **Step 2: 修改 `image-gen` 扩展并刷新 `MANIFEST.sha256` 与 `config/environment.json`**
  - 实现 `capabilities.js` 32 像素网格求解器与 `errors.js`/`generate.js`/`index.js` 确权未扣费拒绝标记。
  - 更新 `agent/extensions/image-gen/VENDOR.md` 记录 D55 补丁。
  - 运行 `$PY tools/sync_agent_runtime.py manifest` 刷新 `agent/MANIFEST.sha256`，并同步新 SHA256 到 `config/environment.json` 的 `pi.manifest_sha256`。

- [ ] **Step 3: 实现 `pi_factory/costs.py` 确权 `$0` 拒绝处理**
  - 实现 `_is_unbilled_rejection(billing)` 并在 `extract_cost_events()` 中按 fail-closed 规则处理 `image_generate` 与 `image_generate_batch`。

- [ ] **Step 4: 运行测试并提交**
  运行：`$PY -m pytest tests/test_d55_image_gen_and_costs.py tests/test_costs.py tests/test_preflight.py -q` → 预期全绿（含 `agent_runtime.manifest` 摘要锁校验通过）。
  提交：`git add ... && git commit -m "fix(d55): preserve 3:1 aspect ratio on image upscale and handle confirmed unbilled rejections"`

---

## Task 7：同步冻结约束清单、架构总览与实时进度文档

**Files:**
- Modify: `decisions/00-生产约束清单.md`（新增 §61 D55 长跑稳定性与多供应商容灾底层加固，更新主模型路由约定并保留旧模型回滚条款）
- Modify: `docs/整体设计.md`（在文档索引登记 `D55`）
- Modify: `docs/D55-长跑稳定性与多供应商容灾底层加固方案.md`（将状态更新为「已实施验收」）
- Modify: `current.md`（更新当前态与测试记录，删超量旧条目）

- [ ] **Step 1: 更新 `decisions/00-生产约束清单.md` 与 `docs/整体设计.md`**
  按 `AGENTS.md` 改动同步表记录 D55 冻结约束（路由基线 + 价格护栏 + 禁止 `only` 独占、`agent_end` 超大行解耦边界、外层 `agent_settled` 瞬态恢复、纯 `pi` 侧 `provider_error` 自动恢复默认参数 `180s/180s/2/6`、OCR 同形字与受控骨架边界、`image-gen` 3:1 不变量与 `unbilled_rejection` 记账边界）。

- [ ] **Step 2: 暂缓 `current.md` 测试数据直至 Task 8 全量实测完成后落盘**

---

## Task 8：干净工作树全量回归验证与提交推送

**Files:**
- Modify: `current.md`（写入最新全量测试数、提交哈希与双机验收结果）

- [ ] **Step 1: 检查 `git status` 并运行全量测试**
  运行：`$PY -m pytest tests pipeline`
  预期：全部通过（0 失败；注意 `WorkerAgentTest.test_unity_expiry_probe_and_recovery_with_cocos_queued` 要求工作树干净，因此先提交代码改动再跑最终验证）。

- [ ] **Step 2: 只读预检验证**
  运行：`$PY -m pi_factory.dispatcher preflight`
  预期：全绿（含 `agent_runtime.manifest` 摘要锁校验通过）。

- [ ] **Step 3: 更新 `current.md` 与 `D55` 状态，最终提交并推送 `gitea/main`**
  提交后复跑 `$PY -m pytest tests pipeline -q` 确认干净工作树 100% 全绿。

---

## Task 9：双机同步部署、路由收敛与 1 秒真实探活验收

**Target Hosts:** 本机 `Mac-mini`（`fleetd` + `fleet-worker`）与 `linkcat-cocos-01`（`192.168.0.231`，`fleet-worker`）。

- [ ] **Step 1: 本机 `Mac-mini` 收敛路由并重启常驻服务**
  1. `$PY -m pi_factory.fleet routing sync`（合并 `~/.pi/agent/models.json` 并自动备份旧文件）；
  2. 重启本机 `fleetd` 与 `fleet-worker` LaunchAgent；
  3. `$PY -m pi_factory.fleet doctor --role coordinator --require-service` 校验全绿（含 `runtime.openrouter_routing`）。

- [ ] **Step 2: `linkcat-cocos-01` 拉取最新 `main`、收敛路由并重启工作机服务**
  1. 通过 SSH 在 `192.168.0.231` 拉取最新 `main` 并确认工作树干净；
  2. 执行 `$PY -m pi_factory.fleet routing sync` 生成对齐的 `~/.pi/agent/models.json`；
  3. 重启 `linkcat-cocos-01` 的 `fleet-worker` LaunchAgent；
  4. 执行 `$PY -m pi_factory.fleet doctor --role worker --require-service` 校验全绿。

- [ ] **Step 3: 双机 1 秒实网只读路由探活验收（低成本 < \$0.0001）**
  - 在 `Mac-mini` 与 `linkcat-cocos-01` 各执行 1 次带 `openrouter_routing` 路由体的 1-token 只读探活（绝不打印任何 API Key，绝不启动真实生产任务）；
  - 实证两台机器均返回 **HTTP 200**，且 OpenRouter 响应体返回的实际执行供应商（`provider`）属于 `order` 大厂列表（非 `Particle AI`）；
  - 最后在 `Mac-mini` 复查 `$PY -m pi_factory.fleet status` 与 `$PY -m pi_factory.fleet doctor --role coordinator --require-service`，确认双机在线、空闲、路由与 OCR 基线全绿，并把验收证据补记到 `current.md`。
