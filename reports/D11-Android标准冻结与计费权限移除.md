# D11 报告 · Android 交付标准冻结（compile/target SDK 36）与移除内置计费权限

- 日期：2026-10-14 ｜ 范围：冻结文档、公共脚本 v1.2.0、pi 侧基线/预检、提示词模板、验收矩阵、存量登记
- 锚点：公共脚本 `a-to-b/bundle/py/cocos_android_pipeline.py` **v1.2.0**，sha256
  `dd7e67155f4dcf5f9233861d1360341b75cc3fa16022e5dbaacb81c8cdd44b65`；a-to-b 提交 `91b471c`（v1.2.0）
  + `e2f5a37`（OCR 第 2 轮修复）（分支 `fix/unify-gomoku-package`，本地仓库无远端）；提示词模板 sha256
  `4dd69752cfc55008180157403ebd5accc9d345d081d301767c75faa0931bb612`（17 占位符 / 70 处不变）
- pi 侧提交：`d0767f3` + `1fe3c11` + OCR 修复回填 `76acadc`，已推送 `origin/main`

## 一、冻结口径（`decisions/00` §19）

| 编号 | 约束 | 机器判定 |
| --- | --- | --- |
| **C1** | compile/target SDK 冻结 36（minSdk 23 不变） | `PROP_COMPILE_SDK_VERSION=36`、`PROP_TARGET_SDK_VERSION=36`、`apiLevel=36`（禁死键 `targetSdkVersion`）、`appBundle=false`；APK badging = compile 36 / target 36 / min 23 |
| **C2** | 不允许内置 Google Play Billing | APK 不得含 `com.android.vending.BILLING` 与 `com.android.billingclient` 类；权限集合固定**白名单三条** `{INTERNET, ACCESS_NETWORK_STATE, ACCESS_WIFI_STATE}`（多一条即失败）；`PROP_ENABLE_GOOGLE_BILLING`/`PROP_ENABLE_GOOGLE_PLAY_GAMES` 不得为 true；`PROP_ENABLE_INSTANT_APP=false` |

设计取舍（已拍板）：
1. **只移除 BILLING 一个权限节点**（引擎 `:libcocos` 清单贡献），其余权限原样保留；
2. **白名单**而非黑名单——防未来静默长出新权限，新增权限必须人工修订 §19 + 脚本常量；
3. **内置终检**——`build` 与 `verify-bundle --rebuild` 直接对产物 APK 跑 `aapt2 dump badging`，
   不依赖任务 agent 自觉核对；
4. **存量不追溯**（blackjack/goldminer 维持原样，见 §六）；5. a-to-b **最小提交**；6. 分两批执行。

## 二、改动清单

| 文件 | 改动 |
| --- | --- |
| `decisions/00-生产约束清单.md` | 新增 **§19（D11）**；§2 增「Android 交付合同」；§12 增模板修订记录；§15 更新 pipeline v1.2.0 + 白名单 |
| `a-to-b/bundle/py/cocos_android_pipeline.py` | v1.1.0→**v1.2.0**：常量合同、`Identity` 固定 compile/target=36、`normalize_app_manifest()` 幂等注入、`apiLevel`/死键、`PROP_ENABLE_INSTANT_APP=false`、`validate`/`validate_bundle` 断言、`assert_apk_contract()` 终检、`REQUIRED_PATHS` 增 app 清单、**幂等缺陷修复** |
| `a-to-b/bundle/py/test_cocos_android_pipeline.py` | 4→**14 例**（幂等、声明改写、5 类负例、build-config、bundle 篡改、aapt2 选择、全量幂等） |
| `a-to-b/bundle/py/README.md` | v1.2.0 说明 + 硬规则（SDK 契约、清单注入、白名单、INSTANT_APP、终检） |
| `config/environment.json` | `android.compile_sdk/target_sdk=36`、`android.allowed_permissions` 三条；`pipeline.version=1.2.0`、新 sha256、`repo_head=91b471c` |
| `pi_factory/preflight.py` | 新增 `pipeline.version`、`pipeline.contract`（导入脚本常量逐值比对）、`android.aapt2`；29→**32 项**；OCR 三条加固（零写入/先校验后导入/None 判定） |
| `tests/test_preflight.py` | fixture 补合同假脚本与 `aapt2`；25→**27 例**（版本不符、合同漂移、缺 aapt2、缺基线值、零字节码缓存） |
| `templates/交付ZIP生产Prompt-v3.md` | §1 版本行、§3.10 无计费+白名单、§5 公共脚本管理段、§5.6 SDK 属性、§7.6 验收项（badging 摘要入证据） |
| `templates/PLACEHOLDERS.md` | D11 修订记录（占位符集合不变） |
| `docs/整体设计.md` / `current.md` / `docs/输出与证据布局.md` | 组件表/不变量/约束归属/版本锚点；看板 D11；retrofit 证据命名约定 |

