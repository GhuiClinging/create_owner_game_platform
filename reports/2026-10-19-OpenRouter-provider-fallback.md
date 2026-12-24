# OpenRouter 主模型 provider fallback（运维修复，2026-10-19）

- 任务：`teenpatti14io1qg7rtpw`
- 范围：主模型 `openrouter/deepseek/deepseek-v4.1-flash` 的 OpenRouter 上游 provider 路由
- 结论：两次失败均为 **Novita 共享池 HTTP 429**，本机网络正常；仓库外的 `~/.pi/agent/models.json`
  把路由固定为 Novita 独占且禁止 fallback，使瞬时限流变成硬失败。已改为 **Novita 优先 + fallback**。
- 状态：配置已修改并通过 JSON / pi schema 校验；2026-10-19 17:35 提前 resume 验证，首个模型调用成功、无 429；
  任务最终于 **18:35:40 生产成功**（`production-result.status=success`），随后完成 LinkCat 注册上传。主模型、提示词、dispatcher 均未改。

## 一、现象与时间线

任务 `teenpatti14io1qg7rtpw` 于 14:43:43 启动，dispatcher 监督循环内共 5 次 attempt 预算。

| # | 时间（CST） | 结果 | 实际错误 |
|---|---|---|---|
| 1 | 14:43:43 → 16:59:24 | `pi_failed`，2h15m40s | 16:59:00 起连续 429；pi 内部 2/4/8s 重试 3 次全 429 |
| 2 | 17:08:07 → 17:08:32 | `pi_failed`，24.5s | resume 后 1 秒内又 429；内部重试仍全 429 |
| 3 | 17:08:32 → 17:33:37 | 冷却中 | dispatcher 保持锁等待第 3 次 attempt（原计划 17:45:46） |
| 4 | 17:35:05（手动提前 resume） | 冷却一次后成功 | 新监管序列 PID 66706；首个 assistant 调用 17:35:41 成功（无 429），17:36–17:37 连续 `Connection error` 转一次 `provider_error` 冷却 1245s；17:58:21 第 2 次 attempt 自动重试，**18:35:40 生产成功**（本轮 2238s） |

- dispatcher 的 `provider_error` 记录（[err.log](../state/console/runs/20261019-144342-run-teen-patti.err.log)）：
  `attempt 1/5 ended status=pi_failed (provider_error); cooling down 523s`
  `attempt 2/5 ended status=pi_failed (provider_error); cooling down 2234s`
- 当时记录的首次 429 位于本机 `output/26-10-19/teenpatti14io1qg7rtpw/evidence/pi-events.jsonl` 第 184915 行。当前工作区未保留该日志，下方是当时摘录的 429 payload 关键字段（为可读性做了换行，字段值未改）：

```text
429: {"message":"Provider returned error","code":429,"metadata":{
  "raw":"deepseek/deepseek-v4.1-flash is temporarily rate-limited upstream. Please retry shortly, or add your own key to accumulate your rate limits: https://openrouter.ai/settings/integrations",
  "provider_name":"Novita","is_byok":false,
  "limit_source":"upstream_provider_shared_pool",
  "remedy_hint":"Retry shortly, add your own provider key ..., or route to another provider with provider routing: https://openrouter.ai/docs/features/provider-routing"
}}
```

- 本机出网正常：`curl https://openrouter.ai/api/v1/models` → HTTP 200，0.87s；任务此前已完成
  **226 次计费 LLM 调用、21 张生图**，最后一次成功调用 16:57:29，91 秒后才首次 429。因此不是
  DNS、断网或代理问题。
- 同类先例：2026-10-15 `slotsxfftw6wryhjx` 收到完全相同的 429 payload（Novita / shared pool），
  冷却 8.5 分钟后 attempt 2 成功，说明这类限流通常是短暂的。

## 二、根因

`~/.pi/agent/models.json`（仓库外、未纳入 git，2026-09-23 起）将主模型的上游路由固定为：

```json
"openRouterRouting": {
  "only": ["novita"],
  "allow_fallbacks": false
}
```

`only: ["novita"]` 把 provider 限定为 Novita，`allow_fallbacks: false` 禁止切到其他 provider。
该模型在 OpenRouter 实际有 34 个 endpoint，Novita 共享池限流时本可回退；这条配置使 dispatcher 的
冷却重试只能反复打同一个受限 provider。

