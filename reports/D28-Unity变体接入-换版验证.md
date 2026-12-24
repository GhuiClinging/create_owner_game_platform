# D28 生成器换版验证报告（csharp-variant，2026-11-02）

- 关联：[`docs/D28-Unity变体接入.md`](../docs/D28-Unity变体接入.md)、[`reports/D28-Unity变体接入.md`](D28-Unity变体接入.md)、
  [`docs/D30-Unity启动加载进度条.md`](../docs/D30-Unity启动加载进度条.md)、`decisions/00` D30 条。
- 状态：**通过**；真实工程 export / build-verify / AVD 冷启动均已完成，完整六步真实生产仍待跑。

## 1. 换版内容

| 项 | 旧版（2026-10-29） | 新版（2026-11-02） |
|---|---|---|
| SHA-256 | `ba1e4a62d83fd127f3e12fce872c74bdb9426da64fc73f8e7d95a449e2439764` | `aa55222c709725c2f25ce1910afb1406685ef235eaa29dd2d035d33bc42f2f4c` |
| 大小 | 3,086,322 B | 3,086,306 B |
| 形态 | Mach-O arm64 / Go 静态 / ad-hoc / minos 13.0 | 同左 |
| 来源 | 构建方飞书文件 | `/Users/openclaw/Downloads/csharp-variant`（落位前去 `com.apple.quarantine`） |

已同步：`config/environment.json`（`unity_variant.sha256`）、`pipeline/vendor/csharp-variant/VENDOR.md`、
`current.md`、`docs/D28-Unity变体接入.md`、`decisions/00` 与 D30 文档的边界描述。

## 2. 二进制兼容性（预检前实测）

| 检查 | 结果 |
|---|---|
| CLI | `--package/--output/--target/--mapping` 全部支持；新增 `-json` |
| `-h/--help` | 新版立即打印 usage 并 exit 0；旧版挂起（VENDOR.md 已更新） |
| 产物 | 恰好 1 个 `.cs` + `link.xml`；`link.xml` 与旧版逐字节一致（`Assembly-CSharp` 保护） |
| pipeline 合同 | `RuntimeInitializeOnLoadMethod`、`class X : MonoBehaviour`、stdout `校验 token:` 均匹配 |
| 确定性 | 同 seed 连续两次产物完全一致；不同 seed 产出不同 |
| `prepare_variant()` | 全流程通过，`build/unity-variant.json` 的 className/namespace/token/SHA 解析正常 |

## 3. 真实导出（`teenpattib25shmsryxg6` / PLUMAGE）

- 工程：`output/26-10-30/teenpattib25shmsryxg6/production/plumage`
- 参数：Unity 2022.3.62f2 / LANDSCAPE / `org.game.zteenpattipyfp.sxjppnuj` / versionCode 1 / versionName 1.0
- 输出：`production/plumage/build/unity-export-d28v2`
- 结果：`ok=true`、`buildResult=Succeeded`、`exportSizeBytes=425,391,445`
- 变体：`className=lqf77`、`namespace=nna24.cqc34`、`token=nna24`；
  `variant.compiled.matches=4`（`Assembly-CSharp.cpp` 等 4 个 IL2CPP 文件）
- 加载条：`loadingScreen.compiled.matches=4`
- D28 合同：导出工程内无任何 `.cs` / `link.xml`；源码工程 `Assets/ShellRuntime/` 仅有 `lqf77.cs` + `link.xml`
- 工具 SHA：`unity-variant.json` 记录 `aa55222c…`（新版）

## 4. 构建与 AVD

- `build-verify`：`ok=true`、`exportUnchanged=true`；APK 82,837,488 B /
  SHA `dd78f32c768a684f2570c28098bb807ed63dab7d9bffd14092543f85f44c6e19`；
  compile/target 36、minSdk 24、arm64-v8a、`libil2cpp=true`，D11 全项通过（warnings 为既有 raw 路径提示）。
- AVD：Pixel_10（`sdk_gphone16k_arm64`，2424×1080），`adb install` 成功，UnityPlayerActivity 正常启动。
- 冷启动截图（0.6s 间隔）：`seq-5.png` 42%、`seq-6.png` 73%、`seq-8.png` 进入大厅；
  2–3 秒加载条完整播放，未被 ShellRuntime 提前切走（本工程无二层原生 core）。
- `logcat -s ShellRuntime:V` 无输出（该工程未开变体日志），无崩溃/黑屏。

## 5. 行为差异

- 同 seed 类名由旧版 `vxg94` 变为 `lqf77`，namespace/token 不变；每次 `export` 重新生成，
  不影响「同一工程同一变体」。
- 模板新增 `MinFrames`（`min_frames`，默认 1）与帧计数协程；联网/缓存判断启动即执行，
  切换前只等已渲染帧数（1.5s 真实时间兜底），不再固定等待两帧 + 0.25s。
- `InitialConfigBuffer` 按包微扰；本包为 32768（示例中 8/12/32 KiB 均正常）。
- D30 边界文案已从「首帧后约 0.25s」更新为上述实际行为；若工程存在二层原生 core，
  切换可能早于加载条结束，二层加载条仍需另立任务。

## 6. 边界

- 仅验证一个真实工程与一个 AVD 配置；未测物理设备、其他屏幕比例/API。
- 未执行 store signing、AAB、服务端发布与融合。
- 完整六步（`new-project → test → export → build-verify → package → verify-bundle --rebuild`）
  与 `package`/`verify-bundle` 未在本轮重跑；本轮覆盖 export + build-verify + AVD。

## 7. 证据

- 导出结果：`prep/scratch/d28-variant-v2/export.stdout.json`
- 构建结果：`prep/scratch/d28-variant-v2/build-verify.stdout.json`
- 生成器日志：`prep/scratch/d28-variant-v2/logs/unity-variant.log`
- Unity/Gradle 日志：`prep/scratch/d28-variant-v2/logs/unity-export.log`、`gradle-verify.log`
- AVD 截图：`prep/scratch/d28-variant-v2/avd/seq-1..14.png`
- APK：`prep/scratch/d28-variant-v2/PLUMAGE-d28v2.apk`
- 以上均在 `prep/scratch/`（gitignored）。
