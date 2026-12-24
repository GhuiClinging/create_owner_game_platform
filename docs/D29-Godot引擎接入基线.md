# D29 · Godot 引擎接入基线（外层包生产）

> 文档版本：v1.1（设计基线）｜日期：2026-11-18｜状态：**设计完成，未实施**
>
> **D41 Phase 0（2026-11-18）**：单机一任务不变；跨机并发按 `decisions/00` §44（Phase 3 机队控制面、Phase 4 自动化批次、Phase 5 LaunchAgent/caffeinate/运行态检查已实施（Phase 5 真实夜间验收未执行）；双机并发 Phase 6（代码已实施；真实验收未完成））；
> 同游戏每日一包已取消。
> 适用范围：pi 游戏自动生产工作流（仓库根）
> 最高依据：[`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md)（实施时新增 §29）
> 合同来源：`shell_godot` 仓库（`README.md`、`docs/README.md`、`docs/godot-android-export-guide.md`），
> 本机副本 `/Users/openclaw/Downloads/shell_godot-main/`
> 参照基线：[`docs/D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md)、[`docs/D28-Unity变体接入.md`](D28-Unity变体接入.md)

---

## 1. 结论摘要

D29 把 **Godot** 接入现有生产系统，使其与 Cocos Creator、Unity 处于同等可选地位：

- **每任务可选引擎**：TUI 新建任务时选择 Cocos / Unity / Godot；CLI `--engine godot`；默认仍为 Cocos。
- **生产系统主体不变**：dispatcher、identity、registry、design、costs、串行锁、失败自愈、成功判定、
  证据目录、商店图/图标生成流程全部复用。
- **Godot 采用混合交付**：`production/<slug>/` 保留完整 Godot 源码工程并本地构建验收 APK；
  `bundle.zip` **只装 Godot Gradle 导出工程**（`android/build/` 的内容，根目录直接是 `build.gradle`）。
- **外层 ZIP 结构不变**：`manifest.json` + `icon.png` + `screenshots/01..05.png` + `bundle.zip`；
  Godot 任务 `platform="godot"`，文件名 `<任务编号>-godot.zip`。
- **第 3 份报告按引擎命名**：`03-godot-android-build-runtime.md`。
- **Godot 版本先固定 4.7.2 stable**；导出模板同版本；配置做成版本矩阵，后续可加 4.8/5.x，不改架构。
- **融合、二层 APK、AAB、发布不在本次范围**：本任务只对外层发行 ZIP 与 Gradle 导出工程合同负责。
- **Cocos/Unity 零回归**：Cocos 模板、报告名、ZIP 名、预检项、公共脚本 SHA；Unity 全链路不变。

一句话边界：**本系统生产的是"外壳"（外层包），不是壳与游戏融合后的 APK。**

---

## 2. 背景与合同来源

### 2.1 `shell_godot` 要的输入（发行 ZIP）

`shell_console/buildpackage/start_build.sh` 接收一个发行 ZIP，交给 `shell_core` 做融合、加密与注入，
其中 Godot 平台的约定是：

```text
<游戏代号>.zip
├── manifest.json     platform 必须为 "godot"；targetPackageName 为外层包名；
│                     version 为版本基线（构建时自动递增末段）
├── icon.png          桌面图标（正方形，建议 1024×1024）
└── bundle.zip        Godot Gradle 导出工程（android/build/ 的内容）
```

`bundle.zip` 的**根目录必须直接是工程根**：`build.gradle` 在 zip 根，不允许再套 `build/`、
`android/`、`project/`。工程本体必须满足：

```text
build.gradle
config.gradle
settings.gradle
gradlew
gradle/wrapper/gradle-wrapper.properties
src/main/AndroidManifest.xml
src/main/java/com/godot/game/
libs/release/godot-lib.*.aar
res/mipmap-*/
assetPackInstallTime/
src/main/assets/            # 必须含 .pck / .sparsepck 等游戏资源
```

打包时排除 `build/`、`.gradle/`、`.idea/`、`local.properties`、`libs/debug/`、`.DS_Store`、`*.iml`；
保留 `.gdignore`、`src/main/assets/`、`libs/release/`、`res/`、`src/`。ZIP 不保留空目录，
`assetPackInstallTime/src/main/assets` 等空目录由融合侧自动补齐。

体积上限：单文件 512 MB、`bundle.zip` 解压总量 4 GB、条目数 40000。

### 2.2 构建环境（合同固定值）

| 组件 | 版本 | 说明 |
|---|---|---|
| Godot 编辑器 | **4.7.2 stable** | 只用于生产侧导出；融合侧不需要 |
| Godot 导出模板 | **4.7.2 stable** | 与编辑器严格同版本 |
| JDK | **17** | 模板 `validateJavaVersion` 强制 |
| Android SDK Platform | **android-36** | `compileSdk`/`targetSdk` 36 |
| Android Build-Tools | **36.1.0** | `aapt2` / `apksigner` |
| Android NDK | **29.0.14206865** | 精确版本，装配前预检 |
| CMake | **3.22.1** | AGP `externalNativeBuild` |
| Gradle | **8.11** | 模板自带 wrapper，无需手工安装 |
| Python | ≥ 3.10 | `shell_core` 运行时（本系统为 pi 的 conda Python） |

> **与 Godot 官方文档的差异**：Godot 4.7 文档推荐 NDK r28b（28.1.13356709），而 `shell_godot`
> 合同（来自其 `android/build/config.gradle`）要求 **29.0.14206865**。本系统以**导出模板
> 实际声明的 `ndkVersion`** 为准，Phase 0 实测确认后回填常量；不得按官方文档静默降级。

### 2.3 与现有系统 / Unity 的实质差异

