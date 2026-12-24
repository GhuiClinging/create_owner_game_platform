"""pytest 级隔离：D34 凭据文件绝不读取真实 ``~/.linkcat/credentials.json``。

unittest 运行不加载 conftest；``tests/__init__.py`` 在包导入时用
``LINKCAT_CREDENTIALS_FILE`` 提供仓库外临时路径作为兜底。
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_credentials_file(tmp_path, monkeypatch):
    monkeypatch.setenv("LINKCAT_CREDENTIALS_FILE", str(tmp_path / "credentials.json"))


@pytest.fixture(autouse=True)
def deployment_config(tmp_path_factory, monkeypatch):
    from pi_factory import deployment

    tmp_path = tmp_path_factory.mktemp("deployment")
    env = tmp_path / "test.env"
    env.write_text(
        "WEB_PORT=8765\nADMIN_PORT=8766\nDATABASE_PATH="
        + str(tmp_path / "admin.sqlite3")
        + "\nADMIN_USERNAME=admin\nADMIN_PASSWORD=test-owner-only\n"
    )
    monkeypatch.setattr(deployment, "ENV", env)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    deployment.deployment.cache_clear()
    yield
    deployment.deployment.cache_clear()
