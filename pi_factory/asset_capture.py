"""自动收录作品内可独立复用的文件和内嵌媒体。不追踪外部 URL，不执行作品脚本。"""

import base64
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import unquote_to_bytes
from xml.etree import ElementTree

from PIL import Image

from pi_factory import asset_library as lib

DATA = re.compile(
    rb"""data:((?:image|audio|video|font)/[\w+.-]+)(?:;charset=[\w-]+)?(;base64)?,([^'"\s)<>]+)""", re.I
)
SVG = re.compile(rb"<svg\b[^>]*>.*?</svg\s*>", re.I | re.S)
TYPES = {"svg+xml": "svg", "mpeg": "mp3", "x-wav": "wav", "x-m4a": "m4a", "jpeg": "jpg"}


def validate_svg(data):
    if re.search(rb"<!DOCTYPE|<!ENTITY|<\?xml-stylesheet|@import|url\s*\(\s*[^#\s]", data, re.I):
        raise ValueError("SVG 含外部引用")
    try:
        root = ElementTree.fromstring(data.decode("utf-8-sig"))
    except (ElementTree.ParseError, UnicodeError) as exc:
        raise ValueError("SVG 格式错误") from exc
    if root.tag.split("}")[-1] != "svg":
        raise ValueError("无效 SVG")
    for node in root.iter():
        if node.tag.lower().split("}")[-1] in (
            "script",
            "foreignobject",
            "iframe",
            "set",
            "animate",
            "object",
            "embed",
        ):
            raise ValueError("SVG 含活动内容")
        for name, value in node.attrib.items():
            name = name.lower().split("}")[-1]
            if name.startswith("on") or name in ("href", "src") and not value.startswith("#"):
                raise ValueError("SVG 含非本地引用")


def resources(name, data):
    path = Path(name)
    ext = path.suffix[1:].lower()
    if ext in lib.KINDS:
        if ext not in ("bin", "json") or name.startswith("assets/"):
            yield path.stem, ext, data
    if ext not in ("html", "css", "ts", "js", "mjs", "json", "svg"):
        return
    for match in DATA.finditer(data):
        mime, encoded, value = match.groups()
        subtype = mime.decode().lower().split("/")[-1]
        suffix = "m4a" if mime.lower() == b"audio/mp4" else TYPES.get(subtype, subtype)
        if suffix not in lib.KINDS or suffix in ("json", "bin", "atlas"):
            continue
        try:
            raw = unquote_to_bytes(value)
            yield "内嵌素材", suffix, base64.b64decode(raw, validate=True) if encoded else raw
        except ValueError:
            continue
    if ext == "html":
        for svg in SVG.findall(data):
            if b"xmlns=" not in svg.split(b">", 1)[0]:
                svg = svg.replace(b"<svg", b'<svg xmlns="http://www.w3.org/2000/svg"', 1)
            yield "内嵌矢量图", "svg", svg


class Capture:
    def __init__(self, library, project, task, generated=None, *, historical=False):
        self.library = library
        self.project = project
        self.task = task
        self.generated = generated if generated is not None else {}
        self.historical = historical
        self.seen = set()
        self.keys = set()
        self.errors = set()

    def collect(self, files, action="使用"):
        for name, data in files.items():
            if name.startswith(("reference/", "tests/", "node_modules/")) or name in (
                "serve.mjs",
                "build.mjs",
            ):
                continue
            signature = (name, lib.digest(data), action)
            if signature in self.seen:
                continue
            for title, ext, raw in resources(name, data):
                sha = lib.digest(raw)
                model = self.generated.get(sha)
                try:
                    with self.library.db() as db:
                        found = db.execute(
                            "SELECT id FROM assets WHERE sha=? ORDER BY created,id LIMIT 1", (sha,)
                        ).fetchone()
                        if isinstance(model, str) and model.startswith("library/"):
                            prior = db.execute(
                                "SELECT id FROM assets WHERE id=? AND sha=?", (model.split("/", 1)[1], sha)
                            ).fetchone()
                            found = prior or found
                            model = None
                    key = (
                        found[0]
                        if found
                        else self.library.add(
                            raw,
                            ext,
                            self.project,
                            self.task,
                            model or ("用户上传" if name.startswith("assets/user-") else "工程素材"),
                            "" if title.startswith("ai-") else title,
                            historical=self.historical,
                        )
                    )
                    if key is None:
                        continue
                    if model:
                        self.library.record(key, self.project, self.task, "生成")
                    self.library.record(key, self.project, self.task, action)
                    self.keys.add(key)
                except (ValueError, OSError, Image.DecompressionBombError, SyntaxError):
                    self.errors.add(sha)
                else:
                    self.errors.discard(sha)
            self.seen.add(signature)