| # | 维度 | Unity（D26/D28） | Godot（D29） |
|---|---|---|---|
| 1 | `bundle.zip` | Export Project（`launcher/` + `unityLibrary/`） | Gradle 工程根（`build.gradle` 在根） |
| 2 | 生产侧是否要引擎 | 要 Unity 编辑器 | **要 Godot 编辑器**（导出与模板安装都在生产侧） |
| 3 | Gradle 入口 | 无 `gradlew`，用 Unity 自带 Gradle launcher | **有 `gradlew`**，Gradle 8.11 wrapper |
| 4 | 身份注入 | `applicationIdentifier` 写入源码/导出 | **`export_*` gradle property 注入**；`namespace` 固定 `com.godot.game` |
| 5 | 图标资源名 | `app_icon.png`（五档） | Godot 模板 `res/mipmap-*`；融合侧使用 `shell_game_icon` |
| 6 | ABI | **arm64-v8a + armeabi-v7a 都必须勾（D31 起）** | **arm64-v8a + armeabi-v7a 都必须勾** |
| 7 | 测试 | Unity EditMode（test-framework） | 自包含 headless GDScript 测试（无第三方 addon） |
| 8 | 签名/版本 | 本地 Gradle Release + D11 | 导出用 Debug 模板即可；签名由融合侧处理；`version` 是基线 |
| 9 | 命名 | `<任务编号>-unity.zip` / `03-unity-*` | `<任务编号>-godot.zip` / `03-godot-*` |

### 2.4 为什么生产侧必须装 Godot 编辑器

`shell_godot` 的构建机不需要 Godot 编辑器，因为**导出发生在交付方**。在本系统里，pi 就是交付方：
必须由 pi 用 Godot 4.7.2 完成「安装安卓构建模板 → 导出一次把游戏资源写进
`android/build/src/main/assets/` → 交付工程」。跳过导出，交付的工程没有游戏内容，融合出的包会黑屏
（`shell_godot` 指南第三节第 3 步已明确记录该失败模式）。

---

## 3. 已确认决策

| 决策 | 基线取值 | 说明 |
|---|---|---|
| 引擎选择 | 每任务可选；TUI 选择；CLI `--engine godot` | 默认 `cocos`；旧任务/旧证据默认 Cocos |
| Godot 版本 | `4.7.2`（`4.7.2.stable`） | 单版本；不提供 `--godot-version` 覆盖 |
| `bundle.zip` | 只装 Godot Gradle 导出工程 | 根目录直接是 `build.gradle`、`config.gradle`、`settings.gradle` 等 |
| 源码工程 | 留在 `production/<slug>/`，不进 ZIP | `project.godot`、场景、脚本、`assets/`、`android/build/` |
| 导出暂存 | `production/<slug>/build/godot-export/` | 由 `export` 从 `android/build/` 复制并卫生化 |
| 本地验收 APK | `evidence/acceptance.apk`，不进 ZIP | Gradle wrapper 构建 + `aapt2 badging` D11 终检 |
| 包名/版本 | identity 生成；`export_presets.cfg` 写入 + 构建期 `-Pexport_*` 注入 | 融合侧覆盖幂等；`namespace` 保持 `com.godot.game` |
| ABI | `arm64-v8a` + `armeabi-v7a` | 与指南一致；本地 APK 必须两者都在 |
| Android 合同 | 本地 APK 按 D11：compile/target 36、minSdk 24、恰好三条权限、无 BILLING | 交付工程的最终权限/签名/版本由融合侧处理 |
| 外层 ZIP 名 | `<任务编号>-godot.zip` | 与 Unity 的 `-unity` 同构 |
| 第 3 份报告 | `03-godot-android-build-runtime.md` | 看板按 `engine` 解析 |
| `manifest.json` | 9 字段；`platform="godot"`；`version="1.0"` 基线 | 指南允许省略可选字段；保留 9 字段不冲突 |
| 截图 | `1024×500`，5 张 | 沿用现有海报生成/检查器 |
| Icon | `1024×1024` PNG，无透明外边距 | 写入导出工程五档 mipmap + Manifest |
| 融合/二层 APK | 不做、不承诺 | 只产外层包；二层 APK 由外部流程提供 |
| 构建平台 | 仅本机 macOS arm64 | 与 D26 一致；不做跨平台承诺 |

---

## 4. 范围

### 4.1 本次做

- 引擎抽象与配置（`engines.available` 增加 `godot`；新增 `godot`、`godot_pipeline` 段）。
- Godot 提示词模板（独立文件，Cocos/Unity 模板不动）。
- dispatcher `--engine godot`、`evidence/engine.json`、`run-summary`/`status` 引擎字段。
- preflight 分引擎检查（Godot 分支）。
- TUI 新建任务引擎选择、任务表引擎列、看板报告 3/ZIP 名解析。
- Godot 公共脚本（`pipeline/godot_android_pipeline.py`）与工程骨架。
- 证据/文档/冻结约束同步。
- Cocos 与 Unity 全量回归。

### 4.2 本次不做

- 融合脚本、二层 APK 装配、加密注入、服务器发布、AAB 生成。
- Godot 4.8/5.x 或 .NET/C# 版本的安装与验证（只留版本矩阵）。
- 自动验收、自动上传、自动清理、**单机多任务并发**、Web 界面；跨机并发按 D41 `decisions/00` §44（Phase 3 机队控制面、Phase 4 自动化批次、Phase 5 LaunchAgent/caffeinate/运行态检查已实施（Phase 5 真实夜间验收未执行）；双机并发 Phase 6（代码已实施；真实验收未完成））。
- 重写 identity/registry/design/costs/商店图/图标生成逻辑。
- Windows/Linux 构建支持、跨平台重建承诺。
- 把 Godot 源码工程塞进 `bundle.zip`。
- 为 Godot 单独做一套 dispatcher 或控制台。

---

## 5. 总体设计

### 5.1 引擎抽象

`pi_factory/engines.py` 新增 `GODOT_SPEC`（字段沿用 D26 的 `EngineSpec`）：

| 字段 | Godot |
|---|---|
| `key` / `label` | `godot` / `Godot` |
| `template_name` | `交付ZIP生产Prompt-v3-godot.md` |
| `report_names[2]` | `03-godot-android-build-runtime.md` |
| `zip_suffix` | `"-godot"` |
| `project_markers` | `project.godot`、`export_presets.cfg`、`android`、`assets` |
| `pipeline_section` | `godot_pipeline` |
| `version_field` | `("godot", "version")` |
| `versions_field` | `None`（单版本，不做版本矩阵覆盖） |
| `accepts_version_override` | `False` |
| `pipeline_sha_required` | Phase 3 前 `False`，SHA 回填后 `True` |

