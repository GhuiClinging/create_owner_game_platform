# D32 · 仓库内 agent 运行时 —— 阶段 0–3 报告

> 日期：2026-11-04｜状态：**阶段 0–3 已通过；阶段 2 代码接入已完成，阶段 3 测试已完成；生产配置未切换**
> 方案：[`docs/D32-仓库内agent运行时.md`](../docs/D32-仓库内agent运行时.md)、
> [`docs/D32-阶段2-代码接入实施方案.md`](../docs/D32-阶段2-代码接入实施方案.md)、
> [`docs/D32-阶段3-测试实施方案.md`](../docs/D32-阶段3-测试实施方案.md)
> 证据：[`reports/D32-evidence/phase0/`](D32-evidence/phase0/)、
> [`reports/D32-evidence/phase1/`](D32-evidence/phase1/)、
> [`reports/D32-evidence/phase2/`](D32-evidence/phase2/)、
> [`reports/D32-evidence/phase3/`](D32-evidence/phase3/)
> 复现：`sh reports/D32-evidence/phase0/reproduce.sh`（阶段 0）；
> 阶段 2 命令见 [`reports/D32-evidence/phase2/README.md`](D32-evidence/phase2/README.md)

---

## 1. 结论

1. **门禁通过**：最小 pi 运行时（全量去 `node_modules`）+ 三个生产扩展在 RPC 模式下成功加载；
   `get_state` / `get_commands` 均返回 `success: true`，无 `extension_error`，stderr 无扩展加载错误。
2. **阶段 0 发现方案遗漏**：打包版在加载扩展时会按需 `require("jiti")`。只带
   `@earendil-works/chord` + `typebox` 时，三个扩展**全部**因 `Cannot find module 'jiti'` 加载失败。
   最小集修正为 **chord + typebox + jiti**。
3. 修正后的最小运行时：**33,816 KB / 2,600 个文件**（`du -sk`，含文件系统块开销；方案原估 27MB）。
4. `get_commands` 返回 5 个预期扩展命令，另有 pi 内置 `llama`（`<inline:llama.cpp>`，非本次三个扩展）。
5. 全局安装的 pi 作为基线同样通过，说明失败来自最小集缺依赖，而非环境或扩展本身。

## 2. 环境

| 项 | 值 |
|---|---|
| 主机 | macOS 26.6.1（arm64） |
| Node | v22.22.0（pi 要求 `>=22.19.0`） |
| 全局 pi | `@earendil-works/pi-coding-agent` **0.86.1** |
| 最小运行时 | 0.86.1（全量去 `node_modules` + chord 0.86.1 + typebox 1.3.27 + jiti 2.7.0） |
| 最小运行时体积 | 33,816 KB；2,600 个文件 |
| 工作区 | `/Users/openclaw/workspace/linkcat-agent`（分支 `d32-agent-runtime`） |
| 扩展入口 | web-search `index.ts`；image-gen `dist/index.js`；context-guard `index.ts` |

扩展入口 SHA-256：

```
280a883aff1a8bca35dc168bb4a24816853ebe14bd7fab1a3f11842977f60294  ~/.pi/agent/npm/node_modules/@tian.zuo/pi-web-search/index.ts
ff50a1ce0f24a542b65d18fcdf29a712552aecba4d6b67537a81ee0e0acbf107  pi-extensions/pi-image-gen/dist/index.js
854c8fa90df03b0facf022a2b50fb87950ab4ff48a3ee0908bafad9b01b4d422  pi-extensions/context-guard/index.ts
```

## 3. 方法

按方案 §4 执行，唯一差异是**尚未 vendor**：`bin/pi`、`agent/extensions/` 不存在，因此冒烟使用
临时目录里的最小运行时包装器 + 当前源码位置的三个扩展。阶段 1 完成后必须用 vendored 路径再跑一次
同一门禁（见 §7）。

