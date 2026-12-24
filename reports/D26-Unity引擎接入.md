# D26 — Unity 引擎接入（Phase 0–5）

- 日期：2026-10-27
- 范围：双引擎接入（引擎抽象、提示词、调度/预检/控制台、Unity 公共 pipeline + Editor、真实试点、文档回填）
- 状态：**Phase 0–5 已完成**；Phase 6（Unity 6000.3.x LTS 与后续增强）待实施
- 依据：[`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md) §27、
  [`docs/D26-Unity引擎接入基线.md`](../docs/D26-Unity引擎接入基线.md) v1.15、
  Phase 3/4 实施方案与 [`prep/unity-phase4/phase4-report.md`](../prep/unity-phase4/phase4-report.md)
- 结论：**1 个真实 Unity 游戏（`gomoku` / PANEXIA）端到端通过**；Cocos 零回归；
  不宣称全品类/跨平台/融合/发布通过。

## 一、结论

D26 把 Unity 接入现有生产系统，与 Cocos Creator 处于同等可选地位：

- 每任务可选引擎：TUI 选择 Cocos/Unity，CLI `--engine`；默认仍为 Cocos。
- 生产系统主体复用：dispatcher、identity、registry、design、costs、串行锁、失败自愈、
  成功判定、证据目录、商店图/图标生成流程不变。
- Unity 采用混合交付：源码留在 `production/<slug>/`，本地构建验收 APK；
  `bundle.zip` 只装 Unity Export Project；外层 ZIP 为 `<任务编号>-unity.zip`。
- Phase 3 完成 Unity pipeline + Editor 骨架，空工程六步冒烟与独立重建通过。
- Phase 4（2026-10-26）完成一个真实试点：

| 项 | 结果 |
|---|---|
| 任务 / 游戏 / 应用名 | `gomokujp4mo3s3kjph` / `gomoku` / **PANEXIA** |
| 类别 / 方向 | STRATEGY / LANDSCAPE |
| 包名 | `net.app.rgomokubgza.jcgpxasktx` |
| Attempt / 耗时 | 1 / 3；6,219.795 s（1h43m40s） |
| 成本 | **$1.29879274936**（LLM $0.664775 + 生图 $0.634018） |
| 六步 | `new-project` → `test` 38/38 → `export` 347,321,599 B → `build-verify` → `package` → `verify-bundle --rebuild` 全通过 |
| AVD | Pixel_10，Android 17 / API 37 / arm64；25 张真实运行截图 |
| 外层 ZIP | 98,606,070 B / SHA-256 `1a17f43eb8f115f408daece5c8214f3bb748949363ed4516eb9949cdbd6df180` |
| 验收 APK | 31,414,195 B / SHA-256 `ad66a241e135ca2eae1ada691dccaa9e7eb706d13b75c8ada3472e8a8e85ec73` |
| bundle | 92,159,948 B / SHA-256 `1a7190dcebe9311953d6f71c7ee33fb85b2d39570f3904ebc493a53445fccd8e` |

- Phase 5（2026-10-27）完成文档回填与正式报告：D26/decisions/README/AGENTS/整体设计/输出与证据布局/
  控制台设计/开发前准备-TODO/pipeline README/current 同步到 Phase 4/5 完成态；
  Cocos 42/42、Unity 46/46、全量 **878 passed / 35 skipped / 384 subtests**（Phase 5 后审查修复与证据落盘修复后）。
- 仍然不能宣称：Unity 全品类/全部游戏通过、Unity 6000.3.x LTS 已验证、与融合脚本兼容、
  跨平台可重建、商店提审/发布通过。

## 二、范围与边界

### 2.1 本次做

| # | 交付物 | 内容 |
|---|---|---|
| 1 | 引擎抽象 | `pi_factory/engines.py`；`environment.json` 的 `engines`/`unity`/`unity_pipeline`；默认 Cocos |
| 2 | 提示词 | Unity 独立模板 17 个 / 92 处；Cocos 19 个 / 73 处字节锁不变 |
| 3 | 调度/预检 | dispatcher `--engine`/`--unity-version`、`engine.json`、run-summary/status/resume、子进程环境；preflight 分引擎（Cocos 42 / Unity 46） |
| 4 | 控制台 | 新建任务引擎选择、预检门、任务表引擎列、报告 3/ZIP 名按引擎解析、17 项证据清单 |
| 5 | Unity pipeline | `pipeline/unity_android_pipeline.py` v1.1.0：`--version`/`validate`/`new-project`/`test`/`export`/`package`/`verify-bundle`/`build-verify`/`verify-bundle --rebuild` |
| 6 | Editor 骨架 | `LinkCatUnityPipeline.cs`（PrepareProject/ExportAndroid）、`LinkCatAssetPostprocessor.cs` |
| 7 | 真实试点 | `gomokujp4mo3s3kjph`（`gomoku` / PANEXIA）六步、AVD、外层 ZIP、两层重建、源码再导出 |
| 8 | 文档回填 | 本报告 + decisions/docs/README/AGENTS/current 同步；Cocos/全量回归 |

### 2.2 本次不做

- Unity 融合脚本、APK 融合、加密注入、服务器发布。
- Unity 6000.3.x LTS 的安装、验证与 fixture（只留版本矩阵）。
- Windows/Linux 构建支持、跨平台重建承诺；只支持本机 macOS arm64。
- 把 Unity 源码或验收 APK 放进 `bundle.zip` / 外层 ZIP。
- 为 Unity 单独做一套 dispatcher 或控制台。
- 第二个游戏/全品类试点；`puzzle` 等竖屏品类未验证。
- 将 Phase 4 的项目级 Editor 补齐上收公共骨架（Phase 5 评估为暂不上收，见 §5）。
- 放宽 D11、模板、预检或证据合同。

### 2.3 完成后的准确表述

**可以宣称：**

> 1 个真实 Unity 游戏（`gomoku` / PANEXIA）已完成端到端生产；六步公共 pipeline、AVD 真实运行、
> 外层 `<任务编号>-unity.zip`、两层解压复验、源码再导出、控制台 17/17 与 Cocos/全量回归均通过；
> Unity 真实生产链路已验证。

**不可以宣称：**

> Unity 全品类/全部游戏通过；Unity 6000.3.x LTS 已验证；与融合脚本兼容；跨平台可重建；
> 商店提审/发布通过；内容质量已达到所有品类标准。

## 三、实现

### 3.1 引擎抽象与提示词

- `pi_factory/engines.py` 是模板名、第 3 份报告名、ZIP 后缀、工程标记、pipeline 段的单一事实来源；
  `environment.json` 新增 `engines{default,available}`、`unity.default_version/versions`、
  `unity_pipeline{path,version,sha256}`；Cocos 段值不变；`engines` 段缺失时退化为仅 Cocos。
- Cocos 模板保持 **19 个 / 73 处**且字节级冻结；Unity 模板 **17 个 / 92 处**（任务级 9 + 环境级 8）。
- `prompt show/render` 支持 `--engine cocos|unity` 与 `--unity-version`；对 Cocos 传 `--unity-version`
  按用法错误（退出 2）；默认引擎取 `engines.default`（cocos）。
- Unity 环境锚点：Unity 2022.3.62f2、JDK 11.0.14.1、NDK 23.1.7779620、Gradle 7.5.1 launcher、
  Android SDK platform 36 / build-tools 36.0.0；`license_file` 只检查存在性，绝不读取内容。

### 3.2 调度与预检

- `run` 支持 `--engine`/`--unity-version`（缺省取默认）；`resume` 不接受引擎参数，读取
  `evidence/engine.json`，旧任务默认 Cocos；`engine.json` 写入失败留 `engine.json.failed`，
  `resume` 拒绝而非猜测。
- `run-summary` 增加 `engine`/`engine_version`；`command.env` 只记 `JAVA_HOME`/`ANDROID_HOME`；
  `status` 增加 `engine`/`zip_name`；锁 holder 增加可选 `engine`。
- preflight 分引擎：Cocos 42 项名称/顺序/行为不变；Unity 46 项含 Unity CLI/版本/AndroidPlayer/
  JDK/SDK/NDK/Gradle/许可证/pipeline path+sha+version+contract/aapt2/AVD。
- Unity preflight 在登录 shell 下 46/46；非登录 shell 仅缺 `OPENROUTER_API_KEY`（环境变量问题）。

### 3.3 控制台

- 新建任务对话框增加引擎选择（Cocos / Unity 2022.3.62f2）；预检门带 engine；
  `spawn_run` 对显式引擎（含 Cocos）一律追加 `--engine`，Unity 另加 `--unity-version`；
  `spawn_resume` 不加引擎参数。
- 任务表增加“引擎”列；当前任务显示 `[unity] <task>`；报告 3 按引擎解析；
  外层 ZIP 名按 `zip_suffix`：Cocos `<task_id>.zip`，Unity `<task_id>-unity.zip`。
- 17 项证据清单合同不变，Unity 仅替换报告 3 路径与文案；Phase 4 试点清单 17/17
  （可复核证据：`prep/unity-phase4/console-checklist.json`）。
- 控制台仍是薄操作层：只 spawn dispatcher CLI、只读证据、只写 `state/console/`。

### 3.4 Unity pipeline 与 Editor

- `pipeline/unity_android_pipeline.py` v1.1.0（当前 SHA-256
  `30ba67e49f79af292464ee3ed4aab9737cb9e732f1798a23a86f89d5c0e9ca87`；Phase 4 试点证据由
  `d1dace0daaf4831a7c8a38cd5ced308540c5c27fd9e2411b9185ec37f1fc78c9` 产出）：
  - `new-project`：Unity 批量模式建空工程、注入 Editor 脚本、设置 2D/方向/targetSdk 36/minSdk 24/
    IL2CPP/ARM64/no AAB/no split、创建场景与稳定启动入口。
  - `test`：EditMode 测试；结果 XML 必须存在、`total>0`、`failed=0`；零测试/失败拒绝。
  - `export`：校验版本、刷新 Editor 脚本、写权限 manifest、复制图标、导出 `build/unity-export/`、
    统一 build-tools 36.x、五档 `app_icon` 规范化。
  - `validate`：只读校验结构/SDK/ABI/IL2CPP/身份/权限/绝对路径；raw/delivery 两种模式。
  - `build-verify`：临时副本 + `local.properties`/aapt2 注入 + Unity 自带 Gradle launcher +
    `aapt2 dump badging` D11 终检；不改原导出。
  - `package`：只把 Export Project 根打成 `bundle.zip`；过滤缓存/源码/APK/绝对路径；保留 IL2CPP
    deploy 与 Source；执行位保留。
  - `verify-bundle`：安全解压 + delivery 校验；`--rebuild` 用本机工具链重建 APK 并做 D11。
- Editor 骨架：`PrepareProject`、`ExportAndroid`、`AssetPostprocessor`；项目不得修改公共 Editor 脚本。
- 关键约束：导出没有 `gradlew`，`build-verify` 用 Unity 自带 Gradle 7.5.1 launcher；
  `libil2cpp.so` 由 Gradle 构建生成，不在 Export Project 内；IL2CPP 工具链是宿主平台二进制，
  只在本机 macOS arm64 承诺可用。

### 3.5 交付合同与证据

- 外层 ZIP：`manifest.json` + `icon.png` + `screenshots/01..05.png` + `bundle.zip`；平铺，不套任务目录。
- Unity `bundle.zip` 根为 `launcher/`、`unityLibrary/`、Gradle 文件；不含源码/Export/APK/证据/keystore/日志。
- `manifest.json` 9 字段；`platform="unity"`；`version="1.0"` 基线；`targetPackageName` 与
  `applicationId` 一致；保留 zh/en、category、orientation。
- 证据在外层 ZIP 外：四份报告（报告 3 为 `03-unity-android-build-runtime.md`）、`engine.json`、
  `production-evidence-manifest.json`、`environment.md`、`material-sources.md`、`design-identity.json`、
  `store-posters.json` + raw/prompt、`build-logs/`、`test-results/`、`runtime/`、`acceptance.apk`、
  `SHA256SUMS`。
- 本地验收 APK 守 D11：compile/target 36、minSdk 24、权限恰好三条、无 BILLING、IL2CPP、ARM64、
  无 AAB/OBB/split。

### 3.6 Phase 4 真实试点

任务 `gomokujp4mo3s3kjph`，游戏 `gomoku`（STRATEGY / LANDSCAPE），应用名 PANEXIA（琉璃侠），
包名 `net.app.rgomokubgza.jcgpxasktx`；设计轴为彩绘玻璃 / 冷银蓝 / 轨道地图式 / 古典数据字体组 /
剧情章节 / 电影横版+场景微缩 / 造词式 / 水墨武侠。

六步结果：

| 步骤 | 结果 |
|---|---|
| `new-project` | exit 0；2022.3.62f2；targetSdk 36 / minSdk 24 / IL2CPP / ARM64 / LANDSCAPE；test-framework 1.1.33 |
| `test` | 38/38 通过；failed=0、errors=0 |
| `export` | `BuildResult=Succeeded`；347,321,599 B；build-tools 36.0.0（rewrites=2）；权限三条；五档图标 |
| `build-verify` | APK 31,414,195 B / SHA `ad66a241…`；D11 全项；原导出哈希不变 |
| AVD | Pixel_10；三模式/五活动/商店/设置/重启/返回；25 张真实截图 + 会话日志 |
| `package` | bundle 92,159,948 B / SHA `1a7190dc…`；2,399 条目；解压 347,328,315 B |
| `verify-bundle --rebuild` | 生产任务重建 31,414,159 B / SHA `34eed75c…`；Phase 4 本机独立重建 31,413,803 B / SHA `471502fd…`；2026-10-27 复审重建 31,413,863 B / SHA `ba8aab87…`（pipeline `30f82a08…`）；均过 D11 |
| 外层 ZIP | 98,606,070 B / SHA `1a17f43…`；8 个文件；manifest/icon/5 截图/bundle 合同通过 |
| 源码再导出 | 副本 17 MB 从源码再导出 exit 0；347,321,599 B；build-tools 36.0.0；不改交付源码 |
| 控制台 | 任务表 `Unity / success / $1.30 / ZIP ✔`；证据清单 17/17（`prep/unity-phase4/console-checklist.json`）；`dispatcher status` engine/zip_name 正确 |

## 四、验证与证据

### 4.1 Phase 3 空工程

- 六步 `new-project → test → export → build-verify → package → verify-bundle --rebuild` 全绿。
- bundle 53,300,862 B / SHA `1b9249…`；首次 APK 8,096,263 B / SHA `83188e…`；
  全新目录重建 APK 8,099,155 B / SHA `8735f6…`，均过 D11。
- `unity_pipeline.sha256` 回填 `d1dace…`；Unity preflight 46/46；全量 876/35/381。
- 证据：[`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md)。

