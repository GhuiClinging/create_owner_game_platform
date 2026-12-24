# D26 · Unity 引擎接入基线

> Unity 流水线 v1.6.1（SHA-256 `bf347e65ec68edffa884ce792376fdb7801ea3b826f35963d630e436fcfd223a`，D50 在 v1.6.0 基础上为 `run_unity()` / `run_gradle()` 接入独立进程组超时清理与显式 `-Xmx4096m` 堆封顶）保留开发期单 ARM64 快编译子命令 `dev-apk`（仅写 `production/.dev/dev-arm64.apk` 并在 `finally` 恢复双 ABI）及 `verify-bundle --rebuild` 的 `GRADLE_USER_HOME` 依赖缓存透传；正式导出、构建和解包重建仍强制双 ABI 与桌面启动 Activity 检查。
>
> 文档版本：v1.22（基线）｜日期：2026-11-18｜状态：**Phase 0–4 已完成（含 1 个真实 Unity 试点）；Phase 5 文档回填完成；证据落盘修复已落地；D30 启动加载条已实现；D31 双 ABI 导出已实施；Phase 6 待实施**
>
> **D41 Phase 0（2026-11-18）**：单机一任务不变；跨机并发按 `decisions/00` §44（Phase 3 机队控制面、Phase 4 自动化批次、Phase 5 LaunchAgent/caffeinate/运行态检查已实施（Phase 5 真实夜间验收未执行）；双机并发 Phase 6（代码已实施；真实验收未完成））；
> 同游戏每日一包已取消。Unity 仍只在当前 Mac mini 运行，本期不做 Unity 并发/故障切换。
> 适用范围：pi 游戏自动生产工作流（仓库根）
> 最高依据：[`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md)；实施时已同步新增 §27
> 原始需求来自外部文件 `unity-android-export-guide.md`。查当前生产要求见仓库内的 [Unity 交付合同](contracts/d43-2/交付合同-unity.md)。
> 变更记录：v1.0 · 2026-10-23 · 首版基线（双引擎、TUI 可选、Unity 交付 Export Project）
> v1.1 · 2026-10-24 · Phase 1 实施：按 Phase 0 实测修正 §5.2 工具链样例；§27 同步 engines/prompt/模板状态
> v1.2 · 2026-10-24 · 文档状态同步：Phase 0/1 完成、§9 阶段状态、§11 风险/开放项与 Phase 0 探针回读字段
> v1.3 · 2026-10-24 · Phase 2 实施：dispatcher `--engine`/`engine.json`/run-summary/status/resume/env、preflight 分引擎、TUI 引擎选择/看板/ZIP 名；Unity `unity_pipeline` 仍待 Phase 3
> v1.4 · 2026-10-24 · 审查加固：显式未知 Unity 版本退出 2；`default_engine` 配置错误不再伪装用法错误；Phase 0 探针拒绝非空导出目录/参数缺值报错/全路径脱敏/缺失 APK 失败
> v1.5 · 2026-10-24 · Phase 3 实施启动（Step 0/1）：冻结卫生化/`validate`/build-tools/图标/test 质量门/JSON 摘要决策；实施依据见 [`docs/D26-Unity引擎接入Phase3实施方案.md`](D26-Unity引擎接入Phase3实施方案.md)
> v1.6 · 2026-10-24 · Phase 3 Step 2：Editor `LinkCatUnityPipeline.cs`/`LinkCatAssetPostprocessor.cs`、`new-project`/`test`/`export` 与空工程冒烟；实测 Unity 2022.3 移除 `Assets/Plugins/Android/res`，改用 `PlayerSettings` + 导出后五档 `app_icon` 规范化并同步模板图标段；权限三条/BILLING remove 合并通过
> v1.7 · 2026-10-26 · Phase 2 审查修复：TUI 显式引擎（含 Cocos）一律追加 `--engine`；`engine.json` 写失败留 `engine.json.failed` 标记且 `resume` 拒绝无证据但有失败标记的任务；run-summary 不再记录完整 `PATH`；删除未使用的 `stages.project_markers`
> v1.8 · 2026-10-26 · Phase 3 Step 3：实现 `sanitize_export`/`package`/`verify-bundle`（安全解压、第一层白名单、IL2CPP 执行位、确定性 zip、单文件/总体积上限）；真实空工程 Export 打包 53.3 MB（解压 182.4 MB、2212 文件，SHA 稳定）并完成独立复验；`build-verify` 与 `--rebuild` 留待 Step 4–5
> v1.9 · 2026-10-26 · Phase 3 Step 4：实现 `build-verify`（临时副本卫生化 + `local.properties`/aapt2 注入 + Unity 自带 Gradle 7.5.1 launcher + `aapt2 dump badging` D11 断言 + 原导出哈希不变 + APK/badging 证据）；新增 build-tools 36.x 选择、NDK 解析、JDK 11 校验；11 个新 fixture（96 passed / 24 subtests）。真实 Gradle 构建被当前沙箱本地端口绑定阻断，`acceptance.apk` 待允许 `sandbox.network.allowLocalBinding` 后复跑
> v1.10 · 2026-10-26 · Phase 3 Step 4 真实构建通过：`BUILD SUCCESSFUL`（1m 6s），`acceptance.apk` 8,095,340 B、SHA-256 `49c928e10e5dfeee181bd6205fcbcf2598c91ff383ded2278df54a9af929446a`；build-tools 36.0.0 + Unity NDK 23.1.7779620 + JDK 11.0.14.1 + Gradle 7.5.1；D11 全项通过。偏差：导出仍声明 build-tools 34.0.0，Step 5 需在 `export` 同步 36.x
> v1.11 · 2026-10-26 · D11 合同修订：minSdk 23→24（Play automatic protection 要求 `minSdkVersion` ≥24）；Cocos pipeline v1.3.0、Unity pipeline v1.1.0。Phase 0/Step 2/Step 4 实测记录中的 23 是修订前历史值，不追溯重做
> v1.12 · 2026-10-26 · Phase 3 Step 5–7 完成：`export` 统一 build-tools 36.x；实现 `verify-bundle --rebuild`；空工程六步冒烟全绿（bundle 53,300,862 B / SHA `1b9249…`；首次 APK 8,096,263 B / SHA `83188e…`；重建 APK 8,099,155 B / SHA `8735f6…`）；`unity_pipeline.sha256` 回填 `d1dace…`，Unity preflight 46/46 全绿；全量回归 876 passed / 35 skipped / 381 subtests。Phase 3 报告见 [`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md)
> v1.13 · 2026-10-26 · Phase 4 完成单个真实试点：任务 `gomokujp4mo3s3kjph`（Unity 2022.3.62f2 / `gomoku` / STRATEGY-LANDSCAPE）；六步、AVD、外层 ZIP、两层重建、源码再导出、控制台 17/17 全通过；外层 ZIP 98,606,070 B / SHA `1a17f43…`；APK 31,414,195 B / SHA `ad66a241…`；bundle 92,159,948 B / SHA `1a7190dc…`；发现并记录 launcher activity 重注入与 Strip Engine Code 两项项目级 Editor 补齐；报告见 [`prep/unity-phase4/phase4-report.md`](../prep/unity-phase4/phase4-report.md)
> v1.14 · 2026-10-27 · Phase 5 文档回填完成：decisions/§27、README、AGENTS、整体设计、输出与证据布局、控制台设计、开发前准备-TODO、pipeline/README、current 与 D26 同步到 Phase 4/5 完成态；新增 [`reports/D26-Unity引擎接入.md`](../reports/D26-Unity引擎接入.md)；Cocos 42/42、Unity 46/46、全量 876 passed / 35 skipped / 381 subtests；Phase 5 本身未改生产代码/模板（Phase 5 后审查修复 0f8a7f1/8df5102/88665d5 修改了 verify-bundle 与 environment，最终 877/35/384、pipeline SHA 30f82a08…，由 88665d5 写入）
> v1.15 · 2026-10-27 · `verify-bundle --rebuild` badging 证据落盘修复：每次重建写独立目录 `<bundle-sha12>-<timestamp>`，三个文件原子写，合同失败只写 `apk-badging-failed.{txt,raw.json}`；不再覆盖 build-verify 的 `test-results/apk-badging.*`。模板/证据布局同步（占位符仍 17/92；当前模板 SHA `a4996466…`，Phase 4 试点模板 SHA `e11f6c2a…` 为历史）；pipeline SHA 更新为 `30ba67e4…`；全量 878 passed / 35 skipped / 384 subtests；已提交 `bfed48a`。Phase 4 交付物未变
> v1.17 · 2026-10-30 · D28 复审修复（pipeline 仍为 v1.2.0，只改失败路径与顺序）：`export` 改为先注入变体再清空导出目录（变体前置条件失败不再毁掉上一轮导出）；生成器执行异常（架构不符/无执行权限）转 `PipelineError` 并写本次日志、执行前先清旧日志；预检 `unity.variant.platform` 改为比对 `unity_variant.platform` 与宿主平台；Unity 模板在六步命令前加强制 `preflight` 行（模板 18/94，Unity 预检仍 64 项）。pipeline SHA 更新为 `3fe5e983…`
> v1.16 · 2026-10-29 · D28 变体接入（独立文档 [docs/D28-Unity变体接入.md](D28-Unity变体接入.md)）：`export` 必填 `--variant-tool`，导出前注入 `Assets/ShellRuntime/`，导出后在 IL2CPP 中证实类已编译；变体不进入 `bundle.zip`。pipeline 升 v1.2.0 / SHA `c54aabc0…`；Unity 模板 18/93（+`{{变体生成器路径}}`）、Unity 预检 64 项；本文 v1.1.0 / 17-92 / 旧 SHA 均为历史记录，不追溯改写
> v1.18 · 2026-10-30 · D30 启动加载条（独立文档 [docs/D30-Unity启动加载进度条.md](D30-Unity启动加载进度条.md)）：新增 `pipeline/unity/runtime/LinkCatLoadingScreen.cs`，由 `new-project`/`export` 注入 `Assets/Scripts/`；`GameBootstrap` 改为先显示 2–3 秒随机假进度，再调用 `GameApp.Start()`；`ExportAndroid` 刷新 bootstrap；`ensure_ugui` 补齐 `com.unity.ugui`；`export` 在 IL2CPP 中检索加载条类。pipeline 升 v1.3.0 / SHA `daca0213…`；Unity 模板仍 18/94、预检仍 64 项；不改 ZIP/`verify-bundle` 合同，不新增场景。加载条不是真实进度，游戏内真实加载/动画仍按原约束
> v1.19 · 2026-11-02 · D28 `csharp-variant` 换版：SHA `ba1e4a62…` → `aa55222c…`；CLI/产物/确定性合同不变，`-h` 不再挂起；真实工程 `teenpattib25shmsryxg6`（PLUMAGE）完成 export/build-verify/AVD 验证（`variant.compiled=4`、`loadingScreen.compiled=4`，加载条 42%→73%→大厅）。pipeline 仍 v1.3.0 / SHA `daca0213…`，Unity 模板仍 18/94、预检仍 64 项；详见 [`reports/D28-Unity变体接入-换版验证.md`](../reports/D28-Unity变体接入-换版验证.md)
> v1.20 · 2026-11-02 · D30b 启动加载控制（独立文档 [docs/D30b-Unity启动加载进度条升级控制系统.md](D30b-Unity启动加载进度条升级控制系统.md)）：`csharp-variant` 升级为三文件生成器（新增固定契约 `PlatformEvents.cs`，SHA `cabeb160…`）；`LinkCatLoadingScreen` 改为最长 8 秒，收到 `StayedInOuter` 提前到 100%；`new-project`/`test`/`export` 注入契约；`prepare_variant` 校验两个 `.cs` 与契约 SHA；`export` 新增 `PlatformEvents` IL2CPP 验证。pipeline 升 v1.4.0 / SHA `4b7b8edd…`；Unity 预检 64→66 项；另修复生成失败恢复契约、asmdef 硬失败、事件双符号校验、日志/元数据等 9 项；详见 D30b 文档
> v1.21 · 2026-11-03 · D31 双 ABI 交付合同（独立文档 [docs/D31-Unity双ABI交付合同.md](D31-Unity双ABI交付合同.md)）：Unity Export Project 的 `arm64-v8a` 与 `armeabi-v7a` 改为必须同时存在；Editor 设置/回读、jniLibs、两个 Gradle `abiFilters`、bundle 必需项、APK badging/`lib/<abi>/*.so` 全部双 ABI 强制；pipeline 升 v1.5.0 / SHA `719dee1b…`；Unity 预检仍 66 项，`unity.pipeline.contract` 增加 `REQUIRED_ABIS` 比对。历史 D26/D28/D30/D30b 证据保持单 ABI，不追溯重做；Phase 6（Unity 6000.3）实施前需确认该 Editor 的 `AndroidArchitecture.ARMv7` 可用

