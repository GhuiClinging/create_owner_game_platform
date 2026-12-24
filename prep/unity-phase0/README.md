# D26 · Phase 0 环境门操作手册

> 依据：[`docs/D26-Unity引擎接入基线.md`](../../docs/D26-Unity引擎接入基线.md) §9 Phase 0
> 目标：本机装好 Unity 2022.3.62f2 + Android Build Support、激活许可，并用**空工程**跑通
> Export Project 与 Gradle 构建，把真实结构/工具链/权限/图标资源名落成 fixture。
> 退出前**不需要**改任何生产代码；本目录的脚本是一次性探针，Phase 3 由正式 pipeline 取代。

> **状态：Phase 0 已通过（2026-10-23）；Phase 1/2 已于 2026-10-24 完成。** 实测结果、开放项裁决与
> 4 处基线偏差见 [`phase0-report.md`](phase0-report.md)；本手册保留为操作步骤与排错参考，下面的
> “当前实测状态”为安装前快照。
>
> 2026-10-24 审查后探针/工具已加固：非空导出目录拒绝、参数缺值报错、targetSdk 回读不一致退出 1、
> 路径全量脱敏、缺失 APK 失败；操作以本手册当前版本为准。

## 0. 安装前实测状态（2026-10-23，已过时）

| 项 | 状态 |
|---|---|
| Unity Hub / Editor | ❌ 未安装（`/Applications/Unity` 不存在） |
| 许可文件 | ❌ 未找到（两处候选路径都不存在） |
| Java（系统） | ❌ `java_home` 无运行时（不影响：Unity 用自带 OpenJDK） |
| Android SDK | ✅ `$HOME/Library/Android/sdk`，platforms `android-35/36/36.1`，build-tools `35.0.0/36.0.0/36.1.0`，NDK `21.4/28.1` |
| AVD | ✅ `Pixel_10` |
| Gradle | ⚠️ 不在 PATH，但有 `~/.gradle/wrapper/dists/gradle-8.11.1-bin`（Unity 自带 Gradle 待安装后确认） |
| 磁盘 | ✅ 184 GB 可用（编辑器 ~4.3 GB + Android 模块 ~2.1 GB + 工程/缓存 ~10 GB） |
| 主机 | macOS 26.6.1 / arm64 |

> 结论：**必须安装 Unity，这一步只能你来做**（下载、登录、许可激活涉及账号）。

## 1. 安装 Unity Hub 与编辑器（约 20–60 分钟，取决于带宽）

1. 打开 <https://unity.com/download>，下载 **Unity Hub for macOS（Apple Silicon）**，装到 `/Applications/Unity Hub.app`，登录 Unity ID。
2. Hub → **Installs** → **Install Editor** → **Archive** → 选 **2022.3.62f2**（changeset `7670c08855a9`，发布 2025-10-03）。
3. 勾选 **Android Build Support**，并勾选其下两项：
   - **OpenJDK**（Unity 2022.3 自带的是 **JDK 11**，不是 17）
   - **Android SDK & NDK Tools**（提供 Unity 侧 SDK/NDK）
   > 不勾这两项，后面 `unity.jdk_home` / `unity.ndk` 检查会直接失败。
4. 安装位置保持默认：`/Applications/Unity/Hub/Editor/2022.3.62f2`。

**纯命令行备选**（不想用 Hub 时；仍需 Hub 激活许可，二选一即可）：

```bash
# 编辑器（Apple Silicon）
curl -L -o /tmp/Unity-2022.3.62f2.pkg \
  "https://download.unity3d.com/download_unity/7670c08855a9/MacEditorInstallerArm64/Unity-2022.3.62f2.pkg"
sudo installer -pkg /tmp/Unity-2022.3.62f2.pkg -target /

# Android Build Support（含 OpenJDK / SDK&NDK Tools）
curl -L -o /tmp/UnitySetup-Android.pkg \
  "https://download.unity3d.com/download_unity/7670c08855a9/MacEditorTargetInstaller/UnitySetup-Android-Support-for-Editor-2022.3.62f2.pkg"
sudo installer -pkg /tmp/UnitySetup-Android.pkg -target /
```

安装后立刻验证（应输出 `2022.3.62f2` 且不报许可错误）：

