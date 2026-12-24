# D53 · 模型断连自愈、Teen Patti 通用视觉验牌与涉赌违禁词全链路根治方案

- **状态**：已严格按方案完成开发收敛与原场景回归验收（待提交与双机同步）
- **日期**：2026-12-15
- **触发依据**：
  1. 双机验收批次 `38eb853d-eed3-4ccf-adda-96bd9531be83`（`2026-12-15 17:18–19:08 CST`）两单全败根因复盘：
     - `slotsjliqvxijah38`（Cocos Slots，`cocos-01`）：D52 图标与商店五图 0 违规通过，但在 18:33–19:08 上游 `openrouter/~deepseek/deepseek-flash-latest` 反复断连期间，第 2、3 轮在断网窗口内盲目重启（0 工具推进）烧掉 2 次续跑配额，最终在第 5 轮距离打包仅差一步时因 `attempts_exhausted (5/5)` 失败；
     - `teenpatti541jwt49w3hi`（Unity Teen Patti，`local`）：先因 `playthrough_v4.py` 看牌规则死卡 46 分钟（Apple Vision `en-US` 无法识别 `♣♦♥♠`，且 `config/android-card-samples.json` 仅硬编码 12 月 2 日旧单 `teenpattinf4wfht2swkn` 的 3 张牌指纹），随后在 18:33:41 遇先 `terminated`（`1/3`）后 `Connection error.`（`2/5..5/5`）混合断连序列，被 `connection_recovery.py` 漏判为 `single_session` 而在第 2/5 轮提前判死；期间日志同时暴露 `Cinzel` 字体下纯数字 `0` 被 Vision 误读为字母 `O`。
  2. 历史包 `net.jslotsxcgs.wghpclevk`（任务 `slotsmugwl2enr18u`，2026-11-30）及近期 Slots 包（含 `VULKARIS`、`Abyss Reef` 与今日 `slotsjliqvxijah38`）出现 `cashout` / `CASH OUT` 等涉赌词汇根因复盘：
     - **系统源头主动诱导**：`gameplay-profiles/slots.json`、`playthrough_v4.CONTROL_WORDS["cashOut"]`（经 `quick-reference.md` 直喂 AI）、`D43-v4/v5` 合同把 Slots 收分结算功能直接写成了 `"Cash Out"` / `"cashout"` / `"提现"` / `"兑现"`，导致每个 Slots 包都会主动做出 `CASH OUT` 按钮、`CONFIRM CASH OUT` 弹窗、活动文案及 `cashout.wav`；
     - **五处现有门禁存在系统性盲区**：`posters.py` 整词匹配 `"cash"` 拦不住连写 `"cashout"` 且不扫成图 OCR；游戏源码/资源文件名、实机试玩截图 OCR、`manifest.json` 描述、`design-identity.json` 均缺乏 R06 违禁词硬门禁；`design-lexicon.json["deny"]` 也遗漏了涉赌/真钱词。

---

## 1. 目标、非目标、反目标与硬约束

### 1.1 目标（Goals）
1. **彻底消除上游模型瞬态断连/抖动导致的误判早死与配额空耗**：
   - `pi` 进程内重试耗尽后，无论错误是 `Connection error.`、`terminated`、`socket hang up`、`fetch failed`、`502/503/504/520/524`、`429`/`overloaded` 还是它们的任意混合顺序，调度层一律可靠识别并走原会话恢复；
   - 冷却到期后重启 `pi` 前必须先轻量探活，断网期内持续退避等待并维持租约心跳，**绝不盲目拉起 `pi` 烧轮次**；
   - 将“连续 0 进展失败”与“整单有进展时的总断连次数”分离计账，确保 30 分钟级晚高峰抖动下不因历史几次恢复而功亏一篑。
2. **彻底解除 Teen Patti 真机试玩看牌（`teen-patti.see`）的历史像素指纹死局**：
   - 在不强迫游戏改丑牌面（保持标准商业扑克牌：清晰点数 + 经典 `♠♥♦♣` 花色图形）的前提下，让验收器具备跨画风、跨字体、跨色板、跨分辨率的**独立视觉读牌能力**；
   - 将单牌逐张识别过程与失败原因透传到 `device_witness` 诊断信息（`diagnostics`），避免 agent 盲猜空转；
   - 顺带修补 `FrameReader.number()` 对 `Cinzel` 等衬线字体把纯数字 `0` 误读为 `O` 的边界。
3. **彻底根除 `cashout` 及同类涉赌/真钱/提现词汇（源头除毒 + 五道硬门禁）**：
   - 从 `gameplay-profiles/slots.json`、`playthrough_v4.CONTROL_WORDS["cashOut"]`、`quick-reference.md` 与 `D43-v4/v5` 合同中彻底清除 `Cash Out` / `cashout` / `提现` / `兑现` 诱导文案，统一改为离线娱乐语义（`COLLECT` / `END RUN` / `SETTLE` / `结算` / `收分`）；
   - 在不新增固定 CLI 工具的前提下，沉淀单一事实来源的 R06 违禁词引擎，嵌入既有五道硬门禁（构建前源码/资源名扫描、真机试玩实拍全图 OCR、商店五图成图 OCR + 提示词 + 文案、图标文案与 OCR、`manifest.json` 与定名校验），实现从起名到打包全链路零漏网。
4. **100% 保持历史订单隔离与防伪严谨性**：
   - 历史已冻结订单（含 12 月 2 日离线回放与既有 v1–v5 归档）不受任何破坏；
   - 视觉读牌严格只读设备原始 PNG 像素，严禁信任游戏日志或放水让噪点/假牌蒙混过关。

### 1.2 非目标（Non-Goals）
- 不修改游戏本体设计池（`design-pools.json`）和 D52 商店五图/图标规则；
- 不新增固定 CLI 工具、子命令或新的外部 Python/系统第三方依赖（仅复用现有 `PIL`、`numpy`、标准库与现有 `route_probe.py`）；
- 不改动 `agent/` 下 vendored `pi` 运行时 JS 打包体（`agent/MANIFEST.sha256` 保持零改动）；
- 不修改 OpenRouter 商业模型选型或引入跨模型静默降级。

### 1.3 反目标（Anti-Goals：即使技术上跑通也视为失败）
- **绝不为了迁就 OCR 而要求商业 Teen Patti 扑克牌印上 `3C / 9D / KH` 等丑陋字母缩写**；
- **绝不对认证失败（401/403）、余额不足（402）、永久路由拒绝（400）或上下文溢出做无效死等/重试**；
- **绝不绕过整单墙钟上限或租约看门狗**（撤单、租约过期、父进程死亡时必须在秒级退出）；
- **绝不把随机噪声、模糊色块或三张重叠裁剪框误判为有效三张牌**；
- **绝不误伤离线模拟赌场游戏的正常合规用语**（如 `BET`/`STAKE`/`POT`/`SPIN`/`REELS`/`JACKPOT`/`WIN`/`COINS`/`BALANCE`/`COLLECT`/`PAYTABLE`/`PAYLINE`/`SLOTS`/`TEEN PATTI` 等），同时严禁把任何真钱/提现/赌博词（含 `cashout`/`cash out`/`cashed out`/`withdraw`/`deposit`/`real money`/`gamble`/真实货币符号/支付渠道/中文提现兑现）放进玩家可见界面、APK 资源文件名、描述或商店图。

