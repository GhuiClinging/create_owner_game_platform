# D30b Unity 启动加载进度条升级控制系统 — 实施报告

- 日期：2026-11-02
- 分支：`D30b-Unity启动加载进度条升级控制系统`
- pipeline：v1.4.0 / SHA `4b7b8edd55c56479608f7d8e51514dd5172346b15b2d19038fa4222b94ecb971`
- 变体生成器：SHA `cabeb1609b9aa74e1ab05e15c201567753255ab938339708afec5ff4aca87dcc`
- 固定事件契约：`PlatformEvents.cs` SHA `cd91fb14ee4e42e5d7731052687aa35d2ea924f36ae6cce170c92cbdbbf6f364`

## 1. 变更

| 文件 | 变更 |
|---|---|
| `pipeline/unity/runtime/LinkCatLoadingScreen.cs` | 2–3 秒随机改为最长 8 秒；订阅 `PlatformEvents.StayedInOuter`，事件到达后立即 100% 并 `Complete()`；`HasStayedInOuter` 兜底；`OnDestroy` 解绑 |
| `pipeline/unity/runtime/PlatformEvents.cs` | 新增固定事件契约 vendored 副本 |
| `pipeline/unity_android_pipeline.py` | v1.4.0；新增 `inject_platform_events`；`prepare_variant` 支持三文件、按入口标记选变体、校验契约 SHA 与 `GamePlatform.*`；新增 `verify_platform_events_compiled` / `verify_loading_screen_event_wired`；`new-project`/`test`/`export` 注入契约 |
| `pipeline/vendor/csharp-variant/csharp-variant-darwin-arm64` | 换为 D30b 三文件生成器 |
| `config/environment.json` | 更新 pipeline/变体 SHA，新增 `unity_variant.contract` |
| `pi_factory/preflight.py` | 新增 `unity.variant.contract.path` / `unity.variant.contract.sha256`（Unity 预检 64→66） |
| `tests/test_preflight.py`、`pipeline/test_unity_android_pipeline.py`、`tests/test_engines.py` | 更新 fixture/断言，新增契约、变体三文件、加载条事件测试 |
| 文档/模板/约束 | D28/D30/D26/整体设计/current/AGENTS/README/pipeline README/模板/decisions §30 同步；新增 D30b 设计文档 |

## 2. 验证

- `pytest tests pipeline -q`：**934 passed / 38 skipped / 390 subtests**。
- Unity preflight：66 项；`unity.variant.*` 与 `unity.variant.contract.*` 全绿；
  唯一失败为当前非交互 shell 缺 `OPENROUTER_API_KEY`（与 Unity 链路无关）。
- 真实 `new-project`：本报告编写时的沙箱内 Unity Licensing IPC 阻断
  （`LicenseClient-openclaw channel doesn't exist`；`~/Library/Logs` 不可写），未完成。
- 后续验证：空工程六步与 AVD 三场景（提前事件 / 8 秒兜底 / 进入二层）仍待壳工程；
  真实游戏六步与 `bundle.zip` 复验已由 `blackjackxan51znoi9ou` 覆盖（见 §6）。

## 3. 边界

- 前提：构建方保证 ShellRuntime 在 8 秒内结束路由；建议写成严格小于 8 秒（如 ≤7.5 秒）。
- 不改外层 ZIP / `bundle.zip` / `verify-bundle` 合同；源码三件套不进入交付包。
- 不接入 `example/unity导出/export_unity_bundle.sh` 与外部导出方文档；现有 pipeline 仍是执行者。
- Cocos / Godot 零改动。

## 4. 已知限制（不改二进制）

`example/unity导出` 的 `csharp-variant` 内嵌 `PlatformEvents.cs` 仍有两个契约问题：

1. 多播委托用一个 `try/catch` 整体调用，某个订阅者抛异常会跳过后续订阅者；
2. `RaiseStayedInOuter()` 缺少幂等保护，重复调用会再次通知所有订阅者。

当前加载条是唯一订阅者且不会抛异常，正常 ShellRuntime 路径只触发一次，生产上暂不表现；
业务代码开始订阅或出现重复触发时会成为静默问题。本轮不修改二进制，后续由构建方重编
`csharp-variant`（保持 CLI/三文件产物/API/`link.xml` 不变），到位后同步 SHA、配置与预检。

## 5. 本轮问题修复（不涉及二进制）

- `prepare_variant`：生成/校验失败时清空 `Assets/ShellRuntime` 并恢复固定
  `PlatformEvents.cs` stub，避免源码工程因缺契约而不可编译；新增失败恢复测试。
- `inject_runtime_scripts`：asmdef 覆盖 `Assets/Scripts` 从 warning 改为硬失败，
  文案改为“asmdef 无法引用 Assembly-CSharp”；新增 asmdef 失败测试。
- `verify_platform_events_compiled`：从 `any` 改为要求 `PlatformEvents` 与
  `RaiseStayedInOuter` 两个符号都出现；新增缺 `RaiseStayedInOuter` 的失败测试。
- `prepare_variant`：新增源码级检查，变体必须实际调用
  `PlatformEvents.RaiseStayedInOuter`；新增测试。
- 加载条日志：新增 `_eventReceived` 区分“真收到事件”和 `HasStayedInOuter` 兜底；
  时间格式改用 `CultureInfo.InvariantCulture`。
- `unity-platform-events.json` 的 `files` 改为与其他证据一致的映射结构；
  修正 `GamePlatform.PlatformEvents.cs` 报错文案；`verify_loading_screen_event_wired`
  增加 `!_stayedInOuter` 标记；删除 `prepare_variant` 不可达检查。
- 回归：全量 **934 passed / 38 skipped / 390 subtests**；真实 Unity 验证见 §6。

## 6. 真实工程补充验证（2026-11-02）

在 `blackjackxan51znoi9ou`（源码 `production/midas-croupier`，Unity 2022.3.62f2 / LANDSCAPE）上
用 pipeline v1.4.0 对现有工程重跑六步，未改游戏内容与 Android 身份：

| 步骤 | 结果 |
|---|---|
| test | 45/45 passed；D30b `LinkCatLoadingScreen.cs` SHA `6943a9c9…`、`PlatformEvents.cs` SHA `cd91fb14…` 注入后编译通过 |
| export | `buildResult: Succeeded`；variant `feg61` compiled=4；`PlatformEvents` + `RaiseStayedInOuter` 编译；`LinkCatLoadingScreen` compiled=4；`eventWired` 包含 `8.0f`、`PlatformEvents.StayedInOuter`、`!_stayedInOuter` |
| build-verify | ok；APK 50,064,877 B / SHA `02ffd2a8…`；D11 全项 |
| package | ok；bundle 116,577,035 B / SHA `aeae43c5…`；2,416 entries |
| verify-bundle --rebuild | packaging copy ok=true / rebuilt `6978d72f…`；detached copy ok=true / rebuilt `9945436a…` |
| AVD | Pixel_10，`-force-gles` 冷启动；独立包无壳 native library，ShellRuntime 未启动，加载条走 **8.00 s 兜底**（51% at ~3 s）后进大厅，无黑屏 |

提前事件（`StayedInOuter` 立即 100%）和进二层仍需要带 ShellRuntime native 的壳工程，未在本次
独立包中覆盖。证据：`output/26-11-02/blackjackxan51znoi9ou/evidence/regeneration-20261102.json`、
`evidence/runtime/d30b/README.md`。
