# D26 · Phase 4 实施报告（Unity 真实试点）

> 日期：2026-10-26｜执行：pi 生产 + 本机独立验收
> 依据：[`docs/D26-Unity引擎接入Phase4实施方案.md`](../../docs/D26-Unity引擎接入Phase4实施方案.md)
> 上位基线：[`docs/D26-Unity引擎接入基线.md`](../../docs/D26-Unity引擎接入基线.md) v1.12
> 冻结约束：[`decisions/00-生产约束清单.md`](../../decisions/00-生产约束清单.md) §27
> 任务：`gomokujp4mo3s3kjph`｜引擎：Unity 2022.3.62f2｜游戏：`gomoku`（STRATEGY / LANDSCAPE）
> 结论：**Phase 4 PASS（单个真实试点）**。六步 pipeline、AVD 运行、外层 ZIP、两层复验、源码再导出、
> 控制台 17/17 与 Cocos/全量回归均通过；不宣称全品类/跨平台/融合/发布通过。

---

## 1. 环境与版本

| 项 | 值 |
|---|---|
| Host | macOS 26.6.1（arm64） |
| Unity | 2022.3.62f2 |
| Unity JDK | Temurin OpenJDK 11.0.14.1+1（Unity 自带 `AndroidPlayer/OpenJDK`） |
| Android SDK | `/Users/openclaw/Library/Android/sdk`（platform 36） |
| build-tools | 36.0.0（pipeline 选择；35.0.0/36.1.0/37.0.0 也已安装） |
| Unity NDK | 23.1.7779620（Unity 自带） |
| Gradle | 7.5.1（Unity 自带 launcher；无 `gradlew`） |
| AVD | `Pixel_10`（emulator-5554），arm64-v8a，Android 17 / API 37，1080×2424 @420dpi |
| pi | 0.86.1 |
| Unity pipeline | `pipeline/unity_android_pipeline.py` v1.1.0，SHA-256 `d1dace0daaf4831a7c8a38cd5ced308540c5c27fd9e2411b9185ec37f1fc78c9` |
| Unity 模板 | `templates/交付ZIP生产Prompt-v3-unity.md`，SHA-256 `e11f6c2a02b96877ef0acf4fb95f7285a7f6f9af361088b096e330aaea5f95d6` |
| Cocos pipeline | v1.3.0，SHA-256 `153a015bcb5092ca14eb78b8480bf8c1d98b56a1fce662bc32cbc7d99a1685ae`（未改） |

> 2026-10-27 证据落盘修复后当前 pipeline SHA 为 `30ba67e4…`、Unity 模板 SHA 为 `a4996466…`；
> 本表保留试点时的 `d1dace…` / `e11f6c2a…` 历史值。

Step 0 前置门与启动信息见 `step0-readiness.md`、`pilot-start.json`。

---

## 2. 任务身份与结果

| 项 | 值 |
|---|---|
| 任务编号 | `gomokujp4mo3s3kjph` |
| 任务目录 | `output/26-10-26/gomokujp4mo3s3kjph/` |
| 游戏 | `gomoku`（五子棋） |
| 类别 / 方向 | `STRATEGY` / `LANDSCAPE` |
| 包名 | `net.app.rgomokubgza.jcgpxasktx` |
| 应用名 | `PANEXIA`（中文名：琉璃侠） |
| 设计轴 | 彩绘玻璃 · 冷银蓝 · 轨道地图式 · 古典数据字体组 · 剧情章节 · 电影横版+场景微缩 · 造词式 · 水墨武侠 |
| 启动 | 2026-10-26T12:47:29Z（CLI 备选路径；见 §11.6） |
| 完成 | 2026-10-26T14:31:14Z |
| 耗时 | 6,219.795 s（1h43m40s） |
| Attempt | 1 / 3（无重试） |
| pi 退出码 | 0；`production-result.status=success`；`blockers=[]`、`unverifiedItems=[]` |
| 成本 | **$1.29879274936**（LLM $0.66477474936 + 生图 $0.634018；LLM 250 次计价、生图 31 张计价） |
| 外层 ZIP | `gomokujp4mo3s3kjph-unity.zip`，98,606,070 B，SHA-256 `1a17f43e…6df180` |

### 2.1 六步摘要