### 4.2 Phase 4 真实试点

- 任务证据：`output/26-10-26/gomokujp4mo3s3kjph/`；外层 ZIP、源码、Export、bundle、APK、四份报告、
  runtime、SHA256SUMS 齐全。
- 本机独立复核：外层 ZIP 8 文件/manifest/icon/5 截图/bundle 结构通过；APK badging D11 通过；
  从外层 ZIP 解压的 bundle 独立 `verify-bundle --rebuild` 通过；2026-10-27 复审用当前 pipeline
  `30f82a08…` 对交付 bundle 重跑 `verify-bundle --rebuild`（APK 31,413,863 B / SHA `ba8aab87…`）通过；
  源码再导出通过；`posters check --strict` 通过；17/17 清单通过。
- 证据：[`prep/unity-phase4/phase4-report.md`](../prep/unity-phase4/phase4-report.md)、
  `prep/unity-phase4/{outer-zip-verification.json,verify-bundle-outer.json,verify-bundle-outer-d1dace.json,reexport.json,posters-check.json}`、
  `prep/unity-phase4/evidence/rebuild-30f82a08/`。

### 4.3 Phase 5 文档与回归

- 文档同步：`decisions/00` §27、`README.md`、`AGENTS.md`、`docs/整体设计.md`、
  `docs/输出与证据布局.md`、`docs/控制台设计.md`、`docs/开发前准备-TODO.md`、`pipeline/README.md`、
  `docs/D26-Unity引擎接入基线.md` v1.15、`docs/D26-Unity引擎接入Phase4实施方案.md` v1.1、`current.md`。
