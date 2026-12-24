# D32 · 仓库内 agent 运行时（pi vendor 化）

> 文档版本：v1.5（工程实施方案）｜日期：2026-11-05｜状态：**阶段 0–5 已完成（阶段 2 代码接入、阶段 3 测试、阶段 5 扩展迁移/试点/切换；生产已切换到仓库内 `bin/pi`，常规任务 2 `teenpattie7tdrjnwtnaa` 成功）**
> 适用范围：pi 游戏自动生产工作流（仓库根）
> 最高依据：[`decisions/00-生产约束清单.md`](../decisions/00-生产约束清单.md)
> 相关文档：[`docs/整体设计.md`](整体设计.md)、[`agent/extensions/image-gen/VENDOR.md`](../agent/extensions/image-gen/VENDOR.md)

---

## 1. 背景与结论

当前生产依赖本机全局安装的 `pi`（`/opt/homebrew/bin/pi`，npm 全局包）。换机、升级、CI 复现都需要
重新安装，且版本、依赖、扩展三者的来源分散在 `~/.pi/agent/` 与仓库之外。

D32 把 **pi 运行时 + 三个生产扩展**纳入仓库，使 `git clone` + Node ≥22.19 即可完整生产。

**结论**：

- 不重写 agent 循环，不 fork 上游源码，**只做 vendor + 入口统一**。
- pi 版本仍锁 `0.86.1`，§8 调用参数、事件/证据格式、dispatcher 语义全部不变。
- vendor 运行时 **36,044 KB / 2,607 文件**（最小 RPC 集为 chord + typebox + jiti；另加
  photon-node 支持 read/图片缩放。完整安装 149MB 中的 `node_modules` 大部分是开发/可选依赖；
  不含 `jiti` 时 31MB / 2,584 文件，但 RPC 门禁实测缺 `jiti` 会导致扩展全部加载失败）。
- 分五个阶段落地：门禁 → vendor → 代码接入 → 文档 → 灰度/试点/切换。
- 预计 **3–5 人天**；仓库新增约 **116MB**。

**非目标**（本次不做）：

- 不把 dispatcher↔pi 改为 RPC 会话化（D33 候选）。
- 不迁移 `~/.pi/agent` 中的凭据；`auth.json` 仍在仓库外。
- 不重命名 `pi_bin` 等内部标识符。
- 不用 esbuild 压缩 web-search 依赖（体积优化留待后续）。

---

## 2. 已核实事实

| 事实 | 证据 | 对方案的影响 |
|---|---|---|
| 生产跑的是打包 CLI；扩展里的 `@earendil-works/pi-ai` 等解析到**内置虚拟模块** | `dist/config.js:20`、`dist/core/extensions/loader.js:405` | 不需要带 125MB `node_modules` |
| 打包版外置 `@earendil-works/chord`、`typebox`，并在加载扩展时按需 `require("jiti")`；图片缩放按需 `import("@silvia-odwyer/photon-node")` | 阶段 0 实测：缺 `jiti` 时三个扩展均报 `Cannot find module 'jiti'`（`jiti-static-loader` require stack）；photon 缺失时图片被丢弃 | 最小 RPC 集 = 全量去 `node_modules` + **chord + typebox + jiti**；图片缩放另加 **photon-node** |
| 最小集大小：不含 `jiti` 时 **31MB / 2,584 文件**；含 `jiti` 后 **33,816 KB / 2,600 文件**；vendor 加 photon 后 **36,044 KB / 2,607 文件** | 阶段 0/1 临时目录 `du -sh` / `find` | 可提交进 git |
| `pi-web-search` 0.8.1 闭包 **24 个唯一包名 / 30 个物理包**，deps-only 58.6MB、含 installed optional 后 **65.55MiB**；`effect` 48.8MB | 阶段 1 实测（deps-only 在 `defuddle/node` 处缺 `turndown`） | 需一并 vendor（含 optional），否则仍依赖本机 |
| `.gitignore` 忽略 `node_modules/`，`pi-image-gen` 已有精确例外 | `.gitignore` | 照搬例外写法 |
| pi 与 web-search 均为 **MIT**；photon-node 为 **Apache-2.0** | 各自 `package.json` | 可 vendor；需附许可证与第三方声明 |
| 上游 npm 包**不带 LICENSE 文件** | 安装目录检查 | 需从上游仓库补 MIT 全文 |
| 宿主 Node `v22.22.0`，pi `engines >=22.19.0` | `node -v`、`package.json` | 预检增加 Node 版本检查 |
| 扩展命令：`image-gen`、`web-search`、`websearch-usage/order/auth`；`context-guard` 只注册 `context` 钩子 | 扩展源码 | RPC 冒烟可据此断言加载成功 |