| 步骤 | 结果 | 关键产物 |
|---|---|---|
| `new-project` | exit 0；targetSdk 36 / minSdk 24 / IL2CPP / ARM64 / LANDSCAPE；test-framework 1.1.33 | `production/panexia/`、`build/unity-prepare.json`、`unity-create.log`、`unity-prepare.log` |
| `test` | 38 / 38 通过；failed=0、errors=0 | `evidence/test-results/unity-editmode.xml`、`unity-test.log` |
| `export` | `BuildResult=Succeeded`；347,321,599 B；build-tools 36.0.0 | `build/unity-export/`、`unity-export-result.json`、`unity-export.log` |
| `build-verify` | APK 31,414,195 B；SHA-256 `ad66a241…8e85ec73`；D11 全过；原导出不变 | `evidence/acceptance.apk`、`apk-badging.{txt,json}`、`gradle-verify.log` |
| AVD 运行 | Pixel_10 安装/启动/三模式/活动/商店/设置/重启/返回 | `evidence/runtime/`（25 张截图 + 会话日志） |
| `package` | `bundle.zip` 92,159,948 B；SHA-256 `1a7190dc…45fccd8e`；2,399 条目 | `delivery-staging/bundle.zip` |
| `verify-bundle --rebuild` | 全新目录重建 APK 过 D11；不依赖原导出 | `verify-bundle.log`、本次独立复验 JSON |
| 外层 ZIP | 8 个文件；manifest/icon/5 截图/bundle；合同通过 | `gomokujp4mo3s3kjph-unity.zip` |

---

## 3. Export Project 合同

- 顶层：`launcher/`、`unityLibrary/`、`gradle/`、`settings.gradle`、`build.gradle`、`gradle.properties`；
  无 `Assets/`、`ProjectSettings/`、`Packages/`、`launcher/build/`、`unityLibrary/build/`、`.gradle/`、
  `.idea/`、`symbols/`、`local.properties`、APK/AAB/OBB、keystore、日志。
- SDK：compile/target 36、min 24；ABI：arm64-v8a；后端：IL2CPP；无 AAB/split/OBB。
- 身份：`applicationId net.app.rgomokubgza.jcgpxasktx`、`versionCode 1`、`versionName 1.0`。
- 权限并集恰好三条：`INTERNET`、`ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE`；无 BILLING。
- 图标：五档 `app_icon.png` = 48/72/96/144/192；adaptive XML 已移除。
- 保留：`Il2CppOutputProject/IL2CPP/build/deploy/`（325 条目，含可执行 `il2cpp` 与
  `bee_backend/mac-arm64/bee_backend`）与 `Source/il2cppOutput/`（205 条目）。
- build-tools：两个模块统一 36.0.0（`rewrites=2`）。

---

## 4. 验收 APK

| 项 | 值 |
|---|---|
| 路径 | `evidence/acceptance.apk` |
| 大小 | 31,414,195 B |
| SHA-256 | `ad66a241e135ca2eae1ada691dccaa9e7eb706d13b75c8ada3472e8a8e85ec73` |
| badging | `net.app.rgomokubgza.jcgpxasktx` / versionCode 1 / versionName 1.0 |
| SDK | compile 36 / target 36 / min 24 |
| 权限 | INTERNET / ACCESS_NETWORK_STATE / ACCESS_WIFI_STATE（恰好三条） |
| 计费 | 无 BILLING / 无 billingclient |
| ABI / 后端 | arm64-v8a / IL2CPP；APK 内 `libil2cpp.so`、`libunity.so`、`libmain.so` |
| 启动 | `launchable-activity: com.unity3d.player.UnityPlayerActivity`；本机独立安装并以 `monkey` 启动成功（PID 17953） |

`build-verify` 在临时副本构建，原导出哈希前后不变；D11 全项通过。

---

## 5. `bundle.zip`

| 项 | 值 |
|---|---|
| 路径 | `delivery-staging/bundle.zip` |
| 大小 | 92,159,948 B |
| SHA-256 | `1a7190dcebe9311953d6f71c7ee33fb85b2d39570f3904ebc493a53445fccd8e` |
| 条目 / 解压体积 | 2,399 / 347,328,315 B |
| 第一层 | `launcher/`、`unityLibrary/`、`gradle/`、`settings.gradle`、`build.gradle`、`gradle.properties` |
| 禁止项 | 无源码、缓存、`.gradle`、`.idea`、`local.properties`、APK/AAB/OBB、keystore、日志、制作机绝对路径 |
| 保留 | IL2CPP deploy + Source；`il2cpp` / `bee_backend` 执行位 |

