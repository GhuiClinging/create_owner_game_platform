# D30 · Unity 启动加载进度条

> **历史归档（2026-11-17）**：D30 原始启动加载条设计，当前行为以
> [`D30b-Unity启动加载进度条升级控制系统.md`](D30b-Unity启动加载进度条升级控制系统.md) 为准；
> 状态见 [`current.md`](../current.md)。

> **D30b（2026-11-02，pipeline v1.4.0）已升级**：固定 2–3 秒随机改为**最长 8 秒**；
> 收到 `PlatformEvents.StayedInOuter` 时停止剩余计时、进度直接 100% 并进入大厅。
> 详见 [`docs/D30b-Unity启动加载进度条升级控制系统.md`](D30b-Unity启动加载进度条升级控制系统.md)。
> 本文以下 2–3 秒描述保留为 D30 原始设计记录；当前生产行为以 D30b 文档为准。
> D31（2026-11-03）起 pipeline v1.5.0，Unity 双 ABI 必须同时含 `arm64-v8a` + `armeabi-v7a`；
> 不影响本文加载条行为，ABI 合同见 [`docs/D31-Unity双ABI交付合同.md`](D31-Unity双ABI交付合同.md)。

- 状态：**已实现并验证（2026-10-30，pipeline v1.3.0）**：空工程六步、PANEXIA 旧工程 re-export
  与 AVD 冷启动均已通过；2026-11-02 随 D28 生成器换版在 PLUMAGE 工程复验，加载条 42%→73%→大厅正常；
  真实生产任务待下一次触发。
- 关联：`pipeline/unity_android_pipeline.py`、`pipeline/unity/runtime/LinkCatLoadingScreen.cs`、
  `pipeline/unity/editor/LinkCatUnityPipeline.cs`、`config/environment.json`、
  `decisions/00-生产约束清单.md` §30、`templates/交付ZIP生产Prompt-v3-unity.md`。

## 1. 背景与目标

用户要求：所有 Unity 游戏 ZIP 产出的包，在 Unity 内置 splash（Unity logo）之后、进入游戏之前，
显示一个**非真实**的启动进度条；D30 原始时长为 **2–3 秒随机**，D30b 起改为**最长 8 秒**，
收到 `StayedInOuter` 时提前结束。

当前 Unity 生产链的启动入口：

```
new-project
  └─ Unity -createProject（空工程）
  └─ 注入 Editor 骨架（LinkCatUnityPipeline.cs / LinkCatAssetPostprocessor.cs）
  └─ PrepareProject：创建空 Assets/Scenes/Main.unity + 写 Assets/Scripts/GameBootstrap.cs
       GameBootstrap：[RuntimeInitializeOnLoadMethod(BeforeSceneLoad)] → GameApp.Start()

游戏（pi 生成）
  └─ 全局 GameApp.Start()：运行时 uGUI 构建大厅/界面，资源从 Resources 加载
```

D30 的目标是把启动加载条上收为**公共 pipeline 骨架**，让每个 Unity 包自动获得：

- 不依赖 pi 在游戏代码里实现；
- 不新增 Unity 场景、不改 `BuildPlayerOptions.scenes`；
- 不改外层 ZIP / `bundle.zip` / `verify-bundle` 合同；
- 不影响 Cocos、identity/design/costs/registry；
- 游戏内部真实 loading/动画仍按原有质量约束执行，启动条不替代它们。

## 2. 方案：运行时全屏 Overlay

不新增 `Loading.unity`，使用**运行时全屏 Overlay**：

```
Unity 内置 splash
  → 第一个场景 Main.unity 加载（空场景）
  → LinkCatLoadingScreen 的 UI（全屏深色背景 + 游戏名 + 进度条 + 百分比）
  → 2.0–3.0s 随机假进度（Time.unscaledDeltaTime）
  → 进度 100% 后调用 GameApp.Start()
  → 0.15s 淡出并销毁 Overlay
  → 游戏大厅/UI
```

关键实现：

