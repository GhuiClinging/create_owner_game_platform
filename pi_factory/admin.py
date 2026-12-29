"""创游本机管理应用。业务接口只接受 Bearer，会话恢复单独校验来源。"""

import hashlib
import secrets
import sqlite3
import threading
import time
from collections import deque
from pathlib import Path
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from pi_factory import asset_library, asset_storage, models, skill_uploads, studio_config, studio_runs, studio_skills
from pi_factory.deployment import deployment
from pi_factory import sound_review

WEB = Path(__file__).with_name("admin_web")
SESSION_SECONDS = 8 * 3600


def settings_error(error):
    if error["type"] in ("extra_forbidden", "missing"):
        return "页面与服务的设置项不一致，请重启创游并刷新管理页面"
    message = str(error.get("ctx", {}).get("error", ""))
    if message in (studio_config.BUDGET_ERROR, studio_config.DUPLICATE_ERROR):
        return message
    return {
        "version": "配置版本无效，请刷新管理页面",
        "model": "请重新选择模型",
        "thinking": "请重新选择推理强度",
        "fallbacks": "请检查备用模型",
        "project_mib": "工程容量应为 1 到 96 MiB 的整数",
        "music_max_seconds": "音乐时长上限应为 30 到 300 的整数",
        "sfx_max_seconds": "音效时长上限应为 1 到 30 的整数",
        "video_max_seconds": "视频时长上限应为 1 到 120 的整数",
        "image_max_resolution": "请重新选择图片分辨率上限",
        "parallel_projects": "并行工程数应为 1 到 16 的整数",
        "max_seconds": "每稿时长上限应为非负整数",
        "max_tokens": "每稿 Token 上限应为非负整数",
        "command_seconds": "命令时限应为 1 到 86400 秒的整数",
        "build_seconds": "构建时限应为 1 到 86400 秒的整数",
        "test_seconds": "测试时限应为 1 到 86400 秒的整数",
    }.get(error["loc"][-1], "设置格式无效，请刷新管理页面后重试")


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,48}$")
    password: SecretStr


class Account(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,48}$")
    action: Literal["create", "disable", "enable", "reset"]
    password: SecretStr | None = None