> ✅ 阶段 0 RPC 冒烟已于 **2026-11-04** 执行并通过（最小集补入 `jiti` 后）；证据见
> [`reports/D32-仓库内agent运行时.md`](../reports/D32-仓库内agent运行时.md) 与
> [`reports/D32-evidence/phase0/`](../reports/D32-evidence/phase0/)。
>
> ⚠️ 阶段 1 设计复核（2026-11-04）：只按 `dependencies` 递归会在 `defuddle/node` 处缺
> `turndown`（`Cannot find module 'turndown'`）；实际采用 **deps + installed optional**，
> 物理闭包 **30 个包 / 65.55MiB**（24 个唯一包名）。详见
> [`docs/D32-阶段1-vendor运行时实施方案.md`](D32-阶段1-vendor运行时实施方案.md) §2.3。

---

## 3. 目录结构

```
agent/
├── README.md               # 本系统的生产 agent 运行时（基于 pi 0.86.1）
├── VENDOR.md               # 上游、版本、裁剪规则、许可证、升级流程
├── LICENSE                 # 上游 MIT 全文
├── THIRD-PARTY-NOTICES.md  # web-search 闭包依赖的名称/版本/许可证
├── MANIFEST.sha256         # 逐文件 SHA-256
├── VENDOR.lock.json        # 源 npm package-lock.json 快照（闭包版本/integrity）
├── runtime/                # pi 0.86.1：全量去 node_modules + chord + typebox + jiti + photon-node（36,044 KB / 2,607 文件）
└── extensions/
    ├── web-search/         # 0.8.1 + 依赖闭包（65.55 MiB）
    ├── image-gen/          # ← git mv pi-extensions/pi-image-gen
    └── context-guard/      # ← git mv pi-extensions/context-guard
bin/
├── linkcat                 # 现有：控制台入口
└── pi                      # 新增：唯一的 agent 入口
```

`bin/pi`：

```sh
#!/bin/sh
set -eu
unset CDPATH  # 防 CDPATH 劫持 `cd`（还会把目录打印进 $(...)，污染路径变量）
repo=$(cd -P "$(dirname "$0")/.." && pwd -P)
exec "${PI_FACTORY_NODE:-node}" "${repo}/agent/runtime/dist/bundle/cli.js" "$@"
```

- 默认用 PATH 中的 `node`，与全局 pi 的 `#!/usr/bin/env node` 一致；预检 `agent_node` 读取同一
  `PI_FACTORY_NODE`。
- `unset CDPATH` 与 `bin/linkcat` 一致，保证相对路径调用不被 CDPATH 劫持。
- `exec` 保持 PID、进程组与信号语义不变。
- 仍是可执行文件，因此冻结约束无需改动：`--pi-bin` 绝对路径、`pi --version` 版本锁、
  run-summary 的 argv 结构均保持。

---

## 4. 阶段 0：RPC 冒烟门禁

在临时目录启动 RPC，只发 `get_state` / `get_commands`，**不调用模型**：

```bash
mkdir -p "$TMPDIR/d32/gate/agent" "$TMPDIR/d32/gate/cwd"
PI_CODING_AGENT_DIR="$TMPDIR/d32/gate/agent" PI_OFFLINE=1 \
  bin/pi --mode rpc --no-session --no-context-files --no-extensions \
  --provider openrouter --model deepseek/deepseek-v4.1-flash \
  -e agent/extensions/web-search/index.ts \
  -e agent/extensions/image-gen/dist/index.js \
  -e agent/extensions/context-guard/index.ts
```

stdin 发送：

```json
{"id":"s","type":"get_state"}
{"id":"c","type":"get_commands"}
```

**通过标准**：

- `get_state` 返回 `success: true`，`model.id == "deepseek/deepseek-v4.1-flash"`；
- `get_commands` 包含 `image-gen`、`web-search`、`websearch-usage`、`websearch-order`、`websearch-auth`；
- 无 `extension_error` 事件；stderr 无扩展加载错误；
- `context-guard` 无命令，以“无错误 + 文件哈希一致”间接确认。