---

## 1. 结论摘要

本次升级把 **Unity** 接入现有生产系统，使其与 **Cocos Creator** 处于同等地位：

- **每任务可选引擎**：TUI 新建任务时选择 Cocos / Unity；CLI 用 `--engine`；默认仍为 Cocos。
- **生产系统主体不变**：dispatcher、identity、registry、design、costs、串行锁、失败自愈、
  成功判定、证据目录、商店图/图标生成流程全部复用。
- **Unity 采用混合交付**：`production/<slug>/` 保留完整 Unity 源码并本地构建验收 APK；
  但 `bundle.zip` **只装 Unity Export Project**，源码和验收 APK 都不进 ZIP。
- **外层 ZIP 结构不变**：仍是 `manifest.json` + `icon.png` + `screenshots/01..05.png` + `bundle.zip`；
  Unity 任务 `platform="unity"`，文件名改为 `<任务编号>-unity.zip`。
- **身份与质量门保持当前系统**：包名由 identity 生成，包名/版本/图标/名称与发行清单一致；
  本地验收 APK 继续执行 D11（compile/target=36、minSdk=24、恰好三条权限、无 BILLING）。
- **第 3 份报告按引擎命名**：Cocos 保持 `03-cocos-android-build-runtime.md`；
  Unity 使用 `03-unity-android-build-runtime.md`；看板按任务 `engine` 解析，旧任务默认 Cocos。
- **Unity 版本先固定 2022.3.62f2**；配置做成版本矩阵，后续可加 6000.3.x LTS，不改架构。
- **融合脚本不在本次范围**：Unity 交付只对外层 ZIP 与 Export Project 合同负责，
  报告明确“不承诺融合兼容”。
- **Cocos 零回归**：现有 Cocos 模板、报告名、ZIP 名、预检项、公共脚本 SHA 在 D26 范围内不变
  （2026-10-26 minSdk 24 修订除外，见 v1.11）；旧任务可按原逻辑 resume。

---

## 2. 背景与问题

### 2.1 当前系统是 Cocos 单引擎

当前系统真正绑定 Cocos 的位置只有 5 处，其余模块本身是引擎无关的：

| 位置 | 当前 Cocos 绑定 |
|---|---|
| 提示词模板 | [`templates/交付ZIP生产Prompt-v3.md`](../templates/交付ZIP生产Prompt-v3.md)：Cocos 3.8.8 建工程、导出命令、Cocos 工程布局、`03-cocos-*` |
| 公共脚本 | [`pipeline/cocos_android_pipeline.py`](../pipeline/cocos_android_pipeline.py)：Cocos 专属 `export`/`build`/`package`/`verify-bundle` |
| 预检 | [`pi_factory/preflight.py`](../pi_factory/preflight.py)：`cocos.cli`、`cocos.engine_native`、Cocos pipeline SHA/contract |
| 控制台 | [`pi_factory/console/app.py`](../pi_factory/console/app.py)、[`stages.py`](../pi_factory/console/stages.py)：标题、报告 3、构建日志、工程标记 |
| 证据/输出 | [`docs/输出与证据布局.md`](输出与证据布局.md)：`bundle.zip` = 完整 Cocos 工程；报告 3 固定 Cocos 名 |

`pi_factory/identity.py`、`registry.py`、`design.py`、`costs.py` 与引擎无关，无需为 Unity 重写。

### 2.2 需求方指南带来的差异

需求方文档 `unity-android-export-guide.md` 的 Unity 交付合同与当前系统有 6 处实质差异：

| # | 指南 | 当前系统 |
|---|---|---|
| 1 | `bundle.zip` 只放 Unity Export Project（`launcher/`、`unityLibrary/`、Gradle 根） | `bundle.zip` = 完整源码工程 + `build/android/` |
| 2 | 工程内包名/版本/图标/名称保持占位，构建方统一写入 | identity 生成包名，要求三处一致；图标/名称写入工程 |
| 3 | targetSdk≥36、minSdk≥22、IL2CPP、ARMv7 + ARM64、无 AAB/split；权限/计费由构建方处理 | 精确 36/24、恰好三条权限、无 BILLING、双 ABI、APK badging 终检 |
| 4 | 不交付 APK/AAB；构建方用 Gradle 生成 | 证据含 `acceptance.apk`、运行截图、badging 摘要 |
| 5 | 外层 ZIP 名要体现引擎，不能是纯 `<任务编号>.zip` | 固定 `<任务编号>.zip` |
| 6 | `manifest.version` 是基线（构建时递增末段）；category/orientation/locales 可省略 | 固定 `version="1.0"`、严格 9 字段、locales 至少 zh/en |

### 2.3 为什么采用混合方案

**完全按指南改**会把系统变成“只导出工程”的薄层：

- 丢掉完整源码可追溯性；
- 丢掉本地真机/模拟器验收证据；
- 丢掉 identity、图标落地、D11 权限/计费质量门；
- 构建方成为第一个真正构建的人，问题暴露更晚。

**混合方案**只改交付载荷，不改生产过程：

- 源码留在 `production/<slug>/`，可重新 Export、可追溯；
- 本地构建验收 APK，继续跑 AVD、截图、D11 终检；
- `bundle.zip` 只装 Export Project，满足指南；
- 源码和 APK 都不进 ZIP，不违反指南。

**身份冲突的解释**：指南说“不要手工改包名/版本/图标/名称”，是担心生产方不知道最终发行身份。
本系统的 identity 在生产前生成唯一包名，外层 `manifest.json`、游戏名、图标都来自同一任务；
写入 Unity 工程后与发行清单一致，构建方覆盖是幂等的。唯一差异是 `manifest.version` 按指南作为基线，
构建方可能递增末段，报告会注明本地验收版本与最终版本的区别。

---

## 3. 已确认决策

| 决策 | 基线取值 | 说明 |
|---|---|---|
| 引擎选择 | 每任务可选；TUI 选择；CLI `--engine cocos\|unity` | 默认 `cocos`；旧任务/旧证据默认 Cocos |
| Unity 版本 | 默认 `2022.3.62f2` | 先只安装/验证该版本；6000.3.x LTS 后续以版本条目加入 |
| `bundle.zip` | 只装 Unity Export Project | 根目录直接是 `launcher/`、`unityLibrary/`、Gradle 文件 |
| 源码工程 | 留在 `production/<slug>/`，不进 ZIP | 用于重新 Export、复盘、证据 |
| 本地验收 APK | `evidence/acceptance.apk`，不进 ZIP | Gradle 在临时副本构建；不调用 Unity Build 出交付 APK |
| 包名/版本/图标/名称 | 保持当前 identity 设计，写入 Unity 源码/导出 | 与 `manifest.json` 一致；构建方覆盖幂等 |
| Android 合同 | 本地 APK 按当前 D11；交付 Export Project 按指南 | 本地 APK 仍做 badging；交付结构按指南 |
| **构建平台** | **仅本机 macOS arm64**（本系统是本地生产系统） | 无 Windows/Linux 需求；不承诺跨平台重建；IL2CPP 可执行为 Mach-O arm64，见 §7.5 |
| 外层 ZIP 名 | Cocos `<任务编号>.zip`；Unity `<任务编号>-unity.zip` | Unity 名体现引擎，保留任务追溯 |
| 第 3 份报告 | Cocos `03-cocos-android-build-runtime.md`；Unity `03-unity-android-build-runtime.md` | 看板按 `engine` 解析；旧任务不变 |
| `manifest.json` | 9 字段；`platform="unity"`；`version="1.0"` 基线；保留 zh/en、category、orientation | 指南允许省略可选字段；保留不冲突，构建方按需读取 |
| 截图 | `1024×500`，5 张 | 指南未规定尺寸；沿用现有海报生成/检查器 |
| Icon | `1024×1024` PNG，无透明外边距 | 仍应用到源工程/导出；构建方覆盖幂等 |
| 融合 | 不做、不承诺 | 后续另立 Unity 融合项目；本次只产外层 ZIP |
| Unity 6000.3 | 本阶段只预留配置 | 不安装、不验证；架构不写死单版本 |

---

## 4. 范围

### 4.1 本次做

- 引擎抽象与配置（`engines`、`unity`、`unity_pipeline`）。
- Unity 提示词模板（独立文件，Cocos 模板不动）。
- dispatcher `--engine`、`evidence/engine.json`、`run-summary` 引擎字段。
- preflight 分引擎检查。
- TUI 新建任务引擎选择、任务表引擎列、看板报告/ZIP 名解析。
- Unity 公共脚本与 Editor 生产骨架（建工程、测试、Export、本地验收、打包、复验）。
- 证据/文档/冻结约束同步。
- Cocos 全量回归。