- 新增本报告。
- 预检：Unity **46/46**、Cocos **42/42**。
- 全量 pytest：Phase 5 当时 **876 passed / 35 skipped / 381 subtests**（112.44 s）；Phase 5 后审查修复后
  **877 passed / 35 skipped / 384 subtests**；2026-10-27 证据落盘修复后 **878 passed / 35 skipped /
  384 subtests**。
- Cocos dry-run：`ok=true`、`engine=cocos`、`zip_name=blackjack…zip`（无 `-unity`）、任务目录未创建。
- 基线 SHA：Phase 5 本身未改生产代码/模板；Phase 5 后审查修复 `0f8a7f1`/`8df5102`/`88665d5`
  修改了 Unity pipeline 与 environment（其中 `88665d5` 写入 `30f82a08…`）；2026-10-27 证据落盘修复后
  当前 SHA 为 `30ba67e4…`。
  Phase 4 试点证据仍对应 `d1dace…`，该次独立重建证据另存为
  `prep/unity-phase4/verify-bundle-outer-d1dace.json`。
- 证据落盘修复（commit `bfed48a`）：`verify-bundle --rebuild` 的 badging 写入独立 run 目录并原子写，失败只写
  `apk-badging-failed.*`；Unity 模板与证据布局同步（占位符仍 17/92；当前模板 SHA
  `a4996466…`，Phase 4 试点模板 SHA `e11f6c2a…` 为历史）。
