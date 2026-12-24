# D26 · Phase 3 Unity 公共脚本与 Editor 骨架实施方案

> **历史归档（2026-11-17）**：本文是已完成的 Phase 3 实施方案，不再作为现行规范。
> 现行基线见 [`D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md)，状态见 [`current.md`](../current.md)。

> 文档版本：v1.8（实施计划）｜日期：2026-10-26｜状态：**已完成（Step 0–7；Phase 3 通过）**
> 状态同步：2026-10-26 对齐 workspace 实际（D26 基线 v1.12、Unity pipeline v1.1.0 已完成 Step 0–7）；
> 后续状态：2026-10-27 D26 基线 v1.15、Phase 4 真实试点、Phase 5 文档回填与证据落盘修复均已完成，正式报告见
> [`reports/D26-Unity引擎接入.md`](../reports/D26-Unity引擎接入.md)；
> `package`/`verify-bundle` 已用真实空工程 Export 验证；`build-verify` 真实构建 **BUILD SUCCESSFUL**，
> 首次 `acceptance.apk` 8,096,263 B、SHA-256 `83188e…`、D11 全项通过；`verify-bundle --rebuild`
> 从全新解压目录重建 APK 8,099,155 B、SHA-256 `8735f6…`、D11 全项通过；
> `export` 已统一 build-tools 36.0.0，原 34/36 偏差关闭。
> 执行进度：2026-10-24 已完成 Step 0（决策冻结）、Step 1（pipeline 骨架 + `validate` + fixture）与
> Step 2（Editor C# + `new-project`/`test`/`export` + 空工程冒烟）；2026-10-26 完成 Step 3
> （sanitize + `package` + `verify-bundle`，真实 bundle 53.3 MB / 182.4 MB 解压 / 2212 条目，SHA 稳定）、
> Step 4（`build-verify` + D11 真实 APK + 11 个 fixture）、Step 5（`export` 统一 build-tools、
> `verify-bundle --rebuild`、空工程六步冒烟）、Step 6（SHA 回填 + preflight + 全量回归）与
> Step 7（Phase 3 报告/状态收口）；执行记录见 `current.md`、D26 §9 与
> [`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md)。
> 上位基线：[`docs/D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md) v1.12（历史；当前 v1.15）
> 冻结约束：[`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md) §27
> 原始需求来自外部文件 `unity-android-export-guide.md`。查当前生产要求见仓库内的 [Unity 交付合同](contracts/d43-2/交付合同-unity.md)。
> 适用范围：D26 Phase 3（Unity 公共脚本 + Editor 生产骨架 + fixture 测试 + 空工程端到端冒烟）
> 说明：本文件是执行计划，不替代 D26 基线。实施中如发现必须偏离，先更新 D26 基线到当前版本（当时 v1.12；现 v1.15），再改代码。
> 2026-10-26 合同修订：D11 minSdk 23→24（Play automatic protection 要求）；Unity pipeline v1.1.0。文中 Phase 0/Step 4 实测记录（23）为修订前历史值，不追溯。

---

## 1. 目标与结论

### 1.1 一句话目标

把 Unity 从“**可调度**”做到“**可执行、可校验、可复验**”：

- 有统一的 `pipeline/unity_android_pipeline.py`，六个生产命令全部可用；
- 有可编译、可批量执行的 Unity Editor 骨架；
- 有合成 fixture 单测，以及一次真实空工程的六步端到端冒烟；
- `unity_pipeline.sha256` 回填后，`preflight --engine unity` 的 pipeline 合同项全绿；
- Cocos 全部行为与文件保持零回归。

### 1.2 完成后的准确表述（Phase 3 全部完成后）

**可以宣称：**

> Unity 公共脚本与 Editor 骨架已可执行、可校验；空工程可以从源码导出 Export Project，用 Unity 自带 Gradle 构建验收 APK，打成 `bundle.zip`，并从全新解压目录复验/重建。

**不可以宣称：**

> Unity 游戏生产端到端通过。

真实游戏、游戏代码、AVD 安装运行、截图录屏、外层 `<任务编号>-unity.zip`、`manifest.json`、五张商店图仍属于 **Phase 4**。

### 1.3 为什么 Phase 3 必须单独做

Phase 2 结束时，Unity 只完成了“选择引擎、渲染模板、预检、调度”这一层；真正会改变产物的是下面这些从未运行过的代码：

- Editor C# 从未编译；
- `Unity -createProject` / `-executeMethod` 从未由公共脚本编排；
- 外部 Android SDK 与 Unity 自带 Gradle 的组合从未验证；
- 权限合并、图标落地、绝对路径剥离、IL2CPP 工具链保留从未验证；
- `bundle.zip` 从未按 Unity 合同生成并从全新目录重建。

如果直接进入 Phase 4，第一次真实游戏生产会同时暴露 C#、Gradle、图标、权限、打包五类问题，排查成本远高于在空工程阶段逐个击破。

---

## 2. 当前基线

### 2.1 Phase 状态

| 阶段 | 状态 | 已落地内容 | 证据 |
|---|---|---|---|
| Phase 0 环境门 | ✅ 完成（2026-10-23） | Unity 2022.3.62f2 + Android Build Support、许可、空工程 Export、Gradle APK | `prep/unity-phase0/phase0-report.md`、`export-fixture.json` |
| Phase 1 引擎抽象 | ✅ 完成（2026-10-24） | `engines.py`、environment Unity 段、Unity 模板 17/92、prompt `--engine` | `tests/test_engines.py`、`tests/test_prompt.py` |
| Phase 2 调度与控制台 | ✅ 完成（2026-10-24） | dispatcher `--engine`/`engine.json`/run-summary/status/resume/env、preflight 分引擎、TUI 引擎选择/看板 | `tests/test_dispatcher.py`、`tests/test_preflight.py`、`tests/test_console_*` |
| **Phase 3 Unity 脚本** | ✅ 完成（2026-10-26，Step 0–7） | pipeline 骨架 + `validate` + fixture + Editor C# + `new-project`/`test`/`export`/`package`/`verify-bundle`/`build-verify`/`verify-bundle --rebuild`；空工程六步冒烟全绿；SHA 回填 | `prep/scratch/unity-phase3/step5/evidence/*.json`、`acceptance.apk`、`test-results/apk-badging.*`、`prep/unity-phase3/phase3-report.md`、本文件、`current.md` |
| Phase 4 真实试点 | ✅ 完成（2026-10-26） | 任务 `gomokujp4mo3s3kjph`（`gomoku`/PANEXIA）六步/AVD/外层 ZIP/两层重建/17-17 | `prep/unity-phase4/phase4-report.md` |
| Phase 5 文档回填 | ✅ 完成（2026-10-27） | decisions/docs/README/AGENTS/current/report | `reports/D26-Unity引擎接入.md` |
| Phase 6 后续 | ⏳ 待实施 | Unity 6000.3.x LTS 版本条目 | D26 §9 |

Phase 2 结束时 `preflight --engine unity` 的唯一预期失败项是：

```text
unity.pipeline.sha256 = null / unity pipeline not implemented yet (sha256=null; Phase 3)
```

Phase 3 完成后，该失败项必须转为通过；不得伪造 SHA，也不得通过改 preflight 把失败藏掉。

### 2.2 Phase 0 实测事实（Phase 3 的校准依据）

以下数据来自 `prep/unity-phase0/phase0-report.md` 与 `export-fixture.json`，Phase 3 的字段名、过滤规则、体积判断都以它为准。

| 项 | 实测值 | 对 Phase 3 的影响 |
|---|---|---|
| 空工程 Export | `BuildResult.Succeeded`，28.1 s，182,416,815 B（约 174 MB） | `package` 体积量级基线 |
| Export 顶层 | `build.gradle`、`gradle/`、`gradle.properties`、`launcher/`、`local.properties`、`settings.gradle`、`unityLibrary/` | `validate` 必需项；`local.properties` 必须剥离 |
| Gradle 版本 | AGP 7.4.2；Unity 自带 Gradle 7.5.1（launcher） | `build-verify` 固定用 launcher，不要求 `gradlew` |
| SDK | `compileSdkVersion 36`、`targetSdkVersion 36`、`minSdkVersion 23` | D11 常量 |
| ABI / 后端 | `arm64-v8a`、IL2CPP | `validate`/APK 终检 |
| 身份 | `applicationId com.linkcat.phase0probe`、`versionCode 1`、`versionName 1.0` | pipeline 需校验身份一致性 |
| `gradlew` | ❌ 不存在；只有 `gradle/wrapper/gradle-wrapper.properties` | 不要求 wrapper；用 `java -classpath <AndroidPlayer>/Tools/gradle/lib/* org.gradle.launcher.GradleMain` |
| `local.properties` | 存在，含 Unity SDK 绝对路径 | package 必须排除；build-verify 需临时注入 |
| `ndkPath` | 写在 `launcher/build.gradle` 与 `unityLibrary/build.gradle` | package 必须剔除；否则泄露制作机路径 |
| aapt2 覆盖 | `gradle.properties` 写 `android.aapt2FromMavenOverride=/Applications/Unity/...` | package 必须剔除；build-verify 临时注入本机 aapt2 |
| `jniLibs` | 仅 `libmain.so`、`libunity.so`；**没有 `libil2cpp.so`** | 导出侧不要求 `libil2cpp.so`；APK 内才检查 |
| IL2CPP 工具链 | `Il2CppOutputProject/IL2CPP/build/deploy/` 约 85 MB；`Source/il2cppOutput/` 约 53 MB | package 必须精确保留，不能误排 `build`/`Source` |
| 默认权限 | 仅 `INTERNET`；默认导出无 BILLING | 自定义 manifest 必须补 `ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE` |
| 图标 | 默认 `mipmap-mdpi/app_icon.png`（96×96）+ `mipmap-anydpi-v26/app_icon.xml` + `ic_launcher_foreground/background.png` | 五档图标是 Phase 3 必须解决的落地问题 |
| APK | 7.7 MB（8,112,449 B），Gradle 3m30s；包含 `lib/arm64-v8a/libil2cpp.so`、`libunity.so`、`libmain.so` | `build-verify` 的 D11 终检基线 |
| APK 权限 | 仅 `INTERNET`，无 BILLING | 补权限后必须恰好三条 |
| APK 资源 | 资源名被混淆（如 `res/Qu.xml`、`res/W5.png`） | 不能靠固定文件路径检查 APK 图标；需用 `aapt2 dump resources` 或尺寸/密度检查 |
| 符号链接 | 0 个 | `package` 可拒绝 symlink；`verify-bundle` 不处理 symlink |
| 上游 `/Users/` | Phase 0 导出实测 205 个 IL2CPP 文件含 Unity 官方构建机路径（`/Users/runner/`、`/Users/bokken/`、`/Users/lewurm/`） | 绝对路径扫描按“IL2CPP 子树 + 三个官方用户名前缀”白名单，不能放行整个 `/Users/` 或整个 IL2CPP 子树 |

