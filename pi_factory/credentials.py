"""兼容已有本机 OpenRouter 凭据。

- 凭据文件固定在仓库外：``~/.linkcat/credentials.json``；目录 ``0700``、文件 ``0600``；
- 原子写、不生成 ``.bak``；不读取回显、不写入日志/证据/通知/argv；
- 只保存 ``OPENROUTER_API_KEY``。
- 本模块的异常与返回值只带路径/原因/凭据名，**绝不包含密钥值**。
"""

from __future__ import annotations

import json
import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, MutableMapping

OPENROUTER = "openrouter_api_key"
ENV_VARS: dict[str, str] = {OPENROUTER: "OPENROUTER_API_KEY"}
KNOWN_CREDENTIALS = frozenset(ENV_VARS)
ENV_PATH_OVERRIDE = "LINKCAT_CREDENTIALS_FILE"

CREDENTIALS_DIR_NAME = ".linkcat"
CREDENTIALS_FILE_NAME = "credentials.json"
FILE_VERSION = 1
MAX_FILE_BYTES = 64 * 1024
MIN_SECRET_LENGTH = 8
MAX_SECRET_LENGTH = 512


class CredentialsError(ValueError):
    """凭据文件/值错误；``str()`` 只含路径与原因，绝不含密钥值。"""

    def __init__(self, message: str, *, path: Path | None = None) -> None:
        self.path = path
        super().__init__(f"{path}: {message}" if path is not None else message)


@dataclass(frozen=True)
class CredentialState:
    """某个凭据的当前状态（值本身不在这里）。"""

    name: str
    present: bool
    source: str  # "env" | "stored" | "none"（控制台另加会话级 "entered"）
    path: Path
    error: str | None = None
    warning: str | None = None


@dataclass(frozen=True)
class SaveResult:
    path: Path
    rebuilt: bool = False
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ApplyResult:
    applied: tuple[str, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class CredentialActionResult:
    """控制台回调结果（供对话框显示；message 不含密钥值）。"""

    ok: bool
    message: str | None = None


# --------------------------------------------------------------------------- #
# 路径与文件
# --------------------------------------------------------------------------- #


def default_path(*, home: Path | str | None = None) -> Path:
    """默认凭据文件路径；``LINKCAT_CREDENTIALS_FILE`` 可覆盖（必须是绝对路径）。"""
    raw = os.environ.get(ENV_PATH_OVERRIDE, "").strip()
    if raw:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            raise CredentialsError(
                f"{ENV_PATH_OVERRIDE} must be an absolute path", path=path
            )
        return path
    try:
        base = Path(home).expanduser() if home is not None else Path.home()
    except RuntimeError as exc:  # HOME 不可解析
        raise CredentialsError(f"cannot resolve home directory: {exc}") from None
    return base / CREDENTIALS_DIR_NAME / CREDENTIALS_FILE_NAME


def _resolve(path: Path | str | None) -> Path:
    return Path(path).expanduser() if path is not None else default_path()


def _validate_name(name: str) -> None:
    if name not in ENV_VARS:
        raise CredentialsError(f"unknown credential: {name!r}")


def _check_readable(path: Path) -> bool:
    """存在性 + 文件类型/大小检查；不存在返回 False。"""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise CredentialsError(
            f"cannot stat credentials file: {type(exc).__name__}", path=path
        ) from None
    if stat.S_ISLNK(info.st_mode):
        raise CredentialsError("credentials file must not be a symlink", path=path)
    if not stat.S_ISREG(info.st_mode):
        raise CredentialsError("credentials path must be a regular file", path=path)
    if info.st_size > MAX_FILE_BYTES:
        raise CredentialsError(
            f"credentials file is larger than {MAX_FILE_BYTES} bytes", path=path
        )
    return True


def _permission_warning(path: Path) -> str | None:
    """权限过宽时返回一条不含值的警告。

    读取路径（``load`` / ``state`` / ``apply_to_environ``）**只报告、不修改**文件，
    以满足 preflight / bootstrap plan / probe 的只读契约；真正收紧发生在 ``save``
    的原子写（新文件固定 0600）。
    """
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError as exc:
        return f"凭据文件权限无法读取：{path}（{type(exc).__name__}）"
    if mode & 0o077:
        return f"凭据文件权限为 {mode:04o}，应收紧为 0600（保存时会重写为 0600）：{path}"
    return None


def _read_payload(path: Path) -> tuple[dict, bool]:
    """读取原始 payload；损坏/结构不对返回空 payload 并标记 rebuilt。"""
    if not _check_readable(path):
        return {"version": FILE_VERSION, "credentials": {}}, False
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return {"version": FILE_VERSION, "credentials": {}}, True
    except OSError as exc:
        raise CredentialsError(
            f"cannot read credentials file: {type(exc).__name__}", path=path
        ) from None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return {"version": FILE_VERSION, "credentials": {}}, True
    if not isinstance(payload, dict):
        return {"version": FILE_VERSION, "credentials": {}}, True
    version = payload.get("version", FILE_VERSION)
    if isinstance(version, int) and version > FILE_VERSION:
        raise CredentialsError(
            f"unsupported credentials version: {version}", path=path
        )
    if version != FILE_VERSION:
        return {"version": FILE_VERSION, "credentials": {}}, True
    credentials = payload.get("credentials")
    if not isinstance(credentials, dict):
        return {"version": FILE_VERSION, "credentials": {}}, True
    return payload, False


def _write_atomic(target: Path, payload: Mapping[str, object]) -> None:
    parent = target.parent
    existed = parent.exists()
    try:
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # 只收紧我们自己的目录（默认 .linkcat 或本次新建）；不要 chmod 用户已有的任意目录
        # （例如 LINKCAT_CREDENTIALS_FILE 指向 ~ 下的文件时，绝不能把 HOME 改成 0700）。
        if not existed or parent.name == CREDENTIALS_DIR_NAME:
            os.chmod(parent, 0o700)
    except OSError as exc:
        raise CredentialsError(
            f"cannot create credentials directory: {type(exc).__name__}", path=parent
        ) from None

    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=str(parent),
            prefix=f".{target.name}.tmp-",
            delete=False,
        ) as handle:
            tmp_name = handle.name
            os.chmod(tmp_name, 0o600)
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
        os.chmod(target, 0o600)
    except OSError as exc:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise CredentialsError(
            f"cannot write credentials file: {type(exc).__name__}", path=target
        ) from None
    except BaseException:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