- 证据：`prep/unity-phase5/{preflight-unity.json,preflight-cocos.json,dry-run-cocos.json,regression.txt,regression-final.txt,hashes.txt,docs-consistency.txt}`。

### 4.4 手动验收与环境备注

- 按用户要求，验收阶段已将 Pixel_10 重启为 `-gpu swiftshader_indirect` 并安装最终验收 APK；
  用户确认环境处理无问题，应用未由 agent 启动。首次黑屏定位为原 AVD `hw.gpu.mode=auto` 下
  MESA render node 打不开（Unity 只渲染 2 帧），不是 APK 问题。
- 完整内容验收（三模式/五活动/商店/设置/存档）仍以任务证据和用户手动验收为准；本报告不把
  “host 未逐模式重玩”扩大为“用户已全部验收”。

## 五、风险、偏差与回退

| 项 | 说明 | 处置 |
|---|---|---|
| 项目级 Editor 补齐 | Phase 4 在项目内新增 `PanexiaAndroidManifest.cs`（重注入 launcher activity）与 `PanexiaProjectSettings.cs`（关闭 Strip Engine Code + link.xml） | 公共 pipeline/Editor/模板未改；Phase 5 评估暂不上收，列入 Phase 6/后续；后续 Unity 游戏需在项目内复现 |
| bundle 体积提示 | 真实游戏 bundle 解压 347,328,315 B，高于 pipeline 300 MB 提示阈值 | 第一层/禁止项检查确认无构建缓存；warning 不判失败；后续大游戏复评阈值 |
| 构建非确定性 | 多次 `verify-bundle --rebuild` APK 哈希不同（31,414,159 B / 31,413,803 B / 31,413,863 B） | 均过 D11；交付以 `acceptance.apk` 与最终哈希表为准 |
| 模拟器 GPU | Android Studio 默认 `hw.gpu.mode=auto` 可能导致 Unity 黑屏 | 手动验收用 `-gpu swiftshader_indirect`；生产 runtime 已按该方式取证 |
| 单游戏覆盖 | 只验证 `gomoku` / STRATEGY / LANDSCAPE | 不宣称全品类；`puzzle` 等竖屏/其它品类列入后续 |
| 证据文本修正 | Phase 4 验收发现 `reports/03` 旧 APK SHA/导出体积、`production-result`/manifest 旧 `exportProjectBytes` | 已改为最终值并同步 `SHA256SUMS`/`run-summary`；交付 ZIP/bundle/APK 字节未变 |
| 独立校验器限制 | `prep/unity-phase4/verify_delivery.py` 是 Phase 4 一次性脚本，未按产品级校验器硬化 | 已知限制见 `prep/unity-phase4/phase4-report.md` §10.6；复用前需补路径 containment、外层重名/符号链接、零字节必需项与 production-result 状态检查 |
| 回退 | Phase 5 只改文档，不改生产代码/模板/交付物 | 文档可 git revert；Phase 4 交付产物不受影响 |

