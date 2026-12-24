# D14 报告 · 终端命令入口 `linkcat`

- 日期：2026-10-14
- 范围：新增 `bin/linkcat`；`console.command` 改为复用它；`pi_factory/console/__main__.py` 增量；
  新增 `tests/test_console_launcher.py`；安装软链 `~/.local/bin/linkcat`
- 约束依据：`decisions/00` §14/§15/§18、`docs/控制台设计.md` §2
- 状态：**已完成**（测试 363 例 OK 双跑 · `pipeline/` 17/17 · `preflight` 32/32 · TUI pty 冒烟通过 · OCR 复审 0 findings）

## 一、目标与结论

在终端敲 **`linkcat`** 即可启动本系统（pi 生产控制台 TUI），从任意 cwd 都可，且
`console.command`（Finder 双击）与它**共用同一 bootstrap**（只有一份实现）。

**结论**：入口层零新依赖（只用 POSIX sh + 现有 `uv`/`textual`）、零新动作、写边界不变
（`.venv/` 与 `state/console/`，含 uv 缓存；不生成 `__pycache__`）；生产 dispatcher 的解释器
仍取 `config/environment.json` 的 `python.conda`（§14/§15 未变）。

## 二、实现

| 文件 | 变更 |
|---|---|
| `bin/linkcat`（新，POSIX sh，可执行） | 记录**调用者 cwd**（`PI_CONSOLE_INVOKE_CWD`）→ **解软链 + 物理化**定位仓库根（跳数上限 40、`readlink` 失败报错、`unset CDPATH`、`cd -P`/`pwd -P`）→ 校验在 pi 仓库内 → 需要时建 `.venv`（`uv venv --no-cache`）→ 依赖锁一致性（`requirements.txt` 的 sha256 存 `.venv/.requirements.sha256`，变化即重装；`UV_CACHE_DIR` 指向 `.venv/.uv-cache`）→ 零写入姿态（`PYTHONDONTWRITEBYTECODE=1`，`exec … -B -m pi_factory.console`） |
| `console.command` | 只做 `cd` 仓库根 + 复用 `bin/linkcat`；非零退出且 stdin 是 TTY 时停住窗口（双击体验） |
| `pi_factory/console/__main__.py` | `prog` 可由 `PI_CONSOLE_PROG` 覆盖（`-h` 显示 `usage: linkcat`）；路径参数一律 `type=str` 保留原始字符串，统一在 `rebase_path_arguments` 归一（`ConsoleArgumentError` → `parser.error`，退出码 2） |
| 安装 | `ln -sfn <repo>/bin/linkcat ~/.local/bin/linkcat`（用户选择的 PATH 位置，已安装并验证） |

## 三、语义与边界

- **任意 cwd 可用**：仓库根由脚本真实路径（解软链 + 物理化）确定，不依赖调用位置；
- **相对路径参数按调用者 cwd 解析**（`--config`/`--state-dir`/`--registry`/`--pi-bin`/`--dispatcher-python`）：
  TUI 进程 cwd 必须留在仓库根（`-m pi_factory.console` 依赖它），故由 `PI_CONSOLE_INVOKE_CWD` 交接；
  空串、无法展开的 `~` 一律报错，不静默改写语义；
- **`--output-dir` 例外**：§15 冻结「输出根必须绝对路径、相对路径直接拒绝、不静默归一」，
  故**不参与归一**，经入口调用仍被 `resolve_output_root` 拒绝（有端到端测试锁定）；
- **裸命令名**：`--dispatcher-python python3` 交给 `PATH`（`Popen`）；`--pi-bin pi` 用 `shutil.which`
  解析成绝对路径（`dispatcher.resolve_pi_bin` 对显式值不查 PATH），which 未命中即报错；
- **零写入姿态**：`PYTHONDONTWRITEBYTECODE=1` + `-B`（不生成 `__pycache__`，与 `preflight` 一致，
  且环境变量同样约束 dispatcher 子进程）；uv 缓存全部落在 `.venv/` 内；
- **bootstrap 解释器 ≠ 生产解释器**：`PI_CONSOLE_BOOTSTRAP_PYTHON` 只用于建 `.venv`；
  生产 dispatcher 仍用 `config/environment.json` 的 `python.conda`；
- **失败即退出，不等待输入**（只有双击入口在 TTY 下 pause）。