`KNOWN_ENGINES`、`ENGINES`、`_SHORT_LABELS`、`BUILD_LOG_GRADLE_GODOT` 同步增加。
`resolve_version` 的 `--unity-version` 错误文案改为按引擎名生成（Godot 传 `--unity-version` 仍报用法错误）。

### 5.2 配置

[`config/environment.json`](../config/environment.json) 新增（**Cocos/Unity 段不动**）：

```json
{
  "engines": {
    "default": "cocos",
    "available": ["cocos", "unity", "godot"]
  },
  "godot": {
    "version": "4.7.2",
    "cli": "/Applications/Godot/Godot.app/Contents/MacOS/Godot",
    "export_templates": "/Users/openclaw/Library/Application Support/Godot/export_templates/4.7.2.stable",
    "android_sdk": "/Users/openclaw/Library/Android/sdk",
    "build_tools": "36.1.0",
    "ndk_version": "29.0.14206865",
    "ndk_home": "/Users/openclaw/Library/Android/sdk/ndk/29.0.14206865",
    "cmake_version": "3.22.1",
    "gradle_user_home": "/Users/openclaw/workspace/pi/.gradle-home"
  },
  "godot_pipeline": {
    "path": "/Users/openclaw/workspace/pi/pipeline/godot_android_pipeline.py",
    "version": "1.0.0",
    "sha256": null
  }
}
```

约束：

- `android.jdk17_home`、`android.avd`、`assets.font_library` 复用现有段，不重复定义 JDK/AVD。
- `android.ndk`（28.1.13356709）是 Cocos 的合同值，**不得**改成 29.0.14206865；Godot 用
  `godot.ndk_version` / `godot.ndk_home` 独立声明。
- `godot_pipeline.sha256` 在 Phase 3 完成并回填后由 `null` 改为实际值；预检在 `null` 时必须明确
  报「pipeline SHA 未就绪」，不得伪造通过。
- `godot.cli` 与 `godot.export_templates` 的最终路径以 Phase 0 安装实测为准（见 §11）。

### 5.3 数据流

```text
TUI/CLI 选择 godot
  → dispatcher 按原逻辑选游戏/设计/包名/参考图（registry/design/identity 不变）
  → 渲染 Godot 模板，写 evidence/engine.json
  → 拉起 pi（cwd=任务目录）
      → pipeline new-project：建空 Godot 工程 + 注入 export_presets + 安装安卓构建模板
      → pi 写 GDScript/场景/美术/音频/字体/测试
      → pipeline test：headless GDScript 逻辑测试
      → pipeline export：headless 导入 + 导出一次（写 assets）+ 身份/图标/manifest +
        复制到 build/godot-export/ 并卫生化
      → pipeline build-verify：Gradle wrapper 构建验收 APK（不进 ZIP）+ D11 终检
      → AVD/真机安装验收、截图/录屏
      → pipeline package：只把 build/godot-export/ 根打成 delivery-staging/bundle.zip
      → pipeline verify-bundle [--rebuild]：全新目录解压复验 + 可选 Gradle 重建
      → 组装 manifest/icon/screenshots/bundle → <任务编号>-godot.zip
  → dispatcher 照常读 production-result、写 run-summary（engine=godot）
```

### 5.4 关键不变量

1. 单机一任务；锁/重试/watchdog/成功判定不变；跨机并发按 D41 `decisions/00` §44（Phase 3 机队控制面、Phase 4 自动化批次、Phase 5 LaunchAgent/caffeinate/运行态检查已实施（Phase 5 真实夜间验收未执行）；双机并发 Phase 6（代码已实施；真实验收未完成））。
2. 引擎每任务可选；默认 Cocos；旧任务无 `engine.json` 按 Cocos。
3. Cocos 与 Unity 的模板、报告名、ZIP 名、预检项、公共脚本 SHA 不变。
4. Godot `bundle.zip` 只装 Gradle 导出工程；源码工程与验收 APK 不进 ZIP。
5. Godot 本地验收 APK 守 D11；交付工程的最终权限/签名/版本由融合侧负责。
6. 证据绝不进任何 ZIP；`manifest.json.targetPackageName` 与本地验收 APK 的 `applicationId` 一致。
7. 控制台仍是薄操作层：只 spawn dispatcher CLI、只读证据、只写 `state/console/`。
8. 不做融合兼容承诺，不生成 AAB，不生成二层 APK。
9. 只支持本机 macOS arm64 生产。

---

## 6. 接口与数据变更

### 6.1 CLI

```bash
# 生产
python3 -m pi_factory.dispatcher run --engine godot
python3 -m pi_factory.dispatcher run --engine godot --dry-run

# 预检
python3 -m pi_factory.dispatcher preflight --engine godot
python3 -m pi_factory.preflight --engine godot

# 提示词
python3 -m pi_factory.prompt show --engine godot
python3 -m pi_factory.prompt render --engine godot ...

# Godot 公共脚本
python3 pipeline/godot_android_pipeline.py --version
python3 pipeline/godot_android_pipeline.py new-project ...
python3 pipeline/godot_android_pipeline.py test ...
python3 pipeline/godot_android_pipeline.py export ...
python3 pipeline/godot_android_pipeline.py validate ...          # 诊断用；模板六步不增加此步
python3 pipeline/godot_android_pipeline.py build-verify ...
python3 pipeline/godot_android_pipeline.py package ...
python3 pipeline/godot_android_pipeline.py verify-bundle [--rebuild] ...
```

- `resume` 不加引擎参数：读任务自己的 `evidence/engine.json`；旧任务默认 Cocos；
  有 `engine.json.failed` 时 `resume` 明确失败，不猜测。
- `--godot-version` **不提供**；Godot 版本由环境基线固定，版本不匹配由预检报错。
- 控制台显式引擎（含 Cocos）一律追加 `--engine`；CLI 省略时取 `engines.default`。

### 6.2 `evidence/engine.json`

沿用 D26 schema，`engine="godot"`、`engineVersion="4.7.2"`、`template` 指向 Godot 模板、
`pipeline` 为 `godot_pipeline` 的 path/version/sha256。只进 `evidence/`，绝不进任何 ZIP。

### 6.3 `run-summary.json` / `status`

