"""创游素材库。所有作品共享素材，按摘要复用文件并独立记录使用来源。"""

import fcntl
import hashlib
import json
import math
import tempfile
import mimetypes
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pi_factory import sound_edit, studio_config, asset_storage

KINDS = {
    **dict.fromkeys(("webp", "png", "jpg", "jpeg", "gif", "avif", "svg"), "image"),
    **dict.fromkeys(("mp3", "ogg", "m4a"), "music"),
    "wav": "effect",
    "mp4": "video",
    **dict.fromkeys(("ttf", "otf", "woff", "woff2", "atlas", "bin", "json"), "resource"),
}
LABELS = {"music": "配乐", "effect": "音效", "image": "图片", "video": "视频", "resource": "工程资源"}
GROUPS = [
    "轻松 轻快 欢快 快乐 开心 欢乐 lively cheerful upbeat",
    "平静 放松 治愈 舒缓 柔和 安静 舒适 relaxing calm soft",
    "紧张 紧迫 危险 战斗 激烈 tense danger combat",
    "胜利 奖励 成功 通关 获得 过关 win reward victory",
    "界面 点击 点按 触摸 按钮 确认 菜单 click tap button ui",
    "水滴 气泡 泡泡 水泡 水珠 bubble water drop",
    "碰撞 撞击 敲击 落地 冲击 打击 impact hit",
    "消除 爆破 破裂 爆裂 破碎 pop burst break",
    "环境 自然 氛围 背景 ambient ambience background",
    "循环 循环播放 无缝 loop looping seamless",
    "配乐 音乐 旋律 乐曲 soundtrack music bgm",
    "音效 声效 短音 反馈 sound effect sfx",
    "竖屏 竖向 竖版 portrait",
    "横屏 横向 横版 landscape",
    "卡通 童趣 可爱 cartoon cute",
    "跳跃 起跳 弹跳 弹起 bounce jump",
    "海洋 海浪 大海 海面 ocean sea wave",
]


def features(text):
    text = text.lower()
    tokens = set(re.findall(r"[a-z0-9]+", text))
    for part in re.findall(r"[\u3400-\u9fff]+", text):
        tokens.update(part[i : i + 2] for i in range(len(part) - 1))
    concepts = {
        str(i)
        for i, group in enumerate(GROUPS)
        if any(word in tokens or (not word.isascii() and word in text) for word in group.split())
    }
    return tokens, concepts


def relevance(query, words, text):
    if not query:
        return 1
    tags, concepts = features(text)

    def score(a, b):
        return len(a & b) / math.sqrt(max(1, len(a) * len(b)))

    return (
        (2 if query.lower() in text.lower() else 0)
        + score(tags, words[0])
        + 1.4 * score(concepts, words[1])
    )


class Meta(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=96)
    tags: str = Field(default="", max_length=240)
    description: str = Field(default="", max_length=600)
    revision: int = Field(ge=1)


class Derive(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=96)
    edit: sound_edit.Edit


