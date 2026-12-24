# D32 · 阶段 1：vendor 运行时实施方案

> **历史归档（2026-11-17）**：本文是已实施的 D32 阶段 1 方案，不再作为现行规范。
> 现行说明见 [`D32-仓库内agent运行时.md`](D32-仓库内agent运行时.md)，状态见 [`current.md`](../current.md)。

> 文档版本：v1.1（已实施）｜日期：2026-11-04｜状态：**阶段 1 已实施并通过验收**
> 依据：[`docs/D32-仓库内agent运行时.md`](D32-仓库内agent运行时.md) **§5（阶段 1：vendor 运行时）**
> 前置：阶段 0 RPC 门禁已通过 —— [`reports/D32-仓库内agent运行时.md`](../reports/D32-仓库内agent运行时.md)
> 边界：**只落地 vendor 数据、同步脚本、清单与许可证**；不接入生产、不改配置、不改 Python 代码。

---

## 1. 阶段边界

### 1.1 本阶段交付（严格对应 D32 §5）

| 交付物 | D32 依据 | 说明 |
|---|---|---|
| `tools/sync_agent_runtime.py` | §5.1 | 两个子命令：`runtime`、`extension --with-deps` |
| `agent/runtime/` | §5.1 | pi 0.86.1 全量去 `node_modules` + chord + typebox + jiti + photon-node |
| `agent/extensions/web-search/` | §5.1 | web-search 0.8.1 + 依赖闭包（保留嵌套版本） |
| `agent/MANIFEST.sha256` | §5.1 / §5.2 | 覆盖 `runtime/` 与 `extensions/` 全部文件 |
| `agent/LICENSE` | §5.5 | pi 上游 MIT 全文（含版权行） |
| `agent/THIRD-PARTY-NOTICES.md` | §5.5 | 由脚本生成，列出 web-search 闭包名称/版本/许可证 |
| `agent/README.md`、`agent/VENDOR.md` | §3 / §5.5 / §10 | 运行时说明、版本、SHA、许可证、升级流程 |
| `.gitignore` 例外 | §5.3 | 仅放行白名单 `node_modules` |
| `.gitattributes` | §5.4 | `linguist-vendored -diff` |
| `reports/D32-evidence/phase1/` + 报告回填 | §5 / §10 | 同步证据、清单校验、vendored RPC 门禁 |

### 1.2 明确不做

| 不做 | 原因 |
|---|---|
| 不创建 `bin/pi`（或 `agent/bin/pi`） | §5.1–§5.5 未列入口脚本；属阶段 2“代码接入”。§3 与 §6.1/§6.4/§14 的路径存在冲突，见 §1.3 |
| 不移动 `pi-extensions/image-gen`、`pi-extensions/context-guard` | §9.3 明确在阶段 5 切换时 `git mv`；阶段 1 只 vendor web-search |
| 不改 `pi_factory/`、`config/environment.json`、`templates/`、`pipeline/` | 阶段 2/4 范围 |
| 不新增 `tests/` 用例 | 阶段 3 范围；本阶段用人工验收与证据代替 |
| 不切换生产、不跑试点、不改冻结约束 | 阶段 5 范围 |
| 不压缩依赖、不 fork/改写上游代码 | §1 非目标 |

### 1.3 文档内歧义与本文裁决

实施前必须按以下裁决执行；若不同意，先改本文件再实施。

| 歧义 | D32 中的冲突 | 本文裁决 |
|---|---|---|
| `bin/pi` 位置 | §3 目录图与 wrapper 代码在仓库根 `bin/pi`；§6.1 `DEFAULT_RUNTIME_REL`、§6.4 配置、§14 下一步写 `agent/bin/pi` | **阶段 1 不落地入口脚本**；阶段 2 按 §3 放到仓库根 `bin/pi`（wrapper 代码按仓库根写），并修正 §6.1/§6.4/§14 的 `agent/bin/pi` 为 `bin/pi`。阶段 1 门禁直接调用 `node agent/runtime/dist/bundle/cli.js` |
| image-gen / context-guard 是否进入 `agent/extensions/` | §3 目标树包含；§5.1 只列 web-search；§9.3 切换时才 `git mv` | 阶段 1 只 vendor web-search；两个扩展保留在 `pi-extensions/`，阶段 5 再移动 |
| `MANIFEST.sha256` 路径是否带前缀 | §5.2 示例为 `dist/bundle/cli.js`（无前缀），但单文件要覆盖两棵树 | 统一使用 **`agent/` 相对路径**：`runtime/...`、`extensions/web-search/...` |
| `optionalDependencies` 是否进入闭包 | §5.1 只说按 `dependencies` 递归、排除 `peerDependencies` | **必须包含已安装的 `optionalDependencies`**：实测 deps-only 树在 `import('defuddle/node')` 时报 `Cannot find module 'turndown'`；见 §2.3 |
| 旧 `!pi-extensions/pi-image-gen/node_modules/` 例外 | §5.3 说“随 `git mv` 一起删除” | 阶段 1 保留旧例外；新增 runtime/web-search 例外；阶段 5 再替换 |

