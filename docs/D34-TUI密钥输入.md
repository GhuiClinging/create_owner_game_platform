# D34：TUI 密钥输入与凭据存储（问题 4）

> 状态：**已实施（2026-11-05）**｜实施报告：
> [`reports/2026-11-05-维护阶段-D34-TUI密钥输入.md`](../reports/2026-11-05-维护阶段-D34-TUI密钥输入.md)
> 关联：D33 §7.3、`pi_factory/console/`、`pi_factory/preflight.py`、`pi_factory/dispatcher.py`、
> `tools/bootstrap_macos.py`、`agent/extensions/image-gen/`、`decisions/00` §9 / §31
> 范围：只解决 `OPENROUTER_API_KEY` 在非登录 shell 缺失导致“预检失败 / 生图失败”的问题。
> 不实现其他凭据、macOS Keychain、在线密钥校验，也不改变 preflight 的“只判存在”语义。

## 0. 结论摘要

| 项 | 设计 |
|---|---|
| 用户入口 | **控制台 TUI**：首次新建任务时在预检门内输入；随时可按 `k` 设置/替换 |
| 保存位置 | `~/.linkcat/credentials.json`（仓库外）；目录 `0700`、文件 `0600` |
| 写入方式 | 同目录临时文件 + `os.replace` 原子替换；**不生成 `.bak`**（避免密钥多份残留） |
| 读取优先级 | 进程环境变量 `OPENROUTER_API_KEY` > 本地凭据文件；TUI 内保存会同时覆盖当前会话的环境变量 |
| 注入链路 | 控制台启动、`dispatcher` / `preflight` CLI、`bootstrap_macos` 调 `apply_to_environ()`；dispatcher 子进程与 pi 继续走现有环境继承 |
| preflight | 检查名与语义不变：仍只判 `OPENROUTER_API_KEY` 是否存在；本地凭据填入环境后自然通过 |
| 不再依赖 | 不再要求“必须从带 `OPENROUTER_API_KEY` 的登录终端启动控制台” |
| 明文风险 | 单用户 Mac + `0600` + 仓库外；Keychain 作为后续加固项，v1 不引入 |
| 不影响 | agent 运行时清单、模板、pipeline、交付合同、run-summary schema |

一句话：**用户在 TUI 里输入一次 OpenRouter key，控制台保存到本机私有文件；之后任何入口（TUI、
dispatcher CLI、preflight、bootstrap）在环境变量缺失时自动读取并注入，非登录 shell 不再导致生产失败。**

## 1. 背景与证据

### 1.1 问题

问题 4 的现象：

- dispatcher 的 `build_child_environment()` 只注入 `JAVA_HOME` / `ANDROID_HOME` / `PATH`
  （`pi_factory/dispatcher.py:583-610`），`OPENROUTER_API_KEY` 依赖调用者 shell 的 `os.environ`。
- 控制台 `supervisor._spawn()` 用 `env = dict(os.environ)` 启动 dispatcher
  （`pi_factory/console/supervisor.py:246`），同样只是透传。
- preflight 的 `openrouter_api_key` 直接读 `os.environ`（`pi_factory/preflight.py:517-524`）。
- image-gen 扩展在生图时读取 `process.env.OPENROUTER_API_KEY`
  （`agent/extensions/image-gen/dist/models.js:317`）。

因此，从 Finder、IDE、cron、非登录 shell、或被其他 GUI 拉起的终端启动控制台时，
`OPENROUTER_API_KEY` 不存在：

1. 预检门 `openrouter_api_key` 失败；它属于凭据类检查，`忽略失败并启动` 被禁用
   （`pi_factory/assets.py:26-40`、`pi_factory/console/dialogs.py:487-496`），任务无法开始。
2. 即使绕过预检直接跑 dispatcher，pi 的第一次 `image_generate` 也会因缺 key 失败；
   失败发生在生产中途，表现为任务 bug。
3. 当前唯一约束是“必须从登录终端启动控制台”（`README.md:48-50`、D26 文档），
   属于环境纪律，不是产品能力。

### 1.2 为什么不是“让 dispatcher 再注入一个环境变量”

仅修改 `build_child_environment()` 只能解决“控制台已经有 key”的情况；控制台自己从非登录
shell 启动时仍然没有 key，预检门仍会失败。必须先把**用户输入与持久化**做出来，注入只是下游
的一步。

### 1.3 与 D33 的关系

D33 §7.3 已明确：

| 凭据 | 当前行为 | 后续 |
|---|---|---|
| `OPENROUTER_API_KEY` | 只判是否设置；验收 `pending` | **D34 TUI 输入，注入 dispatcher 子进程** |
| pi `auth.json` | 只判存在 | 后续 TUI 引导登录或写入 |
| Google API key 文件 | 只判存在 | 后续 TUI 选择文件路径 |
| Unity 许可证 | 只判存在 | 后续 TUI 提示激活步骤 |

