"""当前作品的瞬时进度。只在进程内保留公开文案、计数和最近一张验收缩略图。"""

import asyncio
import base64
import json
import re
import tempfile
import threading
import time
from copy import deepcopy
from contextvars import ContextVar
from io import BytesIO
from pathlib import Path

from PIL import Image
from pydantic_core import from_json

_active = {}
_lock = threading.Lock()
relay = ContextVar("probe_frame", default=None)


def running():
    with _lock:
        return bool(_active)


def developing(root, key, revision):
    scope = (root.resolve(), key)
    with _lock:
        return any(owner == scope and run.job["id"] == f"{key}-{revision}" and run.feed.accepting
                   for run, owner in _active.items())


def quiet_minutes(job):
    """只提示等待时长，不因模型仍在思考而重发请求。"""
    if not job.get("active"):
        return 0
    minutes = int((time.time() - job.get("lastProgress", job["updated"])) / 60)
    return minutes if minutes >= 2 else 0


def register(run, active):
    with _lock:
        if active:
            _active[run] = (run.root.resolve(), run.job["project"])
        else:
            _active.pop(run, None)


def public_text(role, raw):
    from pi_factory.game import unsafe_content

    if role == "策划":
        try:
            plan = from_json(raw.lstrip().removeprefix("```json"), allow_partial="trailing-strings")
        except ValueError:
            return ""
        if not isinstance(plan, dict) or plan.get("status") not in ("ready", "clarify"):
            return ""
        raw = plan.get("reply") if isinstance(plan.get("reply"), str) else ""
    elif role == "答疑":
        raw = raw[:1800]
    else:
        return ""
    return "" if unsafe_content(raw) else raw


class Feed:
    def __init__(self):
        self.accepting = False
        self.role = self.raw = self.frame = self.caption = ""
        self.chars = self.number = 0
        self.pending = None
        self.rendering = False
        self.next_render = 0
        self.preview_note = ""
        self.section = self.tail = ""

    def start(self, role):
        if role != "监督":
            self.role = role
            self.raw = ""
            self.chars = 0
            self.section = self.tail = ""

    def delta(self, event):
        chunk = event.get("assistantMessageEvent") or {}
        if isinstance(chunk, dict) and chunk.get("type") == "toolcall_start" and self.role == "开发":
            self.section = {"project_write": "准备工程文件", "project_shell": "准备执行命令",
                            "project_playtest": "准备试玩"}.get(chunk.get("toolName"), "准备工具调用")
            return
        if not isinstance(chunk, dict) or chunk.get("type") not in ("text_delta", "toolcall_delta"):
            return
        text = chunk.get("delta")
        if not isinstance(text, str):
            return
        self.chars += len(text)
        if self.role == "原型" and chunk["type"] == "text_delta":
            # 只识别 HTML 标记，不下发或运行不完整的文档。
            document = self.tail + text.lower()
            for tag in re.findall(r"<(style|script|body|canvas|svg|html)\b", document):
                self.section = {"html": "页面结构", "body": "页面布局", "style": "样式",
                                "svg": "矢量图形", "canvas": "画布", "script": "游戏脚本"}[tag]
            self.tail = document[-10:]
        if self.role in ("策划", "答疑") and chunk["type"] == "text_delta":
            self.raw = (self.raw + text)[:18000]

    def snapshot(self, run, previous):
        with run.lock:
            job = run.job
            if self.pending and not self.rendering and time.monotonic() >= self.next_render and job["active"]:
                self.rendering = True
                self.next_render = time.monotonic() + 8
                self.preview_note = "正在隔离构建最新检查点…"
                threading.Thread(target=_render, args=(run, self.pending), daemon=True).start()
            result = dict(id=job["id"], role=self.role, chars=self.chars, section=self.section,
                          previewNote=self.preview_note,
                          quietMinutes=quiet_minutes(job),
                          seconds=int(job["seconds"]), tools=job["tools"], repairs=job["repairs"],
                          history=job["history"], timeline=deepcopy(job.get("timeline", [])),
                          number=self.number, caption=self.caption)
            raw = self.raw
            if self.frame and previous != self.number:
                result["frame"] = self.frame
        result["text"] = public_text(result["role"], raw) if raw else ""
        return result

    def tool(self, event):
        self.section = ""
        if event.get("toolName") == "project_write":
            path = (event.get("args") or {}).get("path")
            if isinstance(path, str) and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_./-]{0,119}", path):
                self.section = path

    def trial(self, event):
        if event.get("isError") or self.caption.startswith("开发自测"):
            return
        for item in event.get("result", {}).get("content", []):
            if item.get("type") == "image" and item.get("mimeType") == "image/jpeg":
                self.number += 1
                self.frame = item["data"]
                self.caption = "工程自测 · 试玩回放"
                self.pending = None
                self.preview_note = ""
                return