---

## 2. 实测输入（2026-11-04，只读核对）

### 2.1 pi 运行时

| 项 | 值 |
|---|---|
| 包名 / 版本 | `@earendil-works/pi-coding-agent` **0.86.1** |
| 源路径 | `/opt/homebrew/lib/node_modules/@earendil-works/pi-coding-agent` |
| 完整安装体积 | 149 MB（`node_modules` 125 MB） |
| vendor 最小集（阶段 0 + 复审） | **2,607 文件 / 36,044 KB**（`du -sk`；含 photon-node） |
| 外置白名单 | `@earendil-works/chord@0.86.1`、`typebox@1.3.27`、`jiti@2.7.0`、`@silvia-odwyer/photon-node@0.3.4` |
| 源锁 | `~/.pi/agent/npm/package-lock.json` 快照到 `agent/VENDOR.lock.json`，逐包校验版本 |
| 许可证 | pi 为 MIT（npm 包内**无 LICENSE 文件**，需取上游全文）；photon-node 为 Apache-2.0（随包保留 `LICENSE`） |
| 上游仓库 | `https://github.com/earendil-works/pi`（`packages/coding-agent`） |
| `package.json` SHA-256 | `8e8e5cf99a033e9aae1db15e8455f819e1921b7c8351b1044acdab9525c14fd7` |

> `chord` 的 `package.json` 声明 `esbuild`，但 pi 只引用 `@earendil-works/chord/context`，阶段 0 门禁在无 `esbuild` 时通过；
> 本阶段不扩白名单，列入 §11 风险观察。

### 2.2 web-search 根包

| 项 | 值 |
|---|---|
| 包名 / 版本 | `@tian.zuo/pi-web-search` **0.8.1** |
| 源路径 | `~/.pi/agent/npm/node_modules/@tian.zuo/pi-web-search` |
| `dependencies` | `defuddle ^0.19.2`、`effect 4.0.0-rc.115`、`linkedom ^0.18.13`、`unpdf ^1.8.1` |
| `peerDependencies`（宿主提供，不 vendor） | `@earendil-works/pi-ai`、`@earendil-works/pi-coding-agent`、`@earendil-works/pi-tui`、`typebox`；传递 peer 另有 `linkedom -> canvas`、`unpdf -> @napi-rs/canvas`（均不 vendor） |
| 许可证 | MIT；包内自带 `LICENSE`（SHA-256 `db4e2d348c70e866957bb3cebc050957bef3ef0f1a3eaa115f563eb5cddf873b`） |
| `package.json` SHA-256 | `47f5b0665cd62bac10d0ae95820dbd82c72e5c461fb897cf0353d67a4b1ef3f2` |
| 上游仓库 | `https://github.com/TianZuo555/pi-extensions`（`packages/pi-web-search`） |

### 2.3 闭包实测（关键决策）

| 口径 | 物理包 | 唯一包名 | 文件 | 逻辑字节 | 磁盘（文件块） | `import('defuddle/node')` |
|---|---|---|---|---|---|---|
| 仅 `dependencies` | 27 | 21 | 3,970 | 58,640,551 B（55.92 MiB） | 67,240 KB | **失败**：`Cannot find module 'turndown'` |
| `dependencies` + 已安装 `optionalDependencies`（源闭包） | **30** | **24** | **5,122** | **68,737,868 B（65.55 MiB）** | **78,676 KB** | 通过 |
| 同上，vendor 后（排除 `.gitmodules`） | **30** | **24** | **5,121** | **68,737,628 B（65.55 MiB）** | **78,672 KB** | 通过 |

> 源闭包含 `@mixmark-io/domino/.gitmodules`（240 B，VCS 元数据）；当前 macOS 沙箱禁止在仓库内创建
> 该文件名，同步脚本按 `COPY_IGNORE` 排除，故 vendored 文件数为 5,121、清单 7,728 行（含 photon-node 7 个文件）。

结论：**采用“deps + installed optional”口径**。`defuddle` 把 `turndown` 标为 optional，但其 `defuddle/node` →
`dist/markdown.js` 在模块加载时无条件 `require("turndown")`；只按 `dependencies` vendor 会得到一个
RPC 能加载、实际抓取必失败的残缺树。

新增的 3 个物理包：`temml@0.13.5`（MIT）、`turndown@7.2.4`（MIT）、`@mixmark-io/domino@2.2.0`（BSD-2-Clause）。

嵌套多版本必须保留（不能拍平）：

