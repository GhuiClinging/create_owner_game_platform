"""显式指定 CHUANGYOU_PILOT_OUTPUT 时，直接检查已导出的临时试点。"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit

import pytest

from pi_factory import game_preview
from tools import platform_pilot as pilot


def test_verified_game_rules():
    assert hashlib.sha256((pilot.PILOT / "rules.ts").read_bytes()).hexdigest() == (
        "02275c51e73865362028dfc439afd1af4eeb16e1b1ffad80bc07e42ceaa55eaf")
    assert pilot.script_id("f3d36aa4-36c9-4f07-84c8-19c665a7cbdd") == "f3d36qkNslPB4TIGcZlp8vd"


def test_device_mapping():
    if not shutil.which("node"):
        pytest.skip("需要 Node 24")
    subprocess.run(["node","--input-type=module","-e","""
        import {fit} from './device.ts'
        import assert from 'node:assert/strict'
        const safe={x:10,y:30,width:360,height:800}
        for (const flipped of [false,true]){
          const port=fit(safe,390,780,flipped)
          assert.deepEqual(port.point(190,430),{x:195,y:390})
          assert.equal(port.point(10,70).y,flipped?780:0)
        }
        assert.throws(()=>fit(safe,0,780))
    """], cwd=pilot.PILOT, check=True)


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER")!="1",reason="需要 Chrome 和 Node 24")
def test_browser_device():
    from playwright.sync_api import sync_playwright
    module = subprocess.check_output([
        "node", "--input-type=module", "-e",
        """import {stripTypeScriptTypes} from 'node:module'
        import {readFileSync} from 'node:fs'
        console.log(stripTypeScriptTypes(readFileSync('device.ts','utf8')))"""
    ],cwd=pilot.PILOT)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page=browser.new_page()
        page.set_content('<main style="position:absolute;left:10px;top:30px;width:360px;height:800px"></main>')
        page.add_script_tag(type="module",content=module.decode()+"""
          const area = document.querySelector('main')
          const events = window.events = []
          window.unbind = bindWeb(area, {
            start(id,p){events.push(['start',p.x,p.y])}, cancel(){events.push('cancel')},
            move(){}, end(){events.push('end')}, hide(){}, show(){}
          },fit(area.getBoundingClientRect(),390,780).point)
        """)
        page.wait_for_function("!!window.unbind")
        page.mouse.move(190,430)
        page.mouse.down()
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        page.mouse.up()
        page.mouse.click(190,430)
        page.evaluate("unbind()")
        page.mouse.click(190,430)
        assert page.evaluate("events")==[['start',195,390],'cancel',['start',195,390],'end']
        browser.close()


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_WEBKIT")!="1",reason="需要 Playwright WebKit")
def test_webkit_tap_drag_hold(tmp_path):
    files={"index.html":b"""<meta name="viewport" content="width=device-width,initial-scale=1">
    <button style="width:240px;height:120px;touch-action:none">0</button>
    <script>
    const b=document.querySelector('button')
    let start, x
    b.onpointerdown=e=>{start=performance.now(); x=e.clientX}
    b.onpointerup=e=>{
      if(e.pointerType!==(matchMedia('(pointer: coarse)').matches?'touch':'mouse'))return
      b.textContent=e.clientX>x+20?'drag':performance.now()-start>200?'hold':'tap'
    }
    </script>"""}
    rows=game_preview.verify_game(files,[
        dict(click="button",target="button",text="tap"),
        dict(drag="button",to=[.8,.5],target="button",text="drag"),
        dict(hold="button",ms=350,target="button",text="hold"),
    ],tmp_path,dict(width=390,height=844,input="touch"),lambda:False,engine="webkit")
    assert len(rows)==3 and all(r["browser"]=="webkit" for r in rows)
    assert [r["inputMode"] for r in rows].count("tap+simulated-drag-hold")==2


@pytest.fixture
def outputs():
    if not (value := os.getenv("CHUANGYOU_PILOT_OUTPUT")):
        pytest.skip("需指定本机 Creator 试点构建目录")
    return Path(value) / "garden/build"


def test_platform_exports(outputs):
    reports = [pilot.check(outputs / target) for target in pilot.TARGETS]
    assert len({r["gameSha256"] for r in reports})==1
    for target in pilot.TARGETS[1:]:
        assert not json.loads((outputs / target / "project.config.json").read_bytes())["appid"]
        assert script_in_scene(outputs / target)
        subprocess.run(["node", Path(pilot.__file__).with_name("check_mini_adapter.mjs"), outputs/target], check=True)


def script_in_scene(folder):
    path = folder / "assets/main/import" / pilot.SCENE[:2] / (pilot.SCENE + ".json")
    return pilot.script_id(pilot.COMPONENT) in path.read_text()


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER")!="1",reason="需要 Chrome")
@pytest.mark.parametrize("w,h,touch",[(390,844,True),(360,800,True),(1280,720,False)])
def test_play_cocos(outputs,tmp_path,w,h,touch):
    import mimetypes
    from playwright.sync_api import sync_playwright

    root=outputs / "web-mobile"
    files={f.relative_to(root).as_posix():f.read_bytes() for f in root.rglob("*") if f.is_file()}
    errors=[]
    def route(r):
        url=urlsplit(r.request.url)
        name=url.path[1:] or "index.html"
        if url.netloc!="game.invalid" or name not in files:
            errors.append(name)
            r.abort()
        else:
            r.fulfill(body=files[name],content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")

    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=game_preview.browser_path(),chromium_sandbox=True)
        ctx=browser.new_context(viewport={"width":w,"height":h},has_touch=touch,is_mobile=touch,service_workers="block")
        ctx.route("**/*",route)
        ctx.route_web_socket("**/*",lambda ws:ws.close())
        ctx.add_init_script(path=Path(game_preview.__file__).with_name("audio_probe.js"))
        p=ctx.new_page()
        p.set_default_timeout(10000)
        p.on("pageerror",lambda e:errors.append(str(e)))
        def loaded():
            p.wait_for_function("window.System && document.querySelector('#GameCanvas')")
            p.evaluate("async ()=>{window.engine=await System.import('cc')}")
            p.wait_for_function("""()=>engine.director.getScene()?.getChildByName('Canvas')
                ?.getComponent('Garden')?.enabledInHierarchy &&
                engine.director.getScene().getChildByName('Canvas').getChildByName('Garden')?.children.length>0""")
            p.wait_for_timeout(180)
        p.goto(game_preview.ORIGIN+'/')
        loaded()
        def pos(x,y):
            scale=min(w/390,h/780)
            return w/2+(x-195)*scale,h/2+(y-390)*scale
        def click(x,y):
            (p.touchscreen.tap if touch else p.mouse.click)(*pos(x,y))
        def drag(x,target):
            game_preview.gesture(p,touch,*pos(x,280),pos(target,280),0)
        def saved():
            return p.evaluate("JSON.parse(localStorage.getItem('chuangyou.garden.v1'))")
        def shot(name):
            p.wait_for_timeout(100)
            return p.screenshot(path=tmp_path / f"{name}.png")
        opening=shot('start')
        drag(80,310)
        assert not saved()
        p.evaluate("dispatchEvent(new Event('pagehide'))")
        assert saved()==dict(version=1,moves=[],muted=True),errors
        p.evaluate("dispatchEvent(new Event('pageshow'))")
        drag(80,195)
        drag(195,310)
        assert saved()["moves"]==[[0,1],[1,2]]
        assert shot('flower')!=opening
        assert not p.evaluate("__studioAudio().events")
        p.reload()
        loaded()
        click(100,640)
        assert saved()["moves"]==[[0,1]]
        click(310,75)
        assert saved()["muted"] is False
        p.wait_for_function("__studioAudio().events.some(e=>e.kind==='start'||e.kind==='playing')")
        click(280,640)
        assert saved()["moves"]==[]
        click(310,75)
        assert saved()["muted"] is True
        assert not errors
        browser.close()