## 三、变更

```diff
             "openRouterRouting": {
-              "only": ["novita"],
-              "allow_fallbacks": false
+              "order": ["novita"],
+              "allow_fallbacks": true
             }
```

- 语义：保留 Novita 优先，允许 OpenRouter 在 Novita 限流/不可用时回退到其他可用 provider。
- 备份：`~/.pi/agent/models.json.bak-20261019-172603`（修改前原文件）。
- 生效：pi 每次 attempt 启动时读取 `models.json`；**无需重启 dispatcher**，下一次 attempt 立即生效。
- 未改动：主模型仍为 `openrouter/deepseek/deepseek-v4.1-flash`，`thinking=max` 不变；提示词、
  dispatcher、ZIP 结构、证据布局均不变。

## 四、验证

证据：[verify.txt](../prep/scratch/d19-fallback/verify.txt)

- `python3 -m json.tool ~/.pi/agent/models.json` → JSON OK。
- 用 pi 自身的 `ModelConfig.load()` 校验：`error: null`，读回
  `routing={order:["novita"], allow_fallbacks:true}`（pi 0.86.1 schema 通过）。
- pi-ai 的 OpenAI-compatible 适配器在 `model.compat.openRouterRouting` 存在时，把它原样写入请求体
  `provider` 字段（`@earendil-works/pi-ai/dist/api/openai-completions.js`），因此
  `order`/`allow_fallbacks` 会实际下发到 OpenRouter，而不只是本地配置。
- `config/environment.json` 的 `models.openrouter_routing` 与上述实际值一致。
- 修改时 dispatcher 仍持锁（PID 13040）；`cost-summary.json` 的 `runtime_state=cooldown`，
  下一次 attempt 预计 **2026-10-19 17:45:46 CST**。
- 文档同步：`decisions/00` §8/§22、`config/environment.json`、`docs/整体设计.md`、`current.md`。

## 五、影响与回滚

- **影响**：Novita 限流时可能由其他 provider 承接；上游量化/计价可能不同，但费用仍按 provider
  实际 billing 记账（D18/§21），不改变 `N/17` 或交付结构。
- **不改变**：主模型、提示词、会话、dispatcher 重试策略、ZIP 布局。
- **回滚**：恢复 `models.json.bak-20261019-172603`，或把 `openRouterRouting` 改回
  `only: ["novita"]` + `allow_fallbacks: false`；同样在下一次 pi 启动时生效。

## 六、提前 attempt 验证（2026-10-19 17:35）

- 原 supervisor 在冷却中收到 SIGTERM；按设计转 `_Interrupted`，释放 `state/factory.lock` 并退出
  （err 日志中的 `_Interrupted` traceback 为预期中断，不是生产失败）。
- 17:35:05 立即执行 `dispatcher resume teenpatti14io1qg7rtpw --day 26-10-19`，新监管 PID 66706，
  复用同一任务目录/会话（357k 上下文），不重新 pick、不重跑。
- 17:35:41 首个 assistant `message_end`：`stopReason=toolUse`，`totalTokens=379,151`
  （`input=23,742`，`cacheRead=355,030`），`errorMessage` 为空；随后进入 bash 工具执行并继续多轮。
  **未出现 429**，说明提前 attempt 已越过此前的 provider 限流点，fallback/恢复有效。
- 证据：`state/console/runs/20261019-173505-resume-teen-patti.{out,err}.log`；
  `output/26-10-19/teenpatti14io1qg7rtpw/evidence/pi-events.jsonl`（偏移 243212221 之后）。

## 七、后续观察

- 后续长跑结果（2026-10-19 18:35:40）：**生产成功**，未再出现 429；resume 第 2 次 attempt 2238s，
  任务总成本 ≥$1.649015（`cost-summary.json`，3 张生图未计价）。若后续再次 429，再确认是否为
  OpenRouter 账户级/共享池级限制，并评估 BYOK 或临时调整主模型路由（不改主模型本身）。
- 若 fallback provider 的输出质量/费用出现明显差异，记录实际 provider 与 billing，必要时调整
  `order` 列表。