```bash
# 临时目录构建最小运行时（详见 reproduce.sh）
GATE=$TMPDIR/d32/gate
rsync -a --exclude node_modules "$PI_SRC/" "$GATE/runtime/"
cp -R "$PI_SRC/node_modules/@earendil-works/chord" "$GATE/runtime/node_modules/@earendil-works/"
cp -R "$PI_SRC/node_modules/typebox" "$GATE/runtime/node_modules/"
cp -R "$PI_SRC/node_modules/jiti" "$GATE/runtime/node_modules/"

# RPC 冒烟：stdin 两行 JSON，不调用模型
PI_CODING_AGENT_DIR=$GATE/agent-home PI_OFFLINE=1 \
  "$GATE/bin/pi" --mode rpc --no-session --no-context-files --no-extensions \
  --provider openrouter --model deepseek/deepseek-v4.1-flash \
  -e ~/.pi/agent/npm/node_modules/@tian.zuo/pi-web-search/index.ts \
  -e pi-extensions/pi-image-gen/dist/index.js \
  -e pi-extensions/context-guard/index.ts
```

stdin：

```json
{"id":"s","type":"get_state"}
{"id":"c","type":"get_commands"}
```

判定：两个响应 `success: true`；`model.id == deepseek/deepseek-v4.1-flash`；`get_commands` 含
`image-gen`、`web-search`、`websearch-usage`、`websearch-order`、`websearch-auth`；无
`extension_error`；stderr 无扩展加载错误。

## 4. 结果

| 运行 | 运行时 | 结果 | 关键输出 | 耗时 |
|---|---|---|---|---|
| A | 最小集（仅 chord + typebox） | **失败** | 三个扩展均报 `Cannot find module 'jiti'`，pi 退出 1 | 0.532 s |
| B | 最小集 + jiti | **通过** | `get_state` / `get_commands` 均 success；5 个预期命令齐全；无扩展错误 | 0.533 s |
| C | 全局 pi（基线） | **通过** | 与 B 相同（另有内置 `llama`） | 0.234 s |

运行 B 的 `get_state` 关键字段：

```json
{
  "model": {"id": "deepseek/deepseek-v4.1-flash", "provider": "openrouter",
            "baseUrl": "https://openrouter.ai/api/v1", "contextWindow": 1048576},
  "thinkingLevel": "high",
  "messageCount": 0
}
```

运行 B 的 `get_commands` 命令（按扩展来源）：

| 命令 | 来源 |
|---|---|
| `image-gen` | `pi-extensions/pi-image-gen/dist/index.js` |
| `web-search` / `websearch-usage` / `websearch-order` / `websearch-auth` | `@tian.zuo/pi-web-search` |
| `llama` | pi 内置 `<inline:llama.cpp>`，不属于三个生产扩展 |

## 5. 关键发现：`jiti` 是扩展加载的运行时依赖

- 现象：运行 A 中 `get_state` / `get_commands` 全部失败，stderr 为：
  `Failed to load extension "...": Cannot find module 'jiti'`，Require stack 指向
  `runtime/dist/bundle/chunks/jiti-static-loader-E6ANQD5T.js`。
- 原因：打包版通过 `createRequire(import.meta.url)("jiti")` 懒加载 `jiti`，用于在运行时编译/加载
  扩展入口（TS 与部分 JS）。它不在 bundle 内，也不在方案原先记录的“仅 chord 与 typebox”白名单里。
- 修复：把 `node_modules/jiti`（2.7.0，无依赖）加入最小集后门禁通过。
- 对方案的影响：
  - §2 事实表“打包版只外置 `@earendil-works/chord` 与 `typebox`”需补充 `jiti`（按需 require，扫描静态
    import 不一定可见）。
  - §5.1 同步脚本的 runtime 白名单需固定为 **chord + typebox + jiti**。
  - §11 风险表“最小运行时漏掉可选依赖”已有对应条目；`jiti` 属于**非可选**依赖，漏掉会直接阻断所有扩展。

## 6. context-guard 的间接确认

`context-guard` 按设计不注册任何命令，无法从 `get_commands` 直接观察。本轮采用方案 §4 约定的间接确认：

- 三个扩展的加载错误在运行 A 中同时出现，证明加载器确实尝试了 context-guard；
- 运行 B 无任何扩展加载错误，stderr 扩展命中为空；
- 入口文件 SHA-256 已记录（§2），阶段 1 vendor 后可比对。

局限：这只能证明“模块加载与注册过程无错误”，不能证明 `context` 钩子在真实请求中生效。该行为仍由
阶段 5 的真实试点任务覆盖。

## 7. 对阶段 1 的要求

1. **同步脚本白名单**：`runtime` 必须包含 `@earendil-works/chord`、`typebox`、`jiti` 三个包；
   缺任何一个都视为失败。阶段 1 复审另加 `@silvia-odwyer/photon-node`，用于 read 工具/图片缩放。
