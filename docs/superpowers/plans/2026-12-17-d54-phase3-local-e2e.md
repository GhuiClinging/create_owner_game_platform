# D54 阶段三（路线 1）本机全真联调与轻量收尾实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 完成 `pi` 与 `linkcatserver` 两项轻量收尾，并用“临时 PostgreSQL + 临时 Redis + 轻量模拟 Consul + 未改业务代码的真实编译 `lc-admin-server`（含嵌入 Vue SPA）+ 传输层弱网代理 + 隔离真实 `fleetd`”在本机零线上凭据、零扣费跑通全部 7 项弱网冒烟、真实 PG 回归与安全脱敏审计，最终在双仓功能分支完成干净的本地提交并落盘验收报告。

**Architecture:** 先补齐 `pi` 侧 `fleetd.service_info().cloudSyncEnabled` 与 `fleet doctor --role coordinator` 只读自检，以及 `linkcatserver` 侧迁移文档；随后把纯标准库 HTTP 桩（`MockConsulServer`、`FaultInjectionProxy`）抽为可离线单测的 `tools/d54_local_stubs.py`，由 `tools/d54_local_e2e.py` 编排完整真二进制本机联调栈（支持自动冒烟与 `--interactive` 浏览器实点），最后跑双仓全量测试门禁并归档验收报告。

**Tech Stack:** Python 3（`/opt/homebrew/Caskroom/miniconda/base/bin/python3`，纯标准库 + `pytest`）、PostgreSQL（本机 `initdb`/`pg_ctl`/`psql`）、Redis（`redis-server`）、Go（`go build -mod=readonly -tags="jsoniter adminui"`、`go test`）、Node/pnpm（`make admin-stage`、`make admin-web-check`）。

**Spec:** `docs/D54-内部后台网页版控制台接入设计方案.md`（重点 §8.3 与 §9）

## Global Constraints

- `pi` 仓零新增 Python 第三方依赖；所有 Python 命令与测试使用 `/opt/homebrew/Caskroom/miniconda/base/bin/python3`。
- 严禁执行真实收费 `dispatcher run` / `resume`；联调 `fleetd` 不挂真实 worker，不触发外网大模型或 Google 包名注册请求。
- 严禁修改 `lc-admin-server` 业务代码以迎合联调；严禁修改 `config/environment.local.json`；严禁向生产 `state/fleet/fleet.sqlite3` 写入任何联调数据。
- 严禁在代码、日志、代理审计缓存、PG 表记录、测试输出或验收报告中泄露机器令牌明文、管理员令牌明文或 `/Users/` 等本机绝对路径（`fleetd.log` 启动路径除外，但仍禁含任何令牌）。
- 联调产物全部落入独立临时目录并使用动态空闲环回端口；脚本退出时 `finally` 必须回收全部子进程（`fleetd`、`lc-admin-server`、`redis-server`、`postgres`）。
- 阶段 3A 止步于双仓各自功能分支（`pi`: `feat/d54-cloud-sync`，`linkcatserver`: `feat/pi-fleet-console`）的本地干净提交与验收报告；**不自动 `git push` 或合并 `main`**。

## Review Focus

1. **`cloud-sync.json` 非布尔 `enabled` 或损坏/超大 JSON**：运维手改写错 `"enabled": "true"` 或漏逗号时，`inspect_cloud_sync_config` 与 `fleet doctor --role coordinator` 必须返回 `ok: false` 并给出脱敏原因，绝不能静默误报“未开启”放行，同时 `load_cloud_sync_config` 维持严格闭态返回 `None`（Task 1 测试固定）。
2. **磁盘与运行态反向漂移及双重告警叠加**：当磁盘已关闭同步但运行中 `fleetd` 仍报 `cloudSyncEnabled: true`，或同时存在“令牌文件权限过宽（`0644`）+ 运行态不一致”时，`fleet doctor` 必须报 `ok: true, warn: true` 且保留两条告警信息不被覆盖（Task 1 测试固定）。
3. **模拟 Consul 协议边界（前导斜杠、CAS 冲突、阻塞监听退出）**：`/linkcat/admin_server/server_base_config` 带前导 `/`、`PUT ?cas=` 版本不匹配须返回 `200` + `false` 且不修改原值、`GET ?index=N` 阻塞等待须在写入或服务关闭时立刻唤醒释放连接（Task 3 测试固定）。
4. **弱网代理零令牌留存与 `fail_ack_500_then_drop` 确定性拦截**：代理审计记录绝不存储 `Authorization` 原始令牌头；`fail_ack_500_then_drop` 仅在传输层拦截 `/commands/:id/ack` 返回 HTTP 500 后切为断连（零改写 JSON），消除 Smoke Test 3 在 `pollSeconds=2` 内的竞态（Task 3 测试固定）。
5. **隔离 `fleetd` 零污染与全量进程回收**：联调 `fleetd` 显式传入 `--config <tmp>/e2e-environment.json`（dummy `google_api_key_path` 与 18 个空字体家族目录）、`--reports-dir <tmp>/reports`、`--scan-seconds 3600 --scheduler-seconds 3600`，避免触发外网包名接口或写入仓库 `reports/`，并在 `finally` 确认全部子进程已终止（Task 4 实跑固定）。

