"""共享路径及只读的历史费用导入配置。创游运行配置由 studio_config 管理。"""

import json
import re
from collections.abc import Mapping
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def validate_task_id(task_id: object) -> str:
    if not isinstance(task_id, str) or not re.fullmatch("[a-z0-9]+", task_id):
        raise ValueError(f"task id must be a single lowercase alphanumeric directory name: {task_id!r}")
    return task_id


def load_environment(path=None):
    """仅在维护命令显式传入历史文件时读取。"""
    if path is None:
        return {}
    return json.loads(Path(path).read_bytes())


def resolve_output_root(environment: object, override: Path | str | None = None) -> Path:
    """解析输出根：``--output-dir`` 优先，其次 ``environment['workspace']['output']``。

    校验层共用实现；只接受绝对路径，相对路径直接拒绝（错误信息指向来源，不做静默归一）；
    非法 → ``ValueError``。
    """
    if override is not None:
        root = Path(override)
        if not root.is_absolute():
            raise ValueError(f"--output-dir must be an absolute path: {override}")
        return root
    workspace = environment.get("workspace") if isinstance(environment, Mapping) else None
    value = workspace.get("output") if isinstance(workspace, Mapping) else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("environment 'workspace.output' must be a non-empty string")
    root = Path(value)
    if not root.is_absolute():
        raise ValueError(f"environment 'workspace.output' must be an absolute path: {value!r}")
    return root