**失败处理**：若 web-search 闭包在最小集下缺依赖，先补进 vendor 集再重跑；不进入阶段 1。

---

## 5. 阶段 1：vendor 运行时

### 5.1 同步脚本 `tools/sync_agent_runtime.py`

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

约定：

1. 校验源包 `version == 0.86.1`，不一致立即失败。
2. **runtime**：拷贝源目录全部文件，排除 `node_modules/`；再拷
   `node_modules/@earendil-works/chord`、`node_modules/typebox`、`node_modules/jiti`、
   `node_modules/@silvia-odwyer/photon-node`（四者缺一或版本不符即失败；`jiti` 负责加载扩展入口，
   `photon-node` 负责 read 工具/图片缩放）。
3. **extension**：拷贝包自身；按 `dependencies` + 已安装的 `optionalDependencies` 递归解析闭包，
   排除 `peerDependencies`（宿主提供），按 Node 解析规则处理嵌套 `node_modules`；
   排除包内 `.gitmodules`（VCS 元数据，运行时不需要）。
4. 生成 `MANIFEST.sha256`：`<sha256>  <相对路径>`，按路径排序，LF 结尾。
5. 打印文件数、总字节、顶层依赖；任何缺失即非零退出。
6. 幂等：目标目录先删后建，避免旧版本残留。

### 5.2 清单格式

```
a1b2…  runtime/dist/bundle/cli.js
c3d4…  runtime/package.json
```

`agent/MANIFEST.sha256` 覆盖 `agent/runtime/` 与 `agent/extensions/` 下全部文件。

### 5.3 `.gitignore` 例外

```gitignore
# agent 运行时：node_modules 仅保留白名单依赖
!agent/runtime/node_modules/
!agent/runtime/node_modules/**
!agent/extensions/web-search/node_modules/
!agent/extensions/web-search/node_modules/**
!agent/extensions/image-gen/node_modules/
!agent/extensions/image-gen/node_modules/**
```

同时删除旧的 `!pi-extensions/pi-image-gen/node_modules/` 例外（随 `git mv` 一起）。

### 5.4 `.gitattributes`

```gitattributes
agent/runtime/**                linguist-vendored -diff
agent/extensions/web-search/**  linguist-vendored -diff
```

`-diff` 只影响 PR 展示，不改变存储内容；**不要**加 `-text`，避免行尾被改写。

### 5.5 许可证

- `agent/LICENSE`：pi 的 MIT 全文，版权行 `Copyright (c) Mario Zechner`。
- `agent/extensions/web-search/LICENSE`：随包保留。
- `agent/THIRD-PARTY-NOTICES.md`：由脚本生成，列出 web-search 闭包 30 个包的名称/版本/许可证。

---

### 模型请求的连接重试

pi 0.86.1 的通用默认策略是最多重试三次，等待 2、4、8 秒。仓库版对模型返回的 `Connection error.` 使用固定间隔。第一次立即发起请求，每次失败后依次等待 2、10、20、20、20 秒，第五次重试后返回最终结果。六次请求各自的耗时另计。

普通对话、会话压缩和分支摘要共用此规则。每笔模型请求只有一个重试计数，成功后下一笔从头计算。关闭自动重试或将重试次数设为零，即停止自动重发。其他错误沿用原分类和等待设置。终端和生产日志中的重试序号、上限和等待时间均取自本次实际安排。[策略实现](../agent/runtime/dist/core/model-retry.js)

## 6. 阶段 2：代码接入

### 6.1 `pi_factory/agent_runtime.py`

```python
"""仓库内 agent 运行时（pi）的定位、清单校验与 RPC 冒烟。"""

RUNTIME_ENTRY_REL = "agent/runtime/dist/bundle/cli.js"
DEFAULT_RUNTIME_REL = "bin/pi"
DEFAULT_MANIFEST_REL = "agent/MANIFEST.sha256"

class AgentRuntimeError(RuntimeError): ...

def repo_root() -> Path: ...

def default_pi_bin(environment: Mapping[str, object], root: Path | None = None) -> str | None:
    """配置 pi.runtime 缺失返回 None；存在但不可执行 → AGENT_RUNTIME_BIN_MISSING（不回退 PATH）。"""

def sha256_file(path: Path) -> str: ...

def verify_manifest(root: Path, manifest: Path) -> tuple[bool, list[str]]:
    """返回 (ok, errors)。missing / mismatch / unexpected 三类错误。"""

def rpc_smoke(entry: Path, extensions: Sequence[Path], *, timeout: float = 90) -> dict:
    """启动 RPC，只发 get_state / get_commands，不调用模型。"""
```

