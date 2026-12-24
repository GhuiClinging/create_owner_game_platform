# D46 · 跨机 OCR 确定性基线与交付状态解耦方案

日期：2026-12-10 ｜ 状态：已开发收敛并完成原场景复现验收（待提交同步）  
问题依据：2026-12-09 双机批次 `d97de2e6-3022-43fb-9eaf-d94361fdcbfe` 中 `slotsnpxpjbwobugp`（`cocos-01`）复盘证据  
决策依据：用户已确认问题一采用 **方案 1A**（补齐局部原分辨率精读 + 双机 macOS 对齐 + 机队版本守卫），问题二采用领域模型解耦；最高约束见 [`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md)

---

## 1. 意图、问题根因与目标边界

### 1.1 实产复盘与根因定位

在 2026-12-09 双机批次中，`cocos-01` 执行并交付的竖屏 Slots 任务 `slotsnpxpjbwobugp` 在执行机侧全部 70 项最终 APK 试玩通过并完成正式封包，但回传中央后却显示为 **`游戏待验／交付待补`**。逐层溯源确认了三个相互独立的结构性缺陷：

1. **跨机 OCR 黑盒依赖未纳入机队基线**：`acceptance_release.py` 将复核规则脚本与 Swift 源码冻结为 `rulesSha256`，但 `tools/android_frame_text.swift` 调用的 Apple Vision 神经网络模型随宿主机 macOS 版本变化。当前中央（`Mac-mini.local`）运行 **macOS 26.6.1（Build `25G76`）**，`cocos-01` 运行 **macOS 27.0（Build `26A425`）**，系统差异在派单前完全不可见，直到跑完 2.5 小时收件复核时才暴露。
2. **场景文案缺少两级局部精读**：`FrameReader.field()` 已为数字（`numeric=True`）和点击控件（`hit_control`）建立了“整图粗读失败 → 局部原分辨率裁剪精读”管线，但普通文字字段（`before` / `after` / `object` / `control`）仅在整图读出**完全为空**时才触发 `region_words()`。对 `slotsnpxpjbwobugp` 实拍原图实测表明：在 macOS 26.6.1 上关闭语言纠错、沿用 Vision 默认版本 3，整图扫描将 Orbitron 字体标题 `CASH OUT?` 错读为 `CASH OUTP (1.00)`；仅按 `regions.before` 裁出原分辨率局部区域（1× 或 2×）重读，即以 1.00 置信度准确识别为 `CASH OUT?`，级联的 7 项待验（3 项结算、3 项重开、`slots.cashOut`）全部恢复通过。
3. **交付结论与正式合格总闸耦合 + 详情接口漏传复核摘要**：
   - `fleetd.py` 只持久化了总开关 `requiredEvidenceOk`（同时绑定 `gameStatus == "passed"`、完整范围、执行成功与全部交付条件），没有单独产出“交付材料与签收本身是否合格”的一等结论；`fleet_batch.playthrough_label()` 只能以 `requiredEvidenceOk` 画右半段标签，导致 14 项交付与签收检查全绿时仍误报为 `交付待补`。
   - `fleetd.FleetService.job_detail()` 构建详情视图时未返回 `recheck` 摘要，导致 TUI 详情弹窗（`FleetLogScreen._replay()`）中的 `playthrough_label(job)` 恒为空字符串，既不显示游戏待验原因（`gameProblems`），也不显示交付阻塞原因。

### 1.2 核心目标（Goals）

1. **统一文字识别两级精读管线**：在保持严格词边界和关闭语言纠错前提下，为所有区域文本匹配与关键状态字段补齐“整图粗读 → 局部原分辨率裁剪精读”统一原语，消除整图降采样对风格化艺术字带来的脆弱性。
2. **跨机 OCR 基线显性化与派单前拦截**：让中央与各 worker 上报 macOS / Vision 运行基线，在 `fleet doctor`、TUI、晨报和派单准入阶段提前暴露并按策略阻断跨大版本漂移。
3. **交付状态与正式合格彻底解耦**：在中央复核结果中拆出独立的 `deliveryOk` 与 `deliveryBlockers`，让标签与详情页准确区分“游戏未过但交付材料齐全”与“交付材料真有缺项”，同时保持正式合格（`requiredEvidenceOk` / `qualified`）统计口径零放松。
4. **详情页诊断信息闭环**：通过 `job_detail()` 透出脱敏复核摘要，让操作员在 TUI 详情页一眼看清游戏待验项原因与交付阻塞项。

### 1.3 非目标（Non-Goals）与反目标（Anti-Goals）

- **非目标**：
  - 不替换 Apple Vision 为第三方 OCR 引擎（已排除方案 1B）；
  - 不新建验收大版本号（不建 v6），不改动提示词模板正文或生图链路；
  - 不放宽 `requiredEvidenceOk` 或 `fleetdb.py` 的正式合格（`qualified`）四要件定义；
  - 不修改 `pathProfile` 的既有字段集合，避免影响 `fleet-job.json` 路径/环境指纹和本机零拷贝判定。
- **反目标（出现即视为实现失败）**：
  - 严禁放宽 `device_witness.matches()` 的完整英文词边界（`EQUIP` 绝不能匹配 `EQUIPPED`），严禁针对特定错字（如 `OUTP`）写硬编码替换；
  - 严禁开启 Apple Vision 的英语语言纠错（`usesLanguageCorrection = true`），避免篡改自创模式名/活动名/道具名；
  - 严禁中央跳过独立原图复核或直接采信执行机自报的 `playthrough-review.json`；
  - 严禁破坏历史已受理订单（v3/v4/v5 rev 2/rev 3）的归档复核，或让旧数据库记录（缺少 `deliveryOk`）、旧 worker 心跳（缺少 `ocrBaseline`）崩溃。

---

## 2. 架构方案对比与选型

### 2.1 问题一（跨机 OCR 漂移与识别脆弱性）方案对比

| 方案 | 做法 | 权衡与结论 |
|---|---|---|
| **方案 1A（已选定）：局部原分辨率精读 + 双机 macOS 对齐 + 机队版本守卫** | ① 在复核器内统一补齐局部区域两级精读，消除整图降采样错读；② 将中央与 worker 的 macOS 版本纳入机队能力上报、体检与派单守卫；③ 运维侧将中央与 `cocos-01` 对齐到同一 macOS 大版本。 | **已采纳**。继续享受 Apple Silicon 原生 Vision 的速度与高准确率，改动聚焦、零第三方权重分发成本，且把跨系统差异从“跑完 2.5h 才爆雷”前移为“派单前可见可拦截”。代价是双机升级 macOS 需保持同步。 |
| 方案 1B（已放弃）：替换为仓库内冻结的第三方 OCR 模型 | 引入 ONNX Runtime / PaddleOCR 或固定版本 Tesseract 权重锁进仓库并纳入 `rulesSha256`，彻底脱离 Apple Vision。 | 跨任意系统 100% 确定，但改造成本高、需全量重测历史截图准确率与游戏艺术字表现，且增加多机模型权重分发与维护负担，性价比低于 1A。 |
| 补丁方案（已排除）：特判错字、放宽词边界、开语言纠错或信任执行机结论 | 针对 `OUTP` 特判、放宽 `matches()`、改 `usesLanguageCorrection=true` 或跳过中央重审。 | 直接破坏防误判边界与中央独立复核信任模型，且换字体/换词必复发。 |

### 2.2 问题二（“交付待补”误报与详情页失明）方案对比

| 方案 | 做法 | 权衡与结论 |
|---|---|---|
| **方案 2A（已选定）：复核数据模型拆分 `deliveryOk` + `deliveryBlockers`，再与游戏结论合成 `requiredEvidenceOk`** | 在 `fleetd.py` 单一事实源拆出独立的交付结论，保留 `requiredEvidenceOk` 为总合格开关；`playthrough_label()` 据此区分“交付合格 / 物料已收 / 候选包已收 / 交付待补”；`job_detail()` 补传复核摘要供 TUI 展示。 | **已采纳**。彻底消除语义过载与双处口径漂移，正式合格统计完全不变，且历史库记录可平滑兼容。 |
| 补丁方案（已排除）：仅在 `playthrough_label()` 内手写交付条件判断 | 不改 `fleetd.py`，在 `fleet_batch.py` 里手动拼 `not deliveryProblems and not missingSignedEvidence ...`。 | 与 `fleetd.py` 形成两套独立口径，后续新增交付检查项必然漏判导致展示与签收不一致。 |

---

## 3. 子方案一 · 统一区域文字两级精读

### 3.1 核心原语设计

在 [`pi_factory/playthrough_v4.py`](../pi_factory/playthrough_v4.py) 与 [`pi_factory/device_witness.py`](../pi_factory/device_witness.py) 中，将原本散落在 `hit_control` 与数字字段上的裁剪回退能力收口为一套通用原语：

1. **`FrameReader.region_text(ref, bounds) -> str`**（`playthrough_v4.py`）：
   - 复读 `self.region_words(ref, bounds)`（已有按 `(sha256, tuple(bounds))` 键缓存，不重复裁剪/不重复调 Vision），过滤 `confidence >= 0.65` 后以空格拼接返回。
   - **重要约束**：当 `tuple(bounds) == (0, 0, 1, 1)`（全屏区域）时直接返回空串或跳过裁剪，避免对整张 1080×2424 画面放大重扫造成无意义耗时。
2. **`field_matches(reader, ref, bounds, label, *, text=None) -> tuple[bool, str]`**（`device_witness.py`）：
   - **第 1 级（零开销热路径）**：若调用方未传 `text`，先用整图缓存 `reader.words(ref)` 拼出 `bounds` 内文字；执行既有 `matches(text, label)`（词边界规则原封不动）。命中即立刻返回 `(True, text)`。
   - **第 2 级（局部原分辨率精读）**：仅当第 1 级未命中且 `tuple(bounds) != (0, 0, 1, 1)` 时，调用 `crop_text = reader.region_text(ref, bounds)`，再执行 `matches(crop_text, label)`；若命中返回 `(True, crop_text)`，否则返回 `(False, crop_text or text)`。
3. **`field_search(reader, ref, bounds, pattern, *, flags=re.I, text=None) -> tuple[re.Match | None, str]`**（`device_witness.py`）：
   - 与 `field_matches` 完全同构，用于正则类非数字关键字段（如 `ownership` 匹配 `OWNED`/`EQUIPPED`/`CLAIMED`，`eligible` 的 `progress/goal` 斜杠对 `(\d+)/(\d+)`，`restart` 的 `hand/round/spin N`）：第 1 级整图未命中正则且为局部区域时，退回 `region_text` 重试一次。

### 3.2 调用点收口与正反向对称性

逐一核对 [`pi_factory/device_witness.py`](../pi_factory/device_witness.py) 中全部文字匹配位置，全部接入同一两级原语，避免出现“按钮有精读、场景无精读”或“正判有精读、反判无精读”的不对称：

| 调用位置（`device_witness.py`） | 涉及字段 / 规则 | 接入方式 |
|---|---|---|
| `fields()`（L244–258） | `eligible` 进度对、`restart` 局数、`ownership` | `progress`/`goal`、`turn` 正则改走 `field_search`；`ownership` 若需要由 `judge` 检查，在 `review()` 前后按规则预期模式做一次 `field_search` 补读（仅未命中时触发）。 |
| `review()` 场景与对象核验（L640–646） | `before_ok`、`after_ok`、`object_ok` | 统一改用 `field_matches`；若第 2 级命中则同步写回 `a["scene"]` / `b["scene"]` / `a["object"]` / `b["object"]`。 |
| `review()` 控件文字校验（L325–349、L647） | `actual_control()` | 若 `a["control"]` 未命中 `row["controlText"]`，先经 `field_matches(reader, before, row["regions"]["control"], row["controlText"])` 回读更新 `a["control"]`，与 `hit_control()` 保持一致。 |
| `review()` 提现打开与结算（L699–707） | `cashOutOpened`（打开前无 `beforeText`、打开后有、确认后无） | 正向与反向检查均走 `field_matches`，保证同一画面在正反判定中口径严格对称，杜绝靠整图漏读蒙混过关。 |
| `review()` 过场/购买/取消可用性（L596、L746、L776–782） | `continuations`、`settledObservation`、`usable` | 全部改走 `field_matches`。 |
| `changed_scene()` 与 `after_ready()`（L888–900） | `was_destination`、`still_origin`、`after_ready` | 全部改走 `field_matches`；依赖 `reader.regions` 按 `(sha256, bounds)` 缓存控制额外耗时。 |
| `_samples()` 静置等待标志（L375–386） | `idle` 模式首帧定位 `beforeText` | 整图未找到 `waiting` 词框时，退回 `reader.region_words(event["before"], item["regions"]["before"])` 定位坐标框。 |
| `Recorder` 实时校验（L1289、L1407–1414） | v4 采集期对象/控件校验 | 统一走 `field_matches`，与复核期口径一致。 |

### 3.3 规则指纹与版本隔离影响

- 修改 `pi_factory/playthrough_v4.py` 和 `pi_factory/device_witness.py` 会改变 `playthrough_v4.RULE_FILES` 计算出的 `rulesSha256`。
- 依据 [`pi_factory/acceptance_release.py`](../pi_factory/acceptance_release.py#L48-L106)：
  - **已受理的历史订单**（含 v4、v5 rev 2 及之前冻结的 v5 rev 3 任务）在 `evidence/run-inputs/acceptance.json` 中固化了当时的 `rulesSha256`、`rulesCommit` 与 `rulesArchiveSha256`，中央重放时自动命中 `state/fleet/acceptance/releases/<sha>.zip` 或历史 Git 提交，**行为 100% 不变**；
  - **新受理的订单**自动固化 D46 后的新 `rulesSha256` 与规则归档；无需升大版本（仍为 `fleetActiveVersion: "5"`, `playthroughRevision: 3`），也不需要改动任何提示词模板或合同覆盖矩阵。
- **性能边界**：对反向检查（如 `changed_scene` 的 `was_destination`/`still_origin`），整图正常未命中时会触发一次局部裁剪 OCR。实施阶段须在 `slotsnpxpjbwobugp` 完整 70 项真实原件上实测总复核耗时增量，确保额外耗时可控（目标增量 ≤ 5 秒，否则对反向全屏区域或复用框做进一步剪枝）。

---

## 4. 子方案二 · 跨机 macOS / Vision 基线守卫（方案 1A）

### 4.1 基线采集与比对原语（`pi_factory/fleet_runtime.py`）

在 [`pi_factory/fleet_runtime.py`](../pi_factory/fleet_runtime.py) 新增两项纯只读原语（进程启动采集一次并缓存，避免每次 30 秒心跳重复拉起子进程）：

1. **`ocr_baseline() -> dict[str, object]`**：
   - 在 macOS 上通过 `sw_vers -productVersion`（失败回退 `platform.mac_ver()[0]`）与 `sw_vers -buildVersion` 采集，返回固定结构：
     ```json
     {
       "engine": "apple-vision",
       "os": "Darwin",
       "macosVersion": "26.6.1",
       "macosMajor": 26,
       "macosBuild": "25G76",
       "arch": "arm64"
     }
     ```
   - 非 macOS 平台返回 `{"engine": "unsupported", "os": platform.system(), "macosVersion": None, "macosMajor": None, "macosBuild": None, "arch": platform.machine()}`。
   - **刻意不改动 `pathProfile`**：保持 `pathProfile` 仍只含 `{repoRoot, outputRoot, environmentSha256}`，不破坏 `fleet-job.json` 合同与 `fleet_receipts.py` 本机零拷贝判断。
2. **`compare_ocr_baseline(coordinator, worker, *, policy="block_major") -> dict[str, object]`**：
   - 合法策略值：`warn`（只告警不阻断）、`block_major`（**默认**：大版本 `macosMajor` 不同时阻断，仅小版本/构建号不同时告警）、`block_exact`（`macosVersion` 任一差异均阻断）。
   - 返回 `{"compatible": bool, "level": "ok" | "warn" | "mismatch" | "unknown", "reason": str | None, "coordinatorVersion": str | None, "workerVersion": str | None}`：
     - 任一方缺失 `ocrBaseline` 或 `macosMajor` 为空（兼容历史老 worker 心跳与纯单元测试假能力对象）：`compatible=True, level="unknown"`（`fleet doctor` 标为告警提示升级 worker）。
     - `macosMajor` 不同：`level="mismatch"`；在 `block_major` / `block_exact` 下 `compatible=False`，在 `warn` 下 `compatible=True`，`reason` 写明如 `OCR 基线大版本不一致：中央 macOS 26.6.1 (25G76) != worker macOS 27.0 (26A425)`。
     - `macosMajor` 相同但 `macosVersion` 不同：`level="warn"`；在 `block_exact` 下 `compatible=False`，其余放行。
     - `macosVersion` 完全一致：`compatible=True, level="ok"`（`macosBuild` 不同仅作只读展示，不阻断）。

### 4.2 上报、中央策略配置与派单准入

1. **仅中央生效的策略配置（不放入 `config/environment.json`，避免破坏环境指纹）**：
   - 经核对代码，`run_inputs.environment_sha256()` 会将 `config/environment.json` 与 `config/environment.local.json` 合并后的整份环境计入 `pathProfile.environmentSha256`，并在派单、执行机校验与 `run-prepared` 三处强制双机逐字节一致。因此策略开关**绝不写入 `config/environment.json`**，以免仅在中央切过渡模式时导致全部 worker 因环境指纹不符被拒单。
   - 改为**纯中央侧运行时配置**（不改变 `environmentSha256`、无需改或重启任何 worker）：
     - 默认策略常量：`DEFAULT_OCR_BASELINE_POLICY = "block_major"`；
     - 支持通过 `fleetd serve --ocr-baseline-policy {block_major,warn,block_exact}` 或环境变量 `PI_FLEET_OCR_BASELINE_POLICY` 覆盖（`fleet service install --role coordinator` 同步支持透传该参数进 LaunchAgent plist）。
2. **能力上报与状态透出**：
   - **Worker（`pi_factory/fleet_worker.py` `build_capabilities()`）**：在能力字典顶层新增 `"ocrBaseline": fleet_runtime.ocr_baseline()`（进程启动缓存一次）。
   - **Coordinator（`pi_factory/fleetd.py`）**：`FleetService.__init__` 采集 `self.ocr_baseline` 并解析 `self.ocr_baseline_policy`；`service_info()` 透出 `ocrBaseline` 与 `ocrBaselinePolicy`；`status_payload()` 对每个 worker 附加只读比对结果 `ocrBaselineStatus`（`viewer` 角色视图一并透出脱敏摘要）。
3. **派单准入与批次预检防浪费（`fleetdb.py` + `fleet_batch.py`）**：
   - `FleetStore.__init__` 新增可选参数 `ocr_baseline: Mapping[str, object] | None = None` 与 `ocr_baseline_policy: str = "block_major"`（默认 `None` 时跳过比对，保证既有 `FleetStore` 单测零破坏）；`FleetService` 实例化时注入。
   - **`FleetStore._matches(job, caps)`**：对需要 Vision 复核的订单（v4 / v5，或未声明旧版 v1/v2），调用 `compare_ocr_baseline(self.ocr_baseline, caps.get("ocrBaseline"), policy=self.ocr_baseline_policy)`；`compatible is False` 时拒领单。`_emit_no_matching()` 在无可用 worker 时写入 `ocrBaselineMismatches` 诊断原因。
   - **`FleetStore.available_engines()`**：同步过滤掉被 `ocrBaseline` 阻断的 worker，防止批次惰性准备（`PREFETCH`）在没有兼容执行机时白白消耗设计种子并调用 Google API 永久注册包名。
   - **`fleet_batch.simulate_capacity()`**：按引擎同时统计 `online` 与 `compatible` 执行机数；存在被基线排除的在线 worker 时发出明确告警 `OCR_BASELINE_MISMATCH`，兼容数为 0 时发出 `NO_MATCHING_WORKER` 告警。

### 4.3 运行态体检、TUI 与晨报观测

- **新增受 `worker_token` 鉴权的只读基线端点（遵循 `decisions/00` §44.7 凭据隔离）**：
  - 保持免鉴权 `GET /v1/health` 最小字段不变，不在 LAN 明文未鉴权接口泄露宿主机 OS 版本与构建号；
  - 在 `fleetd.py` 新增 `GET /v1/worker/baseline`（走 `_require_worker()` 校验 `worker_token`），返回 `{"ok": true, "ocrBaseline": ..., "ocrBaselinePolicy": ...}`。
- **`fleet doctor`（`pi_factory/fleet_cli.py` + `pi_factory/fleet_runtime.py`）**：
  - Coordinator 侧新增检查项 `runtime.ocr_baseline`：读取 `FleetStore` 中所有在线 worker 的 `ocrBaseline` 逐台与中央比对——存在 `compatible=False` 时 `ok=False`；存在 `warn` 或 `unknown` 时 `ok=True, warn=True`；全部一致时 `ok=True`。
  - Worker 侧：若存在 `worker_token`，用 `worker_token` 调用 `GET /v1/worker/baseline` 获取中央基线及当前生效策略并做比对；若尚未 join 缺少 `worker_token`，则输出 `ok=True, warn=True`（仅报告本机版本并提示未连接机队基线）。
- **TUI 机队页（`pi_factory/console/fleet_screen.py`）与晨报（`pi_factory/fleet_batch.py` 第 7 节）**：
  - Worker 行摘要追加 macOS 版本（如 `macOS 27.0`），存在 `warn` / `mismatch` 时标注 `OCR基线不一致`；晨报第 8/9 节同步写入人工对齐提醒。

### 4.4 上线前一次性运维前置步骤（双机对齐）

当前实测中央 `Mac-mini.local` 为 `macOS 26.6.1 (25G76)`，`cocos-01` 为 `macOS 27.0 (26A425)`。若直接以默认 `block_major` 上线，中央将主动拦截 `cocos-01` 接单直至对齐。上线顺序：
1. **方式一（推荐）**：先将中央 `Mac-mini` 升级到 `macOS 27.0` 与 `cocos-01` 对齐，确认双机 `fleet doctor` 的 `runtime.ocr_baseline` 全绿后直接以默认 `block_major` 上线；
2. **方式二（过渡期）**：若暂缓升级中央 macOS，可在中央 `fleetd` 启动参数或环境变量中临时设为 `PI_FLEET_OCR_BASELINE_POLICY=warn`（仅告警不阻断，不改 `environment.json`、不动 worker；此时子方案一的局部原分辨率精读已消解 `CASH OUT?` 这类降采样错读），待中央完成 macOS 升级后去掉覆盖恢复默认 `block_major`。

---

## 5. 子方案三 · 交付材料与正式合格解耦及详情页诊断补全

### 5.1 证据复核与中央结论拆分（`dispatcher.py` + `fleetd.py`）

1. **拆清 `dispatcher._post_run_evidence_checks()` 的底层耦合（[`pi_factory/dispatcher.py`](../pi_factory/dispatcher.py#L2125-L2127)）**：
   - 现状中，当 `playthrough["gameStatus"] == "failed"` 时，`_post_run_evidence_checks()` 直接把 `playthrough["gameProblems"]` 混入 `problems` 并返回 `"ok": False`（供 `_execute_pi()` 判 `evidence_failed`）。若不拆清这层耦合，`fleetd.py` 一旦依赖 `recheck["ok"]` 判交付，任何 `gameStatus == "failed"` 的任务都会把游戏故障污染进 `deliveryBlockers`，使 `游戏待修／物料已收` 永远不可达。
   - **根因拆分做法**：在 `_post_run_evidence_checks()` 内将游戏失败项（`game_failure_problems`）与合同/证据/交付问题（`contract_problems`）分开收集：
     - 保留既有 `"problems": [*game_failure_problems, *contract_problems]` 与 `"ok": not problems` 语义 **100% 不变**，确保 `_execute_pi()` 与全部既有 dispatcher 单测零回归；
     - 新增 `"contractProblems": contract_problems`（不含 `gameProblems`）；在 `fleetd.py` 追加 `delivery_name_problems` 时同时追加进 `recheck["problems"]` 和 `recheck["contractProblems"]`（异常兜底分支同样写入 `contractProblems`）。
2. **在 [`pi_factory/fleetd.py`](../pi_factory/fleetd.py#L1430-L1456) `process_completions()` 落盘独立交付字段与正式合格总闸**：

| 检查项 | 归属 `deliveryOk`（交付材料与签收） | 归属 `requiredEvidenceOk`（正式合格总闸） | 未满足时的 `deliveryBlockers` 摘要 |
|---|:---:|:---:|---|
| 必传签收文件与三大目录齐全（`not missingSignedEvidence`） | ✅ | ✅（经 `deliveryOk`） | `缺少签收证据：<列表>` |
| 外层 ZIP 已签收且 SHA 校验通过（`receiptState == "zip_verified"`） | ✅ | ✅（经 `deliveryOk`） | `尚未收到已校验外层 ZIP` |
| 合同与交付证据复核无误（`not recheck["contractProblems"]`，含合同清单、五图/图标/名称硬项、同源重建与拦截 `candidatePartial`，**不含 `gameProblems`**） | ✅ | ✅（经 `deliveryOk`） | 展开 `recheck["contractProblems"]`（去重） |
| 外层八项 ZIP 结构无误（`not zipProblems`） | ✅ | ✅（经 `deliveryOk`） | 展开 `zipProblems` |
| 签收视图/解压无异常（`not recheck["deliveryProblems"]`） | ✅ | ✅（经 `deliveryOk`） | 展开 `recheck["deliveryProblems"]` |
| 试玩五图源截图指纹与去重无误（`not play["deliveryProblems"]`） | ✅ | ✅（经 `deliveryOk`） | 展开 `play["deliveryProblems"]` |
| 生产结果元数据自洽（`status in ("success", "partial")`、`task_id == job["id"]`、`zip_path` 匹配） | ✅ | ✅（经 `deliveryOk`） | `production-result 元数据或 ZIP 路径不符` |
| 静态检查器无硬错误（仅允许 `posters/icons/gameplay warnings:`） | ✅ | ✅（经 `deliveryOk`） | 列出非告警检查器报错行 |
| 游戏试玩结论通过（v3+ 时 `play["gameStatus"] == "passed"`）与 `recheck["ok"] is True` | ❌（解耦） | ✅ | —（归属 `playthrough.gameProblems`） |
| 完整验收范围（v3+ 时 `play["scope"] == "full"`） | ❌（解耦） | ✅ | — |
| 执行终态成功（v3+ 时 `job["state"] == "succeeded"` 且 `production["status"] == "success"`） | ❌（解耦） | ✅ | — |
| 无未验项与阻塞项（`not unverified_items` 且 `not blockers`） | ❌（解耦） | ✅ | — |

- 新增字段：
  - `recheck["deliveryOk"] = bool(not delivery_blockers)`
  - `recheck["deliveryBlockers"] = delivery_blockers`（字符串列表，按发生顺序去重）
- 保留字段：`recheck["requiredEvidenceOk"]` 字段名与真假判定**与改造前完全等价**，[`pi_factory/fleetdb.py`](../pi_factory/fleetdb.py#L2134-L2139) 的 `qualified` SQL 查询**零改动**，正式合格口径丝毫不放松。

### 5.2 双段标签映射与历史数据兼容（`pi_factory/fleet_batch.py`）

重构 [`pi_factory/fleet_batch.py`](../pi_factory/fleet_batch.py#L916-L930) 的 `playthrough_label(job)`，右半段不再直接把“非正式合格”一概叫成 `交付待补`：

| `gameStatus` | 验收范围 `scope` | `deliveryOk` | `requiredEvidenceOk` | 展示标签（`playthroughLabel`） | 含义 |
|---|---|:---:|:---:|---|---|
| `passed` | `full` | `True` | `True` | `游戏通过／交付合格` | 正式合格（计入 `qualified`） |
| `passed` | `full` | `True` | `False` | `游戏通过／待收尾`（或 `物料已收`） | 罕见：游戏和交付包均全，仅执行态 `partial` 或 `unverified_items` 非空，不计正式合格 |
| `pending` / `failed` | `full` | `True` | `False` | `游戏待验／物料已收` / `游戏待修／物料已收` | 包与 14 项交付证据齐全无错，卡点只在游戏试玩（如 `slotsnpxpjbwobugp`）；不计正式合格 |
| 任意 | `manual` | `True` | `False` | `<游戏态>／候选包已收` | 精简单已收齐候选 ZIP，待人工复核（沿用 D43 约定） |
| 任意 | `full` / `manual` | `False` | `False` | `<游戏态>／交付待补` | 真正缺少签收文件、ZIP 损坏/未收、逃生候选包、标题/五图/图标硬错误 |

- **历史库记录向后兼容**：当读取升级前写入数据库的历史行（`recheck` 中不含 `"deliveryOk"` 键）时：
  - 若 `requiredEvidenceOk is True` → `交付合格`；
  - 若 `scope == "manual"` 且 `receiptState == "zip_verified"` 且无既有错误列表 → `候选包已收`；
  - 否则沿用旧逻辑回退为 `交付待补`，保证既有单测（含 `tests/test_console_fleet.py` 中手工构造的旧格式 fixture）零回归。

### 5.3 详情接口与 TUI 诊断补全（`fleetd.py` + `console/fleet_screen.py`）

1. **修复 [`pi_factory/fleetd.py`](../pi_factory/fleetd.py#L325-L350) `job_detail()` 漏传复核摘要**：
   - 在 `job_detail()` 返回的 `view` 中新增精简、脱敏后的 `recheckSummary`（或精简 `recheck` 对象，经 `fleet_events.clean_fields()` 清洗），包含：
     - `requiredEvidenceOk`、`deliveryOk`、`deliveryBlockers`、`deliveryProblems`、`missingSignedEvidence`、`zipProblems`、`problems`、`checkerWarnings`（仅保留告警行）；
     - `playthrough` 摘要：`version`、`scope`、`gameStatus`、`passedCount`、`totalCount`、`gameProblems`（最多前 20 条 + 溢出计数）、`deliveryProblems`。
2. **补全 [`pi_factory/console/fleet_screen.py`](../pi_factory/console/fleet_screen.py#L479-L485) `FleetLogScreen._replay()`**：
   - 使用 `job.get("playthroughLabel") or playthrough_label(job)` 显示双段结论；
   - 读取 `job.get("recheckSummary") or job.get("recheck") or {}`：
     - 当游戏非 `passed` 时，输出 `试玩结论：<passedCount>/<totalCount>` 及 `gameProblems` 摘要；
     - 当 `deliveryOk is False` 时，输出 `交付阻塞：` 与 `deliveryBlockers`；
     - 继续展示非阻断 `checkerWarnings`。

### 5.4 合同与冻结约束同步

- **保持既有冻结试玩合同原字节不变**：`docs/contracts/D43-2-v3-最终试玩合同.md` 与 `docs/contracts/D43-v5-自主生产合同.md` 均受 `config/acceptance-profiles.json` SHA-256 锁定，且 `物料已收` / `交付待补` 属于机队中央控制面与晨报的展示口径，不影响 pi 执行提示词；因此不改动冻结试玩合同，避免触发无意义的模板覆盖与合同哈希变更。
- **同步冻结约束清单**：实施完成时在 [`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md) 新增 **§53（D46 跨机 OCR 确定性基线与交付状态解耦）**，冻结跨机基线策略默认值（`block_major`）、两级精读不放宽词边界红线，以及 `交付合格` / `物料已收` / `候选包已收` / `交付待补` 四类展示语义与正式合格统计零放松边界。