## 三、公共脚本实现要点（v1.2.0）

1. **收敛（导出后自动、工程侧不可绕过）**
   - `normalize_app_manifest()`：补 `xmlns:tools`（插在 `xmlns:android` 后）；任何形态的 BILLING 声明
     （含多行元素）整行移除后在最后一条 `uses-permission` 后重写唯一规范行，沿用该行缩进；
     无 uses-permission 时插在 `<application>` 前。**文本其余部分逐字节保留**。
   - `normalize_android()`：`PROP_COMPILE/TARGET_SDK_VERSION=36`、`PROP_ENABLE_INSTANT_APP=false`
     （`normalize_optional_property`，兼容注释行/缺省）；`PROP_ENABLE_GOOGLE_BILLING`/`GOOGLE_PLAY_GAMES`
     存在即收敛为 false；`normalize_build_config()` 写 `apiLevel=36` 并 `pop("targetSdkVersion")`。
2. **断言（不构建也能查包内容）**：`validate` / `package` / `verify-bundle` 检查 gradle.properties、
   app 清单（tools 命名空间、BILLING 唯一且为 remove 形态、权限白名单等值）、build-config
   （apiLevel/死键/appBundle）。
3. **终检（产物级）**：`assert_apk_contract()` 用 SDK 内最新 `build-tools/*/aapt2` 跑 badging，
   断言包名/版本、compile/target/min、权限集合等值；再读 `classes*.dex` 断言无 `com.android.billingclient`。
   挂在 `build --apk-output`（所有构建）与 `verify-bundle --rebuild` 上。
4. **幂等缺陷修复（先红后绿，见 §四）**：`normalize_app_build()` 改为「移除全部 `RES_PATH=` 行
   （保留首个之前的空行、丢弃行间空行）→ 在首个位置重写规范块」；`normalize_cfg_cmake()` 跳过既有标准标记行。
   并修正一处 `re.sub` 替换串转义语义差，保证与已交付文件逐字节一致。

## 四、测试证据（先红后绿）

### 4.1 先红：1.1.0 的 normalize 非幂等（真实交付工程复现）

对已交付 puzzle 工程副本跑 **1.1.0** 的 normalize：3 个文件被改写——`app/build.gradle`、`instantapp/build.gradle`
各被追加一条重复的 `RES_PATH = RES_PATH.replace("\\", "/")`；`cfg.cmake` 重复插入标准标记
（证据：`prep/scratch/D11-验收/06-normalize-三文件差异.txt`）。v1.2.0 修复后：**连续两次 normalize
均为字节 no-op**（442 条目哈希清单全等），并新增 `test_normalize_is_idempotent` 锁定。

### 4.2 单元与预检

| 项 | 结果 | 证据 |
| --- | --- | --- |
| a-to-b 单测 | **16/16 OK**（新增：注入幂等、全量幂等、声明改写、删 remove/改 target/apiLevel 漂移/加第 4 权限/INSTANT_APP 五类负例、bundle 篡改拒绝、aapt2 版本排序、跨行元素无残片、dex 双形态检出） | `test_cocos_android_pipeline.py` |
| pi 全量白测 | **287 例 OK**（skipped=10 为 .venv 专属 app 测试） | `prep/scratch/D11-验收/16-pi全量测试.txt` |
| 真实 preflight | **32/32 全绿**（`pipeline.version`/`pipeline.contract`/`android.aapt2` 新项） | 本机实测 |
| 预检零写入 | 导入公共脚本不再产生 `__pycache__`（OCR #1 修复实测） | `test_pipeline_import_writes_no_bytecode_cache` |

