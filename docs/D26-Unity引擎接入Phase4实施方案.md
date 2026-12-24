# D26 · Phase 4 Unity 真实试点实施方案

> **历史归档（2026-11-17）**：本文是已执行的 Phase 4 试点方案，不再作为现行规范。
> 现行基线见 [`D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md)，状态见 [`current.md`](../current.md)。
> **D41 Phase 0（2026-11-18）**：现行调度口径为单机一任务；跨机并发按 `decisions/00` §44（Phase 3 机队控制面、Phase 4 自动化批次、Phase 5 LaunchAgent/caffeinate/运行态检查已实施（Phase 5 真实夜间验收未执行）；双机并发 Phase 6（代码已实施；真实验收未完成））。
> 本文其余内容为历史执行计划。

> 文档版本：v1.1（实施计划，已执行）｜日期：2026-10-27｜状态：**已执行（2026-10-26 试点完成；结果见 [`prep/unity-phase4/phase4-report.md`](../prep/unity-phase4/phase4-report.md)）**
> 上位基线：[`docs/D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md) v1.15（计划制定时 v1.12）
> 冻结约束：[`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md) §27
> 原始需求来自外部文件 `unity-android-export-guide.md`。查当前生产要求见仓库内的 [Unity 交付合同](contracts/d43-2/交付合同-unity.md)。
> 适用范围：D26 Phase 4（一个真实 Unity 游戏的端到端生产试点、缺陷闭环、试点报告）
> 说明：本文件是执行计划，不替代 D26 基线。实施中如发现必须偏离，先更新 D26 基线，再改代码；
> 任何偏离都必须写入 Phase 4 报告。

---

## 1. 目标与结论

### 1.1 一句话目标

用**一个真实游戏**（建议 `gomoku`）跑通 Unity 的完整生产链，证明 Phase 3 的脚本/Editor 骨架
不仅能处理空工程，也能处理真实游戏代码、美术、音频、字体、AVD 运行与外层交付 ZIP：

```text
控制台新建 Unity 任务 → 预检 → pi 生产
  → new-project → 游戏代码/美术/音频/字体 → test → export
  → build-verify → AVD 安装运行/截图录屏 → package → verify-bundle --rebuild
  → 外层 <任务编号>-unity.zip → 两层解压复验 → Cocos 回归
```

### 1.2 Phase 4 完成后的准确表述

**可以宣称：**

> 1 个真实 Unity 游戏（`gomoku`）已完成端到端生产；六步公共 pipeline、AVD 真实运行、
> 外层 `<任务编号>-unity.zip`、两层解压复验与 Cocos 回归均通过；Unity 真实生产链路已验证。

**不可以宣称：**

> Unity 全品类/全部游戏端到端通过；Unity 6000.3.x LTS 已验证；与融合脚本兼容；
> 跨平台可重建；商店最终发布/提审通过；内容质量已达到所有品类标准。

`gomoku` 是 **STRATEGY / LANDSCAPE**，只覆盖该类别与方向；`puzzle`（PUZZLE / PORTRAIT）等
其它类别仍属于后续试点或 Phase 6 之后的范围。

### 1.3 Phase 4 与 Phase 3/5/6 的分界

| 阶段 | 内容 | 本计划关系 |
|---|---|---|
| Phase 3（已完成） | Unity pipeline + Editor 骨架 + fixture + 空工程六步冒烟 | Phase 4 的输入；不重复做 |
| **Phase 4（本计划）** | **一个真实游戏端到端试点 + 试点暴露缺陷的最小闭环 + 试点报告** | 本文件 |
| Phase 5 | decisions/docs/README/AGENTS/current/`reports/D26-Unity引擎接入.md` 全量回填 | 不在本计划内；仅做最小状态回填 |
| Phase 6 | Unity 6000.3.x LTS 版本条目与 fixture | 不在本计划内 |
| 非范围 | 融合脚本、APK 融合、加密、服务器发布、跨平台构建 | 明确不做 |

---

## 2. 当前基线

### 2.1 Phase 3 已落地的事实

| 项 | 当前值 | 来源 |
|---|---|---|
| Unity pipeline | `pipeline/unity_android_pipeline.py` v1.1.0，SHA-256 `d1dace…` | `config/environment.json` |
| Unity 六步 | `new-project` / `test` / `export` / `build-verify` / `package` / `verify-bundle --rebuild` 全部实现 | Phase 3 报告 |
| 空工程冒烟 | 六步全绿；bundle 53,300,862 B / SHA `1b9249…`；首次 APK 8,096,263 B / SHA `83188e…`；全新目录重建 APK 8,099,155 B / SHA `8735f6…` | `prep/unity-phase3/phase3-report.md` |
| Unity preflight | 登录 shell 下 46/46 全绿 | `current.md`、D26 §9 |
| Unity 模板 | 17 个占位符 / 92 处；Cocos 19 / 73 字节锁不变 | `tests/test_prompt.py` |
| 引擎抽象/调度 | `engines.py`、`engine.json`、run-summary/status/resume、TUI 引擎选择 | Phase 1–2 |
| 当前分支 | `phase4`，工作区 clean | `git status` |

### 2.2 本机环境锚点

| 项 | 当前值 |
|---|---|
| 主机 | macOS arm64 |
| Unity | 2022.3.62f2（`/Applications/Unity/Hub/Editor/2022.3.62f2/...`） |
| Unity JDK | 11.0.14.1（Unity 自带 `AndroidPlayer/OpenJDK`） |
| Unity NDK | 23.1.7779620（Unity 自带 `AndroidPlayer/NDK`） |
| Gradle | 7.5.1（Unity 自带 launcher；导出无 `gradlew`） |
| Android SDK | `/Users/openclaw/Library/Android/sdk`（platform 36 / build-tools 36.0.0） |
| AVD | `Pixel_10` |
| 磁盘 | 2026-10-26 检查约 185 GiB 可用（下限 20 GiB） |
| pi | 0.86.1（锁定） |
| 字体库 | `/Users/openclaw/Library/LinkCatLocalGameFactory/font-library` |

### 2.3 当前可复现的只读检查（2026-10-26）

| 检查 | 结果 |
|---|---|
| `dispatcher run --engine unity --game gomoku --dry-run` | `ok=true`、`engine=unity`、`unity_version=2022.3.62f2`、`zip_name=...-unity.zip`；零写入 |
| `prompt show --engine unity` | 17 个占位符 / 92 处，`complete=true` |
| `preflight --engine unity`（非登录 shell） | 45/46；仅 `openrouter_api_key` 缺失（环境变量问题） |
| `git status` | clean；分支 `phase4` |
| `state/factory.lock` | 残留锁，holder `teenpattim1m6lh2yxxtr`，pid 66568 **已不存在**（启动前需确认并清理） |

### 2.4 只有 Phase 4 才能关闭的缺口

| # | 缺口 | Phase 4 的验证方式 |
|---|---|---|
| 1 | 真实游戏 C# 代码能否在 Unity 2022.3 编译 | `new-project` 后 pi 写代码；`test` 编译并跑 EditMode |
| 2 | 三档字体是否真正进入 Android 构建 | `Assets/Resources/Fonts/` + APK 字体字节检查 |
| 3 | 真实美术/音频/动画与 uGUI 运行时构建是否可用 | AVD 安装运行、截图/录屏 |
| 4 | 真实游戏的 Export Project 是否完整 | `export` + `validate --mode raw` |
| 5 | 真实游戏的 D11 是否全过 | `build-verify` + `aapt2 dump badging` |
| 6 | 外层 ZIP 组装是否符合 Unity 合同 | 外层 ZIP 独立解压检查 |
| 7 | 控制台看板/报告 3/ZIP 名是否正确 | TUI 验收 |
| 8 | 真实任务的耗时/成本/重试行为 | `run-summary.json`、`cost-summary.json` |
| 9 | 源码能否重新 Export | 从 `production/<slug>/` 再 `export` 一次 |

---

## 3. 范围与边界

### 3.1 Phase 4 做什么

| # | 交付物 | 具体内容 | 验收方式 |
|---|---|---|---|
| 1 | 一个真实 Unity 试点任务 | 控制台选择 Unity + `gomoku`，跑完整生产 | 任务 `production-result.json` = success |
| 2 | 六步 pipeline 真实通过 | `new-project → test → export → build-verify → package → verify-bundle --rebuild` | 六步 exit 0 + JSON 摘要 |
| 3 | AVD 真实运行证据 | 安装 `acceptance.apk`，三模式/五活动/商店/设置/存档/返回 | `evidence/runtime/` 截图/录屏 |
| 4 | 外层交付 ZIP | `<任务编号>-unity.zip`，8 个文件：manifest/icon/5 截图/bundle | 独立解压 + 合同检查 |
| 5 | 两层解压复验 | 外层 ZIP 解压 → 取 `bundle.zip` → `verify-bundle --rebuild` | 全新目录重建 APK 过 D11 |
| 6 | 源码可再导出 | 从 `production/<slug>/` 再 `export` 一次 | 第二次导出 exit 0 + `validate` |
| 7 | 试点报告 | `prep/unity-phase4/phase4-report.md` + 小型证据副本 | 报告可复核 |
| 8 | 最小状态回填 | D26 基线、`current.md`、pipeline README（如行为变化） | 文档一致 |
| 9 | Cocos 零回归 | Cocos 预检 42 项、模板 19/73、pipeline SHA/ZIP/报告名不变 | 回归命令 |
| 10 | 缺陷闭环（如有） | 仅修试点暴露的 Unity 分支/共享检查器真实缺陷 | 新增回归 + 重新预检 |

### 3.2 Phase 4 明确不做

| 不做的事 | 归属/原因 |
|---|---|
| 第二个真实游戏、全品类试点 | 不在 Phase 4；一次试点只证明链路 |
| Unity 6000.3.x LTS 安装/验证/fixture | Phase 6 |
| 融合脚本、APK 融合、加密注入、服务器发布 | 非 D26 范围；不承诺 |
| Windows/Linux 构建、跨平台重建 | 明确不做；只本机 macOS arm64 |
| AAB/OBB/split、IAP/Ads/Analytics/UGS | 合同禁止 |
| 注册上传、商店提审、正式发布 | 交付候选，不是发布 |
| 重写 identity/registry/design/costs/商店图/图标生成 | 复用现有系统 |
| 为通过验收而放宽 D11/模板/预检/证据合同 | 禁止 |
| 在试点任务运行期间改 pipeline/Editor/模板并继续同一任务 | 禁止；见 §8.2 |
| Cocos pipeline/模板/报告名/ZIP 名/预检项改动 | 禁止 |
| Phase 5 级全量文档回填 | 只做最小状态回填 |
| 自动提交/推送 git | 是否 commit/push 由用户决定 |

### 3.3 允许的最小改动

| 文件 | 允许的改动 | 约束 |
|---|---|---|
| `pipeline/unity_android_pipeline.py` | 仅修试点暴露的真实缺陷 | 必须新增 fixture；重算 SHA；回填 `environment.json`；重跑 Unity preflight；**必须新开任务** |
| `pipeline/unity/editor/*.cs` | 仅修试点暴露的真实缺陷 | 用 Unity Roslyn 编译；刷新到工程；**必须新开任务** |
| `pipeline/test_unity_android_pipeline.py` | 为上述修复补 fixture | 不得降低既有断言 |
| `templates/交付ZIP生产Prompt-v3-unity.md` | 仅在发现指令歧义/缺失时做最小补充 | 保持 17 个 / 92 处；跑 `tests/test_prompt.py`；**必须新开任务** |
| `tests/test_prompt.py` | 仅在模板补充需要时同步断言 | Cocos 19/73 字节锁不得动 |
| `pi_factory/preflight.py` | 仅修 Unity 分支与脚本合同不一致 | Cocos 42 项名称/顺序/行为不变 |
| `pi_factory/console/*` | 仅修 Unity 任务显示/阶段推断的真实缺陷 | 展示层改动；不改变 dispatcher 成功判定 |
| `pi_factory/dispatcher.py` / `engines.py` / `prompt.py` | 仅修 Unity 分支真实缺陷 | Cocos 行为零回归 |
| `pi_factory/posters.py` / `icons.py` | 仅在检查器确有 bug 时修 | 不得放宽阈值；Cocos 回归必须绿 |
| `config/environment.json` | 仅 `unity_pipeline.sha256`（如 pipeline 改动） | Cocos/pipeline/unity 其他值不动 |
| `docs/D26-Unity引擎接入基线.md` | Phase 4 状态、试点结论、开放项 | 先改基线再改代码 |
| `current.md` | Phase 4 进度/完成记录 | 会话结束前更新 |
| `pipeline/README.md` | 仅当 Unity 命令行为发生变化 | 保留 Cocos 章节 |

### 3.4 不可破坏的不变量

1. Cocos 模板 19 个占位符 / 73 处，字节锁不变。
2. Cocos 预检 42 项，名称/顺序/行为不变。
3. Cocos pipeline SHA/版本、ZIP 名、报告 3 名不变。
4. Unity 模板 17 个占位符 / 92 处；六条命令签名不变。
5. D11 本地验收合同：compile/target=36、minSdk=24、权限恰好三条、无 BILLING、IL2CPP、ARM64。
6. Unity `bundle.zip` 只装 Export Project；源码、验收 APK、证据、日志、keystore 不进去。
7. 外层 ZIP 只含 `manifest.json` + `icon.png` + `screenshots/01..05.png` + `bundle.zip`。
8. 证据绝不进任何 ZIP；`manifest.targetPackageName` 与 Unity `applicationId` 一致。
9. 单机一任务；锁/重试/watchdog/成功判定不变；跨机并发按 D41 `decisions/00` §44（Phase 3 机队控制面、Phase 4 自动化批次、Phase 5 LaunchAgent/caffeinate/运行态检查已实施（Phase 5 真实夜间验收未执行）；双机并发 Phase 6（代码已实施；真实验收未完成））。
10. 只支持本机 macOS arm64；不做跨平台承诺。
11. 不伪造测试、SHA、构建结果或“Unity 端到端通过”。
12. 不在试点任务运行期间改 pipeline/Editor/模板后继续同一任务。

### 3.5 试点游戏的实施边界

- 只选 **`gomoku`**（STRATEGY / LANDSCAPE）。理由：规则确定、纯逻辑易测、15×15 棋盘、
  三模式（普通/限时/无限）自然、美术/音频复杂度低、参考图 10/10 横屏可用。
- `puzzle`（PUZZLE / PORTRAIT）只作为**备选**：若 `gomoku` 出现不可解的环境级阻塞（不是内容复杂度），
  可在记录原因后新开 `puzzle` 任务；不得为了“更容易”中途换游戏。
- 试点任务只做一次正式生产；失败重试沿用同一任务/会话；若必须改契约代码，则**新开任务**。
- 试点任务的内容质量按模板既有门槛验收；轻微视觉问题可登记，核心玩法缺失/假按钮/缺音频/
  导出不完整/构建失败/字体缺失/必要验证未执行不得判成功。

---

## 4. 试点游戏与设计输入

### 4.1 为什么选 `gomoku`

| 维度 | `gomoku` | `puzzle` |
|---|---|---|
| 类别/方向 | STRATEGY / LANDSCAPE | PUZZLE / PORTRAIT |
| 规则 | 15×15 落子、五连胜负，纯逻辑确定 | 交换/消除/连锁，动画与状态更复杂 |
| 三模式 | 普通积分 / 限时 / 无限自然成立 | 需要更多关卡与消除目标设计 |
| EditMode 测试 | 固定 seed + 棋盘断言容易 | 需要更多消除/连锁断言 |
| 美术/音频 | 棋盘、棋子、大厅、活动，量级较低 | 棋盘、方块、特效、连锁，量级更高 |
| 参考图 | 10/10 横屏可用 | 9/9 竖屏可用 |
| 首次真实试点的风险 | 最低 | 更高 |

### 4.2 任务参数（启动时确认）

| 参数 | 取值 |
|---|---|
| 引擎 | `unity` |
| Unity 版本 | `2022.3.62f2` |
| 游戏 | `gomoku`（手动选择；当日未使用） |
| 类别/方向 | `STRATEGY` / `LANDSCAPE`（由 registry 固定） |
| 最大尝试 | `3`（控制台可选；默认 5 也可，但试点建议 3 控制成本） |
| 监督总预算 | `720` 分钟（12h，沿用 `retry.budget_seconds=43200`） |
| wall 超时 | `8` 小时（留出 Gradle/AVD 余量；或 `0` 关闭，但需人工盯） |
| 任务编号 | 由 dispatcher 生成，记录在 `evidence/run-summary.json` |
| 包名 | 由 identity 生成，记录在 `evidence/identity.md` / `engine.json` |

> 注意：控制台“手动选择具体游戏”会显式放行当日一包（D19）；`gomoku` 当日未使用，
> 但仍会以 `allow_repeat_today=true` 传入，属于控制台既有行为，不是异常。

### 4.3 设计输入

- 设计方向由 `design.allocate` 硬分配（布局/风格/配色/字体组/成长系统/商店呈现），
  试点任务必须逐项落地并写 `evidence/design-identity.json`。
- 大厅参考图只用于信息架构，不照搬布局/配色/美术风格。
- `gomoku` 是非 CASINO，不生成 `casino-icon.json` / `icon-thumbnails/`（D37 Round 2 起改为生成
  `icon-evidence.json` v1 与 48/64/96/128 缩略图）；但仍必须生成 `store-posters.json` v3 与
  `store-posters/raw/`、`NN-prompt.txt`。

---

## 5. 交付物

### 5.1 任务产物（在 `output/<YY-MM-DD>/<任务编号>/`）

```text
<任务编号>/
├── <任务编号>-unity.zip          # 唯一正式交付包
├── production/<slug>/            # 完整 Unity 源码工程
│   └── build/unity-export/       # Export Project（不进 ZIP）
├── delivery-staging/
│   ├── manifest.json
│   ├── icon.png                  # 1024×1024
│   ├── screenshots/01..05.png    # 1024×500
│   └── bundle.zip                # 只装 Export Project
└── evidence/
    ├── reports/01..04（报告 3 为 03-unity-android-build-runtime.md）
    ├── engine.json
    ├── production-evidence-manifest.json
    ├── environment.md
    ├── material-sources.md
    ├── design-identity.json
    ├── store-posters.json
    ├── store-posters/raw/NN.png + NN-prompt.txt
    ├── production-result.json
    ├── build-logs/
    ├── test-results/
    ├── runtime/
    ├── acceptance.apk
    └── SHA256SUMS
```

### 5.2 仓库内 Phase 4 产物

```text
docs/
└── D26-Unity引擎接入Phase4实施方案.md     # 本文件
prep/unity-phase4/
├── phase4-report.md                       # 试点报告（提交）
├── step0-readiness.md                     # 前置门记录
├── baseline-hashes.txt                    # 启动前 SHA 快照
├── pilot-task.json                        # 任务/引擎/游戏/包名/时间
├── six-step-timings.txt                   # 六步 exit/耗时
├── outer-zip-verification.json            # 外层 ZIP 独立检查
├── posters-check.json                     # D25 检查器结果
├── regression.txt                         # Cocos/全量回归
└── evidence/                              # 小型 JSON/日志尾副本（提交）
```

大产物（源码工程、Export、APK、bundle、截图）留在 `output/`（gitignore）或
`prep/scratch/unity-phase4/`（gitignore），不提交。

### 5.3 Phase 4 报告（`prep/unity-phase4/phase4-report.md`）至少包含

1. 环境与版本（Unity/JDK/SDK/NDK/Gradle/build-tools/AVD/pi）。
2. 任务身份（任务编号、游戏、类别/方向、包名、设计方向、开始/结束时间、attempt、成本）。
3. 六步结果（exit/耗时/关键 JSON/日志路径）。
4. Export Project 合同（结构/SDK/ABI/IL2CPP/权限/图标/身份）。
5. `acceptance.apk`（大小/SHA/badging/权限/`libil2cpp.so`）。
6. `bundle.zip`（大小/条目/第一层/禁止项/IL2CPP 两块/执行位）。
7. AVD 运行证据（设备、三模式、五活动、商店、设置、存档、返回/后台）。
8. 外层 ZIP（成员/manifest/icon/截图/独立解压/两层复验）。
9. 源码再导出结果。
10. 控制台看板/报告 3/ZIP 名。
11. 偏差与缺陷（发现/修复/新任务/未修复）。
12. 未验证项与已知问题。
13. Cocos/全量回归。
14. 结论：通过 / 有条件通过 / 阻塞；明确不能宣称的范围。

---

## 6. Step 0 — 前置门（0.5–1 h）

**目标**：在烧真实任务成本前，把环境、锁、密钥、AVD、基线哈希全部确认；任何一项不通过都不得启动。

### 6.1 检查清单

| # | 检查 | 命令/方法 | 通过标准 | 证据 |
|---|---|---|---|---|
| 0.1 | 分支/工作区 | `git status --short`、`git rev-parse --abbrev-ref HEAD`、`git rev-parse HEAD` | 在 `phase4`；无未预期改动；记录 HEAD | `step0-readiness.md` |
| 0.2 | 无运行中 dispatcher | `pgrep -fl "pi_factory.dispatcher"` | 无输出 | 同上 |
| 0.3 | 残留锁 | 读 `state/factory.lock`；`ps -p <pid>` | pid 不存在才可删除；删除后确认 `probe` 不再 busy | 同上 |
| 0.4 | 登录 shell 密钥 | 在登录终端 `test -n "$OPENROUTER_API_KEY"` | 已设置；只判存在性，不打印值 | 同上 |
| 0.5 | Unity 预检 | `python3 -m pi_factory.dispatcher preflight --engine unity` | 登录 shell 46/46；非登录 shell 只允许 `openrouter_api_key` 失败 | `preflight-unity.json` |
| 0.6 | Cocos 预检基线 | `python3 -m pi_factory.dispatcher preflight --engine cocos` | 42 项全绿 | `preflight-cocos.json` |
| 0.7 | pipeline/模板 SHA | `shasum -a 256` 四个文件 | 与 `environment.json`/测试锁定一致 | `baseline-hashes.txt` |
| 0.8 | Unity dry-run | `python3 -m pi_factory.dispatcher run --engine unity --game gomoku --dry-run` | `ok=true`；`zip_name` 以 `-unity.zip` 结尾；零写入 | `dry-run.json` |
| 0.9 | Unity 模板 | `python3 -m pi_factory.prompt show --engine unity` | 17 个 / 92 处；无未知/缺失 | `prompt-show.json` |
| 0.10 | AVD 存在 | `emulator -list-avds` / `~/.android/avd/Pixel_10` | `Pixel_10` 存在 | `step0-readiness.md` |
| 0.11 | AVD 可启动 | 启动 AVD；`adb wait-for-device`；`adb shell getprop` | `ro.build.version.sdk` / `ro.product.cpu.abi` 可读 | 同上 |
| 0.12 | adb 安装冒烟 | `adb install -r` 一个已有 APK 或空包；`adb shell pm list packages` | 可安装/可启动（不要求业务） | 同上 |
| 0.13 | 磁盘 | `df -h` | ≥20 GiB 可用 | 同上 |
| 0.14 | 控制台 | `./console.command`（登录终端） | TUI 可启动；任务表/状态栏正常 | 截图/文字记录 |

### 6.2 启动前必须处理的已知项

| 项 | 当前状态 | 处置 |
|---|---|---|
| `state/factory.lock` 残留 | holder pid 66568 已不存在 | 确认无 dispatcher 后删除锁文件；不得在 pid 存活时删除 |
| `OPENROUTER_API_KEY` | 非登录 shell 缺失 | 从登录终端启动控制台；agent 的 sandbox shell 不作为生产启动环境 |
| wall 超时 | 默认 6h | 控制台新建任务时填 `8` 小时（或 `0` 关闭但人工盯） |
| 监督预算 | 默认 12h | 保持 720 分钟；与 `retry.budget_seconds=43200` 一致 |
| 当日游戏限制 | `gomoku` 当日未使用 | 手动选择会显式放行；记录 `game_selection.repeat_today` |

### 6.3 Step 0 退出条件

- 0.1–0.14 全部通过，或失败项有明确的、不改变生产合同的处置。
- `prep/unity-phase4/step0-readiness.md` 已写，包含 HEAD、SHA、预检 JSON、AVD/adb 输出。
- 未写入 `output/` 任何试点任务目录。
- 未修改任何 pipeline/模板/生产代码。

---

## 7. 执行步骤

> 以下步骤按模板顺序执行；AVD 运行插在 `build-verify` 与 `package` 之间（D26 §5.3 数据流）。

### Step 1 — 从控制台启动试点任务（10 min + 生产等待）

**主路径（TUI，D26 §10.2 要求）：**

1. 在登录终端运行 `./console.command`（或 `bin/linkcat`）。
2. 新建任务：
   - 引擎：`Unity 2022.3.62f2`
   - 游戏：手动选择 `gomoku`（不是“自动”）
   - 最大尝试：`3`
   - 监督总预算：`720` 分钟
   - wall 超时：`8` 小时
3. 预检门：必须全部通过；失败则停止，不进生产。
4. 启动；记录开始时间、任务编号、控制台日志路径（`state/console/runs/`）。

**备选路径（CLI，仅当 TUI 无法交互时）：**

```bash
python3 -m pi_factory.dispatcher run \
  --engine unity --unity-version 2022.3.62f2 \
  --game gomoku --max-attempts 3 --retry-budget 43200 --timeout 28800
```

若使用 CLI，必须在报告中注明“未走 TUI”，并在 Step 5 单独补做 TUI 看板验收
（可用 `dispatcher status` + 控制台只读附着）。

**启动后立即核对：**

- `evidence/engine.json`：`engine="unity"`、`engineVersion="2022.3.62f2"`、模板 SHA、pipeline SHA。
- `evidence/prompt.md`：已渲染，无 `{{`/`}}`。
- `evidence/identity.md`、包名。
- `evidence/run-summary.json` 的首条 run：`engine`/`engine_version` 存在。
- `evidence/design-banned-names.json`、`design-identity.json` 的输入就绪（后者由 pi 写）。

### Step 2 — 六步 pipeline 检查点

每个检查点都只看**本任务目录**内的证据；不得复用旧任务/旧导出/旧 APK。

#### 2.1 `new-project`

| 项 | 期望 |
|---|---|
| 命令 | 模板 §五 的 `new-project`；参数全部来自占位符 |
| exit | 0 |
| 工程 | `production/<slug>/ProjectSettings/ProjectVersion.txt` = `2022.3.62f2` |
| 准备 JSON | `build/unity-prepare.json`：`targetSdkInEditor=36`、`minSdkInEditor=24`、`scriptingBackend=IL2CPP`、`architectures=ARM64`、方向 `LANDSCAPE` |
| 目录 | `Assets/Scripts`、`Assets/Resources/{Art,Audio,Fonts}`、`Assets/Tests/EditMode`、`Assets/Scenes/Main.unity` |
| 日志 | `evidence/build-logs/unity-create.log`、`unity-prepare.log` |
| 失败处理 | 环境/许可/工具链 → 操作处置后 resume；Editor 脚本 bug → 停止、修、新任务 |

#### 2.2 游戏代码/素材检查（`new-project` 后、`test` 前）

| 项 | 期望 |
|---|---|
| 启动入口 | `GameApp.Start()` 真实实现；无假桩；`GameBootstrap` 只调用它 |
| 纯逻辑 | 玩法规则模块不依赖 UnityEngine；固定 seed；EditMode 测试覆盖 |
| 三模式 | 普通积分/限时/无限（或合理替代）真实差异 |
| 五活动 | 参与/目标/进度/完成/奖励/领取状态；防重复领取；存档持久 |
| 商店 | 本地虚拟货币；装饰/玩法商品；余额/购买/限制/存档 |
| 设置 | 音乐/音效独立调节；玩法说明；保存 |
| 字体 | `Assets/Resources/Fonts/` 三角色（headings/numerals/body）；TTF/OTF；许可文件；无库外字体 |
| 美术/音频 | `Assets/Resources/Art|Audio/`；无纯色/Emoji/占位；真实生图来源登记 |
| UI | 运行时 uGUI；不手写 scene/prefab YAML；不引入 IAP/Ads/Analytics/UGS |

若此处发现模板/骨架能力不足，按 §8.2 处理；不要在 `new-project` 产出的工程上手工绕过公共脚本。

#### 2.3 `test`

| 项 | 期望 |
|---|---|
| 命令 | 模板 §五 的 `test` |
| 结果 | `evidence/test-results/unity-editmode.xml` 存在；`total>0`；`failed=0`；`errors=0`；无 `result="Failed"` |
| 日志 | `evidence/build-logs/unity-test.log` |
| 失败处理 | 代码/测试问题 → pi 修；测试框架/asmdef → 查工程；pipeline 质量问题 → 停/修/新任务 |

#### 2.4 `export`

| 项 | 期望 |
|---|---|
| 命令 | 模板 §五 的 `export`；`--icon` 默认找到任务根 `icon.png` |
| 结果 | `build/unity-export-result.json`：`BuildResult.Succeeded` |
| `validate raw` | `ok=true`；结构/SDK/ABI/IL2CPP/身份/权限/无 AAB-OBB |
| SDK | compile/target=36、min=24 |
| 权限并集 | 恰好 `INTERNET` / `ACCESS_NETWORK_STATE` / `ACCESS_WIFI_STATE`；无 BILLING |
| 图标 | 五档 `mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/app_icon.png` = 48/72/96/144/192；adaptive XML 已移除 |
| build-tools | 两个模块 `buildToolsVersion=36.0.0` |
| 身份 | `applicationId`/`versionCode=1`/`versionName=1.0`/方向/名称与任务一致 |
| 日志 | `evidence/build-logs/unity-export.log` |
| 失败处理 | 图标/权限/身份/导出结构 → 先查模板与 pipeline；pipeline 契约缺陷 → 停/修/新任务 |

#### 2.5 `build-verify`

| 项 | 期望 |
|---|---|
| 命令 | 模板 §五 的 `build-verify` |
| 结果 | `evidence/acceptance.apk` 存在；`test-results/apk-badging.{txt,json}` 存在 |
| D11 | 包名/版本、compile/target=36、min=24、权限三条、无 BILLING、native-code arm64 |
| APK 内部 | `lib/arm64-v8a/libil2cpp.so`、`libunity.so`、`libmain.so` |
| 原导出 | 构建前后哈希不变 |
| 日志 | `evidence/build-logs/gradle-verify.log` |
| 失败处理 | Gradle/NDK/aapt2/AGP 组合 → 记录实际组合；真实兼容缺陷 → 停/修/新任务 |

#### 2.6 AVD 安装与运行（插在 `package` 前）

| 项 | 期望 |
|---|---|
| 设备 | `Pixel_10`（或等效设备；记录实际） |
| 安装 | `adb install -r evidence/acceptance.apk` 成功；包名正确 |
| 冷启动 | 启动无崩溃/黑屏/卡死 |
| 三模式 | 每个模式真实进入、操作、结算、重开、返回大厅 |
| 五活动 | 参与/进度/完成/领取/防重复领取 |
| 商店/设置 | 购买/扣款/限制/存档；音乐/音效/说明/保存 |
| 玩家决策 | 非限时模式开始后至少 30 秒不操作，不得自动行动/结算；执行不同合法操作，状态/资源/回合按规则推进；一次点击不重复执行 |
| 存档 | 重启后恢复；首次启动/异常存档处理 |
| 后台/返回 | 后台恢复；Android 返回桌面确认 |
| 截图/录屏 | `evidence/runtime/`；至少 5 张**不同**真实截图供商店图使用；连续录屏覆盖关键流程 |
| 设备信息 | `evidence/environment.md` 记录 AVD/系统/ABI |
| 失败处理 | 模拟器/adb/驱动 → 操作处置；游戏 bug → pi 修；修后重新 `build-verify`+安装，旧证据不得复用 |

> AVD 运行后如果修改了工程（修 bug），必须重新 `test`/`export`/`build-verify`，
> 重新截图/录屏；不得用旧版本证据。

#### 2.7 `package`

| 项 | 期望 |
|---|---|
| 命令 | 模板 §五 的 `package`；输出 `delivery-staging/bundle.zip` |
| 第一层 | `launcher/`、`unityLibrary/`、`settings.gradle`、`build.gradle`、`gradle.properties`、`gradle/` |
| 禁止项 | 无 `Assets/`、`ProjectSettings/`、`Packages/`、`launcher/build/`、`unityLibrary/build/`、`.gradle/`、`.idea/`、`symbols/`、`local.properties`、aapt2 覆盖、`ndkPath`、APK/AAB/OBB、keystore、日志、绝对路径 |
| 必须保留 | `Il2CppOutputProject/IL2CPP/build/deploy/`（含 `il2cpp`、`bee_backend/mac-arm64/`）与 `Source/il2cppOutput/` |
| 执行位 | `il2cpp`/`bee_backend` 保留 |
| 摘要 | 条目数/大小/SHA-256 写入 stdout JSON 与报告 |
| 失败处理 | 过滤/保留/路径泄漏 → 修 pipeline；修后新任务 |

#### 2.8 `verify-bundle --rebuild`

| 项 | 期望 |
|---|---|
| 命令 | 模板 §五 的 `verify-bundle --rebuild`；从 `delivery-staging/bundle.zip` |
| 解压 | 全新临时目录；不依赖原导出 |
| 校验 | `validate --mode delivery` 通过 |
| 重建 | Gradle 构建 APK；D11 全项；APK 内 `libil2cpp.so` |
| 日志 | `evidence/build-logs/verify-bundle.log` |
| 失败处理 | 同 §8.2；不得跳过 `--rebuild` 或伪造重建结果 |

### Step 3 — 外层 ZIP 与交付验收

由 pi 按模板组装；host 侧必须独立复核，不只看 pi 的 `production-result.json`。

| 项 | 期望 |
|---|---|
| 外层 ZIP | `output/<day>/<task>/<task>-unity.zip`，不得覆盖已存在同名成功 ZIP |
| 成员 | `manifest.json`、`icon.png`、`screenshots/01..05.png`、`bundle.zip` 共 8 个文件 |
| `manifest.json` | 9 字段；`platform="unity"`；`code` 合法；`targetPackageName` 一致；`version="1.0"`；`locales` 至少 zh/en；category/orientation 一致 |
| `icon.png` | 1024×1024；无透明外边距；无文字（除允许的玩法名称标签，`gomoku` 不适用） |
| `screenshots` | 5 张；1024×500；五张源截图不同；与 `store-posters.json` 一致 |
| 禁止项 | 无源码/Export/APK/证据/日志/keystore/绝对路径/原参考图 |
| `SHA256SUMS` | 覆盖外层 ZIP、`bundle.zip`、交付文件；证据不进 ZIP |
| `production-result.json` | `status="success"`、`zipPath` 指向外层 ZIP、`engine="unity"` |
| 两层复验 | 外层 ZIP 解压 → 取 `bundle.zip` → 全新目录 `verify-bundle --rebuild`；D11 通过 |
| 源码再导出 | 从 `production/<slug>/` 再 `export` 到 `build/unity-export-reexport`；`validate --mode raw` 通过；不覆盖交付导出 |
| D25 检查 | `python3 -m pi_factory.posters check <task_dir> --strict` 通过；人工看 5 张（标题/短句逐字、截图保真、无额外文案） |
| 看板 | TUI：任务表引擎 Unity；当前任务 `[unity]`；报告 3 为 `03-unity-*`；证据清单 17/17；ZIP 名 `-unity.zip` |
| `dispatcher status` | 该任务 `engine="unity"`、`zip_name` 正确 |

### Step 4 — Cocos 与全量回归

```bash
# Cocos 预检 42 项
python3 -m pi_factory.dispatcher preflight --engine cocos

# Unity 预检 46/46（登录 shell）
python3 -m pi_factory.dispatcher preflight --engine unity

# 全量回归
/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest \
  tests pipeline/test_cocos_android_pipeline.py pipeline/test_unity_android_pipeline.py -q

# Cocos dry-run（零写入）
# 注意：若当日已用 gomoku，dry-run 也会被日限拒绝；改用当日未用游戏（本次用 blackjack）。
python3 -m pi_factory.dispatcher run --dry-run --game gomoku
```

通过标准：

- Cocos 42 项全绿；Cocos 模板 19/73；Cocos pipeline SHA/版本、ZIP 名、报告 3 名不变。
- Unity 46/46（登录 shell）。
- 全量 pytest 全绿（允许既有 skip；不得新增失败）。
- Cocos dry-run 零写入、`zip_name` 无 `-unity`。

### Step 5 — Phase 4 收口

1. 写 `prep/unity-phase4/phase4-report.md`（结构见 §5.3）。
2. 更新 `docs/D26-Unity引擎接入基线.md`：
   - 变更记录新增 v1.13（或下一版本）；
   - §9 Phase 4 状态；
   - §10.2 试点结果；
   - §11 开放项关闭/新增；
   - 明确“一个试点通过，不代表全品类”。
3. 更新 `current.md`：
   - D26 Phase 4 完成/阻塞；
   - 任务编号、包名、ZIP、APK、bundle、关键 SHA；
   - 下一步（Phase 5 文档回填）。
4. 如 pipeline 命令行为变化，更新 `pipeline/README.md`；否则不动。
5. 检查 `git status`：只包含预期文件；大产物在 gitignore；无密钥/许可内容。
6. 是否 commit/push 由用户决定；本计划不自动提交。

---

## 8. 失败分级与处置

### 8.1 三类失败

| 类型 | 例子 | 处置 | 是否改代码 |
|---|---|---|---|
| A. 操作/环境失败 | provider 429、网络抖动、AVD 未启动、adb 掉线、磁盘、许可、锁残留 | 按 dispatcher 重试/冷却；操作处置后 `resume` | 否 |
| B. 任务内可修复失败 | C# 编译错误、测试失败、美术不达标、商店图不达标、ZIP 组装错误、存档 bug | pi 在本任务内修；重新生成受影响产物与证据 | 否（只改任务工程） |
| C. 契约/工具缺陷 | pipeline 命令 bug、Editor C# 骨架 bug、模板指令歧义、preflight 合同不一致、控制台 Unity 显示 bug | 停止任务；修代码/模板；补测试；重算 SHA；预检；**新开任务** | 是 |

### 8.2 “改契约必须新任务”规则

`evidence/engine.json` 记录模板 SHA 与 pipeline SHA；`production-evidence-manifest.json` 记录
pipeline 版本/SHA。若在任务运行期间修改 pipeline/Editor/模板，旧任务证据会与新代码不一致。
因此：

1. **任务运行期间**：只允许任务内工程代码/素材修改（B 类）；不允许改公共 pipeline/Editor/模板。
2. **发现 C 类缺陷**：停止当前任务，保留其证据（不得删除/改写），记录失败命令与日志。
3. 修复代码/模板，补 fixture/断言，重算 `unity_pipeline.sha256`，更新 `tests/test_engines.py`，
   跑 `preflight --engine unity` 与全量回归。
4. **新开一个任务**（新任务编号）重新生产；不得在旧任务上 `resume` 后声称“修复后通过”。
5. 若只是控制台展示层 bug（不影响 `engine.json`/run-summary/成功判定），可在任务运行中修，
   但必须在报告中记录。

### 8.3 失败决策树

```text
失败
├─ 是否是环境/网络/AVD/锁/许可？
│  ├─ 是 → 操作处置 → 原任务 resume（不改代码）
│  └─ 否
├─ 是否是任务工程内的代码/素材/测试/组装问题？
│  ├─ 是 → pi 在任务内修 → 重新生成受影响产物 → 继续
│  └─ 否
├─ 是否是公共 pipeline/Editor/模板/预检/控制台合同缺陷？
│  ├─ 是 → 停止 → 修代码+测试+SHA+预检 → 新任务
│  └─ 否
└─ 是否要求放宽 D11/模板/预检/证据合同？
   ├─ 是 → 停止并报告，不得放宽
   └─ 否 → 记录未分类失败，停止并报告
```

### 8.4 必须停止并报告的情况

出现任一情况，不得“硬凑”，不得声称 Phase 4 通过：

1. 真实游戏 C# 无法在 Unity 2022.3.62f2 编译，且不是任务内可修问题。
2. `test` 无法产生有效结果，或必须注入假测试/零测试才能通过。
3. `export` 无法生成完整 Export Project，或必须手工拼凑/复用旧导出。
4. D11 无法在本地验收 APK 上全过，且只能通过放宽权限/计费/版本合同解决。
5. `package`/`verify-bundle` 无法生成合同合规的 bundle，或必须把源码/APK/绝对路径塞进 bundle。
6. 外层 ZIP 无法按 8 文件结构组装/独立复验。
7. AVD/真机不可用且没有等效设备，导致运行验收无法执行。
8. 为通过验收需要修改 Cocos 模板/预检/ZIP/报告名。
9. 证据完整性无法保证（需要复用旧产物、改 pipeline 后继续旧任务、伪造 SHA/测试/构建结果）。
10. 12h 预算/8h wall 超时耗尽且没有明确恢复路径。

报告必须写明：失败命令、任务编号、日志路径、期望/实际值、已尝试方案、建议的基线变更。

### 8.5 回滚策略

| 场景 | 回滚 |
|---|---|
| 试点任务失败但证据完整 | 保留任务目录与 `run-summary`；新任务重跑；不删除旧任务 |
| pipeline 修复后 preflight 失败 | 回到修复前提交/工作区；不启动新任务 |
| AVD 运行不通过 | 修游戏或环境；重新 `build-verify`+安装；旧截图作废 |
| 外层 ZIP 组装错误 | 在任务内重新组装并重算 `SHA256SUMS`；旧 ZIP 不得作为成功产物 |
| 误删/覆盖已有产物 | 立即停止；从 git/备份恢复；不得用旧产物冒充新任务 |

---

## 9. 验收标准

### 9.1 Phase 4 正式退出条件

- [ ] 控制台以 Unity 引擎启动 `gomoku` 任务，预检通过，任务 `production-result.json` = success。
- [ ] `new-project` 成功，工程版本 2022.3.62f2，targetSdk 36 / minSdk 24 / IL2CPP / ARM64。
- [ ] `test` 结果 XML `total>0`、`failed=0`、`errors=0`。
- [ ] `export` 的 `validate --mode raw` 通过；权限恰好三条、无 BILLING；五档图标正确。
- [ ] `build-verify` 构建 APK 成功；D11 全项；APK 内 `libil2cpp.so` 存在；原导出哈希不变。
- [ ] AVD 安装运行成功；三模式/五活动/商店/设置/存档/返回/后台验证；截图/录屏真实。
- [ ] `package` 的 `bundle.zip` 第一层/禁止项/IL2CPP 保留/执行位/体积符合合同。
- [ ] `verify-bundle --rebuild` 从全新目录重建 APK 并过 D11。
- [ ] 外层 `<任务编号>-unity.zip` 8 个文件；manifest/icon/5 截图/bundle 合同通过。
- [ ] 外层 ZIP 解压后的 bundle 再跑一次 `verify-bundle --rebuild` 通过。
- [ ] 从 `production/<slug>/` 再 `export` 一次成功，`validate --mode raw` 通过。
- [ ] `posters check --strict` 通过；人工看 5 张商店图。
- [ ] `SHA256SUMS` 覆盖外层 ZIP、bundle、交付文件；证据不进 ZIP。
- [ ] 控制台看板 17/17；报告 3 为 `03-unity-*`；任务表显示 Unity；`dispatcher status` engine/zip_name 正确。
- [ ] Cocos 预检 42/42、模板 19/73、pipeline SHA/版本/ZIP/报告名不变。
- [ ] Unity 预检 46/46（登录 shell）。
- [ ] 全量 pytest 全绿。
- [ ] `prep/unity-phase4/phase4-report.md` 与 D26/current 更新；报告明确不能宣称的范围。

### 9.2 有条件通过

仅允许以下非阻塞项：

- 不影响功能与产物正确性的轻微视觉问题（如实登记）。
- 某些非核心设备/系统版本未覆盖（记录实际覆盖范围）。
- 非核心交互路径未逐一验证（列出未验证项）。

以下**不得**作为“有条件通过”：核心玩法缺失、假按钮、缺音频、导出不完整、工程引用失效、
构建失败、字体缺失、签名材料泄露、必要验证未执行、D11 未全过、外层 ZIP 合同不成立。

### 9.3 质量门（试点任务内容）

- 三个模式真实可玩且差异真实；五个活动真实可参与/领取；商店真实扣款；设置真实生效。
- 玩家决策硬要求：非限时模式等待 30 秒不自动行动/结算；合法操作推进；一次点击不重复执行。
- 字体三角色进入 APK（按字节）；无库外字体；许可文件随工程。
- 素材来源 `material-sources.md` 完整；商店图 `store-posters.json` v3 与 raw 一致。
- 设计身份 `design-identity.json` 与工程/模板一致；名称未命中禁止清单。
- 无 BILLING/IAP/Ads/Analytics/UGS；无联网功能。

### 9.4 零回归

- Cocos pipeline/模板/预检/ZIP/报告名不变。
- Unity 模板 17/92 不变（除非本计划明确补充并测试）。
- 旧任务不受影响；`resume` 旧任务仍按 Cocos。

---

## 10. 风险与应对

| 风险 | 触发点 | 影响 | 应对 |
|---|---|---|---|
| 真实游戏代码编译失败 | Step 2.2/2.3 | 无法 test/export | pi 任务内修；Editor 骨架 bug → 停/修/新任务 |
| 字体未进入 APK | Step 2.4/2.5 | 交付缺失 | 早期检查 `Assets/Resources/Fonts`；APK 内按字节检查 |
| 美术/音频/商店图质量不达标 | Step 2.6/Step 3 | 交付不合格 | pi 迭代；最多 3 次；不得本地叠字/占位降级 |
| AVD 无法启动/安装 | Step 0.11/2.6 | 无运行证据 | 启动前设备冒烟；换等效设备并记录 |
| Gradle/NDK/build-tools 组合问题 | Step 2.5 | APK 构建失败 | 记录实际组合；按 Phase 3 已裁决组合；不静默混用 |
| provider 429/网络/生图失败 | 全流程 | 中断/重试 | dispatcher 冷却重试；attempt 2..N 等同 resume |
| wall 超时 6h 默认值 | 生产长跑 | 被 watchdog 终止 | 启动时设 8h 或 0；监控 TUI/日志 |
| 残留锁 | Step 0.3 | 拒绝启动 | 确认 pid 不存在后清理；pid 存活不得删 |
| API key 缺失 | Step 0.4 | 生图/预检失败 | 从登录终端启动；不打印值 |
| pipeline/模板缺陷 | 任意步骤 | 证据不一致 | 停任务、修、SHA/预检、新任务 |
| 外层 ZIP 组装错误 | Step 3 | 交付不合格 | host 侧独立解压检查；不只看 agent 报告 |
| 控制台看板误判 | Step 3 | 误报完成 | `dispatcher status` + 直接读证据；必要时修展示层 |
| 共享检查器误报 | Step 3 | 无法验收 | 先人工复核；确为 bug 才修，禁止放宽阈值 |
| 成本/时间超预算 | 全流程 | 中止 | 12h 预算；记录实际成本；停止并报告 |
| 范围蔓延到 Phase 5/6 | 全程 | 周期失控 | 严格按 §3.2；Phase 4 只做一次试点 |

---

## 11. 时间与分工

| 阶段 | 有效工作量 | wall 时间 | 主要执行 |
|---|---|---|---|
| Step 0 前置门 | 0.5–1 h | 0.5–1 h | agent + 用户（登录终端/AVD） |
| Step 1 启动 | 10 min | — | 用户（TUI）/ agent（监控） |
| Step 2 生产与六步 | 1–2 h 操作 + 等待 | 3–6 h | pi + agent 监控 |
| Step 3 外层 ZIP/验收 | 1–2 h | 1–2 h | agent + 用户抽查 |
| Step 4 回归 | 0.5–1 h | 0.5–1 h | agent |
| Step 5 报告/收口 | 0.5–1 h | 0.5–1 h | agent |
| **合计** | **4–7 h** | **6–10 h** | 以等待为主 |

**分工：**

- 用户：登录终端启动控制台、确认成本/时间、必要时操作 AVD、抽查商店图与运行画面。
- agent：前置检查、监控六步、读证据、缺陷分级、代码修复与测试、host 侧独立复核、报告。
- pi：任务内游戏实现、素材生成、测试、AVD 操作、ZIP 组装、证据写入。

---

## 12. 附录

### 12.1 试点启动命令（TUI 备选 CLI）

```bash
python3 -m pi_factory.dispatcher run \
  --engine unity --unity-version 2022.3.62f2 \
  --game gomoku --max-attempts 3 --retry-budget 43200 --timeout 28800
```

### 12.2 六步验收快速命令

```bash
TASK=<任务编号>
DAY=<YY-MM-DD>
ROOT=output/$DAY/$TASK
PY=/opt/homebrew/Caskroom/miniconda/base/bin/python3

# 六步摘要
cat $ROOT/evidence/run-summary.json
cat $ROOT/evidence/production-result.json
cat $ROOT/evidence/test-results/unity-editmode.xml

# APK badging
cat $ROOT/evidence/test-results/apk-badging.txt

# bundle 第一层
unzip -l $ROOT/delivery-staging/bundle.zip | awk '{print $4}' | cut -d/ -f1 | sort -u

# 外层 ZIP 成员
unzip -l $ROOT/$TASK-unity.zip

# 两层复验
TMP=$(mktemp -d)
unzip -q $ROOT/$TASK-unity.zip -d $TMP/outer
$PY pipeline/unity_android_pipeline.py verify-bundle \
  --bundle $TMP/outer/bundle.zip \
  --application-id <包名> --app-name "<英文名>" --rebuild \
  --unity "/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/MacOS/Unity" \
  --unity-version 2022.3.62f2 \
  --java-home "/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/OpenJDK" \
  --android-sdk "/Users/openclaw/Library/Android/sdk" \
  --ndk-version 23.1.7779620 \
  --log-dir $TMP/logs

# 商店图检查
$PY -m pi_factory.posters check $ROOT --strict

# 回归
$PY -m pytest tests pipeline/test_cocos_android_pipeline.py pipeline/test_unity_android_pipeline.py -q
```

### 12.3 证据索引模板

| 证据 | 路径 | 是否进 ZIP |
|---|---|---|
| 外层 ZIP | `output/<day>/<task>/<task>-unity.zip` | —（本身） |
| `bundle.zip` | `delivery-staging/bundle.zip` | 是（内层） |
| Export Project | `production/<slug>/build/unity-export/` | 否 |
| 源码工程 | `production/<slug>/` | 否 |
| 验收 APK | `evidence/acceptance.apk` | 否 |
| badging | `evidence/test-results/apk-badging.{txt,json}` | 否 |
| EditMode XML | `evidence/test-results/unity-editmode.xml` | 否 |
| 运行截图/录屏 | `evidence/runtime/` | 否 |
| 构建日志 | `evidence/build-logs/` | 否 |
| 四份报告 | `evidence/reports/` | 否 |
| engine.json | `evidence/engine.json` | 否 |
| store-posters | `evidence/store-posters.json` + `store-posters/` | 否 |
| SHA256SUMS | `evidence/SHA256SUMS` | 否 |

### 12.4 停止/回滚检查

- 停止前先保存：任务目录、`run-summary.json`、`pi-events.jsonl`、`pi-stderr.log`、构建日志。
- 不得删除失败任务目录；不得覆盖同名成功 ZIP。
- 不得把失败任务产物复制到新任务冒充新生产。
- 不得在未重算 SHA/预检的情况下继续使用修改后的 pipeline。

---

## 13. 参考

- [`docs/D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md)
- [`docs/D26-Unity引擎接入Phase3实施方案.md`](D26-Unity引擎接入Phase3实施方案.md)
- [`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md)
- [`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md) §27
- [`docs/整体设计.md`](整体设计.md)
- [`docs/输出与证据布局.md`](输出与证据布局.md)
- [`docs/控制台设计.md`](控制台设计.md)
- [`templates/交付ZIP生产Prompt-v3-unity.md`](../templates/交付ZIP生产Prompt-v3-unity.md)
- [`templates/PLACEHOLDERS.md`](../templates/PLACEHOLDERS.md)
- [`pipeline/README.md`](../pipeline/README.md)
- `unity-android-export-guide.md`