- `runs[]` 增加 `engine="godot"`、`engine_version="4.7.2"`（附加字段）。
- `command.env` 仍只记 `JAVA_HOME` / `ANDROID_HOME`，不记完整 `PATH`。
- `dispatcher status` 的 `zip_name` 为 `<任务编号>-godot.zip`；锁 holder 的 `engine` 可为 `godot`。

### 6.4 子进程环境

- `JAVA_HOME` 指向 JDK 17（复用 `android.jdk17_home`）。
- `ANDROID_HOME` / `ANDROID_SDK_ROOT` 指向 `godot.android_sdk`。
- `ANDROID_NDK_HOME` 指向 `godot.ndk_home`。
- `GRADLE_USER_HOME` 指向 `godot.gradle_user_home`（仓库根 `.gradle-home/`，不写用户主目录）。
- 公共脚本自身再显式设置环境，不依赖父进程碰巧正确。

### 6.5 提示词与占位符

新增 `templates/交付ZIP生产Prompt-v3-godot.md`：**19 个占位符**（任务级 9 + 环境级 10）。
任务级 9 个与 Cocos/Unity 相同；环境级 10 个：

| 占位符 | 来源 |
|---|---|
| `公共脚本路径` | `godot_pipeline.path` |
| `Godot命令行入口` | `godot.cli` |
| `Godot版本` | 引擎版本（`godot.version`） |
| `Godot导出模板目录` | `godot.export_templates` |
| `AndroidSDK路径` | `godot.android_sdk` |
| `JDK17路径` | `android.jdk17_home` |
| `GodotNDK版本` | `godot.ndk_version` |
| `CMake版本` | `godot.cmake_version` |
| `AVD` | `android.avd` |
| `字体目录` | `assets.font_library` |

不引入 `融合输入约定路径`、`CocosCreator命令行入口`、`Cocos引擎native路径`、`AGP版本`、
`Unity命令行入口`、`Unity版本`、`UnityJDK路径`、`UnityNDK版本`、`变体生成器路径`。
路径型占位符仍校验绝对路径；模板出现未知/缺失占位符即失败。总出现处数在实施时统计并写入
`templates/PLACEHOLDERS.md`。

模板内容以 Unity 模板为母本，替换为 Godot 语义：

- 形态：GDScript + `Control` 节点，运行时构建 UI；不使用 C#/.NET、不使用第三方 addon。
- 纯逻辑模块：`scripts/core/` 下的 `RefCounted`/`class_name`，不依赖场景树；headless 测试覆盖固定 seed。
- 存档：`user://` 下 JSON。
- 资源：`res://assets/{art,audio,fonts}/`；字体三角色引用工程内 TTF/OTF + 许可证文件。
- 六步命令前强制 `preflight` 行（与 Unity D28 后的模板一致）。
- 不引入 IAP/Ads/Analytics。

### 6.6 预检

`run_preflight(..., engine="godot")`；公共检查保持。Godot 分支新增：

| 检查项 | 内容 |
|---|---|
| `godot.cli` | 路径存在且可执行 |
| `godot.version` | 执行 `--version`，匹配 `4.7.2` |
| `godot.export_templates` | 目录存在，含 `android_debug.apk`、`android_release.apk`、`android_source.zip` |
| `godot.android_sdk` | 路径存在，platform 36 已安装 |
| `godot.build_tools` | `36.1.0` 已安装（`aapt2` 可执行） |
| `godot.ndk` | `29.0.14206865` 精确安装，版本号比对 |
| `godot.cmake` | SDK 内 `cmake/3.22.1` 存在 |
| `android.jdk17_home` | `java -version` 为 17 |
| `godot.pipeline.path` | 绝对路径且存在 |
| `godot.pipeline.version` | 导入常量比对 `PIPELINE_VERSION` |
| `godot.pipeline.sha256` | 与文件实际 SHA-256 一致（Phase 3 回填后） |
| `godot.pipeline.contract` | `COMPILE_SDK_VERSION=36`、`TARGET_SDK_VERSION=36`、`MIN_SDK_VERSION=24`、三条权限、NDK/CMake/build-tools 常量一致 |
| `android.aapt2` | 可执行 |
| `android.avd` | AVD 存在 |

- 不检查 Cocos CLI/engine native/AGP、Unity 工具链，也不检查 `android.ndk`（Cocos 的 28.1）。
- 输出 JSON 增加 `engine`；失败项给出可操作提示（装模板、装 NDK 29、装 build-tools 36.1.0）。

### 6.7 控制台 TUI

- `NewRunDialog` 引擎 `Select` 增加 `Godot 4.7.2`，默认取 `engines.default`。
- `PreflightGateScreen` 接受 engine，调用 `preflight --engine godot`。
- `supervisor.spawn_run` 对显式引擎追加 `--engine godot`；`spawn_resume` 不加。
- `stages.py`：报告 3 按引擎解析；ZIP 名按 `zip_suffix`；工程标记增加
  `project.godot`/`export_presets.cfg`/`android`；构建日志增加 `godot-export.log`、`godot-test.log`、
  `gradle-verify.log`；美术扫描适配 `assets/art`。
- 17 项证据清单合同不变，Godot 仅替换报告 3 路径与文案。

### 6.8 Godot 公共脚本

新增 `pipeline/godot_android_pipeline.py`（v1.0.0）：

| 命令 | 职责 |
|---|---|
| `--version` | 输出版本 |
| `new-project` | 拒绝非空目录；写 `project.godot`、`export_presets.cfg`、最小主场景与引导脚本；建 `scripts/`、`assets/{art,audio,fonts}`、`tests/`；安装安卓构建模板到 `android/build/`（写 `.gdignore`）；记录模板 SHA |
| `test` | `godot --headless --path <project> --script res://tests/run_tests.gd`；结果 JSON 必须存在、`total>0`、`failed==0`、`errors==0`，零测试/失败拒绝 |
| `export` | 刷新 `export_presets.cfg`（身份/方向/ABI）；写 Manifest label/icon 与三条权限、移除 BILLING；写五档 mipmap；headless 导入并导出一次（写 `src/main/assets/`）；复制 `android/build/` → `build/godot-export/` 并卫生化；校验结构与合同 |
| `validate` | 只读校验结构/SDK/ABI/身份/权限/路径；`--mode raw|delivery` |
| `build-verify` | 复制导出到临时目录；注入 `local.properties`；`./gradlew assembleRelease`（JDK 17 + NDK 29 + CMake 3.22.1 + build-tools 36.1.0）构建 APK；`aapt2 dump badging` 做 D11 终检；输出 `evidence/acceptance.apk`；**不改交付导出** |
| `package` | 只把 `build/godot-export/` 根打成 `bundle.zip`；过滤构建缓存/本地路径；保留 `.gdignore`、`src/main/assets/`、`libs/release/`、`res/`、`src/`；执行位保留；默认拒绝覆盖（`--force` 才替换）；执行体积上限 |
| `verify-bundle` | 安全解压到全新目录，重复 `validate`；`--rebuild` 注入本机工具链后用 Gradle 重建 APK 并做 D11 终检 |