| 包 | 顶层版本 | 嵌套版本 |
|---|---|---|
| `dom-serializer` | 3.1.1 | `htmlparser2/node_modules/dom-serializer` 2.0.0 |
| `domelementtype` | 3.0.0 | `htmlparser2/node_modules/domelementtype` 2.3.0 |
| `domhandler` | 6.0.1 | `htmlparser2/node_modules/domhandler` 5.0.3 |
| `domutils` | 4.0.2 | `htmlparser2/node_modules/domutils` 3.2.2 |
| `entities` | 8.1.0 | `htmlparser2/node_modules/entities` 7.0.1；`htmlparser2/node_modules/dom-serializer/node_modules/entities` 4.5.0 |

许可证分布：MIT、ISC、BSD-2-Clause；30 个物理包均带许可证文件。最大单包 `effect` 46.5 MiB。

### 2.4 环境

- Node `v22.22.0`（满足 pi `engines >=22.19.0`）。
- 源树无符号链接（阶段 1 设计按“遇到符号链接即失败”处理）。
- 阶段 0 门禁已证明：最小运行时 + 三个扩展可加载；`jiti` 必需。

---

## 3. 目标目录与文件合同

阶段 1 结束时的目标树（**不含 `bin/pi`**）：

```
agent/
├── README.md
├── VENDOR.md
├── LICENSE                         # pi 上游 MIT 全文
├── THIRD-PARTY-NOTICES.md          # 由 extension 子命令生成
├── MANIFEST.sha256                 # agent/ 相对路径，排序，LF
├── VENDOR.lock.json                # 源 npm package-lock.json 快照
├── runtime/
│   ├── package.json
│   ├── dist/bundle/cli.js
│   ├── ...
│   └── node_modules/
│       ├── @earendil-works/chord/
│       ├── typebox/
│       ├── jiti/
│       └── @silvia-odwyer/photon-node/
└── extensions/
    └── web-search/
        ├── index.ts
        ├── lib/
        ├── src/
        ├── package.json
        ├── LICENSE
        └── node_modules/
            ├── effect/
            ├── defuddle/
            ├── linkedom/
            ├── unpdf/
            ├── temml/
            ├── turndown/
            ├── @mixmark-io/domino/
            ├── htmlparser2/
            │   └── node_modules/
            │       ├── dom-serializer/
            │       │   └── node_modules/entities/
            │       ├── domelementtype/
            │       ├── domhandler/
            │       ├── domutils/
            │       └── entities/
            └── ...（其余顶层依赖）
```

`agent/extensions/web-search/node_modules/` 下共有 **29 个依赖目录**（+ 根包 = 30 个物理包）；
其中 5 个是带嵌套版本的目录，必须按源树相对位置保留。

---

## 4. 同步脚本设计

### 4.1 CLI

```bash
# 运行时
python3 tools/sync_agent_runtime.py runtime \
  --source /opt/homebrew/lib/node_modules/@earendil-works/pi-coding-agent \
  --dest agent/runtime

# 扩展（含依赖闭包）
python3 tools/sync_agent_runtime.py extension \
  --source ~/.pi/agent/npm/node_modules/@tian.zuo/pi-web-search \
  --dest agent/extensions/web-search \
  --with-deps
```

参数：

| 参数 | 必填 | 默认 | 说明 |
|---|---|---|---|
| 子命令 `runtime` / `extension` | 是 | — | 二选一 |
| `--source PATH` | 是 | — | 源包目录（含 `package.json`） |
| `--dest PATH` | 是 | — | 目标目录；`runtime` 必须是 `<repo>/agent/runtime`，`extension` 固定为 `<repo>/agent/extensions/web-search` |
| `--with-deps` | `extension` 必填 | — | 递归 vendor 依赖闭包 |
| `--manifest PATH` | 否 | `<repo>/agent/MANIFEST.sha256` | 清单输出 |
| `--dry-run` | 否 | false | 只解析、打印计划，不写磁盘 |
| `--expect-version` | 否 | runtime=`0.86.1`，extension=`0.8.1` | 版本锁 |

退出码：`0` 成功；`1` 校验/复制/清单失败；`2` 用法错误（argparse）。

### 4.2 通用规则

1. **版本锁**：读源 `package.json`，校验 `name` 与 `version` 精确匹配；不一致立即失败，不碰目标目录。
2. **目标保护**：`dest.resolve()` 必须在 `<repo>/agent/` 下，且必须等于 `agent/runtime` 或位于
   `agent/extensions/` 下；拒绝 `/`、仓库根、源目录本身、符号链接目标。
3. **暂存后替换**：先在 `dest` 同级建 `<dest>.tmp-<pid>`，完整复制成功后把旧 `dest` 改名为
   `<dest>.old-<pid>`，再把 staging 改名为 `dest`，成功后删除备份；失败时恢复旧 `dest` 并清理暂存。
   这满足 D32 §5.1“先删后建、避免旧版本残留”的意图，同时避免半成品。
