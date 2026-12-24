# 交付合同（Cocos）

版本：v1（2026-11-09，D35 阶段 B）
适用：Cocos Creator 3.8.8 任务
读取时机：**开工前读一次，构建（`export`/`build`）前再读一次。**
冲突裁决（全仓库统一）：模板「零、红线」> 任务级「设计方向」「玩法蓝图」与任务参数 > 本合同 > prompt 其余部分。

---

## 1. 公共脚本管理的文件（项目不得改写）

公共脚本统一管理 `build/android/proj/settings.gradle`、根 `build.gradle`、`native/engine/android/app/build.gradle`、`native/engine/android/instantapp/build.gradle`、`build/android/proj/cfg.cmake`，以及 `native/engine/android/app/AndroidManifest.xml` 中的计费权限移除指令（`xmlns:tools` + 唯一一行 `<uses-permission android:name="com.android.vending.BILLING" tools:node="remove"/>`）。

- 项目不得在脚本处理后再手工改写这些文件（含清单里的该指令）。
- 工程自身也不得声明计费权限或计费依赖。
- 构建时只通过参数或环境变量传入 Cocos 引擎路径；不得将 SDK、NDK、JDK、Cocos、签名或制作机路径写入交付工程。
- 检查 ZIP 内容时不得受 `.gitignore` 影响而跳过 `build/`。

## 2. 两个根 Gradle 文件基准

以**公共脚本内置的基准模板**为准（不依赖任何外部示例工程路径）。公共脚本必须按内置基准生成并校验：

- `settings.gradle` 直接通过 `NATIVE_DIR` 定位 `app`/`instantapp`，只允许工程名和 `libservice` 模块存在性随工程变化；
- 根 `build.gradle` 固定使用公共脚本内置的 Android Gradle Plugin 版本（当前 8.10.1，以公共脚本常量与构建校验为准；`--version` 只输出流水线版本，不输出 AGP），并直接执行 `apply from: NATIVE_DIR +"/build.gradle"`。

不得引入 `gradle.ext.NATIVE_DIR`、`gradle.ext.RES_PATH` 等替代路径合同。普通 Gradle 构建成功但不符合该基准时仍判定失败。

## 3. bundle.zip 工程布局

`bundle.zip` 内直接以 Cocos 工程根目录布局，至少保留：

- `assets/`
- `settings/`
- `package.json`
- `native/engine/android/`
- `native/engine/common/` 及实际构建所需的其他原生文件
- `build/android/proj/`（含 `gradle.properties`、`gradlew`、`gradle/wrapper/`）
- `build/android/data/`（或 `build/android/assets` 指向 `data`）及构建所需的其他导出文件
- 工程必需的其他项目配置（`tsconfig.json`、`.creator/` 等）

外层 ZIP 不再额外提供 `cocos-project/` 或 `android-export/`，内层 `bundle.zip` 也不使用这两个平级目录存放重复工程。不得只创建同名空目录或空文件通过检查。

## 4. gradle.properties 约束

`build/android/proj/gradle.properties` 必须保留融合脚本要求的配置，并先核对其实际约束：

- 必须且只能各有一条 `RES_PATH=`、一条 `NATIVE_DIR=`、一条 `APPLICATION_ID=`；
- `APPLICATION_ID` 等于本任务包名；
- `PROP_COMPILE_SDK_VERSION`、`PROP_TARGET_SDK_VERSION` 固定为 `36`、`PROP_MIN_SDK_VERSION` 固定为 `24`，且 `PROP_ENABLE_INSTANT_APP=false`（由公共脚本写入并校验，项目不得改写）；
- `RES_PATH`、`NATIVE_DIR` 使用相对 `build/android/proj` 的路径（当前固定为 `RES_PATH=..`、`NATIVE_DIR=../../../native/engine/android`，以公共脚本校验为准；融合脚本装配时会覆写为工作区内的路径），不得写入制作机绝对路径；
- `settings.gradle` 和根 `build.gradle` 必须通过公共脚本内置基准模板校验，不能用项目自定义桥接代码替代。

## 5. 路径可迁移

由公共脚本在 Android 导出和工程组装时处理路径可迁移性，保留 Gradle Wrapper 及必要构建配置，清除制作机器绝对路径。SDK、NDK、Cocos 引擎等环境依赖只在命令执行时提供，在 ZIP 外说明准备方法。不能把路径处理推迟成“压缩前随意替换字符串”。

## 6. 融合输入兼容边界

本任务只交付融合输入游戏，不执行后续 APK 融合、加密注入、服务器发布或融合脚本的一键 APK/AAB 发布流程。

- 融合脚本的 `init-project` 需要“完整 Cocos 工程 + 二层 APK”；
- `assemble` 会复制工程（忽略 `.git`、`.gradle`、`.idea`、`build`、`library`、`local`、`node_modules`、`temp` 与 `*.iml`）后单独复制 `build/android`，并改写 `RES_PATH`、`NATIVE_DIR`、`APPLICATION_ID`；
- 本次交付的 `bundle.zip` 只提供完整工程；若没有后续融合所需的二层 APK，只能报告已验证的输入结构兼容范围，不能声称完整融合通过。

## 7. 工具链变更

如 Cocos 模板、融合脚本或工具链变更导致公共脚本不兼容，必须如实报告。不得为单个游戏绕过公共脚本；经人工确认后只升级公共脚本，并对受影响任务重做导出、构建、打包和证据。

## 8. ZIP 禁入项

内外两层 ZIP 均不包含：原参考图、验收报告、校验清单、日志、缓存、临时文件、凭证、`.env`、签名私钥、keystore（`.jks`/`.keystore`/`.p12`）、证书（`.pem`/`.crt`）、APK/AAB、本机绝对路径。

**打包前必须对两层包逐项扫描并确认无上述对象；测试签名材料只能保存在 ZIP 外。** 清理缓存时不得误删 `build/android/` 下必需的导出文件。

## v3 最终 APK 与封包

封包使用本单最后构建的工程。首次交付、内包改变或缺少凭据时，从新外包取出 bundle.zip 并调用公共脚本独立重建；仅同任务、同内包、同流水线版本和指纹可复用已有成功记录。每次重封都复核实际八项、标题、启动图标与内外包指纹。 运行方式见本单模板第五节，三份指纹记录存于 evidence/test-results/。
