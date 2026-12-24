"""同库同稿共用预算。工作台只记录数值、工具名和状态，不收集源码与模型正文。"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from contextvars import ContextVar

from pi_factory import studio_config, studio_skills

current = ContextVar("studio_run", default=None)
role = ContextVar("studio_role", default="原型")


def database(root):
    return sqlite3.connect(root / "operations.sqlite3", timeout=5)


def initialize(root):
    with closing(database(root)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, updated REAL NOT NULL, payload TEXT NOT NULL)""")


def recent(root):
    with closing(database(root)) as db:
        runs = [
            json.loads(row[0])
            for row in db.execute("SELECT payload FROM runs ORDER BY updated DESC LIMIT 60")
        ]
    for job in runs:
        pid = job.pop("pid", None)
        if job["active"] and pid:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                job.update(active=False, reviewing=False, stage="执行中断")
            except PermissionError:
                pass
    return runs


class BudgetError(ValueError):
    pass


class Run:
    def __init__(self, root, key, title):
        self.root = root
        self.lock = threading.RLock()
        self.start = time.monotonic()
        self.last_write = 0
        self.last_load = float("-inf")
        self.job = {
            "id": key,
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
        self.elapsed = self.job["seconds"]
        self.job.update(active=True, reviewing=False, pid=os.getpid())
        self.record("开始执行")

    def record(self, label=None, **values):
        with self.lock:
            now = time.monotonic()
            if not label and not values and now - self.last_write < 1:
                return
            self.last_write = now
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
            if event.get("type") == "message_end" and event.get("message", {}).get("role") == "assistant":
                usage = event["message"].get("usage") or {}
                total = usage.get("totalTokens") or sum(
                    usage.get(k, 0) or 0 for k in ("input", "output", "cacheRead", "cacheWrite")
                )
                if isinstance(total, int) and total > 0:
                    self.job["tokens"] += total
                elif event["message"].get("stopReason") not in ("error", "aborted"):
                    self.job["missing"] += 1
                self.record(tokens=self.job["tokens"])
            if event.get("type") == "tool_execution_end":
                self.job["tools"] += 1
                tool = event.get("toolName", "")
                if tool not in ("project_shell", "project_write", "project_skill", "project_playtest"):
                    tool = "工具"
                if tool == "project_skill":
                    name = event.get("result", {}).get("details", {}).get("skill")
                    if name in studio_skills.SKILLS and name not in self.job["skills"]:
                        self.job["skills"].append(name)
                self.record(tool + (" · 失败" if event.get("isError") else ""))


def check(force=False):
    if run := current.get():
        run.check(force)


def record(label, **values):
    if run := current.get():
        run.record(label, **values)


@contextmanager
def scope(root, key, title, initial="原型"):
    run = Run(root, key, title)
    marker = current.set(run)
    kind = role.set(initial)
    result = {"status": "执行中断"}
    try:
        yield result
    finally:
        current.reset(marker)
        role.reset(kind)
        run.record(result["status"], active=False, reviewing=False)
