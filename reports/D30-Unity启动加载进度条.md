# D30 · Unity 启动加载进度条实施报告

- 日期：2026-10-30
- 状态：**已实现并验证**（pipeline v1.3.0）
- 设计/边界：[`docs/D30-Unity启动加载进度条.md`](../docs/D30-Unity启动加载进度条.md)
- 约束：[`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md) §30

## 1. 交付内容

所有 Unity 包在 Unity splash 之后、`GameApp.Start()` 之前显示 **2.0–3.0 秒随机**的非真实进度条；
结束后才进入游戏。实现为 pipeline-owned 运行时骨架，不新增场景、不改 ZIP/`verify-bundle` 合同。

改动：

- 新增 `pipeline/unity/runtime/LinkCatLoadingScreen.cs`：
  - `BeforeSceneLoad` 创建 `DontDestroyOnLoad` 全屏 Overlay；`ScreenSpaceOverlay` + `sortingOrder=30000`；
  - 纯运行时 uGUI：深色背景、`Application.productName` 标题、暖金色进度条、百分比；
  - `System.Random` 取 2.0–3.0s；`Time.unscaledDeltaTime` 推进；分段缓动；
  - 完成后调用 `GameApp.Start()`，0.15s 淡出并销毁；
  - 失败回退：创建异常直接调用回调；`GameApp.Start()` 异常仍淡出销毁。
- `pipeline/unity/editor/LinkCatUnityPipeline.cs`：
  - `GameBootstrap` 改为 `LinkCatLoadingScreen.Play(delegate { GameApp.Start(); })`；
  - `ExportAndroid` 增加 `WriteBootstrap()`（旧工程 re-export 也刷新）。
- `pipeline/unity_android_pipeline.py`：
  - `inject_runtime_scripts()`（`Assets/Scripts/` + SHA 证据 `build/unity-runtime-scripts.json`）；
  - `ensure_ugui()` 补齐 `com.unity.ugui: 1.0.0`；
  - `new-project`/`export` 注入；`export` 在 IL2CPP 产物中检索 `LinkCatLoadingScreen`；
  - `PIPELINE_VERSION=1.3.0`、SHA-256 `daca0213…`。
- 模板/约束/文档：
  - Unity 模板增加“公共启动过渡例外”、启动条骨架说明、冷启动验收；
  - `decisions/00` §30；D26 基线 v1.18；D30 设计文档；README/AGENTS/current/输出证据布局/pipeline README；
  - Unity 模板仍 18/94，Unity 预检仍 64 项；Cocos 零改动。

## 2. 单测

| 命令 | 结果 |
|---|---|
| `pytest pipeline/test_unity_android_pipeline.py tests/test_engines.py tests/test_preflight.py tests/test_prompt.py -q` | **255 passed / 103 subtests** |
| `pytest tests pipeline -q` | **921 passed / 38 skipped / 390 subtests**（基线 912 + 9 条 D30 用例） |
| `pipeline/unity_android_pipeline.py --version` | `1.3.0` |
| `config/environment.json unity_pipeline.sha256` | `daca02130fca8eb4ee5189c3e274033310b839da8a80131d52d07de7b5739c8c` |

新增用例覆盖：runtime 注入/SHA/幂等、uGUI 补齐、bootstrap 内容、`ExportAndroid` 刷新、
`verify_loading_screen_compiled` 正反例、版本/contract 常量、空工程六步编排。

## 3. 真实 Unity 六步（空工程）

证据目录：`prep/scratch/unity-d30/evidence/`（gitignored）

| 步骤 | 结果 |
|---|---|
| `new-project` | `ok=true`；`ugui=1.0.0`；`runtimeScripts` 含 `LinkCatLoadingScreen.cs`；targetSdk 36 / minSdk 24 / IL2CPP / ARM64 |
| `test` | 1/1 passed |
| `export` | `Succeeded`；`loadingScreen.compiled=true`（4 处命中）；`variant.compiled=true` |
| `build-verify` | APK 13,331,123 B / SHA `f696e441…`；D11 全项通过 |
| `package` | bundle 73,589,673 B / SHA `8e848310…` |
| `verify-bundle --rebuild` | `ok=true`；重建 APK 13,331,339 B / SHA `b0ebe6fc…`；D11 全项通过 |

说明：空工程的 AVD `am start` 仍受 D26 Phase 4 已知项目级 launcher activity 重注入问题影响
（空工程没有 `PanexiaAndroidManifest.cs`），属于既有问题，不是 D30 回归；AVD 视觉验证使用真实试点。

## 4. PANEXIA 旧工程 re-export + AVD

证据目录：`prep/scratch/unity-d30/evidence/panexia-*`、`evidence/runtime/seq/`（gitignored）

| 步骤 | 结果 |
|---|---|
| `export` | `Succeeded`；`loadingScreen.compiled=true`（4 处命中）；`variant`（`now33`）已编译 |
| `build-verify` | APK 31,583,047 B / SHA `c3796a3a…`；D11 全项通过 |
| `package` | bundle 92,888,079 B / SHA `70970139…`；解压 352,048,857 B（沿用 D26 的 300 MB 告警） |
| `verify-bundle --rebuild` | `ok=true`；重建 APK 31,585,691 B / SHA `752b5410…`；D11 全项通过 |
| AVD 冷启动 | `seq/08.png` 35%、`seq/10.png` 90%：深色背景 + `PANEXIA` 标题 + 暖金色进度条 + 百分比；`seq/12.png`/`seq/25.png` 已进入大厅 |

AVD 说明：

- `am start -W` 在本机 adb server 重启时被杀，改用 `am start -n` + 定时 `screencap`；
- `seq/03–06` 是设备上原有 Cocos 应用的 splash，`seq/08–11` 才是 PANEXIA 的 D30 启动条；
- `seq/12–15`、`seq/25–27` 是 PANEXIA 大厅；`panexia-game-01.png` 为大厅终态；
- 加载条标题使用 `Application.productName`（本包为 `PANEXIA`），进度条为暖金色。

## 5. 已知边界 / 未完成

- 空工程 AVD 需要项目级 launcher activity 重注入（D26 Phase 4 既有问题）；真实游戏已有该修复。
- D28 ShellRuntime 若在加载条播完前切到二层原生游戏（2026-11-02 换版后为 `min_frames` 默认 1 帧、
  1.5s 真实时间兜底），D30 只保证 Unity 第一层启动条；
  二层原生加载条不在本次范围。
- 本次没有触发一条真实生产任务（`dispatcher run`）；空工程六步 + PANEXIA re-export/AVD 已覆盖
  pipeline、IL2CPP 编译、Export Project、APK、外层 bundle 与第一层启动画面。
- 未提交 git；未修改 Cocos 模板/pipeline/预检项。