4. **幂等**：重复执行结果一致；不追加、不合并旧文件。
5. **符号链接**：源树（包括 `node_modules` 的直接子项）出现符号链接即失败；拒绝 `agent` /
   `agent/extensions` 父目录链接；不 dereference，避免清单漂移。
6. **保留权限**：复制使用 `shutil.copy2`，保留可执行位；`cli.js` 的 shebang/权限不变。
7. **打印统计**：源/目标、版本、文件数、逻辑字节、顶层依赖、闭包包数/唯一包名数、缺失项。
8. **不写仓库外**：除 `--manifest` 指定路径外，只写 `agent/`；暂存目录也在 `agent/` 下。

### 4.3 `runtime` 算法

```text
validate(source, "@earendil-works/pi-coding-agent", "0.86.1")
ensure(source/dist/bundle/cli.js is file)
ensure(dest == repo/agent/runtime)
staging = dest.with_name(dest.name + ".tmp-" + pid)
rmtree_if_exists(staging)
copytree(source, staging, ignore="node_modules")
for name in ("@earendil-works/chord", "typebox", "jiti", "@silvia-odwyer/photon-node"):
    src = source/node_modules/name
    require(src/package.json)
    copytree(src, staging/node_modules/name)     # 保留其嵌套 node_modules（当前无）
replace(dest, staging)
write_manifest(repo/agent)
print stats
```

- 只拷白名单四个包，不做递归依赖解析（与 D32 §5.1 一致）。
- `source/node_modules` 整体排除，避免带入 125MB 开发/可选依赖。
- 四个白名单包任一缺失或版本不符 → 失败，不进入替换。

### 4.4 `extension` 算法

#### 4.4.1 闭包解析

按 Node 目录解析规则，从**依赖方目录**逐级向上查找 `node_modules/<name>/package.json`：

```text
resolve_dep(from_dir, name):
    cur = from_dir.resolve()
    loop:
        cand = cur / "node_modules" / name
        if (cand / "package.json").is_file(): return cand
        if cur.parent == cur: return None
        cur = cur.parent
```

遍历规则：

1. 根包入栈；对每个包读取 `dependencies` + `optionalDependencies`（**不读 `peerDependencies`**）。
2. 每个解析结果按 `realpath` 去重；循环依赖天然终止。
3. 缺失的 `dependencies` → 收集为 fatal；缺失的 `optionalDependencies` → 记录 warning 后继续。
4. `peerDependencies` 只记录到报告/声明，不复制（由 pi 宿主提供）。
5. 解析完成后先做冲突检查，再写磁盘。
6. 读取源 npm 根 `package-lock.json` 逐包校验版本；存在时复制为 `agent/VENDOR.lock.json`；
   缺失时 warning，并保留已有 `agent/VENDOR.lock.json` 不动（不删除已提交的锁）。
7. 写清单前用 `git check-ignore --stdin` 校验所有 vendor 文件；任何会被 `.gitignore` 跳过、
   导致新克隆缺失的文件都使 sync 失败（不生成不可提交的 MANIFEST）。

#### 4.4.2 目标路径映射（保留嵌套版本）

```text
# 找到 source 最近的名为 node_modules 的祖先目录；找不到则失败
npm_root = first(p for p in source.parents if p.name == "node_modules")
if npm_root is None: fail("source is not inside a node_modules tree")
source_nm = source / "node_modules"

for pkg in closure (不含根包):
    if pkg is under source_nm:
        rel = pkg.relative_to(source_nm)          # 根包私有 node_modules
    elif pkg is under npm_root:
        rel = pkg.relative_to(npm_root)           # 顶层/嵌套依赖
    else:
        fail("dependency resolves outside node_modules roots: ...")
    target = staging/node_modules/rel
```

- 根包内容复制到 `staging/`（排除根 `node_modules`）。
- 每个闭包包复制到 `staging/node_modules/<rel>`（排除该包自己的 `node_modules`；其嵌套依赖作为独立闭包项另行复制）。
- `source/node_modules` 下的私有依赖映射到 `staging/node_modules/<name>`；`npm_root` 下的包（含
  `htmlparser2/node_modules/...` 等嵌套路径）按相对路径保留。由此自然保留多版本，不允许拍平到顶层。
- 若两个源路径映射到同一目标路径，或某闭包包解析到两个 `node_modules` 根之外 → 失败。

#### 4.4.3 复制与生成

```text
closure = resolve_closure(source)          # deps + optional
staging = dest.with_name(dest.name + ".tmp-" + pid)
copytree(source, staging, ignore="node_modules")
for pkg in closure:
    copytree(pkg, staging/node_modules/dest_rel(pkg), ignore="node_modules")
replace(dest, staging)
write_third_party_notices(repo/agent, closure)
write_manifest(repo/agent)
```