## File Map

| 仓库 | 操作 | 路径 | 职责 |
|---|---|---|---|
| `pi` | 修改 | `pi_factory/fleetd.py` | `FleetService.service_info()` 增加 `cloudSyncEnabled` |
| `pi` | 修改 | `pi_factory/fleet_cloud_sync.py` | 新增 `CloudSyncInspection` 与 `inspect_cloud_sync_config()` 并与 `load_cloud_sync_config()` 共用严格校验 |
| `pi` | 修改 | `pi_factory/fleet_cli.py` | `command_doctor`（coordinator）新增 `cloud_sync` 只读检查项 |
| `pi` | 修改 | `tests/test_fleet_cloud_sync.py` | 补齐 `service_info`、`inspect_cloud_sync_config` 与 `fleet doctor` 5 分支及脱敏单测 |
| `linkcatserver` | 修改 | `backend/deploy/db/migrations/README.md` | 补齐 `20261217_add_pi_fleet_tables.sql` 迁移与验证/回退说明 |
| `pi` | 新建 | `tools/d54_local_stubs.py` | 纯标准库 `MockConsulServer` 与 `FaultInjectionProxy` |
| `pi` | 新建 | `tests/test_d54_local_e2e_stubs.py` | `MockConsulServer` 与 `FaultInjectionProxy` 离线单测 |
| `pi` | 新建 | `tools/d54_local_e2e.py` | 本机全真联调栈编排、7 项弱网冒烟、SPA/RBAC/审计与 `--interactive` 模式 |
| `pi` | 新建/修改 | `reports/D54-阶段三本机全真联调与验收报告.md`、`reports/README.md`、`current.md` | 正式验收报告与索引/看板同步 |

---

### Task 1: `fleetd` 透出 `cloudSyncEnabled` 与 `fleet doctor` 云端同步自检（`pi` 仓）

**Files:**
- Modify: `pi_factory/fleetd.py:322-334`
- Modify: `pi_factory/fleet_cloud_sync.py:60-180`
- Modify: `pi_factory/fleet_cli.py:30-41,763-820`
- Test: `tests/test_fleet_cloud_sync.py`

**Interfaces:**
- Consumes: `fleet_cloud_sync.load_cloud_sync_config`, `fleetd.FleetService._cloud_sync`, `fleet_worker.FleetClient.status()`
- Produces:
  - `FleetService.service_info()` 新增键 `"cloudSyncEnabled": bool(self._cloud_sync is not None)`
  - `fleet_cloud_sync.CloudSyncInspection`（`@dataclass(frozen=True)`，含 `enabled: bool`, `ok: bool`, `warn: bool`, `detail: str`, `agent_id: str | None = None`, `server_url: str | None = None`, `token_mode: int | None = None`，**绝不设 `token` 字段**）
  - `fleet_cloud_sync.inspect_cloud_sync_config(token_dir: Path | str) -> CloudSyncInspection`
  - `fleet_cli.command_doctor`（仅 `args.role == "coordinator"`）输出 `checks` 项 `name == "cloud_sync"`

- [ ] **Step 1: 在 `tests/test_fleet_cloud_sync.py` 末尾编写失败测试**

新增 3 个测试函数（全覆盖 5 分支、Review Focus #1/#2、零令牌泄露与零外网请求）：
1. `test_service_info_exposes_cloud_sync_enabled(tmp_path)`: 未配置时 `service.service_info()["cloudSyncEnabled"] is False`；配置有效 `cloud-sync.json` + `cloud-agent-token` 后 `is True`。
2. `test_inspect_cloud_sync_config_branches_and_redaction(tmp_path)`:
   - 缺文件 / `enabled: false` → `ok=True, warn=False, enabled=False`；
   - 损坏 JSON / `"enabled": "true"` / 非 `https://` URL / 带 `user:pass@` URL / 非法 `agentId` / 缺令牌或含非法字符 → `ok=False`，且 `detail` 与 `repr(insp)` 绝不含测试令牌或 URL 密码；
   - 合法配置 + 令牌权限 `0o600` → `ok=True, warn=False, enabled=True`；
   - 合法配置 + 令牌权限 `0o644` → `ok=True, warn=True, enabled=True`（提示 `chmod 600`）。
