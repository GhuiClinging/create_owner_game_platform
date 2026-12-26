"""创游本地服务。离线记录、方案讨论、授权制作和隔离试玩。"""
from __future__ import annotations

import errno
import fcntl
import json
import mimetypes
import re
import secrets
import shlex
import shutil
import socket
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from pi_factory import (
    artwork,
    asset_capture,
    asset_library,
    creation,
    game,
    game_preview,
    project_storage as objects,
    studio_runs,
)

WEB = Path(__file__).with_name("studio_web")
GENRES = {
    "益智": ["拼图", "消除", "数独", "解谜", "连线"],
    "棋牌": ["五子棋", "象棋", "纸牌", "斗地主", "麻将", "围棋", "翻牌配对"],
    "休闲解压": ["触感互动", "整理收纳", "涂色", "物理玩具"],
    "动作": ["跑酷", "跳跃", "躲避", "打砖块"],
    "模拟经营": ["种植", "烹饪", "店铺经营", "宠物养成"],
    "策略": ["塔防", "回合策略", "自走棋"],
    "音乐节奏": ["节拍点击", "节奏跳跃"],
    "运动竞速": ["投篮", "台球", "赛车"],
}
DEMO = "cloud"
ID = re.compile("[a-f0-9]{32}")
SAMPLE = {
    "id": DEMO, "title": "揉散云朵", "sample": True, "messages": [],
    "brief": "做一个能用手指揉开的云朵玩具，松手后慢慢聚回来。不要计时，也不需要分数。",
    "checks": ["按住云朵会下陷，拖动时跟手散开。", "松手或移出画面后云朵复原，全程静音。"],
    "genre": [], "revision": 0,
}


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    project: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    revision: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=4000)
    genre: list[str] = Field(default_factory=list, max_length=2)
    mode: Literal["draft", "discuss", "direct", "full", "follow", "ask"] = "draft"
    device: Literal["auto", "mobile", "desktop", "both"] | None = None
    orientation: Literal["auto", "portrait", "landscape", "adaptive"] | None = None
    requestId: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    picture: artwork.Picture | None = None


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=1)
    action: Literal["confirm", "retry", "stop", "cancel", "pause", "resume", "retest"]
    token: str = Field(pattern=r"^[a-f0-9]{32}$")


class Preparation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=1)
    checks: str = Field(min_length=1, max_length=2000)


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=1)
    token: str = Field(pattern=r"^[a-f0-9]{32}$")
    task: str = Field(pattern=r"^[a-f0-9]{32}$")
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class VersionAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=1)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["fork","share","revoke"]


def task_data(root: Path, key: str) -> dict:
    folder = root / key
    path = folder / "task.json"
    if not ID.fullmatch(key) or folder.is_symlink() or path.is_symlink():
        raise ValueError("无效任务")
    state = json.loads(path.read_bytes())
    if state["id"] != key:
        raise ValueError("任务标识不匹配")
    if state["status"] == "running":
        # 只读判断遗留记录，不更改 CLI 保存的任务。
        with (folder / "execution.lock").open("r") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                state = json.loads(path.read_bytes())
                if state["status"] == "running":
                    state["status"] = "interrupted"
    return state


def version(root: Path, key: str) -> dict:
    data = task_data(root, key)
    last = (data["attempts"] or [{}])[-1]
    snapshots = last.get("checkpoints", [])
    return dict(id=key, status=data["status"], step=last.get("step"),
                kind=data.get("kind", "prototype" if data.get("approval") else "static"),
                sha256=(data.get("candidate") or {}).get("sha256"),
                hasSource=bool(data.get("source") or data.get("candidate")),
                tries=len(data["attempts"]), error=last.get("error"),
                files=snapshots[-1]["files"] if snapshots else [],
                baseline=data.get("baseline", {}).get("id"),
                acceptance=data.get("acceptance"),
                evidence=[{k: a[k] for k in ("number", "source", "error", "usage", "model", "thinking",
                                             "status","metrics","tests","reviews","switches","qaPlan","visual") if k in a}
                          for a in data["attempts"]], **data["spec"])


def bind_author(db, key, request):
    # 本机匿名作者仅用于用量统计，不授予任何访问权限。只在新建作品时绑定。
    author = request.headers.get("x-studio-author")
    if author:
        if not ID.fullmatch(author):
            raise HTTPException(422, "作者标识无效")
        db.execute("INSERT INTO project_authors VALUES (?,?)", (key, author))