class SelectedAsset(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    revision: int = Field(ge=1)


class Removal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    items: list[SelectedAsset] = Field(min_length=1, max_length=100)
    confirmed: bool


def location():
    db = studio_config.deployment().database.resolve()
    return db.parent / "assets" / db.stem


def digest(data):
    return hashlib.sha256(data).hexdigest()


def project_key(root, project):
    if not re.fullmatch("[0-9a-f]{32}", project):
        raise ValueError("无效作品")
    return digest(str(root.resolve()).encode())[:16] + "-" + project


class Library:
    def __init__(self, folder, *, exclude_task=None):
        self.exclude_task = exclude_task
        self.excluded = set()
        self.folder = Path(folder).resolve()
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.db() as db:
            asset_storage.initialize(db)
            db.executescript("""
            CREATE TABLE IF NOT EXISTS assets (
              id TEXT PRIMARY KEY, project TEXT, task TEXT, kind TEXT, ext TEXT, sha TEXT,
              size INTEGER, model TEXT, title TEXT, tags TEXT, description TEXT, scope TEXT,
              metadata TEXT, parents TEXT, params TEXT, created REAL, revision INTEGER DEFAULT 1,
              UNIQUE(project,kind,sha,parents,params));
            CREATE TABLE IF NOT EXISTS uses (
              asset TEXT, project TEXT, task TEXT, action TEXT, created REAL,
              PRIMARY KEY(asset,project,task,action));
            CREATE TABLE IF NOT EXISTS decisions (
              asset TEXT, manager TEXT, scope TEXT, confirmed INTEGER, created REAL);
            CREATE TABLE IF NOT EXISTS removed_digests (
              sha TEXT PRIMARY KEY, manager TEXT NOT NULL, removed REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS use_asset ON uses(asset);
            CREATE INDEX IF NOT EXISTS asset_digest ON assets(sha);
            UPDATE assets SET scope='public', revision=revision+1 WHERE scope!='public';
            """)
            if exclude_task:
                # 仅隔离本次正式开发的原型。去重入库的文件也按实际使用记录排除。
                self.excluded = {row[0] for row in db.execute("""
                    SELECT sha FROM assets WHERE task=? OR id IN
                    (SELECT asset FROM uses WHERE task=?)""", (exclude_task, exclude_task))}

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.folder / "index.sqlite3", timeout=8)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def read(self, row):
        return asset_storage.read(self, row)

    def response(self, row):
        from fastapi import Response

        media = mimetypes.guess_type("file." + row["ext"])[0] or "application/octet-stream"
        return Response(self.read(row), media_type=media, headers={"Content-Disposition": "attachment"})

    @contextmanager
    def mutation(self, sha):
        # 后台和独立工具进程共用。按摘要分组互斥，OSS 等待期间不占用 SQLite 写锁。
        if not re.fullmatch("[a-f0-9]{64}", sha):
            raise ValueError("无效素材摘要")
        with (self.folder / (".asset-" + sha[0] + ".lock")).open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def add(self, data, ext, project, task, model, title="", tags="", parents=(), params=None, kind=None, *, historical=False):
        if ext not in KINDS or not data or (kind and kind not in LABELS):
            raise ValueError("素材为空或类型不支持")
        sha = digest(data)
        with self.mutation(sha):
            if historical:
                with self.db() as db:
                    if db.execute("SELECT 1 FROM removed_digests WHERE sha=?", (sha,)).fetchone():
                        return None
            return self._add(sha, data, ext, project, task, model, title, tags, parents, params, kind or KINDS[ext])

    def _add(self, sha, data, ext, project, task, model, title, tags, parents, params, kind):
        parents = json.dumps(parents)
        params = json.dumps(params or {}, sort_keys=True, ensure_ascii=False)
        values = (kind, sha, parents, params)
        lookup = "SELECT id FROM assets WHERE kind=? AND sha=? AND parents=? AND params=? ORDER BY created,id LIMIT 1"
        with self.db() as db:
            old = db.execute(lookup, values).fetchone()
            if old:
                self.read(self.get(old[0]))
                return old[0]
        metadata = {}
        if ext == "svg":
            from pi_factory.asset_capture import validate_svg

            validate_svg(data)
        elif kind in sound_edit.AUDIO:
            metadata = sound_edit.analyze(data, ext)
            if metadata["silent"]:
                tags += " 静音"
            tags = (
                tags
                + " "
                + ("短促" if metadata["duration"] < 0.5 else "")
                + (" 轻柔" if metadata["rms"] < -25 else "")
            )[:240].strip()
        elif kind == "image":
            from PIL import Image
            from io import BytesIO

            with Image.open(BytesIO(data), formats=[{"jpg": "JPEG"}.get(ext, ext.upper())]) as im:
                metadata = dict(width=im.width, height=im.height)
                im.verify()
                tags = (
                    tags
                    + " "
                    + ("竖版" if im.height > im.width else "横版" if im.width > im.height else "方形")
                )[:240]
        elif kind == "video":
            from pi_factory.studio_image import check_video

            check_video(data, allow_sound=True)
        asset_storage.write(self, kind, sha, ext, data)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute(lookup, values).fetchone()
            if prior:
                return prior[0]
            db.execute(
                """INSERT OR IGNORE INTO assets VALUES
                (?,?,?,?,?,?,?,?,?,?,?,'public',?,?,?,?,1)""",
                (
                    uuid.uuid4().hex,
                    project,
                    task,
                    kind,
                    ext,
                    sha,
                    len(data),
                    model,
                    title.strip()[:96] or LABELS[kind] + " · " + sha[:8],
                    tags,
                    "",
                    json.dumps(metadata),
                    parents,
                    params,
                    time.time(),
                ),
            )
            key = db.execute(lookup, values).fetchone()[0]
        with self.db() as db:
            if not db.execute("SELECT 1 FROM assets WHERE id=? AND sha=?", (key, sha)).fetchone():
                raise studio_config.SaveMismatch
        return key

    def get(self, key, project=None):
        with self.db() as db:
            row = db.execute("SELECT * FROM assets WHERE id=?", (key,)).fetchone()
            if not row:
                raise ValueError("素材不存在")
            if row["sha"] in self.excluded:
                raise ValueError("原型素材仅供验收对照，请选择其他素材")
            item = dict(row)
            for k in ("metadata", "params", "parents"):
                item[k] = json.loads(row[k])
            if project is None:
                name = asset_storage.name_for(item)
                target = asset_storage.target_for(self, name)
                item["backend"] = target.backend
                if target.backend == "oss":
                    item["object_key"] = target.key_for(name)
                item["history"] = [
                    dict(r)
                    for r in db.execute(
                        "SELECT * FROM uses WHERE asset=? ORDER BY created DESC LIMIT 100", (key,)
                    )
                ]
                item["decisions"] = [
                    dict(r)
                    for r in db.execute(
                        "SELECT * FROM decisions WHERE asset=? ORDER BY created DESC LIMIT 10", (key,)
                    )
                ]
            return item

    def search(self, query="", kind="", project=None, offset=0, size=20):
        query = query.strip()
        words = features(query)
        ranked = []
        with self.db() as db:
            rows = db.execute(
                """SELECT id,project,kind,scope,title,tags,description,model,size,ext,created,sha,revision,
                    json_extract(metadata,'$.duration') AS duration,
                    COALESCE((SELECT json_extract(target,'$.backend') FROM storage_objects WHERE name=a.kind||'/'||a.sha||'.'||a.ext),'local') AS backend,
                    (SELECT count(*) FROM uses u WHERE u.asset=a.id AND action='导入') AS uses
                    FROM assets a WHERE (?='' OR kind=?)""",
                (kind, kind),
            )
            for row in rows:
                if row["sha"] in self.excluded:
                    continue
                text = " ".join(
                    [row["title"], row["tags"], row["description"], LABELS[row["kind"]], row["model"]]
                )
                score = relevance(query, words, text)
                if project is None and query.startswith("#"):
                    score = 1 if row["sha"].startswith(query[1:].lower()) else 0
                if score:
                    item = dict(row)
                    fingerprint = item.pop("sha")[:10]
                    if project is not None:
                        item.pop("project")
                        item.pop("revision")
                    else:
                        item["fingerprint"] = fingerprint
                    ranked.append((score, row["created"], item))
        ranked.sort(key=lambda x: x[:2], reverse=True)
        return dict(total=len(ranked), items=[r[2] for r in ranked[offset : offset + size]])

    def remove(self, body, manager):
        requested = {item.id: item.revision for item in body.items}
        if not body.confirmed or len(requested) != len(body.items):
            raise ValueError("请确认删除且不要重复选择素材")
        deleted, failed = [], []
        pending = set(requested)
        while pending:
            key = pending.pop()
            group = {key}
            try:
                with self.db() as db:
                    row = db.execute("SELECT * FROM assets WHERE id=?", (key,)).fetchone()
                if not row:
                    raise ValueError("素材已不存在，请刷新")
                with self.mutation(row["sha"]):
                    # 一个物理文件可以对应不同剪辑来源，只有所有引用都被确认才允许删除。
                    with self.db() as db:
                        refs = dict(db.execute(
                            "SELECT id,revision FROM assets WHERE kind=? AND sha=? AND ext=?",
                            (row["kind"], row["sha"], row["ext"]),
                        ))
                    if key not in refs:
                        raise ValueError("素材已不存在，请刷新")
                    group = refs.keys() & requested.keys()
                    pending.difference_update(group)
                    if group != refs.keys():
                        raise ValueError("文件由多条素材共用，请同时选择相同内容编号的全部记录")
                    if any(requested[k] != rev for k, rev in refs.items()):
                        raise ValueError("素材已修改，请刷新后重新选择")
                    name = asset_storage.name_for(row)
                    asset_storage.remove(self, row)
                    with self.db() as db:
                        keys = [(k,) for k in group]
                        db.executemany("DELETE FROM uses WHERE asset=?", keys)
                        db.executemany("DELETE FROM decisions WHERE asset=?", keys)
                        db.executemany("DELETE FROM assets WHERE id=?", keys)
                        db.execute("DELETE FROM storage_objects WHERE name=?", (name,))
                        db.execute("INSERT OR REPLACE INTO removed_digests VALUES(?,?,?)",
                                   (row["sha"], manager, time.time()))
                    with self.db() as db:
                        if db.execute("SELECT 1 FROM storage_objects WHERE name=?", (name,)).fetchone() or any(
                            db.execute("SELECT 1 FROM assets WHERE id=?", (k,)).fetchone() for k in group
                        ):
                            raise studio_config.SaveMismatch
                    deleted.extend(group)
            except (sqlite3.Error, studio_config.SaveMismatch, OSError):
                failed.extend(dict(id=k, reason="删除结果未确认，请刷新并核对存储后重试") for k in group)
            except ValidationError:
                failed.extend(dict(id=k, reason="素材存储记录异常") for k in group)
            except ValueError as exc:
                failed.extend(dict(id=k, reason=str(exc)) for k in group)
        return {"deleted": deleted, "failed": failed}

    def update(self, key, body, manager):
        with self.mutation(self.get(key)["sha"]), self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM assets WHERE id=?", (key,)).fetchone()
            if not old or old["revision"] != body.revision:
                raise ValueError("素材已变更，请刷新后重试")
            db.execute(
                "UPDATE assets SET title=?,tags=?,description=?,revision=revision+1 WHERE id=?",
                (body.title, body.tags, body.description, key),
            )
            db.execute("INSERT INTO decisions VALUES (?,?,?,?,?)", (key, manager, "edit", 0, time.time()))
        saved = self.get(key)
        if any(saved[k] != getattr(body, k) for k in ("title", "tags", "description")):
            raise studio_config.SaveMismatch
        return saved

    def record(self, key, project, task, action):
        with self.db() as db:
            db.execute(
                "INSERT OR IGNORE INTO uses SELECT id,?,?,?,? FROM assets WHERE id=?",
                (project, task, action, time.time(), key)
            )

    def derive(self, key, body, project=None, task=None):
        item = self.get(key, project)
        if item["kind"] not in sound_edit.AUDIO:
            raise ValueError("只能剪辑音乐和音效")
        parents = [key]
        second = None
        if body.edit.mix:
            mix = self.get(body.edit.mix, project)
            if mix["kind"] not in sound_edit.AUDIO:
                raise ValueError("请选择音频混音")
            second = mix
            parents.append(mix["id"])
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / ("source." + item["ext"])
            source.write_bytes(self.read(item))
            bed = None
            if second:
                bed = Path(tmp) / ("second." + second["ext"])
                bed.write_bytes(self.read(second))
            data = sound_edit.render(source, item["metadata"]["duration"], body.edit, bed)
        target = project or item["project"]
        origin_task = task or item["task"]
        result = self.add(
            data,
            "mp3",
            target,
            origin_task,
            "local/edit",
            body.title,
            item["tags"],
            parents,
            body.edit.model_dump(),
            item["kind"],
        )
        for parent in parents:
            self.record(parent, target, origin_task, "剪辑")
        return self.get(result, project)


def archive_history(root, library):
    from pi_factory.asset_capture import history

    return history(root, library)