本设计只落地第一行；其余三项仍按 D33 的边界留给后续阶段，但凭据模块与 UI 结构按可扩展方式设计。

> **注意区分两份凭据**：本设计的 `OPENROUTER_API_KEY` 是 **image-gen 扩展**生图时读取的环境
> 变量；pi 主模型的 provider 凭据仍在 `~/.pi/agent/auth.json`，由 `bin/pi` 登录维护，
> 不在 D34 v1 范围内。TUI 存 key 不会修改 `auth.json`，也不会让主模型换 provider。

## 2. 目标与非目标

### 2.1 目标

1. 用户在**第一次生产前**能在 TUI 内输入 OpenRouter key，不需要改 shell 配置、不需要登录终端。
2. 输入一次后持久化；下次从任意入口启动都能自动使用。
3. 控制台预检门在 key 缺失时给出可操作的输入框，而不是只显示“缺凭据”。
4. 保存后立刻重跑预检；通过后可以直接启动生产。
5. dispatcher CLI / 独立 preflight / `bootstrap_macos verify` 同样能使用已保存的 key。
6. 任何路径都不把密钥值写入仓库文件、日志、证据、通知、stdout/stderr 或 argv。
7. 保持现有“环境变量优先”的兼容性：已有 `export OPENROUTER_API_KEY=...` 的机器行为不变。

### 2.2 非目标

- pi `auth.json`、Google API key 文件、Unity 许可证的 TUI 输入（后续 D34 阶段）。
- macOS Keychain / 1Password / 系统钥匙串集成。
- 在线校验 key 是否有效、额度多少（preflight 仍只判存在）。
- 把 key 写入 `~/.zshrc`、`~/.zshenv`、launchd plist 或任何 shell 启动文件。
- 加密凭据文件（没有独立主密钥时，加密只是把密钥换个地方放）。
- 修改 `preflight` 的检查名、顺序、`default` 档位语义或 `run-summary` schema。
- 多用户共享机器、远程 SSH 场景下的凭据隔离。

## 3. 安全边界与威胁模型

密钥的价值是 OpenRouter 账户额度；泄露途径主要是仓库、日志、截图、进程列表和多份备份。

### 3.1 必须遵守

- **不读取回显**：TUI 输入框使用密码模式；保存后清空输入框；通知只显示“已保存（不回显）”。
- **不写仓库**：不得写入 `config/environment.local.json`、`docs/`、`reports/`、`state/`、
  `output/`、测试夹具或任何 tracked 文件。`.gitignore` 已忽略 `credentials*`，但本设计不依赖它。
- **不进日志**：控制台 `RichLog`、`state/console/*.log`、dispatcher 的 stdout/stderr、
  `evidence/*`、`pi-stderr.log`、`run-summary.json` 均不得出现值。
- **不进 argv**：不通过命令行参数传递密钥（避免 `ps` 可见）；只通过环境变量继承。
- **不进异常消息**：`CredentialsError` 只带文件路径与原因，不带值；TUI 捕获后也只显示路径/原因。
- **不进通知/表格**：预检结果、密钥对话框、帮助页只显示 `已设置/未设置` 与来源，不显示任何字符片段。

### 3.2 接受的边界

- 同一 macOS 用户下的其他进程可以读取该用户的环境变量与 `0600` 文件；这属于 OS 账户边界，
  不在本设计内解决。
- `ps -E` 在部分系统上可显示进程环境；环境变量是 pi/image-gen 既有的传递机制，不新增暴露面。
- 磁盘未加密时，拥有 root/物理访问的攻击者可以读取文件；这属于主机安全，Keychain 也不能完全解决。

### 3.3 文件安全要求

| 要求 | 实现 |
|---|---|
| 仓库外 | 固定 `~/.linkcat/`（可用 `LINKCAT_CREDENTIALS_FILE` 覆盖为绝对路径） |
| 目录权限 | `0700`；不存在时创建 |
| 文件权限 | `0600`；写入时显式 `chmod`，不依赖 umask |
| 原子写 | 同目录临时文件 → `fsync` → `os.replace` |
| 不备份 | **不生成 `.bak`**（与 `environment.local.json` 不同；密钥不保留历史副本） |
| 拒绝软链 | 目标是软链或非普通文件时拒绝读写，避免被指向其他文件 |
| 大小上限 | 读取上限 64 KiB；超过视为损坏 |
| 权限过宽 | 读取时若 `mode & 0o077`，尝试 `chmod 0600`；失败则给出警告（不含值） |
| 解析失败 | 抛 `CredentialsError`（路径 + 原因）；TUI 显示错误并允许重新输入 |