# --------------------------------------------------------------------------- #
# 读 / 写 / 删
# --------------------------------------------------------------------------- #


def load(path: Path | str | None = None) -> dict[str, str]:
    """读取已知凭据值；文件不存在返回空 dict；损坏抛 ``CredentialsError``。"""
    target = _resolve(path)
    if not _check_readable(target):
        return {}
    payload, rebuilt = _read_payload(target)
    if rebuilt:
        raise CredentialsError("credentials file is not valid JSON", path=target)
    raw = payload.get("credentials")
    assert isinstance(raw, dict)  # _read_payload 已保证
    result: dict[str, str] = {}
    for name in KNOWN_CREDENTIALS:
        value = raw.get(name)
        if value is None:
            continue
        if not isinstance(value, str):
            raise CredentialsError(f"credential {name!r} must be a string", path=target)
        value = value.strip()
        if value:
            result[name] = value
    return result


def read_value(name: str, path: Path | str | None = None) -> str | None:
    _validate_name(name)
    return load(path).get(name)


def validate_value(value: object) -> tuple[str, tuple[str, ...]]:
    """校验并归一化密钥；返回 (值, 警告)；错误信息不含值。"""
    if not isinstance(value, str):
        raise CredentialsError("credential value must be a string")
    normalized = value.strip()
    if not normalized:
        raise CredentialsError("credential value must not be empty")
    if any(ord(char) < 32 or ord(char) == 127 for char in normalized):
        raise CredentialsError("credential value must not contain control characters")
    if any(char.isspace() for char in normalized):
        raise CredentialsError("credential value must not contain whitespace")
    if not (MIN_SECRET_LENGTH <= len(normalized) <= MAX_SECRET_LENGTH):
        raise CredentialsError(
            f"credential value length must be {MIN_SECRET_LENGTH}-{MAX_SECRET_LENGTH}"
        )
    warnings: tuple[str, ...] = ()
    if not normalized.startswith("sk-or-"):
        warnings = ("OpenRouter key 通常以 sk-or- 开头；仍已保存",)
    return normalized, warnings