`verify-bundle` 的 347,328,315 B 解压体积高于脚本内置 300 MB 提示阈值；本机独立检查确认
第一层正确、无 `launcher/build/`、`unityLibrary/build/`、`.gradle/` 等缓存，体积来自真实游戏的
IL2CPP Source（205 条目）与 deploy（325 条目），不是误打构建缓存。该提示为 warning，不判失败。

---

## 6. AVD 运行证据

- `Pixel_10`（emulator-5554），arm64-v8a，Android 17 / API 37，1080×2424 @420dpi，headless 启动。
- `evidence/runtime/` 共 25 张真实设备截图 + `gauntlet-session.log` + `geometry-raw.txt`。
- 生产期间 pi 记录：SILVERSIGIL 胜利（+120 shards / +25 rating）、SHARDBLITZ 限时结束、
  LATTICEVEIL 四棋盘 lives 结束（200 score / +25 shards / +5 rating）；章节领取 GLASSREACH
  （150 shards + Graphite Veil 棋盘，哨站显示 EQUIPPED）；商店购买；设置滑杆/开关重启后保留；
  BACK 与退出桌面确认；无崩溃/黑屏/卡死。
- 本次验收独立复核：最终 `acceptance.apk` 在 Pixel_10 上安装成功并以 launcher activity 启动
  （PID 17953）；未在本次验收中逐模式重玩，三模式运行证据来自生产任务的 25 张截图与会话日志。
- 运行时截图来源为 `adb exec-out screencap`，不是编辑器预览或设计稿。

---

## 7. 外层 ZIP 与两层复验

### 7.1 外层 ZIP

| 项 | 值 |
|---|---|
| 路径 | `output/26-10-26/gomokujp4mo3s3kjph/gomokujp4mo3s3kjph-unity.zip` |
| 大小 | 98,606,070 B |
| SHA-256 | `1a17f43eb8f115f408daece5c8214f3bb748949363ed4516eb9949cdbd6df180` |
| 文件 | `manifest.json`、`icon.png`、`screenshots/01..05.png`、`bundle.zip`（8 个文件） |
| manifest | 9 字段；`platform="unity"`；`code="panexia"`；`defaultName="PANEXIA"`；`targetPackageName` 一致；`version="1.0"`；zh/en locales |
| icon | 1024×1024；无透明外边距 |
| screenshots | 5 张 1024×500；五张源图不同；`store-posters.json` v3 与 raw 一致 |
| 禁止项 | 无证据、源码、APK、日志、keystore、原参考图、绝对路径 |

### 7.2 独立两层复验

- 外层 ZIP 解压到 `prep/scratch/unity-phase4/verify-outer/outer/`；取其中的 `bundle.zip`。
- 本机独立运行 `verify-bundle --rebuild`：
  - `ok=true`；bundle SHA `1a7190dc…`；2,399 条目；第一层正确。
  - 重建 APK 31,413,803 B，SHA-256 `471502fd8f840015f7f50958fffc27cea6b841764f79820e9c07266b50dda3c0`；
    compile/target 36、min 24、权限三条、arm64-v8a、`libil2cpp=true`、`billing=false`。
  - 该次独立重建由 Unity pipeline v1.1.0 / SHA `d1dace…` 产出；完整证据另存为
    `prep/unity-phase4/verify-bundle-outer-d1dace.json`。
- 2026-10-27 复审：用当前 pipeline v1.1.0 / SHA `30f82a08…` 对同一交付 bundle 重跑
  `verify-bundle --rebuild`：
  - `ok=true`；重建 APK 31,413,863 B，SHA-256
    `ba8aab87268efc81e42b7c1979e8742459a0b9e3c9b64326db48daaf044751ef`；
    `buildToolsVersionUsed=36.0.0`；compile/target 36、min 24、权限三条、arm64-v8a、
    `libil2cpp=true`、`billing=false`。
  - 重建 APK 的 badging 文本与 contract JSON 与验收 APK 的 `evidence/test-results/apk-badging.{txt,json}`
    哈希一致（`e1b2da3f…` / `1bb70158…`）。
  - 证据：`prep/unity-phase4/verify-bundle-outer.json`；
    `prep/unity-phase4/evidence/rebuild-30f82a08/{verify-bundle-summary.json,apk-badging.txt,apk-badging.json,apk-badging-raw.json,verify-bundle-log.txt,SHA256SUMS}`。