## 4. 存储设计

### 4.1 路径

```text
~/.linkcat/credentials.json
```

- 默认路径由 `Path.home()` 决定；测试与特殊部署可用 `LINKCAT_CREDENTIALS_FILE` 覆盖。
- 覆盖值必须是**绝对路径**；相对路径直接拒绝（避免随 cwd 漂移）。
- 不放进 `config/environment.local.json`：后者是仓库目录内的配置覆盖，且会被 preflight
  `environment.local` 检查读取；密钥值不应出现在配置树里。

### 4.2 文件格式

```json
{
  "version": 1,
  "credentials": {
    "openrouter_api_key": "sk-or-v1-...（用户输入，不写入仓库/日志）"
  }
}
```

- `version` 必须为 `1`；更高版本拒绝并提示升级工具，不静默忽略。
- `credentials` 下只识别已知键；**未知键原样保留**，避免未来新增凭据时被旧版本覆盖丢失。
- 空值不保存：保存空字符串等同于删除该键。
- 文件不存在不是错误；`load` 返回空凭据集合。

### 4.3 API（`pi_factory/credentials.py`）

```python
CREDENTIAL_OPENROUTER = "openrouter_api_key"
ENV_MAP = {CREDENTIAL_OPENROUTER: "OPENROUTER_API_KEY"}
KNOWN_CREDENTIALS = frozenset(ENV_MAP)
ENV_PATH_OVERRIDE = "LINKCAT_CREDENTIALS_FILE"

class CredentialsError(ValueError):
    """路径 + 原因；message 绝不含密钥值。"""

@dataclass(frozen=True)
class CredentialState:
    name: str
    present: bool
    source: str          # "env" | "stored" | "none"
    path: Path
    error: str | None = None
    warning: str | None = None   # 例如权限无法收紧

@dataclass(frozen=True)
class SaveResult:
    path: Path
    rebuilt: bool = False
    warnings: tuple[str, ...] = ()

@dataclass(frozen=True)
class ApplyResult:
    applied: tuple[str, ...]
    warnings: tuple[str, ...]

def default_path(*, home: Path | str | None = None) -> Path: ...
def load(path: Path | str | None = None) -> dict[str, str]: ...
def read_value(name: str, path: Path | str | None = None) -> str | None: ...
def save(name: str, value: str, path: Path | str | None = None) -> SaveResult: ...
def delete(name: str, path: Path | str | None = None) -> bool: ...
def state(
    name: str,
    *,
    environ: Mapping[str, str] | None = None,
    path: Path | str | None = None,
) -> CredentialState: ...
def apply_to_environ(
    environ: MutableMapping[str, str] | None = None,
    *,
    path: Path | str | None = None,
) -> ApplyResult:
    """只为缺失的环境变量填入本地值；applied 只含名字，warnings 不含值。"""
```

实现要点：

- `save` 先校验，再读旧文件（保留未知键），合并后原子写。
- 旧文件**不可解析**时：`load` / `apply_to_environ` 报错或返回警告；`save` 在用户显式输入新值后
  允许重建（覆盖损坏文件），并返回一条“旧凭据文件不可解析，已重建”的警告（不含值）。
  旧文件 `version` 高于 1 时**拒绝重建**，提示升级工具，避免误毁新版格式。
- `apply_to_environ` 对每个已知凭据：环境变量非空 → 跳过（不读文件）；否则读本地值并写入。
  返回 `ApplyResult(applied, warnings)`；`applied` 只含名字，便于测试与日志。控制台保存这个
  集合；清除本地值时，只移除**自己注入/写入**的环境变量，不擅自删除用户 shell 提供的外部变量。
- `state` 的 `source` 判断：环境变量非空 → `env`；否则本地文件有值 → `stored`；否则 `none`。
  环境变量为空字符串按“未设置”处理。控制台另外维护一个会话级来源标记（`env` / `stored` /
  `entered`），用于状态栏在“本次输入”后仍能显示正确来源。
- 所有 `__repr__` / 异常 / 日志只使用 `name`、`path`、`source`，不使用值。
- 读取时如果文件损坏，`load` 抛错；`apply_to_environ` 捕获后返回空并附带一条**不含值**的警告
  （由调用方决定是否上屏）。为避免 API 复杂化，`apply_to_environ` 可以返回
  `(applied_names, warnings)` 二元组；具体签名在实施时固定。

### 4.4 值校验

| 规则 | 行为 |
|---|---|
| 前后空白 | `strip()` 后保存 |
| 空值 | 删除该键（等价于清除） |
| 含 `\r` / `\n` / 其他控制字符 | 拒绝，提示“密钥不能包含换行或控制字符” |
| 长度 < 8 或 > 512 | 拒绝，提示长度范围 |
| 不以 `sk-or-` 开头 | **仅警告**，仍允许保存（OpenRouter 前缀可能变化；避免误拒合法 key） |
| 含空格（中间） | 拒绝（防止复制时带入说明文字） |

