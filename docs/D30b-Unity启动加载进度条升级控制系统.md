# D30b · Unity 启动加载进度条升级控制系统

- 状态：**已实现；真实工程六步与两层 `bundle.zip` 复验已完成，AVD 8 秒兜底已验证；
  提前事件/二层待壳工程（2026-11-02，pipeline v1.4.0）**。
- 当前基线：**D31（2026-11-03）起 pipeline v1.5.0，Unity 双 ABI 必须同时含
  `arm64-v8a` + `armeabi-v7a`**；本文 D30b 加载条行为不变，ABI 合同见
  [`docs/D31-Unity双ABI交付合同.md`](D31-Unity双ABI交付合同.md)。
- 关联：`pipeline/unity/runtime/LinkCatLoadingScreen.cs`、
  `pipeline/unity/runtime/PlatformEvents.cs`、`pipeline/vendor/csharp-variant/`、
  `pipeline/unity_android_pipeline.py`、`config/environment.json`、
  `decisions/00-生产约束清单.md` §30、`templates/交付ZIP生产Prompt-v3-unity.md`。

## 1. 背景与目标

D30 的启动加载条是固定 2–3 秒随机假进度，本身不感知外层路由结果。若 ShellRuntime 在
玩家进入大厅后才决定切换二层，会出现“大厅已出现又被切走”的体验问题。

D30b 把加载条升级为启动期的**路由门控**：

1. 加载条最长 **8 秒**；无事件时 8 秒兜底进入大厅，保证用户最终能玩到游戏；
2. ShellRuntime 最终决定“留在外层 Unity”时触发 `PlatformEvents.StayedInOuter`；
3. 加载条收到事件后停止剩余计时，进度直接 100%，立即调用 `GameApp.Start()` 进入大厅；
4. 进入二层成功时不触发事件，ShellRuntime 在 8 秒内卸载 Unity，加载条随进程消失，不进大厅。

前提：构建方保证 ShellRuntime 在 8 秒内结束路由（进入二层或给出留外层结论）。

## 2. 组件与职责

| 组件 | 职责 |
|---|---|
| `csharp-variant`（D30b 版） | 生成 `<变体>.cs` + `PlatformEvents.cs` + `link.xml` |
| `PlatformEvents`（固定契约） | 定义 `StayedInOuter` / `HasStayedInOuter` / `RaiseStayedInOuter()` |
| ShellRuntime（变体） | 路由；所有“留外层”出口调用 `RaiseStayedInOuter()` |
| `LinkCatLoadingScreen` | 8 秒计时 + 事件订阅 + 提前/兜底完成 |
| `GameBootstrap` | `BeforeSceneLoad` 调用 `LinkCatLoadingScreen.Play(() => GameApp.Start())` |
| `unity_android_pipeline.py` | 注入契约/加载条/变体，校验编译证据与源码契约 |

### 2.1 时序

```text
BeforeSceneLoad
  GameBootstrap.Boot
    -> LinkCatLoadingScreen.Play(() => GameApp.Start())
         Awake: 订阅 PlatformEvents.StayedInOuter；检查 HasStayedInOuter
         Run:   最长 8 秒计时

AfterSceneLoad
  ShellRuntime.Start
    -> 路由（保证 <= 8 秒结束）
       ├─ 进入二层：Unity 被卸载，loading 消失，不进大厅
       └─ 留外层：RaiseStayedInOuter()
                    -> loading 标志置位
                    -> 下一帧进度 100% -> Complete() -> GameApp.Start()

8 秒内没有事件（理论兜底）
    -> 进度 100% -> Complete() -> GameApp.Start()
```

## 3. 关键实现

### 3.1 生成器与固定契约

- 生成器 SHA：`cabeb1609b9aa74e1ab05e15c201567753255ab938339708afec5ff4aca87dcc`。
- `PlatformEvents.cs` SHA：`cd91fb14ee4e42e5d7731052687aa35d2ea924f36ae6cce170c92cbdbbf6f364`。
- 生成器产物三件套；`PlatformEvents.cs` 跨包字节一致，不参与变体重命名。
- `link.xml` 同时保护变体命名空间与 `GamePlatform.*`。

### 3.2 注入顺序

`PlatformEvents.cs` 是 `LinkCatLoadingScreen` 的编译期依赖，但变体只在 `export` 时生成，
因此：

| 步骤 | 行为 |
|---|---|
| `new-project` | 先注入 `LinkCatLoadingScreen.cs` 与 `Assets/ShellRuntime/PlatformEvents.cs` stub，再执行 `PrepareProject` |
| `test` | 同样先补齐两个文件，兼容旧工程单独跑测试 |
| `export` | 先注入 stub，`prepare_variant` 清空 `Assets/ShellRuntime/` 后由生成器重写三件套；生成/校验失败时恢复 `PlatformEvents.cs` stub |

`prepare_variant`：

- 要求两个 `.cs`，按 `RuntimeInitializeOnLoadMethod` 标记选主变体；
- 校验 `PlatformEvents.cs` 与 `pipeline/unity/runtime/PlatformEvents.cs` SHA 一致；
- 校验 `link.xml` 保护 `Assembly-CSharp` 与 `GamePlatform.*`；
- 元数据记录 `source` / `platformEvents` / `link` 与 `contract`。

### 3.3 加载条