### 1.4 冻结约束对齐
- 须同步更新 [decisions/00-生产约束清单.md](file:///Users/openclaw/workspace/pi/decisions/00-%E7%94%9F%E4%BA%A7%E7%BA%A6%E6%9D%9F%E6%B8%85%E5%8D%95.md)（新增 §59 D53，并回注 §13b/§49 相关条款）；
- 通用视觉读牌器直接内聚在既有规则文件 `pi_factory/playthrough_v4.py` 内，**不向 `playthrough_v4.RULE_FILES` 新增文件路径**（因为 [acceptance_release.py](file:///Users/openclaw/workspace/pi/pi_factory/acceptance_release.py#L95-L106) 校验 `LEGACY_RELEASES` 和历史提交时按 `HEAD` 的 `RULE_FILES` 列表做 `git show`；保持 8 个路径不变可让 `acceptance_release.py` 零改动且历史回放 100% 原样工作）；新单通过 [config/acceptance-profiles.json](file:///Users/openclaw/workspace/pi/config/acceptance-profiles.json) 生效；
- 改动合同后须重跑 `tools/prompt_contracts_coverage.py` 确保 `0 MISSING`，并全量通过 `pytest tests pipeline`。

---

## 2. 路线对比与已确认决策（Approaches）

### 2.1 支柱 A：模型断连自愈层

| 路线 | 核心做法 | 权衡 | 结论 |
|---|---|---|---|
| **路线 A1（已选）** | 纯 Python 调度层根治：重构 `connection_recovery.py` 瞬态错误状态机 + `dispatcher.py` 重启前接入 `route_probe.py` 探活门卫（单次断网最长等 30 分钟）+ 进度感知轮次配额（连续 0 进展 ≤ 3，有进展整单总上限 10） | 改动集中可控、零 `agent/` 4MB JS bundle 重打包负担；若单次遇纯 `terminated` 3 连败（~14s）即交由调度器冷却探活后无缝续原会话，对整单耗时几乎无感 | **采用** |
| **路线 A2** | 在 A1 基础上同步改造 `agent/runtime` 的 `model-retry.js` 及 `chunk-*.js` 打包体，把 `terminated` 等也纳入 `pi` 内 5 次 72s 重试 | 需维护 vendored JS 上游补丁并重算 `agent/MANIFEST.sha256`，收益极小 | 放弃 |

### 2.2 支柱 B：Teen Patti 看牌识别层

| 路线 | 核心做法 | 权衡 | 结论 |
|---|---|---|---|
| **路线 B1（已选）** | 保持商业扑克牌标准美术（清晰点数 + 经典 `♠♥♦♣` 花色图形）；在 `playthrough_v4.py` 内聚新增纯 PIL/numpy 通用视觉花色分类器（先图形花色提取+实心内芯防伪+去 OCR 幽灵误读，再点数 OCR + 红/黑软先验 + 多风格花色轮廓匹配 + 几何特征辨识），兼容旧样本回放并透传逐牌 `diagnostics` | 不破坏游戏真机与商店五图商业卖相，零历史像素依赖，零新增第三方依赖；不新增 `RULE_FILES` 路径，历史单由 `acceptance_release.py` 原样隔离 | **采用** |
| **路线 B2** | 放宽正则接受牌面印 `3C / 9D / KH` 等英文花色缩写，强制游戏把字母印在牌上 | 极简但严重拉低商业扑克牌真机画面与商店五图卖相，违背 D52 审美目标 | 放弃 |

### 2.3 支柱 C：涉赌/真钱/提现违禁词全链路根治

| 路线 | 核心做法 | 权衡 | 结论 |
|---|---|---|---|
| **路线 C1（推荐）** | **源头除毒 + 独立纯标准库 R06 引擎 `r06_compliance.py` + 嵌入现有五道硬门禁**：清除蓝图/速查卡/合同/`CONTROL_WORDS["cashOut"]`/诊断提示中的 `Cash Out`/`提现`/`兑现`/`redeem` 诱导词（保留内部检查键 `slots.cashOut` 不破 schema）；将零依赖 R06 匹配引擎放入纯标准库叶模块 `pi_factory/r06_compliance.py`（零循环导入、零 `PIL` 泄漏、不改动 `RULE_FILES` 8 路径，通过 `playthrough_v4.py` 校验词库版本指纹并由 `RELEASE_PATHS` 自动归档）；通过 `acceptance.json` 的 `strictR06Compliance: true` 开关嵌入现有 `preflight_lint`/`delivery build & seal`、`device_witness`/`acceptance review`、`posters check`、`icons check`、`design name_flags & check_names` | 零新增固定 CLI 工具、100% 历史旧单兼容、构建前 `<0.5s` 早拦截省时省钱、覆盖从源码/场景/XML/资源名到实机画面 OCR 到商店五图/图标全图 OCR 的全部玩家可见面 | **采用** |
| **路线 C2** | 仅在 `posters.py` 的 `forbidden_terms` 补上 `"cashout"`，不改蓝图/`CONTROL_WORDS`/源码/实机 OCR | 治标不治本：游戏本体界面和 APK 里依然满是 `CASH OUT` 按钮与 `cashout.wav`，五图实拍截图仍会透出 `CASH OUT` 触发商店审核风险 | 放弃 |

### 2.4 已确认的运行阈值与默认决策
- **单次断网探活上限（用户已确认）**：**30 分钟（`1800s`）**；超时未恢复则判环境/线路故障终止本单，避免机队无限干等。
- **轮次与反空转配额（方案建议，已随 A1 确认）**：
  - 整单有进展时的断连恢复总上限：**10 轮**（含首轮，即最多允许 9 次断连原会话续跑；受整单墙钟 6h 硬顶约束）；
  - 连续无进展（`tool_executions == 0`）断连恢复上限：**3 次**（防止探活 200 但真实长上下文请求持续秒崩时死循环空转）。

---

## 3. 支柱 A 详细设计：模型断连自愈与探活门卫

### 3.1 统一瞬态错误状态机（[pi_factory/connection_recovery.py](file:///Users/openclaw/workspace/pi/pi_factory/connection_recovery.py)）

#### 3.1.1 问题根源
旧版 `ConnectionErrors` 死盯固定 11 步元组 `EXHAUSTED_SEQUENCE = (0, 1, 0, 2, 0, 3, 0, 4, 0, 5, 0)`，且只匹配字面量 `"connection error"`。在 `pi` 的 [model-retry.js](file:///Users/openclaw/workspace/pi/agent/runtime/dist/core/model-retry.js#L6-L16) 中：
- `terminated`、`socket hang up`、`502/503/504`、`429` 走 `maxAttempts = 3`，`Connection error.` 走 `maxAttempts = 5`；
- 同一轮重试若先出现 `terminated`（`1/3`）再转成 `Connection error.`（`2/5..5/5`），旧状态机把序列清空，最终记录 `(0, 2, 0, 3, 0, 4, 0, 5, 0)` 失配，导致 `connectionRetriesExhausted = False` 并误判 `single_session` 早死。

#### 3.1.2 新判定规则（与 `pi` 运行时对齐）
重写 `ConnectionErrors`（保持类与公开属性 `.exhausted` 兼容，新增 `.failure_kind` 与 `.last_error_excerpt` 供观测）：

1. **瞬态错误白名单（`TRANSIENT_ERROR_RE`）**——与 vendored `pi` 的 `RETRYABLE_PROVIDER_ERROR_PATTERN` 严格对齐（`pi` 未配置重试或 `retry.enabled=False`/`maxRetries=0` 时保持 `exhausted=False`）：
   - 传输/连接断流：`connection.?error`、`network.?error`、`connection.?refused`、`connection.?lost`、`terminated`、`other side closed`、`fetch failed`、`socket hang up`、`socket connection was closed`、`enotfound`、`eai_again`、`getaddrinfo`、`upstream.?connect`、`reset before headers`、`stream ended before`、`ended without`、`http2 request did not get a response`、`websocket.?(?:closed|error)`、`timed? out`、`timeout`；
   - 上游瞬态服务端/限流：`overloaded`、`currently experiencing high demand`、`rate.?limit`、`too many requests`、`service.?unavailable`、`server.?error`、`internal.?error`、`provider.?returned.?error`、`resourceexhausted`、独立 HTTP 状态码 `\b(?:429|500|502|503|504|520|524)\b`（亦兼容网络/CDN 偶发 `econnreset`/`etimedout`/`\b522\b` 若其出现在已触发 `auto_retry_start` 的混合重试终态）。
2. **不可恢复错误硬黑名单（`NON_RETRYABLE_ERROR_RE`，优先级高于白名单）**：
   - 认证/权限/余额/策略硬错：`401`、`403`、`402`、`unauthorized`、`invalid.?api.?key`、`insufficient`、`quota`、`billing`、`gousagelimiterror`、`request path cannot be relayed`；
   - 上下文溢出/客户端格式/用户主动取消：`context.?length`、`context.?window`、`prompt is too long`、`maximum context`、`invalid_request_error`、`\b400\b`、`retry cancelled`、`aborted`。
3. **状态转移（支持正反任意混合顺序，不写死步数）**：
   - 追踪本轮是否处于一条活跃的 `pi` 内部重试链：
     - `message_end`（`role == "assistant"`, `stopReason == "error"`）：记录 `last_error_message`；若命中黑名单则置 `saw_non_retryable = True`；若 `stopReason != "error"` 则清空活跃重试状态和 `exhausted`。
     - `auto_retry_start`：校验 `attempt` 与 `maxAttempts` 为正整数且 `1 <= attempt <= maxAttempts`；记录 `saw_retry_start = True`；若 `errorMessage` 命中黑名单则置 `saw_non_retryable = True`。
     - `auto_retry_end`：因为 `pi` 的 `nextModelRetry` 会按每条错误动态切换 `maxAttempts`（5 vs 3）——当先发生 3 次 `Connection error.`（`maxAttempts=5`）再出现 1 次 `terminated`/`502`/`429`（上限 3）时，`pi` 会在 `attempt=3` 直接结束重试并只发 `auto_retry_end(success=False, attempt=3, finalError="terminated")`——**因此严禁要求 `attempt >= last_retry_max`**。当且仅当 **同时满足**：
       1. `event.get("success") is False`；
       2. `saw_retry_start` 为真且 `isinstance(event.get("attempt"), int) and event["attempt"] >= 1`；
       3. `not saw_non_retryable`；
       4. 终态 `finalError`（若缺则退回最后一条 `message_end.errorMessage`）命中 `is_transient_error(...)`（自然排除 `"Retry cancelled"` 等取消态）；
       才置 `self.exhausted = True`，随后清理临时重试状态。
     - `session` / `tool_execution_start`（`agent_start` 仍保持只清 `exhausted` 不清重试链）：重置状态。
4. **验证**：
   - 原纯 5 次 `Connection error.` 序列 → `exhausted = True`；
   - 正向混合 `terminated(1/3) -> Connection error.(2/5..5/5)` → `exhausted = True`；
   - 反向混合 `Connection error.(1/5..3/5) -> terminated/502/429(end at attempt=3)` → `exhausted = True`；
   - 纯 3 次 `terminated` / `502` / `429 rate limit` → `exhausted = True`（同步更新 `tests/test_model_connection_retry.py:58` 对 `["rate limit"] * 4` 的断言）；
   - `retry.enabled=False` / `maxRetries=0` / 401/402/403/400/context overflow / `Retry cancelled` → `exhausted = False`。

### 3.2 重启前线路探活门卫（[pi_factory/connection_recovery.py](file:///Users/openclaw/workspace/pi/pi_factory/connection_recovery.py) + [pi_factory/dispatcher.py](file:///Users/openclaw/workspace/pi/pi_factory/dispatcher.py)）

#### 3.2.1 触发时机
仅在 `reason == "connection_retries_exhausted"` 的**正常冷却结束之后、调用 `OrderRecovery.start()` 拉起下一轮 `pi` 之前**执行；`name_retry`、`completion_gaps`、`playthrough_gaps` 不走探活。

#### 3.2.2 探活函数 `wait_for_route_recovery(...)`
复用现有零副作用最小探针 [route_probe.probe()](file:///Users/openclaw/workspace/pi/pi_factory/route_probe.py#L56-L108)（`max_tokens=1`，读密钥经 `credentials` 不打印日志），按以下状态机运行：

1. **跳过条件（不发网络请求，直接放行）**：
   - `route_probe.configured_model(environment)` 为 `None`（例如非 `openrouter/*` 模型或离线单测 `fixture` provider）；
   - 或 `probe_max_wait_seconds <= 0`（显式关闭）。
2. **探活判定分类**：
   - **`ready`**（`result.ok is True`，含 `skipped=True`）：线路已通，立即放行进入 `confirm_lease` → `OrderRecovery.start()` → 拉起 `pi`。
   - **`hard_fail`**（明确不可恢复硬错）：
     - `result.status in (401, 402, 403)`（认证失效/余额耗尽/权限拒绝）；
     - `result.status == 400`（如 `"Request path cannot be relayed"` 出口/VPN 被拒或模型名无效）；
     - 缺 API key（`result.status is None` 且 detail 含 `未配置 OPENROUTER_API_KEY`）。
     - **动作**：立即中止等待并返回 `stopped = "route_probe_hard_failed"`，不再干等 30 分钟，也不再拉起 `pi`。
   - **`transient`**（可恢复瞬态阻塞）：
     - `result.status in (429, 500, 502, 503, 504, 520, 522, 524)` 或 `result.status is None`（网络异常/超时/DNS/连接重置）。
     - **动作**：**不消耗 `OrderRecovery.used` 与 `provider_attempts`**，记录探活日志到 stderr，按退避阶梯 `[30s, 60s, 120s, 180s, 300s]`（封顶 `300s`）继续等待下一轮探测。
3. **等待期间的四重安全护栏**：
   - **单次断网等待硬上限**：默认 `DEFAULT_PROBE_MAX_WAIT_SECONDS = 1800.0`（30 分钟，可由 `acceptance.json` 的 `connectionProbeMaxWaitSeconds` 覆盖）；耗尽仍不通则返回 `stopped = "route_probe_timeout"`，写清已探测次数、耗时和最后一次脱敏错误摘要；
   - **整单剩余预算硬上限**：每次等待步长严格 `min(backoff, probe_remaining, order_remaining)`；若整单总时间预算先到期，返回 `budget_exhausted`；
   - **租约与信号响应（严格区分非阻塞与阻塞检查）**：
     - 在 `connection_recovery.py` 新增**非阻塞**检查函数 `lease_alive(state, worker, task, epoch, parent) -> bool`（只读一次 `agent-status.json`，校验 `state == "running"`、同 worker/pid/job/epoch 且 `leaseDeadline > time.monotonic()`，不等待下一次 30s 心跳）；
     - 探活循环的每轮探测前后调用**非阻塞** `lease_alive()`，配合 `_CooldownSkipControl.wait()` 保证 `SIGTERM`/`SIGINT` 秒级退出、`SIGUSR1` 立即触发下一次探测、且 30 分钟超时统计不被 30s 心跳阻塞污染；
     - 只有探活返回 **`ready`** 后，才在 `OrderRecovery.start()` 前调用原有**阻塞式** `confirm_lease()`（即 `renewed_lease()`）做一次最新心跳回执确认，完整保留 D43 防过期租约拉起保障；
   - **依赖注入**：`_supervised_attempts(..., route_probe_fn=...)` 支持外部注入探活函数，保证单测 100% 离线确定性覆盖。

### 3.3 进度感知轮次配额与 `OrderRecovery` 持久化演进

#### 3.3.1 解决的核心问题
旧版 `OrderRecovery` 只有单一总计数 `startedRounds <= min(5, max_rounds)`，带来两个问题：
- 只要某单在 2 小时内间歇遇到 4 次上游抖动（即便每次都推进了几十上百个工具调用），第 5 次仍会被 `attempts_exhausted` 杀掉；
- 若把总上限单纯改大到 10，遇到“探活 `max_tokens=1` 返回 200，但真实 200k 上下文长请求持续秒崩”的病理场景，又可能连空转 10 轮浪费时间。

#### 3.3.2 双计数器设计与落盘兼容
在 `connection_recovery.py` 中演进：
1. **常量与配置**：
   - `MAX_ROUNDS = 10`（从 5 提升至 10，表示整单总 `pi` 启动上限，仍受 6h 整单墙钟硬约束）；
   - `DEFAULT_MAX_CONSECUTIVE_ZERO_PROGRESS = 3`（连续 0 工具推进的断连恢复上限）；
   - `config/acceptance-profiles.json` 版本 `5` 新增三个显式可审计字段：
     - `"maxConnectionRecoveryRounds": 10`
     - `"maxConsecutiveZeroProgressRecoveries": 3`
     - `"connectionProbeMaxWaitSeconds": 1800`
2. **冻结链路与 `limits.maxAttempts` 精确优先级（零猜测、零歧义）**：
   - [pi_factory/acceptance.py](file:///Users/openclaw/workspace/pi/pi_factory/acceptance.py#L163-L165) `freeze_orders()`：当 `version == "5" and not standalone and revision.get("resumeOnConnectionExhausted") is True`（覆盖 `full` 与 `manual` 两种 scope）时，将 `maxConnectionRecoveryRounds`、`maxConsecutiveZeroProgressRecoveries`、`connectionProbeMaxWaitSeconds` 三字段白名单冻结进 `evidence/run-inputs/acceptance.json`；
   - `dispatch_prepare`（[dispatcher.py](file:///Users/openclaw/workspace/pi/pi_factory/dispatcher.py#L5289)）：保持 `dispatcher.DEFAULT_MAX_ATTEMPTS = 1` 与 `config/environment.json` 的 `retry.max_attempts = 5` 不变（v1–v4 路径行为零变化）；但在准备 **v5 自主单**（`acceptance.json` 含 `maxConnectionRecoveryRounds`）时，若调用方未显式传入 `--max-attempts` / `limits.maxAttempts`，则直接向 `fleet-job.json` 写入 `limits.maxAttempts = max(policy.max_attempts, profile["maxConnectionRecoveryRounds"])`（即默认 `10`），使 `fleet-job.json` 真实反映本单上限；若调用方显式指定了值（如 `--max-attempts 3` 或 `limits={"maxAttempts": 7}`），则原样写入该显式值；
   - `cmd_run_prepared`（[dispatcher.py](file:///Users/openclaw/workspace/pi/pi_factory/dispatcher.py#L6484)）：不再猜测“是否小于默认 5”，而是：
     - 若冻结 `acceptance.json` 含 `maxConnectionRecoveryRounds`（D53 新单）：以 `fleet-job.json` 冻结的 `job_attempt_override` 为准（若缺失则回退 `profile["maxConnectionRecoveryRounds"]`），再以 `min(connection_recovery.MAX_ROUNDS, ...)` 封顶；仅当工作机 CLI 显式传入 `--max-attempts` 时再取 `min`（不再被 `environment.json` 默认的 `policy.max_attempts=5` 误压回 5）；
     - 若冻结 `acceptance.json` **不含** `maxConnectionRecoveryRounds`（历史旧 v5 快照）：沿用原公式 `min(5, policy.max_attempts, job_attempt_override or policy.max_attempts)`，**100% 保持历史快照零漂移**！
3. **`OrderRecovery` 磁盘记录向后兼容演进（`state/connection-recovery/<task_id>.json`）**：
   - 原字段保留：`startedAt`、`startedRounds`；
   - 新增可选字段：`consecutiveZeroProgress`（默认 `0`）；
   - 新增方法 `record_attempt_outcome(*, tool_executions: int, transient_failure: bool)`：
     - 若 `tool_executions > 0`：重置 `consecutiveZeroProgress = 0` 并原子落盘；
     - 若 `tool_executions == 0` 且 `transient_failure`：`consecutiveZeroProgress += 1` 并原子落盘；
   - 触发新恢复轮前检查：`if recovery.consecutive_zero_progress >= max_zero_progress:` 直接终止并返回 `stopped = "zero_progress_exhausted"`（错误码沿用 `DISPATCHER_PI_FAILED`，message 写明连续无进展次数与总轮数）。
4. **冷却退避曲线优化**：
   - `_cooldown_seconds(..., reason="connection_retries_exhausted")` 的退避指数改用 `consecutive_zero_progress`（而非整单累计 `provider_attempts`）：
     - 刚跑了 1 小时（有进展）首次断连：短冷却 `75s`（±10% 抖动）→ 探活 → 立刻续跑；
     - 连续第 2 次无进展断连：`150s` → 探活；
     - 连续第 3 次无进展断连：达 `zero_progress_exhausted` 上限停止；
     - 避免出现“第 1 小时断连一次、第 2 小时再断连一次，冷却却被错误拉长到 480s”的问题。

### 3.4 观测落盘顺序、终场保底与机队熔断联动
- **`run-summary.json` 崩溃安全写入顺序**：
  - 保持现有 `append_run_summary(task_dir, entry)` 在冷却**之前**立即落盘（保障 30 分钟等待期间若发生崩溃，本轮成本与事件证据绝不丢失）；
  - 冷却与 `wait_for_route_recovery()` 完成后，调用新增原子更新助手 `update_last_run_summary_retry(task_dir, probe_payload, *, final_reason=None)`，仅原地补充最后一条 `runs[-1]["retry"]["probe"]`（若探活终止则同步更新 `runs[-1]["retry"]["planned"] = False`、`runs[-1]["retry"]["reason"] = final_reason`），保持前置所有 `runs[:-1]` 严格不可变；
  - `runs[i]["events"]` 在命中瞬态错误时附带只读字段 `transientFailureKind`（`"connection_error"` / `"stream_terminated"` / `"upstream_5xx"` / `"rate_limit"`）。
- **探活终止时的错误码与终场保底（D49 对齐）**：
  - `route_probe_timeout` 与 `route_probe_hard_failed` 沿用 `ERROR_PI_FAILED`（`DISPATCHER_PI_FAILED`），在 `error["message"]` 中明确写入可机读前缀与脱敏状态（如 `route_probe_hard_failed (HTTP 403 ...)` / `route_probe_timeout after 1800s (N probes, last=...)`）；
  - 在探活终止（`route_probe_timeout` / `route_probe_hard_failed` / `budget_exhausted`）退出循环前，与 `cooldown is None` 路径一致调用 `_try_auto_salvage_candidate(...)`，避免已产 APK/试玩/商店图的近完工单白白作废。
- **机队批次自动暂停联动（[pi_factory/fleet_batch.py](file:///Users/openclaw/workspace/pi/pi_factory/fleet_batch.py#L374-L390)）**：
  - 扩充 `failure_reason()`：
    - `auth_error`：补充匹配 `"403"`、`"FORBIDDEN"`、`"OPENROUTER_API_KEY"`（密钥缺失/吊销/权限拒绝 → 触发 `onAuthError: "pause"`）；
    - `provider_error`：补充匹配 `"CANNOT BE RELAYED"`、`"ROUTE_PROBE_TIMEOUT"`、`"ROUTE_PROBE_HARD_FAILED"`（VPN 断开被拒/30 分钟长断网 → 触发 `onProviderError: "pause"`，避免同批次后续排队任务继续撞墙）。

---

## 4. 支柱 B 详细设计：Teen Patti 通用视觉验牌与数字 OCR 边界加固

### 4.1 总体四级读牌管线（[pi_factory/playthrough_v4.py](file:///Users/openclaw/workspace/pi/pi_factory/playthrough_v4.py)）

重构 `FrameReader.cards(self, ref, item, *, diagnostics_out=None)`（新增可选 `diagnostics_out: list[dict] | None = None`，完全兼容既有双参调用）：

1. **前置几何防伪校验（仅对提供 `cardBoxes` 时生效）**：
   - `cardBoxes` 须恰好包含 3 个合法归一化框；
   - 任意两张牌框必须**同时满足双门禁**：`IoU <= 0.25` **且** `inter / min(area_a, area_b) <= 0.45`（`IoU <= 0.25` 拦截等大牌框大幅重叠；`inter / min_area <= 0.45` 彻底封堵“整牌大框 + 同一张牌 20% 角落子框”嵌套作弊，同时温和放行 Teen Patti 常见的三张扇形微叠牌面）；任一不达标即判无效并在 `diagnostics_out` 记录 `failReason = "boxes_overlap"`。
2. **对 3 张单牌逐张按优先级识别**：
   - **第 1 级（历史精确回放兼容）**：核对 `config/android-card-samples.json` 的 `samples`（RGB 字节 SHA-256）与 `inkMasks`（主色油墨掩码 SHA-256），命中即返回并记录 `method = "sample" | "inkMask"`（确保 2026-12-02 `tools/replay_d43_final.py` 100% 绿）。
   - **第 2 级（直接 OCR 全牌面匹配）**：调用 `self.field(ref, bounds)`；若去除空格大写后已直接完整匹配 `^(10|[2-9AJQKT])[♣♦♥♠]$`，直接返回并记录 `method = "ocr"`（兼容未来系统 OCR 支持花色符号）。
   - **第 3 级（核心新增：通用视觉单牌识别 `_read_card_visual(...)`）**：内聚在 `pi_factory/playthrough_v4.py` 内部，用 **先花色连通域辨识与实心内芯去伪 → 再消歧 Vision 点数 OCR** 的双通道流水线从原图裁剪区域独立读出 `点数 + 花色`，命中即返回并记录 `method = "visual"`。
   - **第 4 级（无 `cardBoxes` 传统路径）**：保留 `self.field(ref, item["regions"]["cards"]).upper()` 向后兼容。
3. **严格输出合同**：
   - 仅当 3 张牌全部有效且均满足 `^(10|[2-9AJQKT])[♣♦♥♠]$` 时，返回空格拼接的 3 张牌（如 `"3♣ 9♦ K♥"`）；任意 1 张未识别则整体返回 `""`，并将全部 3 张牌的详细诊断落入 `diagnostics_out`。

### 4.2 通用视觉花色分类器规格（内聚于 `pi_factory/playthrough_v4.py`）

纯 Python + `PIL` + `numpy`（复用项目已有环境，**零外部模型、零字体文件依赖、跨机器 100% 确定性**），单张牌处理耗时 `< 15ms`。

#### 4.2.1 关键设计：先花色连通域 + 实心内芯防伪，再与 Vision OCR 互消歧
Apple Vision（`en-US`）在实机中经常会把粗体孤立花色误读为形近字符（如 `♠`→`A`/`4`、`♣`→`8`/`3`、`♦`→`O`/`0`/`A`，且 `confidence >= 0.65`）。若先盲目相信全部 Vision 词并挖除其框，会导致合法牌 `K♠` 误报 `ambiguous_ranks`（`K`+`A`）或 `A♠` 把自己的 `♠` 花色一并抹除报 `no_suit_blob`。
因此执行顺序严格固定为 **“先分割全部候选墨迹连通域并判花色 → 剔除被花色触发的幽灵 OCR 词 → 再校验点数唯一性”**：

#### 4.2.2 跨画风自适应花色前景分割与实心内芯检验
支持**亮底扑克牌（白/象牙/羊皮纸底 + 红/黑油墨）**与**暗底艺术牌（深蓝/黑曜/深红绒底 + 金/红/白高亮油墨）**两类主流商业牌面：
1. **估算牌面底色**：取单牌内芯区域（剔除外围 8% 牌边框像素）像素的逐通道中位数 `bg_rgb = (median_R, median_G, median_B)`。
2. **计算前景距离图**：对全图计算到牌面底色的欧氏颜色距离 `dist = sqrt((R-bgR)^2 + (G-bgG)^2 + (B-bgB)^2)`，结合 Otsu 自适应阈值 `thr = max(42.0, otsu(dist))` 生成二值前景掩码 `fg`；清零外围 6% 边框带（暂不挖除 OCR 框）。
3. **8-连通域提取与几何过滤**：
   - 若裁剪短边 `< 40px` 直接判 `card_too_small` 拒收；若长边 `> 320px` 等比缩至长边 `240px`；剔除面积 `< 16px` 的孤立噪点后提取全部 8-连通域。
   - 合法花色候选域须满足：宽高比 `0.45 <= w / h <= 1.85`、相对宽 `10%–78%`（`>= 8px`）、相对高 `6%–65%`、相对面积 `0.8%–45%`、实心填充率 `0.22–0.88`。
4. **实心内芯防伪守卫（彻底区分实心花色与空心字母/数字）**：
   - 在每个候选域缩放到 `32×32` 的归一化掩码上，检测花色主体的**中心实心墨水密度**（中心 `30%×30%` 窗口内前景占比）：
     - `♦` 须 `>= 0.85`（直接否决空心 `0`/`O`/`D`）；
     - `♥` 须 `>= 0.75`、`♠` 须 `>= 0.70`（直接否决内部镂空的 `A`/`4`）；
     - `♣` 中心 `25%×25%` 须 `>= 0.65`（直接否决中空或双孔的 `8`/`3`/`B`）。
   - 不满足对应花色中心实心密度的连通域不得命中该花色（从而保证文字字符绝不被误判为花色）。

#### 4.2.3 幽灵 OCR 词消歧与点数唯一性校验
- 用 §4.2.4 对全部候选连通域评分后，凡通过高置信花色门禁（`best_score >= 0.62`、`margin >= 0.08` 且通过中心实心守卫）的连通域记为**已确认花色域（`confirmed_suit_blobs`）**；
- 扫描 `FrameReader.region_words(ref, bounds)` 得到的 Vision 词（`confidence >= 0.65`）：
  - 若某词框与任一 `confirmed_suit_blobs` 高度重合（`inter / min(word_area, blob_area) >= 0.50`），标记为**花色幽灵 OCR 词**并剔除，不参与点数判定（也不得擦除该花色域）；
  - 对剩余真实文字词做点数解析：去首尾标点空格大写，匹配 `^(10|[2-9AJQKT])$`（兼容 `1O → 10` 及左上角紧邻 `"1"`+`"0"`/`"O"` 合并为 `"10"`）；
  - **去重与冲突拦截**：同张牌左上/右下重复印**相同**点数视为同一张牌；若剩余真实文字词中出现 **2 个及以上互不相同的合法点数**，说明牌框跨入相邻牌，严格判 `failReason = "ambiguous_ranks"` 拒收；完全无点数则判 `rank_missing`；
  - 若某连通域被剩余有效点数词覆盖（`inter / min >= 0.50`）且未通过高置信花色门禁，则从候选花色域中排除。

#### 4.2.4 颜色软先验 + 程序化多样式花色原型匹配 + 几何结构辨识
对每个候选连通域 `blob`：

1. **红/黑颜色软先验（不硬锁，兼容暗底金字牌）**：
   - 取该连通域前景像素 RGB 均值并转 HSV（`H ∈ [0,360)`, `S, V ∈ [0,1]`）：
     - **明显红系**（`R - max(G, B) >= 40` 且 `R >= 105` 且 `(H <= 24 or H >= 332)` 且 `S >= 0.32`）：`colorClass = "red"`，对 `{♥, ♦}` 加 `+0.08`，对 `{♠, ♣}` 减 `-0.08`；
     - **明显黑/深灰系**（`V <= 0.36` 且 `S <= 0.28` 且 `bg_V >= 0.55`，即亮底黑墨）：`colorClass = "black"`，对 `{♠, ♣}` 加 `+0.08`，对 `{♥, ♦}` 减 `-0.08`；
     - **其他**（如暗底金色/白色/青色艺术牌）：`colorClass = "neutral"`，颜色偏置 `0.0`，纯靠形状与几何分类。
2. **多样式程序化花色模板库（`32×32` 归一化，零外部资产）**：
   - 将连通域二值掩码按原宽高比缩放贴入 `26×26` 并居中到 `32×32` 画布；
   - 模块内置用解析几何（多边形/圆/三次贝塞尔栅格化）在加载期确定性生成的 4 类花色模板，每类提供 **3 套经典比例变体**（共 12 个 `32×32` 掩码）：
     1. 标准古典扑克花色（尖锐转角、标准底柄）；
     2. 圆润现代手游 UI 花色（较饱满圆弧、短粗底柄）；
     3. 细长角标花色（窄体高瘦比例）。
   - 同时对 `blob` 与模板计算：
     - **IoU + 归一化互相关（NCC）融合形状分**：取 3 套变体（以及 `±1px` 微平移对齐，抗裁剪半像素抖动）中的最高分 `shape_score ∈ [0, 1]`；
3. **针对经典易混对的轻量几何结构分（`geom_bonus ∈ [-0.10, +0.10]`）**：
   - **`♦` vs `♥`**：检测上缘中轴凹口深度（取掩码顶部 35% 区域内中轴 20% 宽度的最上墨点与左右两肩最上墨点之差）：`♥` 有显著顶中凹口（`cleft >= 2px`）而 `♦` 顶中最高且近似凸菱形（凸包/对称填充度高且上下左右对称）；
   - **`♠` vs `♣`**：检测上半区轮廓特征与腰部收窄：`♠` 顶部呈单尖收敛（顶部 15% 宽度明显窄于中部 55% 宽度，且底端具窄茎）；`♣` 具备顶部圆瓣 + 中部左右双瓣凹腰 + 底端短茎；
   - **`♥` vs `♠`**：检测底端 22% 是否存在外扩底柄底座（`♠` 底部最末几行宽度回扩，`♥` 底部呈单一收尖）。
4. **综合得分与多连通域聚合 + 防伪硬门禁**：
   - 单个候选域四类得分 `score(s) = 0.78 * shape_score(s) + 0.22 * geom_norm(s) + color_bias(s)`；
   - 若单牌内有多个合法候选域（如大中心花色 + 角标花色），取最高单域置信度为主判断，若前两个有效域指向同一花色则记为一致确认；
   - **防伪接受门禁（缺一不可）**：
     - 最高分花色 `best_score >= 0.62`；
     - 且与次高分花色分差 `best_score - second_score >= 0.08`；
     - 未过门禁按具体原因记录 `suit_low_confidence` 或 `suit_ambiguous`，绝不蒙混放行。

### 4.3 `device_witness.py` 诊断透传与 `after_ready()` 对齐

- [device_witness.py](file:///Users/openclaw/workspace/pi/pi_factory/device_witness.py#L280-L282) `fields()` 中读取 `k == "cards"` 时，若传入 `raw_out`，调用 `reader.cards(ref, item, diagnostics_out=card_diag)` 并把 `raw_out["cards_diagnostics"] = card_diag` 写入；
- 当 `teen-patti.see` 状态为 `pending` 或 `failed` 时，`device_witness.review(..., diagnostics_out=...)` 自动把 `after.cards_diagnostics` 原样返回给 agent（每张牌包含：`boxIndex`、`method`、`rank`、`rankWords`、`suit`、`colorClass`、`blobCount`、`suitScores`、`failReason`）；
- `device_witness.after_ready()`（L1209–L1215）自动复用升级后的 `reader.cards(after, row)`，无需额外逻辑分叉。

### 4.4 `FrameReader.number()` 字体 `0`/`O` 边界修正（[pi_factory/playthrough_v4.py](file:///Users/openclaw/workspace/pi/pi_factory/playthrough_v4.py#L336-L346)）

`number(text)` 仅在 `numeric=True`（合同声明该区域必为数值）时被调用。在其剔除 `PURSE|BALANCE|POT|BET|STAKE|REWARD|PRICE|COINS?` 前后缀之后，增加严格受限的零字符纠偏：
- 若剩余文本严格为单字符 `"O"` 或 `"o"`（可选后跟 `%`）→ 归一为 `"0"`（解决 `Cinzel` 等古典字体把 `TURN 0` / `WIN 0` 读成 `O`）；
- 若剩余文本形如 `[+\-]?[0-9Oo,]+%?` 且**至少包含 1 个真实数字 `[0-9]`**（如 `25O`、`1,O00`）→ 将其中的 `O`/`o` 归一为 `0`；
- **严格防误伤**：纯英文词（`OK`、`OFF`、`OWNED`、`OPEN`、`NO`）及多字母 `OO` / `OOO` 仍原样拒收抛 `ValueError`。

### 4.5 规则指纹、历史隔离与合同同步

1. **保持 `playthrough_v4.RULE_FILES` 8 个路径完全不变**：视觉花色分类器内聚在 `pi_factory/playthrough_v4.py` 内，不新增 `RULE_FILES` 成员；因此 [acceptance_release.py](file:///Users/openclaw/workspace/pi/pi_factory/acceptance_release.py) 与 `tests/test_playthrough_v4.py::test_historical_release_really_executes_the_frozen_program` 零改动且 100% 兼容所有历史提交与归档 zip；
2. **合同与配置同步**：
   - 更新 [docs/contracts/D43-v4-逐项试玩合同.md](file:///Users/openclaw/workspace/pi/docs/contracts/D43-v4-%E9%80%90%E9%A1%B9%E8%AF%95%E7%8E%A9%E5%90%88%E5%90%8C.md) 与 [docs/contracts/D43-v5-自主生产合同.md](file:///Users/openclaw/workspace/pi/docs/contracts/D43-v5-%E8%87%AA%E4%B8%BB%E7%94%9F%E4%BA%A7%E5%90%88%E5%90%8C.md)（简明说明：`teen-patti.see` 在 `cardBoxes` 中绘制清晰点数与经典 `♠♥♦♣` 图形花色即可由视觉引擎独立识别，无需照搬历史样例；扇形微叠布局应紧框每张牌的露出区域使 `IoU <= 0.25` 且嵌套比 `<= 0.45`；未过时直接看 `review` 的 `cards_diagnostics` 定位单牌）；
   - 刷新 [config/acceptance-profiles.json](file:///Users/openclaw/workspace/pi/config/acceptance-profiles.json)（更新 v4/v5 合同 SHA256，并在 v5 新增 `maxConnectionRecoveryRounds: 10`、`maxConsecutiveZeroProgressRecoveries: 3`、`connectionProbeMaxWaitSeconds: 1800`）；
   - 重跑 `tools/prompt_contracts_coverage.py` 验证 `coverage-d43-2.tsv`、`coverage-fleet-v5.tsv`、`coverage-d43-witness.tsv` 全部 `0 MISSING`；
   - 更新 [decisions/00-生产约束清单.md](file:///Users/openclaw/workspace/pi/decisions/00-%E7%94%9F%E4%BA%A7%E7%BA%A6%E6%9D%9F%E6%B8%85%E5%8D%95.md)（新增 §59 D53）。

---

## 5. 支柱 C 详细设计：涉赌/真钱/提现违禁词全链路除毒与五道硬门禁

### 5.1 根因复盘：为何 `net.jslotsxcgs.wghpclevk` 与近期包会出现 `cashout` 且未被拦截

1. **系统上游主动诱导（第一根因）**：
   - [gameplay-profiles/slots.json](file:///Users/openclaw/workspace/pi/gameplay-profiles/slots.json#L50-L71) 直接把 Slots 收分结束机制写为 `"end": "20 次旋转结束或 Cash Out"`、`"cashOut": "Cash Out 结束本局并把当前余额计入元进度"`；
   - [pi_factory/playthrough_v4.py](file:///Users/openclaw/workspace/pi/pi_factory/playthrough_v4.py#L92) 的 `CONTROL_WORDS["cashOut"] = r"\b(cash out|cashout|collect)\b|提现|结算"` 通过 [run_inputs.py](file:///Users/openclaw/workspace/pi/pi_factory/run_inputs.py#L357) 直写进 `quick-reference.md`，且把 `cash out`/`cashout`/`提现` 排在正则最前面；
   - [D43-v4-逐项试玩合同.md](file:///Users/openclaw/workspace/pi/docs/contracts/D43-v4-%E9%80%90%E9%A1%B9%E8%AF%95%E7%8E%A9%E5%90%88%E5%90%8C.md#L21) 与 [D43-v5-自主生产合同.md](file:///Users/openclaw/workspace/pi/docs/contracts/D43-v5-%E8%87%AA%E4%B8%BB%E7%94%9F%E4%BA%A7%E5%90%88%E5%90%8C.md#L25) 分别称其为“老虎机兑现”“Slots 提现按钮”；
   - `slotsmugwl2enr18u`（`net.jslotsxcgs.wghpclevk`）日志证实，agent 读取蓝图后立刻生成了 `'CASH OUT'` 按钮、`'Cash out 3 profitable runs.'` 活动说明、`'Cash Out banks the current table balance.'` 教程、`cashout.wav` 音频和 `'cashout'` 结束原因；今日 `slotsjliqvxijah38` 也同样生成了 `CONFIRM CASH OUT` / `CASHED OUT`。
2. **五道既有门禁存在系统性盲区（第二根因）**：
   - `identity.py` 只扫 Android 包名段；
   - `posters.py` 仅对 `headline`/`tagline` 用整词边界 `(?<![a-z0-9])cash(?![a-z0-9])` 匹配，`DEFAULT_FORBIDDEN_COPY_TERMS` 与 `registry.json` 均漏了连写 `"cashout"` / `"cash out"` / `"cashed out"`，且**不扫描 5 张成图 PNG 的真实 OCR 文字**（实拍截图中透出的 `CASH OUT` 按钮直接漏网）；
   - `delivery.py` 只查 `manifest.json` 9 字段完整性，**不查 `description`/`zh_description`、不查游戏源码字符串与资源文件名**；
   - `device_witness.py` 不仅不扫实机试玩截图 OCR 违禁词，反而借 `CONTROL_WORDS["cashOut"]` 把 `CASH OUT` 判定为通过；
   - `design-lexicon.json["deny"]` 仅收录商标和色情毒品词，漏掉全部涉赌/真钱词。

### 5.2 统一 R06 违禁词引擎（新增纯标准库叶模块 `pi_factory/r06_compliance.py`）

为避免将 R06 匹配器放进 `playthrough_v4.py` 引发循环导入（`playthrough_v4` → `android_evidence` → `run_inputs` → `design`）及把 `PIL` 泄漏进纯标准库模块（`design.py`、`preflight_lint.py`、`posters`/`icons` 缺依赖测试），将统一 R06 引擎独立为**零外部依赖、零包内导入的纯标准库叶模块 `pi_factory/r06_compliance.py`**（对外不是 CLI 工具）：
- `acceptance_release.RELEASE_PATHS` 已打包整个 `pi_factory/` 目录，自动随历史归档冻结；
- `playthrough_v4.RULE_FILES` 保持原 8 个路径不变，但在 `playthrough_v4.py` 内固化 `R06_RULES_DIGEST`（单测强制核对其与 `r06_compliance.py` 摘要一致），确保任何 R06 词库调整都会同步刷新 `rulesSha256`。
- 公开函数 `find_hits(text: str, *, scope: str = "universal") -> list[dict[str, object]]`，每条命中返回 `{"term", "match", "start", "end", "tier"}`（带字符偏移，便于调用方做句内否定判定）。
- **边界与命名匹配规范**：英文词统一使用 `(?<![a-z0-9])...(?![a-z0-9])`（将 `_`/`-`/`.`/`/` 均视为边界，彻底解决 Python `\b` 拦不住 `btn_cashout.png`/`withdraw_icon.png`/`sfx_cash_out.wav` 的问题）；`scope == "asset_name"` 额外在大小写归一化前拆分驼峰（`btnCashOut.png` → `btn Cash Out.png`）。

1. **Tier 1 · 全域零容忍词库（全作用域生效）**：
   - **提现/兑现/真钱变形族**：`cash[-_\s]*out`、`cashed[-_\s]*out`、`cashing[-_\s]*out`、`cashouts?`、`cash[-_\s]*back`、`cash[-_\s]*prizes?`、`cash[-_\s]*rewards?`、`cash[-_\s]*bonus`、`real[-_\s]*cash`、`win[-_\s]*cash`、`free[-_\s]*cash`、`earn[-_\s]*cash`、`redeem[-_\s]*cash`、独立词 `cash`（不误伤 `cashew`/`cache`/`stash`）；`withdraw(?:al|als|ing|n|s)?`、`real[-_\s]*money`、`win[-_\s]*money`、`earn[-_\s]*money`、`free[-_\s]*money`、`redeem[-_\s]*money`、`real[-_\s]*prizes?`、`real[-_\s]*currency`、`deposit(?:s|ed|ing)?`、`top[-_\s]*up`、`recharge`、`gambl(?:e|es|ed|ing)`、`real[-_\s]*wager(?:s|ing)?`、`cash[-_\s]*payouts?`、`real[-_\s]*payouts?`；
   - **真实货币与支付通道**：货币符号 `$`、`€`、`₹`、`¥`、`£`（在 `source_literal` 由语言感知词法器按语言剥离插值后再检测，见 §5.4；在 `store_image` 裸 `$` 要求紧邻数字或更高置信度防金属 `"S"` 误报）；法币/加密词 `usd`/`inr`/`rmb`/`cny`/`eur`/`gbp`/`rupees?`/`dollars?`/`usdt`/`bitcoin`/`btc`/`crypto`；支付通道 `paypal`/`paytm`/`upi`/`gcash`/`phonepe`/`gpay`/`bank\s+transfer`/`bank\s+account`/`credit\s+card`/`debit\s+card`/`alipay`/`wechat\s+pay`；
   - **中文真钱/涉赌/提现词**：`提现`、`兑现`、`真钱`、`现金`、`真金`、`赢真钱`、`赚真钱`、`赚钱`、`赌博`、`博彩`、`充值`、`充钱`、`变现`、`支付宝`、`微信支付`、`银行卡`，以及精准涉赌上下分词 `上下分|代上分|代下分|充值上分|提现下分|联系上分|联系下分`（避免裸 2 字误伤正常中文“拿下分数”“场上分出胜负”）；
   - **真实外部赌场/竞品品牌**：汇总 `posters.py` 与 `identity.py` 品牌清单（`a23`/`ph123`/`octro`/`zynga`/`pokerstars`/`junglee`/`rummycircle`/`teen patti gold`/`bet365`/`williamhill`/`draftkings`/`fanduel`/`betway`/`1xbet`/`melbet`/`leovegas`/`888casino`/`las vegas`/`caesars`/`bellagio`/`mgm grand`/`venetian`）。
2. **Tier 2 · 玩家可见 UI 与商店宣传附加禁词（`scope in ("runtime_ui", "store_copy", "store_image")` 生效）**：
   - 独立词 `payouts?`；
   - 虚假联网词：`real players`、`live players`、`multiplayer`、`live table`，以及 `store_copy`/`store_image` 中的 `online`（显式放行否定声明如 `no online` / `without online` / `not online`，防止 `"Offline play with no online login required"` 误报）。
3. **白名单防误伤硬边界**：正常离线模拟赌场词 `bet`、`stake`、`pot`、`call`、`raise`、`fold`、`blind`、`seen`、`spin`、`reels`、`jackpot`、`win`、`winnings`、`coins`、`balance`、`credits`、`chips`、`score`、`collect`、`claim`、`reward`、`paytable`、`payline`、`bonus`、`free spins`、`casino`、`slots`、`teen patti`、`settle`、`end run`、`finish run`、`bank coins` 严禁命中。

### 5.3 源头除毒（C1：蓝图、按钮正则、诊断文案、速查卡、合同与词库同步清理）

1. **[gameplay-profiles/slots.json](file:///Users/openclaw/workspace/pi/gameplay-profiles/slots.json)**：保留 JSON 键名 `"cashOut"`（不破坏 `gameplay.py` schema），将所有说明文本中的 `"Cash Out"` 全面替换为 **主动收分结算（`COLLECT` / `END RUN` / `SETTLE`）**，并在 `mechanics.cashOut`、`screen.rules`、`art.forbidden` 明确写入红线：严禁在按钮、弹窗、活动文案、教程或音频/贴图文件名中出现 `Cash Out` / `Cashout` / `Withdraw` / `提现` / `兑现`。
2. **[pi_factory/playthrough_v4.py](file:///Users/openclaw/workspace/pi/pi_factory/playthrough_v4.py#L92)** 与 **[pi_factory/device_witness.py](file:///Users/openclaw/workspace/pi/pi_factory/device_witness.py#L447-L448)**：
   - `CONTROL_WORDS["cashOut"]` 改为 `r"\b(collect|bank\s+coins|end\s+run|finish\s+run|settle)\b|结算|收分|结束本局"`（彻底撤销对 `cash out`/`cashout`/`提现` 按钮的放行）；内部检查键 `slots.cashOut` 保持不变；
   - `playthrough_v4.py:756` 待验提示由 `"缺主动兑现..."` 改为 `"缺主动收分结算、确认结束本局及等额计入累计进度的证据"`；
   - `device_witness.py:447–448` `actual_control()` 的 `cashOut` 确认按钮正则由 `r"\b(confirm|yes|redeem)\b|确认|确定"` 改为 `r"\b(confirm|yes|collect|settle|end\s+run|finish\s+run)\b|确认|确定|结算|收分"`（去除 `redeem`，支持直接用 `COLLECT`/`SETTLE`/`END RUN` 确认）。
3. **[pi_factory/run_inputs.py](file:///Users/openclaw/workspace/pi/pi_factory/run_inputs.py#L357-L406)**：`render_quick_reference()` 自动渲染新版 `cashOut` 正则，并在“高频踩坑铁律”新增一条涉赌/提现红线（仍严守 ≤120 行上限）。
4. **合同、注册表与命名词库**：
   - [D43-v4-逐项试玩合同.md](file:///Users/openclaw/workspace/pi/docs/contracts/D43-v4-%E9%80%90%E9%A1%B9%E8%AF%95%E7%8E%A9%E5%90%88%E5%90%8C.md) 与 [D43-v5-自主生产合同.md](file:///Users/openclaw/workspace/pi/docs/contracts/D43-v5-%E8%87%AA%E4%B8%BB%E7%94%9F%E4%BA%A7%E5%90%88%E5%90%8C.md) 清除全部“Slots 提现 / 老虎机兑现”表述，统一改称“Slots 收分结算（键名 `slots.cashOut`，按钮用 `COLLECT` / `END RUN` / `SETTLE` / `结算`）”；同步刷新 `config/acceptance-profiles.json` 中 v4/v5 的全部三处合同 SHA256（`cocos.files`、`unity.files`、`playthrough.sha256`）；
   - [registry.json](file:///Users/openclaw/workspace/pi/registry.json) 中 **Slots 与 Teen Patti 两处** `independent_store_poster.copy.forbidden_terms` 同步补齐 `cashout`、`cash out`、`cashed out`、`gamble`、`gambling`、`realmoney`、`top up`、`recharge`、`paypal`、`paytm`、`upi` 等；
   - [design-lexicon.json](file:///Users/openclaw/workspace/pi/design-lexicon.json) 的 `deny` 补齐核心涉赌/真钱/支付词（`cash`、`cashout`、`withdraw`、`withdrawal`、`payout`、`deposit`、`gamble`、`gambling`、`realmoney`、`paypal`、`paytm`、`upi`、`rupee`、`dollar`、`usdt`、`bitcoin`、`crypto`）。

### 5.4 构建前源码与资产文件名阻断（C2：`preflight_lint.py` + `delivery.build` / `delivery.seal`）

1. 在 [pi_factory/preflight_lint.py](file:///Users/openclaw/workspace/pi/pi_factory/preflight_lint.py) 新增只读静态函数 `scan_r06_compliance(engine: str, project: Path) -> list[dict[str, object]]`（`< 0.5s`）：
   - **严格限定引擎资产根目录（禁止回退到 `task` 根目录）**：仅当 `project / "assets"`（Cocos）或 `project / "Assets"`（Unity）存在时才扫描；若缺失（如单测传入 `project == task` 且无工程目录），直接返回 `[]`，**绝不回退扫描 `evidence/run-inputs/registry.json`** 避免把禁词配置自身当违规；
   - **资产路径与文件名扫描**：遍历资产根下全部非跳过目录的相对路径/文件名（音频、图片、预制体、场景、配置等），对每段文件名调用 `r06_compliance.find_hits(segment, scope="asset_name")`（含 `_` 边界与驼峰拆分），当场拦住 `cashout.wav`、`btn_cashout.png`、`btnCashOut.png`、`withdraw_icon.png` 等；
   - **按文件类型分派抽取（严禁使用全局 `//` 剥注释破坏 URL/JSON/XML）**：
     - `.ts`/`.js`/`.cs`：用词法状态机跳过字符串外的 `//` 与 `/* */` 注释，精准提取引号字面量（`"..."`、`'`、`` `...` `` 及 C# `@"..."`/`$"..."`/`$@"..."`/`@$"..."`）；**按语言区分 `$` 插值**：JS/TS 模板字面量剥离 `${...}` 表达式，C# 插值串只剥离前缀 `$` 与 `{...}` 表达式——**因此 C# `$"${coins}"` 会保留字面 `$` 并被准确拦住**；
     - `.json` 与 Cocos `.scene`/`.prefab`：用 `json.loads()` 递归提取字符串值（跳过 UUID、`db://`、URL 与 `>2048` 长串）；
     - Unity `.unity`/`.prefab`（YAML 格式）：按行提取文本字段（`m_Text:`、`text:`、`m_String:`、`m_Name:` 等，含无引号 YAML 值）；
     - `.xml`（如 `strings.xml`）：解析元素文本节点（忽略 `xmlns` 属性与 URL）；`.txt` 直接按行扫描；跳过 `.meta`、`.d.ts`、`>2MB` 文件。
2. **硬阻断接入点与 Unity 源码根对齐**：
   - `delivery.build()` 与 `delivery.seal()` **均**通过 `_lint_source_root(task, engine, project)` 定位真正源码根（确保 Unity 传出的是 Export 目录时也能精准扫到 `task/production/<proj>/Assets/`）；
   - `delivery.build()` 将 `scan_r06_compliance()` 置于**构建缓存早退（L273）之前**（当 `acceptance.json` 含 `strictR06Compliance: true`），有命中即 `raise ValueError(...)` 并打印精确 `file:line` 与命中词，杜绝改完 `Assets/` 未重导却命中旧 APK 缓存绕过；`delivery.seal()`（含 v5 `manual` 模式）封包前再复跑一次。

### 5.5 实机试玩画面全图 OCR 硬门禁（C3：`device_witness.py` + `acceptance.py`）

- [device_witness.py](file:///Users/openclaw/workspace/pi/pi_factory/device_witness.py) `review(..., r06_problems_out: list[str] | None = None, strict_r06: bool = False)` **保持原有 2-tuple `(states, reasons)` 返回值不变**（100% 兼容所有既有单测解包）；
- 仅当 `strict_r06=True` 时执行 R06 实机画面扫描（避免直接调用 `witness.review()` 的历史回归单测误炸）：
  - 若传入 `only`，仅扫描 `eval_keys` 触达的已核验前台帧；若全量 `review()`，扫描账本中全部已核验前台帧（`before`/`after`/`middle`，按 `sha256` 去重，且用 `dev.get("packageName")` 安全判前台，兼容无 `packageName` 的单测夹具）；
  - 仅拼接 `w["confidence"] >= 0.65` 的 OCR 词送入 `r06_compliance.find_hits(frame_text, scope="runtime_ui")`；
  - 命中项写入 `r06_problems_out`（并在 `diagnostics_out is not None` 时写入 `diagnostics_out["_r06"]` 方便 agent 直接看到帧路径与命中词）；
- [acceptance.py](file:///Users/openclaw/workspace/pi/pi_factory/acceptance.py) `review_playthrough()`（`L554–L645`）：读取 `strict_r06 = profile.get("strictR06Compliance") is True` 传给 `witness.review()`；在 `only` 分支（L612）与全量分支（L642）**两处**均检查 `r06_problems`：非空时并入 `gameProblems`、输出 `outcome["r06Problems"]` 并强制置 `outcome["gameStatus"] = "failed"`（不污染 `outcome["items"]`，保持 70/70 计数准确）。

### 5.6 商店五图与图标全链路硬门禁（C4：`posters.py` + `icons.py`）

1. **[pi_factory/posters.py](file:///Users/openclaw/workspace/pi/pi_factory/posters.py)**（彻底堵死 3 个旧漏洞且不破坏既有单测）：
   - **漏洞 1（整词边界漏 `"cashout"` 与非中性模式早退）**：`headline_problems()` 对所有模式（不仅限 `neutral_casino`）均检查 `headline`、`tagline` 与 `extraText`（字段缺失时安全跳过），将 `copy_cfg["forbidden_terms"]` 与 `r06_compliance.find_hits(..., scope="store_copy")` **取并集**；
   - **漏洞 2（正提示词 R06 检查与句内否定豁免）**：在 `strict_r06=True` 时，独立于 D52 `posterQualityGate` 开关，先经 `_strip_negative_prompt_sections()` 剥离负面段，再对正提示词每条命中的 `hit["start"]` 复用 `_is_negated_in_clause(clause, hit["start"])` 豁免如 `"no cashout, without $ symbols"` 等合规声明，真实正提示词夹带违禁词报 `POSTERS_COMPLIANCE`；
   - **漏洞 3（成图 PNG 真实 OCR 违禁词硬检，严格绑定 `strictR06Compliance`）**：**仅当 `acceptance.json` 含 `strictR06Compliance: true` 且 `ocr != "off"`** 时，对 5 张成图 `01.png..05.png` 调用独立可注入助手 `_ocr_poster_r06(Image, path)`（独立于 `_ocr_text()`，绝不破坏 `tests/test_posters.py` 现有 mock），且**独立于 `if not poster_violations:` 始终执行**；优先调用 Apple Vision（`FrameReader.scan()`，过滤 `confidence >= 0.65`，裸 `$` 要求 `confidence >= 0.85` 或紧邻数字防金属 `"S"` 误报），Vision 不可用时回退 `_ocr_text()`（二者皆不可用时在 `ocr == "require"` 报违约、否则记建议警告），命中违禁词报 `POSTERS_COMPLIANCE`。
2. **[pi_factory/icons.py](file:///Users/openclaw/workspace/pi/pi_factory/icons.py)**：
   - 将 `label.text`、`elements`、`gameMotifs` 的 R06 检查前置到 `ERROR_ELEMENTS` / `ERROR_LABEL_INVALID` 之前，确保命中永远准确报 `ICON_FORBIDDEN`；
   - 当 `strictR06Compliance: true` 且 `ocr != "off"` 时，新增 `_ocr_icon_r06()` 扫**整张 `icon.png`**（不再局限于底部 18% 标签区，防图标上半区画入 `"WIN CASH"` / `"$100"` / `"CASHOUT"`），命中报 `ICON_FORBIDDEN`。

### 5.7 交付包 `manifest.json`、定名门禁与历史隔离开关（C5：`delivery.py` + `design.py` + `dispatcher.py` + `acceptance.py`）

1. **历史隔离总闸 `strictR06Compliance: true`**：
   - 在 [config/acceptance-profiles.json](file:///Users/openclaw/workspace/pi/config/acceptance-profiles.json) 的版本 `"4"` 与 `"5"` 新增 `"strictR06Compliance": true`（v1/v2/v3 旧档不动），由 `acceptance.freeze_orders()` 冻结进 `evidence/run-inputs/acceptance.json`；历史 12 月 1–14 日旧包因不含该开关，复核零回归。
2. **`delivery.py` `outer_materials()` & `assemble()`**：
   - 仅当 `profile.get("strictR06Compliance") is True` 时，扫描**对外交付的玩家可见文本**：外包 `manifest.json`（`defaultName`、`locales.en/zh.name`、`locales.en/zh.description`）与 `design-identity.json` 的定名字段（`names`、`modeNames`、`activityNames`），**不扫内部审计散文**（如 `layout.applications`、`progression.howApplied`，避免误杀防御性备注“无充值提现”）；
   - 在 `delivery.assemble()` 中，即使 v5 `manual` 模式走 `candidate=True` 也执行本项与源码 R06 检查，确保 `seal` 与 `check` 严格对称。
3. **`design.py` `check_names()` + `name_flags()` + `dispatcher.py` 命名硬门禁**：
   - 对游戏名、模式名、活动名的 `r06_compliance.find_hits(..., scope="name")` 检查同时接入 `design.check_names()` 与 `design.name_flags()`（v5 `dispatcher._check_design_name_gate()` 真正执行的硬门禁），并在 [dispatcher.py](file:///Users/openclaw/workspace/pi/pi_factory/dispatcher.py#L4157-L4164) 确保 `r06-forbidden` 命中即使在 `custom_name` 模式下也**绝不豁免**。

---

## 6. 改动清单、实施者自由度与验证方案

### 6.1 涉及文件清单

| 模块 | 文件 | 改动性质 |
|---|---|---|
| 支柱 A | `pi_factory/connection_recovery.py` | 重构 `ConnectionErrors` 瞬态错误状态机（支持正反混合序列）；新增非阻塞 `lease_alive()`、`classify_probe_result()`、`wait_for_route_recovery()`；演进 `OrderRecovery`（`MAX_ROUNDS=10`、`consecutiveZeroProgress` 持久化） |
| 支柱 A/C | `pi_factory/acceptance.py` | `freeze_orders()` 对 v5 恢复单冻结 3 项连接恢复参数、对 v4/v5 新单冻结 `strictR06Compliance: true`；`review_playthrough()`（`only` 与全量两处）透传 `strict_r06`/`r06_problems_out` 并在命中时强制 `gameStatus="failed"` |
| 支柱 A/C | `pi_factory/dispatcher.py` | `dispatch_prepare()` v5 自主单默认写入 `limits.maxAttempts=10`；`cmd_run_prepared()` 读取冻结恢复参数与非阻塞 `lease_alive`；`_supervised_attempts()` 接入探活门卫、`consecutive_zero_progress` 计数与退避指数、`update_last_run_summary_retry()` 原子回填 `retry.probe`、探活中止触发 `_try_auto_salvage_candidate()`；`_check_design_name_gate()` 确保 `r06-forbidden` 在 `custom_name` 模式下不豁免 |
| 支柱 A | `pi_factory/fleet_batch.py` | `failure_reason()` 扩充 `403`/`FORBIDDEN`/`OPENROUTER_API_KEY` → `auth_error` 与 `CANNOT BE RELAYED`/`ROUTE_PROBE_TIMEOUT`/`ROUTE_PROBE_HARD_FAILED` → `provider_error` |
| 支柱 C | `pi_factory/r06_compliance.py`（新增） | 纯标准库零包内导入叶模块：统一 R06 两级违禁词库、`_`/驼峰边界匹配、带偏移 `find_hits()`（防循环导入、零 `PIL` 泄漏、自动随 `RELEASE_PATHS` 归档） |
| 支柱 B/C | `pi_factory/playthrough_v4.py` | 内聚纯 PIL/numpy 通用视觉单牌花色分类器与 12 套程序化花色模板；固化 `R06_RULES_DIGEST` 校验 `r06_compliance.py`；清除 `CONTROL_WORDS["cashOut"]` 中的 `cash out`/`cashout`/`提现` 与 L756 `"兑现"`（不新增 `RULE_FILES` 路径）；升级 `FrameReader.cards(..., diagnostics_out=...)` 与双门禁防重叠校验；修正 `number()` 的 `0`/`O` 边界 |
| 支柱 B/C | `pi_factory/device_witness.py` | `fields()` 透传 `cards_diagnostics`；`actual_control()` 清除 `redeem` 并支持 `COLLECT`/`SETTLE`/`END RUN`；`review()` 保持 2-tuple 返回并按 `strict_r06` 扫描前台游戏帧 OCR（`confidence >= 0.65`）输出 `r06_problems_out` |
| 支柱 C | `pi_factory/preflight_lint.py`、`pi_factory/delivery.py` | 新增语言感知 `scan_r06_compliance()`（严限引擎资产根，不回退扫描 `evidence/`；覆盖 TS/JS/C#/JSON/Cocos 场景/Unity YAML/XML/TXT/资产路径）；`delivery.build()` 在缓存早退前与 `delivery.seal()`（含 v5 `manual`）均经 `_lint_source_root()` 硬阻断；`outer_materials()` 按 `strictR06Compliance` 校验外包 `manifest.json` 与定名字段 |
| 支柱 C | `pi_factory/posters.py`、`pi_factory/icons.py`、`pi_factory/design.py`、`pi_factory/run_inputs.py` | `posters.py` 接入 `r06_compliance` 覆盖全模式 `headline`/`tagline`/`extraText`、带句内否定豁免的正提示词与按 `strictR06Compliance` 门控的独立 `_ocr_poster_r06()` 成图 OCR；`icons.py` 前置 R06 检查并新增整图 `_ocr_icon_r06()`；`design.py` `check_names()` 与 `name_flags()` 双处接入 R06 检查；`run_inputs.py` 速查卡同步 R06 红线 |
| 合同与配置 | `gameplay-profiles/slots.json`、`registry.json`、`design-lexicon.json`、`docs/contracts/D43-v4-逐项试玩合同.md`、`docs/contracts/D43-v5-自主生产合同.md`、`config/acceptance-profiles.json`、`docs/contracts/coverage-*.tsv`、`decisions/00-生产约束清单.md`、`current.md` | 清除 `Cash Out`/`提现`/`兑现` 诱导文案、补齐词库、同步冻结哈希、v4/v5 配置与约束清单 |
| 测试 | `tests/test_connection_recovery.py`、`tests/test_model_connection_retry.py`、`tests/test_dispatcher_retry.py`、`tests/test_fleet_batch.py`、`tests/test_card_vision.py`（新增）、`tests/test_r06_compliance.py`（新增）、`tests/test_playthrough_v4.py`、`tests/test_posters.py`、`tests/test_icons.py`、`tests/test_delivery_v3.py`、`tests/test_prompt_contracts_coverage.py` | 全量 TDD 单测与回归验证 |

### 6.2 留给实施者的实现细节（Left to Builder）
- 内聚在 `playthrough_v4.py` 中的 12 套程序化花色模板的具体解析曲线控制点、轮廓平滑与微调权重（只要在全部真实字体/多画风合成基准测试中达到 100% 识别且反伪造负样本 0 误过）；
- 连通域标注的纯 numpy 实现细节（BFS / 扫描线等价表等，满足单牌 `< 15ms`）；
- `preflight_lint.scan_r06_compliance()` 的字符串字面量正则/词法抽取细节（满足 `< 0.5s` 且对 JS `${var}` / C# `$"` / 注释 / `defaultPayouts` 零误伤）；
- `wait_for_route_recovery()` 的 stderr 日志措辞与内部单元测试 mock 方式。

### 6.3 验证方案（TDD + 真实多字体/多画风压力验证 + 双机部署验收）

1. **支柱 A 自动化测试（100% 离线确定性）**：
   - `ConnectionErrors` 矩阵测试（含 `tests/test_model_connection_retry.py` 同步更新）：
     - 纯 5 次 `Connection error.`；
     - 正向混合 `terminated(1/3) -> Connection error.(2/5..5/5)`（复现 `teenpatti541jwt49w3hi`）；
     - 反向混合 `Connection error.(1/5..3/5) -> terminated / 502 / 429`（`auto_retry_end(attempt=3)`）；
     - 纯 3 次 `terminated`、`socket hang up`、`fetch failed`、`502/503/504`、`429/rate limit`；
     - 硬排除负例：`retry.enabled=False`、`maxRetries=0`、`401`、`402`、`403`、`400`、`context_length_exceeded`、`Retry cancelled`、中途出现 `tool_execution_start` 或成功回复后清空状态。
   - `wait_for_route_recovery()` 与 `lease_alive()` 矩阵测试：
     - 瞬态失败 3 次后返回 200 → 放行、原子回填 `run-summary.json` 末项 `retry.probe` 且 **不消耗 `OrderRecovery.used`**；
     - 持续瞬态超过 30 分钟（模拟时钟）→ 返回 `route_probe_timeout`、触发 `_try_auto_salvage_candidate()` 与批次 `provider_error` 暂停；
     - 探到 `401` / `402` / `403` / `400 cannot be relayed` → 立即熔断返回 `route_probe_hard_failed` 并映射对应 `auth_error` / `provider_error`；
     - 探活等待中租约过期/被撤单 → 非阻塞 `lease_alive()` 立即返回 `lease_unconfirmed`（不卡 30s 心跳）；`ready` 后调用一次 `renewed_lease()`；
     - 非 `openrouter/*` 模型（如 `fixture`）→ 自动跳过探活。
   - `OrderRecovery` 与 `limits.maxAttempts` 测试（含 `tests/test_connection_recovery.py` 重构）：
     - 连续 3 轮 0 工具断连 → 触发 `zero_progress_exhausted`；
     - 第 1、2 轮 0 工具后第 3 轮有工具推进 → `consecutiveZeroProgress` 清零，可继续撑满最多 10 轮有进展恢复；
     - v5 默认单由 `dispatch_prepare` 冻结 `limits.maxAttempts=10`，不受 worker `environment.json` 默认 `5` 误压；显式 `--max-attempts` / `limits` 覆盖生效；旧 v5 无新字段快照保持旧 5 轮上限不变；
     - 磁盘 `state/connection-recovery/<task_id>.json` 向后兼容旧格式。
2. **支柱 B 自动化测试 + 真实字体多画风压力基准**：
   - **跨画风/跨字体正例矩阵**（`tests/test_card_vision.py`）：
     - 使用系统多种真实字形（`Apple Symbols`、`Arial Unicode`、`Menlo`、`STHeiti` 等）及手绘/圆润手游风格，渲染覆盖全 52 张牌（`10`、`A`、`K`、`Q`、`J`、`2–9` × `♠♥♦♣`）在 **4 种典型牌面底色**（亮白红黑、羊皮纸棕红深褐、暗黑曜石底+金色花色、深红绒底+亮白/金花色）与多种尺寸（`60×88` 到 `220×320`）下的扑克牌，验证识别准确率 **100%**；
     - **Vision 花色幽灵 OCR 消歧专项**：构造真实或模拟 Vision 把 `♠` 误读为 `A`/`4`、`♣` 误读为 `8`/`3`、`♦` 误读为 `O`/`0` 的词列表，验证 `K♠`、`A♠`、`8♣`、`9♦` 既不误报 `ambiguous_ranks` 也不把花色自身挖除；
     - **扇形微叠正例**：三张等大扇形扑克（`IoU <= 0.25` 且 `inter/min_area <= 0.45`）正常通过。
   - **抗伪造负例矩阵**：
     - 空白牌背、随机噪点、纯色方块/空心圆/空心字母 `A`/`8`/`O` 单独出现、单张牌框含两个真实不同点数（如 `K` 与 `9`）、嵌套框作弊（整牌 + 20% 角落子框，`inter/min_area = 1.0`）→ **100% 拒收**并输出准确 `failReason`；
     - `diagnostics_out` 完整透传验证。
   - **`FrameReader.number()` 边界测试**：
     - 正例：`"O"` → `0`、`"o"` → `0`、`"TURN O"` / `"BALANCE O"` → `0`、`"25O"` → `250`、`"1,O00"` → `1000`；
     - 负例：`"OK"`、`"OFF"`、`"OWNED"`、`"OO"`、`"OPEN"` → 全部仍抛 `ValueError`。
   - **历史兼容验证**：
     - `tests/test_playthrough_v4.py`（含 `test_historical_release_really_executes_the_frozen_program` 与 `android-card-samples.json`）全绿；
     - `tests/test_prompt_contracts_coverage.py` 全绿（`0 MISSING`）；
     - 全量 `pytest tests pipeline` 全绿。
3. **支柱 C 自动化测试（R06 违禁词全链路正反例矩阵，`tests/test_r06_compliance.py` 等）**：
   - **违禁词变形与文件名拦截正例**：`cashout`、`CASH OUT`、`Cash-Out`、`cash_out`、`CASHED OUT`、`cashing out`、`cashouts`、`btn_cashout.png`、`btnCashOut.png`、`withdraw_icon.png`、`cashout.wav`、C# `$"${coins}"`、Unity YAML `m_Text: CASH OUT`、Android `strings.xml` `<string>CASH OUT</string>`、`withdraw`、`deposit`、`real money`、`realmoney`、`gamble`、`paypal`、`paytm`、`upi`、`$100`、`₹500`、`提现`、`兑现`、`真钱`、`赌博` → 100% 命中拦截；
   - **合规白名单零误伤反例**：`BET`、`BET +`、`STAKE`、`POT`、`SPIN`、`JACKPOT`、`WINNINGS`、`COINS`、`BALANCE`、`COLLECT`、`END RUN`、`SETTLE`、`BANK COINS`、`PAYTABLE`、`PAYLINE`、`cashew`、`cache`、`stash`、`"Offline play with no online login required"`、`"no cashout, without $ symbols"`（正提示词句内否定）、`"拿下分数"`、`"场上分出胜负"`、JS 模板 `` `Score: ${score}` ``、C# `$"Coins: {coins}"`、源码 URL `"https://example.com"`、源码标识符 `defaultPayouts`、以及 `project == task` 无 `assets/`/`Assets/` 目录 → 100% 零误报；
   - **五道门禁端到端验证**：
     - `CONTROL_WORDS["cashOut"]` 拒绝 `"CASH OUT"` / `"CASHOUT"` / `"提现"`，放行 `"COLLECT"` / `"END RUN"` / `"SETTLE"` / `"结算"`；`actual_control()` 拒绝 `"REDEEM"`，放行 `"CONFIRM"`/`"COLLECT"`/`"SETTLE"`；
     - `preflight_lint.scan_r06_compliance()` 在 `delivery.build()`（缓存早退前）与 `delivery.seal()`（经 `_lint_source_root()` 覆盖 Unity `Assets/` 及 v5 `manual`）均拦住 `cashout.wav` 与 `"CASH OUT"`；
     - `device_witness.review()` + `acceptance.review_playthrough()`（`only` 与全量两分支）在 `strictR06Compliance=True` 下拦住实机截图中的 `"CONFIRM CASH OUT"` 并置 `gameStatus="failed"`（`strictR06Compliance=False` 时既有历史单测 100% 不变）；
     - `posters.check()` 在全模式下拦住 `headline`/`tagline`/`extraText` 写 `"BIG CASHOUT!"`、正提示词非否定夹带 `"cashout"`，并在 `strictR06Compliance=True` 下通过 `_ocr_poster_r06()` 拦住成图 PNG OCR 扫出的 `"CASH OUT"`（既有 `test_posters.py` `_ocr_text` mock 与历史旧单零破坏）；
     - `icons.check()`（前置 `ICON_FORBIDDEN` + 整图 `_ocr_icon_r06()`）、`delivery.outer_materials()`（`strictR06Compliance=True` 时拦 `manifest.json` 描述含 `"cashout"`）、`design.check_names()` & `design.name_flags()`（`custom_name` 不豁免）全部硬拦截；
     - `R06_RULES_DIGEST` 与 `pi_factory/r06_compliance.py` 一致性测试 + 无循环导入/无 `PIL` 泄漏测试。
4. **双机真实验收**：
   - 落地并通过全量 `pytest tests pipeline` 与覆盖矩阵后，推送同步至 `Mac-mini` 与 `cocos-01` 并重启 LaunchAgent，运行预检与 `--dry-run`，由用户启动新一轮含 Teen Patti + Slots 的双机实测批次验收。
