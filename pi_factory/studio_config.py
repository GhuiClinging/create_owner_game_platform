"""首次从模板导入，此后只读写管理库。"""

import hashlib
import json
import os
import sqlite3
import tomllib
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pi_factory.deployment import deployment

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "config/studio.toml"
PI = {"pi": {"runtime": "bin/pi"}}
BUDGET_ERROR = "每稿时长上限和 Token 上限不能同时为 0"
DUPLICATE_ERROR = "主用和备用模型不能重复"
RESOLUTIONS = ("1K", "2K", "4K")
LISTENERS = {
    "xiaomi/mimo-v2.6-flash": "小米 MiMo-V2.6-Flash",
    "xiaomi/mimo-v2.6-pro": "小米 MiMo-V2.6-Pro",
    "qwen/qwen3.8-omni-flash": "Qwen3.8 Omni Flash",
    "openai/gpt-audio-mini": "GPT Audio Mini",
    "google/gemini-3.1-flash-lite": "Gemini 3.1 Flash Lite",
}


class SaveMismatch(Exception):
    """提交后的管理库记录与预期值不一致。"""


class ModelChoice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    # 旧管理库可能有已下架的模型，允许读取后改选。保存和执行时均核对本机目录。
    model: str = Field(
        pattern=r"^(openrouter/[a-zA-Z0-9_~.-]+|deepseek|openai)/[a-zA-Z0-9_.:-]+$", max_length=160
    )
    thinking: Literal["high", "max"]


class Settings(ModelChoice):
    fallbacks: list[ModelChoice] = Field(default_factory=list)
    image_models: list[str] = Field(default_factory=list)
    image_max_resolution: Literal["1K", "2K", "4K"] = "2K"
    music_models: list[str] = Field(default_factory=list)
    music_max_seconds: int = Field(default=120, ge=30, le=300)
    local_sfx: bool = True
    sfx_max_seconds: int = Field(default=5, ge=1, le=30)
    sound_design: bool = False
    audio_review_model: str = ""
    audio_review_fallback: str = ""
    project_mib: int = Field(default=48, ge=1, le=96)
    video_models: list[str] = Field(default_factory=list)
    video_max_seconds: int = Field(default=8, ge=1, le=120)
    max_seconds: int = Field(ge=0)
    max_tokens: int = Field(ge=0)
    command_seconds: int = Field(ge=1, le=86400)
    build_seconds: int = Field(ge=1, le=86400)
    test_seconds: int = Field(ge=1, le=86400)
    parallel_projects: int = Field(ge=1, le=16)
    supervisor: bool
    specialists: bool = False
    independent_qa: bool = True
    disabled_skills: list[str] = Field(max_length=100)
    enabled_uploads: list[str] = Field(default_factory=list, max_length=100)
    trial_skill: str = Field(default="",max_length=100)
    trial_arm: Literal["control","trial"] = "control"

    @model_validator(mode="after")
    def validate_limits(self):
        if any(m and m not in LISTENERS for m in (self.audio_review_model, self.audio_review_fallback)):
            raise ValueError("请选择支持音频输入的试听模型")
        if self.audio_review_fallback and (not self.audio_review_model or self.audio_review_fallback == self.audio_review_model):
            raise ValueError("请设置不同的主备试听模型")
        if not self.max_seconds and not self.max_tokens:
            raise ValueError(BUDGET_ERROR)
        models = [self.model] + [m.model for m in self.fallbacks]
        if len(set(models)) != len(models):
            raise ValueError(DUPLICATE_ERROR)
        return self


@contextmanager
def database():
    path = deployment().database
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        try:
            os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        except FileExistsError:
            pass
    db = sqlite3.connect(path, timeout=5)
    try:
        with db:
            yield db
    finally:
        db.close()


def stored_settings(payload):
    data = json.loads(payload)
    # 旧版角色覆盖仅在读历史库时丢弃，不接受客户端重新提交。
    if isinstance(data, dict):
        data.pop("role_models", None)
    return Settings.model_validate(data)