### 6.2 解析顺序

优先级从高到低：

1. `--pi-bin`（显式）；
2. `PI_FACTORY_PI_BIN` 环境变量（控制台/CI）；
3. `config["pi"]["runtime"]`（仓库相对路径）；
4. `shutil.which("pi")`（旧配置回退）。

`dispatcher.resolve_pi_bin()` 签名不变，避免破坏现有测试；在命令入口先做选择：

```python
selection = agent_runtime.select_runtime(explicit=pi_bin, environment=environment)
resolved_pi = resolve_pi_bin(selection.bin)  # selection.bin 为 None 时仍走 PATH
```

配置写了 `pi.runtime` 但文件不可执行 → `AGENT_RUNTIME_BIN_MISSING`，不回退 PATH。
`preflight._find_pi()` 同样消费 `select_runtime` 的结果。

### 6.3 `run-summary` 增加运行时指纹

每条 `runs[]` 追加：

```json
"agent_runtime": {
  "source": "repo|env|explicit|path",
  "bin": "/Users/openclaw/workspace/linkcat-agent/bin/pi",
  "version": "0.86.1",
  "manifest_sha256": "…"
}
```

### 6.4 配置

```json
"pi": {
  "version": "0.86.1",
  "runtime": "bin/pi",
  "manifest": "agent/MANIFEST.sha256",
  "manifest_sha256": "<由脚本写入>",
  "node_min_version": "22.19.0",
  "agent_dir": "/Users/openclaw/.pi/agent",
  "auth_file": "/Users/openclaw/.pi/agent/auth.json"
},
"extensions": {
  "web_search": "/Users/openclaw/workspace/linkcat-agent/agent/extensions/web-search/index.ts",
  "image_gen": "/Users/openclaw/workspace/linkcat-agent/agent/extensions/image-gen/dist/index.js",
  "context_guard": "/Users/openclaw/workspace/linkcat-agent/agent/extensions/context-guard/index.ts"
}
```

`pi.npm_dir` 当前无代码引用，可删除；`pi.agent_dir` / `auth_file` 第一阶段保持原值
（凭据仍在仓库外）。

### 6.5 预检新增

| 检查名 | 内容 | 失败语义 |
|---|---|---|
| `agent_runtime.manifest` | `verify_manifest(agent/, manifest)` 全量校验（清单路径相对 `agent/`；忽略 `.DS_Store`/`.claude`/暂存目录；拒绝树根软链） | 仓库运行时阻塞；系统 pi 为 `skipped` |
| `agent_node` | `PI_FACTORY_NODE`（绝对路径或裸命令名）或 PATH `node -v` ≥ `22.19.0` | 仓库运行时阻塞；系统 pi 非阻塞 |
| `agent_runtime.bin` | 本次选中的仓库 bin（默认 `bin/pi`）存在且可执行，且 `agent/runtime/dist/bundle/cli.js` 存在 | 仓库运行时阻塞；系统 pi 非阻塞 |

原有 `pi_bin` / `pi_version` 名称与顺序不变，避免历史证据对不上。三项是否阻塞按
本次实际选中的 `source=repo`（且无 explicit/env 覆盖）或
`realpath(选中 bin) == realpath(<repo>/bin/pi)` 判定；非阻塞失败只进
`warnings`，不改变 `ok`。

> 阶段 2 的精确契约（配置存在但不可执行时失败而非回退 PATH、`source` 四值、`manifest_sha256`
> 语义、清单校验范围、阶段 2 不写生产配置）以
> [`docs/D32-阶段2-代码接入实施方案.md`](D32-阶段2-代码接入实施方案.md) §3–§4、§8 为准。

---

## 7. 阶段 3：测试

### 7.1 新增 `tests/test_agent_runtime.py`