3. `test_fleet_doctor_coordinator_cloud_sync_checks(tmp_path, capsys)`: 通过 `fleet_cli.main(["doctor", "--role", "coordinator", "--state-dir", ..., "--token-dir", ..., "--broker", "http://127.0.0.1:9999", "--skip-runtime"])` 并 mock `FleetClient.health`/`FleetClient.status` 与 `urllib.request.urlopen`（断言从未发起外网调用），验证：
   - 未开启且运行态 `cloudSyncEnabled=False` → `cloud_sync` 为 `ok=True, warn=False`；
   - 有效 `0600` 且运行态 `True` → `ok=True, warn=False`；
   - 宽松权限 `0644` + 运行态 `False`（双重告警）→ `ok=True, warn=True`，`detail` 同时包含权限提示与重启 `fleetd` 提示；
   - 磁盘关闭但运行态 `True`（反向漂移）→ `ok=True, warn=True`（提示重启 `fleetd`）；
   - 启用但缺令牌 → `ok=False`，整条 `doctor` 返回退出码 `1`，且 stdout 绝不含令牌明文。

- [ ] **Step 2: 运行新增测试确认按预期失败**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py -k "service_info_exposes or inspect_cloud_sync or doctor_coordinator_cloud_sync" -v`
Expected: FAIL（`AttributeError` / 缺少 `cloudSyncEnabled` 与 `inspect_cloud_sync_config`）。

- [ ] **Step 3: 实现 `service_info`、`inspect_cloud_sync_config` 与 `command_doctor` 检查项**

- `pi_factory/fleetd.py:322-334`: `service_info()` 返回字典新增 `"cloudSyncEnabled": bool(self._cloud_sync is not None)`。
- `pi_factory/fleet_cloud_sync.py:60-180`: 抽取内部 `_parse_cloud_sync_dir(token_dir: Path | str) -> tuple[CloudSyncConfig | None, CloudSyncInspection]`，令 `load_cloud_sync_config` 与 `inspect_cloud_sync_config` 共用同一套严格校验；用 `stat.S_IMODE(token_path.stat().st_mode) & 0o077 != 0` 判定宽松权限；所有错误/告警详情做脱敏，不回显令牌或带凭据 URL。
- `pi_factory/fleet_cli.py`: 导入 `fleet_cloud_sync`；在 `command_doctor` 的 `coordinator` 分支中，先读取本机 `status()` 提取 `svc`（无论 `store` 是否成功，均提取 `running_cloud_sync_enabled: bool | None`），再调用 `fleet_cloud_sync.inspect_cloud_sync_config(token_dir)` 并按判定矩阵合并运行态漂移告警，写入 `_add("cloud_sync", ...)`。

- [ ] **Step 4: 运行单测确认全部通过**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_fleet_cloud_sync.py -v`
Expected: 全部 PASS（原 31 项 + 新增 3 项 = 34/34）。

- [ ] **Step 5: 在 `pi` 仓提交 Task 1**

```bash
git add pi_factory/fleetd.py pi_factory/fleet_cloud_sync.py pi_factory/fleet_cli.py tests/test_fleet_cloud_sync.py
git commit -m "feat(d54): expose cloudSyncEnabled in service_info and fleet doctor check"
```

---

### Task 2: 补齐 `linkcatserver` 数据库迁移说明文档（`linkcatserver` 仓）

**Files:**
- Modify: `/Users/openclaw/workspace/linkcatserver/backend/deploy/db/migrations/README.md:1-15`
- Reference: `/Users/openclaw/workspace/linkcatserver/backend/deploy/db/migrations/20261217_add_pi_fleet_tables.sql`

**Interfaces:**
- Consumes: `20261217_add_pi_fleet_tables.sql` 中定义的表、索引与触发器名称（`t_pi_fleet_agents`、`t_pi_fleet_commands`、`idx_pi_fleet_cmd_poll`、`idx_pi_fleet_cmd_created`、`touch_updated_at`）。
- Produces: 运维与测试服上线可直接复制执行的迁移与核验段落。

- [ ] **Step 1: 在 `backend/deploy/db/migrations/README.md` 顶部新增「游戏机队控制台（2026-12-17）」一节**

