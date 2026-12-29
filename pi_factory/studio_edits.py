"""正式工程的参数、版本历史和试玩证据。所有输入限制在当前作品。"""
import base64
import json
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from pi_factory import engineering, game_preview, project_storage

PATH = "assets/parameters.json"
Number = Annotated[float, Field(ge=-1e9, le=1e9, allow_inf_nan=False)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Parameter(Strict):
    label: str = Field(min_length=1, max_length=40)
    unit: str = Field(max_length=14)
    min: Number
    max: Number
    step: Number = Field(ge=0.00000001)
    default: Number
    value: Number

    def check(self, value):
        if not self.min <= value <= self.max or (Decimal(str(value)) - Decimal(str(self.min))) % Decimal(str(self.step)):
            raise ValueError(f"{self.label} 超出范围或不符合步长")


class Edit(Strict):
    revision: int = Field(ge=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    action: Literal["preview", "save", "undo", "redo"]
    values: dict[str, Number] = Field(default_factory=dict, max_length=32)


Coord = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class Mark(Strict):
    task: str = Field(pattern=r"^[0-9a-f]{32}$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    file: str = Field(max_length=100)
    box: list[Coord] = Field(min_length=4, max_length=4)
    errors: list[str] = Field(default_factory=list, max_length=4)


def annotation(root, project, mark):
    from io import BytesIO
    from PIL import Image
    state = version(root,project,mark.task)
    if state["candidate"]["sha256"] != mark.sha256:
        raise HTTPException(409,"标注的版本已变化")
    detail = describe(root,project,mark.task)
    frame = next((s for s in detail["frames"] if s["file"]==mark.file),None)
    if not frame:
        raise HTTPException(422,"请选择本版验收画面")
    content = screenshot(root,state,mark.file)
    out = BytesIO()
    with Image.open(BytesIO(content)) as image:
        image.thumbnail((960,960))
        image.convert("RGB").save(out,"JPEG",quality=84)
    return {**frame, "actions":frame["actions"][-8:], "task":mark.task,"sha256":mark.sha256,
            "box":mark.box,"errors":[s[:180] for s in mark.errors]}, {
                "type":"image","mimeType":"image/jpeg","data":base64.b64encode(out.getvalue()).decode()}


def parameters(files, changes=None):
    if PATH not in files:
        if changes:
            raise ValueError("本版没有可调整的参数")
        return {}
    if len(files[PATH]) > 16384:
        raise ValueError("参数文件过大")
    specs = TypeAdapter(dict[Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,39}$")], Parameter]).validate_json(
        files[PATH], strict=True)
    if not 1 <= len(specs) <= 32 or (changes and set(changes) - specs.keys()):
        raise ValueError("请检查参数名称与数量")
    for name, item in specs.items():
        item.check(item.default)
        item.check(item.value)
        if changes and name in changes:
            item.check(changes[name])
            item.value = changes[name]
    return {k:v.model_dump() for k,v in specs.items()}


def version(root, project, task):
    from pi_factory.studio import task_data
    if not any(v["id"] == task and v["status"] == "preview_ready" and v["kind"] == "project"
               for v in project["versions"]):
        raise HTTPException(409, "请选择本作品已通过验收的正式版本")
    state = task_data(root, task)
    if state["approval"]["project"] != project["id"]:
        raise HTTPException(409, "版本归属不匹配")
    return state


def links(project, task):
    ids = [v["id"] for v in project["versions"] if v["status"] == "preview_ready" and v["kind"] == "project"]
    msg = next(m for m in project["messages"] if m["task"] == task)
    return msg["ai"].get("historyEdit", {"undo":ids[:ids.index(task)], "redo":[]})


def file_changes(old, files):
    return [{"name": k, "kind": "新增" if k not in old else "移除" if k not in files else "修改"}
            for k in sorted(files.keys() | old.keys()) if old.get(k) != files.get(k)]


def compare_checkpoint(root, project, task):
    """只比较本作品中本稿实际采用的基线和当前检查点，未交付也可查看文件清单。"""
    from pi_factory.studio import task_data

    ids = {v["id"] for v in project["versions"] if v.get("kind") == "project"}
    if task not in ids:
        raise HTTPException(404, "未找到本作品的正式版本")
    current = task_data(root, task)
    base = current.get("baseline") or {}
    if base.get("id") not in ids or not current.get("source"):
        raise HTTPException(409, "尚无可对比的工程检查点")
    prior = task_data(root, base["id"])
    if any(item["approval"]["project"] != project["id"] for item in (current, prior)):
        raise HTTPException(409, "版本归属不匹配")
    old = engineering.source_files(root/base["id"], base)
    files = engineering.source_files(root/task, current["source"])
    return dict(changes=file_changes(old, files), total=len(files), baseline=base["id"],
                source=current["source"]["sha256"])


def describe(root, project, task):
    state = version(root, project, task)
    files = engineering.source_files(root/task, state["source"])
    history = links(project, task)
    old = {}
    previous = [v for v in project["versions"][:next(i for i,v in enumerate(project["versions"]) if v["id"]==task)]
                if v["status"]=="preview_ready" and v["kind"]=="project"]
    if previous:
        ref = previous[-1]["id"]
        old = engineering.source_files(root/ref, version(root, project, ref)["source"])
    tests = state["attempts"][-1].get("tests", [])
    frames = []
    for t in tests:
        if "case" not in t:
            for i in [0, *game_preview.sample_steps(t["steps"])]:
                frames.append({"file": f"{t['view']}-{i}.png", "view": t["view"], "step":i,
                               "actions":[s["action"] for s in t["steps"][:i]]})
        elif name := t.get("gestureFrame"):
            i = next(j for j,s in enumerate(t["steps"],1) if "drag" in s["action"])
            frames.append({"file": name, "view": t["view"], "step":i,
                           "actions":[s["action"] for s in t["steps"][:i]]})
    return dict(parameters=parameters(files), undo=bool(history["undo"]), redo=bool(history["redo"]),
                frames=frames, assets=[{"name":k,"bytes":len(v)} for k,v in files.items()
                                        if k.startswith("assets/") and k != PATH],
                changes=file_changes(old, files))


def screenshot(root, state, name):
    folder = root/state["id"]/str(int(state["attempts"][-1]["number"]))
    files = project_storage.evidence(folder)
    if "/" in name or not name.endswith(".png") or name not in files:
        raise HTTPException(404, "此版本没有对应的截图")
    return files[name]


def prepare(root, project, task, edit):
    state = version(root, project, task)
    if (project["revision"] != edit.revision or state["candidate"]["sha256"] != edit.sha256
            or project["messages"][-1]["task"] != task):
        raise HTTPException(409, "版本已变化，请刷新并在最新稿调整")
    history = links(project, task)
    action = edit.action
    if action in ("undo","redo"):
        if not history[action] or edit.values:
            raise HTTPException(409, "没有可恢复的版本")
        other = "redo" if action=="undo" else "undo"
        origin = history[action][-1]
        state = version(root, project, origin)
        history = {action:history[action][:-1], other:history[other]+[task]}
        title = ("撤销" if action=="undo" else "重做") + " · 恢复第 " + str(state["approval"]["revision"]) + " 稿"
    else:
        files = engineering.source_files(root/task, state["source"])
        updated = parameters(files, edit.values)
        if not updated or (action=="save" and updated == parameters(files)):
            raise ValueError("没有参数变化")
        if action=="preview":
            return base64.urlsafe_b64encode(json.dumps(edit.values).encode()).decode()
        history = {"undo":history["undo"]+[task], "redo":[]}
        title = "调参 · " + "、".join(f"{updated[k]['label']} {v:g}{updated[k]['unit']}" for k,v in edit.values.items())
    return dict(historyEdit=history, values=edit.values, title=title, base=state)
