"""同库同稿共用预算。工作台只记录数值、工具名和状态，不收集源码与模型正文。"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from contextvars import ContextVar
from decimal import Decimal
from functools import lru_cache

from pi_factory import costs, studio_config, studio_live, studio_skills

current = ContextVar("studio_run", default=None)
role = ContextVar("studio_role", default="原型")
_invocation = ContextVar("studio_invocation", default=None)
TOKEN_FIELDS = ("input", "output", "cacheRead", "cacheWrite")

TOOL_LABELS = {
    "project_write": "写入工程文件", "project_shell": "执行工程命令",
    "project_playtest": "开发自测", "project_skill": "读取 Skill",
    "project_image": "生成图片", "project_video": "生成视频",
    "project_music": "生成配乐", "project_sound_effect": "制作音效",
    "media_specs": "查询媒体规格", "asset_search": "搜索素材", "asset_inspect": "查看素材",
    "asset_import": "导入素材", "audio_validate": "检查音频", "audio_trim": "裁剪音频",
    "audio_adjust": "调整声音", "audio_fade": "淡入淡出", "audio_mix": "混音", "audio_loop": "循环处理",
}


def tool_action(name, args):
    """只归类用途，不保存命令、代码、路径或工具输出。"""
    if name == "project_shell" and isinstance(args, dict):
        command = str(args.get("command", "")).lstrip()
        for pattern, title in (
            (r"npm (?:run )?test\b|node --test\b", "运行测试"),
            (r"npm run build\b", "构建工程"),
            (r"(?:rg|grep|find)\b", "搜索工程"),
            (r"(?:ls|pwd|tree)\b", "查看目录"),
            (r"sed\s+-i|cat\s*>", "修改文件"),
            (r"(?:cat|sed|head|tail|wc|nl)\b", "查看文件"),
            (r"(?:node|python3?|sh)\b", "执行脚本"),
        ):
            if re.match(pattern, command):
                return title
    return TOOL_LABELS.get(name, "调用工程工具")


def group_step(rows, label, *, tool=None, actor=None):
    """按阶段归并。原始 history 仍用于后台诊断，展示记录单独按组限长。"""
    if label.startswith("工程检查点 · 工具操作") or label == "工程检查点已保存":
        return
    title = label
    if tool:
        title = "调用工具"
    elif label in ("美术指导推理", "交互设计推理", "技术设计推理", "数值设计推理"):
        title = "专业评审"
    elif label in ("监督审查中", "监督推理", "已收到审查反馈", "监督未完成"):
        title = "监督审查"
    elif label.startswith(("模型分片超时", "连接暂时中断", "正在重试模型请求", "主备切换")):
        title = "模型重试与切换"
    elif label.endswith("推理"):
        title = label.removesuffix("推理")
    elif " · " in label:
        title = label.split(" · ", 1)[0]
    row = rows[-1] if rows else None
    # 监督和开发并行，二者的交错回执不代表开发者开始了新一轮操作。
    parallel = {"调用工具", "监督审查"}
    if len(rows) > 1 and {title, rows[-1]["title"]} == parallel and rows[-2]["title"] == title:
        row = rows[-2]
    if not row or (row["title"], row["actor"]) != (title, actor):
        row = dict(id=rows[-1]["id"] + 1 if rows else 1, actor=actor, title=title, items=[], count=0)
        rows.append(row)
        del rows[:-24]
    row["count"] += 1
    for item in row["items"]:
        if item["text"] == label and item.get("tool") == tool:
            item["count"] += 1
            return item
    item = dict(text=label, count=1)
    if tool:
        item.update(tool=tool, running=0, failed=0)
    row["items"].append(item)
    del row["items"][:-40]
    return item


def timeline(job):
    if "timeline" in job:
        return job["timeline"]
    # 旧版只保留最近 24 条原始事件。只按结束事件计数，不能从检查点序号推断工具名。
    rows = []
    for label in job["history"]:
        name = label.removesuffix(" · 失败")
        if name in TOOL_LABELS or name == "工具":
            item = group_step(rows, tool_action(name, {}), tool=name)
            item["failed"] += int(label != name)
        elif label not in TOOL_LABELS.values() and label != "调用工程工具":
            group_step(rows, label)
    return rows


def database(root):
    return sqlite3.connect(root / "operations.sqlite3", timeout=5)


def initialize(root):
    with closing(database(root)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, updated REAL NOT NULL, payload TEXT NOT NULL)""")