## 六、后续

1. **Phase 6**：Unity 6000.3.x LTS 版本条目与 fixture；不改架构。
2. 评估把 launcher activity 重注入与 Strip Engine Code 处理上收公共 Editor 骨架/模板；
   需独立变更、回归与新的 Unity 试点。
3. 按需第二个游戏/竖屏品类试点（如 `puzzle`），验证 Portrait 与其它品类。
4. 用户按 [`prep/unity-phase4/manual-acceptance.md`](../prep/unity-phase4/manual-acceptance.md)
   完成内容验收；如有问题按 Phase 4 报告的失败分级处理。

## 七、证据路径

| 证据 | 路径 |
|---|---|
| Phase 0 环境门 | `prep/unity-phase0/` |
| Phase 3 空工程 | [`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md) |
| Phase 4 试点 | [`prep/unity-phase4/phase4-report.md`](../prep/unity-phase4/phase4-report.md) |
| Phase 4 任务 | `output/26-10-26/gomokujp4mo3s3kjph/` |
| Phase 4 交付 ZIP | `output/26-10-26/gomokujp4mo3s3kjph/gomokujp4mo3s3kjph-unity.zip` |
| Phase 4 验收 APK | `output/26-10-26/gomokujp4mo3s3kjph/evidence/acceptance.apk` |
| Phase 4 控制台/复查 | `prep/unity-phase4/console-checklist.json`；`prep/unity-phase4/verify-bundle-outer-d1dace.json` |
| Phase 5 证据 | `prep/unity-phase5/` |
| D26 基线 | [`docs/D26-Unity引擎接入基线.md`](../docs/D26-Unity引擎接入基线.md) v1.15 |
| 冻结约束 | [`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md) §27 |
