"""从创游工作台下载已交付的两份 ZIP，重新构建并验证，不生成或改写游戏。"""

from __future__ import annotations

import argparse
import hashlib
from http.client import IncompleteRead
import json
import re
import tempfile
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

from pi_factory import game_preview, quality, worker


def history(project):
    """按实际复用的工程查回原型。允许从中断的工程检查点继续。"""
    versions = {v["id"]: v for v in project["versions"]}
    chain = []
    task = project["messages"][-1]["task"]
    for revision, draft in reversed(list(enumerate(project["messages"], 1))):
        if draft["task"] != task:
            continue
        job = draft["ai"]
        version = versions[task]
        chain.append(
            {
                "revision": revision,
                "task": task,
                "authorization": job["authorization"],
                "tools": sum(
                    a.get("metrics", {}).get("development", {}).get("tools", 0) for a in version["evidence"]
                ),
            }
        )
        ref = job.get("reference")
        if ref:
            if not 0 < ref["revision"] < revision:
                raise ValueError("原型稿号无效")
            prototype = project["messages"][ref["revision"] - 1]
            if (
                prototype["task"] != ref["task"]
                or prototype["ai"]["stage"] != "ready"
                or prototype["ai"]["plan"] != job["plan"]
                or job["authorization"] != "prototype"
            ):
                raise ValueError("原型、方案与正式版本的确认关系不一致")
            return {"prototype": ref, "history": chain[::-1]}
        if job.get("authorization") == "prototype":
            raise ValueError("缺少已确认的原型")
        task = version.get("baseline")
        if not task:
            return {"history": chain[::-1]}
    raise ValueError("缺少可追溯的上游工程")


def read_delivery(raw, kind):
    """截图使用与生产端相同的独立上限。逐张校验 CRC，不送到复建容器。"""
    with ZipFile(BytesIO(raw)) as z:
        if len(z.infolist()) > 4096 or len(set(z.namelist())) != len(z.infolist()):
            raise ValueError("ZIP 文件过多或存在重复文件")
        screenshots = {i.filename for i in z.infolist() if kind == "source"
                       and re.fullmatch(r"screenshots/[\w-]+\.png", i.filename)}
        code = [i for i in z.infolist() if i.filename not in screenshots]
        if (len(code) > 800 or sum(i.file_size for i in code) > 128 * worker.MIB
                or sum(z.getinfo(k).file_size for k in screenshots) > game_preview.SCREENSHOT_LIMIT):
            raise ValueError("压缩包超出复验容量")
        for name in screenshots:
            with z.open(name) as stream:
                while stream.read(worker.MIB):
                    pass
        return {i.filename:z.read(i) for i in code}


def verify(origin, key, evidence, *, webkit=False):
    if not re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}", origin) or not re.fullmatch(r"[a-f0-9]{32}", key):
        raise ValueError("请提供本机工作台地址及项目编号")

    def get(suffix=""):
        request = Request(f"{origin}/api/projects/{key}{suffix}", headers={"X-Studio-Request": "studio"})
        for retry in (False, True):
            try:
                with urlopen(request, timeout=60) as r:
                    return r.read()
            except (IncompleteRead, ConnectionError, TimeoutError):
                if retry:
                    raise

    project = json.loads(get())
    current = project["messages"][-1]
    job = current.get("ai") or {}
    if job.get("kind") != "project" or job.get("stage") != "ready":
        raise ValueError("当前稿尚未完成正式工程验收")
    version = next(v for v in project["versions"] if v["id"] == current["task"])
    proof = {
        "id": key,
        "task": version["id"],
        "authorization": job["authorization"],
        "revision": project["revision"],
    }
    proof.update(history(project))
    evidence.mkdir(parents=True, exist_ok=False)
    archives = {}
    for kind in ("source", "web"):
        raw = get(f"/versions/{version['id']}/download/{kind}")
        expected = version.get("downloads", {}).get(kind)
        if expected and hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"{kind} 下载内容与交付记录不一致")
        archives[kind] = read_delivery(raw, kind)
        (evidence / f"{kind}.zip").write_bytes(raw)

    src = archives["source"]
    if not {"TEST_REPORT.md", "GAME_DESIGN.md", "README.md", "assets-manifest.json"} <= src.keys():
        raise ValueError("缺少交付资料")
    template = {name: src[name] for name in worker.TEMPLATE}
    if template != {name: (worker.ENGINE / name).read_bytes() for name in worker.TEMPLATE} and (
        game_preview.fingerprint(template) not in {
            "6dbc19d8b49a848495df8bf288ce400a3eafde9f09c8a9201f5454506cc6e224",
            "1bedffe9b8bc54cfe9306eb81d5074de387b238fc468077001230901d76b3c30",
        }
    ):
        raise ValueError("本机工具链与该版本不一致")
    with worker.Worker() as build:
        build.seed(src)
        rebuilt = build.verify()
        proof["rebuild"] = build.metrics()
    if rebuilt != archives["web"] or game_preview.fingerprint(rebuilt) != version["sha256"]:
        raise ValueError("源码的独立构建和 Web 成品不一致")
    proof["web"] = version["sha256"]
    suite = version.get("acceptance")
    if suite:
        saved = json.loads(src["acceptance.json"])
        if saved != suite:
            raise ValueError("源码包中的独立用例与本稿不一致")
        quality.validate({k:suite[k] for k in ("cases","manual","ruleChecks") if k in suite}, suite["requirements"])
        if suite.get("ruleChecks"):
            expected_rules = {}
            quality.apply_rules(expected_rules, suite["ruleChecks"])
            if src.get(quality.RULE_FILE) != expected_rules[quality.RULE_FILE]:
                raise ValueError("源码包中的独立规则断言与本稿不一致")
        proof["acceptance"] = suite
    if json.loads(src.get("media-review.json", b"null")) != version["evidence"][-1].get("media"):
        raise ValueError("媒体核对结果与本稿不一致")
    extra = json.loads(src.get("repair-cases.json", b"[]"))
    if extra != version["evidence"][-1].get("repairCases", []):
        raise ValueError("返修路径与本稿不一致")
    cases = [*(suite or {}).get("cases", []), *extra]
    proof["steps"] = game_preview.verify_game(
        archives["web"],
        game_preview.scenarios(src["play.json"]),
        evidence,
        version["viewport"],
        lambda: False,
        cases=cases,
    )
    rules = (suite or {}).get("ruleChecks")
    proof["sharedModules"] = quality.shared_modules(build.tested, proof["steps"], rules)
    if webkit:
        folder = evidence / "webkit"
        folder.mkdir()
        proof["webkit"] = game_preview.verify_game(
            archives["web"], game_preview.scenarios(src["play.json"]), folder,
            version["viewport"], lambda: False, cases=cases, engine="webkit")
        quality.shared_modules(build.tested, proof["webkit"], rules)
    proof["attempts"] = version["evidence"]
    (evidence / "verification.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2))
    return proof


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("origin")
    p.add_argument("project")
    p.add_argument("--output", type=Path)
    p.add_argument("--webkit", action="store_true", help="在 Chromium 通过后追加 WebKit 全套回放")
    args = p.parse_args()
    directory = args.output or Path(tempfile.mkdtemp(prefix="chuangyou-")) / "result"
    result = verify(args.origin, args.project, directory, webkit=args.webkit)
    print("构建一致，复验通过", result["task"], directory)