- `MaxDuration = 8.0f`，`FadeDuration = 0.15f`；8 秒到点直接 100% 并 `Complete()`，
  淡出发生在进入大厅之后，不计入 8 秒。
- `Awake`：检查 `HasStayedInOuter`；订阅 `PlatformEvents.StayedInOuter`。
- `OnStayedInOuter`：置 `_eventReceived` 与 `_stayedInOuter`，由 `Run` 协程下一帧处理，避免重入。
- `Run`：`while (!_stayedInOuter && elapsed < MaxDuration)`；退出后统一 `SetProgress(1f)`，
  事件路径跳过剩余时间。
- `OnDestroy`：解绑静态事件。
- 日志：`StayedInOuter received elapsed=...; complete early` /
  `HasStayedInOuter fallback elapsed=...; complete early` /
  `timeout 8.00s; complete fallback`，供 AVD 取证；时间格式使用 invariant culture。

### 3.4 验证

- `verify_variant_compiled`：变体类进入 IL2CPP；
- `verify_platform_events_compiled`：`PlatformEvents` 与 `RaiseStayedInOuter` 两个符号都必须进入 IL2CPP；
- `prepare_variant`：变体源码必须实际调用 `PlatformEvents.RaiseStayedInOuter`；
- `verify_loading_screen_compiled`：`LinkCatLoadingScreen` 进入 IL2CPP；
- `verify_loading_screen_event_wired`：加载条源码包含 8 秒、事件订阅与解绑标记；
- `bundle.zip` / `verify-bundle` 合同不变，源码文件不进入交付包。

## 4. 时间与边界

| 场景 | 行为 |
|---|---|
| 事件在 0–8 秒内到达 | 下一帧进度 100%，`Complete()`，进入大厅 |
| 事件在 `Awake` 前已触发 | `HasStayedInOuter` 兜底，`Run` 直接完成 |
| 8 秒内无事件 | 8.0 秒进度 100%，`Complete()`，进入大厅 |
| 进入二层成功 | 不触发事件；8 秒内 Unity 卸载，不进大厅 |
| 事件在 8 秒后才到 | 大厅已启动；记录 warning，视为 ShellRuntime 保证未兑现 |

建议构建方把保证写成 **严格小于 8 秒（例如 ≤7.5 秒）**，避免 8.0 秒兜底与路由终态同帧竞争。

## 5. 失败模式

| 现象 | 处理 |
|---|---|
| 旧生成器只产一个 `.cs` | `prepare_variant` 失败，提示升级生成器 |
| 缺 `PlatformEvents.cs` | 失败并指出目录 |
| 契约 SHA 不一致 | 失败；同步 vendored 契约与 `config/environment.json` |
| `link.xml` 缺 `GamePlatform.*` | 失败 |
| `Assets` 下存在第二份 `PlatformEvents.cs` | 失败并列出路径 |
| `Assets/ShellRuntime` 被 asmdef 覆盖 | 失败 |
| `Assets/Scripts` 被 asmdef 覆盖 | 硬失败：asmdef 无法引用 `Assembly-CSharp`；移除该 asmdef，或把加载条与 `PlatformEvents` 放进同一程序集 |
| 8 秒无事件 | 兜底进大厅，写 warning |
| 8 秒后事件 | 大厅已启动，写 warning；构建方需修复路由时限 |

## 6. 不在本次范围

- 二层原生游戏自己的加载条；
- 真实资源加载进度、可跳过加载条；
- 外层 ZIP / `bundle.zip` / `verify-bundle` 合同变更；
- Cocos / Godot；
- 外部导出方脚本 `export_unity_bundle.sh`（不接入 pi pipeline）。

## 6.1 已知限制：PlatformEvents 契约（不改二进制，待构建方修复）

`example/unity导出` 的 `csharp-variant` 内嵌 `PlatformEvents.cs` 存在两个契约问题，
本轮**不修改二进制**，先记录：

1. `RaiseStayedInOuter()` 用单个 `try/catch` 包住整个多播委托；某个订阅者抛异常时，
   后面的订阅者会被跳过。当前加载条是唯一订阅者且不会抛异常，所以生产上暂不表现；
   业务代码开始订阅后，可能出现“某个初始化入口收不到事件”。
2. `RaiseStayedInOuter()` 没有幂等保护；重复调用会再次通知所有订阅者。
   正常 ShellRuntime 路径只触发一次，异常/重入/未来新增出口时可能重复初始化。

- **影响**：当前生产低风险；多订阅者或重复触发场景为静默问题，可能漏初始化或重复初始化。
- **不采用的方案**：手工改 `example/unity导出` 的二进制或在仓库里单方面改契约
  （会与生成器内嵌契约 SHA 冲突，且外部使用者仍带旧 bug）。
- **后续修复**：由构建方重新编译 `csharp-variant`，保持 CLI、三文件产物、API、
  `link.xml` 不变，只修 `RaiseStayedInOuter()` 内部实现；到位后同步二进制/契约 SHA、
  `config/environment.json`、预检与本文档。

## 7. 验证记录

单测、Unity 预检、`blackjackxan51znoi9ou` 真实工程六步与 8 秒兜底 AVD 验证见
[`reports/D30b-Unity启动加载进度条升级控制系统.md`](../reports/D30b-Unity启动加载进度条升级控制系统.md)。
结论：pipeline v1.4.0 完成升级控制；真实工程六步与 8 秒兜底通过；提前事件/二层场景待壳工程。
