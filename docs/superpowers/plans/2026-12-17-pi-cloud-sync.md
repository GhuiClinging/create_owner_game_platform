# D54 阶段一（`pi` 仓库）出站同步线程与防重账本实施计划

> **历史执行说明（2026-12-17）**：本阶段一实施计划已在分支 `feat/d54-cloud-sync` 全部执行并提交（含后续两轮审查加固 `4a22bb3`、`79687d4`、`184b152`）。实际落地代码在原草案基础上已加固为：`createdBy` 经 `_validate_created_by` 放行邮箱与中文显示名（拦截控制字符、路径分隔符与 `..`）、`cloud_command_tx` 将批次变更与账本落库绑定为同一 `BEGIN IMMEDIATE` 事务、增加精确字节预算/413 降级与计入 RTT 的二次 TTL 复核。最新状态与阶段三设计以 [`docs/D54-内部后台网页版控制台接入设计方案.md`](../../D54-内部后台网页版控制台接入设计方案.md) 与 [`current.md`](../../../current.md) 为准。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `pi` 仓库的 `fleetd` 中新增默认关闭的出站 HTTPS 同步线程与 SQLite 持久化指令账本，让 Mac mini 每 5 秒安全地与内部管理后台同步精简状态快照并幂等执行远程批量指令，同时保持现有 TUI/CLI 行为零改动。

**Architecture:** 在 `pi_factory/fleetdb.py` 将数据库架构从 v4 平滑升至 v5，增加持久化表 `cloud_commands`（记录每条远程指令的执行状态与回执，重启不忘）。新增独立模块 `pi_factory/fleet_cloud_sync.py` 封装配置读取、精简快照/元数据白名单脱敏、6 个指令分发器与 `urllib.request` 同步客户端；在 `pi_factory/fleetd.py` 的 `FleetService` 中作为可选第 3 条守护线程（`fleetd-cloud-sync`）挂载，所有网络异常与超时同主调度完全隔离。

**Tech Stack:** Python 3（`/opt/homebrew/Caskroom/miniconda/base/bin/python3`）、标准库 `sqlite3` / `urllib.request` / `threading` / `http.server`、`pytest`（零新增第三方依赖）。

**Spec:** [`docs/D54-内部后台网页版控制台接入设计方案.md`](../../D54-内部后台网页版控制台接入设计方案.md)

## Global Constraints

- 运行测试统一使用 `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests pipeline`，绝不引入新第三方依赖。
- 严禁读取、打印或记录任何真实密钥值；云端机器令牌仅从 `<token_dir>/cloud-agent-token`（默认 `~/.linkcat/cloud-agent-token`，权限 `0600`）读取，且绝不写入日志或标准输出。
- 云端同步开关与地址存于 `<token_dir>/cloud-sync.json`（默认关闭），**不修改 `config/environment.local.json`**，保证 `run_inputs.environment_sha256` 任务指纹完全不变。
- `fleetdb.SCHEMA_VERSION` 从 4 升至 5 时，**绝不对既有 v4 数据库重复执行 `_migrate_receipts()`**，保留已有 `jobs.receipt_state`。
- 精简快照、元数据与指令回执发出前必须经过白名单裁剪与路径/密钥清洗，绝不外泄 Mac mini 本机绝对路径（如 `/Users/...`、`specPath`、`preparedDir`、`reportPath`、`apiKeyPath`）。
- 同步线程默认关闭；开启后任何远端 5xx、断网、超时、畸形响应均只记节流日志并退避重试（5s→10s→15s），绝不阻断 `fleetd` 启动、本机 `:8765` 接口或 TUI。
- 禁止执行真实 `dispatcher run` / `resume`；不删除现有本地早报生成、日志流或单任务控制逻辑。

## Review Focus

