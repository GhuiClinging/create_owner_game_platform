# Phase 0 Export 结构实测

> 注：本文件是 2026-10-23 Phase 0 快照；`libil2cpp.so` 不在 Export Project（由 Gradle 生成），
> jniLibs 表按导出侧必需两件（`libunity.so`/`libmain.so`）修正。

- 导出目录：`prep/scratch/unity-phase0/probe/build/unity-export`
- 总体积：174.0 MB
- 缺失必需项：无
- gradlew：无；gradle wrapper：有
- local.properties：有（package 需排除）
- IL2CPP deploy 二进制：有
- 制作机绝对路径：6 个文件

## 顶层

- `build.gradle`
- `gradle.properties`
- `gradle/`
- `launcher/`
- `local.properties`
- `settings.gradle`
- `unityLibrary/`

## Gradle 字段

| 字段 | 值 |
|---|---|
| `applicationId` | `com.linkcat.phase0probe` |
| `versionCode` | `1` |
| `versionName` | `1.0` |
| `compileSdkVersion` | `36` |
| `targetSdkVersion` | `36` |
| `minSdkVersion` | `23` |
| `ndkPath` | `/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/NDK` |
| `gradlePluginVersion` | `None` |
| `aapt2FromMaven` | `/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/SDK/build-tools/34.0.0/aapt2` |
| `abiFilters` | `['arm64-v8a']` |

## 权限

- `unityLibrary/src/main/AndroidManifest.xml`：android.permission.INTERNET
- `launcher/src/main/AndroidManifest.xml`：无

## jniLibs

| ABI | .so | 必需两件 | 体积 |
|---|---|---|---|
| arm64-v8a | libmain.so, libunity.so | ✅ | 8.8 MB |

## 图标资源

- `launcher/src/main/res/mipmap-mdpi/app_icon.png`
- `launcher/src/main/res/mipmap-mdpi/ic_launcher_foreground.png`（ic_launcher 同名前缀）
- `launcher/src/main/res/mipmap-mdpi/ic_launcher_background.png`（ic_launcher 同名前缀）

## 体积明细

| 顶层项 | MB |
|---|---|
| `build.gradle` | 0.0 |
| `gradle` | 0.0 |
| `gradle.properties` | 0.0 |
| `launcher` | 0.0 |
| `local.properties` | 0.0 |
| `settings.gradle` | 0.0 |
| `unityLibrary` | 174.0 |