### 4.2 本次不做

- Unity 融合脚本、APK 融合、加密注入、服务器发布。
- Unity 6000.3.x LTS 的安装与验证（只留版本矩阵）。
- 自动验收、自动上传、自动清理、**单机多任务并发**、Web 界面；跨机并发按 D41 `decisions/00` §44（Phase 3 机队控制面、Phase 4 自动化批次、Phase 5 LaunchAgent/caffeinate/运行态检查已实施（Phase 5 真实夜间验收未执行）；双机并发 Phase 6（代码已实施；真实验收未完成））。
- 重写 identity/registry/design/costs/商店图/图标生成逻辑。
- Windows/Linux 等非本机平台的 Unity 构建支持、跨平台重建承诺（本系统只在本机 macOS arm64 运行）。
- 把 Unity 源码塞进 `bundle.zip`。
- 为 Unity 单独做一套 dispatcher 或控制台。

---

## 5. 总体设计

### 5.1 引擎抽象

新增 `pi_factory/engines.py`，把引擎差异收敛为 `EngineSpec`：

| 字段 | Cocos | Unity |
|---|---|---|
| `template_name` | `交付ZIP生产Prompt-v3.md` | `交付ZIP生产Prompt-v3-unity.md` |
| `report_names[2]` | `03-cocos-android-build-runtime.md` | `03-unity-android-build-runtime.md` |
| `zip_suffix` | `""` | `"-unity"` |
| 环境占位符 | 现有 10 个 | 8 个（见 §6.5） |
| 工程标记 | `package.json`/`settings`/`assets`/`native` | `ProjectSettings`/`Packages`/`Assets` |
| 公共脚本 | `pipeline`（Cocos，保持不变） | `unity_pipeline` |

`engines.py` 只依赖 `config.py`，零第三方依赖。dispatcher、prompt、preflight、console 都从它取引擎元数据，
避免 `if engine == ...` 散落各处。

### 5.2 配置

[`config/environment.json`](../config/environment.json) 新增（Cocos 段不动）：

```json
{
  "engines": {
    "default": "cocos",
    "available": ["cocos", "unity"]
  },
  "unity": {
    "default_version": "2022.3.62f2",
    "license_file": "/Users/openclaw/Library/Unity/licenses/UnityEntitlementLicense.xml",
    "versions": {
      "2022.3.62f2": {
        "cli": "/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/MacOS/Unity",
        "android_player": "/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer",
        "jdk_home": "/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/OpenJDK",
        "android_sdk": "/Users/openclaw/Library/Android/sdk",
        "ndk_version": "23.1.7779620",
        "ndk_home": "/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/NDK",
        "gradle": {
          "mode": "launcher",
          "version": "7.5.1",
          "lib_dir": "/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/Tools/gradle/lib",
          "launcher_jar": "/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/Tools/gradle/lib/gradle-launcher-7.5.1.jar"
        }
      }
    }
  },
  "unity_pipeline": {
    "path": "/Users/openclaw/workspace/pi/pipeline/unity_android_pipeline.py",
    "version": "1.5.0",
    "required_abis": ["arm64-v8a", "armeabi-v7a"],
    "sha256": "719dee1b8aa728e8b6a336254aaec45e9ab587f4a3fa9fa53bd5167313e9d888"
  }
}
```

约束：

- `cocos`、`pipeline` 两段**不改**；Cocos 公共脚本 SHA/版本保持。
- Unity 路径以 Phase 0 实测为准（2026-10-24 Phase 1 已据此修正本样例）：Hub 3.22 把模块放在编辑器根
  `PlaybackEngines/AndroidPlayer`，`jdk_home` 为 `…/OpenJDK`（无 `Contents/Home`），NDK 为
  `…/AndroidPlayer/NDK`（`23.1.7779620`），`Tools/gradle` 只有 `lib/`（7.5.1），**没有 `bin/gradle`**；
  Android SDK 用外部 `/Users/openclaw/Library/Android/sdk`（platform 36 / build-tools 36）。
- `license_file` 只做存在性检查，**绝不读取/打印内容**。
- `unity_pipeline.sha256` 当前为 `719dee1b8aa728e8b6a336254aaec45e9ab587f4a3fa9fa53bd5167313e9d888`
  （D31 v1.5.0；Phase 4 试点证据由 `d1dace…` 产出；Phase 5 后审查修复为 `30f82a08…`，
  2026-10-27 证据落盘修复后为 `30ba67e4…`，D31 当前值如上）；
  Phase 3 Step 0–7 已完成：脚本骨架、Editor C#、`new-project`/`test`/`export`/`package`/`verify-bundle`/
  `build-verify`、`verify-bundle --rebuild`、空工程六步冒烟、SHA 回填与全量回归。preflight 在 null/缺失时
  仍必须明确报“待实现/合同未就绪”，不得伪造。
- 后续加 6000.3 时只加 `unity.versions` 条目，并补该版本的 JDK/NDK/Gradle 路径。

### 5.3 数据流

Cocos 分支保持不变。Unity 分支：

```text
TUI/CLI 选择 unity
  → dispatcher 按原逻辑选游戏/设计/包名/参考图（registry/design/identity 不变）
  → 渲染 Unity 模板，写 evidence/engine.json
  → 拉起 pi（cwd=任务目录）
      → pipeline new-project：Unity 批量模式建空工程 + 注入生产骨架
      → pi 写 C#/美术/音频/字体/测试
      → pipeline test：Unity EditMode 逻辑测试
      → pipeline export：Unity Export Project → production/<slug>/build/unity-export/
      → pipeline build-verify：临时副本 Gradle 构建 acceptance APK（不进 ZIP）
      → AVD/真机安装验收、截图/录屏
      → pipeline package：只把 export 根打成 delivery-staging/bundle.zip
      → pipeline verify-bundle：解压复验 + 可选 Gradle 重建
      → 组装 manifest/icon/screenshots/bundle → <任务编号>-unity.zip
  → dispatcher 照常读 production-result、写 run-summary（增加 engine 字段）
```

### 5.4 关键不变量

1. 单机一任务；锁/重试/watchdog/成功判定不变；跨机并发按 D41 `decisions/00` §44（Phase 3 机队控制面、Phase 4 自动化批次、Phase 5 LaunchAgent/caffeinate/运行态检查已实施（Phase 5 真实夜间验收未执行）；双机并发 Phase 6（代码已实施；真实验收未完成））。
2. 引擎每任务可选；默认 Cocos；旧任务无 `engine.json` 按 Cocos。
3. Cocos 模板、报告名、ZIP 名、预检项、公共脚本 SHA 不变。
4. Unity `bundle.zip` 只装 Export Project；源码/验收 APK 不进 ZIP。
5. Unity 本地验收 APK 仍守 D11；交付 Export Project 的最终权限/签名/版本由构建方负责。
6. 证据绝不进任何 ZIP；`manifest.json` 的 `targetPackageName` 与 Unity 工程 `applicationId` 一致。
7. 控制台仍是薄操作层：只 spawn dispatcher CLI、只读证据、只写 `state/console/`。
8. 不做融合兼容承诺。
9. **只支持本机 macOS arm64 生产**；交付 Export Project 的“可重建”仅在本机工具链（Unity 2022.3.62f2 / JDK 11 / NDK 23.1.7779620 / Gradle 7.5.1）下承诺，不做跨平台保证。
10. **D31 双 ABI**：Unity Export Project、bundle、APK 必须同时含 `arm64-v8a` 与 `armeabi-v7a`；任一缺失即失败。Cocos 不受影响（其 ABI 由构建方按二层 APK 注入）。

---

## 6. 接口与数据变更

### 6.1 CLI

```bash
# 生产（CLI 省略 --engine 时取默认；控制台显式选择时总是传 --engine）
python3 -m pi_factory.dispatcher run --engine unity
python3 -m pi_factory.dispatcher run --engine unity --unity-version 2022.3.62f2
python3 -m pi_factory.dispatcher run --engine unity --dry-run

# 预检
python3 -m pi_factory.dispatcher preflight --engine unity
python3 -m pi_factory.dispatcher preflight --engine cocos

# 提示词
python3 -m pi_factory.prompt show --engine unity
python3 -m pi_factory.prompt render --engine unity ...

# Unity 公共脚本
python3 pipeline/unity_android_pipeline.py --version
python3 pipeline/unity_android_pipeline.py new-project ...
python3 pipeline/unity_android_pipeline.py test ...
python3 pipeline/unity_android_pipeline.py export ...
python3 pipeline/unity_android_pipeline.py validate ...     # 诊断用；模板六步不增加此步
python3 pipeline/unity_android_pipeline.py build-verify ...
python3 pipeline/unity_android_pipeline.py package ...
python3 pipeline/unity_android_pipeline.py verify-bundle ...
```

- `resume` **不加** `--engine`：dispatcher 读取任务自己的 `engine.json`；旧任务默认 Cocos；
  若存在 `engine.json.failed`（写入失败标记）则 `resume` 明确失败，不按 Cocos 猜测。
- 控制台 spawn 的显式引擎（含 Cocos）一律追加 `--engine`；CLI 省略 `--engine` 时仍按 `engines.default` 解析。
- `--unity-version` 只对 Unity 有意义；Cocos 显式传入应报用法错误，不静默忽略。
- 显式 `--unity-version` 传入未知版本按用法错误（退出 2）；`environment.unity.default_version` 或 `resume` 证据版本失效仍按失败（退出 1）。
- `--engine` 缺省且 `engines.default` 配置非法时，preflight/dispatcher 不报 `--unity-version` 用法错误，交由 `run_preflight` 报 `ENGINE_CONFIG_INVALID`（退出 1）。

### 6.2 `evidence/engine.json`（新增系统证据）

所有新任务在渲染提示词前写入（原子写；已存在且内容不同 → 报错，不覆盖）：

```json
{
  "schemaVersion": 1,
  "engine": "unity",
  "engineVersion": "2022.3.62f2",
  "template": "templates/交付ZIP生产Prompt-v3-unity.md",
  "templateSha256": "<sha256>",
  "pipeline": {
    "path": "/Users/openclaw/workspace/pi/pipeline/unity_android_pipeline.py",
    "version": "1.0.0",
    "sha256": "<sha256>"
  },
  "createdAt": "2026-10-23T...Z"
}
```

- Cocos 任务同样写入：`engine="cocos"`、`engineVersion="3.8.8"`、`pipeline` 为 Cocos 公共脚本。
- 该文件只进 `evidence/`，绝不进任何 ZIP。
- 写入失败（I/O 错误）时尽力写 `evidence/engine.json.failed`（含引擎/版本/原因），`resume` 见到该标记
  即报 `RESUME_STATE_INVALID`，避免 Unity 任务被误按 Cocos 续跑；标记自身写失败不掩盖原始错误。