---

## 6. 实施拆分、验收测试矩阵与上线顺序

### 6.1 分批任务拆分（实施阶段按 TDD 逐项推进）

| 任务 | 涉及文件 | 核心交付 |
|---|---|---|
| **Task 1：区域文字两级精读原语与调用收口** | `pi_factory/playthrough_v4.py`、`pi_factory/device_witness.py`、`tests/test_playthrough_v4.py`、`tests/test_device_witness.py` | 新增 `FrameReader.region_text()`、`field_matches()`、`field_search()`；全量收口 §3.2 全部调用点；新增合成错读回退与词边界防放宽单测；在本机 macOS 26.6.1 上用新尺子回放 `slotsnpxpjbwobugp` 原件验证 70/70 全过且耗时增量可控。 |
| **Task 2：跨机 OCR 基线采集、派单守卫与体检** | `pi_factory/fleet_runtime.py`、`pi_factory/fleet_worker.py`、`pi_factory/fleetd.py`、`pi_factory/fleetdb.py`、`pi_factory/fleet_batch.py`、`pi_factory/fleet_cli.py`、`tests/test_fleet_runtime.py`、`tests/test_fleet_worker.py`、`tests/test_fleetd.py`、`tests/test_fleet_batch.py` | 新增 `ocr_baseline()` 与 `compare_ocr_baseline()`；中央支持 `--ocr-baseline-policy` / `PI_FLEET_OCR_BASELINE_POLICY`（默认 `"block_major"`，不动 `config/environment.json`）；接入能力上报、`service_info`、`_matches()` + `available_engines()` + `simulate_capacity()`、受 `worker_token` 鉴权的 `GET /v1/worker/baseline` 及 `fleet doctor` `runtime.ocr_baseline`。 |
| **Task 3：交付状态与正式合格解耦及详情补全** | `pi_factory/dispatcher.py`、`pi_factory/fleetd.py`、`pi_factory/fleet_batch.py`、`pi_factory/console/fleet_screen.py`、`tests/test_fleet_receipts.py`、`tests/test_fleet_batch.py`、`tests/test_console_fleet.py` | `_post_run_evidence_checks()` 拆出不含 `gameProblems` 的 `contractProblems`（保持 `ok`/`problems` 兼容）；`fleetd` 拆出 `deliveryOk` / `deliveryBlockers`；更新 `playthrough_label()`（含旧库兼容）；`job_detail()` 透出脱敏 `recheckSummary`；TUI 详情弹窗展示 `gameProblems`、`deliveryBlockers` 与机队页 macOS 基线提示；晨报第 7–9 节补基线提示。 |
| **Task 4：文档、冻结约束与全量回归** | `decisions/00-生产约束清单.md`（新增 §53）、`docs/整体设计.md`、`current.md` | 保持冻结的 v3/v4/v5 合同文件原字节不变（不触发合同字节锁与模板覆盖变更）；补写 §53；在干净工作区跑全量测试、`tests/test_console_fleet.py`（`.venv/bin/python`）、双引擎 `dispatcher preflight` 与 `run --dry-run`。 |