| 用例 | 断言 |
|---|---|
| `test_manifest_verifies` | 当前仓库清单全绿 |
| `test_manifest_detects_tamper` | 临时副本改一个字节 → `mismatch` |
| `test_manifest_detects_missing` | 删一个文件 → `missing` |
| `test_manifest_ignores_finder_artifacts` | `.DS_Store`/`.tmp-`/`.old-` 不产生 `unexpected` |
| `test_manifest_rejects_tree_symlink` | `agent/`、`runtime/`、`extensions/` 树根软链 → `symlink` |
| `test_verify_requires_runtime_entry` | 删 `cli.js` → `ok=false` / exit 1 |
| `test_fingerprint_rejects_bad_bin` | 不存在/不可执行 bin → `ok:false`、exit 1 |
| `test_smoke_requires_ext` | 无 `-e` → argparse 用法错误 |
| `test_bin_version` | `bin/pi --version == 0.86.1`（无 node 时 skip） |
| `test_rpc_smoke_loads_extensions` | `get_commands` 含 5 个预期命令；无 `extension_error`（无 node 时 skip） |
| `test_resolve_precedence` | explicit > env > config > PATH |
| `test_default_pi_bin_missing_returns_none` | 配置路径不存在时 `BIN_MISSING`（不回退 PATH） |

### 7.2 更新既有测试

- `test_dispatcher.py`：新增 `default_pi_bin` 与解析顺序；保留 PATH 回退用例。
- `test_preflight.py`：新增两个检查项的存在与失败分支。
- `test_image_gen_vendor.py`：路径改为 `agent/extensions/image-gen`。

### 7.3 执行

```bash
python3 -m unittest discover -s tests -q
```

全绿是进入阶段 4 的前提。

---

## 8. 阶段 4：文档与冻结约束

1. `decisions/00-生产约束清单.md`
   - §8 增加：“默认运行时为仓库内 `bin/pi`；全局 pi 仅作回退。”
   - §9 扩展路径改到 `agent/extensions/`。
   - §13b 增加 `agent_runtime` 指纹字段。
2. `docs/整体设计.md` 组件表新增：
   **agent 运行时** | 仓库内 pi 0.86.1 + 三扩展 | `agent/`、`bin/pi` | ✅
3. `AGENTS.md`：目录约定增加 `agent/`、`bin/pi`；环境要求增加 Node ≥22.19.0。
4. `README.md`：快速开始改为“装 Node → clone → 跑预检”，不再要求 `npm i -g pi`。
5. `current.md`：新增 D32 条目。
6. `reports/D32-仓库内agent运行时.md`：实施与验证报告（阶段 0 证据、试点结果、切换记录）。

---

## 9. 阶段 5：灰度 → 试点 → 切换

### 9.1 灰度合并（配置不动）

- 合并 vendor 与解析逻辑，但 `config/environment.json` 的 `pi.runtime` 暂不生效，实际仍走系统 pi。
- 跑一次预检 + 全量测试，确认生产行为无变化。

### 9.2 试点（独立配置，共用 `state/`）

```bash
cp config/environment.json prep/scratch/d32-pilot-environment.json
# 编辑该文件：pi.runtime=bin/pi，extensions 指向 agent/
python3 -m pi_factory.dispatcher run \
  --config prep/scratch/d32-pilot-environment.json \
  --engine cocos --game teen-patti --allow-repeat-today
```

**必须共用 `state/`**：包名去重库与 `factory.lock` 都在那里；不要复制一份并行跑
（AVD 也只有一个）。worktree 中没有 `state/`，试点需显式
`--state-dir /Users/openclaw/workspace/pi/state`。

**通过标准**：

| 项 | 标准 |
|---|---|
| 任务结果 | `production-result.json` `status=success`，产出 ZIP |
| 复验 | `verify-bundle` 通过（pipeline 原有步骤） |
| 事件 | 出现 `agent_start` / `agent_settled` / `tool_execution_*`，无 `extension_error` |
| 成本 | `cost-summary.json` 结构与历史任务一致，无 `unpriced` 异常增长 |
| 摘要 | `run-summary.json` 的 `agent_runtime.source == "repo"` |
| 预检 | `agent_runtime.manifest`、`agent_node` 均 ok |

### 9.3 切换

1. 等锁释放（`state/factory.lock` 不存在）。
2. 修改 `config/environment.json`：`pi.runtime`、扩展路径、`manifest_sha256`。
3. `git mv` 两个扩展目录，更新 `.gitignore`。
4. 跑一次常规任务，确认 `source == "repo"`。
5. 系统 pi 保留观察两周。

