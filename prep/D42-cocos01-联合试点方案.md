# D42 × cocos-01 联合试点方案

> **历史试点方案。** 两次试点已执行，分别超时和取消，均未产出用于 D42 验收的新 ZIP。下表保留 11 月 25 日发单前快照。实际结果见 [试点复盘](../reports/2026-11-26-自动化链路复盘.md)，后续双机验收和收件口径见 [D43](../docs/D43-批量生产链路重构方案.md)。

> 目标：用**一个 teen-patti / Cocos / 横屏**真实任务，同时验证
> ① 验证 D42 3A/3B 的新五图，并复核原有 icon 规则；② cocos-01 单机端到端（prepare → lease → run-prepared → artifact → pull → 批次晨报）。
> 由你手动从当前机器终端启动 `linkcat` 并启动批次；我只做只读检查与事后验收。
> 日期：2026-11-25 · 当前 HEAD：以发任务时当前机器 `git rev-parse HEAD` 为准；两台必须一致

## 0. 先看当前状态（2026-11-25 核对）

| 项 | 当前 | 试点要求 |
|---|---|---|
| 当前机器 HEAD | clean；发任务前用 `git rev-parse HEAD` 记录 | 保持 |
| cocos-01 HEAD | `09d6f84`（clean，旧） | **更新到与当前机器相同 HEAD 并重启 worker** |
| 当前机器 `fleetd` | 已加载 pid 24226（旧进程） | **必须重启，否则批次 prepare 仍用旧代码** |
| 当前机器 route probe | **失败**：`runtime.openrouter_route` SSL EOF | **开 VPN，doctor 必须 ok** |
| 两台 worker | online / idle / 队列 0 | 保持 |
| batches | 0 | 试点后应为 1 |

> 关键点：批次 prepare 在 `fleetd` 进程内调用 `dispatcher.dispatch_prepare`；只重启 LinkCat 不够，
> **必须重启 coordinator 的 `fleetd`**，否则 D42 的 `store_overrides` 不会进入任务。

## 1. 目标与不覆盖项

**本次覆盖**

- cocos-01：worker 心跳/能力上报、repoCommit 严格匹配、lease、bundle 下载与安全解包、
  `run-prepared`、dispatcher 执行、artifact 自动上传/入库、`fleet pull`、TUI 进度/日志。
- 批次：TUI `f` 页建单、容量预检、10s scheduler、晨报。
- D42：teen-patti 5 条新构图、店招美术、标题/短句/截图/人物规则；3B 四项 warning。
- 网络：两台 `runtime.openrouter_route` 都 ok（上次失败根因）。

**本次不覆盖**

- 双机**并发成功**（只发 1 个 Cocos 任务，local worker 空闲）。
- D41 Phase 5 连续两晚夜间验收、12h 吞吐。
- 人工盲评（Phase 4 的 A/B/C 混评）；本次只做机器检查 + 负责人快速看图。

## 2. 前置门（全部通过才发任务）

### 2.1 cocos-01（SSH 到 `linkcat-cocos-01`）

```bash
cd ~/workspace/pi
git fetch --all
git checkout feat/d41-dual-machine-automation
git pull --ff-only
git log -1 --oneline          # 必须与当前机器 git rev-parse HEAD 一致
git status --short            # 必须为空

# 重启 worker agent（让能力上报拿到新 repoCommit）
launchctl kickstart -k gui/$(id -u)/com.linkcat.pi.fleet-worker
```

然后：

```bash
PY=/opt/homebrew/Caskroom/miniconda/base/bin/python3
$PY -m pi_factory.fleet doctor --role worker --engine cocos
$PY -m pi_factory.dispatcher preflight --profile worker --engine cocos
```

- `fleet doctor` 的 `runtime.openrouter_route` 必须 **ok**；失败先开 VPN，不要发任务。
- `dispatcher preflight --profile worker --engine cocos` 必须全绿。

### 2.2 当前机器（coordinator）

```bash
cd ~/workspace/pi
git log -1 --oneline          # 与 cocos-01 一致
git status --short            # 空

# 关键：重启 coordinator，让批次 prepare 加载 3A/3B 代码
launchctl kickstart -k gui/$(id -u)/com.linkcat.pi.fleetd
# 顺手重启 local worker（本次不用它，但保持能力上报一致）
launchctl kickstart -k gui/$(id -u)/com.linkcat.pi.fleet-worker
```

然后：

```bash
PY=/opt/homebrew/Caskroom/miniconda/base/bin/python3
$PY -m pi_factory.fleet doctor --role coordinator --require-service
$PY -m pi_factory.fleet status
```