### 6.2 验收测试矩阵（实施完成门槛）

| 验收维度 | 必过验证项 |
|---|---|
| **OCR 精度与防回归** | ① 合成单测：整图返回 `CASH OUTP`、局部裁剪返回 `CASH OUT?` → 命中通过；② 合成单测：整图与局部均返回 `EQUIPPED`，目标 `EQUIP` → 严格拦截（词边界不放宽）；③ 全屏区域 `[0,0,1,1]` 不触发裁剪；④ 反向检查（`changed_scene` / `cashOutOpened`）整图漏读但局部存在目标词 → 正确识别未离开原画面（零假阳性）；⑤ 本地真实原件回放：在 macOS 26.6.1 本机重放 `output/26-12-09/slotsnpxpjbwobugp` 原图与台账，从 63/70 恢复至 **70/70 通过**且总耗时增量 ≤ 5 秒；同日 Unity 真包 `output/26-12-09/slots1mhkvt0y5nuh` 回归保持 **70/70 通过**。 |
| **历史规则隔离** | 已冻结 v4 与 v5（rev 2 / rev 3 旧 `rulesSha256`）订单仍命中 `acceptance_release` 归档，不因新规则变更报错或篡改旧单判定。 |
| **跨机基线守卫** | ① `block_major` 下 26.6.1 vs 27.0 在 `_matches()` 拒领单、在 `available_engines()` 过滤且 `simulate_capacity()` 报 `OCR_BASELINE_MISMATCH` 告警，不白耗设计种子与包名，单任务排队触发 `ocrBaselineMismatches` 事件；② `block_major` 下 27.0 vs 27.0.1 放行并告警；③ `warn` 下 26.6.1 vs 27.0 放行并告警且 `environmentSha256` 不变；④ `block_exact` 下 27.0 vs 27.0.1 阻断；⑤ 缺失 `ocrBaseline` 的老 worker 兼容不报错；⑥ `GET /v1/worker/baseline` 未带或错带 token 返回 401，带 `worker_token` 返回 200，`GET /v1/health` 不泄露 OS 版本；⑦ 双端 `fleet doctor` 正确输出 `runtime.ocr_baseline`。 |
| **交付解耦与 TUI** | ① 模拟 `slotsnpxpjbwobugp`（14 项交付全绿 + `gameStatus="pending"`）→ `deliveryOk=True`、`requiredEvidenceOk=False`、`playthroughLabel="游戏待验／物料已收"`、`qualified=0`；② 模拟 `gameStatus="failed"` 且交付材料全绿 → `recheck["ok"]=False`（不破坏 `_execute_pi()`）、`contractProblems=[]`、`deliveryOk=True`、`deliveryBlockers=[]`、`playthroughLabel="游戏待修／物料已收"`、`qualified=0`；③ 任一交付硬项失败（缺文件/坏 ZIP/逃生候选包/标题错）→ `deliveryOk=False`、`deliveryBlockers` 非空、`playthroughLabel="……／交付待补"`；④ 精简单 → `候选包已收`；⑤ 历史无 `deliveryOk` 记录兼容；⑥ `.venv/bin/python -m pytest tests/test_console_fleet.py` 全过，验证 `FleetLogScreen` 渲染 `gameProblems` 与 `deliveryBlockers`。 |
| **全量回归** | `/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests pipeline` 全绿（干净提交态 0 失败）；双引擎 `dispatcher preflight` 与 `run --dry-run` 全绿。 |

### 6.3 上线与双机部署顺序

1. 评审通过本方案后，按 Task 1–4 实施并完成本地全量验收；
2. 提交并推送至 `gitea`，同步更新 `cocos-01` 工作区；
3. 按 §4.4 执行中央 `Mac-mini` macOS 升级对齐（若暂缓升级，仅在中央 `com.linkcat.pi.fleetd` 环境变量或启动参数中临时设 `PI_FLEET_OCR_BASELINE_POLICY=warn`，不改动 `config/environment.json`）；
4. 重启中央 `com.linkcat.pi.fleetd` 及双机 `com.linkcat.pi.fleet-worker` LaunchAgent，确认双机心跳的 `repoCommit`、`environmentSha256`、`ocrBaseline` 全部一致且双端 `fleet doctor` 通过。

### 6.4 交由实施阶段决定的工程细项

- `recheckSummary` 的精确裁剪条数上限（建议 `gameProblems` 保留前 20 条并附 `gameProblemsTotal`）与 TUI 文本换行格式；
- `changed_scene()` 反向裁剪的实测耗时基准测试与必要时的区域缓存微调；
- `fleet_cli.py status` 文本输出中 `ocrBaseline` 列的紧凑排布格式。