- 生产任务的 `verify-bundle --rebuild`（agent 运行）产出 31,414,159 B、SHA `34eed75c…`，同样过 D11。
  多次重建 SHA 不同属正常（构建非确定性）；均通过 D11，交付物以 `acceptance.apk` 和三份最终哈希表为准。
- 2026-10-27 后续证据落盘修复（commit `bfed48a`）：`verify-bundle --rebuild` 改为独立 run 目录 + 原子写，
  当前 pipeline SHA `30ba67e4…`；本报告保留上述 `30f82a08…` 复审记录，两者不混用。

---

## 8. 源码可再导出

- 将 `production/panexia/` 的 `Assets/`、`ProjectSettings/`、`Packages/` 复制到 scratch
  （排除 `Library/`、`Logs/`、`build/`，共 17 MB），运行公共脚本 `export`：
  - `ok=true`、`BuildResult=Succeeded`、347,321,599 B、build-tools 36.0.0（rewrites=2）。
  - 权限三条、五档图标、Editor 脚本 SHA 与生产一致。
- 该检查使用副本，不修改交付源码工程，不覆盖原导出。
- 证据：`prep/unity-phase4/reexport.json`、`prep/scratch/unity-phase4/reexport-logs/`。

---

## 9. 控制台与证据清单

- TUI 任务表：

```text
日期      任务                   引擎   状态     成本    ZIP
26-10-26  teenpattimh321rrro1bn  Cocos  success  ≥$1.36  ✔
26-10-26  teenpattim1m6lh2yxxtr  Cocos  success  ≥$1.03  ✔
26-10-26  gomokujp4mo3s3kjph     Unity  success  $1.30   ✔
```

- `dispatcher status`：`engine="unity"`、`engine_version="2022.3.62f2"`、
  `zip_name="gomokujp4mo3s3kjph-unity.zip"`、`production_result.status="success"`。
- `stages.checklist(..., engine="unity")`：**17 / 17**；报告 3 为
  `03-unity-android-build-runtime.md`；ZIP 名为 `-unity.zip`。可复核证据：
  `prep/unity-phase4/console-checklist.json`（2026-10-27 只读重算，含 17 项与 dispatcher status）。
- TUI 由登录终端启动，状态栏 `KEY 已设置`、`锁: 空闲`；启动生产后由本次验收只读复核。
  生产后未保留终端截图，本报告以 `console-checklist.json` 的 checklist/status 记录为可复核证据。

---

## 10. 缺陷、偏差与证据校正

### 10.1 项目级 Editor 补齐（重要）

生产任务为通过真实构建/运行，在**项目内**新增两个 Editor 文件（未改公共 pipeline/Editor 脚本）：

1. `Assets/Editor/Panexia/PanexiaAndroidManifest.cs`
   - 原因：pipeline 写入的自定义主 manifest 会让 Unity 丢弃默认 launcher activity，导致 APK
     `aapt2 dump badging` 无 `launchable-activity`、`am start` 失败。
   - 处理：`IPostGenerateGradleAndroidProject` 在导出后幂等重注入标准
     `com.unity3d.player.UnityPlayerActivity` 声明；不触碰 Gradle 文件或
     `unityLibrary/AndroidManifest.xml`。
2. `Assets/Editor/Panexia/PanexiaProjectSettings.cs`
   - 原因：`stripEngineCode` 开启时，uGUI 的 `StandaloneInputModule` 无法创建 `BaseInput`，
     设备上输入完全失效（log 反复 `Could not produce class with ID 115`）。
   - 处理：在构建前关闭 engine code stripping，并用 `Assets/link.xml` 保留事件系统类型。

两项都是项目级文件，随源码工程保留；Phase 5 应评估是否上收公共 Editor 骨架/模板，避免每个
Unity 游戏重复补齐。该发现已回写 D26 §11。

### 10.2 名称合规修复

- 自动扫描发现商店标签 `WARDGLASS RELIC` 命中核心词 `relic`；改为 `WARDGLASS AMULET` 后重新导出、
  重新构建、重新截图；最终 APK SHA `ad66a241…` 与三份报告最终哈希表一致。

### 10.3 验收期间发现并修正的证据不一致