紧接 `# PostgreSQL 增量变更` 标题之后，按该文件既有中文风格补充：
- 适用范围：已有 `linkcat_server` 库备份后人工执行 `deploy/db/migrations/20261217_add_pi_fleet_tables.sql`（新空库直接执行 `postgres.sql` 与 `insert.sql`）；应用启动只同步权限，不自动建表；
- 变更对象：新建 `t_pi_fleet_agents`、`t_pi_fleet_commands`，新增 `idx_pi_fleet_cmd_poll`、`idx_pi_fleet_cmd_created`，补建/绑定 `touch_updated_at` 触发器；
- 备份与执行命令：`pg_dump -Fc` + `psql -h PG地址 -U 数据库用户名 -d linkcat_server -v ON_ERROR_STOP=1 -f deploy/db/migrations/20261217_add_pi_fleet_tables.sql`；
- 核对 SQL：查 `information_schema.tables`、`pg_indexes`、`pg_trigger` 确认两表、两索引、两触发器齐全；
- 安全回退说明：线上紧急熔断无需删表（关闭 Consul 开关或停 `fleetd` 云端同步即可）；确认弃用时先备份再按需 `DROP TABLE IF EXISTS t_pi_fleet_commands, t_pi_fleet_agents;`；
- 隔离库验证命令：设置 `PG_TEST_DSN` 运行 `go test ./internal/lc-admin-server/repo ./internal/lc-admin-server/service -run PiFleet -count=1 -v`。

- [ ] **Step 2: 逐名核对并提交（不推送）**

Run（在 `/Users/openclaw/workspace/linkcatserver`）:
`git diff backend/deploy/db/migrations/README.md` 与 `git status -s`
Expected: 仅 `README.md` 变更，所有表/索引/触发器名与 `20261217_add_pi_fleet_tables.sql` 完全一致。

```bash
git -C /Users/openclaw/workspace/linkcatserver add backend/deploy/db/migrations/README.md
git -C /Users/openclaw/workspace/linkcatserver commit -m "docs(db): document pi fleet tables migration"
```

---

### Task 3: 本机联调 HTTP 桩与弱网故障代理（`tools/d54_local_stubs.py`）

**Files:**
- Create: `tools/d54_local_stubs.py`
- Test: `tests/test_d54_local_e2e_stubs.py`

**Interfaces:**
- Consumes: 仅 Python 标准库（`http.server`, `http.client`, `socketserver`, `threading`, `urllib.parse`, `base64`, `json`, `time`, `dataclasses`）。
- Produces:
  - `MockConsulServer(initial_kv: Mapping[str, bytes] | None = None, *, host: str = "127.0.0.1", port: int = 0)`
    - 属性：`base_url: str`、`port: int`、`registered_services: list[dict]`
    - 方法：`start() -> None`、`stop() -> None`、`get_raw(key: str) -> bytes | None`、`put_raw(key: str, value: bytes) -> int`
    - 协议端点（全部归一化前导 `/`）：
      1. `GET /v1/kv/<key>`（单键返回 `[{"Key", "CreateIndex", "ModifyIndex", "LockIndex": 0, "Flags": 0, "Value": base64}]` + `X-Consul-Index`；支持 `?index=<n>&wait=<dur>` 在 `current_index <= n` 时阻塞等待 `Condition` 直到写入或 `stop()`；不存在返回 404）；
      2. `GET /v1/kv/<prefix>?recurse=true`（前缀匹配返回列表，空返回 404，含 `X-Consul-Index`）；
      3. `PUT /v1/kv/<key>`（支持 `?cas=<ModifyIndex>`：不存在时仅 `cas==0` 成功，存在时仅 `cas==current.ModifyIndex` 成功；成功写入并自增全局 `ModifyIndex`、唤醒全部 watch 并返回 HTTP 200 + `true`，冲突返回 HTTP 200 + `false`）；
      4. `DELETE /v1/kv/<key>`（删除并自增索引，返回 `true`）；
      5. `PUT /v1/agent/service/register` 与 `PUT /v1/agent/service/deregister/<id>`（记录状态并返回 HTTP 200）；
      6. `GET /v1/health/service/<name>`（支持 `?index=<n>` 阻塞直到 `stop()`，返回 `[]` + `X-Consul-Index`）。
  - `FaultInjectionProxy(upstream_base_url: str, *, host: str = "127.0.0.1", port: int = 0)`
    - 故障模式集合：`VALID_PROXY_MODES = ("pass", "drop_all", "fail_ack_500", "fail_ack_500_then_drop", "return_500_all", "slow_delay")`
    - 属性：`base_url: str`、`port: int`、`mode: str`、`delay_ms: int`
    - 方法：`start() -> None`、`stop() -> None`、`set_mode(mode: str, *, delay_ms: int = 0) -> None`、`records() -> list[dict]`、`clear_records() -> None`、`ack_500_count() -> int`
    - 控制端点：`GET /_proxy/mode`、`POST /_proxy/mode`（JSON `{"mode": "...", "delayMs": 0}`，供 `--interactive` 模式人工切换）
    - 传输与审计规则：纯传输层转发（**绝不修改业务 JSON 载荷**）；`fail_ack_500` 放行 `/sync` 但拦截 `/commands/.../ack` 返回 HTTP 500；`fail_ack_500_then_drop` 拦截首次 `/ack` 返回 500 后原子切为 `drop_all`；`drop_all` 直接关闭连接（模拟断网）；审计记录仅存 `method/path/mode/status/reqBody/respBody/at`，**绝不保存 `Authorization` 头**。

