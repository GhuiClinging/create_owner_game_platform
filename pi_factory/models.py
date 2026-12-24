"""离线读取随本项目分发的 pi 模型表。不访问真实用户目录，不发起模型请求。"""

import json
import os
import re
import subprocess
import tempfile
from functools import lru_cache

from pi_factory import credentials, deployment
from pi_factory.studio_config import ROOT

# 供应商 id 对应 pi --provider。仅允许已接入的模型系列，保留完整路由区分不同渠道。
PROVIDERS = {
    "openrouter": ("OpenRouter", "OPENROUTER_API_KEY", ("deepseek/deepseek-", "openai/gpt-")),
    "deepseek": ("DeepSeek 官方", "DEEPSEEK_API_KEY", ("deepseek-",)),
    "openai": ("OpenAI 官方", "OPENAI_API_KEY", ("gpt-",)),
}


def _key(provider):
    _, variable, _ = PROVIDERS[provider]
    key = (
        getattr(deployment.deployment(), variable).get_secret_value().strip()
        or os.getenv(variable, "").strip()
    )
    if not key and provider == "openrouter":
        legacy = {}
        credentials.apply_to_environ(legacy)
        key = legacy.get(variable, "").strip()
    return key


def providers():
    """只返回配置状态，不返回密钥或片段。"""
    return {
        provider: {"name": name, "variable": variable, "configured": bool(_key(provider))}
        for provider, (name, variable, _) in PROVIDERS.items()
    }


def request_env(choice):
    if choice.thinking not in catalog().get(choice.model, []):
        raise ValueError("模型或推理等级未适配，请在管理后台重新选择供应商和模型")
    provider = choice.model.split("/", 1)[0]
    name, variable, _ = PROVIDERS[provider]
    key = _key(provider)
    if not key:
        raise ValueError(f"未配置 {name} 凭据，请在 .env 填写 {variable} 并重启")
    return {variable: key}


@lru_cache(maxsize=1)
def catalog():
    with tempfile.TemporaryDirectory() as cwd:
        env = {key: os.environ[key] for key in ("PATH", "PI_FACTORY_NODE") if key in os.environ}
        env.update(PI_OFFLINE="1", HOME=cwd, PI_CODING_AGENT_DIR=cwd)
        env.update({variable: "offline-catalog" for _, variable, _ in PROVIDERS.values()})
        proc = subprocess.run(
            [
                str(ROOT / "bin/pi"),
                "--mode",
                "rpc",
                "--no-extensions",
                "--no-context-files",
                "--no-skills",
                "--no-tools",
                "--no-session",
            ],
            env=env,
            cwd=cwd,
            input='{"type":"get_available_models"}\n',
            text=True,
            capture_output=True,
            timeout=15,
            check=True,
        )
    result = {}
    for line in proc.stdout.splitlines():
        event = json.loads(line)
        if event.get("command") != "get_available_models" or not event.get("success"):
            continue
        for entry in event["data"]["models"]:
            provider = entry.get("provider")
            if provider not in PROVIDERS or not entry.get("reasoning"):
                continue
            model = entry["id"]
            if "image" not in entry.get("input", []) or not model.startswith(PROVIDERS[provider][2]):
                continue
            if not re.fullmatch(r"(?:[\w.-]+/)?(?:gpt-\d|deepseek-)[\w.-]*", model):
                continue
            levels = [k for k in ("high", "max") if (entry.get("thinkingLevelMap") or {}).get(k)]
            if levels:
                result[provider + "/" + model] = levels
    if not result:
        raise ValueError("无法读取本地 pi 模型表")
    return dict(sorted(result.items()))