1. **已有 v4 生产库升 v5 不破坏收据态**：旧 v4 库中已有 `receipt_state='zip_verified'` 的任务升级到 v5 后必须保持原值不被改写为 `historical_unknown`，且自动备份为 `before-v4-to-v5.sqlite3`（见 Task 1 测试）。
2. **损坏配置或缺失令牌绝不拖死 `fleetd` 启动**：`cloud-sync.json` 非法 JSON、目标非 `https://`（未显式允许回环自测）、或 `cloud-agent-token` 缺失/为空时，仅记录告警跳过启动同步线程，本机调度与 `:8765` 正常运行（见 Task 4 测试）。
3. **非法 `createdBy` 与未知/畸形远程指令防崩溃**：`createdBy` 不匹配 `^[A-Za-z0-9:._-]{1,64}$` 必须拒绝；远端下发未知 `action` 或畸形 `payload` 时写入 `rejected` 账本并正常回执，线程继续运行（见 Task 1、Task 3 测试）。
4. **止损指令命中已终结批次的安全语义**：对已 `completed`/`stopped`/`failed` 的 `targetBatchId` 下发 `pause`/`drain`/`resume`/`stop` 返回 `acked`（`noop: true, reason: "batch_already_terminal"`），绝不误影响后续新批次；未知 `targetBatchId` 返回 `rejected`（见 Task 3 测试）。
5. **快照与回执零路径、零密钥外泄**：即使任务 `result`、`receiptError` 或异常文本中含 `/Users/openclaw/...`、`sk-...`、`Bearer ...`，外发 `snapshot`、`meta` 与 `ack` 载荷中必须完全无本机路径与密钥明文（见 Task 2、Task 3 测试）。

## File Structure

- Modify: `decisions/00-生产约束清单.md` — 同步 §17 / §18 / §44.7 放行可选出站同步线程。
- Modify: `pi_factory/fleetdb.py` — 架构 v4→v5、`cloud_commands` 账本表与增删改查、`_batch_payload` 透出 `createdBy`。
- Create: `pi_factory/fleet_cloud_sync.py` — 配置加载、快照/元数据脱敏构造、6 个指令分发器、HTTP 同步客户端与守护线程。
- Modify: `pi_factory/fleetd.py` — `create_batch` 支持可选 `createdBy`、`FleetService` 挂载可选 `fleetd-cloud-sync` 守护线程。
- Create: `tests/test_fleet_cloud_sync.py` — 覆盖 v4→v5 迁移、脱敏快照、6 个指令幂等/撞车/过期、mock HTTPS 断网重领全链路测试。
- Modify: `current.md` — 阶段一验收后更新当前态与测试记录。

---

### Task 1: 约束文档同步、SQLite v4→v5 指令账本与 `createdBy` 透传

**Files:**
- Modify: `decisions/00-生产约束清单.md:535-560,1643-1655`
- Modify: `pi_factory/fleetdb.py:34,175-195,420-465,2928-2948`
- Modify: `pi_factory/fleetd.py:352-357,762-853`
- Test: `tests/test_fleet_cloud_sync.py`

**Interfaces:**
- Consumes: `FleetStore._write()` / `_read()`、`FleetService.create_batch(body)`
- Produces:
  - `fleetdb.SCHEMA_VERSION = 5`
  - `FleetStore.get_cloud_command(command_id: str) -> dict[str, Any] | None`
  - `FleetStore.record_cloud_command(*, command_id: str, action: str, target_batch: str | None, status: str, result: Mapping[str, Any] | None = None, error_code: str = "", error_message: str = "", at: str | None = None) -> dict[str, Any]`（仅首次插入生效，重复调用按 `command_id` 返回已有账本行）
  - `FleetStore.mark_cloud_command_synced(command_id: str) -> bool`
  - `FleetStore.unsynced_cloud_commands(*, limit: int = 50) -> list[dict[str, Any]]`
  - `FleetStore.prune_cloud_commands(*, keep_days: int = 30, at: str | None = None) -> int`
  - `FleetService.create_batch(body)` 接受可选 `createdBy`（正则 `^[A-Za-z0-9:._-]{1,64}$`），写入 `batches.stats_json["createdBy"]` 并在 `_batch_payload` 与 `batch_view` 暴露 `createdBy`。

- [ ] **Step 1: 编写失败测试（v4→v5 无损迁移 + 账本幂等 + `createdBy` 校验）**