关键约定：

- 常量：`PIPELINE_VERSION="1.0.0"`、`GODOT_VERSION="4.7.2"`、`COMPILE_SDK_VERSION="36"`、
  `TARGET_SDK_VERSION="36"`、`MIN_SDK_VERSION=24`、`ALLOWED_PERMISSIONS` 三条、
  `GODOT_NDK_VERSION="29.0.14206865"`、`BUILD_TOOLS_VERSION="36.1.0"`、`CMAKE_VERSION="3.22.1"`、
  `ABIS=("arm64-v8a","armeabi-v7a")`；供 preflight 导入比对。
- **`export` 是 `android/build/` 的唯一写入者**：每次导出前清空 `src/main/assets/`，避免旧资源残留；
  导出后立即复制到 `build/godot-export/`，后续 `package` 只读该副本。
- **不手改 `build.gradle` / `config.gradle` / `settings.gradle`**：身份经 `export_presets.cfg` 与
  构建期 `-Pexport_*` 注入；如模板值（SDK/NDK/build-tools）与合同不符，`validate` 明确失败并
  报告偏差，不回写模板文件（Phase 0 先确认模板是否已符合合同）。
- `build-verify` 用工程内 `gradlew`（Gradle 8.11 wrapper），`GRADLE_USER_HOME` 指到
  `godot.gradle_user_home`；不得下载/替换 Gradle 版本。
- 所有命令 stdout 输出单行 JSON 摘要；错误 stderr 输出 JSON 并退出 1；详细日志写 `--log-dir`，
  固定名 `godot-import.log`、`godot-export.log`、`godot-test.log`、`gradle-verify.log`、
  `verify-bundle.log`。`verify-bundle --rebuild` 的 badging 证据写
  `<log-dir>/verify-bundle-badging/<bundle-sha12>-<run-timestamp>/`，合同失败只写
  `apk-badging-failed.{txt,raw.json}`。
- 幂等/清理：`new-project` 拒绝非空目录；`export` 只清理 `src/main/assets/` 与 `build/godot-export/`；
  `package` 默认拒绝覆盖；`build-verify`/`package` 不修改原导出。

### 6.9 Godot 工程骨架（`new-project` 产物）

```text
production/<project-slug>/
├── project.godot                 # 4.7.2；主场景、渲染器、设计分辨率、方向
├── export_presets.cfg            # Android 预设：use_gradle_build=true、两个 ABI
├── scenes/main.tscn              # 最小启动场景
├── scripts/
│   ├── bootstrap.gd              # 只负责调用 GameApp.start()
│   ├── core/                     # 纯逻辑（RefCounted，不依赖场景树）
│   └── ui/                       # Control 运行时构建
├── assets/
│   ├── art/                      # 生图原料与游戏美术
│   ├── audio/
│   └── fonts/
├── tests/run_tests.gd            # extends SceneTree；输出 JSON、失败退出非 0
└── android/build/                # 安装的安卓构建模板（工程本体）
```

约定：

- 渲染器按 Mobile（或 `gl_compatibility`）在 Phase 0 实测后固定；设计分辨率横 1920×1080 /
  竖 1080×1920（与现有模板一致）。
- 方向写入 `display/window/handheld/orientation` 与导出后 Manifest，二者必须一致。
- 场景只保留最小启动入口，界面由 GDScript 在运行时构建（与 Unity 的 uGUI 约定同构）。
- `android/build/` 由 `new-project` 安装，`export` 写入资源；源码工程不包含 `build/godot-export/`
  之外的交付副本。

---

## 7. 交付合同

### 7.1 外层 ZIP

```text
<任务编号>-godot.zip
├── manifest.json          # 9 字段；platform="godot"；version="1.0" 基线
├── icon.png               # 1024×1024 PNG，无透明外边距
├── screenshots/01..05.png # 1024×500
└── bundle.zip             # Godot Gradle 导出工程根内容
```

- 平铺，不额外套 `store-assets/` 或任务目录。
- 证据、验收 APK、源码工程都不进外层 ZIP。
- 外层 ZIP 额外带 5 张截图（pi 的既有合同）；`shell_godot` 只读取 manifest/icon/bundle，
  不冲突。若融合侧明确拒绝额外文件，Phase 4 联调时再收敛。

### 7.2 `bundle.zip`

根目录直接是工程根：

```text
build.gradle
config.gradle
settings.gradle
gradlew
gradle/wrapper/gradle-wrapper.properties
src/main/AndroidManifest.xml
src/main/java/com/godot/game/
src/main/assets/            # .pck / .sparsepck 等游戏资源
libs/release/godot-lib.*.aar
res/mipmap-*/
assetPackInstallTime/
.gdignore
```

不含：

- `production/<slug>/` 任何源码（`project.godot`、`scenes/`、`scripts/`、`assets/` 源目录）；
- `build/`、`.gradle/`、`.idea/`、`local.properties`、`libs/debug/`；
- `.DS_Store`、`*.iml`、`__MACOSX/`、APK/AAB/OBB、keystore、日志、制作机绝对路径。

必须保留：`.gdignore`、`src/main/assets/`、`libs/release/`、`res/`、`src/`、`gradlew` 及其执行位。

体积上限：单文件 512 MB、解压总量 4 GB、条目数 40000；超限直接失败并提示是否误打 `build/`。

### 7.3 `manifest.json`

严格 9 字段：