def checkpoint(files, digest, viewport, limit):
    from pi_factory.studio_runs import current
    run = current.get()
    if not run or not run.job["project"] or not files.get("index.html"):
        return
    if not any(name.startswith("src/") and name.endswith((".ts", ".js")) for name in files):
        return
    with run.lock:
        # 只有正在订阅工作台的用户才触发构建，较新的快照替换待处理快照。
        run.feed.pending = (files.copy(), digest, viewport, limit)


def _render(run, snapshot):
    from pi_factory import game_preview, worker

    files, digest, viewport, limit = snapshot
    feed = run.feed
    try:
        with worker.Worker(limit=limit) as build:
            build.seed(files)
            site = build.compile_site(min(12, run.cfg.build_seconds))
        if feed.pending is not snapshot or not run.job["active"]:
            return
        with tempfile.TemporaryDirectory() as folder:
            game_preview.play(site, [], Path(folder), viewport, draft=True)
            frame = thumbnail((Path(folder) / "start.png").read_bytes())
        with run.lock:
            if feed.pending is snapshot and run.job["active"]:
                publish(run, frame, "工程检查点 · "+digest[:8])
    except Exception:
        # 编写中常有未补全的依赖，预览失败不触发返修或替换上次真实画面。
        with run.lock:
            if feed.pending is snapshot:
                feed.preview_note = "此检查点暂时无法显示，等待下一次构建。"
    finally:
        with run.lock:
            if feed.pending is snapshot:
                feed.pending = None
            feed.rendering = False


def thumbnail(image):
    with Image.open(BytesIO(image)) as screen, BytesIO() as output:
        screen.thumbnail((840, 640))
        screen.convert("RGB").save(output, "JPEG", quality=78)
        return base64.b64encode(output.getvalue()).decode()


def publish(run, frame, caption):
    with run.lock:
        run.feed.pending = None
        run.feed.preview_note = ""
        run.feed.number += 1
        run.feed.frame = frame
        run.feed.caption = caption


def screenshot(image, caption):
    from pi_factory.studio_runs import current
    if sink := relay.get():
        sink(thumbnail(image), caption)
    elif (run := current.get()) and run.job["project"]:
        publish(run, thumbnail(image), caption)


async def events(root, key):
    scope = (root.resolve(), key)
    sent = {}
    # 短连接轮换，退出时不会一直等待订阅者。重连发送当前快照，绝不触发推理。
    yield ": connected\n\n"
    for tick in range(180):
        with _lock:
            runs = [run for run, project in _active.items() if project == scope]
        for run in set(runs) | set(sent):
            last = sent.get(run, {})
            data = await asyncio.to_thread(run.feed.snapshot, run, last.get("number"))
            frame = data.pop("frame", None)
            if last != data:
                sent[run] = data
                packet = dict(data, frame=frame) if frame else data
                yield "data: " + json.dumps(packet, ensure_ascii=False) + "\n\n"
            if run not in runs:
                sent.pop(run, None)
        if not runs and tick >= 10:
            return
        await asyncio.sleep(.12)