- [ ] **Step 1: 编写 `tests/test_d54_local_e2e_stubs.py` 失败测试**

通过 `importlib` 加载 `tools/d54_local_stubs.py`，编写 4 组测试：
1. `test_mock_consul_kv_leading_slash_recurse_and_cas`: 预置 `linkcat/admin_server/server_base_config`；带前导 `/` 的 `GET /v1/kv//linkcat/admin_server/server_base_config` 与不带 `/` 均返回 200 及 base64 原值；`?recurse=true` 缺键返回 404；`PUT ?cas=0` 首次建 `linkcat/admin_server/pi_fleet` 返回 `true`，二次 `PUT ?cas=0` 返回 `false` 且不覆盖，按实际 `ModifyIndex` `PUT ?cas=<idx>` 返回 `true` 并递增 `ModifyIndex`；`DELETE` 后 404。
2. `test_mock_consul_blocking_watch_and_service_endpoints`: 后台线程发 `GET /v1/kv/foo?index=<cur>&wait=5s` 阻塞，主线程 `PUT /v1/kv/foo` 后 1 秒内立即唤醒并返回新 `X-Consul-Index`；验证 `PUT /v1/agent/service/register`、`deregister` 返回 200；验证 `GET /v1/health/service/lc-package-server?index=1` 在 `stop()` 时立即释放不挂死。
3. `test_fault_proxy_modes_and_deterministic_ack_drop`: 对本地 dummy 上游测 `pass`、`return_500_all`（HTTP 500）、`drop_all`（连接异常断开）、`slow_delay`（延迟 ≥ 150ms）、`fail_ack_500`（`/sync` 200、`/commands/c1/ack` 500）、`fail_ack_500_then_drop`（拦截 1 次 `/ack` 返回 500 后自动切为 `drop_all`，`ack_500_count() == 1`），以及 `POST /_proxy/mode` 切换接口。
4. `test_fault_proxy_audit_omits_authorization_header`: 发送带 `Authorization: Bearer super_secret_token_xyz` 的请求，断言 `json.dumps(proxy.records())` 绝不含 `super_secret_token_xyz` 或 `Authorization`，且 `reqBody`/`respBody` 保持原样未改写。

- [ ] **Step 2: 运行单测确认失败**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_d54_local_e2e_stubs.py -v`
Expected: FAIL（`tools/d54_local_stubs.py` 尚不存在）。

- [ ] **Step 3: 实现 `tools/d54_local_stubs.py`**

使用 `ThreadingHTTPServer`（`daemon_threads = True`、`allow_reuse_address = True`）实现 `MockConsulServer` 与 `FaultInjectionProxy`；所有阻塞 watch 用带 `stop_event` 检查的 `threading.Condition` 封装并在 `stop()` 中 `notify_all()` 确保瞬时关闭不卡退出。

- [ ] **Step 4: 运行单测确认全部通过**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests/test_d54_local_e2e_stubs.py -v`
Expected: 4/4 PASS（耗时 < 2s）。

- [ ] **Step 5: 提交 Task 3**

```bash
git add tools/d54_local_stubs.py tests/test_d54_local_e2e_stubs.py
git commit -m "feat(d54): add local mock Consul and fault-injection proxy stubs"
```

---

### Task 4: 本机全真联调驱动脚本（`tools/d54_local_e2e.py`）与 7 项弱网冒烟实跑

**Files:**
- Create: `tools/d54_local_e2e.py`

**Interfaces:**
- Consumes:
  - Task 3: `tools/d54_local_stubs.py` 的 `MockConsulServer`、`FaultInjectionProxy`
  - Task 1: `pi_factory.fleetd`（`service.cloudSyncEnabled`）、`pi_factory.fleet`（`doctor --role coordinator`）
  - `linkcatserver` 仓库既有脚本与路由（**零业务代码修改**）：`make admin-stage`、`go build -mod=readonly -tags="jsoniter adminui" ./cmd/lc-admin-server`、`deploy/db/{postgres.sql,insert.sql,migrations/20261217_add_pi_fleet_tables.sql}`、`/admin/api/v1/{auth/login,health,pi-fleet/*,pi-fleet-agent/*}`