| 字段 | Godot 取值 |
|---|---|
| `schemaVersion` | `1` |
| `code` | 当前 slug（满足 `[A-Za-z0-9][A-Za-z0-9._-]{0,79}`） |
| `defaultName` | 最终英文名；建议 ≤12 字符 |
| `category` | `{{类别}}` |
| `orientation` | `{{屏幕方向}}` |
| `platform` | `"godot"` |
| `targetPackageName` | identity 生成的包名 |
| `version` | `"1.0"`（基线；融合侧可能递增末段） |
| `locales` | 至少 `zh`、`en`，各含 `name`/`description` |

`version` 必须是**基线**：填 `1.0` 表示本次构建得到 `1.0.1`；报告 3 必须注明本地验收版本与最终版本的区别。

### 7.4 身份与版本

- identity 仍生成唯一包名并做 Google 注册校验。
- `export` 把包名/版本/应用名写入 `export_presets.cfg`，并在构建期以 `-Pexport_package_name`、
  `-Pexport_version_code`、`-Pexport_version_name` 传给 Gradle（属性名以 Phase 0 实测为准）。
- `namespace` 保持 `com.godot.game`，**不得**改成外层包名（`shell_godot` 合同要求）。
- 本地验收 APK：`versionCode=1`、`versionName="1.0"`、minSdk=24、compile/target=36。
- 融合侧覆盖身份时必须是幂等的。

> **与 Unity 的差异**：Unity 把 `applicationId` 烘进 Export Project；Godot 的 Gradle 工程靠
> `export_*` 属性注入，模板 `namespace` 固定。`decisions/00` 不变量 3 在 D29 实施时补充
> 「Godot：构建期 `export_*` 注入值 = manifest.targetPackageName」。

### 7.5 Android 合同

**本地验收 APK（必须全过，D11）**：

- compileSdk=36、targetSdk=36、minSdk=24；
- 权限恰好 `INTERNET`、`ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE`；
- 无 `com.android.vending.BILLING`、无 `com.android.billingclient`；
- ABI 含 `arm64-v8a` 与 `armeabi-v7a`；
- 无 AAB/OBB/split；
- `aapt2 dump badging` 摘要进 `evidence/test-results/`。

**交付 Gradle 工程**：

- `compileSdk`/`targetSdk` ≥36、`minSdk` ≥24、两个 ABI；
- 最终权限集合、签名、版本由融合侧装配时处理；
- 本系统不得主动引入额外权限或计费代码（Godot 模板默认存在的 BILLING 必须在 `export` 中幂等移除）。

### 7.6 图标与显示名

- `icon.png` 为 1024×1024 PNG、正方形、无透明外边距、不烘焙圆角；除「玩法名称标签」外无文字。
- `export` 写入五档 `res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/shell_game_icon.png`
  （48/72/96/144/192），并写 `mipmap-anydpi-v26/icon.xml` 引用 `@mipmap/shell_game_icon`。
- Manifest `android:icon` **直指 `@mipmap/shell_game_icon` 满幅位图，不走自适应声明**：
  自适应画布 108dp、可见区仅 72dp，满幅发行图会被放大并裁边（`shell_godot` README 已记录真机
  「图标显示不完整」）。自适应声明保留为兜底。
- Manifest label 改写为构建传入的 `game_name`；模板的 `activity-alias` 由融合侧删除，本系统不改。
- `pi_factory/icons.py` 口径不变；五档与 APK 内图标同源由 `build-verify` 核对。

### 7.7 证据

- 四份报告不变；Godot 报告 3 为 `evidence/reports/03-godot-android-build-runtime.md`。
- `environment.md`：Godot/模板/JDK/SDK/NDK/CMake/Gradle/AVD。
- `production-evidence-manifest.json`：Godot pipeline 版本与 SHA-256。
- `evidence/engine.json`：引擎选择。
- `evidence/acceptance.apk`：本地验收 APK（不进 ZIP）。
- `evidence/runtime/`：AVD/真机截图/录屏。
- `evidence/build-logs/`：`godot-import.log`、`godot-export.log`、`godot-test.log`、
  `gradle-verify.log`、`verify-bundle*.log`。
- `evidence/test-results/`：`godot-tests.json`、`apk-badging.{txt,json}`。
- `SHA256SUMS`：覆盖外层 ZIP、`bundle.zip`、交付文件；证据不进 ZIP。
- `posters.py` 不改：截图仍 1024×500，五图整张生图规则不变。

---

## 8. 改动文件清单

### 8.1 新增

| 文件 | 用途 |
|---|---|
| `pi_factory/engines.py`（改） | 增加 `GODOT_SPEC` 与常量 |
| `templates/交付ZIP生产Prompt-v3-godot.md` | Godot 生产提示词（19 占位符） |
| `pipeline/godot_android_pipeline.py` | Godot 公共脚本 v1.0.0 |
| `pipeline/test_godot_android_pipeline.py` | 合成 fixture 单测 |
| `docs/D29-Godot引擎接入基线.md` | 本文件 |
| `prep/godot-phase0/` | Phase 0 环境门与导出 fixture |
| `prep/godot-phase3/phase3-report.md` | Phase 3 实施报告（实施时写） |
| `prep/godot-phase4/phase4-report.md` | Phase 4 试点报告（实施时写） |
| `reports/D29-Godot引擎接入.md` | 正式实施报告（Phase 5 写） |

### 8.2 修改

