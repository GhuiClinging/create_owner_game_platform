# 交付合同（Unity）

版本：v1（2026-11-09，D35 阶段 B）
适用：Unity 2022.3 任务
读取时机：**开工前读一次，`export` / `build-verify` 前再读一次。**
冲突裁决（全仓库统一）：模板「零、红线」> 任务级「设计方向」「玩法蓝图」与任务参数 > 本合同 > prompt 其余部分。

---

## 1. Editor 生产骨架（公共脚本注入，项目不得修改）

公共脚本在 `new-project`/`export` 前注入并刷新以下脚本；项目不得修改，证据记录其 SHA：

- `pipeline/unity/editor/LinkCatUnityPipeline.cs`
  - `PrepareProject`：2D 模式、方向、targetSdk 36、minSdk 24、IL2CPP、ARMv7 + ARM64（两者必须同时勾选）、关闭 AAB/split；创建 `Assets/Scenes/Main.unity`（空场景即可，启动用 `[RuntimeInitializeOnLoadMethod]`）并加入 Build Settings；创建 `Assets/Scripts`、`Assets/Resources/Art|Audio|Fonts`、`Assets/Tests/EditMode`；写入稳定 `GameBootstrap.cs`（先显示公共启动加载条最长 8 秒，收到 `StayedInOuter` 提前结束，再调用 `GameApp.Start()`）；注入 `LinkCatLoadingScreen.cs` 与 `PlatformEvents.cs` 固定契约；添加 `com.unity.test-framework`、`com.unity.ugui` 等必要包；不添加 IAP/Ads/Analytics/UGS。
  - `ExportAndroid`：从命令行参数读取 applicationId/versionName/versionCode/orientation；设置 PlayerSettings；每次导出前刷新 `GameBootstrap.cs`（Python 侧同时注入 `LinkCatLoadingScreen.cs`，旧工程 re-export 也会获得启动加载条）；`BuildPipeline.BuildPlayer` 且 `exportAsGoogleAndroidProject=true`，输出到 `build/unity-export`；不生成 APK/AAB。
- `pipeline/unity/editor/LinkCatAssetPostprocessor.cs`：把 `Assets/Resources/Art/**` 的纹理设为 Sprite（2D/UI、无 mipmap、无压缩）。
- `pipeline/unity/runtime/LinkCatLoadingScreen.cs`：D30 启动加载条（纯运行时 uGUI，不使用游戏资源）；由 `inject_runtime_scripts` 复制到 `Assets/Scripts/`，随 `Assembly-CSharp` 编译。

## 2. Export Project 布局

交付的 `bundle.zip` **只装 Unity Export Project**，根目录直接是：

```text
launcher/
unityLibrary/
settings.gradle
build.gradle
gradle.properties
gradle/
```

不能套 `production/<project-slug>/`，不能包含 `Assets/`、`ProjectSettings/`、`Packages/`（源码工程），也不能包含 `launcher/build/`、`unityLibrary/build/`、`.gradle/`、`.idea/`、`symbols/`、`local.properties`、APK/AAB/OBB、keystore、日志、签名材料或制作机绝对路径。

必须保留：

- `unityLibrary/src/main/jniLibs/arm64-v8a/{libunity,libmain}.so` 与 `unityLibrary/src/main/jniLibs/armeabi-v7a/{libunity,libmain}.so`（两个 ABI 缺一不可）；
- `unityLibrary/src/main/Il2CppOutputProject/IL2CPP/build/deploy/`（含 `il2cpp` 可执行与 `bee_backend/mac-arm64/`）；
- `unityLibrary/src/main/Il2CppOutputProject/Source/il2cppOutput/`（预生成 C++）；
- `launcher/`、`unityLibrary/`、`settings.gradle`、`build.gradle`、`gradle.properties`。

**Export Project 没有 `libil2cpp.so`**：它由 Gradle 构建时生成，`libil2cpp.so` 只在本地验收 APK 的 zip 列表里校验。不要因为导出目录没有它就判定失败，也不要手工补一个假的 `.so`。

**不生成 `gradlew` 是正常的**：导出只有 `gradle/wrapper/gradle-wrapper.properties`。`build-verify` 固定用 Unity 自带 Gradle 的 launcher 方式（`java -classpath <AndroidPlayer>/Tools/gradle/lib/* org.gradle.launcher.GradleMain` + Unity JDK 11），不得要求 `gradlew`、不得下载或替换 Gradle 版本。