2. **vendored 路径复跑门禁**：阶段 1 生成 `agent/runtime` 与 `agent/extensions` 后，用
   `agent/bin/pi` + `agent/extensions/...` 再跑同一 RPC 冒烟，作为阶段 1 的退出条件。
3. **web-search 依赖闭包**：本轮 web-search 仍从 `~/.pi/agent/npm/node_modules` 解析
   `effect` / `linkedom` / `unpdf` / `defuddle` 等依赖；阶段 1 必须把闭包一并 vendor 进
   `agent/extensions/web-search/node_modules`，并在隔离环境（不依赖 `~/.pi`）下复跑。
4. **清单**：`agent/MANIFEST.sha256` 覆盖 runtime 与 extensions；`jiti` 缺失/被改应被预检拦截。

## 8. 未覆盖与风险

- **未调用模型**：按方案只发 `get_state` / `get_commands`，未验证 provider 请求、工具执行与会话落盘。
- **未执行工具**：`image-gen` / `web-search` 只验证了命令注册，未实际调用。
- **web-search 依赖未自包含**：见 §7.3，阶段 1 必须补齐并在隔离环境复验。
- **可选依赖未触发**：bundle 中还存在按需 `require` 的 `@aws-sdk/signature-v4-crt`、
  `bufferutil`、`utf-8-validate` 等；当前 OpenRouter 链路未触发，沿用方案 §11 的风险记录。
- **stderr 证书噪声**：本机每次启动 pi 都会打印 5–6 行
  `ERROR: failed to copy trust settings of system certificate-25291`，属当前沙箱/钥匙串环境噪声，
  不影响退出码与 RPC 结果；不应作为预检失败条件。
- **证据目录为临时目录**：`$TMPDIR/d32/gate` 可被系统清理；已复制关键证据到
  `reports/D32-evidence/phase0/`，`reproduce.sh` 可随时重建。

## 9. 证据清单

| 文件 | 内容 |
|---|---|
| `reports/D32-evidence/phase0/rpc-summary.json` | 运行 B（通过）结构化结果 |
| `reports/D32-evidence/phase0/rpc-stdout.jsonl` | 运行 B 原始 stdout |
| `reports/D32-evidence/phase0/rpc-stderr.log` | 运行 B 原始 stderr |
| `reports/D32-evidence/phase0/without-jiti/` | 运行 A（缺 jiti）结果与 stderr |
| `reports/D32-evidence/phase0/baseline-global/` | 运行 C（全局 pi 基线）结果与原始输出 |
| `reports/D32-evidence/phase0/environment.txt` | 主机/Node/版本/体积/SHA-256 |
| `reports/D32-evidence/phase0/run_gate.py` | RPC 冒烟执行器 |
| `reports/D32-evidence/phase0/reproduce.sh` | 一键重建最小运行时并复跑门禁 |

## 10. 下一步

阶段 1：实现 `tools/sync_agent_runtime.py`，按 §7.1 的白名单生成 `agent/runtime` 与
`agent/extensions`（含 web-search 依赖闭包），随后用 vendored 路径复跑本报告的 RPC 门禁。

---

## 11. 阶段 1：vendor 运行时（2026-11-04）

状态：**已完成**。设计与实施边界见
[`docs/D32-阶段1-vendor运行时实施方案.md`](../docs/D32-阶段1-vendor运行时实施方案.md)。

### 11.1 执行

```bash
python3 tools/sync_agent_runtime.py runtime \
  --source /opt/homebrew/lib/node_modules/@earendil-works/pi-coding-agent \
  --dest agent/runtime

python3 tools/sync_agent_runtime.py extension \
  --source ~/.pi/agent/npm/node_modules/@tian.zuo/pi-web-search \
  --dest agent/extensions/web-search --with-deps
```

### 11.2 结果