def history(root, library):
    from pi_factory import engineering, game_preview, project_storage

    keys = set()
    skipped = 0
    database = root / "studio.sqlite3"
    if database.is_file() and not database.is_symlink():
        with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='artwork'").fetchone():
                for project, revision, metadata, data in db.execute(
                    "SELECT project,revision,metadata,content FROM artwork"
                ):
                    try:
                        meta = json.loads(metadata)
                        if lib.digest(data) != meta["sha256"]:
                            raise ValueError
                        capture = Capture(library, lib.project_key(root, project), "稿件-" + str(revision), historical=True)
                        capture.collect({meta["path"]: data}, "上传")
                        keys.update(capture.keys)
                        skipped += len(capture.errors)
                    except (OSError, KeyError, ValueError, TypeError):
                        skipped += 1
    for path in root.glob("*/task.json"):
        task = path.parent
        if path.is_symlink() or task.is_symlink() or not re.fullmatch("[a-f0-9]{32}", task.name):
            continue
        try:
            state = json.loads(path.read_bytes())
            if state.get("status") == "running":
                continue
            project = lib.project_key(root, state.get("approval", {}).get("project", task.name))
            capture = Capture(library, project, task.name, state.get("generated"), historical=True)
            snapshots = {}
            for attempt in state.get("attempts", []):
                for check in attempt.get("checkpoints", []):
                    if source := check.get("source"):
                        snapshots[source["sha256"]] = source
            if source := state.get("source"):
                snapshots[source["sha256"]] = source
            for source in snapshots.values():
                try:
                    capture.collect(engineering.source_files(task, source))
                except (ValueError, OSError, KeyError, TypeError):
                    skipped += 1
            if candidate := state.get("candidate"):
                folder = task / str(int(candidate["number"]))
                if folder.is_symlink():
                    raise ValueError
                site = project_storage.site(folder)
                if game_preview.fingerprint(site) != candidate["sha256"]:
                    raise ValueError
                capture.collect(site)
            keys.update(capture.keys)
            skipped += len(capture.errors)
        except (ValueError, OSError, KeyError, TypeError, AttributeError):
            skipped += 1
    return dict(indexed=len(keys), skipped=skipped)


def backfill(root):
    """单个作品库首次启动时补录历史资源。中断后重试，不自动迁移已入库对象。"""
    try:
        library = lib.Library(lib.location())
        marker = lib.digest(str(root.resolve()).encode())
        with library.db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS archive_roots(root TEXT PRIMARY KEY)")
            if db.execute("SELECT 1 FROM archive_roots WHERE root=?", (marker,)).fetchone():
                return
        result = history(root, library)
        if result["skipped"]:
            print(f"历史素材收录完成，有 {result['skipped']} 项异常，可在素材库手动重新索引。", flush=True)
            return
        with library.db() as db:
            db.execute("INSERT OR IGNORE INTO archive_roots VALUES(?)", (marker,))
    except (OSError, ValueError, sqlite3.Error):
        print("历史素材补录未完成，可在素材库手动重新索引。", flush=True)
