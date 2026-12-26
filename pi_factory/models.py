"""读取内置 pi 模型表和按需启用的 OpenRouter 公开媒体目录。"""

import json
import os
import re
import ssl
import subprocess
import tempfile
import time
from functools import lru_cache
from pathlib import Path
from urllib.request import urlopen

from pi_factory import credentials, deployment
from pi_factory.studio_config import ROOT

# 供应商 id 对应 pi --provider。仅允许已接入的模型系列，保留完整路由区分不同渠道。
PROVIDERS = {
    "openrouter": ("OpenRouter", "OPENROUTER_API_KEY", ("deepseek/deepseek-", "openai/gpt-")),
    "deepseek": ("DeepSeek 官方", "DEEPSEEK_API_KEY", ("deepseek-",)),
    "openai": ("OpenAI 官方", "OPENAI_API_KEY", ("gpt-",)),
}

# 仅固定已经适配的模型 ID。具体构图、清晰度和片长读取渠道目录。
IMAGE_MODELS = {
    "openrouter/minimax/minimax-h3-image-highspeed": "MiniMax H3 Image Highspeed",
    "openrouter/minimax/minimax-h3-image": "MiniMax H3 Image",
    "openrouter/bytedance-seed/seedream-4.5": "Seedream 4.5",
    "openrouter/bytedance-seed/seedream-5-5": "Seedream 5.5",
    "openrouter/google/gemini-nano-banana-2.1": "Google Nano Banana 2.1",
}
MUSIC_MODELS = {
    "openrouter/google/lyria-3-clip-preview": "Google Lyria 3 Clip Preview",
    "openrouter/google/lyria-3-pro-preview": "Google Lyria 3 Pro Preview",
    "openrouter/google/lyria-4": "Google Lyria 4",
}
VIDEO_MODELS = {
    "openrouter/bytedance/seedance-2.6": "Seedance 2.6",
    "openrouter/bytedance/seedance-2.6-flash": "Seedance 2.6 Flash",
    "openrouter/bytedance/seedance-2.0": "Seedance 2.0",
    "openrouter/google/veo-3.1": "Google Veo 3.1",
    "openrouter/google/veo-3.1-fast": "Google Veo 3.1 Fast",
    "openrouter/minimax/hailuo-3": "MiniMax Hailuo 3",
}


def media_key():
    key = _key("openrouter")
    if not key:
        raise ValueError("图片、视频和音乐生成需要配置 OPENROUTER_API_KEY 并重启创游")
    return key


@lru_cache(maxsize=4)
def media_catalog(kind, bucket):
    """只读公开目录。Python.org 的 macOS 安装可能没有自带 CA 链。"""
    context = ssl.create_default_context()
    if not context.get_ca_certs() and Path("/etc/ssl/cert.pem").is_file():
        context.load_verify_locations("/etc/ssl/cert.pem")
    url = f"https://openrouter.ai/api/v1/{kind}/models"
    with urlopen(url, context=context, timeout=10) as res:
        return {"openrouter/" + entry["id"]: entry for entry in json.load(res)["data"]}


def media_options(settings, kind):
    video = kind == "videos"
    routes = settings.video_models if video else settings.image_models
    allowed = VIDEO_MODELS if video else IMAGE_MODELS
    if not routes:
        return []
    try:
        entries = media_catalog(kind, int(time.monotonic() // 900))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("无法读取 OpenRouter 媒体模型目录，请检查连接后重试") from exc
    options = []
    for route in routes:
        model = entries.get(route)
        if route not in allowed or not model:
            if options:
                continue
            raise ValueError("媒体模型已下架或未适配，请在管理后台重新选择")
        if video:
            ratios = model.get("supported_aspect_ratios")
            levels = model.get("supported_resolutions")
            durations = [
                s
                for s in model.get("supported_durations") or []
                if type(s) is int and 0 < s <= settings.video_max_seconds
            ]
            if (
                not durations
                or model.get("generate_audio") is not True
                or set(model.get("required_input_modalities") or []) - {"text"}
            ):
                if options:
                    continue
                raise ValueError("视频模型不支持当前时长上限、无声模式或需要其他输入，请调整视频设置")
            extra = dict(durations=durations, audio=model.get("generate_audio") is True)
        else:
            params = model.get("supported_parameters") or {}
            ratios = params.get("aspect_ratio", {}).get("values")
            levels = [
                v
                for v in params.get("resolution", {}).get("values", [])
                if re.fullmatch(r"[0-9]+(?:[.][0-9]+)?K", v)
                and float(v[:-1]) <= int(settings.image_max_resolution[0])
            ]
            extra = dict(exact=bool(params.get("size")))
        ratios = [r for r in ratios or [] if re.fullmatch(r"\d+(?:\.\d+)?:\d+(?:\.\d+)?", r)]
        if not ratios or not levels:
            if options:
                continue
            raise ValueError("所选媒体模型没有可用规格，请检查分辨率上限或切换模型")
        options.append(dict(model=route, ratios=ratios, levels=levels, **extra))
    return options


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