### 2.3 当前缺口

| # | 当前缺口 | 影响 |
|---|---|---|
| 1 | ~~`verify-bundle --rebuild` 尚未实现；导出仍声明 build-tools 34.0.0~~ **已关闭（Step 5）** | `export` 统一 36.0.0；`--rebuild` 从全新目录重建并过 D11 |
| 2 | ~~`unity_pipeline.sha256 = null`~~ **已关闭（Step 6）** | 回填 `d1dace…`；`preflight --engine unity` 46/46 全绿 |
| 3 | 真实游戏生产未跑（Phase 4） | 不能宣称 Unity 端到端通过 |
| 4 | ~~build-tools 与 NDK 组合未实测裁决~~ **已关闭（Step 4/5）** | 36.0.0 + AGP 7.4.2 + Unity NDK 23.1.7779620 实测通过 |

---

## 3. 范围与边界

### 3.1 Phase 3 做什么

| # | 交付物 | 具体内容 | 验收方式 |
|---|---|---|---|
| 1 | Unity 公共脚本 | `pipeline/unity_android_pipeline.py` v1.1.0：`new-project`、`test`、`export`、`build-verify`、`package`、`verify-bundle`，另加诊断用 `validate` | fixture 单测 + 空工程冒烟 |
| 2 | Editor 生产骨架 | `LinkCatUnityPipeline.cs`（`PrepareProject` / `ExportAndroid`）、`LinkCatAssetPostprocessor.cs` | Unity 批量模式真实编译 + 导出 |
| 3 | fixture 测试 | `pipeline/test_unity_android_pipeline.py`，合成 Export 结构，不依赖 Unity | `pytest` 全绿 |
| 4 | 空工程端到端冒烟 | 严格按模板顺序跑六步；从全新解压目录 `verify-bundle --rebuild` | 六步 exit 0，APK/bundle 合同通过 |
| 5 | 环境与预检 | 回填 `unity_pipeline.sha256`；`preflight --engine unity` pipeline 项全绿 | preflight JSON |
| 6 | 文档最小回填 | `pipeline/README.md` Unity 章节、D26 v1.12、`current.md`、`prep/unity-phase3/phase3-report.md` | 文档一致 |
| 7 | 证据 | 命令、耗时、体积、SHA、badging、zip 清单、验证结论 | 写进 Phase 3 报告 |

### 3.2 Phase 3 明确不做

| 不做的事 | 归属 |
|---|---|
| 选真实游戏、执行 pi 长提示词、产出四份报告 | Phase 4 |
| 生成 `manifest.json`、正式 `icon.png`、五张 1024×500 商店图 | Phase 4 |
| 组装外层 `<任务编号>-unity.zip`、`SHA256SUMS` | Phase 4 |
| AVD/真机安装、运行截图/录屏、运行验收 | Phase 4 |
| `reports/D26-Unity引擎接入.md` 实施完成报告 | Phase 5 |
| README/AGENTS/整体设计/输出与证据布局/控制台设计的大范围同步 | Phase 5 |
| Unity 6000.3.x LTS 安装、验证、fixture | Phase 6 |
| 融合脚本、APK 融合、加密注入、服务器发布 | 非本次范围 |
| Windows/Linux 构建支持、跨平台重建承诺 | 明确不做 |
| 修改 Cocos pipeline/模板/报告名/ZIP 名/预检项/Cocos SHA | 禁止 |
| 修改 Unity 模板的六条命令参数与 17/92 占位符 | 禁止（除非先改基线并同步 prompt 测试） |
| 修改 `pi_factory/icons.py` / `posters.py` | 禁止；Unity 图标由 pipeline 负责 |
| 为 Unity 单独做 dispatcher 或控制台 | 禁止；调度层 Phase 2 已复用 |
| 把源码工程或验收 APK 放进 `bundle.zip` | 禁止 |

### 3.3 允许的最小改动

| 文件 | 允许的改动 | 约束 |
|---|---|---|
| `config/environment.json` | 只改 `unity_pipeline.sha256` | Cocos / pipeline / unity 段其余值不动 |
| `tests/test_engines.py` | 把“sha 必须为 null”的断言改为“sha 与脚本文件一致” | 不改变引擎抽象行为 |
| `pi_factory/preflight.py` | 原则上不改；仅当实测发现 Unity 分支与脚本合同不一致时做最小修复 | 不得通过改 preflight 隐藏失败 |
| `pipeline/README.md` | 增加 Unity 章节，修正“尚未实现” | 保留 Cocos 章节 |
| `docs/D26-Unity引擎接入基线.md` | 升基线版本（当前 v1.12）：Phase 3 决策、状态、开放项关闭 | 先改基线再改代码 |
| `current.md` | Phase 3 进度/完成记录 | 会话结束前更新 |

### 3.4 不可破坏的不变量

1. Cocos 模板仍是 19 个占位符 / 73 处，字节锁在 2026-10-26 minSdk 24 修订后更新。
2. Cocos 预检仍 42 项，名称与顺序不变。
3. Cocos 公共脚本 SHA/版本在 D26 范围内不变（2026-10-26 minSdk 24 修订除外），Cocos ZIP 名/报告名不变。
4. Unity 模板仍是 17 个占位符 / 92 处；六条命令签名不变。
5. D11 本地验收合同（2026-10-26 修订后）：compile/target=36、minSdk=24、权限恰好三条、无 BILLING、IL2CPP、ARM64。
6. Unity `bundle.zip` 只装 Export Project；源码、验收 APK、证据、日志、keystore 不进去。
7. 只支持本机 macOS arm64；不做跨平台承诺。
8. 不伪造测试、不伪造 SHA、不伪造“Unity 端到端通过”。

---

## 4. 交付物与文件清单

### 4.1 新增文件

| 文件 | 用途 | 预计规模 |
|---|---|---|
| `pipeline/unity_android_pipeline.py` | Unity 公共脚本 v1.1.0 | 约 1000–1300 行 |
| `pipeline/unity/editor/LinkCatUnityPipeline.cs` | `PrepareProject` / `ExportAndroid` | 约 300–450 行 |
| `pipeline/unity/editor/LinkCatAssetPostprocessor.cs` | `Assets/Resources/Art/**` Sprite 导入规则 | 约 40–80 行 |
| `pipeline/test_unity_android_pipeline.py` | 合成 fixture 单测 | 约 700–1000 行 |
| `prep/unity-phase3/phase3-report.md` | Phase 3 实施报告与证据索引 | 实施后写 |

大产物（探针工程、Export、APK、日志）放 `prep/scratch/unity-phase3/`，该目录已 gitignore，不提交。

### 4.2 修改文件

| 文件 | 变更 |
|---|---|
| `config/environment.json` | `unity_pipeline.sha256` 回填真实 SHA |
| `pipeline/README.md` | 改为双引擎说明；增加 Unity 六命令、卫生化、local.properties、图标、权限、测试说明 |
| `tests/test_engines.py` | environment 的 Unity pipeline SHA 断言改为真实文件 SHA |
| `docs/D26-Unity引擎接入基线.md` | v1.12：Phase 3 完成状态、关键裁决、开放项关闭、变更记录 |
| `current.md` | Phase 3 完成态与下一步 Phase 4 |

### 4.3 明确不改

- `pipeline/cocos_android_pipeline.py`
- `pipeline/test_cocos_android_pipeline.py`
- `templates/交付ZIP生产Prompt-v3.md`
- `templates/交付ZIP生产Prompt-v3-unity.md`
- `pi_factory/engines.py`、`prompt.py`、`dispatcher.py`
- `pi_factory/console/*`
- `pi_factory/icons.py`、`posters.py`
- `prep/unity-phase0/*`（只读校准，不改 fixture）

### 4.4 Phase 3 工作目录

```text
prep/
├── unity-phase0/                 # 只读：Phase 0 环境与导出 fixture
├── unity-phase3/
│   └── phase3-report.md          # 提交：Phase 3 报告
└── scratch/
    └── unity-phase3/             # gitignore：真实冒烟产物
        ├── probe/                # 空工程源码
        ├── evidence/
        │   ├── build-logs/
        │   ├── test-results/
        │   └── acceptance.apk
        ├── delivery-staging/
        │   └── bundle.zip
        └── verify/               # 全新解压复验目录
```

---

## 5. 命令合同

### 5.1 通用约定

| 项 | 约定 |
|---|---|
| 版本输出 | `python3 pipeline/unity_android_pipeline.py --version` → 纯文本 `1.0.0` |
| 成功输出 | stdout **一行** JSON 摘要；详细过程只进日志文件 |
| 失败输出 | stderr JSON：`{"ok": false, "command": "...", "error": "..."}`；退出码 1 |
| 用法错误 | argparse 默认退出码 2 |
| 日志 | 写入 `--log-dir`；由命令决定文件名；日志目录必须存在或由脚本创建 |
| 路径 | 一律 `Path.resolve()`；输出路径尽量拒绝落在源目录内 |
| 覆盖 | `new-project` 拒绝非空目录；`package` 默认拒绝覆盖，`--force` 才覆盖 |
| 依赖 | 只依赖 Python 标准库；不得 import `prep/` 下的工具 |
| 平台 | 只支持 macOS arm64；`sips` 仅用于图标缩放 |
| 密钥 | 绝不读取/打印 license 内容、keystore、auth 文件 |
| 可导入性 | 模块级只定义常量/函数/类；`preflight._load_pipeline_contract` 导入时不得执行命令 |