### 4.3 真实工程验收矩阵（交付 puzzle 工程副本 + 新包）

| 项 | 结果 | 证据（`prep/scratch/D11-验收/`） |
| --- | --- | --- |
| `normalize`（v1.2.0） | 第一遍/第二遍均**字节 no-op** | `01/03/03b/04-*` |
| `validate` | exit 0 | `05-validate-输出.txt` |
| `build --clean`（含内置终检） | exit 0，`BUILD SUCCESSFUL in 1m57s` | `06-build-输出.txt` |
| 独立 badging | compile 36 / target 36 / min 23；权限恰好 3 条 | `07-重建APK-badging.txt` |
| `package`（含 validate_bundle） | exit 0 | `08-package-输出.txt` |
| `verify-bundle --rebuild`（新包） | exit 0，`BUILD SUCCESSFUL in 2m04s`、独立解压校验通过 | `09-verify-bundle-输出.txt` |
| **真实 Cocos `export` 段** | exit 0；`native/engine/android` 重建后清单**自动**带 `xmlns:tools`+remove 行、gradle 36/36/23、apiLevel 36 无死键 | `13-export-输出.txt`、`14-导出后清单.txt` |
| 导出工程 `build` | exit 0，`BUILD SUCCESSFUL in 1m56s`；APK 23/36 + 3 权限 | `15-导出工程build输出.txt` |

### 4.4 负例矩阵（全部按设计拦截）

| 负例 | 结果 |
| --- | --- |
| 删 remove 行 | validate exit 1：「必须恰好出现 1 次…实际 0 次」 |
| `PROP_TARGET_SDK_VERSION=35` | validate exit 1：「应为 '36'，实际 '35'」 |
| `apiLevel=34` + 死键 `targetSdkVersion` | validate exit 1（两条理由） |
| 工程清单加 `VIBRATE` | validate exit 1：「出现白名单之外的权限」 |
| `PROP_ENABLE_INSTANT_APP=true` | validate exit 1 |
| **历史真实 APK**：retrofit 前 puzzle APK（含 BILLING） | 终检拒绝：「权限集合不符白名单…com.android.vending.BILLING」 |
| **历史真实 APK**：blackjack 交付 APK（target 35 + BILLING） | 终检拒绝：targetSdkVersion 应为 36 + 权限白名单 |
| bundle 被篡改（remove 行去掉） | `verify-bundle` exit 1：「必须带 tools:node="remove"」 |

证据：`10-负例矩阵.txt`、`11-终检负例-历史APK.txt`、`12-负例-bundle被篡改.txt`。

## 五、OCR review（pi 仓库，代码评审代理 claude-sonnet-5.5）

第一轮 3 条（均为有效缺陷，全部修复）：

1. **零写入被破坏**：`exec_module` 会在公共脚本目录写 `__pycache__` → 导入期 `sys.dont_write_bytecode=True`
   并在 `finally` 恢复；实测不再产生缓存，测试锁定。
2. **未校验先执行**：合同常量检查发生在 sha256 校验之前 → 现仅当 `pipeline.sha256` 通过才导入，
   否则 `pipeline.version`/`pipeline.contract` 记 `skipped` 失败（绝不执行未校验脚本）。
3. **`None` 误判一致**：基线缺 `compile_sdk` 且脚本常量缺失时 `str(None)==str(None)` 会通过 →
   现 expected/actual 任一为 `None` 一律记 issue。

复验：**0 findings**。OCR 工具只覆盖当前工作区（pi 仓库）；a-to-b 的脚本改动按下节单独审查。

### 5.2 第二轮：a-to-b 公共脚本（会话临时迁移到该仓库，审查提交 `91b471c`）

该文件此前未入库（整份作为新代码送审），报 3 条**全部有效**，已全部修复（提交 `e2f5a37`）：