在 `tests/test_fleet_cloud_sync.py` 新增：
- `test_migrate_v4_to_v5_preserves_receipt_state_and_creates_backup(tmp_path)`：手工构造 `PRAGMA user_version=4` 且含 `receipt_state='zip_verified'` 任务的 SQLite 库，初始化 `FleetStore` 后断言 `user_version == 5`、备份文件匹配 `before-v4-to-v5*.sqlite3`、既有任务的 `receipt_state` 仍为 `'zip_verified'` 且 `cloud_commands` 表存在。
- `test_cloud_command_ledger_persists_and_is_idempotent(tmp_path)`：写入 `cmd-1`（`acked`）后再次尝试以 `rejected` 写入同 `command_id`，断言返回原 `acked` 记录；重开 `FleetStore` 实例断言记录仍在；调用 `unsynced_cloud_commands()` 含 `cmd-1`，调用 `mark_cloud_command_synced("cmd-1")` 后 `unsynced_cloud_commands()` 为空；调用 `prune_cloud_commands(keep_days=30, at=...)` 仅删除已同步且超期行，未同步行绝不删除。
- `test_create_batch_validates_and_exposes_created_by(tmp_path)`：合法 `createdBy="admin:alice"` 落盘后可在 `batch["createdBy"]` 与 `FleetService.batch_view(batch)["createdBy"]` 读出；非法 `createdBy="bad user/../../"` 触发 `HttpError(400)` 或 `FleetStoreError`。

- [ ] **Step 2: 运行测试确认失败**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py -v`
Expected: FAIL（`SCHEMA_VERSION` 仍为 4、缺少 `get_cloud_command` 等方法）。

- [ ] **Step 3: 实现约束同步、v4→v5 迁移、账本方法与 `createdBy`**

1. 在 `decisions/00-生产约束清单.md` 的 §17、§18 与 §44.7 补充 1–2 句 D54 约束更新：允许 `fleetd` 开启可选出站 HTTPS 同步线程对接内部管理后台指令箱，保持 `fleetd` 自身不提供 Web UI、单写者与单活跃批次不变量不变。
2. 在 `pi_factory/fleetdb.py`：
   - `SCHEMA_VERSION = 5`；
   - `_SCHEMA` 末尾追加 `cloud_commands` 表（`command_id TEXT PRIMARY KEY, action TEXT NOT NULL, target_batch TEXT, status TEXT NOT NULL, result_json TEXT, error_code TEXT, error_message TEXT, ack_synced INTEGER DEFAULT 0, processed_at TEXT NOT NULL`）及索引 `cloud_commands_unsynced(ack_synced, processed_at)`；
   - `_init_db` 中将 `if existing: self._migrate_receipts(conn)` 改为 `if existing and version < 4: self._migrate_receipts(conn)`；
   - `_backup_before_migration` 文件名改为 `f"before-v{version}-to-v{SCHEMA_VERSION}.sqlite3"`；
   - 实现 `get_cloud_command`、`record_cloud_command`（用 `INSERT OR IGNORE` 后回读确保幂等）、`mark_cloud_command_synced`、`unsynced_cloud_commands`、`prune_cloud_commands`；
   - `_batch_payload` 补 `"createdBy": stats.get("createdBy")`。
3. 在 `pi_factory/fleetd.py`：
   - 定义 `_CREATED_BY_RE = re.compile(r"^[A-Za-z0-9:._-]{1,64}$")`；
   - `create_batch` / `_admit_new_batch` 解析并校验可选 `createdBy`（非法抛 `HttpError(400, fleet.ERROR_JOB_INVALID, ...)`），非空时写入 `stats["createdBy"]`；
   - `batch_view` 的 `keys` 元组补 `"createdBy"`。

- [ ] **Step 4: 运行测试确认通过**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py tests/test_fleet_batch.py -v`
Expected: PASS（含旧 `fleet_batch` 回归全绿）。

- [ ] **Step 5: 提交 Task 1**

```bash
git add decisions/00-生产约束清单.md pi_factory/fleetdb.py pi_factory/fleetd.py tests/test_fleet_cloud_sync.py
git commit -m "feat(fleet): 升级 SQLite v5 持久化指令账本并支持批次 createdBy"
```

---

### Task 2: 云端同步配置、精简快照/元数据构造与路径密钥清洗

**Files:**
- Create: `pi_factory/fleet_cloud_sync.py`
- Test: `tests/test_fleet_cloud_sync.py`