- `reports/03` 的 `build-verify` 行仍写旧 APK SHA `8a1a3973…`，最终 APK 为 `ad66a241…`。
- `reports/03`、`production-result.json`、`production-evidence-manifest.json` 的导出体积仍写旧值
  328,417,007 B，实际 `unity-export-result.json` 为 347,321,599 B。
- 处理：改为最终值；同步更新 `SHA256SUMS` 的 report 03 哈希与 `run-summary.json` 的
  `production_result.sha256` / `mtime_ns`。
- `prep/unity-phase4/evidence/run-result.json` 是修正前的 dispatcher 完成快照（保留原始内容，
  并加 `superseded`/`superseding_*` 标注说明被覆盖）；修正后的
  `production-result.json` / `run-summary.json` 为权威记录。
- **交付物未受影响**：外层 ZIP、`bundle.zip`、`acceptance.apk` 的字节与 SHA 均未变；
  以上只修正 ZIP 外的证据文本。

### 10.4 其他偏差/提示

- 启动使用方案 §7 Step 1 的 **CLI 备选路径**（未走 TUI 新建对话框）；TUI 只读看板已补做，
  任务表显示 Unity/success/ZIP ✔。报告如实记录该偏差。
- `bundle.zip` 解压 347,328,315 B，高于 pipeline 内置 300 MB 提示阈值；本机确认不是构建缓存，
  见 §5。
- 生产任务重建、Phase 4 本机独立重建与 2026-10-27 复审重建的 APK 哈希均不同
  （31,414,159 B / 31,413,803 B / 31,413,863 B），均过 D11；非确定构建属预期。

### 10.5 运行时截图重复（复核限制）

- `evidence/runtime/08-latticeveil-midboard.png` 与 `09-latticeveil-result.png` 字节完全相同
  （SHA `47cce6ff…`）；`16-match-rimeweave.png` 与 `17-hint-used.png` 也完全相同
  （SHA `ad04736a…`）。独立复验已确认两组哈希与真实文件一致，因此不是抄写错误。
- 因此「LATTICEVEIL 结算结果」与中途棋盘是同一帧、「使用提示后」与提示使用前是同一帧；
  这四张截图不能作为独立证据支撑 `production-result.json` notes 中对应结论。原始原因未记录。
- 处理：保留原证据不改写，在此明确标注限制；如需独立证据，应在设备上重新采集结算画面与
  提示使用后的画面，再更新 `SHA256SUMS` 与截图哈希。

### 10.6 独立校验器 `verify_delivery.py` 已知限制（一次性脚本）

`prep/unity-phase4/verify_delivery.py` 只服务 Phase 4 这一次独立复验，未按产品级校验器硬化。已知限制：

1. 外层 ZIP 未查重复成员/符号链接，也未拒绝额外目录条目；内层 bundle 已查重名/符号链接。
2. evidence 层 SHA256SUMS 路径未做 containment，绝对路径或 `..` 可逃出任务目录。
3. 必需项只查文件名；零字节 native/IL2CPP 文件或空 Source 目录条目可通过。
4. 只读 `production-result.json` 的 artifacts 哈希，不校验 `status`/`blockers`/`unverifiedItems`。
5. 1 MiB 分块边界可能把跨块的 `/Users/runner/` 误报为制作机路径。
6. SHA256SUMS 重复 `(layer,path)` 静默覆盖，少字段行直接丢弃。
7. `bee_backend` 执行位用 `any()` 扫描子树，可能被额外可执行条目掩盖；native-code 只取第一个 ABI。
8. screenshot/icon 只校验尺寸，不校验格式/可解码性。

复用前至少需修 1–4；本次不修改交付物和历史证据。

---

## 11. 未验证项与已知限制

1. 本次 host 验收**未逐模式重玩**游戏；三模式/活动/商店/设置/重启的运行证据来自生产任务的
   25 张设备截图与会话日志。host 独立验证了最终 APK 的安装与启动。
2. 项目级 Editor 补齐目前只在 `panexia` 内；公共骨架/模板尚未内置，后续 Unity 游戏需复现或由
   Phase 5 上收。
3. `bundle.zip` 体积提示为 warning，不是合同失败；如果后续游戏更大，需要重新评估 pipeline
   的提示阈值。
4. 未覆盖第二个游戏/品类（`puzzle` 等）、Unity 6000.3、融合、跨平台、商店提审/发布。
5. 商店五图通过 `posters check --strict`；生产任务已做 read-back；host 未另做审美评分，
   五张图与 icon 已随完成报告发送给用户复核。