| 项 | 结果 |
|---|---|
| `agent/runtime` | 2,607 文件 / 29,402,595 B（28.04 MiB）/ 36,044 KB（`du -sk`） |
| runtime 外置包 | chord 0.86.1、typebox 1.3.27、jiti 2.7.0、photon-node 0.3.4（Apache-2.0） |
| `agent/extensions/web-search` | 30 个物理包 / 24 个唯一包名 / 5,121 文件 / 68,737,628 B（65.55 MiB）/ 78,672 KB（`du -sk`） |
| optional 纳入 | `linkedom`、`temml`、`turndown`；`defuddle/node` 导入通过 |
| 嵌套版本 | `htmlparser2/node_modules/` 下 5 个包 + `dom-serializer/node_modules/entities` 保留 |
| `agent/MANIFEST.sha256` | 7,728 行，SHA-256 `e5cb37dc7f10ba7e21e00c47503f9fe321711b5ef9eb36419a570545a738e305`；全量重算 0 错误 |
| `agent/VENDOR.lock.json` | 源 npm `package-lock.json` 快照（闭包版本/integrity） |
| 许可证 | `agent/LICENSE`（pi MIT）、web-search `LICENSE`、photon-node `LICENSE`（Apache-2.0）、`THIRD-PARTY-NOTICES.md`（30 包） |
| 依赖导入 | `effect` / `linkedom` / `unpdf` / `defuddle/node` / `temml` / `turndown` 6/6 OK |
| vendored RPC 门禁 | `ok=true`；`get_state`/`get_commands` success；5 个扩展命令齐全；无扩展错误 |
| Git | 白名单 `node_modules` 对 git 可见；`.gitattributes` 已生效 |

> 注：`reports/D32-evidence/phase1/` 为 2026-11-04 复审修复前的阶段 1 快照；
> 本表为复审修复后的当前数据。

### 11.3 与设计的差异

- **`.gitmodules` 被排除**：`@mixmark-io/domino/.gitmodules`（240 B）是 VCS 元数据；
  当前 macOS 沙箱禁止在仓库内创建该文件名（`Operation not permitted`），同步脚本按
  `COPY_IGNORE` 排除。因此 web-search 文件数为 **5,121**（设计源闭包为 5,122），
  `MANIFEST` 为 **7,728** 行（设计为 7,729；含 runtime 新增 photon-node 7 个文件）。不影响运行时。
- extension sync 经历两次失败并修复：① `@mixmark-io/domino/.gitmodules` 被沙箱拒绝（`Operation not
  permitted`），证据 `sync-web-search-failure.txt`；② 嵌套包先于父包落盘触发 `FileExistsError`，
  已改为“先浅后深”复制（该次 stdout 未单独落盘，修复后全量通过）。
- 同步脚本增加了 `COPY_IGNORE`、`dirs_exist_ok` 与 depth 排序；其余按设计执行。

### 11.4 证据

`reports/D32-evidence/phase1/`：`sync-runtime.txt`、`sync-web-search.txt`、
`sync-web-search-failure.txt`、`closure.txt`、`sizes.txt`、`versions.txt`、`tree.txt`、
`manifest-verify.txt`、`dependency-imports.txt`、`rpc-gate/`、`git-check-ignore.txt`、
`git-status.txt`。

### 11.5 边界

本阶段未创建 `bin/pi`、未改 `pi_factory/` / `config/` / `templates/` / `pipeline/`、
未迁移 `image-gen` / `context-guard`、未跑测试/试点。阶段 1 vendor 已提交 `6a9b655`；
复审修复已提交 `42ce086`。生产仍走系统 pi。

---

## 12. 阶段 2：代码接入（2026-11-04）

状态：**已完成**（代码与入口），**生产配置未切换**。设计见
[`docs/D32-阶段2-代码接入实施方案.md`](../docs/D32-阶段2-代码接入实施方案.md)。

### 12.1 交付

| 文件 | 内容 |
|---|---|
| `pi_factory/agent_runtime.py` | `select_runtime` / `default_pi_bin` / `manifest_path` / `sha256_file` / `verify_manifest` / `node_version` / `runtime_fingerprint` / `rpc_smoke` + CLI |
| `bin/pi` | 仓库根唯一入口；软链安全；`PI_FACTORY_NODE` 覆盖；`exec node agent/runtime/dist/bundle/cli.js` |
| `pi_factory/dispatcher.py` | 锁内解析 `--pi-bin` > `PI_FACTORY_PI_BIN` > `config.pi.runtime` > PATH；`run-summary.runs[].agent_runtime` |
| `pi_factory/preflight.py` | 新增 `agent_node`、`agent_runtime.bin`、`agent_runtime.manifest` 三项阻塞检查 |
| `pi_factory/console/__main__.py` | `--pi-bin` 帮助文本同步默认语义 |
| `tests/test_dispatcher.py` | 解析优先级、配置缺失/绝对路径拒绝、仓库指纹、run-summary 字段 |
| `tests/test_preflight.py` | 最小 `agent/` + `bin/pi` fixture；新检查全绿/篡改/缺入口/旧 Node 分支 |