- doctor 的 `runtime.openrouter_route` 必须 **ok**；`runtime.bind` 的 0.0.0.0 warning 可接受。
- `fleet status` 两台都应 `online`，`repoCommit` 相同（发任务前记录该值），`repoDirty=false`，队列 `0/0/0/0`。

### 2.3 发任务前的最后一眼

```bash
$PY -m pi_factory.fleet status --json | $PY -c "
import sys,json
d=json.load(sys.stdin)
for w in d['workers']:
    print(w['id'], w['status'], w['capabilities'].get('repoCommit'), w['capabilities'].get('repoDirty'))
print('queue', d.get('counts'))
"
```

任何一项不满足：先修，不要启动批次。

## 3. 试点参数

| 项 | 值 |
|---|---|
| 游戏 | `teen-patti`（印度三张牌） |
| 数量 | **1** |
| 引擎 | `cocos` |
| 方向 | **横屏 LANDSCAPE**（与 D42 评审样本一致） |
| 连续失败停止 | 3 |
| 预算 | 5 USD（仅记录，`enforce=false`） |
| 路由 | Cocos 专精优先（cocos-01 空闲，应落在 cocos-01） |
| 批次 | 试点版本的 TUI 使用 `night-YYYYMMDD-HHMMSS`；D43 P0 起，新 TUI 草稿使用 UUID |

> 不要加第二个订单。双机并发是另一个实验；本次只验证 cocos-01 + D42，避免两个变量混在一起。

## 4. 启动步骤（你手动）

1. 在当前机器终端运行：

   ```bash
   linkcat
   ```

   不需要 `--fleet-mode`；本次用自动化页 `f`。

2. 按 `f` 打开「自动化生产」页，填写：
   - 模式：**按游戏**
   - 目标：**teen-patti（印度三张牌）**
   - 数量：**1**
   - 引擎：**cocos**
   - 方向：**横屏**
   - 连续失败停止：**3**
   - 预算：**5**
   - 点「添加订单」。

3. 点「容量预检」。预期 `ok`，能看到 teen-patti 容量与 cocos worker 匹配。
   若失败，把错误原文发我，不要点启动。

4. 点「启动批次」，记下界面返回的批次号。

5. 立刻按 `g` 进机队页，确认：
   - 队列出现 1 个 queued；
   - **worker 必须是 `cocos-01`**（不是 `local`）；
   - 任务开始后进度列开始走。

   **如果 2 分钟内没有租给 cocos-01，或 worker=local：立即回 `f` 页点「停止」**，
   把 `fleet status --json` 发我。不要让它跑在 local 上，否则 cocos-01 没被验证。

6. 选中任务按 `l` 可看逐任务日志（5s 增量）。TUI 可以 `q` 关闭，coordinator 继续跑。

7. 启动后把 **批次号 + 任务号** 发我；我按节点检查。

## 5. 监控节点

| 时间 | 检查 | 通过标准 |
|---|---|---|
| T+2 min | `fleet status --json` | job leased by `cocos-01`，`engineLane=cocos-specialist`，state=running |
| T+15 min | TUI `g` / `l` | 进度 ≥1/7，日志有 preflight/准备记录 |
| T+1 h | `fleet status` | 进度推进、无 orphan、无长时间无心跳 |
| T+3–4 h | `fleet status` | 接近完成；若仍早，继续等 |
| 完成 | `fleet status` | state=succeeded / partial / failed，记录 cost/attempts |

异常：
- 队列长期 queued：看 `fleet status` 的 worker 是否 online、repoCommit 是否匹配、`no_matching_worker` 事件。
- 心跳/进度 >30 min 不动：看 cocos-01 的 `state/workers/cocos-01/agent.log` 与任务 `evidence/pi-stderr.log`。
- provider 错误：批次会按 `onProviderError=pause` 暂停；先修 VPN/密钥，再 `fleet batch resume <id>`。
- 任务 failed/partial：不要盲目 resume；先把 `run-summary.json` / `pi-stderr.log` 发我定位。

## 6. 结束验收（我来跑）

### 6.1 机队与批次

```bash
PY=/opt/homebrew/Caskroom/miniconda/base/bin/python3
$PY -m pi_factory.fleet status --json > /tmp/d42-pilot-status.json
$PY -m pi_factory.fleet batch status <batch-id>
```

检查：
- job `state=succeeded`，`worker=cocos-01`，`engine=cocos`，`engineLane=cocos-specialist`；
- attempts、cost、duration；
- artifact 自动入库（`artifacts` 行数增加）；
- 晨报 `state/fleet/batches/<batch-id>/report.json` 与该批次记录的 Markdown 路径存在。两份试点晨报均归在 [11 月 26 日的报告索引](../reports/README.md)。