---

## 12. 回归

| 检查 | 结果 | 证据 |
|---|---|---|
| Unity preflight | 46 / 46 通过，failed=[] | `preflight-unity-post.json` |
| Cocos preflight | 42 / 42 通过，failed=[] | `preflight-cocos-post.json` |
| 全量 pytest | Phase 4 当时 **876 passed / 35 skipped / 381 subtests**；Phase 5 后审查修复后 **877/35/384**；2026-10-27 证据落盘修复后 **878 passed / 35 skipped / 384 subtests** | `regression.txt`、`prep/unity-phase5/regression-final.txt` |
| Cocos dry-run | `ok=true`、`engine=cocos`、`zip_name=blackjack…zip`（无 `-unity`）、任务目录未创建 | `dry-run-cocos-post.json` |
| 基线 SHA | Cocos/Unity pipeline/模板/environment 与 Step 0 完全一致 | `baseline-hashes.txt` vs `baseline-hashes-post.txt` |

说明：Cocos dry-run 最初用 `--game gomoku` 被 `REGISTRY_DAILY_GAME_LIMIT` 拒绝，因为本次 Unity
试点当日已使用 `gomoku`；改用 `blackjack` 后零写入通过。这不是 Cocos 回归。

---

## 13. 结论

**Phase 4 PASS（单个真实试点）。**

可以宣称：

> 1 个真实 Unity 游戏（`gomoku` / PANEXIA）已完成端到端生产；六步公共 pipeline、AVD 真实运行、
> 外层 `<任务编号>-unity.zip`、两层解压复验、源码再导出、控制台 17/17 与 Cocos/全量回归均通过；
> Unity 真实生产链路已验证。

不可以宣称：

> Unity 全品类/全部游戏通过；Unity 6000.3.x LTS 已验证；与融合脚本兼容；跨平台可重建；
> 商店提审/发布通过；内容质量已达到所有品类标准。

下一步：

1. **Phase 5 文档回填**：D26/decisions/docs/README/AGENTS/current/`reports/D26-Unity引擎接入.md`。
2. 评估把 launcher activity 重注入与 `stripEngineCode` 处理上收公共 Editor 骨架/模板（D26 §11）。
3. 第二个游戏/竖屏品类试点可按需另立（Phase 6 或后续 D 项），不在本次范围。

---

## 14. 证据索引

| 证据 | 路径 |
|---|---|
| 任务根目录 | `output/26-10-26/gomokujp4mo3s3kjph/` |
| 外层 ZIP | `output/26-10-26/gomokujp4mo3s3kjph/gomokujp4mo3s3kjph-unity.zip` |
| 源码工程 | `output/26-10-26/gomokujp4mo3s3kjph/production/panexia/` |
| Export Project | `output/26-10-26/gomokujp4mo3s3kjph/production/panexia/build/unity-export/` |
| bundle | `output/26-10-26/gomokujp4mo3s3kjph/delivery-staging/bundle.zip` |
| 验收 APK | `output/26-10-26/gomokujp4mo3s3kjph/evidence/acceptance.apk` |
| 四份报告 | `output/26-10-26/gomokujp4mo3s3kjph/evidence/reports/` |
| 运行截图/日志 | `output/26-10-26/gomokujp4mo3s3kjph/evidence/runtime/` |
| 本报告 | `prep/unity-phase4/phase4-report.md` |
| Step 0 | `prep/unity-phase4/step0-readiness.md` |
| 启动记录 | `prep/unity-phase4/pilot-start.json` |
| 六步/哈希 | `prep/unity-phase4/six-step-timings.txt` |
| 外层 ZIP 独立检查 | `prep/unity-phase4/outer-zip-verification.json` |
| 外层 ZIP 独立重建 | `prep/unity-phase4/verify-bundle-outer.json`；`prep/unity-phase4/verify-bundle-outer-d1dace.json`；`prep/unity-phase4/evidence/rebuild-30f82a08/` |
| 控制台清单/状态 | `prep/unity-phase4/console-checklist.json` |
| 源码再导出 | `prep/unity-phase4/reexport.json` |
| 商店图检查 | `prep/unity-phase4/posters-check.json` |
| 回归 | `prep/unity-phase4/regression.txt` |
| 小型证据副本 | `prep/unity-phase4/evidence/` |