## 5. 读取优先级与注入链路

### 5.1 优先级

| 场景 | 使用哪个值 | 说明 |
|---|---|---|
| 环境变量非空 | 环境变量 | 兼容 CI、临时覆盖、已有登录 shell |
| 环境变量为空/缺失，本地文件有值 | 本地文件 | 非登录 shell 的默认路径 |
| 两者都无 | 无 | 预检失败，TUI 提示输入 |
| TUI 内保存新值 | 新值（同时写文件并覆盖当前进程环境变量） | 用户显式操作，当前会话立即生效 |
| TUI 内清除本地值 | 删文件；若环境变量由本次 TUI 注入则同时移除，否则保留 | 避免“清除了本地值但本次会话仍用旧 key”；外部环境变量不擅自删除 |

> 采用“环境变量优先”而不是“本地文件优先”，是为了不破坏已有的 `export` 工作流与临时覆盖。
> TUI 保存时会覆盖当前进程的环境变量，因此用户刚输入的 key 一定在本次 TUI 会话生效；
> 下次从仍带旧环境变量的登录 shell 启动时，状态栏会显示“来源：环境变量”，提醒用户。

### 5.2 注入链路

```text
┌──────────────────────────────┐
│ 用户：TUI 预检门 / 按 k 输入 │
└──────────────┬───────────────┘
               │ credentials.save() + os.environ[...] = value
               ▼
┌──────────────────────────────┐
│ 控制台进程（TUI）            │
│  - 启动时 apply_to_environ() │
│  - 预检在进程内读 os.environ │
│  - 状态栏显示来源            │
└──────────────┬───────────────┘
               │ supervisor._spawn: env=dict(os.environ)
               ▼
┌──────────────────────────────┐
│ dispatcher 子进程            │
│  - main() 再 apply_to_environ│
│  - build_child_environment() │
│    复制 os.environ           │
└──────────────┬───────────────┘
               ▼
┌──────────────────────────────┐
│ pi → image-gen 扩展          │
│  process.env.OPENROUTER_API_ │
│  KEY                         │
└──────────────────────────────┘
```

独立入口：

- `python3 -m pi_factory.dispatcher ...`：`main()` 在 `_command(args)` 前调用
  `credentials.apply_to_environ()`；`run` / `resume` / `preflight` / `status` 都受益。
- `python3 -m pi_factory.preflight`：`main()` 在 `run_preflight()` 前调用同一函数。
- `tools/bootstrap_macos.py`：`secrets_openrouter` 用
  `credentials.state(..., environ=ctx.environ, path=default_path(home=ctx.home))` 只判存在；
  `verify` 拉起的 `preflight` / `dispatcher run --dry-run` 子进程各自在入口注入，
  bootstrap 自己不复制/打印密钥。

### 5.3 为什么不用命令行参数

- `ps` / 进程审计可看到 argv；环境变量虽然也可能被 `ps -E` 看到，但这是 pi/image-gen 既有机制，
  不新增暴露面。
- dispatcher 的 argv 会落进 `run-summary` / 控制台日志（命令回显），绝不能包含密钥。

### 5.4 行为矩阵

| 环境变量 | 本地文件 | TUI 预检 | dispatcher run | 生图 | 状态栏 |
|---|---|---|---|---|---|
| 有 | 无 | 通过 | 通过 | 通过 | `KEY 已设置（环境变量）` |
| 有 | 有 | 通过 | 通过（env 优先） | 通过 | `KEY 已设置（环境变量）` |
| 无 | 有 | 通过 | 通过 | 通过 | `KEY 已设置（本地）` |
| 无 | 无 | 失败，显示输入框 | 失败（preflight/生图） | 失败 | `KEY 未设置` |
| 无 | 损坏 | 失败，显示文件错误与输入框 | 失败并提示文件损坏 | 失败 | `KEY 未设置` |

## 6. TUI 交互设计

### 6.1 状态栏

现有状态栏已显示 `KEY 已设置 / KEY 未设置`（`pi_factory/console/app.py:341-362`）。D34 改为显示来源：

| 状态 | 文案 | 样式 |
|---|---|---|
| 环境变量 | `KEY 已设置（环境变量）` | 绿色 |
| 本地文件 | `KEY 已设置（本地）` | 绿色 |
| 本次 TUI 输入 | `KEY 已设置（本次输入）` | 绿色 |
| 无 | `KEY 未设置` | 红色加粗 |
| 文件损坏 | `KEY 未设置（凭据文件不可用）` | 红色加粗 |