- `--with-deps` 缺省/为 false 时只复制根包（本阶段命令必须带 `--with-deps`）。
- `THIRD-PARTY-NOTICES.md` 在替换成功后生成；生成失败 → 退出 1，重跑安全。

### 4.5 `MANIFEST.sha256`

- 覆盖：`agent/runtime/` + `agent/extensions/` 下全部**普通文件**。
- 不覆盖：`agent/README.md`、`VENDOR.md`、`LICENSE`、`THIRD-PARTY-NOTICES.md`、`MANIFEST.sha256` 自身。
- 路径：相对 `agent/` 的 POSIX 路径，例如：
  ```
  <sha256>  runtime/dist/bundle/cli.js
  <sha256>  extensions/web-search/index.ts
  ```
- 排序：按路径升序；行格式 `<sha256><两个空格><path>`；UTF-8；LF 结尾；无时间戳。
- 写入：唯一临时名 `.<name>.tmp-*`，flush/fsync 后 `os.replace`，异常时清理临时文件。
- 每次 `runtime` / `extension` 成功后都重新扫描整个 `agent/` 两棵树；因此两次命令的先后顺序
  不影响最终清单（中间态可能只覆盖已存在的树）。
- 遇到符号链接、非普通文件、读取失败 → 失败，不写清单。

### 4.6 输出示例

```text
runtime: @earendil-works/pi-coding-agent@0.86.1 -> agent/runtime
  files=2607 bytes=29402595 externals=@earendil-works/chord@0.86.1,typebox@1.3.27,jiti@2.7.0,@silvia-odwyer/photon-node@0.3.4
extension: @tian.zuo/pi-web-search@0.8.1 -> agent/extensions/web-search
  closure=30 packages / 24 unique names, files=5121 bytes=68737628
  optional=linkedom@0.18.13,temml@0.13.5,turndown@7.2.4
  peers=@earendil-works/pi-ai,@earendil-works/pi-coding-agent,@earendil-works/pi-tui,typebox (host-provided)
manifest: agent/MANIFEST.sha256 lines=7728 sha256=<sha256>
```

---

## 5. 许可证与元数据

### 5.1 `agent/LICENSE`

- 内容：pi 上游 MIT 全文，版权行以实际上游为准：
  `Copyright (c) 2025 Mario Zechner`。
- 来源：`https://raw.githubusercontent.com/earendil-works/pi/main/LICENSE`（2026-11-04 已核对）。
- npm 包内无 LICENSE 文件，不能从安装目录复制。
- 写入后记录该文件 SHA-256 到 `VENDOR.md`。

### 5.2 `agent/extensions/web-search/LICENSE`

- 直接随包复制（源包自带 `LICENSE`）。
- 校验 SHA-256 为 `db4e2d348c70e866957bb3cebc050957bef3ef0f1a3eaa115f563eb5cddf873b`；
  不一致时在阶段 1 证据中记录（源包换版时允许变化，但必须显式确认）。

### 5.3 `agent/THIRD-PARTY-NOTICES.md`

由 `extension` 子命令生成，内容稳定、无时间戳：

```markdown
# Third-Party Notices — web-search vendor

Source: @tian.zuo/pi-web-search 0.8.1
Closure: 30 packages / 24 unique names, 5,121 files, 65.55 MiB
Policy: dependencies + installed optionalDependencies; peerDependencies excluded (host-provided).

| Package | Version | License | Vendored path | License file |
|---|---|---|---|---|
| ... | ... | ... | ... | ... |

Host-provided peers:
- @earendil-works/pi-ai, @earendil-works/pi-coding-agent, @earendil-works/pi-tui, typebox
- transitive optional peers: linkedom -> canvas, unpdf -> @napi-rs/canvas
```

- 列出全部 **30 个物理包**（含多版本重复），而不是只列 24 个唯一包名；这样审计粒度与磁盘一致。
- 若某包缺 `license` 字段或许可证文件 → 生成失败（不允许遗漏声明）。
- D32 §2 原“21 个包”是唯一包名口径；本阶段按 30 个物理包落盘，并在实施报告中注明差异。

### 5.4 `agent/README.md` 与 `agent/VENDOR.md`

`README.md`（简短）：

- 本目录是生产 agent 运行时（pi 0.86.1 + web-search 0.8.1；image-gen / context-guard 仍在
  `pi-extensions/`，阶段 5 迁入）。
- 阶段 1 只完成 vendor；入口与控制流仍在阶段 2/5 接入。
- 指向 `VENDOR.md` 与 D32 文档。

`VENDOR.md`（必须包含）：