- `LinkCatLoadingScreen.Play(Action onComplete)`：
  - 防重复；创建根 `GameObject`，`DontDestroyOnLoad`；`AddComponent<LinkCatLoadingScreen>()`；
  - 创建异常时 `Debug.LogException` 并立即执行 `onComplete`，避免游戏卡死在启动条。
- `Awake()`：`System.Random` 取总时长 `2.0–3.0s`；构建 UI。
  - 使用 `System.Random` 而非 `UnityEngine.Random`，不改变游戏自身的随机序列。
- `Start()`：启动协程；`Run()` 用 `Time.unscaledDeltaTime` 推进，避免游戏 `timeScale` 影响。
- 进度曲线：分段缓动 `0 → 0.62 → 0.90 → 1.0`（每段 SmoothStep），看起来像真实加载。
- 总时长 `2.0–3.0s`（含 0.08s 停顿与 0.15s 淡出）；`Complete()` 只执行一次回调。
- UI：
  - `Canvas`：`ScreenSpaceOverlay`，`sortingOrder = 30000`；
  - `CanvasScaler`：按横/竖屏使用 1920×1080 / 1080×1920；
  - `CanvasGroup`：`interactable=false`、`blocksRaycasts=false`，用于淡出；
  - 全屏深色背景、标题 `Application.productName`（空则 `LOADING`）、中央细进度条（暖金色填充）、百分比；
  - 所有 `Image/Text.raycastTarget=false`；不创建 `EventSystem`/`GraphicRaycaster`。
- 字体：`Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf")`；找不到时回退
  `Font.CreateDynamicFontFromOSFont(...)`。不引入游戏字体/资源文件；启动条不是游戏字体交付链的一部分。
- 进度条填充：运行时 1×1 白色 Sprite + `fillRect.anchorMax.x = progress`，不依赖 `Image.fillAmount`。

## 3. 注入点

### 3.1 运行时脚本

新增 `pipeline/unity/runtime/LinkCatLoadingScreen.cs`（pipeline-owned）。`unity_android_pipeline.py`：

- 常量 `RUNTIME_SOURCE_DIR`、`RUNTIME_SCRIPT_FILES`、`PROJECT_RUNTIME_DIR = "Assets/Scripts"`；
  D30b 另由 `inject_platform_events` 注入 `Assets/ShellRuntime/PlatformEvents.cs` 固定契约；
- `inject_runtime_scripts(project)`：复制到 `Assets/Scripts/`，记录 SHA，写
  `build/unity-runtime-scripts.json`；若 `Assets/Scripts` 被 `asmdef` 覆盖则写 warning
  （不硬失败，需保证该 asmdef 引用 `UnityEngine.UI`）；
- `new-project` 与 `export` 都调用；
- `ensure_ugui(project)`：补齐 `com.unity.ugui: 1.0.0`（空工程默认可能没有 uGUI 包）；
- `export` 在 IL2CPP 预生成 C++ 中检索 `LinkCatLoadingScreen` / `AddComponent_Tis...`，
  失败即 `PipelineError`；输出 `loadingScreen.compiled` 证据。

### 3.2 启动入口

`LinkCatUnityPipeline.cs` 的 `BootstrapSource`：

```csharp
[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
private static void Boot()
{
    LinkCatLoadingScreen.Play(delegate { GameApp.Start(); });
}
```

- `PrepareProject` 写 `GameBootstrap.cs`（原有）；
- `ExportAndroid` 在 `EnsureScene()` 后也调用 `WriteBootstrap()`，旧工程 re-export 时刷新；
- `GameBootstrap`/`LinkCatLoadingScreen` 均为 pipeline-owned，游戏不得修改/覆盖/删除。

## 4. 约束与边界

