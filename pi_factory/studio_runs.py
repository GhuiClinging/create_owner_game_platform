"""同库同稿共用预算。工作台只记录数值、工具名和状态，不收集源码与模型正文。"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from contextvars import ContextVar
from decimal import Decimal

from pi_factory import costs, studio_config, studio_skills

current = ContextVar("studio_run", default=None)
role = ContextVar("studio_role", default="原型")
_invocation = ContextVar("studio_invocation", default=None)
TOKEN_FIELDS = ("input", "output", "cacheRead", "cacheWrite")


def database(root):
    return sqlite3.connect(root / "operations.sqlite3", timeout=5)


def initialize(root):
    with closing(database(root)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, updated REAL NOT NULL, payload TEXT NOT NULL)""")


def recent(root, *, all_runs=False):
    with closing(database(root)) as db:
        runs = [
            json.loads(row[0])
            for row in db.execute(
                "SELECT payload FROM runs ORDER BY updated DESC LIMIT ?", (-1 if all_runs else 60,)
            )
        ]
    for job in runs:
        pid = job.pop("pid", None)
        if job["active"] and pid:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                job.update(active=False, reviewing=False, stage="执行中断")
                clear_interrupted(job)
            except PermissionError:
                pass
    return runs


def clear_interrupted(job):
    for row in job.get("agents", []):
        if row["running"]:
            row["failed"] += row["running"]
            row["unknownCost"] += row["running"]
            row["running"] = 0


class Invocation:
    """一次 pi 调用对应一个角色与已选渠道。多轮工具只累计结束事件。"""

    def __init__(self, job, kind, choice):
        identity = dict(role=kind, model=choice.model, thinking=choice.thinking)
        rows = job.setdefault("agents", [])
        for row in rows:
            if all(row[k] == v for k, v in identity.items()):
                break
        else:
            row = dict(
                **identity,
                calls=0,
                failed=0,
                running=0,
                seconds=0,
                tools=0,
                messages=0,
                tokens=0,
                missing=0,
                usd="0",
                knownCost=0,
                unknownCost=0,
                **dict.fromkeys(TOKEN_FIELDS, 0),
            )
            rows.append(row)
        self.row = row
        self.terminal = False
        self.tick = time.monotonic()
        row["calls"] += 1
        row["running"] += 1

    def update_time(self, now):
        self.row["seconds"] = round(self.row["seconds"] + now - self.tick, 6)
        self.tick = now

    def message(self, event, total, parts):
        row = self.row
        self.terminal = event["message"].get("stopReason") in ("stop", "error", "aborted")
        row["messages"] += 1
        row["tokens"] += total
        if not total:
            row["missing"] += 1
        for key, value in parts.items():
            row[key] += value
        amount = costs.extract_cost_event(event).amount
        # pi 也可能在未收到计量的失败回执上填充全零占位。
        if amount is None or (not amount and not total):
            row["unknownCost"] += 1
        else:
            row["knownCost"] += 1
            row["usd"] = costs.decimal_text(Decimal(row["usd"]) + amount)


@contextmanager
def agent(kind, choice):
    run = current.get()
    if run is None:
        yield
        return
    with run.lock:
        call = Invocation(run.job, kind, choice)
        run.live.add(call)
        run.job["calls"] += 1
        if kind != "监督":
            run.job.update(model=choice.model, thinking=choice.thinking)
        run.record(kind + "推理")
    marker = _invocation.set(call)
    completed = False
    try:
        yield
        completed = True
    finally:
        _invocation.reset(marker)
        with run.lock:
            call.update_time(time.monotonic())
            run.live.remove(call)
            call.row["running"] -= 1
            if not completed:
                call.row["failed"] += 1
            if not call.terminal:
                call.row["unknownCost"] += 1
                call.row["missing"] += 1
            run.record(calls=run.job["calls"])


def image_usage(job, event):
    # 按实际尝试的渠道和尺寸累计。模型推理已包含工具等待，不重复累加生图时间。
    rows = job.setdefault("imageUsage", [])
    for item, cost in costs.image_attempts(event):
        model, size = item["model"], item["size"]
        requested = item["requested"]
        row = next((r for r in rows if r["model"] == model and r["size"] == size and r["requested"] == requested), None)
        if row is None:
            row = dict(
                role="图片生成", model=model, size=size, requested=requested, imageCalls=0, images=0, imageSeconds=0,
                imageTokens=0, knownCost=0, unknownCost=0, usd="0",
            )
            rows.append(row)
        row["imageCalls"] += 1
        row["images"] += int(item["success"])
        row["imageSeconds"] += item["seconds"]
        billing = item.get("billing") or {}
        row["imageTokens"] += billing.get("usage", {}).get("totalTokens", 0)
        if cost is None:  # 供应商明确未计费的拒绝
            row["knownCost"] += 1
        else:
            if cost.amount is not None:
                row["knownCost"] += 1
                row["usd"] = costs.decimal_text(Decimal(row["usd"]) + cost.amount)
            if cost.byok or cost.amount is None:
                row["unknownCost"] += 1