1. **跨行清单残片（高）**：行级删除只判断"含 BILLING 且该行只有一个 `<uses-permission`"；当元素写成
   `<uses-permission android:name="com.android.vending.BILLING"` + 次行 `android:maxSdkVersion="30"/>` 时，
   首行被整行删掉、留下 `android:maxSdkVersion="30"/>` 文本残片（终检抓不到，构建/合并清单期才暴露）。
   修复：行级删除只对"整行自闭合"生效，跨行元素交给元素级正则整体移除；新增单测断言
   "无 `maxSdkVersion` 残留 + 清单内无游离文本"。
2. **dex 斜杠形态漏检（高）**：DEX 类型描述符用斜杠形态（`Lcom/android/billingclient/…`），原标记为点分
   `com.android.billingclient`，真实计费代码会漏检。修复：`BILLING_CLASS_MARKERS` 同时包含斜杠/点分两种形态，
   抽出 `apk_has_billing_code()` 复用；新增双形态单测。
3. **build-tools 排序（低）**：`sorted()` 字典序会把 `9.0.0` 排到 `37.0.0` 之后、取错 aapt2。修复：按版本号
   数值取最大；单测加 `9.0.0` 场景。

**先红后绿**：修复前实测复现两条高风险（残留残片、斜杠形态未命中）；修复后 16/16 单测 OK；真实工程回归：
`normalize` 仍字节 no-op、`find_aapt2` 选中 `37.0.0`、合规 APK 终检通过、含 BILLING 的旧 APK 仍被拒
（证据：`prep/scratch/D11-验收/17-OCR2-先红证据.txt`、`18-OCR2-修复后单测.txt`、`19-OCR2-真实工程回归.txt`）。

## 六、存量偏差登记（不追溯重做）

| 任务 | 现状 | 处置 |
| --- | --- | --- |
| `puzzlefilmtkq0ad9t`（26-10-13） | 2026-10-14 已手工 retrofit：**符合 C1/C2**（本标准的首个达标交付；其工程在新脚本下 validate 通过、normalize 字节 no-op） | 不再触碰 |
| `blackjackujia7yyotzaz`（26-10-12） | `apiLevel=35`/`target=35` + 含 BILLING | **维持原样交付**；如需重做：`normalize` → `build --clean` → `package` → `verify-bundle --rebuild` → 按原结构重打外层 ZIP → 增量更新证据（归档 `output/<日>/_archive/<任务>-pre-retrofit/`） |
| `goldminerk58336yuum38`（已归档，已有下游融合产物 `com.happyfuning.uniting.zip`） | `apiLevel=34`/`target=34` + 含 BILLING | 同上；改包会使其下游融合产物失效，重做前需评估下游 |

## 七、残留 / 风险 / 下一步

1. **首次端到端**：D11 之后的下一次真实生产即为新标准的端到端验证（任务证据将自动携带 v1.2.0 +
   新 SHA 与 badging 摘要）；建议仍用控制台启动。
2. **依赖**：终检依赖 SDK `build-tools/*/aapt2`（real preflight 已加存在性检查；本机命中 37.0.0）。
3. **白名单维护**：任何未来新增权限必须人工修订 `decisions/00 §19` + 脚本 `ALLOWED_PERMISSIONS` +
   `config/environment.json`（预检会抓漂移）。
4. a-to-b 为**本地仓库无远端**：本次提交 `91b471c`（v1.2.0）+ `e2f5a37`（OCR 第 2 轮修复），未推送（也无处推送）；如需远端托管另行处理。
5. 历史报告（D5 等）保持原文不改写；旧任务的 evidence 均未触碰。

## 八、证据路径

- 原始输出（19 份 + 总结）：`prep/scratch/D11-验收/`（内容已在本报告 §四/§五内嵌关键片段；
  OCR 第 2 轮另见 `17-OCR2-先红证据.txt`、`18-OCR2-修复后单测.txt`、`19-OCR2-真实工程回归.txt`）
- 单测：`a-to-b/bundle/py/test_cocos_android_pipeline.py`；`tests/test_preflight.py`
- 冻结口径：`decisions/00-生产约束清单.md` §19
- 公共脚本：`a-to-b/bundle/py/cocos_android_pipeline.py`（提交 `91b471c` + `e2f5a37`）