```bash
/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/MacOS/Unity -version -quit
```

## 2. 激活许可（一次性，必须联网登录）

- 在 Unity Hub 登录后，Hub 会自动为 **Personal**（或已有的 Pro/Plus）许可签名，落到本机 `.ulf`。
- 用脚本确认路径（**只查存在性，绝不读内容**）：

```bash
bash prep/unity-phase0/record_env.sh 2022.3.62f2
```

> 基线里写的 `~/Library/Unity/Unity_lic.ulf` 是**待实测值**；macOS 上常见实际路径是
> `/Library/Application Support/Unity/Unity_lic.ulf`。脚本会把两处候选都探测，
> 以 `env.json` 的 `license.path` 为准（提交版用 `$HOME` 占位）；不一致时按基线 §11“开放项”回写 D26，不要猜。
>
> 无 GUI 激活方式（仅当 Hub 激活失败时）：`Unity -batchmode -createManualActivationFile` 生成
> `.alf` → 上传 <https://license.unity3d.com/manual> → 下载 `.ulf` →
> `Unity -batchmode -manualLicenseFile <ulf> -quit`。**不要**把 `.alf`/`.ulf` 提交到仓库。

## 3. 记录环境实测值

```bash
bash prep/unity-phase0/record_env.sh 2022.3.62f2
cat prep/unity-phase0/env.md
```

产出 `prep/unity-phase0/env.json` + `env.md`，覆盖 D26 §5.2 的 `unity` 段全部字段：
`cli` / `android_player` / `jdk_home` / `android_sdk` / `ndk_version` / `gradle`，外加 platforms、
build-tools、aapt2、AVD、许可是否存在。AVD 优先取 `AVD_NAME` 环境变量，否则用
`emulator -list-avds` 探测第一项，探测不到时为空。关键项（Unity CLI、版本匹配、AndroidPlayer、NDK、Gradle
bin 或 launcher、许可）任一缺失时脚本以非 0 退出；Hub 布局无 `bin/gradle` 但 launcher 存在时只告警。

**需要人工判定的两点**（写进最终报告）：

1. `androidSdkSource`：
   - 若 Unity 自带 SDK 已有 `platforms/android-36` + `build-tools/36.x` → 用自带；
   - 否则用外部 `$HOME/Library/Android/sdk`（当前已具备 36），并在 D26 §5.2 注明。
2. `ndkVersion`：Unity 2022.3 通常要求自身 NDK（如 `23.1.7779620`）；**不要**强行指向系统 NDK 28.1，
   除非实测通过——基线要求“不静默混用”。

## 4. 建空工程并 Export Project

工程放在 gitignore 的 scratch 下，避免污染仓库：

```bash
mkdir -p prep/scratch/unity-phase0
# 用 Hub 新建 2D (Built-in Render Pipeline) 工程，路径：
#   $HOME/workspace/pi/prep/scratch/unity-phase0/probe
# 或者命令行建：
/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/MacOS/Unity \
  -batchmode -quit -createProject "$PWD/prep/scratch/unity-phase0/probe" \
  -logFile "$PWD/prep/scratch/unity-phase0/create.log"
```

把探针脚本放进去：

```bash
mkdir -p prep/scratch/unity-phase0/probe/Assets/Editor
cp prep/unity-phase0/Phase0Probe.cs prep/scratch/unity-phase0/probe/Assets/Editor/
```

跑 Export（**先关掉 Hub/编辑器里打开该工程的窗口**，否则 batchmode 会因工程锁失败）：

```bash
cd "$HOME/workspace/pi"
UNITY=/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/MacOS/Unity
"$UNITY" -batchmode -quit \
  -projectPath "$PWD/prep/scratch/unity-phase0/probe" \
  -executeMethod LinkCat.Phase0.Probe.Export \
  -packageId com.linkcat.phase0probe \
  -versionName 1.0 -versionCode 1 -orientation LANDSCAPE \
  -exportPath build/unity-export \
  -resultPath build/phase0-probe-settings.json \
  -logFile "$PWD/prep/scratch/unity-phase0/export.log"
echo "exit=$?"
```

判定：`exit=0`，且 `prep/scratch/unity-phase0/probe/build/unity-export/` 下有
`launcher/`、`unityLibrary/`、`settings.gradle`、`build.gradle`、`gradle.properties`。