def save(name: str, value: str, path: Path | str | None = None) -> SaveResult:
    """保存一个凭据；空值等价于删除；损坏文件会被重建。"""
    _validate_name(name)
    target = _resolve(path)
    if isinstance(value, str) and not value.strip():
        delete(name, path=target)
        return SaveResult(target, rebuilt=False)

    normalized, warnings = validate_value(value)
    payload, rebuilt = _read_payload(target)
    credentials = payload.get("credentials")
    if not isinstance(credentials, dict):
        credentials = {}
    credentials[name] = normalized
    payload["version"] = FILE_VERSION
    payload["credentials"] = credentials
    _write_atomic(target, payload)
    if rebuilt:
        warnings = ("旧凭据文件不可解析，已重建",) + warnings
    return SaveResult(target, rebuilt=rebuilt, warnings=warnings)


def delete(name: str, path: Path | str | None = None) -> bool:
    """删除一个已知凭据；没有可删内容返回 False。"""
    _validate_name(name)
    target = _resolve(path)
    if not _check_readable(target):
        return False
    payload, rebuilt = _read_payload(target)
    if rebuilt:
        try:
            target.unlink()
        except OSError as exc:
            raise CredentialsError(
                f"cannot remove credentials file: {type(exc).__name__}", path=target
            ) from None
        return True
    credentials = payload.get("credentials")
    if not isinstance(credentials, dict) or name not in credentials:
        return False
    del credentials[name]
    remaining = [key for key in credentials if key != name]
    try:
        if not remaining:
            target.unlink()
        else:
            payload["version"] = FILE_VERSION
            payload["credentials"] = credentials
            _write_atomic(target, payload)
    except OSError as exc:
        raise CredentialsError(
            f"cannot update credentials file: {type(exc).__name__}", path=target
        ) from None
    return True


# --------------------------------------------------------------------------- #
# 状态与注入
# --------------------------------------------------------------------------- #


def env_present(name: str, environ: Mapping[str, str] | None = None) -> bool:
    """环境变量是否已设置（只判存在性，不返回值）。"""
    _validate_name(name)
    env = os.environ if environ is None else environ
    value = env.get(ENV_VARS[name], "")
    return bool(isinstance(value, str) and value.strip())


def state(
    name: str,
    *,
    environ: Mapping[str, str] | None = None,
    path: Path | str | None = None,
) -> CredentialState:
    """凭据状态；文件损坏时返回 ``present=False`` + ``error``，不抛异常。"""
    _validate_name(name)
    target = _resolve(path)
    if env_present(name, environ):
        return CredentialState(name, True, "env", target)
    warning = None
    try:
        if _check_readable(target):
            warning = _permission_warning(target)
        value = load(target).get(name)
    except CredentialsError as exc:
        return CredentialState(name, False, "none", target, str(exc), warning)
    if value:
        return CredentialState(name, True, "stored", target, None, warning)
    return CredentialState(name, False, "none", target, None, warning)


def apply_to_environ(
    environ: MutableMapping[str, str] | None = None,
    *,
    path: Path | str | None = None,
) -> ApplyResult:
    """为缺失的环境变量填入本地凭据；返回已填充的名字与不含值的警告。"""
    env = os.environ if environ is None else environ
    applied: list[str] = []
    warnings: list[str] = []
    target = _resolve(path)
    missing = [
        name for name, env_name in ENV_VARS.items() if not env.get(env_name, "").strip()
    ]
    if not missing:
        return ApplyResult((), ())
    try:
        if _check_readable(target):
            permission_warning = _permission_warning(target)
            if permission_warning:
                warnings.append(permission_warning)
    except CredentialsError:
        pass  # 交给下面的 load 生成统一错误
    for name, env_name in ENV_VARS.items():
        if env.get(env_name, "").strip():
            continue
        try:
            value = load(target).get(name)
        except CredentialsError as exc:
            warnings.append(str(exc))
            continue
        if value:
            env[env_name] = value
            applied.append(name)
    return ApplyResult(tuple(applied), tuple(warnings))