### 9.4 回滚

| 场景 | 动作 |
|---|---|
| 试点失败 | 不合并配置，继续用系统 pi；vendor 文件可保留 |
| 切换后失败 | 改回 `pi.runtime` 或 `--pi-bin /opt/homebrew/bin/pi`，无需数据迁移 |
| 代码问题 | `git revert <merge>`；会话格式未变，旧任务可继续 resume |

---

## 10. 验收清单（Definition of Done）

- [x] 阶段 0 RPC 冒烟通过（2026-11-04；最小集补入 `jiti`），证据见 `reports/D32-仓库内agent运行时.md`
- [x] `git clone` 后仅装 Node 即可跑 `bin/pi --version`（2026-11-05 新克隆冒烟）
- [x] `python3 -m unittest discover -s tests -q` 全绿（891 tests OK；main checkout 38 skipped）
- [x] 预检新增三项全绿（Cocos 59 / Unity 69）
- [x] 试点任务成功、ZIP、复验、证据结构一致（`teenpattiflegx2fmb5cy`）
- [x] `run-summary.json` 出现 `agent_runtime.source == "repo"`
- [x] `decisions/00`、`docs/整体设计.md`、`AGENTS.md`、`README.md`、`current.md` 已更新
- [x] `agent/VENDOR.md` 含版本、SHA、许可证、升级步骤（2026-11-04）
- [x] 系统 pi 回退路径实测可用（fingerprint + preflight + 配置回退）

---

## 11. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| 最小运行时漏掉依赖（阶段 0 实测 `jiti` 必需；图片缩放还需 `photon-node`；`@aws-sdk`、`bufferutil` 等仍为可选） | 漏 `jiti` 会阻断全部扩展加载；漏 photon 会丢弃图片；可选依赖只在特定 provider 触发 | runtime 白名单固定 chord + typebox + jiti + photon-node；当前只用 OpenRouter；`VENDOR.md` 记录“新增 provider 需补白名单” |
| web-search 闭包 65.55MiB（`effect` 48.8MB；含 installed optional） | 仓库膨胀 | 先接受；后续可用 esbuild 打单文件，需单独验证 |
| 清单与磁盘不一致 | 启动前被拦 | 仓库运行时预检全量校验 + 测试覆盖篡改/缺失；系统 pi 时跳过 |
| Node 版本变化 | 无法启动 | 预检 `agent_node` 读取 `PI_FACTORY_NODE`/PATH，≥22.19.0 |
| 升级 pi 时忘记重新生成清单 | 预检失败 | `sync_agent_runtime.py` 强制更新 + 测试守护 |
| 并发跑试点与常规任务 | AVD 冲突、去重库竞争 | 共用 `state/`，靠 `factory.lock` 串行 |
| 仓库体积约 116MB | clone 变慢 | 可接受；必要时 Git LFS 或内部 npm 源 |

---

## 12. 时间表（1 人）

| 天 | 工作 | 产出 |
|---|---|---|
| D1 上午 | 阶段 0 门禁 + 同步脚本 | RPC 冒烟证据、`agent/runtime` 初版 |
| D1 下午 | 扩展 vendor + 清单 + 许可 | `agent/` 完整目录、`MANIFEST.sha256` |
| D2 | 代码接入 + 测试 | `agent_runtime.py`、dispatcher/preflight 改动、测试全绿 |
| D3 | 文档 + 冻结约束 + 全量回归 | D32 文档、decisions/00 更新 |
| D4 | 试点任务（机器时间约 2h） | 试点证据、对比报告 |
| D5 | 切换 + 观察 + 回滚演练 | 常规任务成功、回滚路径验证 |

**总工作量：3–5 人天**（不含试点任务的机器等待）。

---

## 13. 当前状态（2026-11-05）

