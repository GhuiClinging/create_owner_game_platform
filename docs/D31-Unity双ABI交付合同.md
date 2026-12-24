# D31 · Unity 双 ABI 交付合同

> 文档版本：v1.0｜日期：2026-11-03｜状态：**已完成（空工程六步与真实 `midas-croupier` re-export 均通过）**
> 适用范围：pi 游戏自动生产工作流（仓库根）
> 最高依据：[`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md)；D26 Unity 接入基线见
> [`docs/D26-Unity引擎接入基线.md`](D26-Unity引擎接入基线.md)
> 需求依据：[`example/unity导出/外层unity导出与交付.md`](../example/unity导出/外层unity导出与交付.md)

## 1. 背景

外层 Unity 交付说明要求 Target Architectures 与二层 APK 对齐。二层 APK 当前同时含
`arm64-v8a` 与 `armeabi-v7a`；Unity 的 ABI 写死在 Export Project 的 `jniLibs/` 里，构建方只能取
“Unity 导出 ABI ∩ 二层 APK ABI”，不能补出缺失的 ARMv7。缺 `armeabi-v7a` 时构建日志会出现
`警告：二层支持但外层工程未导出的 ABI，最终包不具备：armeabi-v7a`，32 位设备无法安装。

D26 的旧合同是“ARM64（可加 ARMv7）”，`LinkCatUnityPipeline.cs` 把 `targetArchitectures` 写死为
`AndroidArchitecture.ARM64`，Python pipeline 的 `_check_abi`/`jniLibs`/APK 终检也只强制 arm64。
D31 把合同收紧为 **`arm64-v8a` 与 `armeabi-v7a` 必须同时存在**。

## 2. 合同（五层，缺一即失败）

| 层 | 检查点 | 执行位置 |
|---|---|---|
| Editor | `PlayerSettings.Android.targetArchitectures` 同时含 `ARMv7` 与 `ARM64`；结果 JSON 的 `targetAbis` 同时含两个 ABI 名 | `pipeline/unity/editor/LinkCatUnityPipeline.cs` + Python `_check_editor_settings` |
| Export jniLibs | `jniLibs/arm64-v8a/{libunity,libmain}.so` 与 `jniLibs/armeabi-v7a/{libunity,libmain}.so` 均存在；不得含 `libil2cpp.so` | `validate_export` |
| Gradle | `launcher/build.gradle` 与 `unityLibrary/build.gradle` 的 `abiFilters` 都含两个 ABI，且不含未知 ABI | `_check_abi` |
| APK | `aapt2 dump badging` 的 `native-code` 含两个 ABI；APK zip 含两个 ABI 的 `libil2cpp.so`、`libunity.so`、`libmain.so` 共六件 | `assert_apk_contract` |
| Bundle | `bundle.zip` 内两个 ABI 的 `libunity.so`、`libmain.so` 都在 | `validate_bundle` |

所有入口复用同一组校验函数：

- `new-project` → `_check_editor_settings`；
- `export` → `_check_editor_settings` + `validate_export`；
- `validate`/`package`/`verify-bundle` → `validate_export` + `validate_bundle`；
- `build-verify` / `verify-bundle --rebuild` → 上述 + `assert_apk_contract`。

## 3. 单一事实源

| 位置 | 值 | 角色 |
|---|---|---|
| `pipeline/unity_android_pipeline.py` 的 `REQUIRED_ABIS` | `("arm64-v8a", "armeabi-v7a")` | Python 执行事实源；所有检查、路径、测试 fixture 从它派生 |
| `config/environment.json` 的 `unity_pipeline.required_abis` | 同上 | 部署基线；`preflight` 折进 `unity.pipeline.contract` 比对 |
| `LinkCatUnityPipeline.cs` 的 `RequiredArchitectures` | `AndroidArchitecture.ARMv7 \| AndroidArchitecture.ARM64` | Unity 侧实现镜像；由 `targetAbis` 回读验证 |

C# 与 Python 是两套运行时，Editor 脚本是静态注入文件，无法共用字面量；语义合同由
“Python 常量 + 环境基线 + C# 镜像 + preflight/回读漂移检查”共同保证。

## 4. 实现改动

### 4.1 Editor 脚本

- `ApplyAndroidSettings()` 设置 `RequiredArchitectures`，同时覆盖 `PrepareProject` 与 `ExportAndroid`；
- 两处回读要求两个位都在，避免“设置成功但导出前被改回单 ABI”；
- `PrepareResult`/`ExportResult` 增加 `targetAbis: string[]`，按位映射为 `arm64-v8a`/`armeabi-v7a`；
- 保留 `architectures` 字符串用于历史证据兼容，Python 不再用它判断 ABI。

### 4.2 Python pipeline

- `PIPELINE_VERSION = "1.5.0"`；新增 `REQUIRED_ABIS`；
- 删除 `JNI_ARM64` 单 ABI 常量，新增 `jni_abi_dir(abi)`；
- `validate_export` 逐 ABI 要求 jniLibs 目录，保留每个目录的 `libunity.so`/`libmain.so` 检查；
- `_check_abi` 逐 ABI 报缺少项，未知 ABI 继续失败；
- `_check_editor_settings` 改为检查结构化 `targetAbis`，旧 Editor 脚本缺字段时明确失败；
- `validate_bundle` 由 `REQUIRED_ABIS` 生成四条必需文件；
- `assert_apk_contract` 要求两个 ABI 的 badging 与六件 `.so`，新增 `abis`/`libil2cppByAbi` 结构化字段，保留 `nativeCode`/`libil2cpp` 兼容字段；
- `GRADLE_TIMEOUT_SECONDS` 与 `UNITY_EXPORT_TIMEOUT_SECONDS` 提到 5400s；`BUNDLE_MAX_UNCOMPRESSED_BYTES` 提到 600 MiB（仅告警）。

### 4.3 preflight / 环境基线

- `config/environment.json` 的 `unity_pipeline` 新增 `required_abis`，版本 1.5.0，SHA 回填；
- `preflight` 在现有 `unity.pipeline.contract` 内比较 `REQUIRED_ABIS` 与基线，不新增检查项（Unity 仍 66 项）。

### 4.4 测试

`pipeline/test_unity_android_pipeline.py`：

- fixture 默认双 ABI：两个 jniLibs 目录、两个 Gradle 的 `abiFilters`、两个 ABI 的 `.so`、badging 两个 `native-code`；
- 断言改为集合/结构化字段，不依赖 ABI 顺序；
- 新增负例：缺 v7 jniLibs、缺 v7 lib、Gradle 缺 v7、未知 ABI、Editor `targetAbis` 缺 v7/缺字段、APK badging 缺 v7、APK 缺 v7 lib、bundle 缺 v7 lib；
- 新增 C# 源码不变量测试（仅防静态文件回退，不替代 Unity 编译）。

`tests/test_preflight.py` 增加 ABI 漂移/缺字段负例；`tests/test_engines.py` 更新版本与冻结 SHA；
`tests/test_prompt.py` 增加 Unity 模板双 ABI 文本断言。

## 5. 非目标

- Cocos：不变；其 ABI 由构建方按二层 APK 注入，pipeline 的 `--abis` 语义不变。
- 宿主平台 `mac-arm64` / `darwin-arm64` / `bee_backend/mac-arm64`：是 macOS 工具链，不是 Android 目标 ABI，不修改。
- Unity 6000.3（D26 Phase 6）：尚未实施；实施前需确认该 Editor 的 `AndroidArchitecture.ARMv7` 可用并重跑双 ABI 验证。
- 历史报告/证据：`reports/D26|D28|D30|D30b`、`prep/unity-phase*`、`output/` 不改写；旧单 ABI 包被 v1.5.0 拒绝是预期行为。
- `prep/unity-phase4/verify_delivery.py`：一次性历史脚本，:425-426 显式拒绝 `armeabi-v7a`，不得用于 D31 双 ABI 复验。

## 6. 验收

- 单测/预检全绿；Unity preflight 仍 66 项，`unity.pipeline.contract` 含 ABI 比对。
- 空工程 `new-project → test → export → build-verify → package → verify-bundle --rebuild` 通过：
  - `unity-prepare.json` 的 `targetAbis` 含两个 ABI；
  - Export 的 jniLibs 恰好四个 `.so`，两个 Gradle 均含两个 `abiFilters`；
  - APK badging `native-code` 含两个 ABI，APK zip 含六件 `lib/<abi>/*.so`；
  - bundle 含两个 ABI 的 libunity/libmain，重建通过。
- 真实游戏 `midas-croupier` 五步 `test → export → build-verify → package → verify-bundle --rebuild` 通过；
  记录耗时、APK/bundle 大小与 SHA；AVD 安装冷启动，并记录 `ro.product.cpu.abilist`。
- 历史 `tests/test_unity_phase0_inspect.py` 不改且通过。

## 7. 风险

| 风险 | 缓解 |
|---|---|
| Unity 6000.3 不支持 ARMv7 | Phase 6 实施前读该 Editor 的 `UnityEditor.xml` 并跑空工程；必要时按版本分支 |
| 双 ABI 构建时间/包体增加 | 超时 5400s、体积告警 600 MiB；真实游戏实测后按需调整 |
| 真实游戏含 arm64-only 原生插件 | 真实 re-export 必过门禁；命中则换插件或调整合同 |
| 历史单 ABI 包被新合同拒绝 | 预期；历史证据冻结，回滚 v1.4.0 仍可验证双 ABI 包 |
| C# 不在 `unity_pipeline.sha256` 覆盖内 | 运行时 `targetAbis` 回读兜底；本文件登记该缺口 |
| AVD 为 64 位 only | 记录 `abilist`；只承诺 arm64 运行与 APK 结构，32 位运行需另找设备 |

## 8. 版本与证据

- Pipeline：`1.5.0`，SHA-256 `719dee1b8aa728e8b6a336254aaec45e9ab587f4a3fa9fa53bd5167313e9d888`；
- 实施报告与证据：[`reports/D31-Unity双ABI交付合同.md`](../reports/D31-Unity双ABI交付合同.md)
  （空工程六步、真实 `midas-croupier` 五步、AVD 与全部 SHA/体积数据已回填）。