**Interfaces:**
- Consumes: `FleetService.store`, `FleetService.status_payload(role="viewer")`, `FleetService.started_at`, `registry.load_registry(path)`, `engines.KNOWN_ENGINES`, `fleet_batch.BATCH_SCHEMA_VERSION`, `fleet_events.clean_text`, `console.presenters.REASON_ZH`, `console.presenters.extract_d46_diagnostics`
- Produces (in `pi_factory/fleet_cloud_sync.py`):
  - `CLOUD_SYNC_CONFIG_FILE = "cloud-sync.json"`、`CLOUD_AGENT_TOKEN_FILE = "cloud-agent-token"`
  - `@dataclass(frozen=True) class CloudSyncConfig`: `enabled: bool`, `server_url: str`, `agent_id: str`, `token: str`, `poll_seconds: float`, `full_sync_seconds: float`, `allow_loopback_http: bool`
  - `load_cloud_sync_config(token_dir: Path | str) -> CloudSyncConfig | None`（未配置、关闭、JSON 损坏、非 `https://` 且未显式允许回环、或令牌缺失/为空均返回 `None` 并打告警日志，绝不抛异常阻断启动，绝不打印令牌）
  - `scrub_cloud_text(value: str, *, max_chars: int = 120) -> str`（复用 `fleet_events.clean_text` + 清洗 `/Users/...`、`/opt/...`、`/var/...`、`/tmp/...`、`C:\...` 等本机绝对路径，折叠换行并截断 ≤ `max_chars`）
  - `extract_failure_summary(job: Mapping[str, Any]) -> str`（仅针对失败/部分失败/收据异常任务，按“D46 阻断/玩法问题 → `receiptError` → `errorCode` 汉化”提取一行 ≤120 字脱敏中文短原因；正常任务返回 `""`）
  - `build_cloud_snapshot(service: Any, *, at: str | None = None) -> dict[str, Any]`（严格白名单：不含 `capturedAt` 参与稳定哈希——拆出 `snapshot_body` 与外层 `capturedAt`，确保状态未变时 `canonical_sha256(snapshot)` 完全稳定！）
  - `build_cloud_meta(service: Any) -> dict[str, Any]`（导出 `games[]`、`categories[]`、`engines[]`、`batchSchemaVersion`）
  - `canonical_sha256(payload: Mapping[str, Any]) -> str`

> **关键设计点（哈希稳定性）**：如果 `snapshot` 内部放了每次变化的 `capturedAt` 或动态计算的活跃任务耗时，会导致 `snapshotHash` 每 5 秒都在变、失去“状态未变不传快照”的意义！因此 `snapshot` 本体只放业务状态字段（`fleetdStartedAt`、`workers`、`activeBatch`、`recentBatches`、`activeBatchJobs`），采样时间 `capturedAt` 放外层请求字段；`elapsedSeconds` 仅在存在 `finishedAt` 时写入固化秒数（进行中的批次/任务填 `None`，由前端按 `startedAt` 实时显示），保证业务未变时 `canonical_sha256(snapshot)` 100% 稳定。

- [ ] **Step 1: 编写失败测试（配置校验、快照结构/稳定性、元数据与零路径/密钥泄漏）**

在 `tests/test_fleet_cloud_sync.py` 追加：
- `test_load_cloud_sync_config_rejects_bad_url_or_missing_token(tmp_path)`：验证未配置返回 `None`、`enabled=false` 返回 `None`、损坏 JSON 返回 `None`、`http://example.com` 被拒、`http://127.0.0.1:9800` 仅在 `allowLoopbackHttp=true` 时放行、缺少 `cloud-agent-token` 返回 `None`、合法 `https://admin.example.com` + 令牌文件返回正确 `CloudSyncConfig` 且 `repr`/日志不含令牌值。
- `test_build_cloud_snapshot_whitelists_fields_and_scrubs_paths_and_secrets(tmp_path)`：在 `FleetStore` 写入含 `/Users/openclaw/secret/path`、`Bearer tok_abc123`、`sk-test123456`、`specPath`、`reportPath` 的批次（含 `stop_reason="consecutive_failures"` 与 `createdBy="admin:bob"`）和失败任务，断言：
  - 序列化后的快照 JSON 不包含 `/Users/`、`specPath`、`reportPath`、`preparedDir`、`tok_abc123`、`sk-test123456`；
  - `recentBatches[0]` 含 `stopReason`、`stopReasonZh`、`createdBy`、`counts`（`total`/`queued`/`running`/`succeeded`/`partial`/`failed`/`canceled`）与 `elapsedSeconds`；
  - `activeBatchJobs` 中失败任务 `failureSummary` 非空、单行且长度 ≤ 120；
  - 连续两次调用 `canonical_sha256(build_cloud_snapshot(svc))` 结果完全相等。