def load() -> Settings:
    with database() as db:
        db.execute("CREATE TABLE IF NOT EXISTS preferences (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        row = db.execute("SELECT data FROM preferences WHERE id=1").fetchone()
        if not row:
            seed = Settings.model_validate(tomllib.loads(PATH.read_text(encoding="utf-8")))
            db.execute("INSERT OR IGNORE INTO preferences VALUES (1,?)", (seed.model_dump_json(),))
            row = db.execute("SELECT data FROM preferences WHERE id=1").fetchone()
        return stored_settings(row[0])


def version(cfg):
    return hashlib.sha256(cfg.model_dump_json().encode()).hexdigest()


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: str = Field(pattern=r"^[a-f0-9]{64}$")
    settings: Settings


def update(change: Change):
    from pi_factory import skill_uploads
    from pi_factory.models import IMAGE_MODELS, MUSIC_MODELS, VIDEO_MODELS, catalog, media_key
    from pi_factory.studio_skills import SKILLS

    available = catalog()
    cfg = change.settings
    for item in [cfg, *cfg.fallbacks]:
        if item.thinking not in available.get(item.model, []):
            raise ValueError("模型或推理等级未适配")
    for routes, allowed in (
        (cfg.image_models, IMAGE_MODELS),
        (cfg.video_models, VIDEO_MODELS),
        (cfg.music_models, MUSIC_MODELS),
    ):
        if len(routes) > 2 or len(set(routes)) != len(routes) or not set(routes) <= allowed.keys():
            raise ValueError("请选择已适配的媒体模型，主备不能重复")
        if routes:
            media_key()
    if cfg.audio_review_model:
        media_key()
    if len({route.endswith("clip-preview") for route in cfg.music_models}) > 1:
        raise ValueError("短片段与长配乐不能互为备用")
    if cfg.music_models and cfg.music_max_seconds < 45 and not cfg.music_models[0].endswith("clip-preview"):
        raise ValueError("长配乐模型请设置至少 45 秒，短片段请选择 Lyria 3 Clip")
    if not set(change.settings.disabled_skills) <= SKILLS.keys():
        raise ValueError("技能不在目录内")
    enabled = change.settings.enabled_uploads
    if cfg.trial_skill and cfg.trial_skill not in SKILLS and not skill_uploads.documents([cfg.trial_skill]):
        raise ValueError("请选择目录中的试用 Skill")
    if enabled and len(skill_uploads.documents(enabled)) != len(enabled):
        raise ValueError("上传的 Skill 不存在或重复")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT data FROM preferences WHERE id=1").fetchone()
        current = stored_settings(row[0]) if row else None
        if current is None or version(current) != change.version:
            raise ValueError("配置已变更，请重新加载")
        # 旧页面没有这些字段，保留已保存的选择，避免意外开启或关闭额外付费能力。
        keep = (
            "specialists",
            "trial_skill",
            "trial_arm",
            "enabled_uploads",
            "independent_qa",
            "image_models",
            "image_max_resolution",
            "video_models",
            "video_max_seconds",
            "music_models",
            "music_max_seconds",
            "local_sfx",
            "sfx_max_seconds",
            "sound_design",
            "audio_review_model",
            "audio_review_fallback",
            "project_mib",
        )
        settings = cfg.model_copy(
            update={k: getattr(current, k) for k in keep if k not in cfg.model_fields_set}
        )
        if settings.audio_review_model != current.audio_review_model and "audio_review_fallback" not in cfg.model_fields_set:
            settings.audio_review_fallback = ""
        settings = Settings.model_validate(settings.model_dump())
        payload = settings.model_dump_json()
        db.execute("UPDATE preferences SET data=? WHERE id=1", (payload,))
    # 提交后另开连接核对。不能调用 load()，记录丢失时它会自动补入默认设置。
    with database() as db:
        saved = db.execute("SELECT data FROM preferences WHERE id=1").fetchone()
    if saved != (payload,):
        raise SaveMismatch
    return Settings.model_validate_json(saved[0])