启动时先计算来源（`credentials.state()`），再调用 `apply_to_environ()`：被自动填充的项标记为
“本地”，避免把本地文件误显示成环境变量。若 `KEY 未设置`，在日志区追加一行：

```text
未配置 OpenRouter 密钥：按 k 设置；新建任务时预检门也会要求输入。
```

不显示密钥值，也不显示文件名以外的内容。

### 6.2 首次使用：预检门内输入（主路径）

用户按 `n` 新建任务 → `NewRunDialog` → 预检门。预检返回 `openrouter_api_key` 失败时：

1. `忽略失败并启动` 保持禁用（凭据类不可绕过）。
2. 在资产面板下方显示 `#credential-panel`：
   - 提示：`OpenRouter 密钥未配置。密钥只保存在本机 ~/.linkcat/credentials.json（权限 0600），不写入仓库、不打印、不写日志。`
   - 密码输入框：`Input(password=True, placeholder="粘贴 OPENROUTER_API_KEY")`
   - 按钮：`保存密钥并重查`（primary）、`清除本地密钥`（仅本地有值时可用）
   - 若凭据文件损坏，显示 `凭据文件不可解析：<path>（原因）；请重新输入或修复文件`（不含值）。
3. 预检结果回填后，焦点自动落在密钥输入框。
4. 保存流程：
   - 校验值（§4.4）；失败时 `notify` 通用错误，不显示值。
   - `credentials.save(OPENROUTER, value)`；设置 `os.environ["OPENROUTER_API_KEY"] = value`。
   - 清空输入框；`notify("已保存 OpenRouter 密钥（不回显）")`。
   - 更新 `app.credential_state`；调用 `_start_checks()` 原地重跑预检。
   - 若重跑通过：隐藏凭据面板，启用 `启动生产`。
5. 清除流程：
   - `credentials.delete(OPENROUTER)`；
   - 若该环境变量在控制台的 `applied` 集合中（启动时由本地文件注入，或本次 TUI 保存写入），
     同时 `os.environ.pop("OPENROUTER_API_KEY", None)`；
   - 若环境变量来自外部 shell（不在 `applied` 集合中），保留并提示“环境变量仍提供 key，
     清除本地值不会改变本次预检结果”；
   - 重新跑预检。
6. 显式 `--config` 启动时，凭据面板**仍然可编辑**：凭据是机器级存储，不属于 `--config` 的配置树；
   这与资产路径面板“显式 config 只读”的规则不同，需要在 UI 提示中说明。

### 6.3 随时设置：`k` 键

新增 Binding：`Binding("k", "credentials", "密钥")`。打开 `KeyDialog`：

- 当前状态：`已设置（环境变量）` / `已设置（本地）` / `未设置`
- 保存路径：`~/.linkcat/credentials.json`（只显示路径）
- 密码输入框：`粘贴新的 OPENROUTER_API_KEY（留空=不修改）`
- 按钮：`保存` / `清除本地密钥` / `取消`
- 保存成功后关闭对话框并 `notify`；状态栏下一 tick 更新。
- 这个入口用于“第一次使用前先配好”，也用于轮换密钥。

### 6.4 不做启动强制弹窗

不在 TUI 启动时弹“请输入密钥”模态框：

- 控制台也用于只读监控；没有 key 时仍应能查看已有任务、停止/续跑。
- 强制弹窗会打断这些场景，且用户可能还没准备 key。
- 真正的硬门槛是“新建任务前的预检门”，在那里输入最符合上下文；`k` 则提供提前配置的入口。

### 6.5 错误与边界文案

| 场景 | 文案（不含值） |
|---|---|
| 保存成功 | `已保存 OpenRouter 密钥（不回显）` |
| 保存失败 | `保存密钥失败：<path>（<原因>）` |
| 输入为空 | `密钥不能为空` |
| 含换行/控制字符 | `密钥不能包含换行或控制字符` |
| 长度非法 | `密钥长度应在 8–512 字符之间` |
| 前缀异常 | `提示：OpenRouter key 通常以 sk-or- 开头；仍已保存` |
| 文件损坏 | `凭据文件不可解析：<path>（<原因>）` |
| 环境变量优先 | `当前 KEY 来自环境变量；保存的新值会覆盖本次 TUI 会话` |
| 清除但 env 仍在 | `环境变量仍提供 OpenRouter key；本地值已清除` |

## 7. 代码改动点