### 5.2 命令总表

| 命令 | 必需参数 | 核心行为 | 硬性检查 | 主要产物 |
|---|---|---|---|---|
| `new-project` | `--project` `--unity` `--unity-version` `--orientation` `--java-home` `--android-sdk` `--ndk-version` `--log-dir` | 校验工具链；拒绝非空工程；`Unity -createProject`；注入 Editor 脚本；添加 `com.unity.test-framework`；执行 `PrepareProject`；写结果 JSON | Unity 版本匹配；targetSdk 36 回读；minSdk 24；IL2CPP；ARM64；场景/目录存在 | 空工程、`build/unity-prepare.json`、`build/unity-editor-scripts.json`、`unity-create.log`、`unity-prepare.log` |
| `test` | `--project` `--unity` `--unity-version` `--results` `--log-dir` | `Unity -batchmode -runTests -testPlatform EditMode -testResults ...`；解析 XML | 结果 XML 存在；`total > 0`；`failed == 0`；无编译错误 | `unity-editmode.xml`、`unity-test.log` |
| `export` | `--project` `--unity` `--unity-version` `--application-id` `--app-name` `--orientation` `--version-code` `--version-name` `--output` `--java-home` `--android-sdk` `--ndk-version` `--log-dir` | 刷新 Editor 脚本；复制图标 + 写自定义 manifest；清理旧导出；执行 `ExportAndroid`；导出后规范化五档图标；`validate` 原始导出 | `ProjectVersion.txt` 匹配；identity/版本/方向；compile/target=36；min=24；ABI；IL2CPP；权限三条；无 AAB/OBB；图标五档 | `build/unity-export/`、`build/unity-export-result.json`、`unity-export.log` |
| `validate` | `--export` `--application-id` `[--app-name]` `[--version-code]` `[--version-name]` `[--mode raw|delivery]` | 只读校验 Export Project；不写文件 | 结构、Gradle 身份/SDK、jniLibs、IL2CPP、manifest、绝对路径、AAB/OBB | JSON 摘要 |
| `build-verify` | `--export` `--unity` `--unity-version` `--java-home` `--android-sdk` `--ndk-version` `--apk-output` `--log-dir` | 卫生化到临时副本；注入本机 `local.properties`/aapt2；Unity 自带 Gradle 构建 Release APK；`aapt2` 终检；APK 写证据 | D11 全项；APK 内 `libil2cpp.so`；不改原导出 | `evidence/acceptance.apk`、`evidence/test-results/apk-badging.{txt,json}`、`gradle-verify.log` |
| `package` | `--export` `--output` `[--force]` | 校验原始导出；卫生化到临时目录；校验交付态；只打 Export Project 根；校验 zip | 第一层正确；无源码/缓存/APK/keystore/日志/绝对路径；保留 IL2CPP deploy + Source；执行位保留 | `bundle.zip`、JSON 摘要（条目数/大小/SHA） |
| `verify-bundle` | `--bundle` `--application-id` `--app-name` `[--rebuild]` `[--unity]` `[--unity-version]` `[--java-home]` `[--android-sdk]` `[--ndk-version]` `[--log-dir]` | 校验 zip；全新目录解压；再 validate；`--rebuild` 时注入本机工具链再 Gradle 构建 + D11 | 不依赖原目录；解压安全；交付态完整；重建 APK 过 D11 | 解压目录（临时）、`verify-bundle.log`、JSON 摘要 |

### 5.3 命令参数细节

#### `new-project`

```bash
python3 pipeline/unity_android_pipeline.py new-project \
  --project <任务目录>/production/<slug> \
  --unity <Unity CLI> --unity-version 2022.3.62f2 \
  --orientation LANDSCAPE|PORTRAIT \
  --java-home <Unity JDK> --android-sdk <SDK> --ndk-version 23.1.7779620 \
  --log-dir <任务目录>/evidence/build-logs
```

补充规则：

- `--project` 必须是空目录或不存在；存在任何非 `.DS_Store` 内容即失败。
- `--unity` 必须是文件；执行 `-version` 的最后一行必须包含 `--unity-version`。
- `--java-home`、`--android-sdk`、NDK 目录必须存在；`--ndk-version` 必须与 NDK `source.properties` 的 `Pkg.Revision` 一致。
- 创建后写入 `Packages/manifest.json` 的 `com.unity.test-framework`（本机自带 1.1.33）。
- 不写假 `GameApp`；`GameBootstrap.cs` 调用 `GameApp.Start()`，此时工程可能短暂编译报错，这是预期瞬态。

#### `test`

```bash
python3 pipeline/unity_android_pipeline.py test \
  --project <工程> --unity <Unity CLI> --unity-version 2022.3.62f2 \
  --results <任务目录>/evidence/test-results/unity-editmode.xml \
  --log-dir <任务目录>/evidence/build-logs
```

补充规则：

- 不使用 `-quit`；Step 2b 已实测：`-runTests -testPlatform EditMode -testResults ...` 可正常生成 XML。
- 结果 XML 不存在、`total=0`、`failed>0`、`errors>0` 均失败。
- 若 XML 中出现 `result="Failed"` 的 `test-case`，即使 `failed` 计数为 0 也失败。

#### `export`

```bash
python3 pipeline/unity_android_pipeline.py export \
  --project <工程> \
  --unity <Unity CLI> --unity-version 2022.3.62f2 \
  --application-id <包名> --app-name "<英文名>" \
  --orientation LANDSCAPE|PORTRAIT \
  --version-code 1 --version-name 1.0 \
  --output <工程>/build/unity-export \
  --java-home <Unity JDK> --android-sdk <SDK> --ndk-version 23.1.7779620 \
  --log-dir <任务目录>/evidence/build-logs \
  [--icon <任务目录>/icon.png]
```

补充规则：

- `--output` 必须位于 `--project/build/` 下；默认 `<project>/build/unity-export`。
- 导出前删除旧 `build/unity-export`（仅此目录），避免旧文件合并；删除前校验解析后的绝对路径确实在 `project/build` 下。
- `--icon` 缺省时按以下顺序找：`<project>/../../icon.png` → `<project>/../icon.png` → `<project>/icon.png`；找不到即失败，提示先生成正式 icon。
- Editor 脚本每次覆盖刷新；如果项目内脚本被改过，记录差异并覆盖（项目不得修改公共 Editor 脚本）。
- 自定义 manifest 写入源码工程；图标复制到 `Assets/Editor/LinkCat/PipelineIcon.png` 并通过 `PlayerSettings` 应用；不修改导出后的 `unityLibrary/AndroidManifest.xml`。

#### `validate`

```bash
python3 pipeline/unity_android_pipeline.py validate \
  --export <工程>/build/unity-export \
  --application-id <包名> [--app-name "<英文名>"] \
  [--version-code 1] [--version-name 1.0] \
  [--mode raw|delivery]
```

- `raw`：允许 `local.properties`、`aapt2` 覆盖、`ndkPath` 存在，但记录为“交付前必须剥离”。
- `delivery`：要求三者不存在，且除“IL2CPP 子树内 Unity 官方构建机前缀”白名单外无制作机绝对路径。
- `package` 内部先 `raw` 再 `delivery`；`verify-bundle` 用 `delivery`。

#### `build-verify`

```bash
python3 pipeline/unity_android_pipeline.py build-verify \
  --export <工程>/build/unity-export \
  --unity <Unity CLI> --unity-version 2022.3.62f2 \
  --java-home <Unity JDK> --android-sdk <SDK> --ndk-version 23.1.7779620 \
  --apk-output <任务目录>/evidence/acceptance.apk \
  --log-dir <任务目录>/evidence/build-logs
```

补充规则：

- 从 `--unity` 推导 `<editor-root>/PlaybackEngines/AndroidPlayer`，再取 `Tools/gradle/lib`。
- build-tools 优先选 `36.0.0` / 任意 `36.x`；见 §6.2。
- NDK 优先 Unity 自带 `<AndroidPlayer>/NDK`（版本必须匹配），否则 `<SDK>/ndk/<version>`。
- 临时副本注入 `local.properties`（`sdk.dir`、`ndk.dir`）与 `android.aapt2FromMavenOverride`；这两者只存在于临时目录，不进入交付包。
- 绝不修改 `--export` 原目录；构建前后记录目录哈希做对比。
- APK 输出用临时文件 + `os.replace` 原子替换。

#### `package`

```bash
python3 pipeline/unity_android_pipeline.py package \
  --export <工程>/build/unity-export \
  --output <任务目录>/delivery-staging/bundle.zip \
  [--force]
```

补充规则：

- 模板不传 `--application-id`，因此 `package` 不校验“外部期望包名”，只校验导出内部一致性：
  `launcher/build.gradle` 的 `applicationId` 与两个模块的 `versionCode/versionName` 一致；
  最终外部期望包名由 `verify-bundle --application-id` 校验。
- 默认拒绝覆盖已存在文件；`--force` 才原子替换。
- 输出不得位于 `--export` 内。
- 卫生化在临时目录完成；zipalign 不适用，使用 `zipfile.ZIP_DEFLATED`。
- 保留可执行位（`il2cpp`、`bee_backend`）；不写 symlink。

#### `verify-bundle`

```bash
python3 pipeline/unity_android_pipeline.py verify-bundle \
  --bundle <任务目录>/delivery-staging/bundle.zip \
  --application-id <包名> --app-name "<英文名>" \
  [--rebuild] \
  [--unity <Unity CLI> --unity-version 2022.3.62f2 \
   --java-home <Unity JDK> --android-sdk <SDK> --ndk-version 23.1.7779620 \
   --log-dir <任务目录>/evidence/build-logs]
```

补充规则：

- `--rebuild` 缺任一工具链参数即失败，不得静默跳过。
- 解压到 `tempfile.mkdtemp()` 的全新目录；不读取原导出目录。
- 解压拒绝绝对路径、`..`、反斜杠、symlink。
- 重建时同样注入临时 `local.properties` 和 aapt2 覆盖；不修改解压目录作为交付内容（临时目录用完即删）。