def recent(root, *, all_runs=False):
    with closing(database(root)) as db:
        # 概览按最近活跃的作品截取，保留入选作品的全部稿件和答疑。
        sql = "SELECT payload FROM runs ORDER BY updated DESC, id"
        if not all_runs:
            sql = """
                WITH records AS (
                    SELECT id, updated, COALESCE(json_extract(payload,'$.project'), id) AS task FROM runs
                ), latest AS (
                    SELECT task FROM records GROUP BY task ORDER BY MAX(updated) DESC, task LIMIT 60
                )
                SELECT runs.payload FROM runs JOIN records USING(id) JOIN latest USING(task)
                ORDER BY runs.updated DESC, runs.id"""
        runs = [
            json.loads(row[0])
            for row in db.execute(sql)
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
        if studio_live.quiet_minutes(job):
            job["quiet"] = True
    return runs


def tasks(runs):
    """同一作品是一个任务。旧版无作品关联时独立计数，不按标题合并。"""
    groups = {}
    for row in runs:
        groups.setdefault(row.get("project") or row["id"], []).append(row)
    summaries = []
    for key, rows in groups.items():
        latest = next((r for r in rows if r["id"].startswith(key + "-")), rows[0])
        summaries.append({
            "id": key, "title": latest["title"], "updated": rows[0]["updated"],
            "stage": latest["stage"], "model": latest.get("model"), "thinking": latest.get("thinking"),
            "active": any(r["active"] for r in rows), "reviewing": any(r["reviewing"] for r in rows),
            "author": next((r.get("author") for r in rows if r.get("author")), None),
            "executions": [r["id"] for r in rows],
            "skills": sorted({s for r in rows for s in r.get("skills", [])}),
            **{field: sum(r.get(field, 0) for r in rows)
               for field in ("tokens", "missing", "seconds", "tools", "calls", "repairs")},
        })
    return summaries


@lru_cache(maxsize=128)
def _listen_evidence(path, modified, model):
    """仅缓存可公开的分类计数，不缓存作品内容或供应商报错原文。"""
    from pi_factory.sound_review import provider_error
    result = {}
    for attempt in json.loads(path.read_bytes())["attempts"]:
        check = attempt.get("audioReview", {})
        failures = check.get("listenerFailures")
        if failures is None and check.get("listener")==model:
            failures = [dict(check.get("listenerError") or {},model=model)]
        for detail in failures or []:
            if detail.get("model") != model or detail.get("cached"):
                continue
            status = detail.get("http")
            if type(status) is int and 400 <= status < 600:
                label = provider_error(status, {}).detail["reason"]
                if detail.get("reason")=="该模型在当前地区不可用":
                    label = detail["reason"]
                reason = f"HTTP {status} · {label}"
            elif detail.get("reason") in ("网络连接异常","连接或读取超时","安全连接失败","响应格式异常",
                                          "响应缺少输出","未返回试听意见","未配置试听密钥"):
                reason = detail["reason"]
            else:
                continue
            result[reason] = result.get(reason, 0) + 1
    return result


def listener_evidence(root, runs):
    """只读关联声音试听记录。老稿未保留的原因不能用最近一次失败推断。"""
    database_path = root / "studio.sqlite3"
    failed = [(r["id"], a) for r in runs for a in r.get("agents", [])
              if a["role"] == "声音试听" and a["failed"]]
    if not failed or not database_path.is_file():
        return
    try:
        with closing(sqlite3.connect(database_path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
            for key, row in failed:
                match = re.fullmatch(r"([a-f0-9]{32})-([1-9]\d*)", key)
                if not match:
                    continue
                record = db.execute("SELECT task FROM drafts WHERE project=? AND revision=?", match.groups()).fetchone()
                if not record or not re.fullmatch(r"[a-f0-9]{32}", record[0] or ""):
                    continue
                path = root / record[0] / "task.json"
                if path.is_symlink() or path.parent.is_symlink():
                    continue
                try:
                    reasons = _listen_evidence(path, path.stat().st_mtime_ns, row["model"].removeprefix("openrouter/"))
                    if sum(reasons.values()) <= row["failed"]:
                        row["failureReasons"] = reasons
                except (OSError, ValueError, TypeError, KeyError, AttributeError):
                    continue
    except sqlite3.Error:
        return  # 作品库不可用时仍显示已有用量。


def clear_interrupted(job):
    for row in job.get("timeline", []):
        for item in row["items"]:
            if item.get("running"):
                item["interrupted"] = item.get("interrupted", 0) + item["running"]
                item["running"] = 0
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
        run.feed.start(kind)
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
            run.interrupt_tools(call)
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
        self.feed = studio_live.Feed()
        self.live = set()
        self.pending_tools = {}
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
        self.job["timeline"] = timeline(self.job)
        self.job.update(active=True, reviewing=False, pid=os.getpid())
        self.record("继续本稿" if old else "开始执行")

    def record(self, label=None, *, tool_event=False, **values):
        with self.lock:
            now = time.monotonic()
            if not label and not values and now - self.last_write < 1:
                return
            self.last_write = now
            for call in self.live:
                call.update_time(now)
            self.job.update(values, seconds=round(self.elapsed + now - self.start, 2), updated=time.time())
            if label:
                self.job["lastProgress"] = self.job["updated"]
                self.job["stage"] = label
                self.job["history"] = (self.job["history"] + [label])[-24:]
                if not tool_event:
                    group_step(self.job["timeline"], label)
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

    def interrupt_tools(self, call):
        for key in list(self.pending_tools):
            if key[0] is call:
                for item in self.pending_tools.pop(key):
                    item["running"] -= 1
                    item["interrupted"] = item.get("interrupted", 0) + 1

    def track_tool(self, event, call):
        name = event.get("toolName")
        if name not in TOOL_LABELS:
            name = "工具"
        key = (call, name, event.get("toolCallId"))
        ending = event["type"] == "tool_execution_end"
        queue = self.pending_tools.get(key)
        if ending and queue:
            item = queue.pop(0)
            item["running"] -= 1
            if not queue:
                del self.pending_tools[key]
        else:
            action = tool_action(name, event.get("args"))
            item = group_step(self.job["timeline"], action, tool=name,
                              actor=call.row["role"] if call else None)
        if ending:
            item["failed"] += int(bool(event.get("isError")))
        else:
            item["running"] += 1
            self.pending_tools.setdefault(key, []).append(item)

    def observe(self, event):
        with self.lock:
            # 思考片段或空增量不意味着回复或工程已有进展。
            chunk = event.get("assistantMessageEvent")
            if event.get("type") in ("message_start","message_end","tool_execution_update") or (
                event.get("type") == "message_update" and isinstance(chunk, dict)
                and chunk.get("type") in ("text_delta","toolcall_delta") and chunk.get("delta")
            ):
                self.job["lastProgress"] = time.time()
            call = _invocation.get()
            if event.get("type") == "auto_retry_start" and role.get() != "监督":
                self.feed.start(self.feed.role)
                if "CHUANGYOU_STREAM_IDLE" in str(event.get("errorMessage", "")):
                    self.record(f"模型分片超时 · {event['delayMs']/1000:g} 秒后重试 {event['attempt']}/{event['maxAttempts']}")
                else:
                    self.record("连接暂时中断 · 等待模型重试")
            if event.get("type") == "message_start" and role.get() != "监督" and (
                (event.get("message") or {}).get("role") == "assistant"
                and (self.job["stage"] == "连接暂时中断 · 等待模型重试"
                     or self.job["stage"].startswith("模型分片超时"))
            ):
                self.record("正在重试模型请求")
            if event.get("type") == "message_update" and role.get() != "监督":
                self.feed.delta(event)
            if event.get("type") == "tool_execution_start":
                self.feed.tool(event)
                tool = event.get("toolName")
                self.track_tool(event, call)
                self.record(TOOL_LABELS.get(tool, "调用工程工具"), tool_event=True)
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
                elif tool == "project_playtest":
                    self.feed.trial(event)
                elif tool not in ("project_shell", "project_write", "project_skill", "project_playtest", "project_video",
                                "project_music", "project_sound_effect", "media_specs") and tool not in LIBRARY_TOOLS:
                    tool = "工具"
                if tool == "project_skill":
                    name = event.get("result", {}).get("details", {}).get("skill")
                    versions = getattr(self,"skill_versions",{})
                    enabled = self.cfg.enabled_uploads if self.last_load != float("-inf") else []
                    if (
                        isinstance(name, str)
                        and not event.get("isError")
                        and (name in versions if versions else name in studio_skills.SKILLS or name in enabled)
                    ):
                        reads = self.job.setdefault("skillReads", {})
                        reads[name] = reads.get(name, 0) + 1
                        if name not in self.job["skills"]:
                            self.job["skills"].append(name)
                        if name in versions:
                            self.job.setdefault("skillVersions",{})[name]=versions[name]
                self.track_tool(event, call)
                self.record(tool + (" · 失败" if event.get("isError") else ""), tool_event=True)


def comparisons(runs):
    groups = {}
    for run in runs:
        exp = run.get("experiment")
        if not exp or run["active"]:
            continue
        key = (exp["group"],exp["skill"],exp["version"],exp["arm"])
        row = groups.setdefault(key,dict(**exp,attempts=0,passed=0,reads=0,seconds=0,defects=0,
                                         repairs=0,unknown=0,usd=Decimal(0)))
        row["attempts"] += 1
        row["passed"] += int(run["stage"]=="ready")
        row["reads"] += int(run.get("skillVersions",{}).get(exp["skill"])==exp["version"])
        for attr in ("seconds","defects","repairs"):
            row[attr] += run.get(attr,0)
        rows = run.get("agents",[]) + run.get("imageUsage",[])
        if not rows or run.get("missing") or any(item.get("unknownCost") or not item.get("knownCost") for item in rows):
            row["unknown"] += 1
        row["usd"] += sum(Decimal(item.get("usd","0")) for item in rows)
    for row in groups.values():
        row["perPass"] = str(row["usd"]/row["passed"]) if row["passed"] and not row["unknown"] else None
        row["usd"] = str(row["usd"])
        row["seconds"] = round(row["seconds"],1)
    return list(groups.values())


def check(force=False):
    if run := current.get():
        run.check(force)


def record(label, **values):
    if run := current.get():
        run.record(label, **values)


@contextmanager
def scope(root, key, title, initial="原型", *, project=None, author=None):
    run = Run(root, key, title, project, author)
    studio_live.register(run, True)
    marker = current.set(run)
    kind = role.set(initial)
    result = {"status": "执行中断"}
    try:
        yield result
    finally:
        current.reset(marker)
        role.reset(kind)
        try:
            with run.lock:
                run.interrupt_tools(None)
                run.record(result["status"], active=False, reviewing=False)
        finally:
            studio_live.register(run, False)