| 项 | 约束 |
|---|---|
| 时长 | 总时长 2.0–3.0s 随机；含 0.08s 停顿 + 0.15s 淡出；每次冷启动不同 |
| 真实进度 | **不是**真实资源加载；不接 `AssetBundle`/`Addressables`/异步场景加载 |
| 时序 | Unity splash 之后、`GameApp.Start()` 之前；`BeforeSceneLoad` 在 splash 之后 |
| 场景 | 不新增 `Loading.unity`；不改 `BuildPlayerOptions.scenes`、`EnsureScene` |
| 交付 | 不改 ZIP/`bundle.zip`/`verify-bundle` 合同；`.cs` 只存在于源码工程，随 `Assembly-CSharp` 编译进 APK |
| 游戏代码 | 不改 `GameApp.Start()` 实现；不要求 pi 为启动条改游戏代码 |
| 其他引擎 | Cocos/Godot 零改动；默认引擎仍 Cocos |
| 质量约束 | 游戏内资源加载/页面切换/动画仍不得用黑屏、静态等待或假加载代替；D30 启动条是明确的系统启动过渡例外 |
| 输入 | 不创建 EventSystem/GraphicRaycaster；不拦截触摸；无跳过按钮（用户要求播放完再进入） |
| 后台恢复 | 只在冷启动播放；后台恢复不重播 |
| UI 层级 | 加载条 `sortingOrder=30000`；游戏 UI 应低于该值；淡出后销毁 |
| 失败回退 | 创建/播放异常时直接调用 `GameApp.Start()`，不永久卡住；`GameApp.Start()` 异常时仍淡出销毁 |

## 5. 证据与验证

- 单测：`pipeline/test_unity_android_pipeline.py`（runtime 注入、SHA、uGUI、bootstrap、IL2CPP 检索、版本）；
  `tests/test_engines.py`、`tests/test_prompt.py`、`tests/test_preflight.py`。
- 真实 Unity：空工程六步
  `new-project → test → export → build-verify → package → verify-bundle --rebuild`；
  `export` 输出 `loadingScreen.compiled=true`。
- AVD 冷启动：截图/录屏覆盖 splash 后加载条 0%/50%/100% 与进入大厅；记录实测时长；
  证据放 `evidence/runtime/`，结论写 `reports/02`/`reports/03`。
- 旧工程 re-export：`prep/scratch/unity-phase4/reexport-project` 或等价副本；
  验证 `GameBootstrap.cs` 被刷新、`Assets/Scripts/LinkCatLoadingScreen.cs` 存在、
  `com.unity.ugui` 存在、`bundle.zip` 仍无 `.cs`/`link.xml`。
- D30 时预检仍 64 项（不新增预检项）；pipeline `--version` 为 1.3.0；SHA 与 `config/environment.json` 一致。
  D30b 起 Unity 预检 66 项（新增 `unity.variant.contract.path/sha256`），pipeline v1.4.0。

### D28 ShellRuntime 边界

D28 的 `csharp-variant` ShellRuntime 以 `AfterSceneLoad` 注册，联网/缓存判断启动即执行，
切换前至少等 1 个已渲染帧（`min_frames` 默认 1，渲染卡住时 1.5s 真实时间兜底，2026-11-02 换版后行为）。
D30b 起 `ShellRuntime` 保证 8 秒内结束路由：进入二层时切换发生在加载条结束前；
留在外层时触发 `StayedInOuter`，加载条提前结束。二层原生画面不受 Unity pipeline 控制。
D30 只保证 **Unity 第一层**的启动加载条；若二层原生也需要启动加载条，需在 shell/native 侧另立任务，
不在本次范围。真实六步验证会同时带 D28 变体，确认第一层加载条与变体编译/路由不冲突。

## 6. 不在本次范围

- 真实加载进度、可跳过加载条、自定义游戏 logo/splash、AssetBundle/Addressables；
- 独立 Loading 场景/异步场景切换；
- Cocos/Godot 启动加载条（本次只做 Unity）；
- 二层原生游戏的加载条（D28 ShellRuntime 路由后的原生画面）；
- 修改外层 ZIP 结构、报告命名、17 项证据清单。

## 7. 实施与验证结果（2026-10-30）

单测、空工程六步、PANEXIA 旧工程 re-export/AVD 与已知边界见
[`reports/D30-Unity启动加载进度条.md`](../reports/D30-Unity启动加载进度条.md)。
结论：pipeline v1.3.0 完成启动条注入；空工程六步与 PANEXIA re-export 均通过，Cocos 零改动。