| 文件 | 改动 |
|---|---|
| `pi_factory/credentials.py` | **新增**：路径、加载/保存/删除、校验、`state`、`apply_to_environ`、原子写与权限处理 |
| `pi_factory/console/__main__.py` | 启动时 `apply_to_environ()`；把 `CredentialState` 与加载警告传给 `ConsoleApp`；支持测试注入路径 |
| `pi_factory/console/app.py` | `k` 绑定；状态栏来源；打开 `KeyDialog`；保存后更新状态；把 `credentials_path` 传给预检门 |
| `pi_factory/console/dialogs.py` | `KeyDialog`；预检门 `#credential-panel`（密码输入、保存并重查、清除）；焦点与文案 |
| `pi_factory/console/probe.py` | 保留 `key_present()`；新增 `key_state()` 薄包装（委托 `credentials.state`），状态栏用 |
| `pi_factory/dispatcher.py` | `main()` 开头 `credentials.apply_to_environ()`；`build_child_environment()` 注释说明密钥随 `os.environ` 继承 |
| `pi_factory/preflight.py` | 独立 `main()` 在 `run_preflight()` 前 `apply_to_environ()`；检查名/顺序不变 |
| `pi_factory/assets.py` | `CREDENTIAL_LABELS` 与 `credential_guidance()` 更新为“TUI 可输入 OpenRouter；保存于本机凭据文件”；其他凭据仍指向后续 |
| `tools/bootstrap_macos.py` | `secrets_openrouter` 用 `credentials.state`（env + `ctx.home` 下的凭据文件，只判存在）；`verify` 子进程各自注入 |
| `tests/conftest.py` | **新增**：pytest autouse 隔离 `LINKCAT_CREDENTIALS_FILE`，绝不读真实 HOME |
| `tests/test_credentials.py` | **新增**：存储、权限、原子写、校验、优先级、异常不含值 |
| `tests/test_console_app.py` | 预检门凭据面板、保存并重查、`k` 对话框、状态栏来源、显式 `--config` 下仍可编辑、日志不含值 |
| `tests/test_preflight.py` | 本地 key 让 `openrouter_api_key` 通过；env 优先；bootstrap 档位从 `pending` 变 `ok` |
| `tests/test_dispatcher.py` | `main()` 应用本地 key；子进程环境含 key；argv/run-summary 不含值 |
| `tests/test_bootstrap_macos.py` | `secrets.openrouter` 识别本地 key；stdout/stderr 不含值 |
| `docs/整体设计.md`、`docs/控制台设计.md`、`docs/D33…`、`AGENTS.md`、`README.md`、`current.md` | 同步入口、状态栏、文档索引与“不再要求登录 shell” |
| `decisions/00-生产约束清单.md` | 实施时新增 §32（凭据输入与存储冻结约束），并更新 §9 控制台“密钥”条目 |

不改：

- `agent/` 运行时与 `MANIFEST.sha256`（image-gen 继续读环境变量，无需改扩展）。
- `templates/` 提示词（生产模板不涉及用户 key）。
- `pipeline/` 交付脚本。
- `run-summary` / 错误码 / 任务目录 schema。

## 8. 测试矩阵

### 8.1 `pi_factory/credentials.py`

| 用例 | 期望 |
|---|---|
| 保存到不存在目录 | 创建 `0700` 目录与 `0600` 文件；值可读回 |
| 覆盖保存 | 原子替换；旧值消失；**不生成 `.bak`** |
| 目标是软链 | 拒绝，异常只含路径 |
| 空值保存 | 删除该键；文件仍为合法 JSON |
| 含换行/控制字符 | 拒绝 |
| 长度 <8 / >512 | 拒绝 |
| 非 `sk-or-` 前缀 | 保存成功 + 警告（警告不含值） |
| 文件不存在 | `load` 返回空，不报错 |
| JSON 损坏 / 版本 2 | `CredentialsError`，消息含路径与原因、不含值 |
| 文件权限 0644 | 读取时尝试 `chmod 0600`；失败给出警告 |
| `state` | env / stored / none 三种来源正确 |
| `apply_to_environ` env 已设置 | 不读文件（用损坏文件证明）；环境变量不变 |
| `apply_to_environ` env 缺失 | 填入本地值；返回凭据名；环境变量值正确 |
| `LINKCAT_CREDENTIALS_FILE` 相对路径 | 拒绝 |
| 异常/`repr`/日志 | 不含密钥值 |

### 8.2 控制台

| 用例 | 期望 |
|---|---|
| 预检失败含 `openrouter_api_key` | `#credential-panel` 可见；`忽略失败并启动` 与 `启动生产` 禁用 |
| 输入并保存 | 文件创建；`os.environ` 更新；输入框清空；预检重跑；通过后面板隐藏、启动启用 |
| 保存值不出现在日志/通知 | `RichLog` 与 notify 文本不含值 |
| 显式 `--config` | 凭据面板仍可编辑（与资产面板不同） |
| `k` 对话框 | 显示来源；保存/清除；状态栏更新 |
| 文件损坏 | 面板显示错误；仍可重新输入覆盖 |
| 环境变量已设置时保存 | 本次会话生效；状态栏显示“本次输入” |
| 清除“启动时由本地注入”的 key | 文件与本次注入的 env 同时移除；预检重新失败 |
| 清除本地 key 但 env 由外部 shell 提供 | 保留 env 并提示；预检仍通过 |