class BudgetError(ValueError):
    pass


class Run:
    def __init__(self, root, key, title, project, author):
        self.root = root
        self.live = set()
        self.lock = threading.RLock()
        self.start = time.monotonic()
        self.last_write = 0
        self.last_load = float("-inf")
        self.job = {
            "id": key,
            "project": project,
            "author": author,
            "agents": [],
            "title": title[:48],
            "seconds": 0,
            "tokens": 0,
            "tools": 0,
            "repairs": 0,
            "calls": 0,
            "skills": [],
            "history": [],
            "missing": 0,
        }
        with closing(database(root)) as db:
            old = db.execute("SELECT payload FROM runs WHERE id=?", (key,)).fetchone()
            if old:
                self.job = json.loads(old[0])
                clear_interrupted(self.job)
        self.elapsed = self.job["seconds"]
        self.job.update(active=True, reviewing=False, pid=os.getpid())
        self.record("开始执行")

    def record(self, label=None, **values):
        with self.lock:
            now = time.monotonic()
            if not label and not values and now - self.last_write < 1:
                return
            self.last_write = now
            for call in self.live:
                call.update_time(now)
            self.job.update(values, seconds=round(self.elapsed + now - self.start, 2), updated=time.time())
            if label:
                self.job["stage"] = label
                self.job["history"] = (self.job["history"] + [label])[-8:]
            with closing(database(self.root)) as db, db:
                db.execute(
                    "INSERT OR REPLACE INTO runs VALUES(?,?,?)",
                    (self.job["id"], self.job["updated"], json.dumps(self.job, ensure_ascii=False)),
                )

    def check(self, force=False):
        with self.lock:
            now = time.monotonic()
            if force or now - self.last_load >= 0.5:
                self.cfg = studio_config.load()
                self.last_load = now
            cfg = self.cfg
            self.record()
            if cfg.max_seconds and self.elapsed + now - self.start >= cfg.max_seconds:
                raise BudgetError("达到本稿累计时长预算，请在管理后台调整后重试")
            if cfg.max_tokens and self.job["tokens"] >= cfg.max_tokens:
                raise BudgetError("达到本稿累计 Token 预算，请在管理后台调整后重试")
            if cfg.max_tokens and self.job["missing"]:
                raise BudgetError("模型缺少用量回执，Token 预算无法确认，请先核对用量")

    def count(self, key):
        with self.lock:
            self.job[key] += 1

    def observe(self, event):
        with self.lock:
            call = _invocation.get()
            if event.get("type") == "message_end" and event.get("message", {}).get("role") == "assistant":
                usage = event["message"].get("usage")
                usage = usage if isinstance(usage, dict) else {}

                def units(key):
                    value = usage.get(key)
                    return value if type(value) is int and value > 0 else 0

                parts = {k: units(k) for k in TOKEN_FIELDS}
                total = units("totalTokens") or sum(parts.values())
                if call in self.live:
                    call.message(event, total, parts)
                if total:
                    self.job["tokens"] += total
                elif event["message"].get("stopReason") not in ("error", "aborted"):
                    self.job["missing"] += 1
                self.record(tokens=self.job["tokens"])
            if event.get("type") == "tool_execution_end":
                self.job["tools"] += 1
                if call in self.live:
                    call.row["tools"] += 1
                from pi_factory.asset_tool import TOOLS as LIBRARY_TOOLS

                tool = event.get("toolName", "")
                if tool == "project_image":
                    image_usage(self.job, event)
                elif tool not in ("project_shell", "project_write", "project_skill", "project_playtest", "project_video",
                                "project_music", "project_sound_effect", "media_specs") and tool not in LIBRARY_TOOLS:
                    tool = "工具"
                if tool == "project_skill":
                    name = event.get("result", {}).get("details", {}).get("skill")
                    enabled = self.cfg.enabled_uploads if self.last_load != float("-inf") else []
                    if (
                        isinstance(name, str)
                        and (name in studio_skills.SKILLS or name in enabled)
                        and name not in self.job["skills"]
                    ):
                        self.job["skills"].append(name)
                self.record(tool + (" · 失败" if event.get("isError") else ""))


def check(force=False):
    if run := current.get():
        run.check(force)


def record(label, **values):
    if run := current.get():
        run.record(label, **values)


@contextmanager
def scope(root, key, title, initial="原型", *, project=None, author=None):
    run = Run(root, key, title, project, author)
    marker = current.set(run)
    kind = role.set(initial)
    result = {"status": "执行中断"}
    try:
        yield result
    finally:
        current.reset(marker)
        role.reset(kind)
        run.record(result["status"], active=False, reviewing=False)