> 探针不会清理已有导出目录；`-exportPath` 已存在且非空时会在修改 PlayerSettings / BuildTarget 前
> 直接失败（退出 1），重跑前先 `rm -rf` 该目录，避免旧文件与新导出合并污染 fixture。

同时读取 `probe/build/phase0-probe-settings.json` 里的 `targetSdkRequested`、
`targetSdkInEditor`、`targetSdkEnumDefined`、`targetSdkMismatch`：

> ⚠️ **已知风险**：Unity 2022.3 的 `AndroidSdkVersions` 枚举可能只到 35。探针会强制写 36 并回读；
> 若 `targetSdkMismatch=true`，探针仍会完成 Export Project，并把 `targetSdkRequested` /
> `targetSdkInEditor` / `targetSdkMismatch=true` 写入结果 JSON，最终以**退出码 1** 结束；
> 导出目录为空的前置检查仍保证不会合并旧文件。把实际值记进 D26 §11 开放项，记录“targetSdk 36 的
> 补丁方式（导出后改 gradle / 自定义 manifest / 升级 6000.x）”。
> **不要**在 Phase 0 就改导出文件。

## 5. 检查 Export 结构并落 fixture

```bash
cd "$HOME/workspace/pi"
/opt/homebrew/Caskroom/miniconda/base/bin/python3 prep/unity-phase0/inspect_export.py \
  --export-dir "$PWD/prep/scratch/unity-phase0/probe/build/unity-export" \
  --project-dir "$PWD/prep/scratch/unity-phase0/probe" \
  --package com.linkcat.phase0probe \
  --out "$PWD/prep/unity-phase0/export-fixture.json"
```

脚本只读，输出 JSON + 同名 `.md`，一次回答 Phase 0 的全部开放项。退出码：`0` 表示 `ok=true`；
`1` 表示 `ok=false`（缺必需项、缺 `.so`、APK 检查失败、`--package`/APK 版本字段不一致等）；
`2` 表示导出目录不存在。

| 开放项 | fixture 字段 |
|---|---|
| 导出顶层结构 | `topLevel`、`missingRequired` |
| 是否有 `gradlew` | `layout.hasGradlew` / `hasGradleWrapper` |
| SDK/AGP/NDK 实际写入 | `gradle.compileSdkVersion` / `targetSdkVersion` / `minSdkVersion` / `gradlePluginVersion` / `ndkPath` |
| targetSdk 36 是否被接受 | `targetSdkRequested` / `targetSdkInEditor` / `targetSdkMismatch` |
| 包名/版本 | `gradle.applicationId` / `versionCode` / `versionName` |
| 权限合并结果 | `manifests[*].permissions` / `billing` |
| 图标资源名 | `icons[*]`（`matchesIcLauncher`） |
| IL2CPP 产物 | `il2cpp.exists` + 体积 |
| 需过滤的构建缓存 | `layout.hasBuildDirs` / `hasAabOrObb` / `hasLocalProperties` |
| 体积量级 | `size.totalBytes` / `byTopLevel` |
| 绝对路径泄漏 | `absolutePathLeaks` |

## 6. Gradle 构建验收 APK（不进交付）

**在临时副本里构建**，绝不动交付用导出目录：

```bash
cd "$HOME/workspace/pi/prep/scratch/unity-phase0"
AP=/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/PlaybackEngines/AndroidPlayer
export JAVA_HOME="$AP/OpenJDK/Contents/Home"
export ANDROID_HOME="$HOME/Library/Android/sdk"
export PATH="$JAVA_HOME/bin:$PATH"

rm -rf /tmp/unity-p0-build && cp -R probe/build/unity-export /tmp/unity-p0-build
printf '\nsdk.dir=%s\n' "$ANDROID_HOME" >> /tmp/unity-p0-build/local.properties

GRADLE="$AP/Tools/gradle/bin/gradle"
[ -x /tmp/unity-p0-build/gradlew ] && GRADLE=/tmp/unity-p0-build/gradlew
"$GRADLE" -p /tmp/unity-p0-build assembleRelease --no-daemon \
  2>&1 | tee ../scratch/unity-phase0/gradle-verify.log
```