### 12.2 结果

| 项 | 结果 | 证据 |
|---|---|---|
| `bin/pi --version` | `0.86.1`，exit 0 | `phase2/bin-pi-version.txt` |
| `bin/pi` 软链调用 | `0.86.1`，exit 0 | `phase2/bin-pi-symlink.txt` |
| `bin/pi` git mode | `100755` | `phase2/git-status.txt` |
| 清单校验 | 7,728 文件、0 错误、SHA `e5cb37dc…` | `phase2/manifest-verify.json` |
| 预检 Cocos | **59 项全绿**（原 56 + 3） | `phase2/preflight-cocos.json` |
| 预检 Unity | **69 项全绿**（原 66 + 3） | `phase2/preflight-unity.json` |
| RPC 冒烟 | `ok=true`；`image-gen` + 4 个 web-search 命令齐全；无 `extension_error` | `phase2/rpc-smoke/rpc-summary.json` |
| run-summary 指纹 | `source=explicit`、`bin=<stub>`、`version=0.86.1`、`manifest_sha256=null` | `phase2/run-summary-agent-runtime.json` |
| 当前解析（未切换） | `source=path`、`bin=/opt/homebrew/bin/pi`、`manifest_sha256=null` | `phase2/fingerprint-path.json` |
| 目标配置解析（未写生产） | 临时配置 `pi.runtime=bin/pi` → `source=repo`、清单 SHA 正确；预检 59 项全绿 | `phase2/fingerprint-repo-config.json`、`phase2/preflight-pilot-config.json` |
| 全量测试 | 阶段 2 基线 **840 tests OK（60 skipped）**，exit 0 | `phase2/unit-tests.txt` |
| vendor 未改动 | `git diff --stat agent/` 为空 | `phase2/git-status.txt` |

> 注：`phase2/preflight-cocos.json` / `phase2/preflight-unity.json` 为 `1fce349` 门控修复前的证据；
> HEAD 在系统 pi 配置下 `agent_runtime.manifest` 为 `skipped` 并进入 `warnings`，复跑不会得到
> `warnings: []`（见 §12.5）。

### 12.3 关键行为

- **解析顺序**：显式 `--pi-bin` > `PI_FACTORY_PI_BIN` > `config.pi.runtime` > PATH。
  配置写了 `pi.runtime` 但文件不可执行 → `AGENT_RUNTIME_BIN_MISSING`，**不回退 PATH**；
  绝对路径/越界 → `AGENT_RUNTIME_CONFIG_INVALID`。
- **阶段 2 不切换**：`config/environment.json` 未新增 `pi.runtime`；真实任务仍走系统 pi，
  指纹为 `source=path`、`manifest_sha256=null`。阶段 5 才写 `"runtime": "bin/pi"`。
  已用临时配置（`prep/scratch` 之外的 `$TMPDIR`）验证目标配置：`source=repo`、`pi_bin` 指向
  `bin/pi`、`pi_version=0.86.1`、预检 59 项全绿（`phase2/preflight-pilot-config.json`）。
- **预检**：新检查插在 `pi_version` 之后；清单校验覆盖 `runtime/` 与 `extensions/` 两棵树，
  现状 `missing=0 / mismatch=0 / unexpected=0`。
- **stderr 噪声**：`bin/pi --version` 在 macOS 沙箱下出现
  `ERROR: failed to copy trust settings of system certificate-25291`；不影响版本输出与 RPC 冒烟，
  `rpc-summary.json` 的 `stderr_extension_hits` 为空。

### 12.4 边界与下一步

- 未改 `config/environment.json`、未迁移 `image-gen` / `context-guard`、未跑真实生产任务/试点。
- 阶段 3：**已完成（2026-11-04）**；见 §13（49 用例，全量 889 tests）。
- 阶段 5：写 `pi.runtime` / `manifest` / `manifest_sha256`，`git mv` 两个扩展并**重生成清单**，
  跑试点确认 `source=repo`。

### 12.5 审查修复（2026-11-04，提交 `1fce349`）

- 清单校验：与 `tools/sync_agent_runtime.py` 共用忽略谓词（`.DS_Store`/`.claude`/`.tmp-`/`.old-`），
  并拒绝 `agent/`、`runtime/`、`extensions/` 树根软链；`verify` 将 `cli.js` 纳入 `ok`。