- 旧任务没有该文件且无失败标记，`resume`/看板/status 一律按 Cocos。

### 6.3 `run-summary.json` / `status`

- `runs[]` 每条增加顶层字段：`engine`、`engine_version`（附加字段；旧记录没有仍合法）。
- `runs[].command.env` 只记录 `JAVA_HOME`/`ANDROID_HOME`，**不记录**完整 `PATH`（避免宿主 PATH 进入证据）。
- `game_selection` 结构不变；不把引擎塞进选择块。
- `dispatcher status` 每条任务增加 `engine`、`zip_name`（读 `engine.json`，缺省 Cocos；若有
  `engine.json.failed` 则按标记中的引擎并附 `engine_error`）。
- 锁 holder 增加可选 `engine` 字段，仅供 TUI 显示。

### 6.4 子进程环境

- Cocos：`JAVA_HOME`/`ANDROID_HOME`/`PATH` 保持现状。
- Unity：`JAVA_HOME` 指向 Unity 自带 JDK，`ANDROID_HOME` 指向 Unity/Android SDK，`PATH` 前置 Unity JDK；
  `run-summary.command.env` 只记录 `JAVA_HOME`/`ANDROID_HOME` 实际值，不记录完整 `PATH`。
- 公共脚本自身再显式设置环境；不依赖父进程碰巧正确。

### 6.5 提示词与占位符

**Cocos**：继续使用 [`templates/交付ZIP生产Prompt-v3.md`](../templates/交付ZIP生产Prompt-v3.md)，
19 个占位符 / 73 处，模板字节锁（2026-10-26 minSdk 24 修订后更新）。

**Unity**：新增 `templates/交付ZIP生产Prompt-v3-unity.md`，17 个占位符 / 92 处：

- 任务级 9 个不变：`任务编号`、`Android包名`、`类别`、`屏幕方向`、`游戏玩法类型`、
  `大厅参考图路径`、`最终输出目录`、`设计方向`、`历史产出摘要`。
- 环境级 8 个：

| 占位符 | 来源 |
|---|---|
| `公共脚本路径` | `unity_pipeline.path` |
| `Unity命令行入口` | `unity.versions.<v>.cli` |
| `Unity版本` | 选中版本 |
| `UnityJDK路径` | `unity.versions.<v>.jdk_home` |
| `UnityNDK版本` | `unity.versions.<v>.ndk_version` |
| `AndroidSDK路径` | `unity.versions.<v>.android_sdk` |
| `AVD` | `android.avd` |
| `字体目录` | `assets.font_library` |

- 不引入 `融合输入约定路径`、`CocosCreator命令行入口`、`Cocos引擎native路径`、`AGP版本`、`JDK17路径`。
- 路径型占位符仍校验绝对路径；模板出现未知/缺失占位符即失败。
- [`templates/PLACEHOLDERS.md`](../templates/PLACEHOLDERS.md) 增加 Unity 章节与次数，Cocos 19/73 保持。

**为什么不共用一份模板**：Cocos 模板已被现有测试/真实任务锁定；Unity 的环境块、导出命令、交付结构、
验收项差异很大。独立模板可保证 Cocos 字节级不变，代价是两边共享段落需要人工同步；共享段落
（玩法/设计/商店图/身份）以 Cocos v3 为母本复制，改一处时两边对照。

### 6.6 预检

- `run_preflight(..., engine="cocos", unity_version=None)`；CLI `preflight --engine` / `--unity-version`。
- 公共检查保持：pi/凭据/扩展/OpenRouter/registry/参考图/设计池/字体锁/输出与 state 可写/磁盘/AVD。
- Cocos 分支：现有 `cocos.*`、`pipeline.*`、`android.sdk/jdk17_home/ndk/aapt2` 检查**名称与行为不变**（42 项）。
- Unity 分支新增：
  - `unity.cli` 文件；`unity.version`（执行 `-version`，匹配选中版本）；
  - `unity.android_player`、`unity.jdk_home`、`unity.android_sdk`（platform 36）、`unity.ndk`、`unity.gradle`；
  - `unity.license_file` 存在性（不读内容）；
  - `unity.pipeline.path/sha256/version/contract`（导入常量，比对 `PIPELINE_VERSION`、
    `COMPILE_SDK_VERSION=36`、`TARGET_SDK_VERSION=36`、`MIN_SDK_VERSION=24`、三条权限）；
  - `android.aapt2`、`android.avd`；
  - 不检查 Cocos CLI/engine native/AGP；不检查 `android.jdk17_home`/`android.ndk`（用 Unity 自带）。
- 输出 JSON 增加 `engine`；失败项给出可操作提示（安装 Android Build Support、激活许可、选版本）。

### 6.7 控制台 TUI

- `NewRunDialog` 增加引擎 `Select`：`Cocos Creator` / `Unity 2022.3.62f2`，默认取环境配置；
  结果增加 `engine`。
- `PreflightGateScreen` 接受 engine，调用 `preflight --engine`。
- `supervisor.spawn_run(..., engine=None)`：未指定时不追加 `--engine`；显式引擎（含 Cocos）一律追加
  `--engine`，Unity 另加可选 `--unity-version`。`spawn_resume` 不加，由 dispatcher 读任务证据。
- 顶部状态栏显示 `Cocos 3.8.8 / Unity 2022.3.62f2`（或当前任务引擎）。
- 任务表增加“引擎”列（读 `engine.json`；旧任务显示 Cocos）；当前任务标签显示 `[unity] <task>`。
- `stages.py`：
  - 报告 3 按引擎解析；Cocos 保持 `03-cocos-*`，Unity 用 `03-unity-*`；
  - 外层 ZIP 名按 `zip_suffix`：Cocos `<task_id>.zip`，Unity `<task_id>-unity.zip`；
  - 工程标记增加 `ProjectSettings`/`Packages`/`Assets`；
  - 构建起始日志增加 `unity-export.log`、`unity-test.log`、`gradle-verify.log`；
  - 美术扫描深度适配 `Assets/Resources/Art`；
  - 证据清单总数仍 17；旧 Cocos 任务不变。
- `probe.py` 如需，任务摘要增加 engine 字段。

### 6.8 Unity 公共脚本

新增 `pipeline/unity_android_pipeline.py`（v1.1.0）：

> 实施状态（2026-10-26，Phase 3 完成）：`--version` / `validate` / `new-project` / `test` / `export` /
> `package` / `verify-bundle` / `build-verify` 已全部实现；`package`/`verify-bundle` 已通过真实空工程
> Export 独立复验，`build-verify` 真实构建 **BUILD SUCCESSFUL**，`acceptance.apk` 8,096,263 B、
> SHA-256 `83188e…`、D11 全项通过。`verify-bundle --rebuild` 已从全新解压目录重建 APK
> （8,099,155 B、SHA-256 `8735f6…`、D11 全项）；六步冒烟全绿。下表是命令职责。

| 命令 | 职责 |
|---|---|
| `new-project` | Unity 批量模式 `-createProject` 建空工程；注入标准 Editor 脚本；执行 `PrepareProject` 设置 2D/方向/targetSdk 36/minSdk 24/IL2CPP/ARMv7+ARM64/no AAB/no split，创建构建场景与稳定启动入口 |
| `test` | `Unity -batchmode -runTests -testPlatform EditMode -testResults ...`，失败退出非 0 |
| `export` | 校验 `ProjectSettings/ProjectVersion.txt`；注入/刷新标准 Editor 脚本；执行 `LinkCat.UnityPipeline.ExportAndroid` 导出 `build/unity-export/`；规范化并校验 |
| `validate` | 校验 Export Project 完整性、版本、SDK、IL2CPP、ABI、身份、权限/BILLING、路径/缓存/体积 |
| `build-verify` | 复制 Export Project 到临时目录；用 Unity 自带 Gradle launcher 构建 Release APK；`aapt2 badging` 做 D11 终检；输出 `evidence/acceptance.apk`；**不改交付 Export Project** |
| `package` | 只把 Export Project 根打成 `bundle.zip`；过滤构建缓存/源码/APK/绝对路径；保留 IL2CPP 工具 |
| `verify-bundle` | 解压到全新目录，重复 `validate`；`--rebuild` 注入本机工具链后用 Gradle 重建 APK 并做 D11 终检（不依赖原导出目录） |

关键约定：

- 常量：`PIPELINE_VERSION="1.1.0"`、`COMPILE_SDK_VERSION="36"`、`TARGET_SDK_VERSION="36"`、
  `MIN_SDK_VERSION=24`、`ALLOWED_PERMISSIONS` 三条；供 preflight 导入比对。
- `new-project`/`export` 必须用完整 Unity CLI 路径，版本不匹配直接失败，不静默升级。
- `export` 不调用 Unity Build 出 APK；`build-verify` 用 Gradle，APK 只进 evidence。
- `package` 过滤规则：
  - 排除 `launcher/build/`、`unityLibrary/build/`、`.gradle/`、`.idea/`、`unityLibrary/symbols/`、
    `*_BurstDebugInformation_DoNotShip/`、`local.properties`、`.DS_Store`、`__MACOSX/`、APK/AAB/OBB、keystore；
  - **保留** `unityLibrary/src/main/Il2CppOutputProject/IL2CPP/build/deploy/`（含 `il2cpp` 可执行与
    `bee_backend/mac-arm64/`，约 85MB）与 `Il2CppOutputProject/Source/il2cppOutput/`（预生成 C++，约 53MB）；
    按精确前缀过滤，**不能排除所有 `build`/`Source`**；
  - 根目录第一层必须是 `launcher/`、`unityLibrary/`、`settings.gradle` 等，不能套 `production/<slug>/`。
- `validate`：
  - `launcher/`、`unityLibrary/`、`settings.gradle`、`build.gradle`、`gradle.properties`；
  - `jniLibs/*/libunity.so`、`libmain.so`（**导出工程没有 `libil2cpp.so`**，它由 Gradle 构建时生成，
    见 Phase 0 结论）；
  - `Il2CppOutputProject/IL2CPP/build/deploy/il2cpp` 与 `Il2CppOutputProject/Source/il2cppOutput/` 存在；
    `libil2cpp.so` 改在本地验收 APK（zip 列表）里校验；
  - `targetSdkVersion/compileSdkVersion >= 36`（实际写 36）、`minSdkVersion=24`；
  - 无 AAB/OBB/split；
  - `applicationId/versionCode/versionName` 与 identity 一致；
  - 无 BILLING、无额外权限（以本地 APK 终检为准）；
  - 扫描所有文本文件，拒绝制作机绝对路径、签名、密钥、日志、缓存。
