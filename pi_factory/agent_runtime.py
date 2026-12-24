"""仓库内 agent 运行时（pi）的定位、清单校验、Node 版本与 RPC 冒烟。

运行时定位顺序为
``--pi-bin`` > ``PI_FACTORY_PI_BIN`` > ``config.pi.runtime`` > ``PATH``。

CLI::

    python3 -m pi_factory.agent_runtime verify [--root R] [--manifest M]
    python3 -m pi_factory.agent_runtime fingerprint [--config C] [--pi-bin P]
    python3 -m pi_factory.agent_runtime smoke --pi-bin P -e EXT [-e EXT ...]

**只读**：不写仓库外、不改 ``agent/``、不读取凭据内容；RPC 冒烟只使用临时
``PI_CODING_AGENT_DIR`` 且 ``PI_OFFLINE=1``。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from pi_factory import config

DEFAULT_RUNTIME_REL = "bin/pi"
DEFAULT_MANIFEST_REL = "agent/MANIFEST.sha256"
RUNTIME_ENTRY_REL = "agent/runtime/dist/bundle/cli.js"
NODE_MIN_VERSION = (22, 19, 0)
ENV_PI_BIN = "PI_FACTORY_PI_BIN"
ENV_PI_NODE = "PI_FACTORY_NODE"
MANIFEST_TREES = ("runtime", "extensions")
IGNORED_PATH_PARTS = (".DS_Store", ".claude")
STAGING_MARKERS = (".tmp-", ".old-")
MAX_MANIFEST_ERRORS = 50
SHA_CHUNK_BYTES = 1024 * 1024
NODE_VERSION_TIMEOUT_SECONDS = 10.0
DEFAULT_SMOKE_COMMANDS = (
    "image-gen",
    "web-search",
    "websearch-usage",
    "websearch-order",
    "websearch-auth",
)

SOURCE_EXPLICIT = "explicit"
SOURCE_ENV = "env"
SOURCE_REPO = "repo"
SOURCE_PATH = "path"

ERROR_CONFIG_INVALID = "AGENT_RUNTIME_CONFIG_INVALID"
ERROR_BIN_MISSING = "AGENT_RUNTIME_BIN_MISSING"
ERROR_VERSION_FAILED = "AGENT_RUNTIME_VERSION_FAILED"
ERROR_NODE_MISSING = "AGENT_RUNTIME_NODE_MISSING"
ERROR_NODE_TOO_OLD = "AGENT_RUNTIME_NODE_TOO_OLD"
ERROR_RPC_FAILED = "AGENT_RUNTIME_RPC_FAILED"

_MANIFEST_LINE = re.compile(r"^([0-9a-f]{64})  (.+)$")
_NODE_VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")


class AgentRuntimeError(RuntimeError):
    """运行时配置或定位错误，提供稳定错误码。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True)
class RuntimeSelection:
    """一次 pi 定位的结果。

    ``bin`` 为 ``None`` 表示未指定路径，交由调用方查找 PATH。
    """

    bin: str | None
    source: str
    configured: str | None = None


# --------------------------------------------------------------------------- #
# 配置解析
# --------------------------------------------------------------------------- #


def repo_root() -> Path:
    """仓库根（与 ``pi_factory.config.repo_root`` 一致）。"""
    return config.repo_root()


def _config_value(environment: Mapping[str, object], key: str) -> str | None:
    """读取 ``environment['pi'][key]``；缺键返回 None，非法类型/空串直接报错。"""
    pi = environment.get("pi") if isinstance(environment, Mapping) else None
    if not isinstance(pi, Mapping):
        return None
    value = pi.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise AgentRuntimeError(ERROR_CONFIG_INVALID, f"pi.{key} must be a non-empty string")
    return value


def _repo_relative(value: str, root: Path, field: str) -> Path:
    """把配置值解析为仓库内相对路径；绝对路径/``~``/越界一律报错。"""
    if value.startswith("~"):
        raise AgentRuntimeError(
            ERROR_CONFIG_INVALID, f"{field} must not start with '~': {value!r}"
        )
    raw = Path(value)
    if raw.is_absolute():
        raise AgentRuntimeError(
            ERROR_CONFIG_INVALID, f"{field} must be a repo-relative path: {value!r}"
        )
    root_abs = root.expanduser().resolve()
    candidate = root_abs / raw
    try:
        candidate.resolve().relative_to(root_abs)
    except ValueError:
        raise AgentRuntimeError(
            ERROR_CONFIG_INVALID, f"{field} escapes repo root: {value!r}"
        ) from None
    return candidate