def load_project(db: sqlite3.Connection, root: Path, key: str) -> dict:
    if key == DEMO:
        return dict(SAMPLE, versions=[{"id": f"cloud{i}", "status": "sample", "name": name}
                                      for i, name in enumerate(["晴空", "晚霞"], 1)])
    if not ID.fullmatch(key):
        raise HTTPException(404)
    rows = db.execute("SELECT body, genre, task FROM drafts WHERE project=? ORDER BY revision",
                      (key,)).fetchall()
    messages, versions = [], []
    for text, genre, task in rows:
        messages.append({"text": text, "genre": json.loads(genre), "task": task})
        if task:
            try:
                versions.append(version(root, task))
            except (ValueError, KeyError, OSError, TypeError):
                versions.append({"id": task, "status": "missing"})
    if not rows:
        if db.execute("SELECT 1 FROM drafts WHERE task=?", (key,)).fetchone():
            raise HTTPException(404)
        try:
            v = version(root, key)
        except (ValueError, KeyError, OSError, TypeError):
            raise HTTPException(404) from None
        return {"id": key, "title": v["brief"][:22], "brief": v["brief"], "genre": v.get("genreHint", []),
                    "checks": v["checks"], "versions": [v], "messages": [], "revision": 0, "cli": True}
    creation.attach(db, root, key, messages)
    for rev,meta in db.execute("SELECT revision,metadata FROM artwork WHERE project=?",(key,)):
        messages[rev-1].setdefault("assets",[]).append(json.loads(meta))
    for m in messages:
        if not m.get("task") or not m.get("ai"):
            continue
        v = next(v for v in versions if v["id"] == m["task"])
        if v["status"] == "preview_ready" and m["ai"]["stage"] != "ready":
            v["status"] = "unpublished"
    author = db.execute("SELECT author FROM project_authors WHERE project=?", (key,)).fetchone()
    return {"id": key, "author": author[0] if author else None,
                "title": messages[0]["text"][:22], "genre": messages[-1]["genre"],
                "messages": messages, "versions": versions, "checks": versions[-1].get("checks", []) if versions else [],
                "revision": len(rows), "brief": "\n".join(m["text"] for m in messages)}