- `build-verify` 的 Gradle 来源：导出目录**没有 `gradlew`**（只有 wrapper properties），
  用 Unity 自带 Gradle 的 launcher 方式：`java -classpath <AndroidPlayer>/Tools/gradle/lib/*`
  `org.gradle.launcher.GradleMain` + Unity JDK 11；找不到则明确失败，不跳过 D11。
- IL2CPP 工具链是**宿主平台二进制**（本机为 Mach-O arm64），`build-verify` 只在本机 macOS arm64 承诺可用，
  不做 Windows/Linux 回退。
- 所有命令输出机器可读摘要；长日志写 `evidence/build-logs/`。

**Phase 3 实施裁决（v1.5，2026-10-24）：**

- **`validate` 暴露为诊断命令**：模板六步不增加它；`--mode raw` 允许已知三类制作机路径并记录，
  `--mode delivery` 要求它们已剥离；`package`/`verify-bundle` 内部复用同一校验器。
- **卫生化**：`package` 删除 `local.properties`、`gradle.properties` 的
  `android.aapt2FromMavenOverride` 行、两个模块 `build.gradle` 的 `ndkPath` 行；不修改导出的
  `unityLibrary/AndroidManifest.xml`。`build-verify`/`verify-bundle --rebuild` 在临时副本注入本机
  `local.properties`（`sdk.dir`/`ndk.dir`）与 aapt2 覆盖后再构建；交付方需自行提供 `local.properties`
  （`unityLibrary/build.gradle` 的 `getSdkDir()` 依赖它）。
- **build-tools**：`export` 从 `--android-sdk` 选择已安装的 build-tools，优先 `36.0.0`/任意 `36.x`，
  统一改写两个模块的 `buildToolsVersion`；`build-verify` 使用同一版本与同一 aapt2。若 `36.x` 与
  AGP 7.4.2 实测不兼容，回退 `34.0.0` + Unity 自带 SDK，并在报告记录实际组合；不静默混用。
- **图标（Step 2b 实测裁决）**：Unity 2022.3 **已移除** `Assets/Plugins/Android/res` 资源机制，
  写该目录会让 `BuildPlayer` 直接失败。实际机制为：`export` 把正式 `icon.png`（默认在任务根；
  可用可选 `--icon` 覆盖）复制到 `Assets/Editor/LinkCat/PipelineIcon.png`，Editor `ExportAndroid`
  用 `PlayerSettings.SetIconsForTargetGroup(BuildTargetGroup.Android, ...)` 写入源码工程；
  Unity 导出后，pipeline 在 `launcher/src/main/res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/app_icon.png`
  （48/72/96/144/192）幂等写入同源五档，并移除 `mipmap-anydpi-v26/app_icon*.xml`，强制 Android
  使用本次 PNG。`pi_factory/icons.py` 口径不变。
- **`test` 质量门**：结果 XML 必须存在、`total > 0`、`failed == 0`、无 `result="Failed"` 用例；
  公共脚本不注入假测试。空工程冒烟由测试夹具临时写最小 `GameApp` 与测试。
- **JSON 与日志**：每条命令 stdout 输出一行 JSON 摘要，错误 stderr 输出 JSON 并退出 1；详细日志写
  `--log-dir`，固定名 `unity-create.log`、`unity-prepare.log`、`unity-test.log`、`unity-export.log`、
  `gradle-verify.log`、`verify-bundle.log`。`verify-bundle --rebuild` 另在
  `--log-dir/verify-bundle-badging/<bundle-sha12>-<run-timestamp>/` 写
  `apk-badging.{txt,json,raw.json}`；合同失败只写 `apk-badging-failed.{txt,raw.json}`，不写
  `apk-badging.json`，避免与通过记录混淆。
- **幂等/清理**：`new-project` 拒绝非空目录；`export` 只清理 `build/unity-export`；`package` 默认拒绝
  覆盖（`--force` 才替换）；`build-verify`/`package` 不修改原导出。
- **`GameBootstrap` 瞬态**：`new-project` 写入调用 `GameApp.Start()` 的稳定引导脚本；此时尚未写
  `GameApp` 可能短暂编译报错，属预期；公共脚本不写假 `GameApp`。

### 6.9 Unity Editor 生产骨架

新增 `pipeline/unity/editor/LinkCatUnityPipeline.cs`，由 pipeline 在 `new-project`/`export` 前注入并刷新
（项目不得修改；证据记录 SHA）：

- `PrepareProject`：
  - 2D 模式、方向、targetSdk 36、minSdk 24、IL2CPP、ARMv7 + ARM64（缺一不可）、关闭 AAB/split；
  - 创建 `Assets/Scenes/Main.unity`（空场景即可，启动用 `[RuntimeInitializeOnLoadMethod]`）并加入 Build Settings；
  - 创建 `Assets/Scripts`、`Assets/Resources/Art|Audio|Fonts`、`Assets/Tests/EditMode`；
  - 写入稳定 `GameBootstrap.cs`（D30b 起先显示最长 8 秒公共启动加载条，收到 `StayedInOuter` 提前结束，再调用 `GameApp.Start()`）；
  - 添加 `com.unity.test-framework`、`com.unity.ugui` 等必要包；不添加 IAP/Ads/Analytics/UGS。
- `ExportAndroid`：
  - 从命令行参数读取 applicationId/appName/versionName/versionCode/orientation；
  - 设置 PlayerSettings，`BuildPipeline.BuildPlayer` 且 `exportAsGoogleAndroidProject=true`，
    输出 `build/unity-export`；
  - D30 起在 `EnsureScene()` 后调用 `WriteBootstrap()`，使旧工程 re-export 也刷新启动入口；
  - `ApplyPipelineIcon`：从 `Assets/Editor/LinkCat/PipelineIcon.png` 读取图标，调用
    `PlayerSettings.SetIconsForTargetGroup(BuildTargetGroup.Android, ...)` 应用到源码工程；
  - 写结果 JSON（buildResult/targetSdk/minSdk/backend/architectures/identity）；
  - 不生成 APK/AAB。

新增 `pipeline/unity/editor/LinkCatAssetPostprocessor.cs`：把 `Assets/Resources/Art/**` 的纹理设为
Sprite（2D/UI、无 mipmap、无压缩）。

D30 起另有 `pipeline/unity/runtime/LinkCatLoadingScreen.cs`：纯运行时 uGUI 启动加载条，
由 `inject_runtime_scripts` 注入 `Assets/Scripts/`，随 `Assembly-CSharp` 编译；`export` 在 IL2CPP
产物中检索类名，找不到即失败。详见 [`docs/D30-Unity启动加载进度条.md`](D30-Unity启动加载进度条.md)。

生产骨架约定（写进 Unity 模板）：

- 运行时 uGUI 构建界面；美术/音频/字体从 `Resources` 加载；不手写 scene/prefab YAML。
- 纯逻辑模块不依赖 UnityEngine；EditMode 测试覆盖固定 seed。
- 存档用 `Application.persistentDataPath` 的 JSON。
- 字体用工程内 TTF，三角色分别引用；许可文件随工程。
- 不引入 IAP/Ads/Analytics/UGS 包。

---

## 7. 交付合同

### 7.1 外层 ZIP

```text
<任务编号>-unity.zip
├── manifest.json          # 9 字段；platform="unity"；version="1.0" 基线
├── icon.png               # 1024×1024 PNG，无透明外边距
├── screenshots/01..05.png # 1024×500
└── bundle.zip             # Unity Export Project 根内容
```

- Cocos 仍为 `<任务编号>.zip`，结构不变。
- 外层 ZIP 平铺，不额外套 `store-assets/` 或任务目录。
- 证据、验收 APK、源码工程都不进外层 ZIP。

### 7.2 `bundle.zip`

根目录直接是 Export Project：

```text
launcher/
unityLibrary/              # 含 src/main/jniLibs/arm64-v8a 与 armeabi-v7a，各自 libunity.so、libmain.so
                           # 含 src/main/Il2CppOutputProject/IL2CPP/build/deploy/（mac-arm64 il2cpp 工具链）
                           # 含 src/main/Il2CppOutputProject/Source/il2cppOutput/（预生成 C++）
settings.gradle
build.gradle
gradle.properties
gradle/                    # wrapper 配置（如有）
```

不含：

- `Assets/`、`ProjectSettings/`、`Packages/`（源码工程）；
- `launcher/build/`、`unityLibrary/build/`、`.gradle/`、`.idea/`、`symbols/`；
- `local.properties`、APK/AAB/OBB、keystore、日志、绝对路径；
- `__MACOSX/`、`.DS_Store`。

交付包同时剥离 `gradle.properties` 的 `android.aapt2FromMavenOverride` 行与两个模块
`build.gradle` 的 `ndkPath` 行；构建方需自行提供 `local.properties`（`sdk.dir`/`ndk.dir`），
本系统的 `build-verify`/`verify-bundle --rebuild` 会在临时副本注入后再构建。

必须保留：

- `unityLibrary/src/main/Il2CppOutputProject/IL2CPP/build/deploy/`（`il2cpp` 可执行 + `bee_backend/mac-arm64/`）；
- `unityLibrary/src/main/Il2CppOutputProject/Source/il2cppOutput/`（预生成 C++，构建方 Gradle 重建所需）；
- `unityLibrary/src/main/jniLibs/*/libunity.so`、`libmain.so`（`libil2cpp.so` 由 Gradle 构建生成，不在导出内）；
- `launcher/`、`unityLibrary/`、`settings.gradle`、`build.gradle`、`gradle.properties`。

### 7.3 `manifest.json`

严格 9 字段：

| 字段 | Unity 取值 |
|---|---|
| `schemaVersion` | `1` |
| `code` | 当前 slug（小写字母/数字/连字符；满足指南正则） |
| `defaultName` | 最终英文名；建议 ≤12 字符 |
| `category` | `{{类别}}` |
| `orientation` | `{{屏幕方向}}` |
| `platform` | `"unity"` |
| `targetPackageName` | identity 生成的包名 |
| `version` | `"1.0"`（基线；构建方可能递增末段） |
| `locales` | 至少 `zh`、`en`，各含 `name`/`description` |

指南说 `category`/`orientation`/`locales` 可省略；本系统保留它们以维持 9 字段合同，
构建方按需读取，不冲突。

### 7.4 身份与版本

- identity 仍生成唯一包名并做 Google 注册校验；包名写入 Unity 源码/导出与 `manifest.targetPackageName`。
- 本地验收 APK：`versionCode=1`、`versionName="1.0"`、minSdk=24、compile/target=36。
- 外层 `manifest.version="1.0"` 是基线；构建方可能生成 `1.0.1`。报告 3 必须注明
  “本地验收 APK 版本 1.0，最终版本以构建方为准”。
- 图标/名称写入源工程与导出；构建方覆盖幂等。

