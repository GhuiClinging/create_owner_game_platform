# D28 Unity 外层路由变体接入（csharp-variant）

- 状态：**已实现（2026-10-29，pipeline v1.2.0）**；2026-11-02 生成器换版并完成真实
  export / build-verify / AVD 验证（见 [`reports/D28-Unity变体接入-换版验证.md`](../reports/D28-Unity变体接入-换版验证.md)）；
  2026-11-02 D30b 换为三文件生成器（新增 `PlatformEvents.cs`），pipeline v1.4.0；
  完整六步真实生产已由 `blackjackxan51znoi9ou` v1.4.0 重导出补齐（2026-11-02）。
- 当前基线：**D31（2026-11-03）起 pipeline v1.5.0，Unity 双 ABI 必须同时含
  `arm64-v8a` + `armeabi-v7a`**；D28 变体行为不变，ABI 合同见
  [`docs/D31-Unity双ABI交付合同.md`](D31-Unity双ABI交付合同.md)。
- 关联：`pipeline/unity_android_pipeline.py`、`pipeline/vendor/csharp-variant/`、
  `config/environment.json`（`unity_variant`）、`decisions/00` §12/§27、`templates/交付ZIP生产Prompt-v3-unity.md`。

## 1. 背景与目标

构建方提供的 `csharp-variant` 会根据包名种子生成每包专属的外层 ShellRuntime C# 变体
（`.cs` + `PlatformEvents.cs` + `link.xml`）。该变体必须在 **Unity 源码工程** 里参与 IL2CPP 编译，
才能成为游戏二进制的一部分。`PlatformEvents.cs` 是固定名事件契约（`GamePlatform.PlatformEvents`），
跨包字节完全一致，不参与变体重命名。

D28 的目标：

1. `export` 每次自动生成并注入变体，保证「同一工程同一变体、不同工程不同变体」；
2. 导出后证实变体与 `PlatformEvents` 契约确实被编译（不是仅放在目录里）；
3. 变体 `.cs`、`PlatformEvents.cs` 与 `link.xml` **只存在于源码工程**，不进入 `bundle.zip`；
   导出包里只有 IL2CPP 编译结果。

## 2. 接入点与数据流

```
export
  ├─ inject_platform_events()
  │    └─ 先写 <project>/Assets/ShellRuntime/PlatformEvents.cs（固定契约 stub）
  ├─ prepare_variant()
  │    ├─ 清空 <project>/Assets/ShellRuntime/
  │    ├─ 调 csharp-variant --package <seed> --output Assets/ShellRuntime \
  │    │     --target Assets/ShellRuntime --mapping build/unity-variant-mapping.json
  │    ├─ 校验两个 .cs（按入口标记选变体）/ PlatformEvents SHA / link.xml / asmdef 覆盖
  │    └─ 写 build/unity-variant.json（类名、命名空间、token、三文件 SHA256）
  ├─ ExportAndroid（Unity）
  │    └─ 变体与 PlatformEvents 随 Assembly-CSharp 编译进 Il2CppOutputProject/Source/il2cppOutput/
  ├─ verify_variant_compiled()
  │    └─ 在 il2cppOutput 中检索 `struct <类名>_` / `AddComponent_Tis<类名>_`
  └─ verify_platform_events_compiled()
       └─ 检索 `PlatformEvents` / `RaiseStayedInOuter` 符号
```

- **种子**：`--variant-seed`，缺省 `--application-id`。文档允许种子不必等于最终包名，
  因此构建方后续改写包名不影响变体有效性。
- **变体目录**：`Assets/ShellRuntime/` 是 pipeline 管理目录，每次导出前清空重建；不得手工编辑。
- **link.xml**：生成器写入 `Assembly-CSharp`，并保护 `GamePlatform.*`；若 `Assets/` 根或
  `Assets/ShellRuntime/` 下存在 `.asmdef`，程序集名会变化，`prepare_variant` 直接失败。
- **PlatformEvents**：固定契约由 `pipeline/unity/runtime/PlatformEvents.cs` 提供；
  `new-project`/`test` 先注入 stub，`export` 由生成器重写并与 vendored 契约逐字节比对。
- **不进交付包**：`package`/`verify-bundle` 不检查也不携带 `.cs`/`PlatformEvents.cs`/`link.xml`；
  `bundle.zip` 顶层仍只允许 Export Project 根内容。

## 3. 命令变化

`export` 新增两个参数（`--variant-tool` 在 v1.2.0 起必填）：

```bash
python3 pipeline/unity_android_pipeline.py export ... \
  --variant-tool /path/to/csharp-variant-darwin-arm64 \
  [--variant-seed com.example.game]
```

模板 `templates/交付ZIP生产Prompt-v3-unity.md` 的 `export` 命令已加入
`--variant-tool {{变体生成器路径}}`（`config/environment.json` → `unity_variant.path`）。

2026-10-30 复审起，模板在六步命令之前增加一步强制 `preflight`（`python3 -m pi_factory.preflight
--engine unity --unity-version {{Unity版本}}`，须在仓库根目录执行），预检全绿才可开始生产。
生成器的路径/执行位/平台/SHA-256 由预检把关；`export` 本身不读环境基线，因此不得绕过预检直跑。

