# D26 · Phase 0 环境门结果报告

> 日期：2026-10-23 ｜ 执行：DSH ｜ 依据：`docs/D26-Unity引擎接入基线.md` §9
> 结论：**Phase 0 通过**。Unity 2022.3.62f2 + Android 工具链可用，空工程 Export Project 与 Gradle
> 构建验收 APK 均成功；4 项开放项已实测裁决，另有 4 处与基线的偏差已在 D26 Phase 1 回写（见 §5）。

## 1. 环境实测（`env.json` / `env.md`）

| 项 | 实测值 |
|---|---|
| 主机 | macOS 26.6.1 / arm64，磁盘 177 GB 可用 |
| Unity Hub | 3.22.4 |
| Unity CLI | `/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/MacOS/Unity` |
| `Unity -version` | `2022.3.62f2`（changeset `7670c08855a9`） |
| 许可 | ✅ Personal（`~/Library/Unity/licenses/UnityEntitlementLicense.xml`，日志 `Serial number assigned`，`Pro License: NO`） |
| AndroidPlayer | `/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer`（**在 Unity.app 之外**） |
| JDK | `…/AndroidPlayer/OpenJDK`（JDK home 本体，**无** `Contents/Home`），Temurin 11.0.14.1 |
| Android SDK（Unity 自带） | `…/AndroidPlayer/SDK`：platforms 34/35/**36**，build-tools 34.0.0，cmdline-tools 6.0 |
| NDK | `…/AndroidPlayer/NDK`，`23.1.7779620` |
| Gradle | `…/AndroidPlayer/Tools/gradle` 只有 `lib/`（7.5.1），**无 `bin/gradle`** |
| 外部 Android SDK | `$HOME/Library/Android/sdk`（platform 36、build-tools 36）；Phase 0 Gradle 验收未使用，Phase 1 起 `environment.json` 采用此外部 SDK |
| AVD | `Pixel_10` |

安装过程备注：官方 Android 模块 pkg 的 `preinstall` 写死 `/Applications/Unity/Unity.app`，在 Hub 布局下必然
`installer failed`；最终改用 Hub CLI `--headless install-modules -m android --childModules` 成功。

## 2. 空工程 Export（`Phase0Probe.cs`）

| 项 | 结果 |
|---|---|
| 命令结果 | `BuildResult.Succeeded`，0 error，28.1 s，182,416,815 B |
| 导出路径 | `prep/scratch/unity-phase0/probe/build/unity-export/` |
| 顶层 | `build.gradle`、`gradle/`、`gradle.properties`、`launcher/`、`local.properties`、`settings.gradle`、`unityLibrary/` |
| 版本 | `compileSdk 36`、`targetSdk 36`、`minSdk 23`（**2022.3 接受 targetSdk=36**） |
| 身份 | `applicationId com.linkcat.phase0probe`、`versionCode 1`、`versionName 1.0` |
| ABI / 后端 | `arm64-v8a`、IL2CPP |
| 体积 | 174 MB（`unityLibrary` 占 174 MB，其余可忽略） |
| `gradlew` | ❌ 不存在；`gradle/wrapper/gradle-wrapper.properties` 存在（无 wrapper jar） |
| `local.properties` | 存在，含 `sdk.dir=/Applications/Unity/...`（交付必须排除） |
| `ndkPath` | 写在 `launcher/build.gradle` 与 `unityLibrary/build.gradle`（绝对路径） |
| aapt2 | `gradle.properties` 写 `android.aapt2FromMavenOverride=/Applications/Unity/.../build-tools/34.0.0/aapt2` |
| jniLibs | 仅 `libmain.so`、`libunity.so`；**`libil2cpp.so` 不在导出里** |
| IL2CPP | `unityLibrary/src/main/Il2CppOutputProject/IL2CPP/build/deploy/il2cpp` 存在（约 170 MB 工具链） |

## 3. Gradle 构建 + D11 终检

在 `/tmp` 副本构建，未改交付导出：

```bash
JAVA_HOME=…/AndroidPlayer/OpenJDK
ANDROID_HOME=…/AndroidPlayer/SDK
gradle-7.5.1 -p /tmp/unity-build-verify assembleRelease --no-daemon   # BUILD SUCCESSFUL in 3m30s
```

| 检查 | 结果 |
|---|---|
| APK | `launcher/build/outputs/apk/release/launcher-release.apk`，7.7 MB |
| package / version | `com.linkcat.phase0probe` / code 1 / name 1.0 ✅ |
| SDK | compile 36 / target 36 / min 23 ✅ |
| native-code | `arm64-v8a` ✅ |
| IL2CPP | APK 内含 `lib/arm64-v8a/libil2cpp.so` ✅（Gradle 生成） |
| 权限 | **仅 `INTERNET`**（缺 `ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE`）⚠️ |
| BILLING | 无 ✅ |
| 图标资源 | 默认图标 `res/Qu.xml`；导出内为 `mipmap-mdpi/app_icon.png` + `ic_launcher_foreground/background.png` |
| sha256 | `e9e0b23f6c9844a1d746451f4ace3b965b39370f5ae7dd8f115b20d03c0ff2d4` |

## 4. 开放项裁决

| 开放项 | 结论 |
|---|---|
| 精确工具链路径 | 见 §1；**Hub 3.22 把模块放在编辑器根 `PlaybackEngines/`，不在 `Unity.app/Contents/` 内** |
| `compileSdk/targetSdk` 字段与补丁方式 | 导出 `*.gradle` 直接写 `compileSdkVersion 36` / `targetSdkVersion 36`；**无需补丁**，Unity 2022.3.62f2 接受 36 |
| 权限合并结果 | 默认导出仅 `INTERNET`；需在自定义 manifest 注入另外两条，且无 BILLING 需移除 |
| 图标资源名 | **`app_icon.png`**（不是 `ic_launcher`），另有 `ic_launcher_foreground/background.png` + `mipmap-anydpi-v26` |
| `gradlew` 是否生成 | **不生成**；只有 wrapper properties。构建入口用 Unity 自带 Gradle 7.5.1（`java -classpath Tools/gradle/lib/* org.gradle.launcher.GradleMain`） |
| `bundle.zip` 体积/过滤 | 174 MB，与指南 ~128 MB 同量级；需排除 `local.properties`、`gradle.properties` 的 aapt2 覆盖、`build.gradle` 的 `ndkPath` |

## 5. 与基线的偏差（Phase 0 当时结论；D26 Phase 1 已回写）

1. **`libil2cpp.so` 位置**：D26 §6.8 `validate` 要求 `jniLibs/*/libil2cpp.so`，但 Export Project 不含它；
   它在 Gradle 构建时生成。应改为：导出侧校验 `libunity.so`/`libmain.so` + `Il2CppOutputProject/.../deploy/il2cpp`；
   `libil2cpp.so` 在 APK 终检（badging/zip 列表）校验。
2. **图标名**：按 `app_icon.png` 写入；`ic_launcher_*` 仅作 adaptive 图标配套，不改检查口径。
3. **绝对路径**：导出本身带制作机路径（`local.properties`、`gradle.properties`、两个 `build.gradle` 的 `ndkPath`）。
   交付包必须剥离/改写；基线“不手工改 ndkPath/aapt2”与指南“交付工程可被他人构建”冲突，需要在 §7.2
   明确：**package 阶段移除 `local.properties` 与 aapt2 覆盖，`ndkPath` 行按需剔除**（Phase 3 决定）。
4. **Gradle 入口**：没有 `gradlew`，`Tools/gradle` 无 `bin`；`build-verify` 固定用
   `java -classpath <AndroidPlayer>/Tools/gradle/lib/* org.gradle.launcher.GradleMain` + Unity JDK 11。

其他细节：`unityLibrary/src/main/Il2CppOutputProject` 内上游 `mono-log-darwin.c`、`bee_backend` 二进制含
`/Users/` 字样（上游自带，非制作机泄漏），`package` 扫描需白名单该前缀。

### 5.1 构建平台边界（2026-10-23 已确认）

本系统是**本机生产系统**，只跑在 macOS arm64，没有 Windows/Linux 构建需求。因此：

- 交付 Export Project 的“可 Gradle 重建”只在本机工具链（Unity 2022.3.62f2 / JDK 11.0.14.1 /
  NDK 23.1.7779620 / Gradle 7.5.1）下承诺；
- `Il2CppOutputProject/IL2CPP/build/deploy/il2cpp` 与 `bee_backend/mac-arm64/` 是宿主二进制，
  **不追求跨平台**，也不为此增加回退分支；
- `bundle.zip` 必须同时保留 `IL2CPP/build/deploy/`（约 85MB）与 `Source/il2cppOutput/`（预生成 C++，约 53MB），
  否则构建方无法重建；
- 该边界已回写 D26 §3（决策表）、§4.2（范围）、§5.4（不变量 9）、§6.8（build-verify/package/validate）、
  §7.2（必须保留）、§7.5（重建环境）、§11（风险表与开放项）。

## 6. 产物

| 文件 | 说明 |
|---|---|
| `prep/unity-phase0/env.json` / `env.md` | 环境实测（本次） |
| `prep/unity-phase0/export-fixture.json` / `.md` | 导出结构 + APK 终检 fixture |
| `prep/unity-phase0/Phase0Probe.cs` | 空工程 Export 探针 |
| `prep/unity-phase0/inspect_export.py` | 结构/APK 检查器（只读） |
| `prep/scratch/unity-phase0/` | 探针工程、导出、日志、验收 APK（gitignore） |

## 7. 后续（Phase 1/2 与 Phase 3 Step 0/1/2 已完成，Step 3–7 待实施）

Phase 1 已于 2026-10-24 完成：`engines.py` + `config/environment.json` 的 `unity` 段按 §1 实测路径填写；
Unity 独立模板（17/92）与 prompt `--engine`/`--unity-version` 已落地；D26 §6.8/§7.2/§7.5 的
libil2cpp/图标/绝对路径/平台边界偏差已回写基线。

Phase 2 已于 2026-10-24 完成：dispatcher `--engine`/`engine.json`/run-summary/status/resume/env、preflight
分引擎、TUI 引擎选择/看板/ZIP 名已落地。Phase 3 Step 0/1/2 已完成：`pipeline/unity_android_pipeline.py`
v1.0.0 的 `--version`/`validate`/`new-project`/`test`/`export` 与 Editor C# 已落地，空工程建工程/测试/导出
冒烟通过；`build-verify`/`package`/`verify-bundle` 待 Step 3–5，`unity_pipeline.sha256` 待 Step 6 回填。
Phase 0 探针与工具随后加固：非空导出目录拒绝、`Arg` 缺值报错、targetSdk 回读不一致退出 1、路径全量脱敏、
缺失 APK 失败。

下一步为 Phase 3 Step 3：sanitize + `package` + `verify-bundle`；本报告保留 Phase 0（2026-10-23）当时结论。