### 7.5 Android 合同

**本地验收 APK（必须全过）**：

- compileSdk=36、targetSdk=36、minSdk=24；
- 权限恰好 `INTERNET`、`ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE`；
- 无 `com.android.vending.BILLING`、无 `com.android.billingclient`；
- IL2CPP、ARMv7 + ARM64（两个 ABI 缺一不可，badging `native-code` 必须同时含 `arm64-v8a` 与 `armeabi-v7a`）；
- 无 AAB/OBB/split；
- `aapt2 dump badging` 摘要进 `evidence/test-results/`。

**交付 Export Project（按指南）**：

- `targetSdk >= 36`、`minSdk >= 22`、IL2CPP、ARMv7 + ARM64、无 AAB/split；
- 最终权限集合、签名、版本由构建方装配时处理；
- 本系统不承诺交付工程内权限/计费状态等于最终 APK。

**重建环境（已确认，2026-10-23）**：

- 交付 Export Project 的可重建性**只在本机 macOS arm64** + 本机工具链
  （Unity 2022.3.62f2 / JDK 11.0.14.1 / Android SDK platform 36 / build-tools 36.x /
  NDK 23.1.7779620 / Gradle 7.5.1）下承诺；
- `bundle.zip` 内的 `IL2CPP/build/deploy/il2cpp` 与 `bee_backend/mac-arm64/` 是宿主平台二进制，
  Windows/Linux 无法直接执行——**本系统没有跨平台构建需求，不做该保证**；
- 其他平台如需构建，由接收方自行用 Unity 重新导出；本系统不提供 Unity 源码（源码留在 `production/`）。

### 7.6 证据

- 四份报告不变；Unity 报告 3 为 `evidence/reports/03-unity-android-build-runtime.md`。
- `environment.md`：Unity 版本/JDK/SDK/NDK/Gradle/AVD。
- `production-evidence-manifest.json`：Unity pipeline 版本与 SHA-256。
- `evidence/engine.json`：引擎选择。
- `evidence/acceptance.apk`：本地验收 APK（不进 ZIP）。
- `evidence/runtime/`：AVD/真机截图/录屏。
- `evidence/build-logs/`：Unity export、Gradle、verify 日志。
- `SHA256SUMS`：覆盖外层 ZIP、`bundle.zip`、交付文件；证据不进 ZIP。
- `icons.py` 判定逻辑原则上不改；pipeline 负责把 `icon.png` 复制为
  `Assets/Editor/LinkCat/PipelineIcon.png`、通过 `PlayerSettings` 应用到源码工程，并在导出后向
  `launcher/src/main/res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/app_icon.png` 写入同源五档，
  保证 Export Project/APK 同名资源。Phase 0/Step 2b 实测 Unity 2022.3.62f2 的图标资源名为
  `app_icon.png`（不是 `ic_launcher.png`）；`ic_launcher_foreground/background` 仅作 adaptive 配套保留，
  `Assets/Plugins/Android/res` 已不可用。
- `posters.py` 不改：截图仍 1024×500，五图整张生图规则不变。

---

## 8. 改动文件清单

### 8.1 新增

| 文件 | 用途 |
|---|---|
| `pi_factory/engines.py` | 引擎元数据/版本解析/占位符 spec/ZIP 名 |
| `templates/交付ZIP生产Prompt-v3-unity.md` | Unity 生产提示词 |
| `pipeline/unity_android_pipeline.py` | Unity 公共脚本 v1.1.0 |
| `pipeline/unity/editor/LinkCatUnityPipeline.cs` | 建工程/导出 Editor 方法 |
| `pipeline/unity/editor/LinkCatAssetPostprocessor.cs` | Sprite 导入规则 |
| `pipeline/test_unity_android_pipeline.py` | 合成 fixture 单测 |
| `tests/test_engines.py` | 引擎抽象单测 |
| [`docs/D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md) | Unity 接入基线（双引擎/工具链/交付/边界） |
| [`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md) | Phase 3 实施报告与证据索引（已写） |
| [`docs/D26-Unity引擎接入Phase4实施方案.md`](D26-Unity引擎接入Phase4实施方案.md) | Phase 4 试点执行计划（已执行） |
| `prep/unity-phase4/phase4-report.md` | Phase 4 实施报告与证据索引（已写） |
| [`reports/D26-Unity引擎接入.md`](../reports/D26-Unity引擎接入.md) | Phase 5 实施完成报告与证据（已写） |

### 8.2 修改

| 文件 | 变更 |
|---|---|
| [`config/environment.json`](../config/environment.json) | 加 `engines`、`unity`、`unity_pipeline`；Cocos 段不动 |
| [`pi_factory/prompt.py`](../pi_factory/prompt.py) | 引擎化模板/占位符；保留 Cocos 默认行为 |
| [`pi_factory/dispatcher.py`](../pi_factory/dispatcher.py) | `--engine`、`engine.json`、run-summary/status、子进程环境 |
| [`pi_factory/preflight.py`](../pi_factory/preflight.py) | 分引擎检查；Cocos 42 项不变 |
| [`pi_factory/console/dialogs.py`](../pi_factory/console/dialogs.py) | 新建任务引擎选择；预检参 engine |
| [`pi_factory/console/app.py`](../pi_factory/console/app.py) | 传 engine；标题/任务表/当前任务显示 |
| [`pi_factory/console/supervisor.py`](../pi_factory/console/supervisor.py) | `spawn_run(engine=...)` |
| [`pi_factory/console/stages.py`](../pi_factory/console/stages.py) | 报告 3/ZIP 名/工程标记/日志/美术深度 |
| [`pi_factory/console/probe.py`](../pi_factory/console/probe.py) | 如需，任务摘要 engine 字段 |
| [`templates/PLACEHOLDERS.md`](../templates/PLACEHOLDERS.md) | 双模板占位符说明 |
| [`tests/test_prompt.py`](../tests/test_prompt.py) | Cocos 19/73 回归 + Unity 17 |
| [`tests/test_dispatcher.py`](../tests/test_dispatcher.py) | engine/engine.json/run-summary/resume |
| [`tests/test_preflight.py`](../tests/test_preflight.py) | Unity fixture/失败项；Cocos 回归 |
| [`tests/test_console_app.py`](../tests/test_console_app.py) | 引擎选择/传参 |
| [`tests/test_console_stages.py`](../tests/test_console_stages.py) | 报告/ZIP/清单 |
| [`tests/test_console_supervisor.py`](../tests/test_console_supervisor.py) | spawn args |
| [`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md) | 新增 §27；更新 §2/§11/§12/§15/§18/§19 |
| [`docs/整体设计.md`](整体设计.md) | 组件/数据流/不变量/索引 |
| [`docs/输出与证据布局.md`](输出与证据布局.md) | ZIP 名/bundle/报告 3/engine.json |
| [`docs/控制台设计.md`](控制台设计.md) | 引擎选择/预检/任务表/看板 |
| [`README.md`](../README.md) | 双引擎说明、运行命令 |
| [`AGENTS.md`](../AGENTS.md) | pipeline/Unity 约定、目录说明 |
| [`pipeline/README.md`](../pipeline/README.md) | 两个公共脚本的边界 |
| [`current.md`](../current.md) | 实时进度 |

条件修改：Phase 0 已实测 Unity 资源名为 `app_icon.png`；`pi_factory/icons.py` 在 Phase 3 按需做别名，
不改变检查口径。

---

## 9. 实施阶段

| 阶段 | 内容 | 退出条件 |
|---|---|---|
| **Phase 0 环境门（已完成，2026-10-23）** | 安装 Unity 2022.3.62f2 + Android Build Support、激活许可；手工建空工程并 Export Project，记录真实结构/工具链/权限/图标资源名 | 能跑通 `Unity -version`、空工程 Export、Gradle 构建；fixture 落盘 |
| **Phase 1 引擎抽象（已完成，2026-10-24）** | `engines.py`、`environment.json`、prompt 引擎化、Unity 模板、prompt 测试 | Cocos 19/73 不变；Unity 17 渲染通过 |
| **Phase 2 调度与控制台（已完成，2026-10-24）** | dispatcher engine/engine.json/run-summary/env；preflight 分引擎；TUI 选择/看板/ZIP 名 | Cocos 42 项预检/命令/报告名不变；Unity dry-run 正确；Phase 2 当时 preflight 因 `unity_pipeline` 未落地明确报“待实现”；Phase 3 Step 2 后改为因 `sha256=null` 失败 |
| **Phase 3 Unity 脚本（已完成，2026-10-26，Step 0–7）** | Unity pipeline + Editor 脚本 + 合成 fixture 测试；`new-project`/`test`/`export`/`package`/`verify-bundle`/`build-verify`/`verify-bundle --rebuild` 已落 | fixture 98 passed / 24 subtests；空工程六步全绿；bundle 53,300,862 B / SHA `1b9249…`；首次 APK 8,096,263 B / SHA `83188e…` 过 D11；全新目录重建 APK 8,099,155 B / SHA `8735f6…` 过 D11；源码可再导出；SHA 回填、preflight 46/46、全量回归 876/35/381 |
| **Phase 4 真实试点（已完成，2026-10-26）** | 任务 `gomokujp4mo3s3kjph`（Unity 2022.3.62f2 / `gomoku` / STRATEGY-LANDSCAPE）跑完整 Unity 生产 | 六步、AVD、外层 ZIP、两层重建、源码再导出、控制台 17/17 全通过；报告 `prep/unity-phase4/phase4-report.md` |
| **Phase 5 文档回填（已完成，2026-10-27）** | decisions/docs/README/AGENTS/current/`reports/D26-Unity引擎接入.md`；Cocos/Unity 预检与全量回归 | 文档一致；Cocos 42/42、Unity 46/46、Phase 5 当时 876/35/381，Phase 5 后审查修复后 877/35/384；2026-10-27 证据落盘修复后 878/35/384 全绿；正式报告已写 |
| **Phase 6 待实施** | 加入 Unity 6000.0/6000.3 LTS 的版本锚点；接入前先确认该版本 `AndroidArchitecture.ARMv7` 与 `PlayerSettings` 行为，双 ABI 契约需重新验证 | 不改变现有 2022.3.62f2 流水线；新版本通过同等六步与 APK 双 ABI 校验 |

Phase 0/1/2 已完成；Phase 3 Step 0–7 已完成；Phase 4 已完成单个真实试点
（`gomokujp4mo3s3kjph`，Unity 2022.3.62f2 / `gomoku` / STRATEGY-LANDSCAPE；
六步、AVD、外层 ZIP、两层重建、源码再导出、控制台 17/17 全通过）；Phase 5 已完成
（2026-10-27，文档回填 + 正式报告），Phase 6 待实施。
可以宣称 **1 个真实 Unity 游戏端到端通过**；仍不能宣称全品类/跨平台/融合/发布通过。
截至 2026-10-26，`preflight --engine unity` 在登录 shell 下 **46/46 全绿**，`unity.pipeline.path/sha256/version/contract`
均通过；沙箱非登录 shell 仅缺 `OPENROUTER_API_KEY`（环境变量问题）。
Phase 3 的详细执行计划见 [`docs/D26-Unity引擎接入Phase3实施方案.md`](D26-Unity引擎接入Phase3实施方案.md)，
实施报告见 [`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md)；
六步顺序为 `new-project → test → export → build-verify → package → verify-bundle --rebuild`，全部 exit 0。
`acceptance.apk` 8,096,263 B、SHA-256 `83188e…`；全新目录重建 APK 8,099,155 B、SHA-256 `8735f6…`；
build-tools 36.0.0（`export` 已统一）+ Unity NDK 23.1.7779620 + JDK 11.0.14.1 + Gradle 7.5.1；
`unity_pipeline.sha256` 当前为 `719dee1b…`（D31 v1.5.0；Phase 4 试点证据由 `d1dace…` 产出）。
Phase 4 的执行计划见 [`docs/D26-Unity引擎接入Phase4实施方案.md`](D26-Unity引擎接入Phase4实施方案.md)，
实施报告见 [`prep/unity-phase4/phase4-report.md`](../prep/unity-phase4/phase4-report.md)；
外层 ZIP 98,606,070 B / SHA `1a17f43…`，验收 APK 31,414,195 B / SHA `ad66a241…`，
bundle 92,159,948 B / SHA `1a7190dc…`；生产/本机/复审三次重建 APK 均过 D11（哈希不同属构建非确定性）。
Phase 5（2026-10-27）完成 decisions/docs/README/AGENTS/current/`reports/D26-Unity引擎接入.md` 回填；
Cocos 42/42、Unity 46/46、全量 878/35/384 全绿；Phase 5 本身未改生产代码/模板，Phase 5 后审查修复
`0f8a7f1`/`8df5102`/`88665d5` 及 2026-10-27 证据落盘修复修改了 `verify-bundle` 与 `environment`
（Phase 4 交付物未变）。
Phase 0 的操作手册、环境记录脚本与空工程 Export 探针见 [`prep/unity-phase0/README.md`](../prep/unity-phase0/README.md)。