- preflight：三项检查按实际解析到的运行时门控；系统 pi（`source=path`）下非阻塞、manifest 显示
  `skipped`，不再对未使用的 vendor 树做全量哈希；`agent_runtime.bin` 增加 `cli.js` 校验；
  `agent_node` 读取 `PI_FACTORY_NODE`；`_find_pi` 展开 `~`。
- CLI：`verify --manifest` 相对路径按 `--root` 解析，清单不可读不再退化为内部错误；
  `fingerprint` 校验运行时存在并执行 `--version` 取真实版本；`smoke` 的 `-e` 改为必填。
- 入口与测试：`bin/pi` 补 `unset CDPATH`；`run`/`resume` 共用 `_resolve_runtime_payload`；
  预检 CLI 用例隔离宿主 Node/vendor/`PI_FACTORY_PI_BIN`。
- 验证：阶段 2 基线全量 **840 tests OK（60 skipped）**；真实 preflight 仍为 59 项（沙箱内仅
  `openrouter_api_key` 因未设环境变量为红）；`pi.runtime=bin/pi` 临时配置下三项阻塞且清单全绿。
  上文 §12.2 数据保留为修复前证据。

### 12.6 复审修复（2026-11-04）

- preflight `repo_managed` 改为基于本次实际选中的运行时（`source=repo` 或 realpath 等于仓库
  `bin/pi`）；`~`/相对 `PI_FACTORY_PI_BIN` 不再 fail-open，显式/环境覆盖回滚不再被 config
  `pi.runtime` 误阻塞；`agent_runtime.bin` 校验实际选中 bin。
- `PI_FACTORY_NODE` 相对路径拒绝执行；`node -v` 多行输出取最后一行；所有 `subprocess.run(text=True)`
  加 `errors="replace"`；`rpc_smoke` 失败分支补齐 7 个 schema 字段，命令名仅接受字符串。
- sync：`write_manifest` 校验文件名并用 `git check-ignore` 拒绝会被 git 忽略的文件；首次安装失败
  回滚删除新树；`VENDOR.lock.json` 纳入事务，源缺 lock 时保留已有锁不删除。
- `.gitignore` 在 node_modules 反选后重新排除 `.env`/`auth.json`/`*.key`/`credentials*`/日志/缓存；
  console 展示 warnings 并将非阻塞失败标为 ⚠。

---

## 13. 阶段 3：测试（2026-11-04）

状态：**已完成**。设计见
[`docs/D32-阶段3-测试实施方案.md`](../docs/D32-阶段3-测试实施方案.md)。

### 13.1 交付

| 文件 | 内容 |
|---|---|
| `tests/test_agent_runtime.py` | 49 个用例：运行时定位、清单路径、清单校验（篡改/缺失/越界/软链/重复/截断）、Node 版本、指纹、RPC 冒烟、CLI、真实 vendor 冒烟 |
| 既有测试 | `test_dispatcher.py` / `test_preflight.py` 不改；`test_image_gen_vendor.py` 路径更新推迟到阶段 5 |

### 13.2 结果

| 项 | 结果 | 证据 |
|---|---|---|
| 专项测试 | **49 tests OK**（3.186s） | `phase3/agent-runtime-tests.txt` |
| 全量测试 | **889 tests OK（60 skipped）**，159.274s | `phase3/unit-tests.txt` |
| 阶段 2 基线对比 | 840 → 889（+49，全部来自新专项测试） | 两阶段证据对比 |
| 真实 vendor 冒烟 | `test_manifest_verifies_real_tree`、`test_bin_version`、`test_rpc_smoke_loads_extensions` 全通过 | `phase3/agent-runtime-tests.txt` |
| 真实清单校验 | `ok=true`、7,728 文件、`manifest_sha256=e5cb37dc…`（与阶段 2 一致） | `phase3/manifest-real-tree.json` |
| 生产配置 | 未改动；`source=path` 不变 | 除新增测试/文档外无 `config/` 改动 |
| 退出码 | 专项 `0`、全量 `0` | `phase3/exit-codes.txt` |
| 环境 | Python 3.13.11 / Node v22.22.0 / Darwin arm64 / HEAD `b5e29d4` | `phase3/environment.txt` |

### 13.3 关键行为