- 若 Unity 自带 Gradle 版本与 AGP 不匹配：**记录实际版本组合**，不要临时改 AGP。
- 找到 APK（通常在 `launcher/build/outputs/apk/release/`），做 D11 终检：

```bash
AAPT2="$HOME/Library/Android/sdk/build-tools/36.0.0/aapt2"
APK=$(find /tmp/unity-p0-build -name '*.apk' | head -1)
"$AAPT2" dump badging "$APK" | tee prep/scratch/unity-phase0/badging.txt
"$AAPT2" dump permissions "$APK" | tee prep/scratch/unity-phase0/permissions.txt
```

记录：`package` / `versionCode` / `versionName` / `sdkVersion` / `targetSdkVersion` / 权限集合 /
是否出现 `com.android.vending.BILLING` / 是否 IL2CPP（`libil2cpp.so` 存在）。
**这一步同时验证“默认 Unity 工程带哪些权限、要不要 `tools:node="remove"`”**，结论写进 D26 §11。

## 7. 回写与收尾

1. 把 `env.json`/`env.md`/`export-fixture.json`/`export-fixture.md` 保留在 `prep/unity-phase0/`（体积小，可提交）；
   工程与日志留在 `prep/scratch/`（已 gitignore）。
2. 在 `docs/D26-Unity引擎接入基线.md` §11 开放项逐条填“实测结论”，若有偏离先改基线再改代码。
3. 在 `current.md` 记一条 Phase 0 结果与证据路径。
4. Phase 1 已于 2026-10-24 完成（`engines.py` + `environment.json` + Unity 模板）；下一步 Phase 2
   调度与控制台（dispatcher/preflight/TUI），见 D26 §9。

## 8. Phase 0 结果自检（2026-10-23 实测）

- [x] `Unity -version -quit` 输出 `2022.3.62f2`，无许可报错
- [x] `env.json` 中 `license.exists=true`（只判存在，未读内容）
- [x] `unity.versions.2022.3.62f2` 的 `cli` / `android_player` / `jdk_home` / `android_sdk` / `ndk_home` / Gradle launcher 均存在
- [x] `export-fixture.json` 的 `missingRequired` 为空；`libunity.so` / `libmain.so` 为 true
- [x] `il2cpp.exists=true`
- [x] Gradle `assembleRelease` 成功，APK 的包名/版本/compile=36/target=36/min=23 与预期一致
- [ ] APK 权限恰好三条、无 BILLING：实测仅 `INTERNET`（无 BILLING），缺 `ACCESS_NETWORK_STATE`/`ACCESS_WIFI_STATE`；
      权限补齐留 Phase 3 自定义 manifest（D26 §11）
- [x] `gradlew` 不存在；Unity 自带 Gradle 7.5.1 launcher 已记录（AGP 版本 Phase 3 从导出 Gradle 文件读取）
- [x] `icons` 资源名已确认：`app_icon.png`（另有 `ic_launcher_foreground/background.png`）
- [x] 以上结论已回写 D26 §11 与 `current.md`

> 未勾选项为 Phase 0 已记录偏差，不阻塞环境门结论；Phase 3 处理。

## 9. 常见失败与处置

| 现象 | 原因 | 处置 |
|---|---|---|
| `No valid Unity Editor license found` | 未登录/未激活 | Hub 登录激活；或 manual activation |
| batchmode 卡住/报工程被占用 | 编辑器 GUI 打开了同一工程 | 关闭该工程窗口再跑 |
| `targetSdk` 回读不是 36 | Unity 版本/枚举不支持 | 看失败 JSON 的 `error`（含回读值）；探针在 Export 前失败，记录实际值，Phase 3 用导出后补丁。2022.3.62f2 已实测接受 36 |
| `Gradle version incompatible with AGP` | Unity 自带 Gradle 与 AGP 版本错配 | 记录两者版本；用 Unity 自带 Gradle 重试，不改 AGP |
| `aapt2` 版本不匹配 | AGP 期望的 aapt2 与 build-tools 不一致 | 记录；必要时 `android.aapt2FromMavenOverride` 仅用于构建验证，不写入交付 |
| 许可/凭据误入日志 | 手工激活输出 | 检查 `prep/scratch/**` 日志，删除含凭据行；仓库内禁止任何 `.ulf`/`.alf` |