---

## 10. 验收标准

### 10.1 自动化

```bash
# Cocos 全量回归
/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests pipeline/test_cocos_android_pipeline.py -q

# 引擎抽象/提示词/预检
python3 -m pytest tests/test_engines.py tests/test_prompt.py tests/test_preflight.py -q

# Unity 脚本 fixture
python3 -m pytest pipeline/test_unity_android_pipeline.py -q
```

必须满足：

- Cocos 模板仍 19 占位符 / 73 处；Cocos 预检项名称/行为不变；Cocos 公共脚本 SHA/版本在 D26 范围内不变（2026-10-26 minSdk 24 修订除外）。
- Cocos 任务仍产出 `<任务编号>.zip` 和 `03-cocos-android-build-runtime.md`。
- Unity `prompt show --engine unity` 解析 17 个占位符 / 92 处；`render` 成功且无 `{{`/`}}` 残留。
- Unity `preflight --engine unity` 在本机登录 shell 下 **46/46 通过**，`unity.pipeline.path/sha256/version/contract`
  全绿；沙箱非登录 shell 仅缺 `OPENROUTER_API_KEY`（环境变量问题）。缺 Unity/许可/版本/SDK 时给出明确失败项。
- `python3 pipeline/unity_android_pipeline.py validate --export <export> --application-id <包名>`
  输出单行 JSON；`--mode raw` 允许已知制作机路径，`--mode delivery` 要求已剥离。
- Step 2 空工程冒烟：`new-project` / `test` / `export` 均 exit 0；导出权限并集恰好三条，
  五档 `app_icon.png` 为 48/72/96/144/192，adaptive XML 已移除；`test` 结果 XML `total>0`。
- Step 3 空工程打包复验：`package` / `verify-bundle` 均 exit 0；bundle 第一层正确、无制作机路径、
  IL2CPP deploy/Source 与执行位保留；连续打包 SHA 一致；`verify-bundle` 不依赖原导出目录。
- Step 4 `build-verify`（历史，minSdk 23）：真实构建 **BUILD SUCCESSFUL（1m 6s）**，
  `acceptance.apk` 8,095,340 B、SHA-256 `49c928…`；临时副本、build-tools 36.x 选择、NDK 解析、
  badging 解析、D11 断言、原导出哈希不变均通过。
- Step 5 六步冒烟：`new-project → test → export → build-verify → package → verify-bundle --rebuild`
  全部 exit 0；`export` 统一 build-tools 36.0.0（rewrites=2）；bundle 53,300,862 B / SHA `1b9249…`；
  首次 APK 8,096,263 B / SHA `83188e…`；全新目录重建 APK 8,099,155 B / SHA `8735f6…` 过 D11；
  原导出移走后复验通过；源码可再导出。
- Step 6：`unity_pipeline.sha256` 回填；Unity preflight 46/46；全量回归 876 passed / 35 skipped /
  381 subtests；Cocos 无回归。
- `dispatcher run --engine unity --dry-run` 输出 engine/unity_version/zip_name，且零写入。
- `engine.json` 写入/不覆盖；run-summary 带 engine；旧任务 resume 默认 Cocos。

### 10.2 Unity 真实试点

> Phase 4 已执行（`gomokujp4mo3s3kjph`，2026-10-26）；以下 1–8 项均通过，结果与证据见
> [`prep/unity-phase4/phase4-report.md`](../prep/unity-phase4/phase4-report.md)。

1. 选简单游戏，TUI 新建时选 Unity → 预检 → 启动。
2. 生产完成后检查：
   - `production/<slug>/` 有完整 Unity 源码；
   - `production/<slug>/build/unity-export/` 是完整 Export Project；
   - `evidence/acceptance.apk` 存在且不进 ZIP；
   - `delivery-staging/bundle.zip` 根为 `launcher/`、`unityLibrary/`、Gradle 文件；
   - 外层 ZIP 为 `<任务编号>-unity.zip`，`platform="unity"`，5 张 1024×500，icon 1024。
3. 指南 §七自检：
   - `bundle.zip` 第一层是 `launcher/`、`unityLibrary/`、`settings.gradle`；
   - `jniLibs/arm64-v8a/libunity.so` 与 `jniLibs/armeabi-v7a/libunity.so` 各恰好一份；
   - 无 `launcher/build/`；
   - `Il2CppOutputProject/IL2CPP/build/deploy/il2cpp` 存在；
   - 体积量级与指南样本（~128MB）同量级，不因误打 `build/` 膨胀。
4. `aapt2 badging` 验收 APK：包名/版本、compile/target=36、min=24、权限三条、无 BILLING。
5. `verify-bundle` 从外层 ZIP 解压后复验；有 Gradle 时再构建一次。
6. 从 `production/` 源码重新 Export 一次，确认源码可再构建（源码不在 ZIP，作为本地证据）。
7. 控制台看板：报告 3 为 `03-unity-*`，外层 ZIP 计数正确，任务表显示 Unity。
8. Cocos 回归：跑一次 Cocos dry-run + 既有测试，确认无变化。

---

## 11. 风险、假设与开放项

| 项 | 说明 | 处置 |
|---|---|---|
| Unity 安装/激活状态 | Phase 0 已完成（2026-10-23）：本机 2022.3.62f2 + Android Build Support 已安装并激活；换机或升级 Editor/Hub 仍需重验 | 重跑 `prep/unity-phase0` 环境门；Phase 2 preflight 对缺失项提前报错 |
| 工具链路径 | 已按 Phase 0 实测填入 `environment.json`（JDK/NDK 用 Unity 自带；Android SDK 用外部 platform 36/build-tools 36）；Hub 升级可能改变布局 | 升级后重跑 `record_env.sh` 并回写；不静默混用 |
| Gradle 缺失 | Unity 导出可能没有 `gradlew` | 优先用 Unity 自带 Gradle；都没有则 build-verify 失败，不跳过 |
| 构建方覆盖身份 | 指南说构建方写包名/版本/图标/名称 | 本系统写入值与发行清单一致，覆盖幂等；如后续要求占位，再加包装期 sanitize |
| 版本递增 | `manifest.version` 是基线，构建方可能递增 | 报告注明“本地 1.0，最终以构建方为准” |
| 图标资源名 | Phase 0 已确认导出为 `app_icon.png`（另有 `ic_launcher_foreground/background.png` 配套） | Phase 3 pipeline 按 `app_icon` 写入/做别名，不改检查口径 |
| Android res 机制 | Unity 2022.3 已移除 `Assets/Plugins/Android/res`，写该目录会让 BuildPlayer 直接失败 | Step 2b 已改：`PlayerSettings` 应用 + 导出后五档 `app_icon` 规范化；不得再写该目录 |
| 截图尺寸 | 指南未规定 | 保持 1024×500；如构建方另要求再调整 |
| 6000.3 未验证 | 本阶段只留版本矩阵 | 后续加条目 + fixture，不改架构 |
| 融合兼容 | 现有 `shell_cocos_core` 不支持 Unity | 本次明确不承诺；后续另立项目 |
| 模板双份维护 | Cocos/Unity 模板共享大量段落 | 以 Cocos v3 为母本；改共享段时两边对照，测试锁占位符 |
| **构建平台** | IL2CPP 可执行为 Mach-O arm64，只有本机可重建 | **已确认本系统是本地生产，无 Windows/Linux 需求**；文档明确不做跨平台承诺（§7.5/§5.4），`bundle.zip` 保留宿主工具链即可 |
| 源码不在 ZIP | 指南要求 Export Project | 源码留 `production/`；“可重新构建”拆成“源码可再 Export”+“Export 可 Gradle 重建”（仅本机） |

**开放项 —— Phase 0 已实测裁决（2026-10-23；targetSdk 回读 2026-10-24 复跑，详见 [`prep/unity-phase0/phase0-report.md`](../prep/unity-phase0/phase0-report.md)）**：

- **精确路径**：Hub 3.22 把模块装在编辑器根 `PlaybackEngines/AndroidPlayer`（**不在 `Unity.app/Contents/` 内**）；JDK home 为
  `…/AndroidPlayer/OpenJDK`（无 `Contents/Home`）；NDK 为 `…/AndroidPlayer/NDK`（`23.1.7779620`，无版本子目录）；
  `Tools/gradle` 只有 `lib/`（7.5.1），**没有 `bin/gradle`**。
