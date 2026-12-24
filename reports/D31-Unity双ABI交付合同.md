# D31 · Unity 双 ABI 交付合同实施报告

> 日期：2026-11-03｜状态：**已完成**
> Pipeline：`pipeline/unity_android_pipeline.py` v1.5.0 / SHA-256
> `719dee1b8aa728e8b6a336254aaec45e9ab587f4a3fa9fa53bd5167313e9d888`
> 设计依据：[`docs/D31-Unity双ABI交付合同.md`](../docs/D31-Unity双ABI交付合同.md)
> 需求依据：[`example/unity导出/外层unity导出与交付.md`](../example/unity导出/外层unity导出与交付.md)

## 1. 结论

Unity 导出/交付合同已从“仅 ARM64”收紧为 **`arm64-v8a` + `armeabi-v7a` 必须同时存在**，并在
Editor、jniLibs、两个 Gradle `abiFilters`、bundle、APK badging 与 `lib/<abi>/*.so` 全链路强制。
空工程六步与真实游戏 `midas-croupier` 五步 re-export 均通过；APK/bundle 均确认双 ABI。
Cocos 未改（其 ABI 仍由构建方按二层 APK 注入）；历史单 ABI 证据未改写。

## 2. 代码与测试改动

| 文件 | 改动 |
|---|---|
| `pipeline/unity/editor/LinkCatUnityPipeline.cs` | `RequiredArchitectures = ARMv7 \| ARM64`；`ApplyAndroidSettings` 设置双 ABI；两处回读要求两个位；结果 JSON 增加 `targetAbis`；按位输出 ABI 名 |
| `pipeline/unity_android_pipeline.py` | `PIPELINE_VERSION=1.5.0`；新增 `REQUIRED_ABIS`/`jni_abi_dir()`；`validate_export`、`_check_abi`、`_check_editor_settings`、`validate_bundle`、`assert_apk_contract` 全部双 ABI；新增 `abis`/`libil2cppByAbi` 证据字段；超时 5400s、bundle 告警上限 600 MiB |
| `config/environment.json` | `unity_pipeline.version=1.5.0`、`required_abis=[arm64-v8a, armeabi-v7a]`、新 SHA |
| `pi_factory/preflight.py` | `unity.pipeline.contract` 增加 `REQUIRED_ABIS` 与基线比对；预检仍 66 项 |
| `pipeline/test_unity_android_pipeline.py` | fixture 默认双 ABI；新增缺 v7 jniLibs/lib、Gradle 缺 v7/未知 ABI、Editor `targetAbis` 缺 v7/缺字段、APK 缺 v7 badging/lib、bundle 缺 v7 lib 等负例；C# 源码不变量测试 |
| `tests/test_preflight.py` | 合成 pipeline/env 增加 `REQUIRED_ABIS`；新增 ABI 漂移/缺字段负例 |
| `tests/test_engines.py` | 版本 1.5.0、冻结 SHA、样例 env 的 `required_abis` |
| `tests/test_prompt.py` | Unity 模板双 ABI 文本断言 |
| `tests/test_d31_evidence.py` | 新增归档证据回归测试：严格解析 `reports/D31-evidence/**/*.json`，断言文件集合与关键字段，尾部混入 `real/user/sys` 会失败 |
| `templates/交付ZIP生产Prompt-v3-unity.md` | `PrepareProject`、Export Project 合同、本地验收 APK、自检步骤改为双 ABI 必须同时存在 |

## 3. 验证结果

### 3.1 单测与预检

- `python3 -m pytest tests pipeline -q`：**947 passed / 38 skipped / 417 subtests**；新增
  `tests/test_d31_evidence.py`（2 tests / 14 subtests）严格校验归档 JSON 与关键字段。
- 登录 shell 下 `python3 -m pi_factory.preflight --engine unity --unity-version 2022.3.62f2`：
  **ok=true，66 项全绿**；`unity.pipeline.sha256`、`unity.pipeline.version`、`unity.pipeline.contract`
  均通过（contract detail 为 `compile/target/min/permissions/abis 与基线一致`）。
- 说明：空工程/真实构建在 v1.5.0 上完成；随后仅把 `jni_abi_dir()` 从常量区移到函数区（无行为变化）
  并重算 SHA。最终 SHA `719dee1b…` 上已复跑 `validate --mode raw`（`abiFilters` 两个 ABI）与
  `verify-bundle`（无 rebuild，`ok=true`），全量回归与 preflight 也在最终 SHA 上通过。

### 3.2 空工程六步冒烟

路径：`output/26-11-03/d31-smoke/production/empty/`；日志与 JSON 在
`output/26-11-03/d31-smoke/evidence/build-logs/`。

| 步骤 | 结果 | 关键数据 |
|---|---|---|
| `new-project` | 通过 | `architectures="ARMv7, ARM64"`、`targetAbis=["arm64-v8a","armeabi-v7a"]` |
| `test` | 通过 | total=1 / passed=1（空工程临时补 `GameApp.cs`、`SmokeTest.cs`、`EditMode.Tests.asmdef`，仅用于跑通骨架） |
| `export` | 通过 | 39.80s；export 322,528,714 B；`targetAbis`/`abiFilters` 均为两个 ABI |
| `build-verify` | 通过 | 261.91s；APK 23,970,470 B / SHA `0d4c1ef2…`；`native-code=arm64-v8a,armeabi-v7a`；`libil2cppByAbi` 两项 true |
| `package` | 通过 | 11.93s；bundle 78,337,104 B / SHA `8dc6d2c4…`；解压 322,529,434 B、2316 条目；`abiFilters` 两个 ABI |
| `verify-bundle --rebuild` | 通过 | 152.41s；重建 APK 23,969,454 B / SHA `61652189…`；两个 ABI 均通过 |