## 四、验证

1. **单元/端到端（先红后绿）**：`tests/test_console_launcher.py` **35 例**，覆盖
   存在/可执行/POSIX 语法、`--check`、经 PATH 软链与父目录软链与 5 级软链定位仓库根、
   仓库外调用报错可读、**相对路径按调用者 cwd**、相对 `--output-dir` 仍被拒、
   `~` 展开（含未知用户报错）、裸 `pi` 名 which 命中/未命中、空串拒绝、
   **bootstrap 工具只在需要建 .venv 时才要求**、**CDPATH 不得劫持**、
   依赖锁 stamp 与 `shasum` 一致、零写入与 uv 缓存写法、变量展开花括号 lint。
2. **全量双跑**：`tests/` **363 例 OK**（conda 跳过 15 例 app 测试；`.venv` 全跑），
   见 `prep/scratch/D14-linkcat/{05-final-conda,06-final-venv}.txt`。
3. **TUI pty 冒烟**：在 `$HOME`、按 PATH 解析命令名敲 `linkcat` → TUI 启动、进度看板空闲态渲染、
   `q` 退出码 0，见 `prep/scratch/D14-linkcat/tui-pty-smoke.log`。
4. **手工复核**：`cd / && linkcat --check`（任意 cwd）；`--state-dir ./relstate` → `$HOME/relstate`；
   `--state-dir '~/relstate'` → `$HOME/relstate`；`--output-dir ./out` → 退出码 1
   （`must be an absolute path`）；`--pi-bin no-such-command-xyz` → 退出码 2 且信息指向 PATH；
   `--state-dir ""` → 退出码 2 且提示“不能为空”；`CDPATH=<诱饵> sh bin/linkcat --check` → 仍定位本仓库。
5. **零写入实测**：删除 `pi_factory/console/__pycache__` 后执行 `linkcat --check` → 不再生成。
6. **未受影响**：`pipeline/` 单测 **17/17**；`preflight` **32/32** 全绿。

## 五、OCR review（9 轮 18 条全修 → 复审 0 findings）

| 轮次 | 条数 | 要点 |
|---|---|---|
| 1 | 4 | 相对路径参数语义（调用者 cwd）；软链跳数上限 + `readlink` 失败处理；`cd` 逻辑模式需 `-P`；bootstrap 报错可操作化 |
| 2 | 1 | `~` 不被 shell 展开 → 会被拼成 `<调用者目录>/~/x` |
| 3 | 2 | “无 base 也展开 `~`”曾是死代码；裸命令名（`--pi-bin pi`）被误拼 |
| 4 | 1 | `dispatcher.resolve_pi_bin` 对显式值不查 PATH → 裸 `pi` 名须 `shutil.which` |
| 5 | 1 | which 未命中不得静默回退；空串须拒绝；which 相对返回值须绝对化 |
| 6 | 3 | 依赖锁只查 `import textual`（升版本不重装）；bootstrap 解释器与 `environment.json` 关系需写明；**`__pycache__` 写进仓库源码树（越写边界）** |
| 7 | 1 | `expanduser()` 失败须报错而非静默错拼 |
| 8 | 3 | bootstrap 工具检查时机（已有 `.venv` 不该被挡）；`CDPATH` 劫持 `cd`；uv 缓存写在用户级目录 |
| 9 | 2 | docstring 与实现不一致；`uv venv` 仍可能写用户级缓存（`--no-cache`） |

另有一条**由“先红后绿”测试自曝**的真实崩溃 bug：脚本里 `$REQ）：` 这类“变量展开紧跟多字节字符”
会被 shell 吞进变量名，`set -u` 下直接 `unbound variable`（`sh -n` 查不出）——已全脚本加花括号，
并加静态 lint 测试锁定该类别。

逐轮记录与 session id 见 `prep/scratch/D14-linkcat/ocr-review.json`。

## 六、不做 / 遗留

- `uv pip install` **只增不删**：`requirements.txt` 里移除的包会留在 `.venv`（需要严格同步时
  自行 `uv pip sync -r pi_factory/console/requirements.txt --python .venv/bin/python`）；
- 只安装了一处软链（`~/.local/bin/linkcat`），未做 shell 补全/别名、未改 `~/.zshrc`；
- 未做 Windows 支持（POSIX sh + macOS 环境）。