def studio(root: Path, port: int, preview_port: int) -> FastAPI:
    root.mkdir(parents=True, exist_ok=True)
    studio_runs.initialize(root)
    database = root / "studio.sqlite3"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS drafts (
            project TEXT NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL,
            genre TEXT NOT NULL, task TEXT UNIQUE, PRIMARY KEY(project, revision))""")
        creation.initialize(db)
        db.execute("""CREATE TABLE IF NOT EXISTS project_authors (
            project TEXT PRIMARY KEY, author TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS artwork (
            project TEXT NOT NULL, revision INTEGER NOT NULL, metadata TEXT NOT NULL, content BLOB NOT NULL)""")
    library = asset_library.Library(asset_library.location())
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    origin = f"http://127.0.0.1:{port}"
    player = f"http://127.0.0.1:{preview_port}"
    prefix = f"/play/{secrets.token_urlsafe(24)}/"
    shares = {}
    touch_script = (WEB / "touch.js").read_bytes()

    @lru_cache(maxsize=4)
    def site(key: str, number: str, digest: str):
        folder = root / key / number
        if folder.is_symlink():
            raise ValueError
        files = objects.site(folder)
        if game_preview.fingerprint(files) != digest:
            raise ValueError
        return files

    @app.middleware("http")
    async def isolate(request: Request, call_next):
        headers = request.headers
        preview = request.scope["server"][1] == preview_port
        host = (player if preview else origin).removeprefix("http://")
        sharing = request.url.path.startswith("/share/")
        if headers.getlist("host") != [host] or preview != (request.url.path.startswith(prefix) or sharing):
            return Response(status_code=403)
        if sharing and request.url.path.split("/")[2] not in shares:
            return Response(status_code=404)
        if preview:
            if request.method != "GET":
                return Response(status_code=403)
        else:
            if headers.get("origin", origin) != origin:
                return Response(status_code=403)
            if request.url.path.startswith("/api/") and headers.get("x-studio-request") != "studio":
                return Response(status_code=403)
            if request.method != "GET":
                if headers.getlist("origin") != [origin] or headers.get("content-type") != "application/json":
                    return Response(status_code=403)
                size = headers.get("content-length", "")
                limit=2_100_000 if request.url.path=="/api/messages" else 64000
                if not size.isdecimal() or len(size) > 7 or int(size) > limit:
                    return Response(status_code=413)
        result = await call_next(request)
        result.headers["Cache-Control"] = "no-store"
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["Referrer-Policy"] = "no-referrer"
        if preview:
            key = request.path_params.get("key", "")
            if not sharing and not ID.fullmatch(key) and key not in ("cloud1", "cloud2"):
                return Response(status_code=404)
            if sharing and request.path_params.get("share") not in shares:
                return Response(status_code=404)
            scope = player + ("/share/" + request.path_params["share"] if sharing else prefix + key) + "/"
            result.headers["Content-Security-Policy"] = (
                f"sandbox allow-scripts; frame-ancestors {origin}; default-src 'none'; "
                f"script-src {scope} 'unsafe-inline'; style-src {scope} 'unsafe-inline'; "
                f"img-src {scope} data: blob:; media-src {scope} data: blob:; "
                f"font-src {scope} data:; connect-src {scope}; form-action 'none'; base-uri 'none'")
            result.headers["Access-Control-Allow-Origin"] = "null"
        else:
            result.headers["Content-Security-Policy"] = (
                f"default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; frame-src {player}; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        return result

    @app.get("/api/materials")
    def materials(query: str = "", kind: str = "", offset: int = 0):
        if offset < 0 or len(query) > 160:
            raise HTTPException(422, "请检查检索参数")
        data = library.search(query, kind, project="studio", offset=offset)
        data["items"] = [
            {k: item[k] for k in ("id", "title", "kind", "ext", "size", "duration", "tags", "description")}
            for item in data["items"]
        ]
        return data

    @app.get("/api/materials/{key}")
    def material(key: str):
        try:
            return library.response(library.get(key, project="studio"))
        except ValueError as exc:
            raise HTTPException(404, "素材暂时不可用") from exc

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    @app.get("/ui/{name}")
    def asset(name: str):
        if name not in ("app.js", "style.css"):
            raise HTTPException(404)
        return FileResponse(WEB / name)

    @app.get("/api/projects")
    def projects():
        items = [{"id": DEMO, "title": "揉散云朵 · 离线样例"}]
        with closing(sqlite3.connect(database)) as db:
            rows = db.execute("SELECT project, body FROM drafts WHERE revision=1 ORDER BY rowid DESC")
            items.extend({"id": key, "title": body[:22]} for key, body in rows)
            linked = {row[0] for row in db.execute("SELECT task FROM drafts WHERE task IS NOT NULL")}
        for path in sorted(root.glob("*/task.json")):
            key = path.parent.name
            if key in linked:
                continue
            try:
                title = task_data(root, key)["spec"]["brief"][:22]
            except (ValueError, KeyError, OSError, TypeError):
                continue
            items.append({"id": key, "title": "命令行 · " + title})
        custom = root.resolve() != game.ROOT.resolve()
        return {"items": items, "genres": GENRES, "play": player + prefix,
                "library": str(root.resolve()) if custom else "output/games",
                "libraryArg": " --library " + shlex.quote(str(root.resolve())) if custom else ""}

    @app.get("/api/projects/{key}")
    def project(key: str):
        with closing(sqlite3.connect(database)) as db:
            db.execute("BEGIN")
            return load_project(db, root, key)

    @app.post("/api/messages")
    def record(msg: Draft, background: BackgroundTasks, request: Request):
        if msg.picture and msg.mode in ("ask","follow"):
            raise HTTPException(422,"请通过新稿上传图片")
        if not msg.text.strip() or (msg.genre and (msg.genre[0] not in GENRES or
                len(msg.genre) == 2 and msg.genre[1] not in GENRES[msg.genre[0]])):
            raise HTTPException(422, "请检查创意和分类")
        key = msg.project or uuid.uuid4().hex
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if msg.mode != "draft":
                if not msg.requestId:
                    raise HTTPException(422, "AI 请求缺少操作编号")
                existing = db.execute("SELECT project FROM creation WHERE request=? UNION ALL "
                                      "SELECT project FROM conversation WHERE request=?",
                                      (msg.requestId, msg.requestId)).fetchone()
                if existing:
                    return {"id": existing[0]}
            count, length = db.execute("SELECT count(*), sum(length(body)) FROM drafts WHERE project=?",
                                       (key,)).fetchone()
            if msg.revision != count or (msg.project and not count):
                raise HTTPException(409, "此方案已变化，请刷新后再保存")
            settings = {}
            if count:
                current = load_project(db, root, key)
                last = current["messages"][-1]
                settings = last.get("target", {})
                if msg.mode in ("follow", "ask") and creation.interact(db, root, current, msg, background):
                    return {"id": key}
                if msg.mode == "draft":
                    creation.ensure_idle(current)
                old = last.get("ai")
                if old and old["stage"] in creation.ACTIVE | {"paused"}:
                    if old["stage"] == "stopping":
                        raise HTTPException(409, "正在停止，请稍后发送新需求")
                    old["stage"] = "replaced"
                    creation.write(db, key, count, old)
            elif msg.mode in ("follow", "ask"):
                raise HTTPException(409, "请先新建创作任务")
            else:
                bind_author(db, key, request)
            if (length or 0) + len(msg.text) > 24000:
                raise HTTPException(422, "方案过长，请整理后新建作品")
            db.execute("INSERT INTO drafts VALUES (?,?,?,?,NULL)",
                       (key, count + 1, msg.text, json.dumps(msg.genre, ensure_ascii=False)))
            if msg.picture:
                try:
                    meta, data = artwork.store(db, key, count + 1, msg.picture)
                    artwork.collect(db, key, count + 1)
                    media_id = library.add(
                        data,
                        "webp",
                        asset_library.project_key(root, key),
                        f"稿件-{count + 1}",
                        "用户上传",
                        msg.picture.name,
                    )
                    library.record(
                        media_id, asset_library.project_key(root, key), f"稿件-{count + 1}", "上传"
                    )
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from None
            settings = creation.target(msg.text, msg.device or settings.get("device", "auto"),
                                       msg.orientation or settings.get("orientation", "auto"))
            db.execute("INSERT INTO targets VALUES (?,?,?)", (key, count + 1, json.dumps(settings)))
            if msg.mode != "draft":
                creation.start(db, root, load_project(db, root, key), background,
                               mode=msg.mode, request=msg.requestId)
        return {"id": key}

    @app.post("/api/projects/{key}/decision")
    def decide(key: str, body: Decision, background: BackgroundTasks):
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = load_project(db, root, key)
            if current["revision"] != body.revision:
                raise HTTPException(409, "请先核对最新方案，旧确认已失效")
            creation.start(db, root, current, background, action=body.action, token=body.token)
        return {"id": key}

    @app.post("/api/projects/{key}/confirm-prototype")
    def confirm_prototype(key: str, body: Confirmation, background: BackgroundTasks):
        from pi_factory.engineering import freeze
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = load_project(db, root, key)
            if current["revision"] != body.revision:
                raise HTTPException(409, "原型已过期，请重新选择当前稿")
            latest = current["messages"][-1]
            job = latest.get("ai") or {}
            if (latest["task"] != body.task or job.get("token") != body.token or job.get("stage") != "ready"
                    or job.get("kind") == "project"):
                raise HTTPException(409, "仅能确认本稿已经通过试玩检查的原型")
            try:
                ref = freeze(root, current, task_data(root, body.task), body.sha256)
            except (KeyError, ValueError, OSError):
                raise HTTPException(409, "原型内容或归属发生变化，请重新检查") from None
            rev = body.revision + 1
            db.execute("INSERT INTO drafts VALUES (?,?,?,?,NULL)",
                       (key,rev,f"确认第 {body.revision} 稿原型，开始正式开发",json.dumps(current["genre"])))
            db.execute("INSERT INTO targets VALUES (?,?,?)", (key,rev,json.dumps(latest.get("target", {}))))
            creation.start(db,root,load_project(db,root,key),background,mode="full",request=uuid.uuid4().hex,
                           handoff={"plan":job["plan"], "reference":ref})
        return {"id": key}

    @app.post("/api/projects/{key}/prepare")
    def prepare(key: str, body: Preparation):
        checks = [s.strip() for s in body.checks.splitlines() if s.strip()]
        if not checks:
            raise HTTPException(422, "请写下至少一个可验证的行为")
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = load_project(db, root, key)
            if (body.revision != current["revision"] or current["messages"][-1]["task"]
                    or current["messages"][-1].get("ai")):
                raise HTTPException(409, "方案已变化或已创建任务，请刷新查看")
            settings = current["messages"][-1].get("target")
            state = game.prepare(root, current["brief"], checks, [], genre=current["genre"],
                                 viewport=creation.viewport(settings) if settings else None)
            db.execute("UPDATE drafts SET task=? WHERE project=? AND revision=?",
                       (state["id"], key, body.revision))
        return {"id": key}

    @app.get("/api/projects/{key}/versions/{task}/download/{kind}")
    def download(key: str, task: str, kind: str):
        from pi_factory.delivery_web import download as archive
        with closing(sqlite3.connect(database)) as db:
            current = load_project(db,root,key)
            if current.get("cli") or not any(v["id"]==task and v["status"]=="preview_ready" for v in current["versions"]):
                raise HTTPException(404)
        try:
            state = task_data(root,task)
            if state["approval"]["project"] != key:
                raise ValueError
            data = archive(root/task,state,kind)
        except (ValueError,KeyError,OSError):
            raise HTTPException(404,"该版本没有可用的交付文件") from None
        return Response(data,media_type="application/zip",
                        headers={"Content-Disposition":f'attachment; filename="game-{task[:8]}-{kind}.zip"'})

    @app.post("/api/projects/{key}/versions/{task}")
    def version_action(key: str, task: str, body: VersionAction, request: Request):
        from pi_factory.engineering import source_files
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = load_project(db,root,key)
            original = next((m for m in current["messages"] if m["task"]==task),None)
            if (current["revision"]!=body.revision or not original or
                    original.get("ai",{}).get("stage")!="ready"):
                raise HTTPException(409,"请选择本作品中已发布的版本")
            if body.action=="revoke":
                for token,owner in list(shares.items()):
                    if owner==task:
                        shares.pop(token,None)
                return {"id": key}
            try:
                state=task_data(root,task)
                candidate=state["candidate"]
                if (state["approval"]["project"]!=key or state["status"]!="preview_ready"
                        or candidate["sha256"]!=body.sha256):
                    raise ValueError
                location=root/task/str(int(candidate["number"]))
                if location.is_symlink():
                    raise ValueError
                files=objects.site(location)
                if game_preview.fingerprint(files)!=body.sha256:
                    raise ValueError
                if body.action=="share":
                    token=next((t for t,v in shares.items() if v==task),secrets.token_urlsafe(24))
                    shares[token]=task
                    return {"url": f"{player}/share/{token}/index.html"}
                # 从历史稿恢复为独立作品，旧项目及其费用和授权保持不变。
                new,copy=uuid.uuid4().hex,uuid.uuid4().hex
                bind_author(db, new, request)
                folder=root/copy/"1"
                folder.mkdir(parents=True)
                objects.put(objects.slot(folder,"previews","site"),files)
                evidence=root/task/str(int(state["attempts"][-1]["number"]))
                if evidence.is_symlink():
                    raise ValueError
                if state.get("kind")=="project":
                    from pi_factory.delivery_web import download as checked_download
                    for kind in ("source","web"):
                        objects.put(objects.slot(folder,"packages",kind+".zip"),checked_download(root/task,state,kind))
                if media:=objects.evidence(evidence):
                    objects.put(objects.slot(folder,"evidence","review"),media)
                preview=evidence/"preview.json"
                if preview.is_file() and not preview.is_symlink():
                    shutil.copyfile(preview,folder/"preview.json")
                if state.get("kind")=="project":
                    source=state["source"]
                    objects.put(objects.slot(folder,"checkpoints",source["snapshot"]),source_files(root/task,source))
                    if provided:=objects.get(f"checkpoints/{task}/provided"):
                        objects.put(f"checkpoints/{copy}/provided",provided)
                    source.update(number=1)
                asset_capture.Capture(
                    library, asset_library.project_key(root, new), copy, state.get("generated")
                ).collect(files)
                state.update(id=copy,approval={"project": new,"revision": 1,"source": "fork"},
                             attempts=[{"number": 1,"source": 1,"status": "preview_ready","step": "preview",
                                            "tests": state["attempts"][-1].get("tests",[]),
                                            "visual": state["attempts"][-1].get("visual",{})}])
                candidate.update(number=1)
                for k in ("baseline","preview","reference"):
                    state.pop(k,None)
                game.save(folder.parent/"task.json",state)
            except (OSError,ValueError,KeyError):
                raise HTTPException(409,"版本文件发生变化，无法继续") from None
            db.execute("INSERT INTO drafts VALUES (?,?,?,?,?)",
                       (new,1,"副本 · "+state["spec"]["brief"],json.dumps(original["genre"]),copy))
            db.execute("INSERT INTO targets VALUES (?,?,?)",(new,1,json.dumps(original.get("target",{}))))
            for meta,data in artwork.collect(db,key,current["messages"].index(original)+1).values():
                db.execute("INSERT INTO artwork VALUES (?,?,?,?)",(new,1,json.dumps(meta),data))
            job={"stage": "ready","mode": "draft","authorization": None,"calls": [],"token": uuid.uuid4().hex,
                     "saved": "历史版本副本","kind": state.get("kind","prototype"),"plan": original["ai"]["plan"]}
            db.execute("INSERT INTO creation VALUES (?,?,?,?)",(new,1,uuid.uuid4().hex,json.dumps(job)))
            return {"id": new}

    @app.get("/share/{share}/{name:path}")
    def shared(share: str,name: str):
        if key := shares.get(share):
            return play(key,name)
        raise HTTPException(404)

    @app.get(prefix + "{key}/{name:path}")
    def play(key: str, name: str, touch: bool = False):
        try:
            if key in ("cloud1", "cloud2") and name in ("index.html", "cloud.js"):
                content = (WEB / "cloud" / name).read_bytes()
            else:
                data = task_data(root, key)
                if data["status"] != "preview_ready":
                    raise ValueError
                if data.get("approval"):
                    with closing(sqlite3.connect(database)) as db:
                        row = db.execute("SELECT payload FROM creation JOIN drafts USING(project,revision) "
                                         "WHERE task=?", (key,)).fetchone()
                        if not row or json.loads(row[0])["stage"] != "ready":
                            raise ValueError
                candidate = data["candidate"]
                content = site(key, str(int(candidate["number"])), candidate["sha256"])[name]
        except (ValueError, KeyError, TypeError, OSError):
            raise HTTPException(404, "无法加载此版本，请检查原文件和摘要") from None
        if touch and name == "index.html":
            head = re.match(rb"(?:\xef\xbb\xbf)?\s*(?:<!doctype[^>]*>)?", content, re.IGNORECASE).end()
            content = content[:head] + b"<script>" + touch_script + b"</script>" + content[head:]
        return Response(content, media_type=mimetypes.guess_type(name)[0] or "application/octet-stream")

    return app


def _listener(port: int, name: str) -> socket.socket:
    # POSIX 下 create_server 会设置 SO_REUSEADDR，允许旧连接收尾时重启，仍独占监听端口。
    try:
        return socket.create_server(("127.0.0.1", port))
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            raise ValueError(f"{name}端口 {port} 已被占用，请检查是否已经启动创游") from exc
        raise ValueError(f"{name}端口 {port} 绑定失败，系统报告 {exc}") from exc


def serve(root: Path, port: int):
    from pi_factory import admin
    from pi_factory.deployment import deployment

    if not 0 <= port <= 65535:
        raise ValueError("端口应为 0 到 65535")
    admin_port=deployment().ADMIN_PORT
    if port==admin_port:
        raise ValueError("创作台与管理后台必须使用不同端口")
    with (
        _listener(admin_port, "管理后台") as management,
        _listener(port, "创作台") as ui,
        _listener(0, "试玩") as preview,
    ):
        port = ui.getsockname()[1]
        app = studio(root, port, preview.getsockname()[1])
        config = uvicorn.Config(app, proxy_headers=False, access_log=False, ws="none", log_level="warning")
        server=uvicorn.Server(uvicorn.Config(admin.application(root,admin_port),proxy_headers=False,
                                            access_log=False,ws="none",log_level="warning"))
        thread=threading.Thread(target=server.run,args=([management],),daemon=True)
        thread.start()
        try:
            while thread.is_alive() and not server.started:
                time.sleep(.02)
            if not server.started:
                raise ValueError("管理服务启动失败")
            print(f"创游 · AI 小游戏创作平台 http://127.0.0.1:{port}/  ·  Ctrl+C 退出", flush=True)
            print(f"本机管理后台 http://127.0.0.1:{admin_port}/", flush=True)
            threading.Thread(target=asset_capture.backfill, args=(root,), daemon=True).start()
            uvicorn.Server(config).run(sockets=[ui, preview])
        except KeyboardInterrupt:
            pass
        finally:
            server.should_exit=True
            thread.join(timeout=10)