def default_pi_bin(
    environment: Mapping[str, object], root: Path | str | None = None
) -> str | None:
    """``config.pi.runtime`` 存在且为仓库内可执行文件时返回绝对路径；键缺失返回 None。

    键存在但指向非文件/不可执行 → 返回 None（由 ``select_runtime`` 判定为失败）；
    绝对路径、``..`` 越界、符号链接逃逸 → 直接 ``ERROR_CONFIG_INVALID``。
    """
    raw = _config_value(environment, "runtime")
    if raw is None:
        return None
    root_path = Path(root) if root is not None else repo_root()
    path = _repo_relative(raw, root_path, "pi.runtime")
    if not path.is_file() or not os.access(path, os.X_OK):
        return None
    return str(path)


def manifest_path(
    environment: Mapping[str, object], root: Path | str | None = None
) -> Path:
    """``config.pi.manifest``（缺省 ``agent/MANIFEST.sha256``），仓库相对路径。"""
    raw = _config_value(environment, "manifest")
    root_path = Path(root) if root is not None else repo_root()
    if raw is None:
        return root_path.expanduser().resolve() / DEFAULT_MANIFEST_REL
    return _repo_relative(raw, root_path, "pi.manifest")


def _which(command: str, environ: Mapping[str, str]) -> str | None:
    """按 ``execvp`` 语义解析命令；``environ`` 缺 PATH 时不回退进程环境。"""
    if os.path.dirname(command) or os.path.isabs(command):
        return command if os.path.isfile(command) and os.access(command, os.X_OK) else None
    path = environ.get("PATH")
    if path is None:
        return None
    return shutil.which(command, path=path)


def select_runtime(
    *,
    explicit: Path | str | None,
    environment: Mapping[str, object],
    root: Path | str | None = None,
    environ: Mapping[str, str] | None = None,
) -> RuntimeSelection:
    """选择 pi。显式路径和环境变量由调用方验证。"""
    root_path = Path(root) if root is not None else repo_root()
    env = os.environ if environ is None else environ

    if explicit is not None:
        return RuntimeSelection(bin=str(explicit), source=SOURCE_EXPLICIT)

    env_value = env.get(ENV_PI_BIN)
    if isinstance(env_value, str) and env_value.strip():
        return RuntimeSelection(bin=env_value.strip(), source=SOURCE_ENV)

    configured = _config_value(environment, "runtime")
    if configured is not None:
        candidate = default_pi_bin(environment, root_path)
        if candidate is None:
            raise AgentRuntimeError(
                ERROR_BIN_MISSING,
                f"pi.runtime is configured but not an executable file: {configured!r}",
            )
        return RuntimeSelection(bin=candidate, source=SOURCE_REPO, configured=configured)

    found = _which("pi", env)
    return RuntimeSelection(bin=found, source=SOURCE_PATH)


# --------------------------------------------------------------------------- #
# 清单校验
# --------------------------------------------------------------------------- #