| 字段 | 内容 |
|---|---|
| 上游 | pi 包名/版本/仓库；web-search 包名/版本/仓库 |
| 裁剪规则 | runtime = 全量去 `node_modules` + chord/typebox/jiti/photon-node；web-search = 根包 + deps + installed optional，排除 peer |
| 许可证 | pi MIT（`agent/LICENSE`）；web-search MIT（随包）；闭包 MIT/ISC/BSD-2-Clause（见 notices） |
| SHA | `agent/MANIFEST.sha256` 的 SHA-256；两个源 `package.json` 的 SHA-256 |
| 升级流程 | 安装/指定新源 → 改版本常量 → 跑 sync → 依赖导入检查 + RPC 门禁 → 更新 SHA → 提交 |
| 回滚 | `git revert` 或重新指向旧 `--source`；会话格式不变 |

---

## 6. Git 集成

### 6.1 `.gitignore`

在现有 `node_modules/` 规则之后追加（保留旧 image-gen 例外，阶段 5 再替换）：

```gitignore
# agent 运行时：node_modules 仅保留白名单依赖
!agent/runtime/node_modules/
!agent/runtime/node_modules/**
!agent/extensions/web-search/node_modules/
!agent/extensions/web-search/node_modules/**
!agent/extensions/image-gen/node_modules/
!agent/extensions/image-gen/node_modules/**
```

注意：`!agent/extensions/image-gen/node_modules/**` 在阶段 1 是惰性规则（目录尚未移动），
但提前写入与 D32 §5.3 一致，阶段 5 只需删除旧 `!pi-extensions/pi-image-gen/...` 两行。

### 6.2 `.gitattributes`

新建文件（仓库当前没有）：

```gitattributes
agent/runtime/**                linguist-vendored -diff
agent/extensions/web-search/**  linguist-vendored -diff
```

- 只影响 GitHub 语言统计与 diff 展示，不改变存储内容。
- **不要**加 `-text`，避免行尾被改写。
- 可在本阶段同时加 `agent/MANIFEST.sha256 -diff`，避免 7,728 行清单进入 diff；该行不是 D32 要求，
  但属于清单可读性优化，实施时二选一并在证据中注明。

---

## 7. 实施步骤（runbook）

### 步骤 0：前置检查

```bash
cd /Users/openclaw/workspace/linkcat-agent
git status --short                 # 确认工作区状态；确认无生产任务在跑
python3 -V                         # 3.x
node -v                            # >= 22.19.0
test -d /opt/homebrew/lib/node_modules/@earendil-works/pi-coding-agent
test -d ~/.pi/agent/npm/node_modules/@tian.zuo/pi-web-search
```

### 步骤 1：实现同步脚本

- 新建 `tools/sync_agent_runtime.py`，按 §4 实现；**不在本阶段写 `tests/`**。
- 先跑 `--dry-run` 校验解析与路径映射：
  ```bash
  python3 tools/sync_agent_runtime.py runtime --source ... --dest agent/runtime --dry-run
  python3 tools/sync_agent_runtime.py extension --source ... --dest agent/extensions/web-search --with-deps --dry-run
  ```

### 步骤 2：同步运行时

```bash
python3 tools/sync_agent_runtime.py runtime \
  --source /opt/homebrew/lib/node_modules/@earendil-works/pi-coding-agent \
  --dest agent/runtime
```

检查：文件数 2,607；`agent/runtime/node_modules/{@earendil-works/chord,typebox,jiti,@silvia-odwyer/photon-node}` 存在；
`node agent/runtime/dist/bundle/cli.js --version` 输出 `0.86.1`；
`(cd agent/runtime && node --input-type=module -e "await import('@silvia-odwyer/photon-node')")` 成功。

### 步骤 3：同步 web-search

```bash
python3 tools/sync_agent_runtime.py extension \
  --source ~/.pi/agent/npm/node_modules/@tian.zuo/pi-web-search \
  --dest agent/extensions/web-search \
  --with-deps
```

检查：30 个物理包 / 24 个唯一包名；5,121 文件；嵌套多版本路径存在；
`agent/THIRD-PARTY-NOTICES.md` 已生成。

### 步骤 4：清单与许可证

```bash
# 清单行数应为 runtime 2607 + web-search 5121 = 7728
wc -l agent/MANIFEST.sha256
# 抽验若干路径
grep -E '  (runtime/dist/bundle/cli.js|extensions/web-search/index.ts)$' agent/MANIFEST.sha256
# MIT 全文
head -3 agent/LICENSE
shasum -a 256 agent/MANIFEST.sha256 agent/LICENSE agent/extensions/web-search/LICENSE
```

### 步骤 5：依赖导入检查（隔离验证）

```bash
cd agent/extensions/web-search
for m in effect linkedom unpdf defuddle/node temml turndown; do
  node --input-type=module -e "await import('$m'); console.log('$m OK')"
done
```

预期全部 `OK`。这一步专门守护 `optionalDependencies`（`turndown`/`temml`/`domino`）。

### 步骤 6：vendored RPC 门禁