- Produces:
  - 可执行 CLI：`python3 tools/d54_local_e2e.py --linkcatserver-root /Users/openclaw/workspace/linkcatserver [--interactive] [--json-out <path>] [--skip-pg-go-tests]`
  - 自动化模式退出码：`0` 表示全部建表校验、PG Go 测试、7 项弱网冒烟、SPA/RBAC/`fleet doctor` 与脱敏审计 100% 通过；非 `0` 表示任一断言失败；退出前 `finally` 必杀全部子进程并删临时目录。

- [ ] **Step 1: 实现 `tools/d54_local_e2e.py` 的临时基础设施编排层**

构建以下独立组件（纯标准库，全部落入 `tempfile.TemporaryDirectory(prefix="d54-e2e-")`）：
1. **临时 PostgreSQL（`TempPostgres`）**：`initdb -A trust -U postgres -E UTF8` + `pg_ctl -o "-h 127.0.0.1 -p <port> -k <tmp>/pgsock" start`；创建主联调库 `linkcat_server` 并导入 `postgres.sql` + `insert.sql`；另建隔离校验库 `linkcat_mig_check` 导入基线（移除两张新表后）再连续两次执行 `20261217_add_pi_fleet_tables.sql`，验证幂等性、两索引与 `touch_updated_at` 触发器更新生效；使用 `PG_TEST_DSN=postgres://postgres@127.0.0.1:<port>/linkcat_server?sslmode=disable` 执行 `go test ./internal/lc-admin-server/repo ./internal/lc-admin-server/service -run PiFleet -count=1 -v`。
2. **临时 Redis（`TempRedis`）**：`redis-server --bind 127.0.0.1 --port <port> --save "" --appendonly no --dir <tmp>/redis`，轮询 `redis-cli ping == PONG`。
3. **编译并启动真实 `lc-admin-server`（`AdminServerProcess`）**：执行 `make -C <linkcatserver> admin-stage`，再在 `<linkcatserver>/backend` 执行 `go build -mod=readonly -tags="jsoniter adminui" -o <tmp>/bin/lc-admin-server ./cmd/lc-admin-server`；预置 `MockConsulServer` 3 个启动键（`linkcat/admin_server/server_base_config` 指向临时 PG `sslmode: "disable"` 与临时 Redis、`saas_admin_enabled: false`；`linkcat/common/notify_config`: `{}`；`minigame/server`: `{}`）；以 `-web-http-port <port> -consul-addr http://127.0.0.1:<consul_port>` 启动并将 stdout/stderr 重定向到 `<tmp>/logs/admin.log`，轮询 `GET /admin/api/v1/health` 200。
4. **隔离真实 `fleetd`（`IsolatedFleetd`）**：读取 `config/environment.json` 生成 `<tmp>/e2e-environment.json`，仅覆写 `android.google_api_key_path` → `<tmp>/dummy-google-api-key`（空文件）、`assets.font_library` → `<tmp>/dummy-fonts`（按 `config/font-library-lock.json` 创建 18 个空目录）、`assets.reference_images_lobby` → `<tmp>/dummy-refs`、`workspace.output` → `<tmp>/output`；以 `--host 127.0.0.1 --port <port> --config <tmp>/e2e-environment.json --state-dir <tmp>/state --output-dir <tmp>/output --token-dir <tmp>/tokens --reports-dir <tmp>/reports --scan-seconds 3600 --scheduler-seconds 3600` 启停（不挂真实 worker），写入 `<tmp>/tokens/cloud-agent-token`（`0600`）与 `cloud-sync.json`（`allowLoopbackHttp: true`、`pollSeconds: 2`、`serverUrl: proxy.base_url`）。

- [ ] **Step 2: 实现 7 项弱网冒烟 + SPA/RBAC/`fleet doctor`/脱敏审计 + `--interactive` 模式**