### 8.3 preflight / dispatcher / bootstrap

| 用例 | 期望 |
|---|---|
| 仅本地 key、env 为空 | `openrouter_api_key` 通过 |
| env 有值 + 本地有值 | env 值生效（用不同值验证） |
| bootstrap profile + 本地 key | `openrouter_api_key` 为 `ok`，不再是 `pending` |
| `dispatcher.main(["preflight", ...])` | 自动读取本地 key |
| `dispatcher.main(["run", ...])` | 子进程环境含 key；argv 不含值 |
| `build_child_environment` | 保留 base 中的 key，不被覆盖 |
| `bootstrap_macos` `secrets.openrouter` | 本地 key → `ok`；输出不含值 |

### 8.4 安全回归

- 用哨兵值 `sk-or-test-<random>` 跑完整流程，断言以下位置均不出现该值：
  - `state/console/*.out.log` / `*.err.log`
  - `output/<day>/<task>/evidence/**`（至少 `run-summary.json`、`pi-stderr.log`）
  - 控制台 `RichLog` 文本、通知文本
  - `bootstrap_macos` stdout/stderr
  - 测试捕获的异常消息
- 断言 dispatcher argv 不含哨兵值。

### 8.5 回归

| 项 | 期望 |
|---|---|
| 全量 `pytest tests pipeline -q` | 全绿（2026-11-05 实施后 **1227 passed / 45 skipped / 478 subtests**；4 个 console 用例在无 textual 的 conda 环境跳过；2026-11-06 command-guard 诊断修复后为 **1242 passed / 45 skipped / 478 subtests**） |
| `preflight` Cocos / Unity | 检查名与顺序不变（63 / 73） |
| `run --dry-run` | 退出 0、零写入 |
| `agent/MANIFEST.sha256` | 不变（不改 agent 运行时） |
| 模板字节锁 / 占位符 | 不变 |

## 9. 验收标准

1. 在没有导出 `OPENROUTER_API_KEY` 的普通终端（非登录 shell）启动控制台：
   - 状态栏显示 `KEY 未设置`；
   - 按 `n` 新建任务，预检门显示密钥输入框；
   - 输入 key 并保存后，预检原地通过，`启动生产` 可用。
2. 保存后的 key 落在 `~/.linkcat/credentials.json`，目录 `0700`、文件 `0600`；仓库 `git status` 无新增/改动。
3. 关闭并重新从非登录 shell 启动控制台，状态栏显示 `KEY 已设置（本地）`，无需再次输入。
4. 直接从非登录 shell 运行 `python3 -m pi_factory.dispatcher preflight`，`openrouter_api_key` 通过。
5. 启动的真实任务中 `image_generate` 正常工作；`pi-stderr.log` 无缺 key 错误。
6. 已有 `export OPENROUTER_API_KEY=...` 的登录 shell 行为不变；状态栏显示“环境变量”。
7. 全流程中密钥值不出现在仓库、日志、证据、通知、stdout/stderr、argv。
8. 凭据文件损坏时，TUI 给出明确错误并可重新输入；不会崩溃。
9. 全量测试、preflight、dry-run 通过；agent 清单不变。

## 10. 风险与回滚

| 风险 | 影响 | 对策 |
|---|---|---|
| 明文文件被同用户其他进程读取 | 密钥泄露 | `0600` + `0700` + 仓库外；文档说明；后续可加 Keychain |
| 用户误以为文件已加密 | 安全预期偏差 | UI 与文档明确“本机私有文件，不是钥匙串” |
| 环境变量与本地值不一致 | 用户困惑 | 状态栏显示来源；TUI 保存覆盖当前会话；文档说明优先级 |
| 本地 key 错误但 preflight 只判存在 | 生图时才失败 | 输入时做格式提示；后续可选在线校验；错误信息指向 image-gen |
| 凭据文件损坏 | 预检失败 | TUI 显示路径与原因，允许重新输入覆盖；`apply_to_environ` fail-open 不崩溃 |
| `os.environ` 被修改影响测试 | 用例串扰 | 只在 CLI `main()` 修改；测试用 `mock.patch.dict(os.environ, ..., clear=True)` 与临时路径 |
| 未来新增凭据时旧版本覆盖文件 | 丢配置 | 保留未知键；`version` 升级时显式处理 |
| 用户把 key 粘进聊天/日志 | 泄露 | 文档与 UI 提示；无法从工具侧完全阻止 |

回滚：

