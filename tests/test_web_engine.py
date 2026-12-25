"""真实隔离工具链使用显式开关和离线模型，绝不读用户作品。"""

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
from tests.test_studio import call, rejected

pytest_plugins = ["tests.test_studio", "tests.test_creation"]


def confirmation(p):
    v = p["versions"][-1]
    return {
        "task": v["id"],
        "sha256": v["sha256"],
        "revision": p["revision"],
        "token": p["messages"][-1]["ai"]["token"],
    }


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
    ref = tmp_path / ".confirmed" / job["reference"]["id"]
    assert (ref / "index.html").read_text() == HTML
    assert (ref / "preview.json").exists()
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


QA = {"cases": [{"name": "颜色切换与恢复", "covers": ["R1"],
                 "steps": [{"click": "button", "color": "button"}] * 2}]}
VISUAL = {"blocker": False, "feedback": "主操作清晰", "evidence": ["390x844-touch-0.png"]}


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


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要本机 Docker、编译镜像、Chrome")
def test_pi_toolchain(service, tmp_path, monkeypatch):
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
                assert "play.json" not in prompt and not images
                reply = json.dumps(QA)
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
        assert "--tools" in argv and argv[argv.index("--tools") + 1] == "project_shell,project_write,project_skill,project_playtest"
        provider.write_text("""export default function(){
        let i=0
        globalThis.fetch=async(_,opts)=>{
          const req=JSON.parse(opts.body)
          if(req.tools.map(t=>t.function.name).sort().join()!=='project_playtest,project_shell,project_skill,project_write') throw Error('unsafe tools')
          const files=Object.entries(JSON.parse(process.env.FILES))
          const t=files[i++ - 1]
          const args=i===1 ? {name:'touch-interaction'} : i===files.length+3 ? {} : t ? {path:t[0],content:t[1]} : {command:'npm run build && npm test'}
          const done=i>files.length+3
          if(done && !JSON.stringify(req.messages).includes('review-feedback')) throw Error('missing steer')
          const delta=done? {role:'assistant',content:'done'} : {role:'assistant',tool_calls:[{
            index:0,id:'call_'+i,type:'function',function:{name:i===1?'project_skill':i===files.length+3?'project_playtest':t?'project_write':'project_shell',arguments:JSON.stringify(args)}}]}
          const chunk={choices:[{index:0,delta,finish_reason:done?'stop':'tool_calls'}]}
          return new Response('data: '+JSON.stringify(chunk)+'\\n\\ndata: [DONE]\\n\\n',
          {headers:{'Content-Type':'text/event-stream'}})
        }
        }""")
        env["FILES"] = json.dumps(GAME)
        def checked(event):
            if event["toolName"] == "project_playtest":
                assert event["result"]["details"]["views"] == 3, str(event)[:400]
                assert any(c["type"] == "image" for c in event["result"]["content"])
            if event["toolName"] == "project_skill":
                assert event["result"]["details"]["skill"] == "touch-interaction"
            on_tool(event)
        return real_rpc([*argv, "-e", str(provider)], cwd, env, prompt, cancelled, checked)

    monkeypatch.setattr(game, "rpc_turn", invoke)
    fixture_config = game.studio_config.load().model_copy(update={"model":"fixture/fixture","supervisor":True,"disabled_skills":[],"max_tokens":0,"max_seconds":120})
    monkeypatch.setattr(game.studio_config, "load", lambda: fixture_config)
    monkeypatch.setattr(game.models, "request_env", lambda _: {})

    def ask(prompt, attempt, **kw):
        if prompt.startswith("你是创游小游戏策划"):
            return json.dumps(READY)
        return original(prompt, attempt, **kw)

    monkeypatch.setattr(game, "ask_pi", ask)
    key = call(service, "messages", message("full"))["id"]
    path = "projects/" + key
    for _ in range(600):
        p = call(service, path)
        if p["messages"][-1]["ai"]["stage"] in ("ready", "failed"):
            break
        time.sleep(0.1)
    assert p["messages"][-1]["ai"]["stage"] == "ready", p
    v = p["versions"][-1]
    assert v["evidence"][-1]["metrics"]["development"]["tools"] == 9
    assert v["evidence"][-1]["reviews"][0]["feedback"] == "review-feedback"
    assert len((tmp_path / "review-calls").read_text().splitlines())==3
    assert v["acceptance"]["cases"] == QA["cases"]
    assert v["evidence"][-1]["visual"]["feedback"] == VISUAL["feedback"]
    run=studio_runs.recent(tmp_path)[0]
    assert run["calls"]==4 and run["skills"]==["touch-interaction"]
    agents={item["role"]:item for item in run["agents"]}
    assert set(agents)=={"独立测试","视觉审查","监督","开发"}
    assert agents["开发"]["tools"]==9 and agents["监督"]["tools"]==0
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
        page.select_option("#projects", key)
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
        page.locator("#plan").click()
        page.locator("#details summary").filter(has_text="独立验收").click()
        expect(page.locator("#details")).to_contain_text("截图抽查 · 主操作清晰")
        expect(page.locator("#details")).to_contain_text("qa-1 · 颜色切换与恢复")
        assert not errors
        browser.close()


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
    restored = wait(service, copy, "ready")
    assert restored["versions"][0]["id"] != v["id"]
    assert restored["messages"][0]["assets"] == p["messages"][0]["assets"]
    assert len(calls) == 2
    rejected(409, service, "projects/" + copy + "/versions/" + v["id"], body)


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
        assert worker.docker("exec", w.id, "cat", "reference/index.html") == HTML.encode()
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