- `verify_manifest` 覆盖实现的实际 11 类错误码（`manifest-missing` / `manifest-unreadable` /
  `malformed` / `unsafe` / `duplicate` / `missing` / `unreadable` / `mismatch` / `symlink` /
  `unexpected` / `tree-missing`），并验证 `MAX_MANIFEST_ERRORS` 截断。
- `select_runtime` 优先级（explicit > env > config > PATH）与配置缺失/绝对路径/越界拒绝均有专项覆盖；
  与 `test_dispatcher.py` 既有用例互补，不重复。
- `rpc_smoke` 用 mock 覆盖成功、缺命令、扩展错误、坏行、超时、`OSError`、stderr 扩展命中；
  另保留真实 `bin/pi` 冒烟（有 vendor/Node 时执行）。
- CLI `verify` / `fingerprint` / `smoke` 的退出码与 JSON 结构均有覆盖；`smoke` 缺 `-e` 时 argparse 报错。

### 13.4 与设计的差异

- 设计 §3.1 裁决：`test_image_gen_vendor.py` 路径更新推迟到阶段 5（因 `git mv` 在阶段 5）；
  阶段 3 不改该文件，报告中列为阶段 5 待办。
- 设计 §3.2 裁决：`verify_manifest` 按实现的 11 类错误码覆盖，不以 D32 主文档 §6.1 的三类摘要为限。
- 设计 §3.3 裁决：真实仓库清单用例用 `skipUnless((ROOT/"agent").is_dir())`；本仓库有 `agent/`，
  该用例实际执行并通过。

### 13.5 边界与下一步

- 未改 `config/environment.json`、未迁移 `image-gen` / `context-guard`、未跑真实生产任务/试点。
- 阶段 4：按 D32 §8 更新 `decisions/00-生产约束清单.md`、`docs/整体设计.md`、`AGENTS.md`、
  `README.md`、`current.md`。
- 阶段 5：写 `pi.runtime` / `manifest` / `manifest_sha256`，`git mv` 两个扩展并**重生成清单**，
  跑试点确认 `source=repo`。

---

## 14. 阶段 5：灰度 → 试点 → 切换（2026-11-04）

状态：**迁移/试点/切换已完成；常规任务 1 因任务级工具挂起超时，常规任务 2 成功**。设计见
[`docs/D32-阶段5-灰度试点切换实施方案.md`](../docs/D32-阶段5-灰度试点切换实施方案.md)。

### 14.1 交付

| 文件/动作 | 内容 |
|---|---|
| 扩展迁移 | `image-gen` / `context-guard` 从 `pi-extensions/` 迁入 `agent/extensions/`；`.gitignore` 删除旧例外；`test_image_gen_vendor.py` / `test_agent_runtime.py` 路径更新 |
| 清单重生成 | `tools/sync_agent_runtime.py` 新增 `manifest` 子命令（只扫描两棵树、不重新 vendor）；`MANIFEST` **7,770 行** / SHA `00fd244f…` |
| 测试 | 新增 `tests/test_sync_agent_runtime.py` 2 个 hermetic 用例；全量 **891 tests OK**（worktree 60 skipped；main checkout 38 skipped） |
| 试点 | 真实 Cocos `teenpattiflegx2fmb5cy`，worktree 配置 + 主 `state/`/`output/`，1 attempt 成功 |
| 切换 | 主 checkout 基于功能分支创建 `d32-phase5-switch`，写生产配置并跑预检后一次合入 `main`（`523d6f7`） |
| 回滚演练 | 系统 pi 显式回退（`source=explicit`）与配置回退（`source=path`）均 59 项 ok、manifest skipped |

### 14.2 结果

