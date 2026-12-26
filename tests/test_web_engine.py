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
    assert len(prompts) == 2 and "上次用例校验问题" not in prompts[-1]
    call(service, "projects/" + key + "/decision", action(failed, "retry"))
    wait(service, key, "failed")
    assert len(prompts) == 3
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
    assert ref["index.html"].decode() == HTML
    assert "preview.json" in ref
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


def silent_clip(tmp_path):
    from pi_factory import sound_edit, studio_image

    # 部分无头浏览器在并发运行时可能返回空的 MediaRecorder 片段。
    path = tmp_path / "offline.mp4"
    sound_edit.ffmpeg("-f","lavfi","-i","color=s=90x160:d=0.6","-c:v","libx264",str(path))
    data=path.read_bytes()
    studio_image.check_video(data)
    return base64.b64encode(data).decode()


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
        let i=0, attempts=0, needImage=!!process.env.TEST_PNG&&!process.env.TEST_MP3, needVideo=!!process.env.TEST_MP4&&!process.env.TEST_MP3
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
        def checked(event):
            if event["toolName"] in ("project_image", "project_video", "project_music", "project_sound_effect"):
                assert event["result"]["details"].get("asset"), str(event)[:600]
            if event["toolName"] == "asset_inspect":
                assert event["result"]["details"]["metadata"]["height"] == 1344
            if event["toolName"] == "project_playtest":
                assert event["result"]["details"]["views"] == 3, str(event)[:400]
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