### 5.4 机器可读摘要

成功示例：

```json
{
  "ok": true,
  "command": "build-verify",
  "pipelineVersion": "1.0.0",
  "apk": "/.../evidence/acceptance.apk",
  "apkSha256": "...",
  "apkSizeBytes": 8112449,
  "package": "com.example.game",
  "versionCode": 1,
  "versionName": "1.0",
  "compileSdk": 36,
  "targetSdk": 36,
  "minSdk": 24,
  "permissions": [
    "android.permission.INTERNET",
    "android.permission.ACCESS_NETWORK_STATE",
    "android.permission.ACCESS_WIFI_STATE"
  ],
  "nativeCode": "arm64-v8a",
  "libil2cpp": true,
  "billing": false,
  "log": "/.../evidence/build-logs/gradle-verify.log"
}
```

失败示例：

```json
{
  "ok": false,
  "command": "package",
  "pipelineVersion": "1.0.0",
  "error": "bundle.zip 包含禁止项：local.properties"
}
```

要求：

- stdout 只有一行 JSON；不要混入进度条/彩色控制字符。
- 错误信息必须可操作：指出文件、期望值、实际值。
- 日志中不得出现 license 内容、keystore 密码、provider 密钥。

### 5.5 工具链推导

| 项 | 来源 | 失败处理 |
|---|---|---|
| Unity CLI | `--unity` | 不存在/不可执行 → 失败 |
| Unity 版本 | `Unity -version` 最后一行 + `ProjectSettings/ProjectVersion.txt` | 不匹配 → 失败，不静默升级 |
| AndroidPlayer | `<unity>` 上溯到编辑器根，再拼 `PlaybackEngines/AndroidPlayer` | 不存在 → 失败，提示安装 Android Build Support |
| Gradle lib | `<AndroidPlayer>/Tools/gradle/lib` | 不存在 → 失败，不下载 Gradle |
| Gradle 版本 | 目录内 `gradle-launcher-*.jar` | 非 7.5.1 时记录实际值；不做版本替换 |
| JDK | `--java-home` | 非 JDK 11 / 无 `bin/java` → 失败 |
| Android SDK | `--android-sdk` | platform 36 缺失 → 失败 |
| build-tools | `<SDK>/build-tools/` 优先 36.x | 无 36.x 时见 §6.2 回退 |
| aapt2 | 选中的 build-tools 下 `aapt2` | 不存在 → 失败 |
| NDK | Unity `<AndroidPlayer>/NDK`，否则 `<SDK>/ndk/<version>` | 版本不匹配 → 失败 |
| license | `environment.json` 的 `license_file`（preflight 已查） | pipeline 只做存在性检查，不读内容 |

### 5.6 Editor 脚本合同

#### `LinkCat.UnityPipeline.LinkCatUnityPipeline.PrepareProject`

参数：

```text
-projectPath <工程> -batchmode -quit \
-executeMethod LinkCat.UnityPipeline.LinkCatUnityPipeline.PrepareProject \
-orientation LANDSCAPE|PORTRAIT \
-resultPath build/unity-prepare.json \
-logFile <log>
```

职责：

- 切换 Android Build Target；
- 2D 模式；
- 方向：LANDSCAPE → `LandscapeLeft`，PORTRAIT → `Portrait`；关闭自动旋转；
- `targetSdkVersion = 36` 并回读；`minSdkVersion = 24`；
- `ScriptingImplementation.IL2CPP`；`AndroidArchitecture.ARM64`；
- 关闭 AAB / split / expansion files / custom keystore；
- 创建 `Assets/Scenes/Main.unity`（空场景），加入 Build Settings；
- 创建 `Assets/Scripts`、`Assets/Resources/Art|Audio|Fonts`、`Assets/Tests/EditMode`；
- 写 `Assets/Scripts/GameBootstrap.cs`（`[RuntimeInitializeOnLoadMethod]`，只调用 `GameApp.Start()`）；
- 写结果 JSON；失败退出 1。

结果 JSON 至少包含：

```json
{
  "ok": true,
  "unityVersion": "2022.3.62f2",
  "targetSdkRequested": 36,
  "targetSdkInEditor": 36,
  "targetSdkMismatch": false,
  "minSdkInEditor": 24,
  "scriptingBackend": "IL2CPP",
  "architectures": "ARM64",
  "orientation": "LANDSCAPE",
  "scene": "Assets/Scenes/Main.unity"
}
```

#### `LinkCat.UnityPipeline.LinkCatUnityPipeline.ExportAndroid`

参数：

```text
-projectPath <工程> -batchmode -quit \
-executeMethod LinkCat.UnityPipeline.LinkCatUnityPipeline.ExportAndroid \
-packageId <包名> -appName "<英文名>" \
-versionName 1.0 -versionCode 1 \
-orientation LANDSCAPE|PORTRAIT \
-exportPath build/unity-export \
-resultPath build/unity-export-result.json \
-logFile <log>
```

职责：

- 设置 `applicationIdentifier`、`productName`、`bundleVersion`、`Android.bundleVersionCode`；
- 设置 targetSdk 36 / minSdk 24 / IL2CPP / ARM64 / 方向；
- `EditorUserBuildSettings.buildAppBundle = false`；
- `EditorUserBuildSettings.exportAsGoogleAndroidProject = true`；
- `BuildPipeline.BuildPlayer`，`BuildOptions.None`；
- 不生成 APK/AAB；
- 结果 JSON 记录 `BuildResult`、输出路径、大小、身份、targetSdk 回读、orientation、scenes；
- 失败退出 1。

#### `LinkCat.UnityPipeline.LinkCatAssetPostprocessor`

- 仅处理 `Assets/Resources/Art/` 下纹理；
- `textureType = Sprite`；
- `mipmapEnabled = false`；
- `textureCompression = Uncompressed`；
- `spriteImportMode = Single`；
- `alphaIsTransparency = true`（保留 alpha 的素材）；
- 不改非 Art 目录、不改场景/prefab。

---

## 6. 关键设计裁决

### 6.1 导出卫生化与 `local.properties`

**裁决（建议，Step 3 落地）：**

`package` 对交付内容执行以下卫生化：

1. 删除 `local.properties`；
2. 删除 `gradle.properties` 中 `android.aapt2FromMavenOverride=...` 行；
3. 删除 `launcher/build.gradle` 与 `unityLibrary/build.gradle` 中 `ndkPath "..."` 行；
4. 不删除、不改写导出的 `unityLibrary/AndroidManifest.xml`；
5. 不删除 IL2CPP 的 `build/deploy` 与 `Source/il2cppOutput`。

**为什么必须补齐而不是只删：**

Phase 0 导出的 `unityLibrary/build.gradle` 中有：

```groovy
def getSdkDir() {
    Properties local = new Properties()
    local.load(new FileInputStream("${rootDir}/local.properties"))
    return local.getProperty('sdk.dir')
}
```

它会在 IL2CPP 构建任务中被调用。交付包删除 `local.properties` 后，构建方必须自行提供；本系统的 `build-verify` / `verify-bundle --rebuild` 在临时副本注入：

```properties
sdk.dir=<本机 SDK>
ndk.dir=<本机 NDK>
```

并在 `gradle.properties` 临时补回 aapt2 覆盖。这样既保证交付包无制作机路径，又能证明“交付内容 + 本机工具链”可重建。

**验证：**

- `validate --mode delivery` 无 `local.properties`、无 aapt2 覆盖、无 `ndkPath`；
- 除 IL2CPP 上游官方构建机前缀白名单外，扫描不到 `/Users/`、`/Applications/`；
- `verify-bundle --rebuild` 在注入本机路径后构建成功。

**备选：**

若构建方明确要求保留 `local.properties` 模板，则改为写一个不含真实路径的 `local.properties.example`；但当前不采用，避免新增交付文件改变第一层结构。

### 6.2 build-tools 与 Gradle 兼容

**事实：**

- 导出 Gradle 写 `buildToolsVersion '34.0.0'`；
- 外部 SDK（`/Users/openclaw/Library/Android/sdk`）只有 35.0.0 / 36.0.0 / 36.1.0 / 37.0.0，**没有 34.0.0**；
- Unity 自带 SDK 有 34.0.0；
- 模板把外部 SDK 传给 `export`/`build-verify`。

**裁决（建议）：**

1. `export` 从 `--android-sdk` 探测可用 build-tools，优先 `36.0.0`，其次任意 `36.x`；
2. 将导出工程两个 `build.gradle` 的 `buildToolsVersion` 统一改写为选中版本；
3. `build-verify` 使用同一版本，并把 `aapt2` 覆盖指向该版本；
4. 若 `36.x` 与 AGP 7.4.2 实测不兼容，回退 `34.0.0` + Unity 自带 SDK，并记录偏差；
5. 不允许“交付写 34、验证用 36”而不记录；所有实际使用版本写入 summary/报告。

**验证：**

- 空工程 Gradle 构建成功；
- badging 的 compile/target/min 正确；
- 报告记录 AGP/Gradle/build-tools/JDK/NDK 实际组合。

### 6.3 图标与 adaptive icon

**事实：**

- Phase 0 默认导出只有 `mipmap-mdpi/app_icon.png`（96×96）；
- 同时有 `mipmap-anydpi-v26/app_icon.xml`、`app_icon_round.xml`、`ic_launcher_foreground/background.png`；
- APK 资源名会被混淆（`res/Qu.xml`），不能按固定路径找 APK 图标；
- 模板要求五档 `mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/app_icon.png`，尺寸 48/72/96/144/192。

**Step 2b 实测裁决（已闭环）：**

1. **机制 A 失败**：Unity 2022.3 对 `Assets/Plugins/Android/res` 直接报
   `OBSOLETE - Providing Android resources in Assets/Plugins/Android/res was removed`，
   BuildPlayer 失败；该目录不可再使用。