- **SDK 字段**：导出 `*.gradle` 直接写 `compileSdkVersion 36` / `targetSdkVersion 36` / `minSdkVersion 23`，
  Unity 2022.3.62f2 接受 targetSdk=36，**无需补丁**。
- **targetSdk 回读**：Phase 0 探针写入 36 后立即回读，结果 JSON 带 `targetSdkRequested` / `targetSdkInEditor` /
  `targetSdkMismatch`；2022.3.62f2 实测 `targetSdkInEditor=36`、`targetSdkMismatch=false`（2026-10-24 复跑）。
- **权限**：默认导出只有 `INTERNET`；`ACCESS_NETWORK_STATE`/`ACCESS_WIFI_STATE` 需自定义 manifest 合并，
  BILLING 在默认导出中不存在（仍按 D11 终检兜底）。
- **图标资源名**：**`app_icon.png`**（另有 `ic_launcher_foreground/background.png` + `mipmap-anydpi-v26`），
  不是 `ic_launcher.png`；检查口径不变，Phase 3 pipeline 写 `app_icon`。
- **`gradlew`**：不随导出生成（只有 `gradle/wrapper/gradle-wrapper.properties`）。`build-verify` 固定用
  `java -classpath <AndroidPlayer>/Tools/gradle/lib/* org.gradle.launcher.GradleMain` + Unity JDK 11。
- **体积/过滤**：导出 174 MB（指南样本 ~128 MB 同量级），APK 7.7 MB；需排除 `local.properties`、
  `gradle.properties` 的 `android.aapt2FromMavenOverride`、两个 `build.gradle` 的 `ndkPath`（制作机绝对路径）。
- **偏差 1（已改 §6.8）**：`libil2cpp.so` 不在 Export Project 的 `jniLibs/`，由 Gradle 构建时生成。
  §6.8 合同已改为导出侧校验 `libunity.so`+`libmain.so`+`Il2CppOutputProject/…/deploy/il2cpp` 与
  `Source/il2cppOutput/`，`libil2cpp.so` 移到 APK 终检；Phase 3 `package` 必须同时保留 deploy 与 Source 两块。
- **平台边界（2026-10-23 用户确认）**：本系统只跑在本机 macOS arm64，无 Windows/Linux 支持需求；
  交付工程可重建性只在本机工具链下承诺，不做跨平台兼容承诺。
- **偏差 2（2026-10-24 Step 1 校准）**：`Il2CppOutputProject` 内上游工具链有 **205 个文件**含 Unity 官方
  构建机路径（`/Users/runner/`、`/Users/bokken/`、`/Users/lewurm/`），不是只有 `mono-log-darwin.c` 与
  `bee_backend`。`package` 的绝对路径扫描按“IL2CPP 子树 + 这三个官方用户名前缀”白名单；制作机路径
  （如 `/Users/openclaw/`）仍必须失败。白名单不能放宽到整个 `/Users/`。

**Phase 3 实测裁决（Step 2b/3/4/5 已完成）**：

- **图标落地机制（已裁决）**：Unity 2022.3 对 `Assets/Plugins/Android/res` 直接报
  “OBSOLETE … was removed” 并令 BuildPlayer 失败。改用：
  `Assets/Editor/LinkCat/PipelineIcon.png` → `ExportAndroid` 调
  `PlayerSettings.SetIconsForTargetGroup(BuildTargetGroup.Android, ...)` → 导出后 pipeline 写五档
  `launcher/src/main/res/mipmap-*/app_icon.png` 并移除 `mipmap-anydpi-v26/app_icon*.xml`。
  空工程导出实测：五档 48/72/96/144/192 全部正确，adaptive XML 已移除。
- **权限合并（已裁决）**：自定义 `Assets/Plugins/Android/AndroidManifest.xml` 写出三条权限 +
  BILLING `tools:node="remove"`；空工程导出 `unityLibrary/AndroidManifest.xml` 权限并集为三条，
  BILLING 仅以 remove 指令出现。最终 APK 仍需 Step 4 的 badging 终检。
- **测试运行器（已裁决）**：`-runTests -testPlatform EditMode -testResults ...`（不加 `-quit`）可生成
  XML；`total=1 passed=1` 通过；零测试与 `result="Failed"` 由 pipeline 质量门拒绝。
- **打包/体积（已裁决，Step 3/5）**：Step 3 历史包 53,300,868 B；Step 5 在 `export` 统一 36.0.0 后为
  **53,300,862 B**（解压 182,392,302 B、2212 文件，SHA-256 `1b9249…`），连续打包 SHA-256 一致；
  `package` 默认拒绝覆盖、`--force` 原子替换；`verify-bundle` 从全新临时目录解压并通过 delivery 校验。
  证据见 `prep/scratch/unity-phase3/step5/evidence/`。
- **build-tools / NDK（已裁决，Step 4/5）**：外部 SDK 无 34.0.0，Step 4 `build-verify` 在临时副本统一
  改写为 `36.0.0` + AGP 7.4.2，Gradle **BUILD SUCCESSFUL**；删 `ndkPath` 后 `ndk.dir` + `ANDROID_NDK_HOME`
  指向 Unity NDK `23.1.7779620`，IL2CPP 构建成功。Step 5 已把 `export` 改为从 `--android-sdk` 选择并
  统一 36.x，导出/复导出均为 36.0.0，**34/36 偏差关闭**；`verify-bundle --rebuild` 也在全新目录用
  同一版本构建成功（8,099,155 B、SHA `8735f6…`、D11 全项）。
- **六步冒烟（已裁决，Step 5）**：`new-project → test → export → build-verify → package →
  verify-bundle --rebuild` 全部 exit 0；bundle 复制到 `verify/`、原导出移走后 `--rebuild` 仍通过；
  源码可再次 `export`。证据见 `prep/scratch/unity-phase3/step5/` 与
  [`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md)。

**Phase 4 实测裁决（2026-10-26，`gomokujp4mo3s3kjph`）**：

- **launcher activity**：pipeline 写入的自定义主 manifest 会让 Unity 丢弃默认 launcher activity；
  试点以项目级 `PanexiaAndroidManifest.cs`（`IPostGenerateGradleAndroidProject`）幂等重注入
  `com.unity3d.player.UnityPlayerActivity`，否则 APK 无 `launchable-activity`、`am start` 失败。
  Phase 5 评估结论：暂不上收公共 Editor 骨架/模板（需独立变更与回归），列入 Phase 6/后续；
  当前由项目内 Editor 文件补齐。
- **Strip Engine Code**：开启时 uGUI `StandaloneInputModule` 无法创建 `BaseInput`，设备输入失效；
  试点以项目级 `PanexiaProjectSettings.cs` 关闭 stripping + `Assets/link.xml` 保留事件系统类型。
  Phase 5 评估结论：暂不上收公共 Editor 骨架/模板（需独立变更与回归），列入 Phase 6/后续。
- **bundle 体积提示**：真实游戏 bundle 解压 347,328,315 B，高于 pipeline 300 MB 提示阈值；
  第一层/禁止项检查确认无构建缓存，warning 不判失败；后续大游戏需复评阈值。
- **证据校正**：验收发现 `reports/03` 的旧 APK SHA 与导出体积、`production-result`/manifest 的
  `exportProjectBytes` 为旧值，已改为最终值并同步 `SHA256SUMS`/`run-summary`；交付 ZIP/bundle/APK
  字节未变。Phase 5 回填时保持同样口径。
- **覆盖边界**：本次只覆盖 `gomoku` / STRATEGY / LANDSCAPE；`puzzle` 等竖屏/其它品类未试点。
- **Phase 5 文档回填（2026-10-27）**：D26 与 decisions §27、README、AGENTS、整体设计、输出与证据布局、
  控制台设计、开发前准备-TODO、pipeline/README、current 已同步到 Phase 4/5 完成态；正式报告
  [`reports/D26-Unity引擎接入.md`](../reports/D26-Unity引擎接入.md) 已写；Cocos/Unity 预检与全量回归全绿。

---

## 12. 附录：指南差异对照

| 指南项 | 本基线处理 | 是否一致 |
|---|---|---|
| `bundle.zip` 只放 Export Project | 采用；源码/APK 留在 ZIP 外 | ✅ |
| 不交付 APK/AAB | 采用；本地验收 APK 只进 evidence | ✅（交付物层面） |
| 包名/版本/图标/名称占位 | 不采用；写入与发行清单一致的值 | ⚠️ 构建方覆盖幂等；值一致 |
| targetSdk≥36、minSdk≥22 | 本地 APK 36/24；交付 Export Project 同 | ✅ |
| IL2CPP、arm64-v8a + armeabi-v7a、无 AAB/split | 采用（D31 起双 ABI 强制） | ✅ |
| 权限/计费由构建方处理 | 交付 Export Project 不承诺最终 APK；本地 APK 仍守 D11 | ✅（分层） |
| 外层 ZIP 名体现引擎 | `<任务编号>-unity.zip` | ✅ |
| `manifest.version` 基线、可选字段 | `"1.0"` 基线；保留 9 字段/zh-en | ✅（更严格） |
| 不修改 `unityLibrary/AndroidManifest.xml` | 不在导出里删除；用自定义 manifest + 本地 APK 校验 | ✅ |
| 不手工改 ndkPath/local.properties/aapt2 | pipeline 统一剥离/注入；交付包不含 `local.properties`、aapt2 覆盖、`ndkPath` | ✅ |
| 不合并模块 | package 保留 `launcher/` + `unityLibrary/` | ✅ |

---

## 13. 参考

- [`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md)
- [`docs/D26-Unity引擎接入Phase3实施方案.md`](D26-Unity引擎接入Phase3实施方案.md)
- [`docs/D26-Unity引擎接入Phase4实施方案.md`](D26-Unity引擎接入Phase4实施方案.md)
- [`reports/D26-Unity引擎接入.md`](../reports/D26-Unity引擎接入.md)
- [`prep/unity-phase4/phase4-report.md`](../prep/unity-phase4/phase4-report.md)
- [`docs/整体设计.md`](整体设计.md)
- [`docs/输出与证据布局.md`](输出与证据布局.md)
- [`docs/控制台设计.md`](控制台设计.md)
- [`templates/PLACEHOLDERS.md`](../templates/PLACEHOLDERS.md)
- [`templates/交付ZIP生产Prompt-v3.md`](../templates/交付ZIP生产Prompt-v3.md)
- [`pipeline/README.md`](../pipeline/README.md)
- `unity-android-export-guide.md`
- [`current.md`](../current.md)

---

> 本文件是 D26 的实施基线。实现阶段如发现必须偏离（例如 Unity 导出字段名、Gradle 布局、
> 图标资源名），先在本文件“开放项/变更记录”中说明并更新基线，再改代码；冻结约束最终以
> `decisions/00-生产约束清单.md` §27 为准。
