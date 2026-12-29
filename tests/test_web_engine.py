"""真实隔离工具链使用显式开关和离线模型，绝不读用户作品。"""

import base64
import json
import os
import time
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

import pytest

from pi_factory import engineering, game, game_preview, quality, studio_runs, worker
from tests.test_creation import HTML, READY, message, wait
from tests.test_studio import call, rejected, choose_project

pytest_plugins = ["tests.test_studio", "tests.test_creation"]


def confirmation(p):
    v = p["versions"][-1]
    return {
        "task": v["id"],
        "sha256": v["sha256"],
        "revision": p["revision"],
        "token": p["messages"][-1]["ai"]["token"],
    }


def test_rpc_invalid_suffix_stays_in_worker_until_corrected(tmp_path, monkeypatch):
    import sys

    saved = []
    dev = worker.Worker(lambda files, step: saved.append((files, step)))
    bad = {"src/main.ts.bak": b"private-file-body"}
    good = {"src/main.ts": b"valid"}
    versions = iter([bad, bad, good])
    monkeypatch.setattr(dev, "files", lambda: worker.validate(next(versions)))
    script = """
import json
assert json.loads(input())['type']=='prompt'
for i in range(3):
    print(json.dumps({'type':'tool_execution_end','toolName':'project_shell'}),flush=True)
    if i==0:
        event=json.loads(input())
        assert event['type']=='steer' and 'src/main.ts.bak' in event['message']
        assert 'private-file-body' not in event['message']
print(json.dumps({'type':'agent_end'}),flush=True)
"""
    proc = game.rpc_turn([sys.executable, "-c", script], tmp_path, {}, "test", lambda: False, dev.checkpoint)
    assert proc.returncode == 0 and saved == [(good, 3)]
    assert not dev.pending_file_error
    with pytest.raises(worker.UnsupportedFile):
        worker.validate(bad)
    with pytest.raises(ValueError, match="路径"):
        worker.validate({"../file.bak":b""})


def test_retry_only_resends_validation_feedback_to_qa(service, monkeypatch):
    from pi_factory import creation
    from tests.test_creation import action

    prompts = []

    def reply(prompt, receipt):
        prompts.append(prompt)
        if prompt.startswith(creation.PLAN_PROMPT):
            return json.dumps(READY)
        assert prompt.startswith(quality.PLAN)
        return json.dumps({"cases": [{
            "name": "点击", "covers": ["R1"],
            "steps": [{"click": "#private-value", "reachable": "#next"}],
        }]})

    monkeypatch.setattr(game, "ask_pi", reply)
    key = call(service, "messages", message("full"))["id"]
    failed = wait(service, key, "failed")
    assert len(prompts) == 4 and "上次用例校验问题" not in prompts[1]
    assert "上次用例校验问题" in prompts[2] and "#private-value" not in prompts[2]
    if os.getenv("LINKCAT_TEST_BROWSER")=="1":
        from playwright.sync_api import expect, sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=game_preview.browser_path(),chromium_sandbox=True)
            page = browser.new_page()
            page.goto(service)
            choose_project(page,key)
            expect(page.locator("body")).to_contain_text("最近保存 · 本稿方案")
            expect(page.locator("body")).to_contain_text("自动纠正已用尽")
            with page.expect_response(lambda r:r.url.endswith("/"+key+"/decision")) as response:
                page.get_by_role("button",name="继续设计验收用例").first.click()
            assert response.value.ok
            browser.close()
    else:
        call(service, "projects/" + key + "/decision", action(failed, "retry"))
    wait(service, key, "failed")
    assert len(prompts) == 7
    assert "上次用例校验问题" in prompts[-1] and "第 1 条用例第 1 步" in prompts[-1]
    assert "#private-value" not in prompts[-1]


def test_only_confirm_current_approved_prototype(service, calls, tmp_path, monkeypatch):
    from tools.verify_studio_delivery import history

    key = call(service, "messages", message("direct"))["id"]
    path = "projects/" + key + "/confirm-prototype"
    p = wait(service, key, "ready")
    check = confirmation(p)
    rejected(409, service, path, dict(check, sha256="1" * 64))
    rejected(409, service, path, dict(check, task="2" * 32))
    assert len(calls) == 2

    def stop(task, state, notify, cancelled):
        state.update(status="failed", attempts=[{"number": 1, "error": "离线验证"}])
        return state

    monkeypatch.setattr(engineering, "develop", stop)
    call(service, path, check)
    rejected(409, service, path, check)
    done = wait(service, key, "failed")
    assert done["revision"] == 2 and done["versions"][0]["status"] == "preview_ready"
    job = done["messages"][-1]["ai"]
    assert job["plan"] == p["messages"][-1]["ai"]["plan"]
    assert job["reference"]["task"] == check["task"]
    assert job["kind"] == "project" and job["authorization"] == "prototype"
    from pi_factory import project_storage
    ref = project_storage.get(f"checkpoints/{job['reference']['id']}/confirmed")
    assert "index.html" not in ref
    assert "preview.json" in ref
    legacy = {**ref, "index.html": b"<script>legacyPrototype()</script>", "start.png": b"screen"}
    old = {**job["reference"], "sha256": game_preview.fingerprint(legacy)}
    with monkeypatch.context() as patch:
        patch.setattr(project_storage, "get", lambda name: legacy)
        shots = engineering.confirmed_files(tmp_path, {"reference": old})
        assert shots == {k:v for k,v in legacy.items() if k.endswith(".png")}
        legacy["index.html"] = b"changed"
        with pytest.raises(ValueError, match="原型参考已变化"):
            engineering.confirmed_files(tmp_path, {"reference": old})
    assert len(calls) == 2
    base = done["versions"][-1]["id"]
    done["messages"].append({"task": "patch", "ai": {"authorization": "direct"}})
    done["versions"].append({"id": "patch", "baseline": base, "evidence": []})
    chain = history(done)
    assert chain["prototype"]["task"] == check["task"]
    assert [step["task"] for step in chain["history"]] == [base, "patch"]
    done["versions"][-1]["baseline"] = "patch"
    with pytest.raises(ValueError, match="上游工程"):
        history(done)


@pytest.mark.parametrize(
    "path",
    [
        "../other.ts",
        "a/.hidden.ts",
        "/root.ts",
        "a//b.ts",
        "a\\b.ts",
        "node_modules/x.js",
        "a.txt/../../b.js",
    ],
)
def test_dangerous_paths(path):
    with pytest.raises(ValueError):
        worker.validate({path: b"ok"})


def test_invalid_play_contract():
    for payload in (
        [],
        [{}] * 2,
        [{"click": "#id", "run": "alert(1)"}] * 2,
        [{"click": "#id", "color": "#c", "at": [1, 2]}] * 2,
        [{"click": "#id", "items": ".item", "count": True}] * 2,
        [{"click": "#id", "items": ".item", "count": -1}] * 2,
    ):
        with pytest.raises(game_preview.PlayError):
            game_preview.scenarios(json.dumps(payload))


# 本地编码的 0.1 秒伪随机噪声，仅测试 MP3 解码和分片传输。
MP3 = "//M4xAAL+AL+X0AQAGm4y64624ixafeXD74nBBzpQEHYIVv+CHLv4Y//KAgCGCDvE7/8H/lz/1/hj/BAMLW67VXK3Y/6RaB3MEyagu5glYVYQkIoioHouBCRKPKDRQuwigrHCyoI7sUbYIWI//M4xC8f2g8SU4lAACIdC52YSpN9QMWVKEgqxBhhkGxSSMVIg2ll14WdNHp/0nvWhw2kJWrquoS5uHGn3kQETVCzUhgUFwybLiyBOtvBOeAonVcE1nQaC4t/yH/CdbgiMPhIrsVddjMemXhh//M4xA4XqvsIAYMYAGX+rueep5qp24opQR3ZRRpKUYy6R/TtRswpSOfkW6NfbzlCc+F1MsjVq0hIWzNUgNvKGczuVjtftkmTD9DBxdx8ir0j+6jrBMeZB8Ps/0f8ujBJJGZE0kVgAAE6at/M//M4xA4Ykh8SU4ZAAJsaKNBNNqTYpgtzKwPWCx7DS8p2GQa9XRqEzS1CPN8lMzjX7WViY15njie5X/+Znmauvvt+f5qV/XVe/nrxkVaxumCtiCN61vJIUKoJvqt4//u/5apRZ8A4F7xSInyR//M4xAoXyy6AAYpoADQT78nDBAnokv+FxDaHcSxj/5eMzUkSCFu//DlEuYKLx3//uJ6O0eIW4dxSJIcX//5TJUxQXWyJkTS7///+gTSRPEkTj4no7SCJ8OItOJf////l0LdVTEFNRTQuMFVV"

QA = {"cases": [{"name": "颜色切换与恢复", "covers": ["R1"],
                 "steps": [{"click": "button", "color": "button"}] * 2}]}
VISUAL = {"blocker": False, "feedback": "主操作清晰", "evidence": ["390x844-touch-0.png"]}
PATCH = dict(status="ready",reply="局部优化",strategy="patch",changes=dict(
    scope="优化按钮",areas=["interaction"],checks=READY["checks"]))
AUDIT = dict(scope=True,preserved=True,verified=["R1"],feedback="核对 R1 的按钮切换与复原")