2. **实际采用 B + C**：
   - `export` 把正式 `icon.png` 复制到 `Assets/Editor/LinkCat/PipelineIcon.png`；
   - Editor `ExportAndroid` 用 `PlayerSettings.SetIconsForTargetGroup(BuildTargetGroup.Android, ...)`
     应用到源码工程（`m_Icons` 持久化）；
   - Unity 导出后，pipeline 在 `launcher/src/main/res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/app_icon.png`
     幂等写入五档（48/72/96/144/192），并移除 `mipmap-anydpi-v26/app_icon*.xml`，强制 Android 使用
     本次 PNG；
   - `--icon` 缺省按 §5.3 的约定查找。
3. 空工程实测：五档尺寸全部正确，adaptive XML 已移除，源码 `m_Icons` 已指向 `PipelineIcon.png`。

**选择标准（已验证）：**

- 导出目录有五档 `app_icon.png` 且尺寸正确；
- 源码工程 `m_Icons` 有图标引用；
- 不产生重复资源/合并冲突；
- 不改模板六条命令签名。

**不做：**

- 不改 `pi_factory/icons.py`；
- 不在 Phase 3 做像素级同源校验（Phase 4 人工/检查器复核）；
- 不把 adaptive icon 的默认 Unity 图标当作通过。

### 6.4 权限与自定义 manifest

**裁决：**

`export` 在源码工程写：

```text
Assets/Plugins/Android/AndroidManifest.xml
```

内容至少包含：

```xml
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
          xmlns:tools="http://schemas.android.com/tools">
  <uses-permission android:name="android.permission.INTERNET"/>
  <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE"/>
  <uses-permission android:name="android.permission.ACCESS_WIFI_STATE"/>
  <uses-permission android:name="com.android.vending.BILLING" tools:node="remove"/>
</manifest>
```

**规则：**

- 不修改导出的 `unityLibrary/AndroidManifest.xml`；
- `validate` 取 `launcher` + `unityLibrary` 两个 manifest 的并集，要求恰好三条权限、无 BILLING；
- APK 最终以 `aapt2 dump badging` 的权限集合为准；
- 若自定义 manifest 导致合并异常，优先修正 manifest 结构，不删除/改写导出的库清单。

### 6.5 `test` 的质量门

**裁决：**

- 结果 XML 必须存在；
- `total > 0`；
- `failed == 0`、`errors == 0`；
- 存在 `result="Failed"` 的 test-case 即失败；
- 失败时保留 `unity-test.log` 的尾部，便于定位编译错误/测试异常。

**不采用：**

- 不注入“1+1=2”之类的假测试到公共脚本；
- 不在 `test` 里把零测试当通过。

空工程冒烟时，由测试夹具临时写入最小 `GameApp` 和一个测试，属于冒烟工具，不属于 pipeline 产物。

### 6.6 `validate` 的定位

- 只读，不写工程；
- 是 `package`/`verify-bundle` 的内部校验器，也暴露为 CLI 诊断命令；
- 模板六步不增加 `validate`；
- `raw` 模式允许已知的三类制作机路径，`delivery` 模式不允许；
- 外部期望包名可选：`package` 只做导出内部一致性校验，`verify-bundle --application-id` 做最终外部期望校验；
- 错误信息要指出具体文件/字段/期望值/实际值。

### 6.7 幂等、清理与覆盖

| 命令 | 规则 |
|---|---|
| `new-project` | 目标目录存在非 `.DS_Store` 内容 → 失败；不自动删除 |
| `export` | 只清理 `<project>/build/unity-export`；清理前校验路径；不触碰源码/Assets |
| `build-verify` | 只写临时目录与 `--apk-output`；不改原导出 |
| `package` | 默认拒绝覆盖；`--force` 原子替换；输出不得在导出目录内 |
| `verify-bundle` | 只写临时目录；`--rebuild` 不在解压目录留下交付外文件 |
| SHA/环境 | 代码冻结后才回填 |

### 6.8 SHA 回填时机

1. 所有 pipeline/Editor/测试/README 改动完成；
2. 跑完 fixture + 空工程冒烟 + preflight + Cocos 回归；
3. 计算 `pipeline/unity_android_pipeline.py` 的 SHA-256；
4. 写入 `config/environment.json`；
5. 更新 `tests/test_engines.py` 断言；
6. 再跑一次 preflight；
7. 此后任何脚本改动都必须重算 SHA，并重跑 preflight。

### 6.9 `GameBootstrap` 的瞬态编译状态

- `new-project` 写 `GameBootstrap.cs`，它引用 `GameApp.Start()`；
- 此时 pi 还没写 `GameApp`，工程可能短暂编译报错；
- pipeline 不写假 `GameApp` 桩，避免“空游戏也能构建”的假通过；
- 空工程冒烟由夹具临时补最小 `GameApp` 和一个 EditMode 测试；
- 生产由 pi 写真实 `GameApp` 后再 `test`/`export`；
- 若 `test` 因缺少 `GameApp` 编译失败，错误必须清晰指回“先实现 GameApp”，不得吞掉。

---

## 7. 数据流与证据

### 7.1 新建工程

```text
new-project
  → 校验 Unity/JDK/SDK/NDK/版本
  → 拒绝非空目录
  → Unity -createProject
  → 注入 LinkCatUnityPipeline.cs / LinkCatAssetPostprocessor.cs
  → 写 Packages/manifest.json（test-framework）
  → Unity -executeMethod PrepareProject
  → 写 build/unity-prepare.json + build/unity-editor-scripts.json
  → 校验场景/目录/targetSdk 回读
  → 输出 JSON 摘要
```

### 7.2 导出

```text
export
  → 校验 ProjectVersion / 工程结构
  → 刷新 Editor 脚本并记录 SHA
  → 写 Assets/Plugins/Android/AndroidManifest.xml
  → 复制 icon 到 Assets/Editor/LinkCat/PipelineIcon.png（不再写 Assets/Plugins/Android/res）
  → 清理 build/unity-export
  → Unity -executeMethod ExportAndroid
  → 写 build/unity-export-result.json
  → validate --mode raw
  → 输出 JSON 摘要
```

### 7.3 构建验收 APK

```text
build-verify
  → 校验导出 + 工具链
  → 复制到临时目录
  → 卫生化 + 注入 local.properties/aapt2
  → java -classpath <gradle-lib>/* org.gradle.launcher.GradleMain assembleRelease
  → 定位唯一 APK
  → aapt2 dump badging + APK zip 检查
  → 断言 D11 / identity / libil2cpp
  → 写 evidence/acceptance.apk + badging 摘要
  → 输出 JSON 摘要
```

### 7.4 打包与复验

```text
package
  → validate raw
  → sanitize 到临时目录
  → validate delivery
  → zip（保留执行位，过滤缓存/源码/APK/绝对路径）
  → validate_bundle
  → 输出 bundle.zip

verify-bundle
  → 校验 zip 路径安全
  → 解压到全新临时目录
  → validate delivery
  → --rebuild：注入本机路径 → Gradle → APK → D11
  → 输出 JSON 摘要
```

### 7.5 证据路径

| 路径 | 生产者 | 是否进 ZIP |
|---|---|---|
| `<project>/build/unity-export/` | `export` | 否（源码工程内） |
| `<task>/delivery-staging/bundle.zip` | `package` | 是（内层包） |
| `<task>/evidence/acceptance.apk` | `build-verify` | 否 |
| `<task>/evidence/test-results/unity-editmode.xml` | `test` | 否 |
| `<task>/evidence/test-results/apk-badging.txt/json` | `build-verify` | 否 |
| `<task>/evidence/build-logs/unity-create.log` | `new-project` | 否 |
| `<task>/evidence/build-logs/unity-prepare.log` | `new-project` | 否 |
| `<task>/evidence/build-logs/unity-test.log` | `test` | 否 |
| `<task>/evidence/build-logs/unity-export.log` | `export` | 否 |
| `<task>/evidence/build-logs/gradle-verify.log` | `build-verify` | 否 |
| `<task>/evidence/build-logs/verify-bundle.log` | `verify-bundle` | 否 |

---

## 8. 实施步骤

> 时间均为“有效工作量”，不含 Gradle/Unity 等待；Step 5 的等待另计。

### Step 0 — 冻结 Phase 3 合同（0.5–1 h）

**目标**：先把会返工的设计点写进基线，再写代码。

**动作**

1. 更新 `docs/D26-Unity引擎接入基线.md` 到 v1.5（Step 0 当时目标；最终 v1.12）：
   - 状态/阶段表：Phase 3 进入实施；
   - §6.1：增加 `validate` 诊断命令；
   - §6.8：写入卫生化、build-tools、图标、test 门槛、JSON 摘要；
   - §7.2/§7.5：写清 `local.properties` 由构建方/复验方提供、build-tools 版本；
   - §9：Phase 3 退出条件与证据；
   - §11：关闭 Phase 0 遗留的 3 个 Phase 3 待决项；
   - 变更记录 v1.5（最终 v1.12）。
2. 确认不改 Unity 模板六条命令签名。
3. 把本文件列为 Phase 3 执行依据。

**产物**：D26 v1.5（最终 v1.12）。

**验证**：D26 的决策与模板参数无冲突；`git diff docs/D26...` 只包含计划内变更。

**退出条件**：本文件 §6 的裁决已写入 D26，或明确标注“Step 2b/4 实测后裁决”。

---

### Step 1 — Pipeline 骨架、常量与 `validate`（2–3 h）

**目标**：先建立可被 preflight 导入、可被 fixture 测试的骨架。

**动作**

1. 新建 `pipeline/unity_android_pipeline.py`：
   - 常量：`PIPELINE_VERSION="1.1.0"`、`COMPILE_SDK_VERSION="36"`、`TARGET_SDK_VERSION="36"`、`MIN_SDK_VERSION=24`、`ALLOWED_PERMISSIONS` 三条；
   - `PipelineError`、`run()`、`sha256_file()`、`json_summary()`、`require_outside()`、`ensure_toolchain()`；
   - argparse 七个子命令；
   - `validate_export(path, identity, mode)`；
   - `parse_gradle_identity()`、`parse_manifest_permissions()`、`scan_absolute_paths()`。
2. 新建 `pipeline/test_unity_android_pipeline.py`：
   - 合成最小 Export fixture；
   - 覆盖 validate 通过/缺项/身份不符/SDK 不符/ABI 不符/`libil2cpp.so` 误入/BILLING/绝对路径。
