# Phase 4 人工验收清单（交付包与商店图）

> 任务：`gomokujp4mo3s3kjph`｜游戏：`gomoku` / **PANEXIA**（琉璃侠）｜包名：`net.app.rgomokubgza.jcgpxasktx`
> 日期：2026-10-27｜状态：**待人工验收**（Phase 5 文档回填已完成）
> 自动验收报告：[`prep/unity-phase4/phase4-report.md`](phase4-report.md)

## 1. 产物位置

| 产物 | 路径 |
|---|---|
| 最终交付 ZIP | `output/26-10-26/gomokujp4mo3s3kjph/gomokujp4mo3s3kjph-unity.zip` |
| 外层 ZIP 解压区（人工验收用） | `prep/scratch/unity-phase4/manual-outer/`（可新建） |
| 商店五图 | `output/26-10-26/gomokujp4mo3s3kjph/delivery-staging/screenshots/01..05.png` |
| 图标 | `output/26-10-26/gomokujp4mo3s3kjph/icon.png` |
| 验收 APK | `output/26-10-26/gomokujp4mo3s3kjph/evidence/acceptance.apk` |
| 内层 bundle | `output/26-10-26/gomokujp4mo3s3kjph/delivery-staging/bundle.zip` |
| 四份报告 | `output/26-10-26/gomokujp4mo3s3kjph/evidence/reports/` |
| 运行截图/日志 | `output/26-10-26/gomokujp4mo3s3kjph/evidence/runtime/` |

## 2. 外层 ZIP

- [ ] 只有 8 个文件：`manifest.json`、`icon.png`、`screenshots/01..05.png`、`bundle.zip`
- [ ] 根级无 `store-assets/`、任务目录、报告、日志、APK、证据、参考图
- [ ] `manifest.json` 9 字段：`schemaVersion` / `code=panexia` / `defaultName=PANEXIA` /
      `category=STRATEGY` / `orientation=LANDSCAPE` / `platform=unity` /
      `targetPackageName=net.app.rgomokubgza.jcgpxasktx` / `version=1.0` / `locales`（zh/en 均有 name+description）
- [ ] `icon.png` = 1024×1024，无透明外边距，画面为 scene-miniature，无烘焙文字/圆角
- [ ] 五张截图均为 1024×500，五张源图不同，构图不重复

## 3. 商店五图逐张看

| 图 | 看什么 | 结果 |
|---|---|---|
| 01 | 大厅主视觉；标题 `PANEXIA`、短句 `Walk the glass road` 逐字；真实 UI/模式入口可辨 | ☐ |
| 02 | 核心玩法；标题 `SEAL FIVE STONES`、短句 `You move first, always`；棋盘/落子/按钮来自真实截图 | ☐ |
| 03 | 模式/活动；标题/短句逐字；不出现额外营销文案 | ☐ |
| 04 | 商店/成长；标题/短句逐字；商品/货币/按钮来自真实截图 | ☐ |
| 05 | 章节/结算；标题/短句逐字；数值/状态来自真实截图 | ☐ |
| icon | 与五图同一世界观；缩到 48/96 仍可辨认；无文字（本游戏无玩法名称标签） | ☐ |

重点：不得有模型新增/改写的 UI、数字、按钮；不得有额外营销文案；不得把设计稿/编辑器预览冒充运行截图。

## 4. `bundle.zip`

- [ ] 第一层：`launcher/`、`unityLibrary/`、`gradle/`、`settings.gradle`、`build.gradle`、`gradle.properties`
- [ ] 无 `Assets/`、`ProjectSettings/`、`Packages/`、`launcher/build/`、`unityLibrary/build/`、`.gradle/`、
      `.idea/`、`symbols/`、`local.properties`、APK/AAB/OBB、keystore、日志、制作机绝对路径
- [ ] 保留 `Il2CppOutputProject/IL2CPP/build/deploy/`（含可执行 `il2cpp`、`bee_backend`）与
      `Il2CppOutputProject/Source/il2cppOutput/`
- [ ] `launcher/build.gradle` 的 `applicationId`、两个模块的 `versionCode=1` / `versionName=1.0`、
      `strings.xml` 的 `PANEXIA` 与外层 manifest 一致
- [ ] 五档 `app_icon.png` 48/72/96/144/192；权限恰好 INTERNET / ACCESS_NETWORK_STATE / ACCESS_WIFI_STATE

说明：解压约 347 MB，高于 pipeline 300 MB 提示阈值；已确认是真实游戏 IL2CPP deploy/Source，
不是构建缓存，warning 不判失败。

## 5. 验收 APK（建议真机/模拟器）

- [ ] `adb install -r evidence/acceptance.apk` 成功；从桌面图标启动
- [ ] 横屏；冷启动无崩溃/黑屏/卡死
- [ ] 三个模式都能进入、操作、自然结束、结算、重开、返回大厅：
      SILVERSIGIL / SHARDBLITZ / LATTICEVEIL
- [ ] 五个活动可参与、进度/完成/领取、防重复领取；重启后领取状态仍在
- [ ] 商店可购买/扣款/限制/存档；设置音乐/音效/说明；重启后保留
- [ ] 非限时模式开始后至少 30 秒不操作，不会自动行动/结算；合法操作能推进
- [ ] BACK 返回、退出桌面确认；后台恢复
- [ ] 字体三角色真实显示；音乐/音效可听；图标与 `icon.png` 同源
- [ ] 若用 `aapt2 dump badging`：compile/target 36、min 24、权限三条、无 BILLING、arm64-v8a

## 6. 证据与报告

- [ ] `evidence/reports/01..04` 四份报告存在；报告 3 为 `03-unity-android-build-runtime.md`
- [ ] `evidence/production-result.json`：`status=success`、`engine=unity`、`zipPath` 指向外层 ZIP
- [ ] `evidence/engine.json`：引擎/版本/模板 SHA/pipeline SHA
- [ ] `environment.md`、`material-sources.md`、`design-identity.json`、`store-posters.json`、
      `store-posters/raw/`、`runtime/`、`acceptance.apk`、`SHA256SUMS` 齐全
- [ ] `SHA256SUMS` 中外层 ZIP / bundle / APK / 交付文件哈希可复核

## 7. 校验命令

```bash
cd /Users/openclaw/workspace/pi && unzip -l output/26-10-26/gomokujp4mo3s3kjph/gomokujp4mo3s3kjph-unity.zip
```

```bash
cd /Users/openclaw/workspace/pi && shasum -a 256 output/26-10-26/gomokujp4mo3s3kjph/gomokujp4mo3s3kjph-unity.zip output/26-10-26/gomokujp4mo3s3kjph/delivery-staging/bundle.zip output/26-10-26/gomokujp4mo3s3kjph/evidence/acceptance.apk
```

```bash
cd /Users/openclaw/workspace/pi && python3 -m pi_factory.posters check output/26-10-26/gomokujp4mo3s3kjph --strict
```

## 8. 已知说明（不影响验收）

- 生产任务在项目内新增两个 Editor 文件：launcher activity 重注入、关闭 Strip Engine Code；
  原因与影响见报告 03 §4 和 `phase4-report.md` §10.1。
- 名称扫描曾命中 `WARDGLASS RELIC`，已改为 `WARDGLASS AMULET` 并重新构建。
- 验收期间修正了 ZIP 外证据文本中的旧 APK SHA/导出体积；交付 ZIP/bundle/APK 字节未变。

## 9. 验收记录

- 验收人：
- 日期：
- 结论：☐ 通过　☐ 有条件通过　☐ 不通过
- 问题/备注：