产物核对：

```text
jniLibs/arm64-v8a/{libunity,libmain}.so
jniLibs/armeabi-v7a/{libunity,libmain}.so
launcher/build.gradle:      abiFilters 'armeabi-v7a', 'arm64-v8a'
unityLibrary/build.gradle:  abiFilters 'armeabi-v7a', 'arm64-v8a'
APK native-code: 'arm64-v8a' 'armeabi-v7a'
APK lib/<abi>/{libil2cpp,libunity,libmain}.so 共 6 件
```

### 3.3 真实游戏 re-export

源：`output/26-11-02/blackjackxan51znoi9ou/production/midas-croupier` 复制到
`output/26-11-03/d31-smoke/production/midas-croupier`（排除 `Library/Logs/Temp/UserSettings/build`）。
真实工程不跑 `new-project`（目录非空），执行五步；身份沿用
`com.iblackjackfcsw.oliylaay` / `MIDAS CROUPIER` / `1.0` / `LANDSCAPE`。

| 步骤 | 结果 | 关键数据 |
|---|---|---|
| `test` | 通过 | 45/45；18.21s |
| `export` | 通过 | 32.73s；export 444,175,589 B；`targetAbis`/`abiFilters` 均为两个 ABI |
| `build-verify` | 通过 | 267.43s；APK 67,206,936 B / SHA `60376402…`；两个 ABI、`libil2cppByAbi` 两项 true |
| `package` | 通过 | 14.10s；bundle 126,430,086 B / SHA `ab29fdcf…`；解压 444,188,606 B、2419 条目 |
| `verify-bundle --rebuild` | 通过 | 275.49s；重建 APK 67,191,004 B / SHA `23363ec6…`；两个 ABI 均通过 |

证据：

- `output/26-11-03/d31-smoke/evidence/real-build-logs/{test,export,build-verify,package,verify-bundle}.json`
- `output/26-11-03/d31-smoke/evidence/real-acceptance.apk`
- `output/26-11-03/d31-smoke/real-delivery-staging/bundle.zip`
- `output/26-11-03/d31-smoke/evidence/real-build-logs/verify-bundle-badging/ab29fdcf5918-*/apk-badging.json`

### 3.4 AVD 冷启动

- 设备：`emulator-5554`，Android 17，`ro.product.cpu.abilist=arm64-v8a`（仅 64 位，不含 `armeabi-v7a`）。
- `adb install -r evidence/real-acceptance.apk` 成功；`am start` 后进程 PID `4981` 存活。
- Unity 日志：`CPU = ARM64`、`CPU 'arm64-v8a'`、`[LinkCatLoading] start maxDuration=8.00`；无
  `AndroidRuntime` 崩溃。
- 截图 `output/26-11-03/d31-smoke/evidence/real-runtime/cold-start.png` 为黑屏；这是已知的
  Unity host GPU 模拟器黑屏问题（见 git `ede570d` 的排查记录），不作为 D31 ABI 失败。
- **限制**：该 AVD 只支持 arm64，无法证明 `armeabi-v7a` 运行时行为；本次只证明双 ABI APK 结构正确、
  arm64 切片可安装启动。32 位运行需另找 32 位兼容设备/模拟器。

## 4. 回归与边界

- 单 ABI Export/APK/Bundle 在 `validate_export`、`_check_abi`、`_check_editor_settings`、
  `validate_bundle`、`assert_apk_contract` 各层均被拒绝；新增负例已覆盖。
- v1.4.0 旧 pipeline 允许 `armeabi-v7a`，回滚后仍可验证双 ABI 包；历史单 ABI 证据冻结，不追溯重跑。
- `prep/unity-phase4/verify_delivery.py` 是一次性历史脚本，:425-426 显式拒绝 `armeabi-v7a`，
  不得用于 D31 双 ABI 复验；本次未修改。
- C# Editor 脚本不在 `unity_pipeline.sha256` 覆盖内；通过 `targetAbis` 运行时回读兜底，缺口已在
  D31 设计文档登记。
- Unity 6000.3（D26 Phase 6）未实施；接入前必须确认该 Editor 的 `AndroidArchitecture.ARMv7` 可用，
  不能假设与 2022.3 一致。
- Cocos 与 Godot 不变；`mac-arm64`/`darwin-arm64` 是宿主工具链，不是 Android 目标 ABI。

## 5. 证据索引

| 内容 | 路径 |
|---|---|
| 归档 JSON 证据 | `reports/D31-evidence/empty/`、`reports/D31-evidence/real/`、`reports/D31-evidence/SHA256SUMS.txt` |
| 空工程日志/JSON | `output/26-11-03/d31-smoke/evidence/build-logs/` |
| 空工程 APK | `output/26-11-03/d31-smoke/evidence/acceptance.apk` |
| 空工程 bundle | `output/26-11-03/d31-smoke/delivery-staging/bundle.zip` |
| 真实工程日志/JSON | `output/26-11-03/d31-smoke/evidence/real-build-logs/` |
| 真实工程 APK | `output/26-11-03/d31-smoke/evidence/real-acceptance.apk` |
| 真实工程 bundle | `output/26-11-03/d31-smoke/real-delivery-staging/bundle.zip` |
| AVD 截图 | `reports/D31-evidence/real/cold-start.png`；原路径 `output/26-11-03/d31-smoke/evidence/real-runtime/cold-start.png` |
| preflight | `output/26-11-03/d31-smoke/evidence/build-logs/preflight-final.json`；归档 `reports/D31-evidence/empty/preflight-final.json` |