3. 用 Phase 0 `export-fixture.json` 和 `inspect_export.py` 校准字段名与路径，但不 import prep 工具。

**产物**：脚本骨架、fixture 测试。

**验证**

```bash
python3 pipeline/unity_android_pipeline.py --version
python3 -m pytest pipeline/test_unity_android_pipeline.py -q
python3 -c "from pi_factory.preflight import _load_pipeline_contract; ..."
```

**退出条件**：

- `--version` 输出 `1.0.0`；
- `validate` fixture 全绿；
- preflight 可导入模块并读到四个合同常量；
- 模块只依赖标准库。

---

### Step 2 — Editor 脚本 + `new-project` / `test` / `export`（4–6 h）

**目标**：让 Unity 真正能建工程、跑测试、导出 Export Project。

**动作**

1. 写 `LinkCatUnityPipeline.cs`：
   - `PrepareProject`；
   - `ExportAndroid`；
   - 参数解析（缺值报错，不静默回退）；
   - 结果 JSON；
   - 失败 `EditorApplication.Exit(1)`。
2. 写 `LinkCatAssetPostprocessor.cs`。
3. 实现 `new-project`：
   - 工具链校验；
   - 拒绝非空；
   - `-createProject`；
   - 注入 C#；
   - 添加 `com.unity.test-framework`；
   - 执行 `PrepareProject`；
   - 校验结果 JSON。
4. 实现 `test`：
   - 调用 Unity Test Framework；
   - 解析 XML；
   - 零测试/失败均失败。
5. 实现 `export`：
   - 刷新脚本；
   - 写 manifest；
   - 复制图标并通过 PlayerSettings 应用；导出后写五档 app_icon；
   - 清理旧导出；
   - 执行 `ExportAndroid`；
   - `validate raw`。
6. **Step 2b 空工程编译冒烟**：
   - 在 `prep/scratch/unity-phase3/probe/` 建空工程；
   - 临时补最小 `GameApp` 和一个 EditMode 测试；
   - 跑 `new-project` → `test` → `export`；
   - 检查日志无 C# 编译错误、targetSdk 回读 36、权限三条、图标机制结果。

**产物**：C# 脚本、三个命令、空工程导出。

**验证**

```bash
python3 pipeline/unity_android_pipeline.py new-project \
  --project prep/scratch/unity-phase3/probe \
  --unity "/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/MacOS/Unity" \
  --unity-version 2022.3.62f2 --orientation LANDSCAPE \
  --java-home "/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/OpenJDK" \
  --android-sdk "/Users/openclaw/Library/Android/sdk" \
  --ndk-version 23.1.7779620 \
  --log-dir prep/scratch/unity-phase3/evidence/build-logs

python3 pipeline/unity_android_pipeline.py test ...
python3 pipeline/unity_android_pipeline.py export ...
```

**退出条件**：

- `new-project` exit 0，`ProjectVersion.txt` 正确；
- `test` 在临时测试下通过；
- `export` 生成完整 Export Project；
- 导出权限并集恰好三条；
- 图标五档机制已确定（`PlayerSettings` + 导出后五档规范化，adaptive XML 已移除）；
- 无 C# 编译错误。

---

### Step 3 — 卫生化 + `package` + `verify-bundle`（3–4 h）

**状态：✅ 已完成（2026-10-26）。** 实现 `sanitize_export`/`write_bundle`/`validate_bundle`/`extract_bundle`
与 `package`/`verify-bundle`（Step 3 当时不含 `--rebuild`，该命令在 Step 5 补齐）；真实空工程 Export
打包为 53,300,868 B（解压 182,392,302 B、2212 文件），SHA-256
`8595058ca0c11881f097a03cbe0d3c43d89dd894f2c6c79f08ecb97f9a4f22ce`，连续打包 SHA 稳定；
`verify-bundle` 从全新临时目录解压并通过 delivery 校验。Step 5 统一 build-tools 36.0.0 后当前包为
53,300,862 B、SHA `1b9249…`。证据见 `prep/scratch/unity-phase3/evidence/bundle-{package,verify}-hardened.json`、
`prep/scratch/unity-phase3/step5/`、`bundle-scan.json`、`bundle-listing.txt`、`export-digest-{before,after}.txt`。

**目标**：打出符合 D26 §7.2 的 `bundle.zip`，并能从全新目录复验。

**动作**

1. 实现 `sanitize_export(src, dst)`：
   - 删除 `local.properties`；
   - 删除 aapt2 覆盖行；
   - 删除 `ndkPath` 行；
   - 统一 build-tools 版本（与 Step 4 结果一致）；
   - 保留 IL2CPP deploy/Source、jniLibs、Gradle 文件。
2. 实现 `package`：
   - validate raw；
   - sanitize；
   - validate delivery；
   - zip（过滤、执行位、排序、无 symlink）；
   - `validate_bundle`。
3. 实现 `verify-bundle`：
   - 安全解压；
   - validate delivery；
   - `--rebuild` 参数校验与临时注入。
4. 单测覆盖过滤/结构/执行位/覆盖/损坏 zip/绝对路径。

**产物**：`bundle.zip`、package/verify fixture。

**验证**

```bash
python3 pipeline/unity_android_pipeline.py package \
  --export prep/scratch/unity-phase3/probe/build/unity-export \
  --output prep/scratch/unity-phase3/delivery-staging/bundle.zip

python3 pipeline/unity_android_pipeline.py verify-bundle \
  --bundle prep/scratch/unity-phase3/delivery-staging/bundle.zip \
  --application-id ... --app-name ...
```

**退出条件**：

- 第一层是 `launcher/`、`unityLibrary/`、Gradle 文件；
- 无 `local.properties`/`aapt2`/`ndkPath`/`build/`/`Assets`/APK/keystore；
- 保留 `IL2CPP/build/deploy/` 与 `Source/il2cppOutput/`；
- `il2cpp`/`bee_backend` 执行位保留；
- 体积 100–200 MB 量级（实测解压 182.4 MB、zip 53.3 MB）；
- 解压复验通过（暂不 rebuild）。

---

### Step 4 — `build-verify` + D11 终检（3–4 h）

**状态：✅ 已完成（2026-10-26）。** 已实现临时副本卫生化、`local.properties`/aapt2 注入、
Unity 自带 Gradle 7.5.1 launcher 构建、APK 定位、`aapt2 dump badging` 解析与 D11 断言、原导出哈希不变、
APK/badging 证据写出；`pipeline/test_unity_android_pipeline.py` 新增 11 个 fixture（总计 96 passed / 24 subtests）。
**Step 4 历史数据（minSdk 23）**：真实构建 **BUILD SUCCESSFUL（1m 6s）**：`acceptance.apk` 8,095,340 B、SHA-256
`49c928e10e5dfeee181bd6205fcbcf2598c91ff383ded2278df54a9af929446a`；build-tools 36.0.0 +
Unity NDK 23.1.7779620 + JDK 11.0.14.1 + Gradle 7.5.1；D11 全项通过。
偏差：导出曾声明 build-tools 34.0.0；**已在 Step 5 关闭**（`export` 统一 36.0.0，bundle/`--rebuild` 同版本通过）。

**目标**：用交付态工程真实构建 APK，并机器断言 D11。

**动作**

1. 推导 Gradle launcher；选 build-tools；选 NDK。
2. 卫生化临时副本；注入 `local.properties`、aapt2 覆盖。
3. `java -classpath <lib>/* org.gradle.launcher.GradleMain assembleRelease --no-daemon --console=plain`。
4. 定位唯一 APK；复制到 `--apk-output`。
5. `aapt2 dump badging` 解析 + `assert_apk_contract`：
   - package/version；
   - compile/target/min；
   - 权限三条、无 BILLING；
   - native-code；
   - APK zip 内 `libil2cpp.so`、`libunity.so`、`libmain.so`。
6. 可选：`aapt2 dump resources` 验证五档 `mipmap/app_icon`。
7. 写 badging 摘要；输出 JSON。
8. 单测用假 aapt2/合成 APK 覆盖通过/失败分支。

**产物**：`acceptance.apk`、badging 摘要、Gradle 日志。

**验证**

```bash
python3 pipeline/unity_android_pipeline.py build-verify \
  --export prep/scratch/unity-phase3/probe/build/unity-export \
  --unity ... --unity-version 2022.3.62f2 \
  --java-home ... --android-sdk ... --ndk-version 23.1.7779620 \
  --apk-output prep/scratch/unity-phase3/evidence/acceptance.apk \
  --log-dir prep/scratch/unity-phase3/evidence/build-logs
```

**退出条件**：

- Gradle BUILD SUCCESSFUL；
- APK 过 D11 全项；
- APK 内 `libil2cpp.so` 存在；
- 原导出目录哈希不变；
- build-tools/NDK 组合记录在报告。

---

### Step 5 — 空工程六步端到端冒烟（1.5–2 h + 构建等待）