GAME = {
    "index.html": '<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="style.css"><button>按我</button><script type="module" src="main.js"></script>',
    "style.css": "button{background:gold;width:90vw;height:90vh}",
    "src/main.ts": """import {next} from './rules.js'
const b=document.querySelector('button')
b.onclick=()=>{b.style.background=next(b.style.background)}""",
    "src/rules.ts": "export const next=(c:string)=>c==='pink'?'gold':'pink'",
    "tests/rules.test.mjs": """import assert from 'node:assert/strict'
import test from 'node:test'
import {next} from '../dist/rules.js'
test('toggle',()=>{assert.equal(next('gold'),'pink');assert.equal(next('pink'),'gold')})""",
    "play.json": json.dumps([{"click": "button", "color": "button"}] * 2),
}


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker 和 Chrome")
def test_workbench_real_draft_and_version_switch(service, monkeypatch, tmp_path):
    import threading
    from playwright.sync_api import sync_playwright, expect
    from pi_factory import creation

    finish = threading.Event()
    advance = threading.Event()
    def respond(prompt, receipt, **options):
        if prompt.startswith(creation.PLAN_PROMPT):
            return json.dumps(dict(READY, reply="本次保留颜色切换。"*30,ruleRisks=["颜色复原"]))
        if prompt.startswith(quality.PLAN):
            return json.dumps(dict(QA,ruleChecks=[dict(kind="boundary", name="颜色复原", fn="next",
                samples=[dict(args=["gold"],expected="pink"),dict(args=["pink"],expected="gold")])]))
        if prompt.startswith(quality.VISUAL):
            return json.dumps(VISUAL)
        if dev := options.get("worker"):
            dev.seed({k:v.encode() for k,v in GAME.items()})
            dev.checkpoint({"type":"tool_execution_end","toolName":"project_write"})
            run = studio_runs.current.get()
            with studio_runs.agent("开发", game.studio_config.load()):
                for i in range(22):
                    if i == 20:
                        advance.wait(35)
                    tool = "project_write" if i==21 else "project_shell"
                    run.observe(dict(type="tool_execution_start",toolName=tool,args={"command":"cat hidden-command"}))
                    run.observe(dict(type="tool_execution_end",toolName=tool,isError=i==20))
                    run.record("工程检查点已保存")
                finish.wait(40)
            return "done"
        return HTML

    monkeypatch.setattr(game,"ask_pi",respond)
    key=call(service,"messages",message("direct"))["id"]
    prototype=wait(service,key,"ready")["versions"][0]["id"]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=game_preview.browser_path(),chromium_sandbox=True)
        page=browser.new_page(viewport={"width":1366,"height":768})
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(service)
        choose_project(page, key)
        expect(page.locator("#viewSource")).to_contain_text("V1 · 原型")
        reply=page.locator("#history .foldButton").first
        expect(reply).to_have_text("展开全文")
        reply.click()
        expect(reply).to_have_text("收起")
        reply.click()
        plan=page.locator("#history details.summary")
        assert not plan.evaluate("e=>e.open")
        plan.locator("summary").click()
        assert plan.evaluate("e=>e.open")
        page.once("dialog",lambda d:d.accept())
        page.click("#promote")
        try:
            expect(page.locator("#versions")).to_have_value("development")
            expect(page.locator("#viewSource")).to_contain_text("正式工程开发中")
            expect(page.locator("#capture figcaption")).to_contain_text("工程检查点",timeout=25000)
            panel=page.locator("#history .process")
            panel.locator(":scope > summary").click()
            tools=panel.locator(".stepGroup").filter(has_text="调用工具")
            expect(tools.locator(".stepCount")).to_have_text("20 次")
            tools.locator("summary").click()
            expect(tools.locator("code")).to_have_text("project_shell")
            expect(tools).to_contain_text("查看文件")
            advance.set()
            expect(tools.locator(".stepCount")).to_have_text("22 次")
            expect(tools.locator("code").last).to_be_visible()
            expect(tools.locator("code").last).to_have_text("project_write")
            expect(tools.locator("summary")).to_contain_text("1 次失败")
            expect(page.locator("#trace")).to_contain_text("22 次")
            assert "hidden-command" not in panel.inner_text()
            expect(page.locator("iframe")).to_be_hidden()
            page.screenshot(path=tmp_path/"workbench.png")
            page.select_option("#versions",prototype)
            expect(page.frame_locator("iframe").locator("button")).to_have_text("点星星")
            expect(page.locator("#viewSource")).to_contain_text("原型")
            page.click("#toggleBuild")
            expect(page.locator("#capture img")).to_be_visible()
            page.set_viewport_size({"width":390,"height":844})
            page.click("#playTab")
            expect(page.locator("#capture img")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.screenshot(path=tmp_path/"workbench-mobile.png")
        finally:
            advance.set()
            finish.set()
        expect(page.locator("#status")).to_have_text("可试玩",timeout=45000)
        expect(page.locator("#viewSource")).to_contain_text("V2 · 正式工程")
        formal=page.input_value("#versions")
        assert formal != prototype
        state=json.loads((tmp_path/formal/"task.json").read_bytes())
        assert quality.RULE_FILE in engineering.source_files(tmp_path/formal,state["source"])
        assert "rules.js" in state["attempts"][-1]["sharedModules"]
        for task,text in [(prototype,"点星星"), (formal,"按我")]:
            page.select_option("#versions",task)
            expect(page.frame_locator("iframe").locator("button")).to_have_text(text)
            assert task in page.locator("iframe").get_attribute("src")
        assert not errors
        browser.close()


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker 和 Chrome")
def test_parameter_history_and_preview(service, monkeypatch):
    from pi_factory import creation
    from playwright.sync_api import sync_playwright

    def respond(prompt, receipt, **options):
        if prompt.startswith(creation.PLAN_PROMPT):
            return json.dumps(READY)
        if prompt.startswith(quality.PLAN):
            return json.dumps(QA)
        if prompt.startswith(quality.VISUAL):
            return json.dumps(VISUAL)
        dev = options["worker"]
        fixture = {k:v.encode() for k,v in GAME.items()}
        fixture["assets/parameters.json"] = json.dumps({"size":dict(label="字号",unit="px",min=12,max=48,step=2,default=16,value=16)}).encode()
        fixture["src/main.ts"] += b"\nb.style.fontSize=(await (await fetch('./assets/parameters.json')).json()).size.value+'px'"
        dev.seed(fixture)
        dev.checkpoint({"type":"tool_execution_end"})
        return "done"

    monkeypatch.setattr(game,"ask_pi",respond)
    key=call(service,"messages",message("full"))["id"]
    base="projects/"+key
    def latest():
        for _ in range(500):
            p=call(service,base)
            if p["messages"][-1]["ai"]["stage"] not in creation.ACTIVE:
                assert p["messages"][-1]["ai"]["stage"]=="ready",p["messages"][-1]["ai"].get("error")
                v=p["versions"][-1]
                return base+"/versions/"+v["id"]+"/edit",dict(revision=p["revision"],sha256=v["sha256"])
            time.sleep(.1)
        pytest.fail("未能完成版本验收")
    path,body=latest()
    monkeypatch.setattr(game,"ask_pi",lambda *a,**kw: pytest.fail("调参不调用模型"))
    rejected(422,service,path,dict(body,action="save",values={"size":13}))
    rejected(409,service,path,dict(body,action="undo"))
    share = call(service,path.removesuffix("/edit"),dict(body,action="share"))["url"]
    draft = call(service,path,dict(body,action="preview",values={"size":24}))["preview"]
    rejected(404,service,share.replace("index.html","~"+draft.split("~",1)[1]))
    with urlopen(share.replace("index.html","assets/parameters.json")) as response:
        assert json.load(response)["size"]["value"] == 16
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page=browser.new_page()
        page.goto(service)
        choose_project(page, key)
        page.locator('#editVersion').click(timeout=5000)
        page.locator('#editFields input').fill("24")
        page.locator('#tryEdit').click()
        page.frame_locator("iframe").locator("button[style*='24px']").wait_for(timeout=5000)
        page.locator("#discardEdit").click()
        page.frame_locator("iframe").locator("button[style*='16px']").wait_for(timeout=5000)
        page.locator('#editVersion').click()
        page.locator('#feedbackBox summary').click()
        page.locator('#annotate[width]:not([width="1"])').wait_for(timeout=4000)
        page.locator('#annotate').click()
        page.locator('#useNote').click()
        assert "标注" in page.locator('#text').input_value()
        browser.close()
    for operation,value in [("save",24),("undo",16),("redo",24)]:
        payload=dict(body,action=operation,values={"size":24} if operation=="save" else {})
        call(service,path,payload)
        rejected(409,service,path,payload)
        path,body=latest()
        detail=call(service,path)
        assert detail["parameters"]["size"]["value"]==value
        assert [c["name"] for c in detail["changes"]]==["assets/parameters.json"]
        assert detail["frames"]
    def inspect_mark(prompt, receipt, images):
        assert images[0]["mimeType"]=="image/jpeg" and "用户标注" in prompt
        return json.dumps(PATCH)
    monkeypatch.setattr(game,"ask_pi",inspect_mark)
    mark=dict(task=path.split("/")[-2],sha256=body["sha256"],box=[.1,.2,.5,.9],file=detail["frames"][-1]["file"])
    call(service,"messages",message("discuss","修正这里",project=key,revision=body["revision"],mark=mark))
    wait(service,key,"awaiting")


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker 和 Chrome")
def test_phaser_delivery_and_revision(service, tmp_path, monkeypatch):
    from pi_factory import creation
    from tools.verify_studio_delivery import verify

    builds = []
    steps = [{"state":True, "visible":"canvas"}] + [
        {"click":"button", "color":"button", "effect":"canvas"}] * 2

    def respond(prompt, receipt, **options):
        if prompt.startswith(creation.PLAN_PROMPT):
            return json.dumps(PATCH if builds else dict(READY, engine="phaser", mechanics=["turns"]))
        if prompt.startswith(engineering.production_review.PATCH_REVIEW):
            assert "style.css" in prompt and "75px" in prompt and len(options["images"])>=4
            return json.dumps(AUDIT)
        if prompt.startswith(quality.PLAN):
            assert "当前行动方" in prompt
            return json.dumps({"cases":[dict(QA["cases"][0], steps=steps, repeat=2)]})
        if prompt.startswith(quality.VISUAL):
            return json.dumps(VISUAL)
        dev = options["worker"]
        assert "startScene" in prompt and "当前行动方" in prompt
        assert len(builds) < 2, prompt[-400:]
        if not builds:
            fixture = {k:v.encode() for k,v in GAME.items()}
            fixture["index.html"] = fixture["index.html"].replace(b"<button>", b'<div id="stage"></div><button>')
            fixture["style.css"] = b"button{background:gold;width:60vw;height:60px}#stage{width:224px;height:160px}"
            fixture["src/main.ts"] = b"""import {startScene} from './chuangyou-phaser.js'
import {next} from './rules.js'
startScene(document.getElementById('stage'), {create(){
  const box=this.add.rectangle(80,80,80,80,0xffd700)
  const b=document.querySelector('button')
  b.onclick=()=>{b.style.background=next(b.style.background);box.setFillStyle(b.style.background==='pink'?0xffc0cb:0xffd700)}
}})"""
            fixture["play.json"] = json.dumps(steps).encode()
            dev.seed(fixture)
        else:
            assert b"startScene" in dev.files()["src/main.ts"]
            dev.seed({"style.css":dev.files()["style.css"] + b"button{height:75px}"})
        builds.append(dev.id)
        dev.checkpoint({"type":"tool_execution_end"})
        return "done"

    monkeypatch.setattr(game, "ask_pi", respond)
    key = None
    for rev, text in enumerate(["用 Phaser 点亮星星", "增加按钮高度，其他不变"]):
        key = call(service, "messages", message("full", text, project=key, revision=rev))["id"]
        for _ in range(1000):
            p = call(service, "projects/" + key)
            if p["messages"][-1]["ai"]["stage"] not in creation.ACTIVE:
                break
            time.sleep(.1)
        assert p["messages"][-1]["ai"]["stage"] == "ready", p["versions"][-1].get("error")
        assert p["versions"][-1]["engine"] == "phaser"
        url = "projects/" + key + "/versions/" + p["versions"][-1]["id"] + "/changes"
        if rev:
            comparison = p["versions"][-1]["evidence"][-1]["comparison"]
            assert comparison["passed"] and comparison["pairs"] and comparison["verified"] == ["R1"]
            metrics = [s for s in p["versions"][-1]["evidence"][-1]["tests"] if s.get("scenePerformance")]
            assert len(metrics)>=3 and all(s["baselinePerformance"]["intervals"] for s in metrics)
            diff = call(service, url)
            assert diff["baseline"] == p["versions"][0]["id"]
            assert diff["source"] == p["versions"][-1]["sourceHash"]
            assert diff["changes"] == [{"name":"style.css","kind":"修改"}]
        else:
            rejected(409, service, url)
        dest = tmp_path / f"phaser-{rev}"
        proof = verify(service, key, dest)
        assert proof["sharedModules"] == ["rules.js"]
        assert all("phaser.js" in row["loaded"] for row in proof["steps"])
        assert len(proof["history"]) == rev+1
        with ZipFile(dest/"web.zip") as z:
            assert b"MIT License" in z.read("phaser.js")
            assert (b"75px" in z.read("style.css")) == bool(rev)
    assert len(set(builds)) == 2
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page(viewport={"width":390, "height":844})
        page.goto(service)
        choose_project(page, key)
        files = page.locator("#history .fileDiff")
        files.locator("summary").click()
        expect(files.locator("summary")).to_contain_text("与 V1 对比 · 1 个文件有改动")
        expect(files.locator("code")).to_have_text("style.css")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        browser.close()


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker")
def test_three_template_in_clean_build(tmp_path):
    files={k:v.encode() for k,v in GAME.items()}
    engineering.apply_template(files,{"engine":"three"})
    files["style.css"]=b"button{width:180px;height:52px;background:gold}#stage{width:230px;height:230px}"
    files["index.html"]=files["index.html"].replace(b"<button>",b'<div id="stage"></div><button>')
    files["src/main.ts"]=b"""import {THREE,stage3D} from './chuangyou-three.js'
import {next} from './rules.js'
const app=stage3D(document.querySelector('#stage'))
const {scene,camera,renderer}=app
const m=new THREE.MeshBasicMaterial({color:0xffdd00})
scene.add(new THREE.Mesh(new THREE.BoxGeometry(),m))
const b=document.querySelector('button')
b.onclick=()=>{b.style.background=next(b.style.background);m.color.set(b.style.background);renderer.render(scene,camera)}
renderer.render(scene,camera)"""
    with worker.Worker() as build:
        build.seed(files)
        site=build.verify()
    assert b"MIT License" in site["three.core.min.js"] and "phaser.js" not in site
    steps=[{"click":"button","color":"button","effect":"canvas"}]*2
    tests=game_preview.verify_game(site,steps,tmp_path,dict(width=390,height=844,input="touch"),lambda:False)
    assert all("three.module.min.js" in r["loaded"] and r["steps"][0]["changedPixels"]>100 for r in tests)


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker")
def test_composed_rule_replays_in_isolation():
    from pi_factory import mechanics
    refs = mechanics.references({"mechanics":list(mechanics.CATALOG)})
    assert not mechanics.references({})
    assert len(refs) == 6
    files = {k.replace("reference/", "src/"):v for k,v in refs.items()}
    engineering.apply_template(files, {})
    files["tests/composition.test.mjs"] = b"""
import assert from 'node:assert/strict'
import {merge} from '../dist/rules/merge.js'
import {extend} from '../dist/rules/path.js'
import {hit} from '../dist/rules/timing.js'
assert.deepEqual(extend([2],3,3,3),[2])
assert.deepEqual(extend(extend([2],5,3,3),2,3,3),[2])
assert.equal(hit(950,1000,50,false),true)
assert.equal(hit(951,1000,50,true),false)
import {advance} from '../dist/rules/turns.js'
import {pointer, bounded} from '../dist/rules/continuous.js'
import {reveal, settle} from '../dist/rules/hidden.js'
let board = [1,1,2]
assert.equal(merge(board,0,2,3),board)
const before = merge(board,0,1,3)
assert.deepEqual(merge(before,1,2,3),[0,0,3])
assert.deepEqual(before,[0,2,2])
assert.equal(bounded(Infinity,2,10),10)
assert.equal(bounded(NaN,2,10),2)
let active=null
for(let i=0;i<100000;i++){
  active=pointer(active,'down',0).active
  assert.equal(pointer(active,'move',1).emit,false)
  assert.equal(pointer(active,'move',0).emit,true)
  active=pointer(active,i%2?'cancel':'up',0).active
  assert.equal(pointer(active,'move',0).emit,false)
}
const start={round:1,open:[],matched:[],locked:false}
const a=reveal(start,1,6)
assert.equal(reveal(a,1,6),a)
const pair=reveal(a,2,6)
assert.equal(reveal(pair,3,6),pair)
const next={...start,round:2}
assert.equal(settle(next,pair,true),next)
assert.deepEqual(settle(pair,pair,false),start)
assert.deepEqual(settle(pair,pair,true).matched,[1,2])
let turn={seat:0,step:0,ended:false}
assert.equal(advance(turn,0,0,2,false,false),turn)
turn=advance(turn,0,0,2,true,false)
assert.equal(advance(turn,0,0,2,true,false),turn)
turn=advance(turn,1,1,2,true,true)
assert.equal(advance(turn,1,2,2,true,true),turn)
"""
    with worker.Worker() as build:
        build.seed(files)
        assert len(build.verify()) == 6
        assert len(build.tested) == 6


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker 和 Chrome")
def test_revise_failed_suite_without_overwriting_old_evidence(service, tmp_path, monkeypatch):
    from pi_factory import creation
    from playwright.sync_api import expect, sync_playwright
    from tools.verify_studio_delivery import verify

    calls = []
    # 旧用例把已经显示的首屏控件当成了点击后才出现的结果。
    stale = {"cases":[dict(QA["cases"][0], steps=[
        {"click":"button","visible":"button"}, {"click":"button","color":"button"}])]}

    def reply(prompt, receipt, **options):
        if prompt.startswith(creation.PLAN_PROMPT):
            calls.append("plan")
            return json.dumps(READY if calls.count("plan")==1 else PATCH)
        if prompt.startswith(engineering.production_review.PATCH_REVIEW):
            return json.dumps(AUDIT)
        if prompt.startswith(quality.PLAN):
            calls.append("qa")
            assert "未观察到预期变化" not in prompt
            return json.dumps(stale if calls.count("qa") == 1 else QA)
        if prompt.startswith(quality.VISUAL):
            calls.append("visual")
            return json.dumps(VISUAL)
        dev = options["worker"]
        calls.append("dev")
        if calls.count("dev") == 1:
            dev.seed({k:v.encode() for k,v in GAME.items()})
        else:
            assert dev.files()["src/main.ts"] == GAME["src/main.ts"].encode()
            assert "未观察到预期变化" in prompt
            assert calls.count("dev") <= 3
        dev.checkpoint({"type":"tool_execution_end"})
        return "done"

    monkeypatch.setattr(game, "ask_pi", reply)
    key = call(service, "messages", message("full"))["id"]
    url = "projects/" + key
    for _ in range(600):
        old = call(service, url)
        if old["messages"][-1]["ai"]["stage"] == "failed":
            break
        time.sleep(.1)
    assert calls == ["plan","qa","dev","dev"]
    original = old["versions"][0]
    assert original["acceptance"]["cases"] == stale["cases"]
    before = (tmp_path/original["id"]/"task.json").read_bytes()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.goto(service)
        held = []
        endpoint = service + "/api/" + url
        page.route(endpoint, lambda route: held.append(route), times=1)
        with page.expect_request(endpoint):
            choose_project(page, key)
        expect(page.locator("#text")).to_be_disabled()
        assert len(held) == 1
        held[0].continue_()
        expect(page.locator("#text")).to_be_enabled()
        draft = page.locator("#history").get_by_text("另起新稿讨论验收")
        expect(page.locator("#history").get_by_text("从检查点继续本稿")).to_be_visible()
        page.fill("#text","先保留这句话")
        draft.click()
        expect(page.locator("#text")).to_have_value("先保留这句话")
        page.fill("#text","")
        page.click("#plan")
        page.locator("#details").get_by_text("另起新稿讨论验收").click()
        expect(page.locator("#text")).to_be_focused()
        assert "重新设计独立验收" in page.input_value("#text")
        assert calls == ["plan","qa","dev","dev"]
        page.click("#send")
        expect(page.locator("#status")).to_have_text("待确认")
        assert calls[-1] == "plan" and calls.count("qa") == 1
        page.locator("#history").get_by_text("确认制作", exact=True).click()
        expect(page.locator("#status")).to_have_text("可试玩",timeout=60000)
        page.click("#manage")
        expect(page.locator("#releases")).to_contain_text("帧间隔")
        browser.close()

    final = call(service, url)
    assert final["revision"] == 2 and len(final["versions"]) == 2
    assert final["versions"][1]["baseline"] == original["id"]
    assert final["versions"][1]["acceptance"]["cases"] == QA["cases"]
    assert before == (tmp_path/original["id"]/"task.json").read_bytes()
    proof = verify(service,key,tmp_path/"recover")
    assert proof["steps"][0]["performance"]["intervals"] > 0
    assert calls[-4:] == ["plan","qa","dev","visual"]


def silent_clip(tmp_path):
    from pi_factory import sound_edit, studio_image

    # 部分无头浏览器在并发运行时可能返回空的 MediaRecorder 片段。
    path = tmp_path / "offline.mp4"
    sound_edit.ffmpeg("-f","lavfi","-i","color=s=90x160:d=0.6","-c:v","libx264",str(path))
    data=path.read_bytes()
    studio_image.check_video(data)
    return base64.b64encode(data).decode()


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker")
def test_independent_rules_reject_unrelated_input_and_static_progression():
    files = {k:v.encode() for k,v in GAME.items()}
    rules = [
        dict(kind="boundary", name="方向不受邻居影响", fn="move",
             samples=[dict(args=[3,3],expected=3),dict(args=[3,7],expected=3)]),
        dict(kind="progression", name="过关后进入不同布局", fn="board",
             samples=[dict(args=[1],expected=[1]),dict(args=[2],expected=[2,1])]),
    ]
    files[quality.RULE_FILE] = b"// changed by developer"
    engineering.apply_template(files, {"acceptance":{"ruleChecks":rules}})
    assert files[quality.RULE_FILE].startswith(quality.RULE_HEADER)
    with worker.Worker() as build:
        build.seed(files)
        for move,board,failed in [("y","[n]","move"),("x","[1]","board"),("x","n===1?[1]:[2,1]",None)]:
            module = GAME["src/rules.ts"]+f"\nexport const move=(x,y)=>{move}; export const board=n=>{board}"
            build.seed({"src/rules.ts":module.encode()})
            if failed:
                with pytest.raises(game_preview.PlayError,match=failed):
                    build.verify()
            else:
                assert "rules.js" in build.verify()


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker")
def test_no_fake_rule_tests():
    with worker.Worker() as build:
        files = {name:(worker.ENGINE/name).read_bytes() for name in worker.TEMPLATE}
        files.update({k:v.encode() for k,v in GAME.items()})
        files["tests/rules.test.mjs"] = b"import assert from 'node:assert/strict';assert.ok(true)"
        build.seed(files)
        with pytest.raises(game_preview.PlayError, match="未运行任何"):
            build.verify()


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要本机 Docker、编译镜像、Chrome")
@pytest.mark.parametrize("with_image", [False, True])
def test_pi_toolchain(service, tmp_path, monkeypatch, with_image):
    real_rpc = game.rpc_turn
    original = game.ask_pi

    def invoke(argv, cwd, env, prompt, cancelled, on_tool=None, *, images=None):
        cwd = Path(cwd)
        env.pop("OPENROUTER_API_KEY", None)
        env["HOME"] = str(cwd)
        (cwd / "models.json").write_text(
            json.dumps(
                {
                    "providers": {
                        "fixture": {
                            "baseUrl": "https://fixture.invalid/v1",
                            "api": "openai-completions",
                            "apiKey": "fixture",
                            "models": [
                                {
                                    "id": "fixture",
                                    "name": "Fixture",
                                "input": ["text", "image"],
                                    "contextWindow": 131072,
                                    "maxTokens": 4096,
                                }
                            ],
                        }
                    }
                }
            )
        )
        provider = cwd / "local.mjs"
        if not on_tool:
            assert "--no-tools" in argv
            fixture = (Path(__file__).parent / "fixtures/pi-retry-provider.mjs").read_text()
            if prompt.startswith(quality.PLAN):
                assert "--system-prompt" in argv and "--append-system-prompt" in argv
                assert "play.json" not in prompt and not images
                reply = json.dumps(QA)
            elif prompt.startswith(quality.SOUND):
                assert images and '"replay"' in prompt
                reply = json.dumps({"music":"测试配乐", "effects":["操作反馈"], "checks":["核对听感"]})
            elif prompt.startswith(quality.SOUND_REVIEW):
                assert images and '"events"' in prompt
                reply = json.dumps({"blocker":False,"feedback":"音画复核","evidence":["动作1"]})
            elif prompt.startswith(quality.VISUAL):
                assert len(images) == 9 and images[0]["mimeType"] == "image/jpeg"
                fixture = fixture.replace("globalThis.fetch = async () => {", """globalThis.fetch = async (_,opts) => {
                    const input = JSON.parse(opts.body).messages.flatMap(m=>m.content)
                    if(input.filter(x=>x.type==='image_url').length!==9) throw Error('missing screenshots')""")
                reply = json.dumps(VISUAL)
            else:
                assert "独立的游戏审查员" in prompt
                reply = json.dumps({"blocker":False,"feedback":"review-feedback"})
            provider.write_text(fixture.replace('content: "ok"', 'content: '+json.dumps(reply)))
            env.update(PI_TEST_CALLS=str(tmp_path / "review-calls"),PI_TEST_OUTCOMES='["ok"]')
            return real_rpc([*argv, "-e", str(provider)], cwd, env, prompt, cancelled, images=images)
        allowed = "project_shell,project_write,project_skill,project_playtest"
        from pi_factory.asset_tool import TOOLS
        allowed += ","+",".join(TOOLS)
        if with_image:
            from PIL import Image

            buf = BytesIO()
            Image.new("RGB", (768, 1344), "teal").save(buf, "PNG")
            env.update(OPENROUTER_API_KEY="offline", TEST_PNG=base64.b64encode(buf.getvalue()).decode())
            env["TEST_MP4"] = clip
            if env["CHUANGYOU_PHASE"]=="integrate":
                env["TEST_MP3"] = MP3
                assert "测试配乐" in prompt and "操作反馈" in prompt
                allowed += ",project_sound_effect,project_music"
            else:
                assert env["CHUANGYOU_PHASE"]=="core" and "CHUANGYOU_MUSIC" not in env
                allowed += ",media_specs,project_image,project_video"
                fixture=cwd/"specs.py"
                fixture.write_text("import sys,json\nprint(json.dumps("+repr({
                    kind: game.models.media_options(fixture_config,kind) for kind in ("images","videos")
                })+"[sys.argv[1]]))")
                env["CHUANGYOU_MEDIA_SPECS"]=str(fixture)
        env["EXPECTED"]=allowed
        assert "--tools" in argv and argv[argv.index("--tools") + 1] == allowed
        provider.write_text("""export default function(){
        let i=process.env.CONTROL==='1'?1:0, attempts=0, needImage=!!process.env.TEST_PNG&&!process.env.TEST_MP3, needVideo=!!process.env.TEST_MP4&&!process.env.TEST_MP3
        let needMusic=!!process.env.TEST_MP3,needSfx=!!process.env.TEST_MP3
        let find=needMusic, reuse=null
        globalThis.fetch=async(url,opts)=>{
          const video='https://openrouter.ai/api/v1/videos'
          if(url===video+'/job')return Response.json({status:'completed',unsigned_urls:[video+'/job/content']})
          if(url===video+'/job/content')return new Response(Buffer.from(process.env.TEST_MP4,'base64'))
          const req=JSON.parse(opts.body)
          if(url==='https://openrouter.ai/api/v1/chat/completions'){
            if(req.modalities.join()!=='audio,text'||!req.stream||opts.redirect!=='error'||
               opts.headers.Authorization!=='Bearer offline')throw Error('music request')
            if(req.model==='google/lyria-4')return new Response(null,{status:429})
            if(req.model!=='google/lyria-3-pro-preview')throw Error('music fallback')
            const mp3=Buffer.from(process.env.TEST_MP3,'base64')
            const chunks=[mp3.subarray(0,25),mp3.subarray(25)].map(b=>({choices:[{delta:{audio:{data:b.toString('base64')}}}]}))
            return new Response(chunks.map(c=>'data: '+JSON.stringify(c)+'\\r\\n\\r\\n').join('')+'data: [DONE]\\n\\n')
          }
          if(url===video){
            if(req.aspect_ratio!=='9:16'||req.resolution!=='720p'||req.generate_audio!==false||req.duration!==6||
               req.model!=='bytedance/seedance-2.6'||opts.headers.Authorization!=='Bearer offline')throw Error('video request')
            return Response.json({status:'pending',polling_url:video+'/job'})
          }
          if(url==='https://openrouter.ai/api/v1/images'){
            if(req.aspect_ratio!=='9:16'||req.resolution!=='1K'||req.size||req.n!==1||opts.headers.authorization!=='Bearer offline') throw Error('request')
            if(++attempts===1)return Response.json({error:{message:'busy'}},{status:429})
            return Response.json({data:[{b64_json:process.env.TEST_PNG}],usage:{cost:0.034,total_tokens:123}})
          }
          const expected=process.env.EXPECTED.split(',').sort().join()
          if(req.tools.map(t=>t.function.name).sort().join()!==expected) throw Error('unsafe tools')
          const files=Object.entries(JSON.parse(process.env.FILES))
          if(process.env.TEST_PNG&&!needImage){
            const asset=JSON.stringify(req.messages).match(/assets[/]ai-[a-f0-9]+[.]webp/)
            if(!asset)throw Error('missing image')
            files.find(([path])=>path==='style.css')[1]+='body{background-image:url('+asset[0]+')}'
          }
          if(process.env.TEST_MP3&&!needSfx){
            const sfx=JSON.stringify(req.messages).match(/assets[/]ai-[a-f0-9]+[.]wav/)
            const song=JSON.stringify(req.messages).match(/assets[/]ai-[a-f0-9]+[.]mp3/)
            if(!sfx||!song)throw Error('missing audio')
            files.find(([path])=>path==='index.html')[1]+='<audio preload="auto" src="'+song[0]+'"></audio><audio preload="auto" src="'+sfx[0]+'"></audio>'
          }
          const t=files[i++ - 1]
          const args=i===1 ? {name:'touch-interaction'} : i===files.length+3 ? {} : t ? {path:t[0],content:t[1]} : {command:'npm run build && npm test'}
          const done=i>files.length+3
          if(done && !process.env.TEST_MP3 && !JSON.stringify(req.messages).includes('review-feedback')) throw Error('missing steer')
          const delta=done? {role:'assistant',content:'done'} : {role:'assistant',tool_calls:[{
            index:0,id:'call_'+i,type:'function',function:{name:i===1?'project_skill':i===files.length+3?'project_playtest':t?'project_write':'project_shell',arguments:JSON.stringify(args)}}]}
          if(find){
            find=false
            i=0
            reuse='next'
            delta.tool_calls[0].id='search'
            delta.tool_calls[0].function={name:'asset_search',arguments:JSON.stringify({kind:'image'})}
          }else if(reuse){
            const item=req.messages.filter(m=>m.role==='tool').at(-1)
            const output=JSON.parse(typeof item.content==='string'?item.content:item.content[0].text)
            reuse=null
            delta.tool_calls[0].id='inspect'
            i=0
            delta.tool_calls[0].function={name:'asset_inspect',arguments:JSON.stringify({id:output.items[0].id})}
          }else if(needImage){
            needImage=false
            i=0
            delta.tool_calls[0].id='image'
            delta.tool_calls[0].function={name:'project_image',arguments:JSON.stringify({prompt:'青色',ratio:'9:16',resolution:'1K'})}
          }else if(needVideo){
            needVideo=false
            i=0
            delta.tool_calls[0].id='video'
            delta.tool_calls[0].function={name:'project_video',arguments:JSON.stringify({prompt:'海面',ratio:'9:16',resolution:'720p',duration:6})}
          }else if(needMusic){
            needMusic=false
            i=0
            delta.tool_calls[0].id='music'
            delta.tool_calls[0].function={name:'project_music',arguments:JSON.stringify({prompt:'测试背景',duration:60})}
          }else if(needSfx){
            needSfx=false
            i=0
            delta.tool_calls[0].id='sfx'
            delta.tool_calls[0].function={name:'project_sound_effect',arguments:JSON.stringify({duration:0.15,layers:[{wave:'noise',startHz:3000,endHz:300}]})}
          }
          const chunk={choices:[{index:0,delta,finish_reason:done?'stop':'tool_calls'}]}
          return new Response('data: '+JSON.stringify(chunk)+'\\n\\ndata: [DONE]\\n\\n',
          {headers:{'Content-Type':'text/event-stream'}})
        }
        }""")
        env["FILES"] = json.dumps(GAME)
        if not with_image:
            control = fixture_config.trial_arm=="control"
            assert ("touch-interaction" in json.loads((cwd/"catalog.json").read_text()))!=control
            env["CONTROL"] = str(int(control))
        def checked(event):
            if event["toolName"] in ("project_image", "project_video", "project_music", "project_sound_effect"):
                assert event["result"]["details"].get("asset"), str(event)[:600]
            if event["toolName"] == "asset_inspect":
                assert event["result"]["details"]["metadata"]["height"] == 1344
            if event["toolName"] == "project_playtest":
                assert event["result"]["details"]["views"] == 3, str(event)[:400]
                assert event["result"]["details"]["checkedCase"] == 1
                assert studio_runs.current.get().feed.caption.startswith("开发自测 · ")
                assert any(c["type"] == "image" for c in event["result"]["content"])
            if event["toolName"] == "project_skill":
                assert event["result"]["details"]["skill"] == "touch-interaction"
            on_tool(event)
        return real_rpc([*argv, "-e", str(provider)], cwd, env, prompt, cancelled, checked)

    monkeypatch.setattr(game, "rpc_turn", invoke)
    fixture_config = game.studio_config.load().model_copy(update={"model":"fixture/fixture","supervisor":True,"disabled_skills":[],"max_tokens":0,"max_seconds":120})
    if with_image:
        clip = silent_clip(tmp_path)
        fixture_config.music_models = ["openrouter/google/lyria-4","openrouter/google/lyria-3-pro-preview"]
        fixture_config.sound_design = True
        fixture_config.image_models = list(game.models.IMAGE_MODELS)[-2:]
        fixture_config.video_models = ["openrouter/bytedance/seedance-2.6"]
        catalog = {name: {"supported_parameters": {
            "aspect_ratio": {"values": ["9:16"]}, "resolution": {"values": ["1K"]},
        }} for name in fixture_config.image_models}
        catalog[fixture_config.video_models[0]] = dict(
            supported_durations=[6], supported_aspect_ratios=["9:16"], supported_resolutions=["720p"],
            generate_audio=True,
        )
        monkeypatch.setattr(game.models, "media_catalog", lambda *_: catalog)
        monkeypatch.setenv("OPENROUTER_API_KEY", "offline")
    fixture_config.local_sfx = with_image
    if not with_image:
        fixture_config.trial_skill="touch-interaction"
        fixture_config.trial_arm="trial"
    monkeypatch.setattr(game.studio_config, "load", lambda: fixture_config)
    monkeypatch.setattr(game.models, "request_env", lambda _: {})

    def ask(prompt, attempt, **kw):
        if prompt.startswith("你是创游小游戏策划"):
            return json.dumps(READY)
        return original(prompt, attempt, **kw)

    monkeypatch.setattr(game, "ask_pi", ask)
    key = call(service, "messages", message("full"))["id"]
    path = "projects/" + key
    for _ in range(1100):
        p = call(service, path)
        if p["messages"][-1]["ai"]["stage"] in ("ready", "failed"):
            break
        time.sleep(0.1)
    assert p["messages"][-1]["ai"]["stage"] == "ready", p
    v = p["versions"][-1]
    assert v["evidence"][-1]["metrics"]["development"]["tools"] == 9 + 15 * with_image
    assert v["evidence"][-1]["reviews"][0]["feedback"] == "review-feedback"
    assert len((tmp_path / "review-calls").read_text().splitlines())>=3 + 2 * with_image
    assert v["acceptance"]["cases"] == QA["cases"]
    assert v["evidence"][-1]["visual"]["feedback"] == VISUAL["feedback"]
    run=studio_runs.recent(tmp_path)[0]
    assert run["calls"]>=4 + 3 * with_image and run["skills"]==["touch-interaction"]
    agents={item["role"]:item for item in run["agents"]}
    assert set(agents)=={"独立测试","视觉审查","监督","开发"} | ({"声音设计"} if with_image else set())
    assert agents["开发"]["tools"]==9 + 15 * with_image and agents["监督"]["tools"]==0
    if with_image:
        first, second = run["imageUsage"]
        assert first["images"] == 0 and second["images"] == 1
        assert second["model"] == fixture_config.image_models[1]
        assert second["usd"] == "0.034" and second["imageTokens"] == 123
        assert run["tokens"] == sum(row["tokens"] for row in run["agents"])
    assert all(a["seconds"]>0 and not a["running"] for a in agents.values())
    rejected(404, service, f"projects/{v['id']}/versions/{v['id']}/download/web")
    from tools.verify_studio_delivery import verify

    proof = verify(service, key, tmp_path / "independent")
    assert proof["web"] == v["sha256"]
    assert len([s for s in proof["steps"] if s.get("case") == "qa-1"]) == 3
    for kind in ("source", "web"):
        url = f"{service}/api/{path}/versions/{v['id']}/download/{kind}"
        with (
            urlopen(Request(url, headers={"X-Studio-Request": "studio"})) as r,
            ZipFile(BytesIO(r.read())) as z,
        ):
            assert bool("src/main.ts" in z.namelist()) == (kind == "source")
            assert "index.html" in z.namelist()
            if with_image:
                asset = next(p for p in z.namelist() if p.endswith(".webp"))
                assert z.read(next(p for p in z.namelist() if p.endswith(".mp4"))) == base64.b64decode(clip)
                assert asset.encode() in z.read("style.css")
                assert z.read(next(p for p in z.namelist() if p.endswith(".wav"))).startswith(b"RIFF")
                assert z.read(next(p for p in z.namelist() if p.endswith(".mp3"))) == base64.b64decode(MP3)
                if kind == "source":
                    assert "核对听感" in z.read("TEST_REPORT.md").decode()
                    assert fixture_config.music_models[1] in z.read("assets-manifest.json").decode()
                    assert "本地程序合成" in z.read("assets-manifest.json").decode()
                if kind == "source":
                    assert fixture_config.image_models[1] in z.read("assets-manifest.json").decode()
                    assert fixture_config.video_models[0] in z.read("assets-manifest.json").decode()
            if kind == "source":
                assert "TEST_REPORT.md" in z.namelist()
                assert json.loads(z.read("acceptance.json")) == v["acceptance"]
                assert VISUAL["feedback"] in z.read("TEST_REPORT.md").decode()
            else:
                assert "main.js" in z.namelist()

    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(service)
        choose_project(page, key)
        control = page.frame_locator("iframe").locator("button")
        expect(control).to_be_visible()
        frame = next(f for f in page.frames if v["id"] in f.url)
        frame.wait_for_load_state("load")
        # 跨来源 iframe 的 load 可能早于首帧合成。等控件绑定并完成绘制后实际点击一次。
        frame.wait_for_function(
            "document.readyState==='complete' && !!document.querySelector('button')?.onclick"
        )
        frame.evaluate(
            "() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))"
        )
        assert not errors
        control.click()
        expect(control).to_have_css("background-color", "rgb(255, 192, 203)")
        with page.expect_download() as event:
            page.locator("#history").get_by_text("下载 Web 成品").click()
        assert event.value.suggested_filename.endswith("web.zip")
        page.locator("#manage").click()
        page.locator("#releases summary").filter(has_text="游戏测试报告").click()
        expect(page.locator("#releases")).to_contain_text("截图抽查 · 主操作清晰")
        expect(page.locator("#releases")).to_contain_text("qa-1 · 颜色切换与恢复")
        assert not errors
        browser.close()


    if not with_image:
        fixture_config.trial_arm="control"
        second_key=call(service,"messages",message("full"))["id"]
        for _ in range(1100):
            rows=studio_runs.comparisons(studio_runs.recent(tmp_path))
            if len(rows)==2:
                break
            time.sleep(.1)
        assert {r["arm"]:r["reads"] for r in rows}=={"control":0,"trial":1}
        assert rows[0]["version"]==rows[1]["version"] and rows[0]["group"]==rows[1]["group"]
        assert all(r["passed"]==1 and not r["defects"] and r["seconds"]>0 for r in rows),rows
        assert verify(service, second_key, tmp_path / "control")["web"]==proof["web"]
        print("Skill paired",json.dumps(rows))


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_project_picker_copy_and_rename(service, calls, tmp_path):
    from playwright.sync_api import sync_playwright, expect

    key = call(service, "messages", message("direct"))["id"]
    original = wait(service, key, "ready")
    for name in ["星球花园", "雨夜拼图"]:
        call(service, "messages", dict(revision=0, text=name))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page(viewport={"width":1366, "height":768})
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(service)
        choose_project(page, key)
        expect(page.locator("#promote")).to_be_visible()
        page.fill("#text", "未发送的修改")
        page.click("#projects")
        page.click("#rename")
        page.fill("#renameValue", "点亮星河")
        page.click("#confirmAction")
        expect(page.locator("#title")).to_have_text("点亮星河")
        expect(page.locator("#text")).to_have_value("未发送的修改")
        page.fill("#text", "")
        page.reload()
        expect(page.locator("#projectName")).to_have_text("点亮星河")
        page.click("#manage")
        expect(page.locator("#details")).to_be_hidden()
        page.get_by_text("分享与复制", exact=True).click()
        page.get_by_role("button", name="复制此版本为新作品", exact=True).click()
        expect(page.locator("#projectHint")).to_contain_text("V1 · 原型")
        page.click("#cancelAction")
        assert len(call(service,"projects")["items"]) == 4
        page.get_by_role("button", name="复制此版本为新作品", exact=True).click()
        page.click("#confirmAction")
        expect(page.locator("#copyNotice")).to_contain_text("点亮星河」 V1 原型")
        page.get_by_text("返回原作品", exact=True).click()
        expect(page.locator("#projectName")).to_have_text("点亮星河")
        page.click("#manage")
        page.click("#projects")
        expect(page.locator("#projectList")).to_contain_text("我的作品 · 3")
        expect(page.locator("#projectList details")).to_contain_text("独立副本 · 1")
        expect(page.locator("#projectList details button")).to_be_hidden()
        for width in [1366, 390, 320]:
            page.set_viewport_size({"width":width, "height":800})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            expect(page.locator("#projectPanel")).to_be_in_viewport(ratio=1)
            page.screenshot(path=tmp_path/f"picker-{width}.png")
        page.fill("#findProject", "花园")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        expect(page.locator("#projectName")).to_have_text("星球花园")
        assert not errors
        browser.close()
    assert call(service,"projects/"+key)["versions"] == original["versions"]


def test_share_fork_revoke_and_asset(service, calls):
    import base64

    from PIL import Image

    image = BytesIO()
    Image.new("RGB", (16, 16), "navy").save(image, "PNG")
    data = {"data": base64.b64encode(image.getvalue()).decode(), "name": "tile", "authorized": True}
    rejected(422, service, "messages", message("direct", picture=dict(data, authorized=False)))
    rejected(422, service, "messages", message("direct", picture=dict(data, data="aaaa")))
    key = call(service, "messages", message("direct", picture=data))["id"]
    p = wait(service, key, "ready")
    v = p["versions"][0]
    assert p["messages"][0]["assets"][0]["path"] == "assets/user-tile.webp"
    path = "projects/" + key + "/versions/" + v["id"]
    body = {"revision": 1, "sha256": v["sha256"], "action": "share"}
    url = call(service, path, body)["url"]
    with urlopen(url) as r:
        assert r.read() == HTML.encode()
        assert "sandbox allow-scripts" in r.headers["Content-Security-Policy"]
    call(service, path, dict(body, action="revoke"))
    rejected(404, service, url)
    copy = call(service, path, dict(body, action="fork"))["id"]
    assert copy != key
    item = next(i for i in call(service,"projects")["items"] if i["id"] == copy)
    assert item["copy"] and item["source"] == key and item["sourceTask"] == v["id"]
    assert item["sourceVersion"] == 1
    call(service, "projects/"+copy+"/rename", {"title":"独立测试版"})
    assert next(i for i in call(service,"projects")["items"] if i["id"] == copy) == dict(item, title="独立测试版")
    restored = wait(service, copy, "ready")
    assert restored["versions"][0]["id"] != v["id"]
    assert restored["messages"][0]["assets"] == p["messages"][0]["assets"]
    assert len(calls) == 2
    rejected(409, service, "projects/" + copy + "/versions/" + v["id"], body)


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_flash_and_missing_target_explain_visibility_failures():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.set_content("""<button onclick="hint.hidden=false;setTimeout(()=>hint.hidden=true,60)">go</button>
                            <p hidden id="hint">feedback</p>""")
        for target, expected in (("#hint", "display:none.*有布局框.*display:none"), ("#absent", "未匹配元素")):
            with pytest.raises(game_preview.PlayError, match=expected):
                game_preview.observe(page, {"click":"button","visible":target,"persistMs":300}, False)
        browser.close()


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_reset_requires_actual_removal(tmp_path):
    steps = game_preview.scenarios(
        json.dumps(
            [
                {"click": "#add", "items": "li", "count": 1},
                {"click": "#reset", "items": "li", "count": 0},
            ]
        )
    )
    view = {"width": 390, "height": 844, "input": "touch"}
    template = """<meta name="viewport" content="width=device-width,initial-scale=1">
        <button id="add" onclick="document.querySelector('ul').append(document.createElement('li'))">add</button>
        <button id="reset" onclick="this.textContent='0';RESET">reset</button><ul></ul>"""
    with pytest.raises(game_preview.PlayError, match="未观察到"):
        game_preview.verify_game(
            {"index.html": template.replace("RESET", "").encode()}, steps, tmp_path, view, lambda: False
        )
    correct = template.replace("RESET", "document.querySelector('ul').replaceChildren()")
    reports = game_preview.verify_game(
        {"index.html": correct.encode()}, steps, tmp_path, view, lambda: False
    )
    assert len(reports) == 3 and all(r["steps"][1]["after"] == "0" for r in reports)


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_color_requires_real_change(tmp_path):
    steps = game_preview.scenarios(json.dumps([{"click": "button", "color": "button"}] * 2))
    view = {"width": 390, "height": 844, "input": "touch"}
    template = '<meta name="viewport" content="width=device-width,initial-scale=1"><button style="width:100px;height:90px;background:gold" onclick="this.textContent++;CHANGE">0</button>'
    wrong = template.replace("CHANGE", "this.style.boxShadow='1px 1px red'")
    with pytest.raises(game_preview.PlayError, match="未观察到"):
        game_preview.verify_game({"index.html": wrong.encode()}, steps, tmp_path, view, lambda: False)
    correct = template.replace("CHANGE", "this.style.background=this.textContent%2?'pink':'gold'")
    correct += "<style>button{animation:bob .5s alternate infinite}@keyframes bob{to{transform:translateY(6px)}}</style>"
    reports = game_preview.verify_game(
        {"index.html": correct.encode()}, steps, tmp_path, view, lambda: False
    )
    assert len(reports) == 3 and all(r["steps"][0]["before"] == r["steps"][1]["after"] for r in reports)


def test_trial_focus():
    suite = {"cases":[{"steps":[{"state":True,"visible":"#one"}]}, {"steps":[{"state":True,"visible":"#two"}]}]}
    assert engineering.probe_case(suite, None)["case"] == suite["cases"][0]
    assert engineering.probe_case(suite, {"case":"qa-2"})["case"] == suite["cases"][1]
    assert engineering.probe_case(None, {}) is None
    extra = {"case":"qa-3","actions":[{"state":True,"visible":"#extra"}],"repeat":2}
    assert engineering.probe_case(suite, extra) == {"number":3,"case":{"steps":extra["actions"],"repeat":2}}


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker")
def test_stalled_playtest_keeps_checkpoint_and_breaks_repeat(service, tmp_path, monkeypatch):
    from pi_factory import creation

    sessions = []
    def respond(prompt, receipt, **options):
        if prompt.startswith(creation.PLAN_PROMPT):
            return json.dumps(READY)
        if prompt.startswith(quality.PLAN):
            return json.dumps(QA)
        dev = options["worker"]
        sessions.append(dev.id)
        if len(sessions) == 1:
            dev.seed({k:v.encode() for k,v in GAME.items()})
        else:
            assert dev.files()["src/main.ts"] == GAME["src/main.ts"].encode()
            assert "连续自测" in prompt
            dev.seed({"notes.txt":b"new but not progress"})
        dev.checkpoint({"type":"tool_execution_end","toolName":"project_write"})
        error = "390x844-touch 第 2 步 控件未出现"
        for n in range(1,4):
            dev.checkpoint(dict(toolName="project_playtest", isError=True,
                result={"details":{"repeats":n,"signature":error,"error":error}}))
        pytest.fail("重复自测未转交")

    monkeypatch.setattr(game, "ask_pi", respond)
    key = call(service, "messages", message("full"))["id"]
    for _ in range(300):
        p = call(service, "projects/"+key)
        if p["messages"][-1]["ai"]["stage"] not in creation.ACTIVE:
            break
        time.sleep(.1)
    assert len(sessions) == 2
    state = json.loads((tmp_path/p["versions"][-1]["id"]/"task.json").read_bytes())
    assert len(state["attempts"]) == 2
    assert state["source"]["number"] == 2
    assert state["attempts"][-1]["step"] == "selftest"
    defect = state["attempts"][-1]["defect"]
    assert defect["actions"] == json.loads(GAME["play.json"])
    assert defect["position"] == 2 and not defect["screenshots"]
    assert "针对性返修后" in state["attempts"][-1]["error"]


def test_rpc_waits_for_actual_retry(tmp_path):
    root = Path(__file__).resolve().parents[1]
    (tmp_path / "models.json").write_text(
        json.dumps(
            {
                "providers": {
                    "fixture": {
                        "baseUrl": "https://fixture.invalid/v1",
                        "api": "openai-completions",
                        "apiKey": "fixture",
                        "models": [
                            {"id": "fixture", "name": "Fixture", "contextWindow": 32000, "maxTokens": 128}
                        ],
                    }
                }
            }
        )
    )
    log = tmp_path / "network.calls"
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "PI_OFFLINE": "1",
        "PI_CODING_AGENT_DIR": str(tmp_path),
        "PI_TEST_CALLS": str(log),
        "PI_TEST_OUTCOMES": json.dumps(["disconnect", "ok"]),
    }
    proc = game.rpc_turn(
        [
            str(root / "bin/pi"),
            "--mode",
            "rpc",
            "--no-session",
            "--no-extensions",
            "--no-tools",
            "--no-context-files",
            "-e",
            str(root / "tests/fixtures/pi-retry-provider.mjs"),
            "--provider",
            "fixture",
            "--model",
            "fixture",
        ],
        tmp_path,
        env,
        "test",
        lambda: False,
    )
    assert [json.loads(line)["outcome"] for line in log.read_text().splitlines()] == ["disconnect", "ok"]
    events = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [e["willRetry"] for e in events if e["type"] == "agent_end"] == [True, False]
    assert events[-2]["message"]["stopReason"] == "stop"


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker 和 Chrome")
def test_handoff_repair_and_restore(service, tmp_path, monkeypatch):
    from pi_factory import creation

    calls_log = []
    suite = {"cases":[{"name":"可见文字随状态切换","covers":["R1"],
                       "steps":[{"click":"button","target":"button","text":"已点亮"},
                                {"click":"button","target":"button","text":"按我"}]}]}

    def invoke(prompt, receipt, **options):
        if prompt.startswith(creation.PLAN_PROMPT):
            return json.dumps(READY)
        if prompt.startswith(quality.PLAN):
            assert not calls_log
            return json.dumps(suite)
        if prompt.startswith(quality.VISUAL):
            return json.dumps(VISUAL)
        if not options:
            return HTML
        w = options["worker"]
        existing = w.files()
        assert "reference" not in existing
        assert HTML not in prompt
        worker.docker("exec", w.id, "sh", "-ec",
                      "test ! -e reference/index.html && test ! -e reference/preview.json && test ! -e reference/brief.json")
        assert (
            worker.docker(
                "exec",
                w.id,
                "sh",
                "-ec",
                'test ! -e /var/run/docker.sock && test -z "$OPENROUTER_API_KEY"; id -u',
            ).strip()
            == b"1000"
        )
        calls_log.append(prompt)
        if len(calls_log) == 1:
            files = {k: v.encode() for k, v in GAME.items()}
            files["src/main.ts"] = b"const n:number='bad';"
            w.seed(files)
        elif len(calls_log) == 2:
            assert b"'bad'" in existing["src/main.ts"]
            assert "TS2322" in prompt
            w.seed({"src/main.ts": b"const n:number='another';"})
        elif len(calls_log) == 3:
            assert b"'another'" in existing["src/main.ts"] and "TS2322" in prompt
            w.seed({"src/main.ts": GAME["src/main.ts"].encode()})
        else:
            assert len(calls_log) == 4 and "qa-1-" in prompt and "已点亮" in prompt
            w.seed({"src/main.ts": (GAME["src/main.ts"] + """
b.addEventListener('click',()=>{b.textContent=b.style.background==='pink'?'已点亮':'按我'})""").encode()})
        w.checkpoint({"type": "tool_execution_end"})
        return "done"

    monkeypatch.setattr(game, "ask_pi", invoke)
    key = call(service, "messages", message("direct"))["id"]
    url = "projects/" + key

    def finish():
        for _ in range(600):
            p = call(service, url)
            if p["messages"][-1]["ai"]["stage"] not in creation.ACTIVE:
                return p
            time.sleep(0.1)
        raise AssertionError("超时")

    p = finish()
    before = confirmation(p)
    call(service, url + "/confirm-prototype", before)
    result = finish()
    assert result["messages"][-1]["ai"]["stage"] == "ready", result
    assert len(calls_log) == 4 and result["versions"][-1]["tries"] == 4
    assert result["versions"][-1]["acceptance"]["cases"] == suite["cases"]
    attempts = result["versions"][-1]["evidence"]
    assert "prototype" not in attempts[0]["qaPlan"]
    assert attempts[-1]["visual"]["prototype"]["screenshots"]
    assert attempts[2]["defect"]["owner"] == "交互设计"
    assert attempts[2]["defect"]["screenshots"][0].endswith("-failure.png")
    assert attempts[3]["retested"] == [3]
    assert attempts[3]["media"]["tools"]["视频"] == "未请求"
    assert studio_runs.recent(tmp_path)[0]["repairs"] == 3
    assert result["versions"][0]["sha256"] == before["sha256"]
    assert result["messages"][-1]["ai"]["authorization"] == "prototype"
    task = result["versions"][-1]["id"]
    endpoint = f"{url}/versions/{task}"
    copy = call(
        service, endpoint, {"action": "fork", "revision": 2, "sha256": result["versions"][-1]["sha256"]}
    )["id"]
    restored = wait(service, copy, "ready")
    assert restored["versions"][0]["kind"] == "project"
    assert restored["versions"][0]["sha256"] == result["versions"][-1]["sha256"]
    assert len(calls_log) == 4
    assert restored["versions"][0]["acceptance"]["cases"] == suite["cases"]
    rejected(409, service, url + "/confirm-prototype", confirmation(result))


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker 和 Chrome")
def test_retry_final_review_reuses_development(service, monkeypatch):
    from pi_factory import creation, studio_config, studio_review
    from tests.test_creation import action

    cfg = studio_config.load().model_copy(update=dict(supervisor=True, sound_design=False))
    monkeypatch.setattr(studio_config, "load", lambda: cfg)
    calls = []

    def respond(prompt, receipt, **options):
        if prompt.startswith(creation.PLAN_PROMPT):
            return json.dumps(READY)
        if prompt.startswith(quality.PLAN):
            return json.dumps(QA)
        if prompt.startswith(quality.VISUAL):
            return json.dumps(VISUAL)
        if prompt.startswith(studio_review.PROMPT):
            calls.append("review")
            if calls.count("review") == 1:
                raise ValueError("网络中断")
            return json.dumps({"blocker":False,"feedback":""})
        calls.append("dev")
        options["worker"].seed({k:v.encode() for k,v in GAME.items()})
        options["worker"].checkpoint({"type":"tool_execution_end"})
        return "done"

    monkeypatch.setattr(game,"ask_pi",respond)
    key = call(service,"messages",message("full"))["id"]
    path = "projects/" + key
    for expected in ("failed", "ready"):
        for _ in range(600):
            state = call(service,path)
            if state["messages"][-1]["ai"]["stage"] not in creation.ACTIVE:
                break
            time.sleep(.1)
        assert state["messages"][-1]["ai"]["stage"] == expected
        if expected == "failed":
            assert state["versions"][-1]["step"] == "supervision"
            call(service,path+"/decision",action(state,"retry"))
    assert calls == ["dev", "review", "review"]


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker 和 Chrome")
def test_continue_after_audio_outage_and_visual_interruption(service, tmp_path, monkeypatch):
    from pi_factory import creation, delivery_web, sound_review, studio_config
    from playwright.sync_api import sync_playwright, expect

    cfg = studio_config.load().model_copy(update=dict(audio_review_model="openai/gpt-audio-mini"))
    monkeypatch.setattr(studio_config, "load", lambda: cfg)
    events = []
    def listen(model, sample):
        events.append("listen")
        assert sample.startswith(b"RIFF")
        raise sound_review.ListeningError("请求限流", 429)
    monkeypatch.setattr(sound_review, "listen", listen)

    def respond(prompt, receipt, **options):
        if prompt.startswith(creation.PLAN_PROMPT):
            events.append("plan")
            return json.dumps(READY)
        if prompt.startswith(quality.PLAN):
            events.append("qa")
            return json.dumps(QA)
        if prompt.startswith(quality.VISUAL):
            events.append("visual")
            if events.count("visual")==1:
                raise ValueError("视觉服务中断")
            return json.dumps(VISUAL)
        events.append("dev")
        files = dict(GAME)
        files["src/main.ts"] += """
b.addEventListener('click',()=>{
  const c=new AudioContext(), o=c.createOscillator(), g=c.createGain()
  g.gain.value=0.05
  o.connect(g).connect(c.destination)
  o.start()
  o.stop(c.currentTime+.18)
})"""
        options["worker"].seed({k:v.encode() for k,v in files.items()})
        options["worker"].checkpoint({"type":"tool_execution_end"})
        return "done"

    monkeypatch.setattr(game,"ask_pi",respond)
    key = call(service,"messages",message("full"))["id"]
    url = "projects/" + key
    for _ in range(600):
        p = call(service,url)
        if p["messages"][-1]["ai"]["stage"] not in creation.ACTIVE:
            break
        time.sleep(.1)
    assert events == ["plan","qa","dev","listen","visual"]
    v = p["versions"][-1]
    assert v["error"]=="视觉服务中断" and v["step"]=="visual"
    def forbidden(*a, **k):
        pytest.fail("不得重新构建或回放")
    monkeypatch.setattr(worker.Worker,"verify",forbidden)
    monkeypatch.setattr(game_preview,"verify_game",forbidden)
    package = delivery_web.package
    def broken(*a,**k):
        raise ValueError("打包中断")
    monkeypatch.setattr(delivery_web,"package",broken)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.goto(service)
        choose_project(page, key)
        chat = page.locator("#history")
        expect(chat).to_contain_text("HTTP 429")
        expect(chat.get_by_text("另起新稿讨论验收")).to_have_count(0)
        chat.get_by_text("从检查点继续本稿").click()
        expect(chat).to_contain_text("打包中断",timeout=15000)
        expect(chat).to_contain_text("复用第 1 次")
        browser.close()
    failed = call(service,url)
    monkeypatch.setattr(delivery_web,"package",package)
    continuation = message("full","从检查点继续本稿",project=key,revision=failed["revision"])
    call(service,"messages",continuation)
    call(service,"messages",continuation)
    final = wait(service,key,"ready")
    assert events == ["plan","qa","dev","listen","visual","visual"]
    assert final["revision"] == 1 and len(final["versions"])==1
    version = final["versions"][0]
    assert version["id"] == v["id"] and version["sha256"] == v["sha256"] and version["files"]
    last = version["evidence"][-1]
    assert last["reusedBuild"] == last["reusedPlayback"] == 2
    assert last["audioReview"]["listenerError"]["http"] == 429
    task = tmp_path/version["id"]
    with ZipFile(BytesIO(delivery_web.download(task,json.loads((task/"task.json").read_bytes()),"source"))) as z:
        assert "HTTP 429" in z.read("TEST_REPORT.md").decode()
        assert "audio-replay.mp4" in z.namelist()


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker 和 Chrome")
def test_audio_defect_continues_saved_design_without_restarting_core(service, tmp_path, monkeypatch):
    from pi_factory import creation, studio_config
    cfg = studio_config.load().model_copy(update=dict(sound_design=True, audio_review_model=""))
    monkeypatch.setattr(studio_config, "load", lambda: cfg)
    events = []
    def respond(prompt, receipt, **options):
        if prompt.startswith(creation.PLAN_PROMPT):
            events.append("plan")
            return json.dumps(READY)
        if prompt.startswith(quality.PLAN):
            events.append("qa")
            return json.dumps(QA)
        if prompt.startswith(quality.SOUND):
            events.append("design")
            if events.count("design")==1:
                return "invalid-secret"
            assert "上次格式错误" in prompt and "invalid-secret" not in prompt
            return json.dumps(dict(music="无", effects=["按钮反馈"], checks=["确认反馈"]))
        if prompt.startswith(quality.SOUND_REVIEW):
            events.append("review")
            return json.dumps(dict(blocker=events.count("review")==1, evidence=["操作1"],feedback="检查开关"))
        if prompt.startswith(quality.VISUAL):
            return json.dumps(VISUAL)
        worker = options["worker"]
        events.append(worker.audio_phase)
        if worker.audio_phase == "core":
            worker.seed({k:v.encode() for k,v in GAME.items()})
        else:
            assert "按钮反馈" in prompt
            if events.count("integrate")==2:
                assert "检查开关" in prompt and b"first" in worker.files()["style.css"]
                worker.seed({"style.css":b"button{background:gold;width:70vw;height:60px}"})
            else:
                worker.seed({"style.css":GAME["style.css"].encode()+b"/*first*/"})
        worker.checkpoint({"type":"tool_execution_end"})
        return "done"
    monkeypatch.setattr(game,"ask_pi",respond)
    key = call(service,"messages",message("full"))["id"]
    for _ in range(1200):
        p = call(service,"projects/"+key)
        if p["messages"][-1]["ai"]["stage"] not in creation.ACTIVE:
            break
        time.sleep(.1)
    assert p["messages"][-1]["ai"]["stage"] == "ready", p["versions"][-1]["error"]
    assert events == ["plan","qa","core","design","design","integrate","review","integrate","review"]
    assert p["versions"][-1]["evidence"][-1]["reusedSoundPlan"]


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要 Docker 和 Chrome")
def test_no_model_retest_after_lost_connection(service, tmp_path, monkeypatch):
    from tests.test_creation import action

    sent = []

    def disconnect(prompt, receipt, **kw):
        if prompt.startswith(quality.PLAN):
            assert not sent or len(sent) == 1
            return json.dumps(QA)
        sent.append(prompt[:25])
        if "worker" not in kw:
            return json.dumps(READY)
        w = kw["worker"]
        w.seed({k: v.encode() for k, v in GAME.items()})
        w.checkpoint({"type": "tool_execution_end"})
        raise ValueError("模型中断")

    monkeypatch.setattr(game, "ask_pi", disconnect)
    key = call(service, "messages", message("full"))["id"]
    url = "projects/" + key
    p = wait(service, key, "failed")
    assert p["versions"][-1]["hasSource"] and len(sent) == 2
    call(service, url + "/decision", action(p, "retest"))
    for _ in range(600):
        result = call(service, url)
        if result["messages"][-1]["ai"]["stage"] in ("failed", "ready"):
            break
        time.sleep(0.1)
    assert result["messages"][-1]["ai"]["stage"] == "ready", result
    assert len(sent) == 2
    assert result["versions"][-1]["tries"] == 2
    assert result["versions"][-1]["evidence"][-1]["visual"]["skipped"]
    rejected(409, service, url + "/decision", action(p, "retest"))