## 4. 产物与证据

| 产物 | 位置 | 是否进入交付 |
|---|---|---|
| `<变体类名>.cs` | `<project>/Assets/ShellRuntime/` | 否（参与编译） |
| `PlatformEvents.cs` | `<project>/Assets/ShellRuntime/` | 否（参与编译） |
| `link.xml` | `<project>/Assets/ShellRuntime/` | 否（参与裁剪保护） |
| 变体元数据 | `<project>/build/unity-variant.json` | 否 |
| 事件契约证据 | `<project>/build/unity-platform-events.json` | 否 |
| mapping | `<project>/build/unity-variant-mapping.json` | 否（内部排查用） |
| 生成日志 | `<log-dir>/unity-variant.log` | 否 |
| 编译证据 | 导出工程 `Il2CppOutputProject/Source/il2cppOutput/` | 是（编译结果） |

## 5. 失败模式与判别

| 现象 | 判别 |
|---|---|
| 生成器缺失/不可执行 | `prepare_variant` 直接失败 |
| 生成器没有产出两个 `.cs` 或 `link.xml` | 失败并指出目录；旧版只产一个 `.cs` 会被拒绝 |
| `PlatformEvents.cs` 与 vendored 契约 SHA 不一致 | 失败；需同步 `pipeline/unity/runtime/PlatformEvents.cs` 与 `config/environment.json` |
| `link.xml` 未保护 `GamePlatform.*` | 失败并指出文件 |
| 变体被 asmdef 覆盖 | 失败并列出 asmdef 路径 |
| 只换 `.cs` 未换 `link.xml` / 类被裁剪 | 导出后 `verify_variant_compiled` 找不到类符号，失败 |
| `PlatformEvents` 未编译 | 导出后 `verify_platform_events_compiled` 找不到符号，失败 |
| 生成器 `-h` 挂起 | 2026-10-29 版已知行为；2026-11-02 新版已修复。预检**不执行** `-h`，只做路径/执行位/平台/SHA 检查 |

## 6. 边界

- 生成器固化于 `pipeline/vendor/csharp-variant/csharp-variant-darwin-arm64`（macOS arm64）；
  其他平台/Unity 版本需构建方提供对应版本。
- 变体只服务 Unity 外层路由；Cocos 链路不受影响。
- 现有 D26 文档中的 v1.1.0 / 17 个占位符为历史记录，不追溯改写；当前值见本文与 `current.md`。

## 7. 生成器换版（2026-11-02）

- 构建方新版替换原固化程序：SHA `ba1e4a62…` → `aa55222c709725c2f25ce1910afb1406685ef235eaa29dd2d035d33bc42f2f4c`
  （`VENDOR.md`、`config/environment.json`、`current.md` 已同步）。
- 该版二进制合同：`--package/--output/--target/--mapping`、单 `.cs` + `link.xml`、stdout
  `校验 token`、同 seed 确定性均通过；新版 `-h` 立即返回，新增 `-json` 摘要。
  （D30b 起改为三文件合同，见 §8。）
- 模板变化：新增 `MinFrames`（`min_frames`，默认 1）与帧计数协程；联网/缓存判断启动即执行，
  切换前只等已渲染帧数（1.5s 真实时间兜底），不再固定等待两帧 + 0.25s；`InitialConfigBuffer`
  按包微扰（示例 8/12/32 KiB 均属正常）。
- 同 seed 的类名/标识符映射与旧版不同（namespace/token 不变）；每次 `export` 都重新生成，
  不影响「同一工程同一变体」。
- 影响：D30 边界文案已同步（`decisions/00` D30 条、`docs/D30-Unity启动加载进度条.md`）；
  真实导出验证见 [`reports/D28-Unity变体接入-换版验证.md`](../reports/D28-Unity变体接入-换版验证.md)。

## 8. D30b 三文件契约（2026-11-02）

- 生成器 SHA：`aa55222c…` → `cabeb1609b9aa74e1ab05e15c201567753255ab938339708afec5ff4aca87dcc`。
- 产物：`<变体>.cs` + `PlatformEvents.cs` + `link.xml`；`PlatformEvents.cs` 跨包字节一致
  （SHA `cd91fb14ee4e42e5d7731052687aa35d2ea924f36ae6cce170c92cbdbbf6f364`）。
- ShellRuntime 在所有“最终留在外层”的出口调用 `PlatformEvents.RaiseStayedInOuter()`；
  `link.xml` 增加 `GamePlatform.*` 保护。
- `prepare_variant` 要求两个 `.cs`，按 `RuntimeInitializeOnLoadMethod` 选主变体；旧版生成器会被拒绝；
  变体源码必须调用 `PlatformEvents.RaiseStayedInOuter`；生成/校验失败时恢复契约 stub，源码工程保持可编译。
- `new-project`/`test` 先注入 `pipeline/unity/runtime/PlatformEvents.cs` stub，保证加载条可编译；
  `export` 由生成器重写并校验 SHA；`Assets/Scripts` 被 asmdef 覆盖直接失败。
- `config/environment.json` 新增 `unity_variant.contract`；预检新增
  `unity.variant.contract.path` / `unity.variant.contract.sha256`（Unity 预检 64→66 项）。