| 项 | 结果 | 证据 |
|---|---|---|
| 迁移后清单 | `ok=true`、7,770 文件、0 错误、SHA `00fd244f2176fca718ea2b572f507369ac636a87f4d37ccd8733cc927d17df00` | `phase5/manifest-regenerated.json`、`phase5/git-status.txt` |
| 全量测试 | **891 tests OK**（main checkout 38 skipped；worktree 60 skipped） | `phase5/unit-tests.txt`、`phase5/final-unit-tests.txt` |
| 试点预检 | Cocos 59 项全绿；`pi_bin` worktree `bin/pi`、清单新 SHA、三扩展路径 ok | `phase5/pilot/preflight-cocos.json` |
| RPC 冒烟 | `ok=true`、5 命令、`extension_error=0` | `phase5/rpc-smoke/rpc-summary.json` |
| 试点任务 | `teenpattiflegx2fmb5cy`：`status=success`、`source=repo`、manifest 新 SHA、1 attempt（1h52m） | `phase5/pilot/pilot-summary.json`、`run-summary-agent-runtime.json` |
| 试点交付 | 外层 ZIP 38,295,019 B / SHA `97d69089…`；bundle `3979af76…`；APK `df0084bd…` | `phase5/pilot/zip-sha256.txt` |
| 试点复验 | `verify-bundle` 通过；`verify-bundle --rebuild` `BUILD SUCCESSFUL` | `phase5/pilot/verify-bundle.txt` |
| 试点事件/成本 | `agent_start=2`、`agent_settled=1`、`tool_execution_start=381`、`extension_error=0`；$1.32（`image_unpriced=1`） | `phase5/pilot/events-summary.json`、`cost-summary.json` |
| 切换预检 | Cocos 59 / Unity 69 全绿；`pi_bin` 主 `bin/pi`；`agent_runtime.manifest` 新 SHA | `phase5/switch/preflight-cocos.json`、`preflight-unity.json` |
| 切换指纹 | `source=repo`、`bin=/Users/openclaw/workspace/pi/bin/pi`、manifest 新 SHA | `phase5/switch/fingerprint.json` |
| 回滚 | 系统 pi `source=explicit`；配置回退 `source=path`；manifest skipped（warn） | `phase5/rollback/` |
| 常规任务 1 | `puzzleqzdfz49yqfcq`（puzzle / portrait，自动选择）：6h wall 超时；最后事件是 `find ~/Library -name "libcocos.so"` 未返回（agent 排查 native crash 时的宽泛检索）；`source=repo`、`extension_error=0`，**非运行时/扩展错误** | `phase5/switch/regular-failed-*` |
| 常规任务 2 | `teenpattie7tdrjnwtnaa`（teen-patti / landscape，生产配置）：1 attempt 成功（2h26m），`source=repo`；ZIP 22,075,076 B / `9d19fe95…`；`verify-bundle` 两次通过；`extension_error=0`；成本 $1.47 | `phase5/switch/regular2-*` |
| 新克隆 | `git clone --depth 1` 后 `bin/pi --version = 0.86.1`；清单 SHA 新值；仅需 Node | `phase5/fresh-clone-*` |

### 14.3 关键行为与与设计的差异

- 迁移用 `git mv` 保留 42 个文件的 rename 历史；`manifest` 子命令避免重新 vendor，清单从
  7,728 增至 7,770 行。
- 试点通过 waiter 等主 checkout 生产任务释放 `factory.lock` 后自动启动；试点 1 attempt 成功，
  未触发 D7 重试。
- 切换按设计采用“迁移 + 生产配置一次合入 `main`”，避免“新布局 + 旧配置”的断裂窗口；
  `pi-extensions/` 删除后未保留兼容软链。
- 生产配置：`pi.runtime=bin/pi`、`pi.manifest=agent/MANIFEST.sha256`、
  `pi.manifest_sha256=00fd244f…`、`pi.node_min_version=22.19.0`、删除 `npm_dir`；
  三扩展指向主 checkout `agent/extensions/`。
- 历史阶段文档/证据中的 7,728 / `e5cb37dc…` 保留为历史快照，未改写。
- 常规任务 1（`puzzleqzdfz49yqfcq`）失败是**任务级工具挂起**：agent 在排查 puzzle native crash 时
  执行 `find ~/Library -name "libcocos.so"`，6h 未返回；`agent_runtime.source=repo` 已在失败 run
  中确认，`extension_error=0`，不是运行时问题。该任务未 resume，另起常规任务 2（`teen-patti`）。
- 常规任务 2（`teenpattie7tdrjnwtnaa`）成功，`source=repo` 与复验均通过；新克隆冒烟通过。
- `main` 已推送：生产合并 `88937f4`，最终 D32 合并 `9159b7c`；远端 `gitea/main` 到
  `9159b7c`；最终预检 Cocos 59 / Unity 69 全绿，新克隆 `bin/pi --version = 0.86.1`。
- 尚未执行：系统 pi 两周观察。

### 14.4 证据

[`reports/D32-evidence/phase5/`](D32-evidence/phase5/)：
`environment.txt`、`git-status.txt`、`pilot/`、`rpc-smoke/`、`switch/`（含 `regular-failed-*`）、
`rollback/`。
