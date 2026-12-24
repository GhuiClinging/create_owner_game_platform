"""pi_factory 测试包。"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# 测试隔离：pytest 由 tests/conftest.py 设置；unittest discover 不加载 conftest，
# 这里在包导入时提供同一个仓库外临时路径，避免任何测试读取真实 ~/.linkcat/credentials.json。
_credentials_dir = tempfile.TemporaryDirectory(prefix="pi-tests-credentials-")
os.environ["LINKCAT_CREDENTIALS_FILE"] = str(
    Path(_credentials_dir.name) / "credentials.json"
)