- 删除 `credentials.py` 的调用点（console / dispatcher / preflight / bootstrap），恢复“仅环境变量”；
  已保存的文件可保留或手动删除，不影响仓库与生产产物。
- 不改 agent 运行时、pipeline、模板与 `run-summary`，回滚无 schema 迁移。
- 紧急情况下删除 `~/.linkcat/credentials.json` 即回到“无本地 key”的状态。

## 11. 默认决策（可改）

1. **存储在 `~/.linkcat/credentials.json`，不引入 Keychain**：单用户 Mac、`0600` 足够；
   Keychain 会增加 `security` 调用、解锁提示与测试复杂度，留作后续加固。
2. **环境变量优先于本地文件**：不破坏已有 `export` 工作流与 CI；TUI 保存显式覆盖当前会话。
3. **只做 `OPENROUTER_API_KEY`**：问题 4 的唯一阻塞项；模块按可扩展设计，其他凭据后续阶段。
4. **预检门内输入 + `k` 对话框**：前者是首次使用的硬门槛，后者支持提前配置与轮换。
5. **不做启动强制弹窗**：保留只读监控场景；新建任务前的预检门才是必须输入的时刻。
6. **不生成 `.bak`**：避免密钥多份残留；原子写已能避免半写文件。
7. **不在线校验 key**：preflight 保持只读、零网络、只判存在；无效 key 的发现留给生图错误。
8. **不写 shell 启动文件**：避免把密钥扩散到所有 shell、备份与 dotfiles 仓库。

## 12. 实施顺序与工作量

| 步骤 | 内容 | 预估 |
|---|---|---|
| 1 | `pi_factory/credentials.py` + `tests/test_credentials.py` | 0.5 天 |
| 2 | 控制台入口/状态栏/`k` 对话框/预检门凭据面板 + 控制台测试 | 0.75 天 |
| 3 | dispatcher / preflight / bootstrap 接入 + 对应测试 | 0.25 天 |
| 4 | 文档、`decisions/00` §32、`current.md`、全量回归、dry-run | 0.5 天 |

总计约 **2 天**。

## 13. 不在范围

- pi `auth.json` 的 TUI 登录/写入。
- Google 包名注册 API key 文件路径的 TUI 选择。
- Unity 许可证的 TUI 激活引导。
- macOS Keychain / 1Password / 环境变量管理器集成。
- 在线校验 key 有效性、额度、模型权限。
- 凭据文件加密、多用户隔离、远程/SSH 场景。
- 修改 preflight 检查语义、模板、pipeline、agent 运行时清单。
- 任务运行中热更新已启动 pi 进程的 key（新任务生效，运行中任务保持原值）。

## 14. 后续扩展（非本设计）

同一 `credentials.py` 与 TUI 面板可按以下方式扩展：

| 凭据 | 存储键 | 输入方式 |
|---|---|---|
| pi provider | 不存值，只存路径/引导 | TUI 提示运行 `bin/pi` 登录；只判 `auth.json` 存在 |
| Google API key | 不存值，只存文件路径 | TUI 文件路径输入（与字体库/参考图库类似，写入 `environment.local.json`） |
| Unity 许可证 | 不存值，只存路径 | TUI 提示激活步骤 + 路径检查 |

只有真正需要“值”的 OpenRouter key 进入凭据文件；路径类凭据继续走
`config/environment.local.json`，避免把“路径”和“密钥值”混在同一种存储里。

## 15. 实施记录（2026-11-05）

| 项 | 结果 |
|---|---|
| `pi_factory/credentials.py` | 新增；路径/权限/原子写/校验/`state`/`apply_to_environ`；**23 passed / 4 subtests** |
| 控制台 | 预检门凭据面板、`k` 对话框、状态栏来源、显式 `--config` 仍可编辑；`.venv` **45 tests OK** |
| `dispatcher` / `preflight` | CLI 入口缺失时注入；dispatcher 子进程通过 `os.environ` 继承；专项用例通过 |
| `bootstrap_macos` | `secrets_openrouter` 只判环境变量或 `ctx.home` 凭据文件；不复制/打印值 |
| `assets` / 文档 | 凭据标签与指引、`decisions/00` §32、README、控制台/D33/整体设计/AGENTS/current 同步 |
| 全量回归 | D34 实施时 **1227 passed / 45 skipped / 478 subtests**（基线 1197 / 41 / 474）；2026-11-06 command-guard 诊断修复后 **1242 passed / 45 skipped / 478 subtests** |
| `preflight` | Cocos **63/63**、Unity **73/73** 全绿（检查名/顺序不变） |
| `run --dry-run` | 退出 0、`ok=true` |
| agent 清单 | 未改（未改 agent 运行时） |
| 未做 | 非登录 shell 下的真实生产任务端到端验证；其他三项凭据的 TUI 输入 |