因为 `image-gen`/`context-guard` 仍在 `pi-extensions/`，门禁用 vendored web-search + 现有两个扩展：

```bash
# 临时包装器（不写入仓库），让阶段 0 的 run_gate.py 复用
mkdir -p "$TMPDIR/d32/phase1-bin" "$TMPDIR/d32/phase1-agent" "$TMPDIR/d32/phase1-cwd"
cat > "$TMPDIR/d32/phase1-bin/pi" <<'SH'
#!/bin/sh
exec node /Users/openclaw/workspace/linkcat-agent/agent/runtime/dist/bundle/cli.js "$@"
SH
chmod +x "$TMPDIR/d32/phase1-bin/pi"

/opt/homebrew/Caskroom/miniconda/base/bin/python3 -I \
  reports/D32-evidence/phase0/run_gate.py \
  --pi-bin "$TMPDIR/d32/phase1-bin/pi" \
  --agent-dir "$TMPDIR/d32/phase1-agent" \
  --cwd "$TMPDIR/d32/phase1-cwd" \
  --out-dir reports/D32-evidence/phase1/rpc-gate \
  --ext "$PWD/agent/extensions/web-search/index.ts" \
  --ext "$PWD/pi-extensions/pi-image-gen/dist/index.js" \
  --ext "$PWD/pi-extensions/context-guard/index.ts"
```

通过标准与阶段 0 相同：两个响应 `success`；5 个扩展命令齐全；无 `extension_error`；
`stderr_extension_hits` 为空。

### 步骤 7：Git 钩子与状态检查

```bash
git check-ignore -v agent/runtime/node_modules/jiti/package.json || true
git check-ignore -v agent/extensions/web-search/node_modules/turndown/package.json || true
git check-attr -a agent/runtime/dist/bundle/cli.js
git status --short
```

预期：两处 `node_modules` 文件**不被忽略**；`cli.js` 显示 `linguist-vendored: set`、`diff: unset`；
`git status` 只出现 `agent/`、`tools/`、`.gitignore`、`.gitattributes`、报告/证据。

### 步骤 8：证据与报告

- 收集 `reports/D32-evidence/phase1/`（见 §9）。
- 在 `reports/D32-仓库内agent运行时.md` 增加“阶段 1”章节：命令、实际文件数/字节、清单行数、
  RPC 结果、依赖导入结果、与本文预期数的差异。
- 更新 D32 文档 §13 状态为“阶段 1 完成（日期）”，§14 下一步指向阶段 2。
- **不提交**，除非用户明确要求。

---

## 8. 验收标准

| 项 | 标准 | 证据 |
|---|---|---|
| 版本锁 | runtime 0.86.1；web-search 0.8.1；外置包版本断言；`VENDOR.lock.json` 校验 | sync 日志 |
| runtime 文件数 | 2,607（`find agent/runtime -type f`） | `sizes.txt` |
| runtime 体积 | 约 36,044 KB（`du -sk`） | `sizes.txt` |
| web-search 闭包 | 30 物理包 / 24 唯一包名；5,121 文件；约 65.55 MiB | `closure.txt` 或日志 |
| 嵌套版本 | `htmlparser2/node_modules/{dom-serializer,domelementtype,domhandler,domutils,entities}` 存在 | `tree.txt` |
| 清单 | 7,728 行；路径排序；每行 SHA-256 可复算 | `manifest-verify.txt` |
| 清单校验 | 随机抽 20 个文件重算 SHA-256 全部一致 | `manifest-verify.txt` |
| 依赖导入 | `effect`、`linkedom`、`unpdf`、`defuddle/node`、`temml`、`turndown` 全部 OK | `dependency-imports.txt` |
| vendored RPC | 5 个扩展命令齐全；无 `extension_error`；stderr 无扩展错误 | `rpc-gate/rpc-summary.json` |
| 入口版本 | `node agent/runtime/dist/bundle/cli.js --version` = `0.86.1` | `versions.txt` |
| git 忽略 | runtime/web-search 的 `node_modules` 未被忽略；无越界文件 | `git-check-ignore.txt` |
| 生产无改动 | `git diff --stat` 不含 `pi_factory/`、`config/`、`templates/`、`pipeline/` | `git-status.txt` |

> 预期数字以 2026-11-04 源树为准；若源包版本未变但文件数变化，先查源树，再更新本文与证据。

---

## 9. 证据布局

```
reports/D32-evidence/phase1/
├── sync-runtime.txt          # 命令 + stdout/stderr
├── sync-web-search.txt       # 命令 + stdout/stderr
├── sync-web-search-failure.txt # 首次 .gitmodules EPERM 失败证据
├── closure.txt               # 30 包清单（名称/版本/许可证/路径）
├── sizes.txt                 # du -sk / find 文件数
├── tree.txt                  # 关键嵌套路径与 node_modules 结构
├── versions.txt              # node / pi --version / 源 package.json
├── manifest-verify.txt       # wc -l、抽验 SHA-256、清单自身 SHA-256
├── dependency-imports.txt    # 6 个模块 import 结果
├── rpc-gate/                 # run_gate.py 输出（summary/stdout/stderr）
├── git-check-ignore.txt
└── git-status.txt
```