| 文件 | 变更 |
|---|---|
| `config/environment.json` | `engines.available` 加 `godot`；新增 `godot`、`godot_pipeline`；Cocos/Unity 段不动 |
| `pi_factory/dispatcher.py` | `--engine godot`、engine.json、run-summary/status、子进程环境 |
| `pi_factory/preflight.py` | 分引擎检查；Cocos 56 项不变；Unity D30b 后为 66 项（新增 variant contract path/SHA） |
| `pi_factory/console/dialogs.py` | 新建任务引擎选择 |
| `pi_factory/console/app.py` | 传 engine；标题/任务表/当前任务显示 |
| `pi_factory/console/supervisor.py` | `spawn_run(engine=...)` |
| `pi_factory/console/stages.py` | 报告 3/ZIP 名/工程标记/日志/美术深度 |
| `pi_factory/console/probe.py` | 任务摘要 engine 字段（如需） |
| `templates/PLACEHOLDERS.md` | 三模板占位符说明 |
| `tests/test_engines.py` | Godot spec/版本/占位符 |
| `tests/test_prompt.py` | Godot 19 占位符渲染 |
| `tests/test_dispatcher.py` | engine=godot / engine.json / resume |
| `tests/test_preflight.py` | Godot fixture/失败项；Cocos/Unity 回归 |
| `tests/test_console_*.py` | 引擎选择/看板/清单 |
| `decisions/00-生产约束清单.md` | 新增 §29；修订不变量 3 |
| `docs/整体设计.md` | 组件/数据流/不变量/索引 |
| `docs/输出与证据布局.md` | ZIP 名/bundle/报告 3/engine.json |
| `docs/控制台设计.md` | 引擎选择/预检/任务表/看板 |
| `README.md` / `AGENTS.md` | 三引擎说明、pipeline 约定 |
| `pipeline/README.md` | 三个公共脚本的边界 |
| `current.md` | 实时进度 |

---

## 9. 实施阶段

| 阶段 | 内容 | 退出条件 |
|---|---|---|
| **Phase 0 环境门** | 安装 Godot 4.7.2 stable（非 .NET）+ 4.7.2 导出模板；补齐 JDK17/SDK 36/build-tools 36.1.0/NDK 29.0.14206865/CMake 3.22.1；手工建空工程 → 安装安卓构建模板 → headless 导出；记录真实结构、属性名、权限、图标资源名、体积与耗时 | `godot --version` 匹配；空工程能导出 `android/build/` 且 `src/main/assets/` 有 `.pck`；Gradle wrapper 构建 APK 成功；fixture 落盘 `prep/godot-phase0/` |
| **Phase 1 引擎抽象** | `engines.py`、`environment.json`、Godot 模板、prompt 测试 | Cocos 19/73、Unity 18/94 不变；Godot 19 占位符渲染通过 |
| **Phase 2 调度与控制台** | dispatcher engine/engine.json/run-summary/env；preflight 分引擎；TUI 选择/看板/ZIP 名 | Cocos/Unity 预检项名称与行为不变；Godot dry-run 正确 |
| **Phase 3 Godot 脚本** | pipeline + fixture 测试；Step 0–7（见 §9.1） | 空工程六步全绿；bundle 结构与体积合同通过；SHA 回填；全量回归 |
| **Phase 4 真实试点** | 选一款游戏跑完整 Godot 生产（建议 `puzzle`，PORTRAIT，补 D26 未覆盖的竖屏） | 六步、AVD、外层 ZIP、两层重建、源码再导出、控制台 17/17 全通过 |
| **Phase 5 文档回填** | decisions §29、docs/README/AGENTS/current、`reports/D29-Godot引擎接入.md`、全量回归 | 文档一致；Cocos/Unity/Godot 预检与全量 pytest 全绿 |

### 9.1 Phase 3 分步

| Step | 内容 | 退出条件 |
|---|---|---|
| 0 | 脚本骨架、常量、`validate`（raw/delivery） | 合成 fixture 单测通过；只读校验可运行 |
| 1 | `new-project`、模板安装、空工程导出 | 生成完整工程；导出 `build.godot` 成功；`assets/` 有 `.pck` |
| 2 | `test`（headless GDScript） | 零测试拒绝；通过/失败用例均符合质量门 |
| 3 | `export` 身份/图标/Manifest/暂存 | 五档图标同源；权限三条；`build/godot-export/` 结构正确 |
| 4 | `build-verify` | 真实 `./gradlew assembleRelease` 成功；D11 badging 全过 |
| 5 | `package` / `verify-bundle (--rebuild)` | 全新目录重建 APK 过 D11；SHA 稳定；体积上限生效 |
| 6 | 空工程六步冒烟 | `new-project → test → export → build-verify → package → verify-bundle --rebuild` 全绿 |
| 7 | SHA 回填与回归 | `godot_pipeline.sha256` 写入；Godot 预检全绿；Cocos/Unity 无回归 |

---

## 10. 验收标准

### 10.1 自动化

```bash
# Cocos / Unity 回归
/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests pipeline/test_cocos_android_pipeline.py -q
/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest tests pipeline/test_unity_android_pipeline.py -q

# 引擎抽象/提示词/预检
python3 -m pytest tests/test_engines.py tests/test_prompt.py tests/test_preflight.py -q

# Godot 脚本 fixture
python3 -m pytest pipeline/test_godot_android_pipeline.py -q
```

必须满足：

- Cocos 模板 19/73 字节级冻结；Unity 模板 18/94 不变；Godot 19 占位符渲染无残留。
- Cocos 预检 56 项不变；Unity D30b 后为 66 项（新增 variant contract path/SHA）；Godot 预检在本机登录 shell 下全绿。
- `dispatcher run --engine godot --dry-run` 输出 engine/engine_version/zip_name，且零写入。
- `engine.json` 写入/不覆盖；run-summary 带 engine；旧任务 resume 默认 Cocos。
- Godot `validate` 输出单行 JSON；`--mode delivery` 拒绝制作机路径、缓存、BILLING。

### 10.2 真实试点

1. TUI 新建任务选 Godot → 预检 → 启动。
2. 生产完成后检查：
   - `production/<slug>/` 有完整 Godot 源码；
   - `production/<slug>/build/godot-export/` 是完整 Gradle 工程；
   - `evidence/acceptance.apk` 存在且不进 ZIP；
   - `delivery-staging/bundle.zip` 根为 `build.gradle`/`config.gradle`/`settings.gradle`/`gradlew`；
   - 外层 ZIP 为 `<任务编号>-godot.zip`，`platform="godot"`，5 张 1024×500，icon 1024。
3. 指南自检：
   - `bundle.zip` 第一层没有多套 `build/` 或 `android/`；
   - `libs/release/*.aar` 存在、`libs/debug/` 不存在；
   - `src/main/assets/` 有 `.pck`/`.sparsepck`；
   - `assetPackInstallTime/` 模块存在；
   - 体积与指南样本同量级。
4. `aapt2 badging` 验收 APK：包名/版本、compile/target=36、min=24、权限三条、无 BILLING、
   两个 ABI 都在。
