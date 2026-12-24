# D26 · Phase 3 实施报告

> 日期：2026-10-26｜执行：DSH｜依据：[`docs/D26-Unity引擎接入Phase3实施方案.md`](../../docs/D26-Unity引擎接入Phase3实施方案.md)
> 结论：**Phase 3 通过**（Step 0–7 完成；空工程六步冒烟与全新目录 `--rebuild` 均通过）。
> 边界：本阶段完成的是**公共脚本 / Editor 骨架 / fixture / 空工程冒烟**；**不宣称 Unity 真实游戏端到端通过**，真实试点仍属 Phase 4。

## 1. 环境

- 主机：macOS Darwin 25.6.0，arm64。
- Unity：2022.3.62f2（Unity Hub 安装，CLI `Unity.app/Contents/MacOS/Unity`）。
- JDK：Unity 自带 OpenJDK **11.0.14.1**。
- Android SDK：`/Users/openclaw/Library/Android/sdk`，platform `android-36`。
- build-tools：**36.0.0**（`export` / `build-verify` / `verify-bundle --rebuild` 统一）。
- NDK：Unity 自带 **23.1.7779620**（`PlaybackEngines/AndroidPlayer/NDK`）。
- Gradle：Unity 自带 **7.5.1** launcher（`java -classpath <AndroidPlayer>/Tools/gradle/lib/* org.gradle.launcher.GradleMain`）。
- AGP：7.4.2（Unity 导出工程固定）。
- Unity pipeline：`pipeline/unity_android_pipeline.py` **v1.1.0**；`config/environment.json` 的 `unity_pipeline.sha256` 已回填 `d1dace0daaf4831a7c8a38cd5ced308540c5c27fd9e2411b9185ec37f1fc78c9`。

## 2. Fixture

- 命令：`/opt/homebrew/Caskroom/miniconda/base/bin/python3 -m pytest pipeline/test_unity_android_pipeline.py -q`
- 结果：**98 passed / 24 subtests passed**（Step 5 新增 2 个用例：`export` 统一 build-tools、`verify-bundle --rebuild` 编排）。
- 覆盖：`validate`、`sanitize`、`package`、`verify-bundle`、`build-verify`、APK/badging 合同、CLI/mock、zip 安全与确定性。

## 3. 空工程六步

执行脚本：`prep/scratch/unity-phase3/run-step5-smoke.sh`（gitignored）。
顺序：`new-project → test → export → build-verify → package → verify-bundle --rebuild`，随后再执行一次 `export`。

| 步骤 | exit | 耗时 | 关键产物 | 结果 |
|---|---:|---:|---|---|
| `new-project` | 0 | 14 s | `probe/`、`build/unity-prepare.json` | 通过 |
| `test` | 0 | 5 s | `evidence/test-results/unity-editmode.xml`（total=1/passed=1） | 通过 |
| `export` | 0 | 21 s | `probe/build/unity-export/` | 通过；build-tools 36.0.0（rewrites=2） |
| `build-verify` | 0 | 121 s | `evidence/acceptance.apk`、`evidence/test-results/apk-badging.{txt,json}` | 通过；D11 全项 |
| `package` | 0 | 5 s | `delivery-staging/bundle.zip` | 通过；2212 条目 |
| `verify-bundle --rebuild` | 0 | 47 s | 全新临时目录解压 + 重建 APK | 通过；D11 全项；不依赖原导出 |
| 再次 `export` | 0 | 12 s | `probe/build/unity-export-repeat/` | 通过；源码可再导出 |

构建日志：`prep/scratch/unity-phase3/step5/evidence/build-logs/gradle-verify.log`（`BUILD SUCCESSFUL in 1m 58s`，79 tasks）；
复验日志：`prep/scratch/unity-phase3/step5/verify/logs/verify-bundle.log`（`rebuild: ok`）。

## 4. bundle.zip

- 路径：`prep/scratch/unity-phase3/step5/delivery-staging/bundle.zip`
- 大小：**53,300,862 B**；解压后 **182,392,302 B**；条目 **2212**；SHA-256：
  `1b9249d26d2bc9ba4acf1ba531a168fd8cda7689cab20821e2a6b7d35bccb09b`
- 第一层：`build.gradle`、`gradle/`、`gradle.properties`、`launcher/`、`settings.gradle`、`unityLibrary/`
- 禁止项扫描：`local.properties`、`aapt2FromMavenOverride`、`ndkPath`、源码目录、模块 `build/`、
  APK/AAB/OBB、keystore、`.claude/` **全部未命中**。