报告回填位置：`reports/D32-仓库内agent运行时.md` 新增“阶段 1：vendor 运行时”章节。

---

## 10. 回滚

阶段 1 **不改变生产行为**（配置未指向 `agent/`），回滚成本低：

| 场景 | 动作 |
|---|---|
| 同步失败/文件不符 | 删除 `agent/`、`tools/sync_agent_runtime.py`；`git checkout -- .gitignore .gitattributes` |
| 阶段 2 接入后发现 vendor 有问题 | 保留 `agent/` 供排查；配置仍指向系统 pi，生产不受影响 |
| 需要彻底撤销 | `git revert <vendor commit>`；`agent/` 与新 ignore/attributes 一并回退 |
| 源包升级失败 | 用旧 `--source` 重跑 sync；`MANIFEST` 回到旧 SHA |

---

## 11. 风险与观察项

| 风险 | 影响 | 对策 |
|---|---|---|
| `defuddle` 的 optional 依赖未声明为 `dependencies` | deps-only 树抓取时 `Cannot find module 'turndown'` | 本方案把已安装 optional 纳入闭包；依赖导入检查守护 |
| `chord` 声明 `esbuild` 但未 vendor | 若某功能动态加载 `chord/bundle` 会失败 | 阶段 0 门禁未触发；列入观察，真需要时再补白名单 |
| 源包版本漂移 | 文件数/清单变化 | 版本锁 + `--expect-version`；升级必须显式改常量并重跑全部门禁 |
| 仓库体积增加 | 工作区约 +116MB（runtime 36MB + web-search 79MB 磁盘块） | 可接受；`.gitattributes -diff`；后续可评估 esbuild 压缩（D32 非目标） |
| 嵌套多版本被拍平 | 运行时解析到错误版本 | 目标路径保留 `node_modules/<rel>`；冲突即失败 |
| 许可证遗漏 | 合规风险 | 30 个包均校验 license 字段与文件；缺失即失败 |
| `agent/bin/pi` 路径冲突 | 阶段 2 配置写错 | 本阶段不落地入口；阶段 2 按 §3 仓库根 `bin/pi` 修正 §6.1/§6.4/§14 |
| 大文件数影响 git 操作 | clone/status 变慢 | `-diff`；必要时后续拆分/压缩 |
| 暂存/备份目录残留 | 误提交 | 使用 `<dest>.tmp-<pid>` / `<dest>.old-<pid>`，`.gitignore` 忽略并在 finally 清理；`git status` 检查 |

---

## 12. 与后续阶段的交接

阶段 1 完成后，阶段 2 才允许开始：

1. 新建 `pi_factory/agent_runtime.py`，实现 `default_pi_bin` / `sha256_file` / `verify_manifest` / `rpc_smoke`。
2. 解析顺序：`--pi-bin` > `PI_FACTORY_PI_BIN` > `config.pi.runtime` > `shutil.which("pi")`。
3. 入口脚本：按 §3 放到仓库根 `bin/pi`，并修正 D32 §6.1/§6.4/§14 的 `agent/bin/pi`。
4. `config/environment.json` 的 `pi.runtime` 暂不生效（阶段 5 才切换）。
5. 阶段 3 再补 `tests/test_agent_runtime.py` 的清单/篡改/缺失/版本/解析顺序用例。

---

## 13. 实施确认结果（2026-11-04）

1. **optionalDependencies 纳入闭包**：已按此实施。web-search 为 24 个唯一包名 / 30 个物理包 /
   5,121 文件 / 65.55 MiB；D32 §2 已同步更新。
2. **`bin/pi` 延后到阶段 2**：已按此实施。阶段 1 不提供入口；阶段 2 按 §3 放到仓库根 `bin/pi`，
   并修正 D32 §6.1/§6.4/§14 的 `agent/bin/pi`。
3. **`.gitmodules` 排除**：源闭包含 `@mixmark-io/domino/.gitmodules`；当前 macOS 沙箱禁止在仓库内创建
   该文件名，脚本按 `COPY_IGNORE` 排除，故实际文件数 5,121、清单 7,728 行（设计源闭包为 5,122/7,729；
   runtime 另含 photon-node 7 个文件）。
4. **验收结果**：依赖导入 6/6 OK；vendored RPC 门禁 `ok=true`；清单全量重算 0 错误。
5. **复审修复（2026-11-04，commit `42ce086`）**：runtime 白名单补入 `@silvia-odwyer/photon-node`，并修复替换/清单/门禁的失败安全与文档同步问题。