5. `verify-bundle --rebuild` 从外层 ZIP 解压后复验并重建通过。
6. 从 `production/` 源码重新 `export` 一次，确认源码可再导出。
7. 控制台看板：报告 3 为 `03-godot-*`，外层 ZIP 计数正确，任务表显示 Godot。
8. Cocos/Unity 回归：dry-run + 既有测试，确认无变化。

---

## 11. 风险、假设与开放项

| 项 | 说明 | 处置 |
|---|---|---|
| Godot 上游移除 Gradle 自定义构建 | 2026-07 上游有提交讨论「Gradle custom build 在 headless CI 不可靠/慢」 | 锁定 4.7.2；Phase 0 验证；必要时把 `android_source.zip` 固化到 `pipeline/vendor/godot-android-template/` |
| NDK 版本冲突 | 官方文档推荐 r28b（28.1.13356709），合同要求 29.0.14206865 | 以导出模板 `config.gradle` 为准；Phase 0 实测后回填常量；预检精确比对 |
| 模板值与 D11 不符 | `minSdk`、`compileSdk`、`buildToolsVersion` 可能与合同不同 | `validate` 明确失败并报告偏差；不在 pipeline 里静默改模板文件 |
| 默认 Manifest 含 BILLING | Godot 模板历史上自带 `com.android.vending.BILLING` | `export` 幂等移除；`build-verify` 以 APK badging 终检兜底 |
| headless 导入/导出 | `--import`、`--export-debug` 在无 GUI 下的行为需实测 | Phase 0 记录命令与耗时；失败则改用 `--editor --headless --quit` 预处理 |
| 双次 Gradle 构建 | `export` 与 `build-verify` 各构建一次，耗时翻倍 | 导出用 Debug 目标；预算按 Phase 0 实测；日志重定向不灌上下文 |
| 图标机制 | 融合侧会覆盖 `shell_game_icon`；本系统需与之一致 | 采用 `@mipmap/shell_game_icon` + 满幅 Manifest；Phase 0/4 真机验证 |
| 外层 ZIP 额外截图 | `shell_godot` 只约定三件套 | 保留 5 张截图（pi 合同）；Phase 4 联调确认可被忽略 |
| 融合侧不在本仓库 | `shell_core`/`shell_console` 不可用于联调 | 只保证输入合同；不宣称融合通过 |
| 单游戏试点 | 只验证一款游戏/一个方向 | 不宣称全品类；第二款列入后续 |
| 模板三份维护 | Cocos/Unity/Godot 共享大量段落 | 以 Cocos v3 为母本；改共享段时三边对照，测试锁占位符 |

### 11.1 Phase 0 待实测清单（决定常量与字段名）

1. `godot --version` 输出格式与 `4.7.2.stable` 匹配规则。
2. 导出模板目录的实际布局与 `android_source.zip` 内容层级。
3. `--install-android-build-template` 是否必须与一次导出同进程；能否直接解压 `android_source.zip`。
4. `project.godot` 的 `config_version`、渲染器、方向键名。
5. `export_presets.cfg` 的字段名（`gradle_build/use_gradle_build`、`architectures/arm64-v8a` 等）。
6. Gradle 属性名：`export_package_name` / `export_version_code` / `export_version_name` /
   `export_enabled_abis`（`shell_godot` README 只给了 `export_*` 前缀）。
7. `config.gradle` 的 `ndkVersion`、`compileSdk`、`minSdk`、`targetSdk`、`buildToolsVersion`。
8. 默认 `AndroidManifest.xml` 的权限与 icon/label 资源名（`icon`? `shell_game_icon`?）。
9. 导出后 `src/main/assets/` 的实际内容（`.pck`/`.sparsepck`）与清理策略。
10. `./gradlew assembleRelease` 的签名行为（是否用 debug keystore）、APK 体积与构建耗时。
11. 五档 mipmap 与 `mipmap-anydpi-v26` 的实际目录名。
12. `assetPackInstallTime` 模块是否需要额外配置才能进入导出。

---

## 12. 与 Unity 接入的差异对照

| 维度 | Unity（D26/D28） | Godot（D29） |
|---|---|---|
| 引擎安装 | Unity Hub + 2022.3.62f2 | Godot 4.7.2 + 同版本导出模板 |
| 建工程 | Unity 批量模式 `-createProject` | 直接写 `project.godot` + 预置 `export_presets.cfg` |
| 工程模板 | Editor C# 注入 | `android_source.zip` 安装到 `android/build/` |
| 导出 | `BuildPipeline.BuildPlayer(exportAsGoogleAndroidProject)` | `godot --headless --export-debug` |
| 交付包 | Export Project（`launcher/`+`unityLibrary/`） | Gradle 工程根（`build.gradle` 在根） |
| Gradle | Unity 自带 launcher | 工程内 `gradlew`（8.11） |
| 身份 | `PlayerSettings` → Export Project | `export_presets.cfg` + `-Pexport_*` |
| 图标 | `app_icon.png` 五档 | `shell_game_icon.png` 五档 + anydpi 兜底 |
| 测试 | Unity Test Framework EditMode | 自包含 headless GDScript |
| 报告/ZIP | `03-unity-*` / `-unity.zip` | `03-godot-*` / `-godot.zip` |
| 变体 | `csharp-variant`（D28） | 无对应物（Godot 侧不涉及） |

---

## 13. 参考

- `shell_godot`：`README.md`、`docs/README.md`、`docs/godot-android-export-guide.md`
  （本机副本 `/Users/openclaw/Downloads/shell_godot-main/`）
- [`docs/D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md)
- [`docs/D28-Unity变体接入.md`](D28-Unity变体接入.md)
- [`reports/D26-Unity引擎接入.md`](../reports/D26-Unity引擎接入.md)
- [`docs/整体设计.md`](整体设计.md)
- [`docs/输出与证据布局.md`](输出与证据布局.md)
- [`docs/控制台设计.md`](控制台设计.md)
- [`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md)
- [`pipeline/README.md`](../pipeline/README.md)

---

> 本文件是 D29 的设计基线。实施阶段如发现必须偏离（Gradle 属性名、模板字段、图标资源名、
> NDK 版本），先在本文「开放项/变更记录」中说明并更新基线，再改代码；冻结约束最终以
> `decisions/00-生产约束清单.md` §29 为准。
