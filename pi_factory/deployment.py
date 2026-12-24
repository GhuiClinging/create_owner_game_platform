"""本机部署配置。只读取本项目根目录，敏感项不注入全局环境。"""

import os
import secrets
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"


def initialize():
    """第一次安装时生成本机密码，永不覆盖已有文件。"""
    if ENV.exists():
        return
    template = (ROOT / ".env.example").read_text(encoding="utf-8")
    data = template.replace("ADMIN_PASSWORD=\n", "ADMIN_PASSWORD=" + secrets.token_urlsafe(24) + "\n")
    try:
        fd = os.open(ENV, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(data)
    deployment.cache_clear()


class Deployment(BaseModel):
    WEB_PORT: int = Field(ge=0, le=65535)
    ADMIN_PORT: int = Field(ge=1, le=65535)
    DATABASE_PATH: str = Field(min_length=1)
    ADMIN_USERNAME: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,48}$")
    ADMIN_PASSWORD: SecretStr
    OPENROUTER_API_KEY: SecretStr = SecretStr("")
    DEEPSEEK_API_KEY: SecretStr = SecretStr("")
    OPENAI_API_KEY: SecretStr = SecretStr("")

    @property
    def database(self):
        return ROOT / Path(self.DATABASE_PATH).expanduser()


@lru_cache(maxsize=1)
def deployment():
    try:
        config = Deployment.model_validate(dotenv_values(ENV, interpolate=False))
        if not config.ADMIN_PASSWORD.get_secret_value().strip():
            raise ValueError
        return config
    except (OSError, ValueError):
        raise ValueError(
            "请检查项目根目录 .env，超级管理员密码不能为空，端口及数据库位置需有效"
        ) from None