class Accounts:
    def __init__(self):
        self.lock = threading.Lock()
        self.failed = deque()
        self.hasher = PasswordHasher()
        self.owner = deployment().ADMIN_USERNAME
        self.owner_hash = self.hasher.hash(deployment().ADMIN_PASSWORD.get_secret_value())
        with studio_config.database() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS managers(
            name TEXT PRIMARY KEY, password TEXT NOT NULL, enabled INTEGER NOT NULL, revision INTEGER NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS admin_sessions(
                digest TEXT PRIMARY KEY, name TEXT NOT NULL, expires REAL NOT NULL, revision INTEGER NOT NULL)""")
            if db.execute("SELECT 1 FROM managers WHERE name=?", (self.owner,)).fetchone():
                raise ValueError("超级管理员名称与现有管理员冲突，请检查 .env")

    def lookup(self, name):
        if name == self.owner:
            return self.owner_hash, 1, 0
        with studio_config.database() as db:
            return db.execute(
                "SELECT password,enabled,revision FROM managers WHERE name=?", (name,)
            ).fetchone()

    def login(self, body):
        with self.lock:
            now = time.monotonic()
            while self.failed and self.failed[0] <= now - 60:
                self.failed.popleft()
            if len(self.failed) >= 10:
                raise HTTPException(429, "尝试过多，请稍后重试")
            row = self.lookup(body.username)
            try:
                self.hasher.verify(row[0] if row else self.owner_hash, body.password.get_secret_value())
                valid = bool(row and row[1])
            except VerificationError:
                valid = False
            if not valid:
                self.failed.append(now)
                raise HTTPException(401, "登录失败")
            token = secrets.token_urlsafe(32)
            with studio_config.database() as db:
                db.execute("DELETE FROM admin_sessions WHERE expires<=?", (time.time(),))
                db.execute("INSERT INTO admin_sessions VALUES(?,?,?,?)",
                           (self.digest(token, body.username == self.owner), body.username,
                            time.time() + SESSION_SECONDS, row[2]))
            return {"token": token, "owner": body.username == self.owner, "username": body.username}

    def digest(self, token, owner):
        # 绑定部署密码，修改 .env 并重启后原超级管理员会话失效。
        suffix = deployment().ADMIN_PASSWORD.get_secret_value() if owner else ""
        return hashlib.sha256((token + "\0" + suffix).encode()).hexdigest()

    def revoke(self, token):
        with self.lock, studio_config.database() as db:
            db.execute("DELETE FROM admin_sessions WHERE digest IN (?,?)",
                       (self.digest(token, True), self.digest(token, False)))

    def authorize(self, token):
        if not token or len(token) != 43:
            return None
        with self.lock, studio_config.database() as db:
            session = db.execute(
                """SELECT name,revision FROM admin_sessions WHERE expires>? AND
                   ((name=? AND digest=?) OR (name<>? AND digest=?))""",
                (time.time(), self.owner, self.digest(token, True), self.owner, self.digest(token, False))
            ).fetchone()
            if session:
                row = self.lookup(session[0])
                if row and row[1] and row[2] == session[1]:
                    return session[0]
            return None

    def change(self, body):
        if body.username == self.owner:
            raise HTTPException(403, "超级管理员由部署配置管理")
        if body.action in ("create", "reset") and (
            body.password is None or not body.password.get_secret_value().strip()
        ):
            raise HTTPException(422, "密码不能为空")
        with self.lock, studio_config.database() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT password,enabled,revision FROM managers WHERE name=?", (body.username,)
            ).fetchone()
            if body.action == "create":
                if row:
                    raise HTTPException(409, "账号已存在")
                expected = (self.hasher.hash(body.password.get_secret_value()), 1, 1)
                db.execute("INSERT INTO managers VALUES(?,?,?,?)", (body.username, *expected))
            elif not row:
                raise HTTPException(404, "账号不存在")
            else:
                password, enabled, revision = row
                if body.action == "reset":
                    password = self.hasher.hash(body.password.get_secret_value())
                else:
                    enabled = int(body.action == "enable")
                expected = (password, enabled, revision + 1)
                db.execute(
                    "UPDATE managers SET password=?,enabled=?,revision=? WHERE name=?",
                    (*expected, body.username),
                )
            db.commit()
            if self.lookup(body.username) != expected:
                raise studio_config.SaveMismatch


def application(root, port):
    studio_runs.initialize(root)
    skill_uploads.initialize()
    accounts = Accounts()
    session_path = f"/api/session/{port}"
    origin = f"http://127.0.0.1:{port}"
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(studio_config.SaveMismatch)
    async def mismatch(request, exc):
        return JSONResponse(
            {"detail": "数据库回读结果不一致，无法确认保存，请刷新后核对"}, status_code=409
        )

    @app.exception_handler(sqlite3.Error)
    async def database_error(request, exc):
        detail = "无法确认保存结果，请刷新后核对" if request.method == "POST" else "读取失败，请稍后刷新"
        return JSONResponse({"detail": detail}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        # 不把包含密码的原始输入拼进校验响应。
        if request.url.path.startswith("/api/storage"):
            return JSONResponse({"detail":"请检查存储类型、地址、目录和密钥格式"},status_code=422)
        if request.url.path == "/api/assets/delete":
            return JSONResponse({"detail":"请选择 1 至 100 项素材并确认删除"},status_code=422)
        if request.url.path.startswith("/api/assets"):
            return JSONResponse({"detail": "请检查素材名称、时间区间和剪辑参数"}, status_code=422)
        if request.url.path == "/api/skills":
            return JSONResponse({"detail": "请检查 Skill 名称、格式和文件大小"}, status_code=422)
        detail = (
            settings_error(exc.errors()[0])
            if request.url.path == "/api/admin"
            else "请检查账号和密码格式"
        )
        return JSONResponse({"detail": detail}, status_code=422)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        h = request.headers
        path = request.url.path
        if (
            request.scope["server"][1] != port
            or h.getlist("host") != [f"127.0.0.1:{port}"]
            or h.getlist("origin") not in ([], [origin])
        ):
            return Response(status_code=403)
        if request.method != "GET":
            size = h.get("content-length", "")
            limit = skill_uploads.MAX_REQUEST if path == "/api/skills" else 64000
            if (
                request.method != "POST"
                or h.getlist("origin") != [origin]
                or h.getlist("content-type") != ["application/json"]
                or not size.isdecimal()
                or len(size) > len(str(limit))
                or int(size) > limit
            ):
                return Response(status_code=403)
        if path not in ("/", "/admin.css", "/admin.js", "/api/login", "/_dev/version"):
            auth = h.get("authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else ""
            if path == session_path and request.method == "POST":
                token = request.cookies.get("cy_restore", "")
            name = accounts.authorize(token)
            if not name:
                return Response(status_code=401)
            request.state.manager = name
            if path.startswith(("/api/accounts", "/api/storage")) and name != accounts.owner:
                return Response(status_code=403)
            request.state.token = token
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/")
    def login_page():
        return FileResponse(WEB / "login.html")

    @app.get("/admin.css")
    def css():
        return FileResponse(WEB / "admin.css")

    @app.get("/admin.js")
    def js():
        return Response(
            (WEB / "admin.js").read_bytes() + b"\n" + (WEB / "library.js").read_bytes()
            + getattr(app.state, "dev_script", bytes)(),
            media_type="text/javascript",
        )

    @app.get("/console")
    def console():
        return FileResponse(WEB / "admin.html")

    @app.post("/api/login")
    def login(body: Login, response: Response):
        user = accounts.login(body)
        response.set_cookie("cy_restore", user["token"], path=session_path, httponly=True,
                            max_age=SESSION_SECONDS, samesite="strict")
        return user

    @app.post(session_path)
    def restore(request: Request):
        return {"token": request.state.token, "username": request.state.manager,
                "owner": request.state.manager == accounts.owner}

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        accounts.revoke(request.state.token)
        response.delete_cookie("cy_restore", path=session_path, httponly=True, samesite="strict")
        return {"ok": True}

    library = asset_library.Library(asset_library.location())

    @app.get("/api/storage")
    def storage_settings():
        return asset_storage.status(library)

    @app.post("/api/storage")
    def save_storage(body: asset_storage.Settings, response: Response):
        try:
            settings = asset_storage.save(library, body)
        except ValueError as exc:
            raise HTTPException(409 if "已变化" in str(exc) else 422, str(exc)) from None
        except OSError:
            raise HTTPException(503, "无法保存密钥，请核对素材库目录权限") from None
        response.headers["X-Storage-Verified"] = "1"
        return settings

    @app.post("/api/storage/check")
    def verify_storage():
        try:
            asset_storage.check_bucket(library)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok":True}

    @app.get("/api/assets")
    def assets(query: str = "", kind: str = "", offset: int = 0):
        if offset < 0 or len(query) > 160:
            raise HTTPException(422, "无效检索参数")
        return dict(library.search(query, kind, offset=offset), canDelete=True)

    @app.post("/api/assets/history")
    def archive(response: Response):
        result = asset_library.archive_history(root, library)
        response.headers["X-Storage-Verified"] = "1"
        return result

    @app.post("/api/assets/delete")
    def delete_assets(body: asset_library.Removal, request: Request, response: Response):
        try:
            result = library.remove(body, request.state.manager)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        response.headers["X-Storage-Verified"] = "1"
        return result

    @app.get("/api/assets/{key}")
    def detail(key: str):
        try:
            return library.get(key)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from None

    @app.get("/api/assets/{key}/content")
    def content(key: str):
        row = detail(key)
        try:
            return library.response(row)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None

    @app.post("/api/assets/{key}/update")
    def update_asset(key: str, body: asset_library.Meta, request: Request, response: Response):
        try:
            saved = library.update(key, body, request.state.manager)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        response.headers["X-Storage-Verified"] = "1"
        return saved

    @app.post("/api/assets/{key}/edit")
    def edit_asset(key: str, body: asset_library.Derive, response: Response):
        try:
            saved = library.derive(key, body)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        response.headers["X-Storage-Verified"] = "1"
        return saved

    @app.get("/api/accounts")
    def managers():
        with studio_config.database() as db:
            return [
                {"username": name, "enabled": bool(enabled)}
                for name, enabled in db.execute("SELECT name,enabled FROM managers ORDER BY name")
            ]

    @app.post("/api/accounts")
    def manage(body: Account, response: Response):
        accounts.change(body)
        response.headers["X-Storage-Verified"] = "1"
        return managers()

    @app.post("/api/skills")
    def upload_skill(body: skill_uploads.Upload, response: Response):
        try:
            result = skill_uploads.store(body)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        response.headers["X-Storage-Verified"] = "1"
        return result

    @app.get("/api/skills/{key}")
    def preview_skill(key: str):
        doc = skill_uploads.documents([key]).get(key)
        if not doc:
            raise HTTPException(404, "找不到该 Skill")
        return {"title": doc[0], "body": doc[1]}

    def dashboard(cfg, all_runs=False):
        runs = studio_runs.recent(root, all_runs=all_runs)
        studio_runs.listener_evidence(root, runs)
        return {
            "settings": cfg,
            "version": studio_config.version(cfg),
            "skills": skill_uploads.catalog() + studio_skills.catalog(),
            "comparisons": studio_runs.comparisons(runs),
            "skillMaxMiB": skill_uploads.MAX_MIB,
            "runs": runs,
            "tasks": studio_runs.tasks(runs),
            "allRuns": all_runs,
            "models": models.catalog(),
            "imageModels": models.IMAGE_MODELS,
            "videoModels": models.VIDEO_MODELS,
            "musicModels": models.MUSIC_MODELS,
            "listeners": studio_config.LISTENERS,
            "unavailableListeners": sound_review.unavailable(),
            "imageResolutions": studio_config.RESOLUTIONS,
            "providers": models.providers(),
        }

    @app.get("/api/admin")
    def read_dashboard(all_runs: bool = False):
        return dashboard(studio_config.load(), all_runs)

    @app.post("/api/admin")
    def configure(body: studio_config.Change, response: Response):
        try:
            saved = studio_config.update(body)
        except ValueError as exc:
            raise HTTPException(409 if "变更" in str(exc) else 422, str(exc)) from None
        response.headers["X-Storage-Verified"] = "1"
        return dashboard(saved)

    return app