def sha256_file(path: Path | str) -> str:
    """流式计算文件 SHA-256。"""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while chunk := handle.read(SHA_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def is_ignored_artifact(rel: str) -> bool:
    """``agent/`` 相对路径是否属于同步脚本刻意忽略的产物。

    与 ``tools/sync_agent_runtime.is_ignored_artifact`` 保持一致：Finder/工具产物
    （``.DS_Store``/``.claude``）与同步暂存/备份目录（``extensions/<name>.tmp-*`` /
    ``.old-*``）不进入清单，校验时也不应报 ``unexpected``。
    """
    parts = rel.split("/")
    if any(part in IGNORED_PATH_PARTS for part in parts):
        return True
    return (
        len(parts) >= 2
        and parts[0] == "extensions"
        and any(marker in parts[1] for marker in STAGING_MARKERS)
    )


def _safe_manifest_rel(rel: str) -> bool:
    if not rel or rel.startswith("/") or "\\" in rel or "\x00" in rel:
        return False
    # 清单以 splitlines() 解析：文件名不能包含 \r/\v/\x85/U+2028 等行分隔符。
    if rel.splitlines() != [rel]:
        return False
    return all(part not in ("", ".", "..") for part in rel.split("/"))


def verify_manifest(root: Path | str, manifest: Path | str) -> tuple[bool, list[str]]:
    """校验 ``agent/`` 清单，返回 ``(ok, errors)``。

    errors 前缀：``manifest-missing`` / ``manifest-unreadable`` / ``malformed`` /
    ``unsafe`` / ``duplicate`` / ``missing`` / ``unreadable`` / ``mismatch`` /
    ``symlink`` / ``unexpected`` / ``tree-missing``。最多 ``MAX_MANIFEST_ERRORS`` 条。
    """
    root_input = Path(root).expanduser()
    root_path = root_input.resolve()
    manifest_obj = Path(manifest)
    try:
        text = manifest_obj.read_text(encoding="utf-8")
    except OSError as exc:
        return False, [f"manifest-missing: {manifest_obj} ({exc})"]
    except UnicodeDecodeError as exc:
        return False, [f"manifest-unreadable: {manifest_obj} ({exc})"]

    errors: list[str] = []
    if root_input.is_symlink():
        errors.append("symlink:.")
    expected: dict[str, str] = {}
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line:
            continue
        match = _MANIFEST_LINE.fullmatch(line)
        if match is None:
            errors.append(f"malformed:{lineno}")
            continue
        digest, rel = match.group(1), match.group(2)
        if not _safe_manifest_rel(rel):
            errors.append(f"unsafe:{rel}")
            continue
        if rel in expected:
            errors.append(f"duplicate:{rel}")
            continue
        expected[rel] = digest

    for rel in sorted(expected):
        path = root_path / rel
        if path.is_symlink() or not path.is_file():
            errors.append(f"missing:{rel}")
            continue
        try:
            actual = sha256_file(path)
        except OSError:
            errors.append(f"unreadable:{rel}")
            continue
        if actual != expected[rel]:
            errors.append(f"mismatch:{rel}")

    for tree in MANIFEST_TREES:
        base = root_path / tree
        if base.is_symlink():
            errors.append(f"symlink:{tree}")
            continue
        if not base.is_dir():
            errors.append(f"tree-missing:{tree}")
            continue
        for current, dirnames, filenames in os.walk(base, followlinks=False):
            current_path = Path(current)
            for name in list(dirnames):
                candidate = current_path / name
                if candidate.is_symlink():
                    rel = candidate.relative_to(root_path).as_posix()
                    errors.append(f"symlink:{rel}")
                    dirnames.remove(name)
            for name in filenames:
                candidate = current_path / name
                rel = candidate.relative_to(root_path).as_posix()
                if candidate.is_symlink():
                    errors.append(f"symlink:{rel}")
                    continue
                if rel not in expected and not is_ignored_artifact(rel):
                    errors.append(f"unexpected:{rel}")

    errors = sorted(dict.fromkeys(errors))
    if len(errors) > MAX_MANIFEST_ERRORS:
        extra = len(errors) - MAX_MANIFEST_ERRORS
        errors = errors[:MAX_MANIFEST_ERRORS] + [f"... {extra} more"]
    return not errors, errors


# --------------------------------------------------------------------------- #
# Node 版本
# --------------------------------------------------------------------------- #


def node_version(environ: Mapping[str, str] | None = None) -> tuple[str | None, str]:
    """返回 ``(vX.Y.Z, "")`` 或 ``(None, 原因)``；优先 ``PI_FACTORY_NODE``（bin/pi 同款）。

    不读取/打印任何凭据。
    """
    env = os.environ if environ is None else environ
    override = env.get(ENV_PI_NODE)
    if isinstance(override, str) and override:
        # bin/pi 在任务目录 exec 原值：相对路径会随 cwd 变化，预检不能放行。
        if os.path.dirname(override) and not os.path.isabs(override):
            return None, (
                f"{ENV_PI_NODE} must be absolute or a bare command name: {override!r}"
            )
        node = _which(override, env)
        if node is None:
            return None, f"{ENV_PI_NODE} not found or not executable: {override!r}"
    else:
        node = _which("node", env)
        if node is None:
            return None, "node not found on PATH"
    try:
        proc = subprocess.run(
            [node, "-v"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=NODE_VERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if proc.returncode != 0:
        return None, f"node -v failed with exit code {proc.returncode}"
    lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
    if not lines:
        return None, "node -v produced no output"
    return lines[-1], ""


def parse_node_version(version: str) -> tuple[int, int, int] | None:
    """解析 ``v22.22.0`` / ``22.19.0``；无法解析返回 None。"""
    match = _NODE_VERSION.fullmatch(version.strip())
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def node_version_ok(
    version: str, minimum: tuple[int, int, int] = NODE_MIN_VERSION
) -> bool:
    parsed = parse_node_version(version)
    return parsed is not None and parsed >= tuple(minimum)


# --------------------------------------------------------------------------- #
# 运行时指纹
# --------------------------------------------------------------------------- #


def normalize_bin_path(value: str | Path | None) -> str | None:
    """展开 ``~`` 并绝对化（不 resolve 符号链接）；非法路径返回 None。"""
    if value is None:
        return None
    try:
        return str(Path(os.path.abspath(str(Path(value).expanduser()))))
    except (OSError, RuntimeError):
        return None


def is_repo_managed(
    selection: RuntimeSelection,
    *,
    root: Path | str | None = None,
    bin_path: str | Path | None = None,
) -> bool:
    """选区是否指向仓库运行时：``source=repo``，或实际 bin 的 realpath 等于 ``<root>/bin/pi``。"""
    root_path = Path(root) if root is not None else repo_root()
    if selection.source == SOURCE_REPO:
        return True
    candidate = normalize_bin_path(bin_path if bin_path is not None else selection.bin)
    if candidate is None:
        return False
    try:
        return Path(os.path.realpath(candidate)) == Path(
            os.path.realpath(str(root_path / DEFAULT_RUNTIME_REL))
        )
    except OSError:
        return False


def runtime_fingerprint(
    selection: RuntimeSelection,
    *,
    bin_path: str,
    version: str | None,
    environment: Mapping[str, object],
    root: Path | str | None = None,
) -> dict[str, object]:
    """生成 ``run-summary.runs[].agent_runtime``；不执行 pi、不修改文件。"""
    root_path = Path(root) if root is not None else repo_root()
    managed = is_repo_managed(selection, root=root_path, bin_path=bin_path)

    manifest_sha: str | None = None
    if managed:
        try:
            manifest = manifest_path(environment, root_path)
            if manifest.is_file():
                manifest_sha = sha256_file(manifest)
        except (AgentRuntimeError, OSError):
            # 指纹是观测信息，不阻断本次运行；清单完整性由 preflight 阻塞。
            manifest_sha = None

    return {
        "source": selection.source,
        "bin": str(bin_path),
        "version": version,
        "manifest_sha256": manifest_sha,
    }


# --------------------------------------------------------------------------- #
# RPC 冒烟
# --------------------------------------------------------------------------- #


def rpc_smoke(
    entry: Path | str,
    extensions: Sequence[Path | str],
    *,
    timeout: float = 90.0,
    provider: str = "openrouter",
    model: str = "~deepseek/deepseek-flash-latest",
    expected_commands: Sequence[str] | None = None,
) -> dict[str, object]:
    """启动 RPC，只发 ``get_state`` / ``get_commands``，不调用模型。

    返回结构与 ``reports/D32-evidence/phase0/run_gate.py`` 的 ``rpc-summary.json``
    对齐；超时/非零退出/JSON 解析失败都返回 ``ok=false``，不抛异常。
    """
    expected = tuple(expected_commands) if expected_commands is not None else DEFAULT_SMOKE_COMMANDS
    command = [
        str(Path(entry).expanduser().resolve()),
        "--mode",
        "rpc",
        "--no-session",
        "--no-context-files",
        "--no-extensions",
        "--provider",
        provider,
        "--model",
        model,
    ]
    for extension in extensions:
        command += ["-e", str(Path(extension).expanduser().resolve())]
    payload = '{"id":"s","type":"get_state"}\n{"id":"c","type":"get_commands"}\n'

    with tempfile.TemporaryDirectory(prefix="d32-rpc-") as tmp:
        base = Path(tmp)
        agent_dir = base / "agent"
        cwd = base / "cwd"
        agent_dir.mkdir()
        cwd.mkdir()
        env = dict(os.environ)
        env.update(
            {
                "PI_CODING_AGENT_DIR": str(agent_dir),
                "PI_OFFLINE": "1",
                "NO_COLOR": "1",
            }
        )
        started = time.monotonic()
        timed_out = False
        try:
            proc = subprocess.run(
                command,
                input=payload,
                text=True,
                errors="replace",
                cwd=str(cwd),
                env=env,
                capture_output=True,
                timeout=timeout,
            )
            stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = (
                exc.stdout.decode("utf-8", "replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            stderr = (
                exc.stderr.decode("utf-8", "replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            code = None
        except OSError as exc:
            return {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "get_state_success": False,
                "model_id": None,
                "model_matches": False,
                "get_commands_success": False,
                "commands": [],
                "missing_commands": list(expected),
                "extension_error_events": [],
                "error_count": 0,
                "stdout_bad_lines": [],
                "exit_code": None,
                "timed_out": False,
                "elapsed_seconds": 0.0,
                "stderr_extension_hits": [],
                "stderr_tail": [],
                "stdout_event_types": [],
            }
        elapsed = round(time.monotonic() - started, 3)

    responses: dict[str, dict[str, object]] = {}
    events: list[object] = []
    errors: list[dict[str, object]] = []
    bad_lines: list[str] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            bad_lines.append(line[:300])
            continue
        if not isinstance(obj, dict):
            bad_lines.append(line[:300])
            continue
        if obj.get("type") == "response":
            command_name = obj.get("command")
            if isinstance(command_name, str):
                responses[command_name] = obj
        else:
            events.append(obj.get("type"))
        if "error" in str(obj.get("type", "")).lower() or obj.get("success") is False:
            errors.append(obj)

    state = (responses.get("get_state") or {}).get("data") or {}
    model_payload = state.get("model") if isinstance(state, Mapping) else None
    model_id = model_payload.get("id") if isinstance(model_payload, Mapping) else None
    commands_payload = (responses.get("get_commands") or {}).get("data") or {}
    commands = (
        commands_payload.get("commands") if isinstance(commands_payload, Mapping) else None
    ) or []
    names = sorted(
        {
            command["name"]
            for command in commands
            if isinstance(command, Mapping)
            and isinstance(command.get("name"), str)
            and command["name"]
        }
    )
    missing = [name for name in expected if name not in names]
    extension_errors = [
        error for error in errors if "extension" in str(error.get("type", "")).lower()
    ]
    stderr_hits = [
        line for line in stderr.splitlines() if "extension" in line.lower()
    ][:20]

    result: dict[str, object] = {
        "get_state_success": (responses.get("get_state") or {}).get("success") is True,
        "model_id": model_id,
        "model_matches": model_id == model,
        "get_commands_success": (responses.get("get_commands") or {}).get("success") is True,
        "commands": names,
        "missing_commands": missing,
        "extension_error_events": extension_errors,
        "error_count": len(errors),
        "stdout_bad_lines": bad_lines,
        "exit_code": code,
        "timed_out": timed_out,
        "elapsed_seconds": elapsed,
        "stderr_extension_hits": stderr_hits,
        "stderr_tail": stderr.splitlines()[-15:],
        "stdout_event_types": events[:40],
    }
    result["ok"] = all(
        [
            result["get_state_success"],
            result["model_matches"],
            result["get_commands_success"],
            not missing,
            not extension_errors,
            not bad_lines,
            not timed_out,
            code == 0,
            len(errors) == 0,
            not stderr_hits,
        ]
    )
    return result


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def _emit(payload: Mapping[str, object]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def _manifest_line_count(manifest: Path) -> int:
    try:
        return sum(
            1
            for line in manifest.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    except (OSError, UnicodeDecodeError):
        return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve() if args.root else repo_root()
    if args.manifest:
        manifest = Path(args.manifest).expanduser()
        if not manifest.is_absolute():
            manifest = root / manifest
    else:
        manifest = manifest_path({}, root)
    ok, errors = verify_manifest(root / "agent", manifest)
    errors = list(errors)
    runtime_entry = root / RUNTIME_ENTRY_REL
    entry_ok = runtime_entry.is_file()
    if not entry_ok:
        errors.append(f"runtime-entry-missing:{RUNTIME_ENTRY_REL}")
        ok = False
    manifest_sha: str | None = None
    if manifest.is_file():
        try:
            manifest_sha = sha256_file(manifest)
        except OSError as exc:
            errors.append(f"manifest-unreadable: {exc}")
            ok = False
    payload: dict[str, object] = {
        "ok": ok,
        "root": str(root / "agent"),
        "manifest": str(manifest),
        "files": _manifest_line_count(manifest),
        "runtime_entry": str(runtime_entry),
        "runtime_entry_exists": entry_ok,
        "errors": errors,
    }
    if manifest_sha is not None:
        payload["manifest_sha256"] = manifest_sha
    _emit(payload)
    return 0 if ok else 1


def _pi_version(pi_bin: str) -> tuple[str | None, str]:
    try:
        proc = subprocess.run(
            [pi_bin, "--version"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=NODE_VERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if proc.returncode != 0:
        return None, f"exit_code={proc.returncode}"
    output = (proc.stdout or "").strip()
    return (output, "") if output else (None, "empty version output")


def _cmd_fingerprint(args: argparse.Namespace) -> int:
    environment = config.load_environment(args.config) if args.config else {"pi":{"runtime":DEFAULT_RUNTIME_REL}}
    root = Path(args.root).expanduser().resolve() if args.root else repo_root()
    try:
        selection = select_runtime(
            explicit=args.pi_bin, environment=environment, root=root
        )
    except AgentRuntimeError as exc:
        _emit({"ok": False, "error": {"code": exc.code, "message": exc.message}})
        return 1
    if selection.bin is None:
        _emit(
            {
                "ok": False,
                "source": selection.source,
                "bin": "",
                "error": {
                    "code": ERROR_BIN_MISSING,
                    "message": "pi executable not found on PATH",
                },
            }
        )
        return 1
    bin_path = str(Path(os.path.abspath(str(Path(selection.bin).expanduser()))))
    if not Path(bin_path).is_file() or not os.access(bin_path, os.X_OK):
        _emit(
            {
                "ok": False,
                "source": selection.source,
                "bin": bin_path,
                "error": {
                    "code": ERROR_BIN_MISSING,
                    "message": f"pi executable not found or not runnable: {bin_path}",
                },
            }
        )
        return 1
    version, version_error = _pi_version(bin_path)
    if version is None:
        _emit(
            {
                "ok": False,
                "source": selection.source,
                "bin": bin_path,
                "error": {
                    "code": ERROR_VERSION_FAILED,
                    "message": f"pi --version failed: {version_error}",
                },
            }
        )
        return 1
    payload = runtime_fingerprint(
        selection,
        bin_path=bin_path,
        version=version,
        environment=environment,
        root=root,
    )
    payload["ok"] = True
    payload["configured"] = selection.configured
    payload["manifest"] = str(manifest_path(environment, root))
    _emit(payload)
    return 0


def _cmd_smoke(args: argparse.Namespace) -> int:
    result = rpc_smoke(
        args.pi_bin,
        args.ext or (),
        timeout=args.timeout,
        provider=args.provider,
        model=args.model,
    )
    _emit(result)
    return 0 if result.get("ok") else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m pi_factory.agent_runtime",
        description="仓库内 agent 运行时：清单校验 / 指纹 / RPC 冒烟。",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    verify = subparsers.add_parser("verify", help="校验 agent/MANIFEST.sha256")
    verify.add_argument("--root", default=None, help="仓库根；默认当前仓库")
    verify.add_argument(
        "--manifest",
        default=None,
        help="清单路径；相对路径按 --root 解析，默认 agent/MANIFEST.sha256",
    )
    verify.set_defaults(handler=_cmd_verify)

    fingerprint = subparsers.add_parser("fingerprint", help="打印当前运行时定位与指纹")
    fingerprint.add_argument("--root", default=None, help="仓库根；默认当前仓库")
    fingerprint.add_argument("--config", type=Path, default=None, help="可选的运行时描述文件，默认使用仓库 bin/pi")
    fingerprint.add_argument("--pi-bin", type=Path, default=None, help="显式 pi 可执行文件")
    fingerprint.set_defaults(handler=_cmd_fingerprint)

    smoke = subparsers.add_parser("smoke", help="RPC 冒烟（不调用模型）")
    smoke.add_argument("--pi-bin", required=True, help="pi 入口（绝对路径或可解析路径）")
    smoke.add_argument(
        "-e",
        "--ext",
        action="append",
        required=True,
        default=[],
        help="扩展入口，可重复（至少一个；默认期望命令来自 web-search/image-gen 扩展）",
    )
    smoke.add_argument("--timeout", type=float, default=90.0, help="超时秒数；默认 90")
    smoke.add_argument("--provider", default="openrouter", help="provider；默认 openrouter")
    smoke.add_argument(
        "--model", default="~deepseek/deepseek-flash-latest", help="model；默认 ~deepseek/deepseek-flash-latest"
    )
    smoke.set_defaults(handler=_cmd_smoke)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except AgentRuntimeError as exc:
        _emit({"ok": False, "error": {"code": exc.code, "message": exc.message}})
        return 1
    except Exception as exc:  # noqa: BLE001 - CLI 残差兜底：机器 JSON，不 traceback 直穿
        _emit({"ok": False, "error": {"code": "AGENT_RUNTIME_INTERNAL_ERROR", "message": f"{type(exc).__name__}: {exc}"}})
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