源码工程保留在 `production/<project-slug>/`，用于重新 Export、复盘和证据；源码与本地验收 APK 都不进 `bundle.zip`，也不进外层 ZIP。

## 3. 身份写入

由公共脚本把标准 Editor 脚本注入/刷新到源码工程，再把身份写入源码与导出：`applicationId`、`versionCode=1`、`versionName="1.0"`、方向、应用名。构建方覆盖身份时必须是幂等的。不得在脚本处理后再手工改写公共脚本管理的 Gradle 文件或 `unityLibrary/AndroidManifest.xml`。

## 4. Android 合同

- **本地验收 APK**：compileSdk=36、targetSdk=36、minSdk=24；权限恰好 `INTERNET`、`ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE`；无 `com.android.vending.BILLING`、无 `com.android.billingclient`；IL2CPP、ARMv7 + ARM64（`aapt2 dump badging` 的 `native-code` 必须同时含 `arm64-v8a` 与 `armeabi-v7a`）；无 AAB/OBB/split；`aapt2 dump badging` 摘要写入 `evidence/test-results/`。
- **交付 Export Project**：targetSdk ≥36、minSdk=24（`_check_sdk` 要求恰好 24）、IL2CPP、ARMv7 + ARM64（两个 ABI 的 `jniLibs` 缺一不可）、无 AAB/split；最终权限集合、签名、版本由构建方装配时处理。本系统仍不得主动引入额外权限或计费代码。
- 权限合并由公共脚本用自定义 manifest 幂等完成；不得删除或改写 `unityLibrary/AndroidManifest.xml` 的既有内容来“凑”权限。

## 5. 图标

正式 `icon.png` 为 `1024×1024` PNG，无透明外边距，按「设计方向」的 icon 构图类型设计，不得烘焙圆角；除「玩法名称标签」外不得烘焙任何文字。

公共脚本把图标复制到 `Assets/Editor/LinkCat/PipelineIcon.png`，由 `ExportAndroid` 通过 `PlayerSettings` 应用到源码工程；导出后由公共脚本在 `launcher/src/main/res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/app_icon.png` 写入同源五档（48/72/96/144/192），并移除 `mipmap-anydpi-v26` 的 adaptive XML，保证 Export Project 与本地 APK 使用本次图标。

Unity 2022.3 已移除 `Assets/Plugins/Android/res`，**不得写该目录**；Unity 的图标资源名实测为 `app_icon.png`，不是 `ic_launcher.png`。若构建方要求 adaptive icon 配套，保留 `ic_launcher_foreground/background`，但检查口径不变。

## 6. 构建平台边界

本系统只支持本机 **macOS arm64** 生产；IL2CPP 的 `il2cpp` 与 `bee_backend/mac-arm64/` 是宿主二进制，`build-verify` 只在本机承诺可用。不做 Windows/Linux 回退，不承诺跨平台重建；其他平台如需构建，由接收方自行用 Unity 重新导出。

## 7. 融合与发布

本任务只交付 Unity Export Project，不执行 APK 融合、加密注入、服务器发布或一键发布流程。**不承诺与现有融合脚本兼容**；不得声称“融合通过”。

## 8. 工具链变更

如模板、工具链或 Unity 版本变更导致公共脚本不兼容，必须如实报告；不得为单个游戏绕过公共脚本。

## 9. ZIP 禁入项

内外两层 ZIP 均不包含：原参考图、验收报告、校验清单、日志、缓存、临时文件、凭证、`.env`、签名私钥、keystore（`.jks`/`.keystore`/`.p12`）、证书（`.pem`/`.crt`）、APK/AAB/OBB、本机绝对路径。

**打包前必须对两层包逐项扫描并确认无上述对象；测试签名材料只能保存在 ZIP 外。** 清理缓存时不得误删 Export Project 中必需的 IL2CPP 工具链文件。

## v3 最终 APK 与封包

封包使用本单最后构建的工程。首次交付、内包改变或缺少凭据时，从新外包取出 bundle.zip 并调用公共脚本独立重建；仅同任务、同内包、同流水线版本和指纹可复用已有成功记录。每次重封都复核实际八项、标题、启动图标与内外包指纹。 运行方式见本单模板第五节，三份指纹记录存于 evidence/test-results/。