### 6.2 任务证据（worker 上，权威）

在 cocos-01：

```bash
cd ~/workspace/pi
TASK=output/26-11-25/<task-id>
$PY -m pi_factory.posters check "$TASK" --strict --no-ocr --output /tmp/$TASK-posters.json
$PY -m pi_factory.icons check "$TASK" --strict --no-ocr --output /tmp/$TASK-icons.json
$PY -c "import json,sys; d=json.load(open('$TASK/evidence/run-summary.json')); print(json.dumps(d['runs'][-1]['evidence_checks'], ensure_ascii=False, indent=1))"
```

检查：
- `posters check` 0 violation；`icons check` 0 violation；
- `run-summary.evidence_checks.checkers` 里是否出现
  `posters warnings: POSTERS_HEADLINE_INCONSISTENT / POSTERS_COPY_GENRE / POSTERS_SCREENSHOT_AREA / POSTERS_TOO_SIMILAR`；
- `store-posters.json` schemaVersion 4；五张 composition 是新 5 条；
- `casino-icon.json` schemaVersion 3；签名 `three-aces`；标签 `3 PATTI`；
- `production-result.json` 状态与人工项。

### 6.3 取件与视觉复核

```bash
$PY -m pi_factory.fleet pull <task-id> --remote
# 默认落到 ~/Downloads/pi-fleet/<task-id>/
```

- 从交付 ZIP 解出 `icon.png` 与 `screenshots/01..05.png`；
- 我生成联系表，逐张对照 D42 规则：
  - 五张 headline 都是 `design-identity.names.en`；
  - 至少 3 张（含 01）是真实三牌玩法截图；
  - 截图区约 30%–42%，厚金框、正视；
  - 三张 A 第一前景，金币/筹码是底座/点缀，不是满屏金币；
  - 亮金 + 深红/皇家紫，无 glass-neon / 水彩 / 像素 / 蓝图 / 棕褐主导；
  - 人物不抢戏（默认不出现）；
  - 五张构图有差异，不是同一套金币地毯；
  - icon：三张 A 完整、`3 PATTI` 清晰、48px 可辨。

### 6.4 运行后状态

- 两台 `fleet status` 仍 online、`repoDirty=false`、无 orphan；
- 两台 `git status` clean；
- `fleet doctor` 两台 route probe 仍 ok；
- artifact / pull / batch report 均可复现。

## 7. 判定

| 结果 | 判定 |
|---|---|
| job succeeded + posters/icons strict ok + 视觉通过 + artifact/pull/report 全通 | **D42 3A/3B 通过；cocos-01 单机端到端通过** |
| job succeeded，但 posters/icons violation 或视觉明显不达标 | D42 未通过；记录失败点，修 prompt/registry 后**再跑 1 个 teen-patti** |
| job partial/failed，但根因是 provider/网络/环境 | cocos-01 未通过；修环境后重跑；D42 不评价 |
| job 跑到 local 而非 cocos-01 | 立即 stop；cocos-01 未验证，修路由/能力后重跑 |
| 双机并发未触发 | 本次不评价；另做一次 2 订单实验（1 Unity local + 1 Cocos cocos-01） |

## 8. 产出

- `reports/2026-11-25-D42-cocos01-联合试点.md`：前置状态、批次/任务号、时长/成本、
  检查器结果、3B warnings、联系表、结论。
- 更新 `current.md`（D42 3A/3B 验证态 + cocos-01 单机验收态）。
- 如通过：D41 §17.7 的“真实双机成功验收”仍**未完成**（本次只单机 cocos-01）；
  可在报告中明确写“cocos-01 单机成功，双机并发待另测”。

## 9. 时间与成本

| 阶段 | 预计 |
|---|---|
| 前置（更新/重启/VPN/doctor） | 20–30 min |
| 任务本身 | 4–8 h（参考近期 Cocos 任务） |
| 事后检查/取件/联系表/报告 | 30–60 min |
| 预算 | 5 USD（仅记录） |

## 10. 明确不做

- 不在本次加第二个订单做双机并发；
- 不在任务运行中改任一台仓库（worker 用冻结 bundle，但后续匹配要 clean）；
- 不删除 worker 任务目录，直到检查/取件完成；
- 不手工 `fleet upload`，除非 artifact 缺失；
- 不把 `posters` 的 3B warning 当成失败（本次先观察；是否升级为硬门禁另行决定）。