按 D54 §8.3.5 矩阵逐项实跑并强断言（Admin API 用带 `http.cookiejar.CookieJar` 的客户端登录 `admin/admin3`；本地 TUI 直连 `fleetd` `/v1/batches` 与 `/v1/status`）：
- **Smoke 1（双入口共存 + 容量预检）**：`POST /pi-fleet/simulate`（选 `slots`/`cocos`/count=1）≤5s 收 `acked` 含 `orders/workers`；TUI 建批 `b_tui_1` 后 ≤5s `overview.activeBatch.id == "b_tui_1"` 且 `createdBy is None`；网页提交 `POST /pi-fleet/batches` 返回非零 `errCode`；随后 TUI 停掉 `b_tui_1` 并等 `overview.activeBatch is None`。
- **Smoke 2（撞车拒单）**：代理切 `drop_all`；网页提交 `create_batch` 入箱；TUI 在本地 `fleetd` 建批 `b_tui_2`；代理切 `pass`；≤5s 网页指令收敛为 `rejected` 且 `errorCode == "batch_active_conflict"`；核查 SQLite 活跃批次数为 1 且仅含 `b_tui_2`；TUI 停掉 `b_tui_2` 并等收敛。
- **Smoke 3（回执断网防重烧钱）**：代理切 `fail_ack_500_then_drop`；网页提交 `create_batch`（得 `cmd_3`, `batch_3`）；等 `proxy.ack_500_count()` 递增；立即直查 SQLite `cloud_commands` 断言 `ack_synced == 0` 且该 `batch_3` 存在、PG `status == "claimed"`；代理切 `pass`；断言下轮 `/sync` 携带 `pendingAcks` 含 `cmd_3`、PG 收敛 `acked`、SQLite 收敛 `ack_synced == 1`，且 SQLite 中新建批次数始终为 1（零重复建批）。
- **Smoke 4（重启不失忆 + 租约过期重领幂等）**：接续 Smoke 3 停掉 `batch_3` 并确认 `ack_synced == 1`；重启 `fleetd`（复用 `<tmp>/state`）；在测试 PG 执行 `UPDATE t_pi_fleet_commands SET status='claimed', claim_expires_at = NOW() - interval '5 seconds', expires_at = GREATEST(expires_at, NOW() + interval '60 seconds'), acked_at = NULL WHERE command_id = <cmd_3>`；等待同步后断言 PG 重回 `acked` 且 SQLite 批次数零增长。
- **Smoke 5（保质期防僵尸 + 长有效止损）**：① 代理 `drop_all` 提未过期 `create_batch` 后恢复 `pass` 验证放行并停批；再切 `drop_all` 提 `create_batch`（`cmd_exp`），PG 拨 `expires_at = NOW() - interval '5 seconds'`，切 `pass` 验证 PG 标为 `expired` 且 SQLite 无此批次与账本记录；② 新建活跃批 `b_stop`，切 `drop_all` 提 `stop`（TTL 1800s），PG 模拟断网 2 分钟（`created_at`/`expires_at` 前移 120s），切 `pass` 验证 ≤5s 停批收敛 `acked`；再对已终结 `b_stop` 下发 `stop` 验证返回 `acked`（`result.noop is True`, `result.reason == "batch_already_terminal"`）。
- **Smoke 6（三色灯切换）**：① `online`；② 切 `drop_all` **真实等待 >21s** 断言 `fluctuating`、拦截 `simulate`/`batches` 且放行 `stop` 入箱；③ PG 拨 `last_seen_at = NOW() - interval '190 seconds'` 断言 `offline` 且 `snapshot` 非空保留断网前数据；④ 切 `pass` 计时断言 ≤20s 恢复 `online` 且随后心跳继续推进 `lastSeenAt`。
- **附加核对（SPA、RBAC、`fleet doctor`）**：① `GET /` 返回 HTTP 200 且含 HTML 入口；② 在测试 PG 预置仅含 `admin:pi-fleet:read` 的 `e2e_reader` 与仅含 `admin:pi-fleet:write` 的 `e2e_writer`（复用 `admin3` 哈希）真实登录验证权限矩阵；③ 对 `<tmp>/tokens` + `<tmp>/state` 实跑 `fleet doctor --role coordinator --skip-runtime --skip-route-probe` 验证 `0600` 通过、`0644` 报 `warn`、缺令牌报 `fail`。
- **Smoke 7（故障隔离、鉴权与脱敏审计）**：① 代理切 `return_500_all` 期间本地 `fleetd` `status`/建批/停批全通；② 错令牌请求 `/pi-fleet-agent/sync` 返回 HTTP 401；③ `POST /pi-fleet/config` 关 `enabled=false` 后合法令牌请求 `/sync` 立即返 HTTP 503；④ 停掉 `lc-admin-server` 后本地 `fleetd` 仍 100% 正常响应；⑤ 全量扫描代理审计记录、`admin.log`、`fleetd.log`、PG `t_pi_fleet_agents` 与 `t_pi_fleet_commands`，断言零令牌明文（全部文件/表）且云端载荷/`admin.log`/PG 表中零 `/Users/` 路径。
- **`--interactive` 模式**：停在已连通绿灯态，打印 `http://127.0.0.1:<admin_port>`（`admin/admin3`）与 `curl -X POST http://127.0.0.1:<proxy_port>/_proxy/mode -d '{"mode":"drop_all"}'` 命令，监听 `SIGINT`/`SIGTERM` 后统一走 `finally` 清理。