**状态：✅ 已完成（2026-10-26）。** `export` 从 `--android-sdk` 选择 36.0.0 并统一两个模块
（rewrites=2）；`verify-bundle --rebuild` 从全新解压目录注入本机 `local.properties`/aapt2，
复用 `build_release_apk` 构建并做 D11 终检。空工程六步全部 exit 0：
`new-project` 14s / `test` 5s / `export` 21s / `build-verify` 121s / `package` 5s /
`verify-bundle --rebuild` 47s，随后 `export` 复导出 12s。bundle **53,300,862 B**、2212 条目、
解压 182,392,302 B、SHA-256 `1b9249…`；首次 APK **8,096,263 B**、SHA `83188e…`；
全新目录重建 APK **8,099,155 B**、SHA `8735f6…`，两者均过 D11；原导出移走后复验通过。
证据：`prep/scratch/unity-phase3/step5/`、[`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md)。

**目标**：证明六个命令能按模板顺序串起来，且复验不依赖源目录。

**动作**

1. 全新 scratch 目录，严格按模板顺序：
   `new-project → test → export → build-verify → package → verify-bundle --rebuild`。
2. 把 `bundle.zip` 复制到 `/tmp`；临时移走源导出目录；跑 `verify-bundle --rebuild`；恢复。
3. 从源码工程重新 `export` 一次，确认源码可再导出。
4. 记录：
   - 每步 exit code/耗时；
   - `bundle.zip` 大小/条目数/SHA；
   - APK 大小/SHA/badging；
   - zip 第一层/禁止项/执行位；
   - 原导出哈希前后对比。

**产物**：完整冒烟证据、Phase 3 报告核心数据。

**退出条件**：

- 六步全绿；
- 复验不依赖原目录；
- 源码可再导出；
- 源码/证据/APK 不进内层包；
- 无 `local.properties`/绝对路径泄漏。

---

### Step 6 — SHA 回填、预检与全量回归（1–2 h）

**状态：✅ 已完成（2026-10-26）。** `pipeline/unity_android_pipeline.py` SHA-256
`d1dace0daaf4831a7c8a38cd5ced308540c5c27fd9e2411b9185ec37f1fc78c9` 已写入
`config/environment.json`；`tests/test_engines.py` 改为“environment SHA == 脚本实际 SHA”。
登录 shell 下 `preflight --engine unity` **46/46 全绿**（`unity.pipeline.path/sha256/version/contract`
全通过）；沙箱非登录 shell 仅缺 `OPENROUTER_API_KEY`（环境变量问题）。
全量 `pytest tests pipeline/test_cocos_android_pipeline.py pipeline/test_unity_android_pipeline.py -q`
**876 passed / 35 skipped / 381 subtests**；Cocos pipeline/模板/预检项未改。

**目标**：把 Phase 3 接入现有预检/回归体系，而不是孤立脚本。

**动作**

1. 冻结代码，计算 `pipeline/unity_android_pipeline.py` SHA-256。
2. 写入 `config/environment.json` 的 `unity_pipeline.sha256`。
3. 更新 `tests/test_engines.py`：
   - 删除“sha 必须为 null”的断言；
   - 改为“environment SHA == 脚本实际 SHA”。
4. 更新 `pipeline/README.md`。
5. 跑 `preflight --engine unity`。
6. 跑全量 pytest + Cocos 回归。
7. 检查 `git diff`：
   - Cocos 模板/脚本/SHA 无变化；
   - 只改预期文件。

**产物**：environment SHA、README、测试更新、preflight 结果。

**验证**

```bash
python3 -m pi_factory.dispatcher preflight --engine unity

/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest \
  tests pipeline/test_cocos_android_pipeline.py \
  pipeline/test_unity_android_pipeline.py -q
```

**退出条件**：

- `unity.pipeline.path/sha256/version/contract` 全绿；
- 全部测试绿；
- Cocos 无回归；
- Cocos 公共脚本 SHA 未变；
- 无未预期 diff。

---

### Step 7 — Phase 3 收口（0.5–1 h）

**状态：✅ 已完成（2026-10-26）。** 已写 [`prep/unity-phase3/phase3-report.md`](../prep/unity-phase3/phase3-report.md)
（环境、fixture、六步、bundle/APK、重建、预检/回归、偏差、限制、结论）；D26 基线升 v1.12、
本文件升 v1.8；`current.md` 与 pipeline README 同步。报告明确：Phase 3 完成的是脚本/骨架/
空工程冒烟；当时真实游戏生产尚未开始（Phase 4 已于 2026-10-26 完成），不宣称 Unity 端到端通过。

**目标**：把“做过什么、证据在哪、还剩什么”写清楚，避免误报。

**动作**

1. 写 `prep/unity-phase3/phase3-report.md`：
   - 环境与版本；
   - fixture 结果；
   - 六步冒烟结果；
   - bundle/APK 摘要；
   - 已知限制；
   - Phase 4 后续（历史；已于 2026-10-26 完成，见 `prep/unity-phase4/phase4-report.md`）。
2. 更新 D26 §9：Phase 3 完成（历史步骤；Phase 4/5 已完成）。
3. 更新 `current.md`。
4. 明确写入：
   - “Phase 3 完成的是脚本/骨架/空工程冒烟”；
   - “Unity 真实游戏生产”（历史说明；Phase 4 已于 2026-10-26 完成）；
   - “不承诺融合兼容”。

**产物**：Phase 3 报告、D26/current 状态。

**退出条件**：

- 文档一致；
- `git status` 只有预期改动；
- 大产物在 gitignored scratch；
- 没有“Unity 端到端通过”的错误表述。

---

## 9. 测试计划

### 9.1 Fixture 单测覆盖

`pipeline/test_unity_android_pipeline.py` 至少覆盖：

**validate**

1. 完整最小 Export 通过；
2. 缺 `launcher/` 失败；
3. 缺 `unityLibrary/` 失败；
4. 缺 `settings.gradle`/`build.gradle`/`gradle.properties` 失败；
5. 缺 `jniLibs/arm64-v8a/libunity.so` 失败；
6. 缺 `libmain.so` 失败；
7. 存在 `libil2cpp.so` 失败（导出侧禁止假补）；
8. 缺 `Il2CppOutputProject/IL2CPP/build/deploy/il2cpp` 失败；
9. 缺 `Source/il2cppOutput/` 失败；
10. `compileSdk`/`targetSdk` < 36 失败；
11. `minSdk != 24` 失败；
12. `applicationId` 不符失败；
13. `versionCode`/`versionName` 不符失败；
14. 权限多一条/少一条失败；
15. BILLING 存在失败；
16. AAB/OBB 存在失败；
17. raw 模式允许三类路径；delivery 模式拒绝；
18. 未知绝对路径失败；
19. IL2CPP 子树内 `/Users/runner|bokken|lewurm` 通过；同一子树内 `/Users/openclaw` 失败；
20. `--app-name` 提供时 strings.xml 不符失败。

**sanitize**

21. `local.properties` 被删除；
22. aapt2 覆盖行被删除；
23. `ndkPath` 行被删除；
24. 其他 Gradle 内容保留；
25. 执行位保留；
26. `IL2CPP/build/deploy` 与 `Source/il2cppOutput` 保留。

**package**

27. 输出第一层正确；
28. 过滤 `launcher/build/`、`unityLibrary/build/`、`.gradle/`、`.idea/`、`symbols/`、`local.properties`、`.DS_Store`、APK/AAB/OBB、keystore；
29. 保留 `gradle/`、`gradlew` 不存在也合法；
30. zip 无绝对路径/`..`/反斜杠；
31. zip 含可执行位；
32. 输出在导出目录内时拒绝；
33. 已存在输出默认拒绝，`--force` 覆盖；
34. 体积下限/上限检查。

**verify-bundle**

35. 正常 bundle 通过；
36. 篡改 zip（加 `local.properties`）失败；
37. 篡改 zip（删 IL2CPP deploy）失败；
38. 不安全路径失败；
39. `--rebuild` 缺参数失败；
40. 解压后不依赖原目录（用临时目录）；
41. 解压执行位保留。

**badging / APK**

42. 解析 `sdkVersion:'24'` 与 `minSdkVersion:'24'` 两种格式；
43. 权限集合解析；
44. native-code 解析；
45. 缺少 `libil2cpp.so` 失败；
46. 多余权限失败；
47. BILLING 失败；
48. package/version 不符失败。

**CLI / mock**

49. `--version` 输出 `1.0.0`；
50. `new-project` 拒绝非空目录；
51. `new-project` Unity 版本不匹配失败；
52. `export` 输出路径不在 `project/build` 下失败；
53. `export` icon 缺失给出可操作错误；
54. `test` 零测试失败；
55. `test` failed>0 失败；
56. 子进程非零退出时保留日志尾并失败；
57. 所有命令输出单行 JSON（成功/失败）。

### 9.2 真实空工程冒烟清单

| 步骤 | 期望 | 证据 |
|---|---|---|
| `new-project` | exit 0；ProjectVersion 2022.3.62f2；targetSdk 回读 36 | `unity-create.log`、`unity-prepare.log`、`unity-prepare.json` |
| 临时 `GameApp` + 测试 | 工程可编译 | `Assets/Scripts/GameApp.cs`、`Assets/Tests/EditMode/...` |
| `test` | exit 0；XML total>0/failed=0 | `unity-editmode.xml` |
| `export` | exit 0；Export Project 完整 | `unity-export.log`、`unity-export-result.json` |
| 权限 | 恰好三条 | 两个 manifest + APK badging |
| 图标 | 五档 app_icon 尺寸 48/72/96/144/192 | 导出目录 + `aapt2 dump resources` |
| `build-verify` | exit 0；APK 过 D11 | `acceptance.apk`、`apk-badging.txt/json` |
| `package` | exit 0；第一层正确；无禁止项 | `bundle.zip`、zip listing |
| `verify-bundle` | exit 0 | `verify-bundle.log` |
| `verify-bundle --rebuild` | exit 0；APK 过 D11；不依赖源目录 | 重建日志/摘要 |
| 重新 `export` | exit 0 | 第二次导出日志 |

### 9.3 回归命令

```bash
# Unity pipeline fixture
python3 -m pytest pipeline/test_unity_android_pipeline.py -q

# 引擎/提示词/预检
python3 -m pytest tests/test_engines.py tests/test_prompt.py tests/test_preflight.py -q

# Cocos 全量
/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest \
  tests pipeline/test_cocos_android_pipeline.py -q

# Unity 预检
python3 -m pi_factory.dispatcher preflight --engine unity
```

### 9.4 必须留存的证据

- 六条命令的 exit code/耗时；
- `bundle.zip` 大小/条目数/SHA-256；
- `acceptance.apk` 大小/SHA-256/badging 摘要；
- zip 第一层清单；
- 禁止项扫描结果；
- IL2CPP 两块的条目数与执行位；
- 原导出构建前后哈希对比；
- preflight JSON；
- Cocos 回归结果。

---

## 10. 验收标准

### 10.1 D26 正式退出条件

- `package` / `validate` / `verify-bundle` 的 fixture 全绿；
- Unity pipeline 脚本 v1.1.0 可执行；
- `unity_pipeline.sha256` 回填且 preflight pipeline 项全绿。

### 10.2 Phase 3 加严门（本计划新增）

- 空工程六步全绿；
- `bundle.zip` 第一层/过滤/执行位/体积符合合同；
- `verify-bundle --rebuild` 从全新解压目录构建通过；
- APK 的 D11 全项通过；
- 源码可再导出；
- 原导出目录未被 build-verify/package 修改。

### 10.3 零回归

- Cocos 模板 19/73 不变；
- Cocos 预检 42 项不变；
- Cocos pipeline SHA/版本不变；
- Cocos 报告名/ZIP 名不变；
- Unity 模板 17/92 不变；
- 全量 pytest 绿。

### 10.4 最终检查清单

- [x] `pipeline/unity_android_pipeline.py` 存在且 `--version` = `1.1.0`
- [x] 六个生产命令 + `validate` 均有 fixture（98 passed / 24 subtests）
- [x] Editor 脚本真实编译通过
- [x] 空工程六步 `new-project → test → export → build-verify → package → verify-bundle --rebuild` 通过
- [x] `test` 质量门生效（total=1 / passed=1）
- [x] 权限恰好三条、无 BILLING
- [x] 图标五档落地（48/72/96/144/192）
- [x] `build-verify` 构建 APK 并过 D11（8,096,263 B、SHA `83188e…`）
- [x] `package` 第一层正确、无禁止项（2212 条目、53,300,862 B）
- [x] `verify-bundle --rebuild` 从全新目录通过（8,099,155 B、SHA `8735f6…`、D11 全项）
- [x] `unity_pipeline.sha256` 与文件一致（`d1dace…`）
- [x] `preflight --engine unity` pipeline 项全绿（46/46）
- [x] Cocos 全量回归绿（876 passed / 35 skipped / 381 subtests）
- [x] D26 v1.12 / current / pipeline README / Phase 3 报告已更新
- [x] 未宣称 Unity 端到端通过

---

## 11. 风险与应对

| 风险 | 触发点 | 影响 | 应对 |
|---|---|---|---|
| C# 编译/API 不兼容 | Step 2b | 无法建工程/导出 | 先空工程编译；错误日志逐条修；不把问题留到 Phase 4 |
| 图标只导出 mdpi / adaptive 仍是 Unity 默认 | Step 2b **已裁决** | 交付图标不合格 | 已改为 `PlayerSettings` + 导出后五档规范化并移除 anydpi XML；D26 v1.6 已记录 |
| 外部 SDK 无 build-tools 34.0.0 | Step 4 | Gradle 直接失败 | 优先 36.x 并统一改写；失败回退 34.0.0 + Unity SDK；记录 |
| 删 `ndkPath` 后找不到 NDK | Step 4 | IL2CPP 构建失败 | 临时 `local.properties` 注入 `ndk.dir`；版本必须匹配 |
| 权限合并不生效 | Step 2b | APK 只有 INTERNET | 自定义 manifest 结构排查；validate 检查并集；不改库清单 |
| `getSdkDir()` 依赖 local.properties | Step 4/5 | 交付包无法重建 | 复验注入本机 local.properties；README/报告写明构建方需提供 |
| 测试框架/asmdef 不可用 | Step 2b | `test` 零测试/编译失败 | 用本机自带 1.1.33；空工程临时最小测试；生产由 pi 建正式测试程序集 |
| Unity 批处理锁/许可抖动 | Step 2/4/5 | 命令失败 | 跑前确认无编辑器打开；超时/日志尾；preflight 先查许可 |
| 包体误打 `build/` 或漏 IL2CPP | Step 3 | 包过大/无法重建 | 精确白名单保留 deploy + Source；fixture 断言执行位与条目 |
| `aapt2` 输出格式差异 | Step 4 | 解析失败 | 同时支持 `sdkVersion:` 与 `minSdkVersion:`；记录 build-tools 版本 |
| 绝对路径扫描误报 | Step 3 | 无法打包 | 仅白名单 IL2CPP 子树内 `/Users/runner|bokken|lewurm`；其他 `/Users/` 一律失败 |
| SHA 回填后代码又改 | Step 6 | preflight 失败 | 最后回填；测试锁定；任何改动重算 |
| 范围蔓延到 Phase 4 | 全程 | 周期失控 | 严格按本文件 §3.2；空工程只验证构建，不验证游戏运行 |

---

## 12. 待实测裁决项

以下问题不在纸面上拍死，必须在指定步骤用真实 Unity/Gradle 结果裁决；Step 2b/3/4/5 已裁决项已回写 D26 基线。

| # | 问题 | 裁决步骤 | 通过标准 | 失败回退 |
|---|---|---|---|---|
| 1 | `Assets/Plugins/Android/res` 是否可用 | Step 2b **已裁决** | Unity 2022.3 直接拒绝；改用 `PlayerSettings` + 导出后补齐五档 | 已闭环 |
| 2 | `PlayerSettings.SetIconsForTargetGroup` 是否可用 | Step 2b **已裁决** | API 可用；源码 `m_Icons` 已写入，导出后仍补齐五档 | 已闭环 |
| 3 | adaptive icon 是否需移除 XML | Step 2b **已裁决** | 已移除 `mipmap-anydpi-v26/app_icon*.xml`，强制使用五档 PNG | 已闭环 |
| 4 | build-tools 36.x 是否兼容 AGP 7.4.2 | Step 4 **已裁决** | Gradle BUILD SUCCESSFUL（36.0.0 + AGP 7.4.2，1m 6s） | 已闭环 |
| 5 | 删除 `ndkPath` 后 `ndk.dir` 是否足够 | Step 4 **已裁决** | IL2CPP 构建成功（`ndk.dir` 指向 Unity NDK） | 已闭环 |
| 6 | 自定义 manifest 是否能合并出三条权限 | Step 2b/4 **已裁决** | 导出/库清单并集三条，BILLING 仅 remove；APK 终检三条 | 已闭环 |
| 7 | `-runTests` 是否需 `-quit` | Step 2b **已裁决** | 不加 `-quit`，XML 正常；以 XML 为准 | 已闭环 |
| 8 | 零测试行为 | Step 2b **已裁决** | pipeline 强制 `total>0`，零测试失败 | 已闭环 |
| 9 | `package` 174 MB 压缩耗时/体积 | Step 3 **已裁决** | 实测解压 182.4 MB、zip 53.3 MB、2212 条目，连续打包 SHA 一致 | 已闭环（压缩级别 6） |
| 10 | `aapt2` 36/37 的 badging 字段差异 | Step 4 **已裁决** | build-tools 36.0.0 badging 解析稳定（`minSdkVersion` 键） | 已闭环 |
| 11 | `export` 是否能把交付 bundle 统一到 36.x | Step 5 **已裁决** | 导出/复导出两个模块均为 36.0.0（rewrites=2）；bundle 内一致 | 已闭环 |
| 12 | `verify-bundle --rebuild` 是否真能不依赖原导出 | Step 5 **已裁决** | 原导出移走后从全新解压目录重建 APK 8,099,155 B 并过 D11 | 已闭环 |

---

## 13. 停止条件与回滚

### 13.1 必须停止并报告的情况

出现以下任一情况，不得继续“硬凑”，不得进入 Phase 4，不得回填假 SHA：

1. Editor C# 在 Unity 2022.3.62f2 下无法编译，且不是本计划范围内的可修问题；
2. 外部 SDK + Unity 自带 Gradle 无法构建 APK，回退方案也不可行；
3. 权限无法合并到恰好三条，或必须修改导出的 `unityLibrary/AndroidManifest.xml` 才能通过；
4. 图标无法以本次 `icon.png` 落地到导出/APK；
5. `bundle.zip` 无法在无源目录条件下重建；
6. 为通过检查需要放宽 D11/模板/预检合同。

报告必须写明：失败命令、日志路径、实际/期望值、已尝试方案、建议的基线变更。

### 13.2 回滚策略

| 场景 | 回滚 |
|---|---|
| Step 2b C# 失败 | 保留 scratch 日志；修 C#；不进入 Step 3 |
| Step 4 Gradle 失败 | 保留临时目录与日志；先试 build-tools/NDK 回退；仍失败则停止 |
| Step 5 复验失败 | 不回填 SHA；修 package/verify；重跑 |
| 发现模板参数不够 | 停止；先改 D26 + 模板 + prompt 测试，不在代码里加隐藏必填参数 |
| 发现必须改 Cocos 才能兼容 | 不允许；停止并报告 |

### 13.3 不留后患

- 不在 `output/` 里做 Phase 3 实验；
- 不覆盖 `prep/unity-phase0/` fixture；
- 不把大产物提交到 git；
- 不删除用户已有生产产物；
- 所有临时目录用 `tempfile` 或 `prep/scratch/`。

---

## 14. 参考

- [`docs/D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md)
- [`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md) §27
- [`docs/整体设计.md`](整体设计.md)
- [`docs/输出与证据布局.md`](输出与证据布局.md)
- [`docs/控制台设计.md`](控制台设计.md)
- [`templates/交付ZIP生产Prompt-v3-unity.md`](../templates/交付ZIP生产Prompt-v3-unity.md)
- [`templates/PLACEHOLDERS.md`](../templates/PLACEHOLDERS.md)
- [`pipeline/README.md`](../pipeline/README.md)
- [`prep/unity-phase0/phase0-report.md`](../prep/unity-phase0/phase0-report.md)
- [`prep/unity-phase0/export-fixture.json`](../prep/unity-phase0/export-fixture.json)
- `unity-android-export-guide.md`

---

## 附录 B：实施顺序速查

```text
Step 0  D26 v1.5 决策冻结（最终 v1.12）
Step 1  pipeline 骨架 + validate + fixture
Step 2  Editor C# + new-project/test/export
Step 2b 空工程编译冒烟（风险门）
Step 3  sanitize + package + verify-bundle
Step 4  build-verify + D11（风险门）
Step 5  六步端到端冒烟 + 全新目录 rebuild
Step 6  SHA + preflight + 全量回归
Step 7  Phase 3 报告 + D26/current 收口
```

> 实施原则：**先空工程、后真实游戏；先 fixture、后 Gradle；先单命令、后六步串联；任何一步不通就停，不带病进入 Phase 4。**