- `test_build_cloud_meta_lists_registered_games_and_engines(tmp_path)`：断言 `meta["games"]` 含 `slots` 和 `teen-patti`（含 `id`/`nameZh`/`nameEn`/`category`/`defaultOrientation`/`supportedOrientations`），`meta["engines"]` 含 `cocos` 与 `unity`，`meta["batchSchemaVersion"] == 2`。

- [ ] **Step 2: 运行测试确认失败**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py -k "config or snapshot or meta" -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'pi_factory.fleet_cloud_sync'`）。

- [ ] **Step 3: 创建 `pi_factory/fleet_cloud_sync.py` 并实现配置、脱敏、快照与元数据构造**

在 `pi_factory/fleet_cloud_sync.py` 按上述 `Interfaces` 签名实现：
- `CloudSyncConfig` 定制 `__repr__` 隐藏 `token`；`poll_seconds` 钳位在 `[2.0, 60.0]`（默认 `5.0`），`full_sync_seconds` 默认 `30.0`，`agent_id` 校验正则 `^[A-Za-z0-9._-]{1,64}$`（默认 `"mac-mini-coordinator"`）；
- `scrub_cloud_text` 先调 `fleet_events.clean_text`，再用正则把 UNIX/macOS 绝对路径（`/(?:Users|Volumes|private|opt|var|tmp|home|etc)/[^\s,'")\]}]+`）和 Windows 路径替换为 `〔路径已省略〕`，压平空白后截断 ≤ `max_chars`；
- `build_cloud_snapshot` 基于 `service.status_payload(role="viewer")` 进一步白名单投影为 D54 §5.4 精简结构；活跃批次不存在时，`activeBatchJobs` 取最近一个批次的任务简表（上限 100 条），避免刚跑完的批次看不到失败原因。

- [ ] **Step 4: 运行测试确认通过**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py -v`
Expected: PASS。

- [ ] **Step 5: 提交 Task 2**

```bash
git add pi_factory/fleet_cloud_sync.py tests/test_fleet_cloud_sync.py
git commit -m "feat(fleet): 实现云端同步配置加载、脱敏快照与游戏元数据构造"
```

---

### Task 3: 远程指令分发器（6 个动作、单调时钟过期校验与双保险防重）

**Files:**
- Modify: `pi_factory/fleet_cloud_sync.py`
- Test: `tests/test_fleet_cloud_sync.py`

**Interfaces:**
- Consumes: Task 1 的 `FleetStore.get_cloud_command` / `record_cloud_command`、Task 2 的 `scrub_cloud_text`、`FleetService.{simulate_batch, create_batch, pause_batch, drain_batch, resume_batch, stop_batch, store}`
- Produces (in `pi_factory/fleet_cloud_sync.py`):
  - `ALLOWED_CLOUD_ACTIONS = frozenset({"simulate", "create_batch", "pause", "drain", "resume", "stop"})`
  - `execute_cloud_command(service: Any, command: Mapping[str, Any], *, received_monotonic: float, now_monotonic: float | None = None) -> dict[str, Any]`
    - 输入 `command` 字段：`commandId`、`action`、`targetBatchId`（可选）、`payload`（映射）、`remainingSeconds`（数字，服务端下发时计算的剩余有效秒数）；
    - 返回标准化回执字典：`{"commandId", "status" ("acked"|"rejected"), "result", "errorCode", "errorMessage", "replayed": bool}`；
    - 规则：
      1. **先查 `cloud_commands` 账本**：若已存在，**绝不二次执行**，直接返回账本原结果（`replayed=True`）；
      2. **单调时钟过期兜底**：计算 `elapsed = (now_monotonic - received_monotonic)`，若 `remainingSeconds <= 0` 或 `elapsed >= remainingSeconds`，直接落盘 `rejected`（`errorCode="command_expired"`）且不执行业务；
      3. **分发 6 个动作**：
         - `simulate`：调 `service.simulate_batch(payload)`，返回脱敏精简预检摘要（`ok`、`estimatedCount` / `capacity` 去路径裁剪、`warnings`、`issues`）；
         - `create_batch`：调 `service.create_batch(payload)`；若抛出 `FleetStoreError` 且 `code == fleet.ERROR_LOCKED`，映射为 `rejected` + `errorCode="batch_active_conflict"`；
         - `pause` / `drain` / `resume` / `stop`：必须提供非空 `targetBatchId`；若 `service.store.batch(target_batch_id)` 不存在返 `rejected(errorCode="batch_not_found")`；若该批次已处于 `BATCH_TERMINAL_STATES`（`completed`/`stopped`/`failed`），**不调用变更接口**，直接返回 `acked` + `result={"noop": True, "reason": "batch_already_terminal", "batchId": target_batch_id, "state": batch["state"]}`；否则按动作调用 `pause_batch`/`drain_batch`/`resume_batch`/`stop_batch(target_batch_id, reason="manual")`；
         - 未知 `action` 或非映射 `payload`：落盘 `rejected(errorCode="unsupported_action" / "invalid_payload")`，绝不抛未捕获异常；
      4. 所有 `errorMessage` 与 `result` 必须经 `scrub_cloud_text` / 脱敏裁剪，写入 `cloud_commands`（`ack_synced=0`）后返回。

- [ ] **Step 1: 编写失败测试（6 动作、重领幂等、重启不失忆、撞车拒单、单调时钟过期、终态止损 no-op）**

在 `tests/test_fleet_cloud_sync.py` 追加：
- `test_execute_cloud_command_simulate_and_create_batch_and_controls(tmp_path)`：依次执行 `simulate` → `create_batch`（带 `batchId` 与 `createdBy="admin:alice"`）→ `pause` → `resume` → `drain` → `stop`，断言每条均返回 `acked`、落盘 `cloud_commands`，且 `simulate`/`create_batch` 回执不含本机路径。
- `test_execute_cloud_command_dedupes_after_replay_and_restart(tmp_path)`：执行 `create_batch(commandId="cmd-dup-1", batchId="b-dup-1")` 后，先原进程重放同一 `commandId`，再**重建新的 `FleetService` 实例模拟重启**并再次重放同一 `commandId`（哪怕把原批次改成 `stopped` 后再重放！），断言 `replayed is True`、`batches` 表始终只有 1 个批次、不触发二次建批。
- `test_execute_cloud_command_rejects_active_batch_conflict(tmp_path)`：先通过本地 `service.create_batch`（模拟 TUI）启动活跃批次 `b-tui`，再通过 `execute_cloud_command` 下发 `create_batch(batchId="b-web")`，断言返回 `status="rejected"`、`errorCode="batch_active_conflict"`，原 `b-tui` 不受影响。
- `test_execute_cloud_command_rejects_expired_via_monotonic_clock(tmp_path)`：下发 `remainingSeconds=10`，传入 `now_monotonic=received_monotonic + 12.0`，断言返回 `rejected`、`errorCode="command_expired"` 且不创建批次。
- `test_execute_cloud_command_terminal_batch_stop_is_safe_noop(tmp_path)`：批次 `b-done` 结束后再下发 `stop`/`pause`/`drain`/`resume`，断言返回 `acked` 且 `result["noop"] is True`、`result["reason"] == "batch_already_terminal"`；再新建活跃批次 `b-new`，确认对 `b-done` 的迟到 `stop` 绝不误停 `b-new`。
- `test_execute_cloud_command_handles_unknown_action_and_scrubs_errors(tmp_path)`：下发 `action="drop_db"` 返回 `rejected(errorCode="unsupported_action")`；触发含 `/Users/openclaw/secret` 的错误时，断言 `errorMessage` 不含 `/Users/`。

- [ ] **Step 2: 运行测试确认失败**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py -k "execute_cloud_command" -v`
Expected: FAIL（`execute_cloud_command` 尚未定义）。

- [ ] **Step 3: 在 `pi_factory/fleet_cloud_sync.py` 实现 `execute_cloud_command` 与回执裁剪函数**

按上述 `Interfaces` 实现分发器与 `_sanitize_simulate_result` / `_sanitize_batch_control_result`；捕获 `(HttpError, FleetStoreError, fleet_batch.BatchError, registry.RegistryError, design.DesignError, ValueError, OSError)` 映射为干净 `rejected` 账本行；任何非预期异常同样兜底记 `rejected(errorCode="internal_error")` 并记录脱敏日志，确保单条坏指令绝不杀死同步线程。

- [ ] **Step 4: 运行测试确认通过**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py -v`
Expected: PASS。

- [ ] **Step 5: 提交 Task 3**

```bash
git add pi_factory/fleet_cloud_sync.py tests/test_fleet_cloud_sync.py
git commit -m "feat(fleet): 实现云端指令分发器、单调时钟过期与账本防重"
```

---

### Task 4: HTTPS 同步客户端、`fleetd-cloud-sync` 可选守护线程与故障隔离

**Files:**
- Modify: `pi_factory/fleet_cloud_sync.py`
- Modify: `pi_factory/fleetd.py:218-255,2480-2505`
- Test: `tests/test_fleet_cloud_sync.py`

**Interfaces:**
- Consumes: Task 1–3 全部接口、`FleetService.{start, stop, token_dir, _stop}`
- Produces:
  - `CloudSyncClient(config: CloudSyncConfig, *, opener: Callable[..., Any] | None = None)`：
    - `sync(payload: Mapping[str, Any]) -> dict[str, Any]`（`POST {server_url}/admin/api/v1/pi-fleet-agent/sync`，`Authorization: Bearer <token>`，超时 8s，返回 `{"ok", "needSnapshot", "needMeta", "ackedPendingIds", "commands"}`）
    - `ack_command(command_id: str, receipt: Mapping[str, Any]) -> dict[str, Any]`（`POST {server_url}/admin/api/v1/pi-fleet-agent/commands/{command_id}/ack`，超时 8s）
  - `CloudSyncWorker(service: Any, config: CloudSyncConfig, *, client: CloudSyncClient | None = None, stop_event: threading.Event | None = None)`：
    - `sync_once() -> bool`（单轮同步：构造摘要、按“变化 / 满 30s / 上轮服务端要求 `needSnapshot` 或 `needMeta`”附带正文、携带 `store.unsynced_cloud_commands()` 作为 `pendingAcks`、发 `sync`、把 `ackedPendingIds` 标 `ack_synced=1`、逐条调用 `execute_cloud_command` 并立即 `ack_command` 成功则标 `ack_synced=1`、执行指令后立刻在下轮触发一次快照刷新；失败捕获所有异常返回 `False` 绝不抛出）
    - `next_backoff(consecutive_failures: int) -> float`（正常返回 `poll_seconds`；失败按 `min(15.0, poll_seconds * (2 ** (n - 1)))`，如 `5 -> 10 -> 15` 秒上限）
    - `start() -> None` / `stop(timeout: float = 5.0) -> None`（守护线程名 `fleetd-cloud-sync`）
  - `FleetService` 集成：`__init__` 中通过 `load_cloud_sync_config(self.token_dir)` 初始化 `self._cloud_sync`（未配置或非法时为 `None`）；`start()` 按需启动、`stop()` 优雅回收；`serve()` 启动 JSON 仅增加 `"cloudSyncEnabled": bool(...)` 绝不打印令牌。

- [ ] **Step 1: 编写失败测试（mock HTTP 端到端：轻量心跳/变更传快照、断网丢 `ack` 重领防重与补发、远端 500 故障隔离）**

在 `tests/test_fleet_cloud_sync.py` 追加（基于本机 `ThreadingHTTPServer` mock 后端）：
- `test_cloud_sync_heartbeat_omits_unchanged_snapshot_and_uploads_on_change(tmp_path)`：
  - 第 1 轮 `sync_once()`：首次上传完整 `snapshot` 与 `meta`；
  - 第 2 轮 `sync_once()`（状态未变、未满 30s）：断言请求体不含 `snapshot` 与 `meta`，仅含 `snapshotHash`/`metaHash`；
  - 服务端响应 `needSnapshot=True` 后第 3 轮：断言重新附带 `snapshot`；
  - 本地新建批次改变状态后下一轮：断言 `snapshotHash` 变化并主动附带新 `snapshot`。
- `test_cloud_sync_ack_failure_recovers_via_pending_acks_without_duplicate_batch(tmp_path)`：
  - mock 服务端下发 `create_batch(commandId="cmd-net-1", batchId="b-net-1")` 并让 `/ack` 首次返回 HTTP 500（模拟回执瞬间断网）；
  - 断言第 1 轮后本地已建批 `b-net-1` 且 `unsynced_cloud_commands()` 含 `cmd-net-1`；
  - 第 2 轮 mock 服务端再次重发 `cmd-net-1` 且接受 `pendingAcks`：断言本机**绝不重复建批**（仍仅 1 批），并通过 `pendingAcks` 或重放 `ack` 将 `cmd-net-1` 标记 `ack_synced=1`。
- `test_fleet_service_cloud_sync_disabled_by_default_and_isolated_on_remote_500(tmp_path)`：
  - 未写 `cloud-sync.json` 时 `FleetService.start()` 不启动 `fleetd-cloud-sync` 线程；
  - 写入损坏 `cloud-sync.json` 或指向恒返回 500 的 mock 服务器时，`FleetService.start()` 正常启动、`status_payload()` 与本地建批不受影响，`stop()` 在 2 秒内干净退出；
  - 确认 `run_inputs.environment_sha256` 完全不受 `cloud-sync.json` 影响。

- [ ] **Step 2: 运行测试确认失败**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py -k "heartbeat or pending_acks or isolated" -v`
Expected: FAIL（`CloudSyncClient` / `CloudSyncWorker` 尚未定义）。

- [ ] **Step 3: 实现 `CloudSyncClient`、`CloudSyncWorker` 并挂载到 `FleetService`**

1. 在 `pi_factory/fleet_cloud_sync.py` 实现 `CloudSyncClient` 与 `CloudSyncWorker`（使用 `urllib.request.build_opener(_NoRedirectHandler)` 禁用重定向以防重定向泄露 `Authorization` 头，单次请求 `timeout=8.0`，日志绝不出现 `Authorization` / token 值；每日顺带调用一次 `store.prune_cloud_commands(keep_days=30)`）；
2. 在 `pi_factory/fleetd.py` 的 `FleetService.__init__`/`start`/`stop` 挂载可选 `fleetd-cloud-sync`，`serve()` 响应补充 `"cloudSyncEnabled": bool(service._cloud_sync is not None)`。

- [ ] **Step 4: 运行测试确认通过**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py -v`
Expected: PASS。

- [ ] **Step 5: 提交 Task 4**

```bash
git add pi_factory/fleet_cloud_sync.py pi_factory/fleetd.py tests/test_fleet_cloud_sync.py
git commit -m "feat(fleet): 接入可选出站同步守护线程 fleetd-cloud-sync 与弱网回执补发"
```

---

### Task 5: 全量回归验证与 `current.md` 进度收口

**Files:**
- Modify: `current.md`

**Interfaces:**
- Consumes: Task 1–4 全部提交
- Produces: 更新后的 `current.md` 与全量测试通过记录

- [ ] **Step 1: 运行全量测试套件验证零回归**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests pipeline`
Expected: 全部 PASS，零失败零错误。

- [ ] **Step 2: 执行安全与范围自查**

Run: `git status --short` 及 `git diff main --stat`
Expected: 仅修改计划内文件，无密钥、无临时调试产物、`environment.json` 未被污染。

- [ ] **Step 3: 更新 `current.md` 并提交收尾**

在 `current.md` 更新当前分支 `feat/d54-cloud-sync` 的阶段一完成态与全量 `pytest` 测试记录（保留精简当前态，超约 10 条清理旧条目）。

```bash
git add current.md
git commit -m "docs: 记录 D54 阶段一（pi 侧云端同步与防重账本）完成态"
```