- worktree：`/Users/openclaw/workspace/linkcat-agent`
- 分支：`d32-agent-runtime`（已推送到 `gitea`），基于 `gitea/main` 合并后的 `261d5fd`；当前 HEAD `8cb9923`
- 阶段 5 迁移/试点提交：`24acb19`、`cde9d8d`、`261d5fd`；主 checkout 切换提交 `523d6f7`
- `main` 已合并并推送：生产合并 `88937f4`、最终 D32 合并 `9159b7c`；`gitea/main` 为 `9159b7c`（其后为文档清理）
- 阶段 0 RPC 冒烟：**已执行并通过（2026-11-04）**；最小集修正为
  chord + typebox + `jiti`（33,816 KB / 2,600 文件）。证据
  [`reports/D32-仓库内agent运行时.md`](../reports/D32-仓库内agent运行时.md)、
  [`reports/D32-evidence/phase0/`](../reports/D32-evidence/phase0/)。
- 阶段 1：**已完成（2026-11-04）**；`agent/runtime` 2,607 文件、web-search 30 包 / 5,121 文件、
  `MANIFEST` 7,728 行，vendored RPC 门禁通过。证据
  [`reports/D32-仓库内agent运行时.md`](../reports/D32-仓库内agent运行时.md) §11、
  [`reports/D32-evidence/phase1/`](../reports/D32-evidence/phase1/)。
- 阶段 2：**代码接入已完成（2026-11-04）**；`bin/pi`（0.86.1）、`pi_factory/agent_runtime.py`、
  解析顺序、`run-summary.agent_runtime` 指纹、预检三项（Cocos 59 / Unity 69；按实际运行时门控，
  系统 pi 下非阻塞）已落地；审查修复 `1fce349`；**生产配置未切换**（`source=path`）。证据
  [`reports/D32-evidence/phase2/`](../reports/D32-evidence/phase2/)，设计
  [`docs/D32-阶段2-代码接入实施方案.md`](D32-阶段2-代码接入实施方案.md)。
- 阶段 3：**测试已完成（2026-11-04）**；新增 `tests/test_agent_runtime.py` 49 个用例，
  全量 **889 tests OK（60 skipped）**；证据
  [`reports/D32-evidence/phase3/`](../reports/D32-evidence/phase3/)，设计
  [`docs/D32-阶段3-测试实施方案.md`](D32-阶段3-测试实施方案.md)。
- 阶段 5：**已完成（2026-11-04）**；`image-gen` / `context-guard` 迁入 `agent/extensions/`，
  清单 **7,770 行** / SHA `00fd244f…`；真实试点 `teenpattiflegx2fmb5cy`（`source=repo`）；
  生产配置已切换并在主 checkout 合入 `main`（`523d6f7` → `88937f4`/`9159b7c`）；系统 pi 回退演练通过；
  常规任务 1 `puzzleqzdfz49yqfcq` 因任务级工具挂起超时，常规任务 2 `teenpattie7tdrjnwtnaa` 成功。证据
  [`reports/D32-evidence/phase5/`](../reports/D32-evidence/phase5/)，设计
  [`docs/D32-阶段5-灰度试点切换实施方案.md`](D32-阶段5-灰度试点切换实施方案.md)。

## 14. 下一步

> 阶段 4 剩余项与阶段 5 的实施设计见
> [`docs/D32-阶段5-灰度试点切换实施方案.md`](D32-阶段5-灰度试点切换实施方案.md)
> （2026-11-04，已实施）。
>
> 阶段 1 的实施设计见 [`docs/D32-阶段1-vendor运行时实施方案.md`](D32-阶段1-vendor运行时实施方案.md)
> （2026-11-04，已实施）。
>
> 阶段 2 的实施设计见 [`docs/D32-阶段2-代码接入实施方案.md`](D32-阶段2-代码接入实施方案.md)
> （2026-11-04，已实施）；阶段 3 见
> [`docs/D32-阶段3-测试实施方案.md`](D32-阶段3-测试实施方案.md)（2026-11-04，已实施）。

1. 阶段 2：**已完成（2026-11-04）**；`bin/pi`、`pi_factory/agent_runtime.py`、解析顺序与
   `run-summary.agent_runtime` 指纹已落地，证据见 `reports/D32-evidence/phase2/`。
2. 阶段 3：**已完成（2026-11-04）**；`tests/test_agent_runtime.py` 49 用例，全量 889 tests OK；
   证据见 `reports/D32-evidence/phase3/`。
3. 阶段 5：**已完成（2026-11-04）**；扩展迁移、清单重生成、真实试点（`source=repo`）、
   生产配置切换、系统 pi 回退演练与常规任务 2 `teenpattie7tdrjnwtnaa` 均通过。证据见
   `reports/D32-evidence/phase5/`。