- IL2CPP：`build/deploy` **325** 条目、`Source/il2cppOutput` **76** 条目；`il2cpp` 与 `bee_backend` 执行位均保留。
- 内嵌 Gradle 合同：compileSdk 36、targetSdk 36、minSdk 24、buildToolsVersion 36.0.0、applicationId
  `com.linkcat.phase3step5`；两个模块一致。

## 5. acceptance.apk

- 路径：`prep/scratch/unity-phase3/step5/evidence/acceptance.apk`
- 大小：**8,096,263 B**；SHA-256：
  `83188e0f66ced61d54f8880d672c9d397b26bf7017bf13fe1ecf65b0dfc8390d`
- badging：package `com.linkcat.phase3step5`、versionCode 1、versionName 1.0；
  compileSdk 36、targetSdk 36、minSdk 24。
- 权限：恰好三条（`INTERNET`、`ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE`）。
- native-code：`arm64-v8a`；APK 内 `lib/arm64-v8a/libil2cpp.so`、`libunity.so`、`libmain.so` 均存在。
- 计费：`billing=false`（`classes*.dex` 无 `com/android/billingclient`）。
- 图标：五档 `app_icon.png`（48/72/96/144/192）由正式 `icon.png` 同源缩放。

### 全新目录重建

`verify-bundle --rebuild` 在复制到 `verify/bundle.zip`、原导出目录被移走后执行：

- 重建 APK：**8,099,155 B**；SHA-256：
  `8735f6494966ef66497da322f80012af99d44935adc49448f69b11ca1019e3ab`
- D11 全项通过；build-tools 36.0.0；NDK 23.1.7779620；Gradle 7.5.1；Java 11.0.14.1。
- 重建 APK 与首次 APK 非逐字节相同，属正常构建产物差异；两者均通过同一 D11 合同。

## 6. 预检与回归

- `python3 -m pi_factory.dispatcher preflight --engine unity`：**46/46 通过**（登录 shell，`OPENROUTER_API_KEY` 可用）。
  `unity.pipeline.path/sha256/version/contract` 全绿。
- 沙箱非登录 shell 下仅 `openrouter_api_key` 缺失（环境变量问题，不是 Unity pipeline 合同失败）。
- 全量回归：
  `pytest tests pipeline/test_cocos_android_pipeline.py pipeline/test_unity_android_pipeline.py -q`
  → **876 passed / 35 skipped / 381 subtests passed**（112.23 s）。
- Cocos pipeline / 模板 / 预检项名称与顺序未改；Cocos SHA 未变。

## 7. 偏差与裁决

- **build-tools 统一（Step 5 关闭）**：`export` 现在从 `--android-sdk` 选择 36.0.0（或最高 36.x），
  在导出后统一改写两个模块的 `buildToolsVersion`；`build-verify` / `verify-bundle --rebuild` 使用同一版本。
  实测导出与复导出均为 36.0.0，六步冒烟不再出现 34/36 偏差。
- **`verify-bundle --rebuild`（Step 5 关闭）**：从全新解压目录注入 `local.properties`/aapt2，复用
  `build_release_apk`，构建后做同一 D11 终检；不改 bundle，不依赖原导出目录。
- **图标机制（Step 2b 已裁决）**：Unity 2022.3 拒绝 `Assets/Plugins/Android/res`；采用
  `PlayerSettings.SetIconsForTargetGroup` + 导出后五档 PNG 规范化并移除 anydpi XML。
- **权限（Step 2b/4 已裁决）**：自定义 manifest 合并出恰好三条权限，BILLING 仅 `tools:node="remove"`。
- **minSdk（2026-10-26 合同修订）**：23→24；Phase 0/早期 Step 4 的 23 为历史值，不追溯。

## 8. 已知限制

- 未做真实游戏、游戏代码、AVD/真机安装运行、截图/录屏；这些属于 Phase 4。
- 未生成外层 `<任务编号>-unity.zip`、`manifest.json`、正式五张商店图；属于 Phase 4。
- 不承诺 APK 逐字节可复现；只承诺同一 D11 合同与同一工具链组合下可重建通过。
- 只支持本机 macOS arm64；跨平台重建不在 Phase 3 范围。
- `export` 的 raw 导出仍保留 `local.properties`、aapt2 覆盖与 `ndkPath`（`validate --mode raw` 允许）；
  `package` 负责剥离，`build-verify` / `--rebuild` 在临时副本注入本机路径。

## 9. 结论

**Phase 3 完成的是脚本 / Editor 骨架 / fixture / 空工程六步冒烟与独立重建。**
Unity 公共 pipeline 的六个生产命令与 `validate` 均已可执行、可校验、可复验；
`unity_pipeline.sha256` 已回填且 Unity preflight 的 pipeline 合同项全绿。

**不得据此宣称“Unity 端到端通过”**；真实游戏生产、外层交付 ZIP、运行验收仍待 Phase 4。