- [ ] **Step 3: 实跑 `tools/d54_local_e2e.py` 全自动验证并核对零残留**

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 tools/d54_local_e2e.py --linkcatserver-root /Users/openclaw/workspace/linkcatserver --json-out prep/scratch/d54-e2e-result.json`
Expected: 退出码 `0`；JSON 结果中 `schemaFresh`、`schemaMigration`、`pgGoTests`、`smoke1`–`smoke7`、`spa`、`rbac`、`fleetDoctor`、`securityAudit` 全部 `passed: true`；`ps` 无残留临时 `postgres`/`redis-server`/`lc-admin-server`/`fleetd` 进程；`git -C /Users/openclaw/workspace/linkcatserver status -s` 为空。

- [ ] **Step 4: 在 `pi` 仓提交 Task 4**

```bash
git add tools/d54_local_e2e.py
git commit -m "feat(d54): add local full-stack E2E harness with 7 weak-network smokes"
```

---

### Task 5: 双仓全量测试门禁、验收报告归档与本地干净提交

**Files:**
- Create: `reports/D54-阶段三本机全真联调与验收报告.md`
- Modify: `reports/README.md`
- Modify: `current.md`
- Commit existing Phase 3 doc updates on `feat/d54-cloud-sync`: `docs/D54-内部后台网页版控制台接入设计方案.md`、`AGENTS.md`、`docs/整体设计.md`、`docs/superpowers/plans/2026-12-17-pi-cloud-sync.md`、`docs/superpowers/plans/2026-12-17-d54-phase3-local-e2e.md`

**Interfaces:**
- Consumes: Task 1–4 产出的代码、单测、迁移文档与 `prep/scratch/d54-e2e-result.json`。
- Produces: 阶段 3A 正式验收报告、更新后的 `current.md` 与 `reports/README.md`，以及双仓干净的本地功能分支提交（不推送）。

- [ ] **Step 1: 跑通 `linkcatserver` 仓全量非 PG 与前端门禁**

Run（在 `/Users/openclaw/workspace/linkcatserver`）:
1. `make vet`
2. `make test`
3. `make admin-web-check`
4. `cd frontend/admin && node scripts/test-pi-fleet.mjs`

Expected: 4 条命令全部退出码 `0`；`git -C /Users/openclaw/workspace/linkcatserver status -s` 为空（`adminui/dist` 与 `frontend/admin/dist` 均被 `.gitignore` 忽略，零未跟踪脏文件）。

- [ ] **Step 2: 编写验收报告并同步 `reports/README.md` 与 `current.md`**

- 分段写入 `reports/D54-阶段三本机全真联调与验收报告.md`（每段 ≤ 100 行 / 4 KB），包含：
  1. 双仓分支与提交 SHA、阶段 3A 验收结论与边界声明（未推送/未合 `main`）；
  2. 两项轻量收尾验收摘要（`fleet doctor --role coordinator` 与 `migrations/README.md`）；
  3. 本机全真联调拓扑与双建表路径 + `PG_TEST_DSN` 真实 PG Go 测试实测结果；
  4. 7 项弱网冒烟 + SPA/RBAC/`fleet doctor` + 零令牌/零本地路径脱敏审计结果表（附耗时与断言要点，**报告正文严禁出现任何密钥明文或 `/Users/` 路径**）；
  5. 下一步阶段 3B 推送、运维测试服建表发版与正式服切流核对清单。
- 在 `reports/README.md` 的 D 系列报告表末尾追加 `D54-阶段三本机全真联调与验收报告.md` 索引行。
- 更新 `current.md`：刷新“当前态”至阶段 3A 完成并附双仓测试/联调记录与报告路径（删超限旧条目保持精炼）。

- [ ] **Step 3: 在 `pi` 仓提交全部文档与报告，确认两仓工作区干净后跑 `pi` 全量测试门禁**

先提交文档与报告，避免 `test_unity_expiry_probe_and_recovery_with_cocos_queued` 等用例因 `repoDirty` 报脏树差异：

```bash
git add docs/D54-内部后台网页版控制台接入设计方案.md AGENTS.md docs/整体设计.md \
  docs/superpowers/plans/2026-12-17-pi-cloud-sync.md \
  docs/superpowers/plans/2026-12-17-d54-phase3-local-e2e.md \
  reports/D54-阶段三本机全真联调与验收报告.md reports/README.md current.md
git commit -m "docs(d54): record phase 3 design, plan, and local E2E acceptance report"
```

Run: `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests pipeline`
Expected: 全量通过（0 failed）；`git status -s` 为空（`prep/scratch/` 不入库）；`git -C /Users/openclaw/workspace/linkcatserver status -s` 为空；`config/environment.local.json` 无改动；**不执行 `git push` 或 `git merge`**。
