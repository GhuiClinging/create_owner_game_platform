"""本地网页全程离线。不读取用户作品，不调用模型。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
import uvicorn

from pi_factory import game, game_preview, studio


def test_restart_while_browser_keeps_old_connection():
    with studio._listener(0, "管理后台") as first:
        host, port = first.getsockname()
        assert host == "127.0.0.1"
        with pytest.raises(ValueError, match=f"管理后台端口 {port} 已被占用"):
            studio._listener(port, "管理后台")
        browser = socket.create_connection((host, port), timeout=3)
        accepted, _ = first.accept()
        accepted.close()
    # 浏览器已收到服务端关闭通知，但尚未主动关闭，模拟 FIN_WAIT_2 / CLOSE_WAIT。
    with browser:
        assert browser.recv(1) == b""
        with studio._listener(port, "管理后台") as restarted:
            assert restarted.getsockname() == (host, port)


@pytest.fixture
def service(tmp_path):
    with socket.socket() as ui, socket.socket() as preview:
        ui.bind(("127.0.0.1", 0))
        preview.bind(("127.0.0.1", 0))
        port = ui.getsockname()[1]
        app = studio.studio(tmp_path, port, preview.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app, proxy_headers=False, access_log=False,
                                               log_level="error", ws="none"))
        thread = threading.Thread(target=server.run, args=([ui, preview],), daemon=True)
        thread.start()
        try:
            for _ in range(300):
                if server.started:
                    break
                time.sleep(.01)
            assert server.started
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def call(origin, path, body=None, **headers):
    url = path if path.startswith("http:") else origin + "/api/" + path
    request = Request(url, None if body is None else json.dumps(body).encode(),
                      headers={"Content-Type": "application/json", "X-Studio-Request": "studio",
                               "Origin": origin, **headers})
    with urlopen(request, timeout=5) as response:
        return json.load(response)


def rejected(status, *args, **kwargs):
    with pytest.raises(HTTPError) as exc:
        call(*args, **kwargs)
    exc.value.close()
    assert exc.value.code == status


@pytest.mark.parametrize("genre", [[], ["益智"], ["棋牌", "五子棋"]])
def test_free_text_and_only_current_genre(service, tmp_path, genre):
    text = "拖动彩砂，不需要棋盘"
    msg = dict(revision=0, text=text, genre=["动作", "跑酷"])
    key = call(service, "messages", msg)["id"]
    path = "projects/" + key
    rejected(409, service, "messages", dict(msg, project=key))
    call(service, "messages", dict(project=key, revision=1, text="不要音效", genre=genre))
    checks = dict(revision=2, checks="拖动改变流向\n全程静音")
    rejected(409, service, path + "/prepare", dict(checks, revision=1))
    call(service, path + "/prepare", checks)
    rejected(409, service, path + "/prepare", checks)
    project = call(service, path)
    assert len(project["versions"]) == 1
    assert project["messages"][0]["genre"] == msg["genre"]
    version = project["versions"][0]
    assert version["status"] == "prepared"
    assert version["brief"] == text + "\n不要音效"
    assert version["checks"] == ["拖动改变流向", "全程静音"]
    task = json.loads((tmp_path / version["id"] / "task.json").read_bytes())
    assert not task["attempts"]
    assert "跑酷" not in task["prompt"]
    if genre:
        assert task["spec"]["genreHint"] == genre
        assert genre[-1] in task["prompt"] and "冲突时忽略分类" in task["prompt"]
    else:
        assert "genreHint" not in task["prompt"]


def test_isolation(service):
    prefix = call(service, "projects")["play"]
    msg = dict(revision=0, text="拼图")
    for origin in ["null", "https://example.com", prefix.split("/play/")[0]]:
        rejected(403, service, "messages", msg, Origin=origin)
    rejected(403, service, "projects", Host="example.com")
    rejected(403, service, "messages", msg, **{"X-Studio-Request": ""})
    rejected(403, service, prefix.split("/play/")[0]+"/api/messages", msg)
    rejected(403, service, prefix+"cloud1/index.html", msg)
    rejected(404, service, prefix+"cloud1/task.json")
    rejected(404, service, prefix+"cloud1/%2e%2e/app.js")
    for invalid in [["拼图"], ["棋牌", "消除"], ["棋牌", "五子棋", "test"]]:
        rejected(422, service, "messages", dict(msg, genre=invalid))
    assert len(call(service, "projects")["items"]) == 1


def test_web_versions_reuse_cli_and_protect_files(service, tmp_path, monkeypatch):
    monkeypatch.setattr(game_preview, "play", lambda *_: {})
    key = call(service, "messages", dict(revision=0, text="涟漪"))["id"]
    path = "projects/" + key
    site = Path(__file__).parent / "fixtures" / "ripple"
    for n in range(1, 3):
        if n == 2:
            call(service, "messages", dict(revision=1, project=key, text="慢一点"))
        call(service, path + "/prepare", dict(revision=n, checks="可操作"))
        task = tmp_path / call(service, path)["versions"][-1]["id"]
        game.execute(task, source=site if n == 1 else tmp_path / "missing")
    versions = call(service, path)["versions"]
    assert [v["status"] for v in versions] == ["preview_ready", "failed"]
    prefix = call(service, "projects")["play"]
    with urlopen(prefix + versions[0]["id"] + "/water.js") as res:
        assert res.read() == (site / "water.js").read_bytes()
        assert "sandbox allow-scripts;" in res.headers["Content-Security-Policy"]
    rejected(404, service, prefix + task.name + "/index.html")
    game.execute(task, source=site, resume=True)
    assert call(service, path)["versions"][-1]["tries"] == 2
    from pi_factory import project_storage as objects
    (objects.local_location(objects.slot(task/"2","previews","site")) / "index.html").write_text("changed")
    rejected(404, service, prefix + task.name + "/index.html")
    assert len(call(service, "projects")["items"]) == 2


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="按需启动本机 Chromium")
def test_studio_browser(service, tmp_path):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800}, has_touch=True)
        page.set_default_timeout(4500)
        errors, requests = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: requests.append(r.url))
        page.goto(service)
        expect(page.locator(".brand")).to_have_text("创游")
        expect(page).to_have_title("创游 · AI 小游戏创作平台")
        canvas = page.frame_locator("iframe").locator("canvas")
        expect(canvas).to_have_attribute("data-state", "idle")
        page.select_option("#versions", "cloud1")
        page.wait_for_function("document.querySelector('iframe').src.includes('/cloud1/')")
        page.reload()
        expect(page.locator("#versions")).to_have_value("cloud1")
        expect(canvas).to_be_visible()
        assert canvas.evaluate("el=>{try{return parent.document.title}catch{return 'blocked'}}") == "blocked"
        assert canvas.evaluate("""async (el,url)=>{
          try {await fetch(url+'/api/messages',{method:'POST',body:'{}'});return false}
          catch{return true}
        }""", service)
        def sized(size):
            page.frames[1].wait_for_function("s=>innerWidth+'x'+innerHeight===s", arg=size)

        for size in ["1366x768", "360x800", "390x844", "430x932", "768x1024"]:
            page.select_option("#device", size)
            sized(size)
        page.click("#rotate")
        sized("1024x768")
        page.select_option("#device", "390x844")
        sized("390x844")
        for simulate in (False, True):
            if simulate:
                with page.expect_event("framenavigated"):
                    page.check("#touch")
                page.wait_for_function("document.querySelector('iframe').src.includes('?touch=1')")
                expect(canvas).to_have_attribute("data-state", "idle")
            box = page.locator("iframe").bounding_box()
            x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
            canvas.evaluate("""el=>{
              window.types=[]
              for(const t of ['pointerdown','touchstart','touchmove','touchend'])
                el.addEventListener(t,e=>types.push(e.pointerType||e.type))
            }""")
            page.mouse.move(x,y)
            page.mouse.down()
            expect(canvas).to_have_attribute("data-state", "press")
            page.mouse.move(x+35,y+20,steps=5)
            expect(canvas).to_have_attribute("data-state", "drag")
            page.mouse.up()
            expect(canvas).to_have_attribute("data-state", "idle")
            events = canvas.evaluate("el=>types")
            if simulate:
                assert {"touch","touchstart","touchmove","touchend"} <= set(events)
            else:
                assert events == ["mouse"]
            page.mouse.move(x,y)
            page.mouse.down()
            page.mouse.move(box["x"]-15,y,steps=4)
            expect(canvas).to_have_attribute("data-state", "idle")
            page.mouse.up()
        with page.expect_event("framenavigated"):
            page.click("#reset")
        expect(canvas).to_have_attribute("data-state", "idle")
        # Chromium 原生触摸模拟，和网页自己的鼠标转换分开测。
        cdp = page.context.new_cdp_session(page)
        for kind, points in [("touchStart", [{"x": x, "y": y}]),
                             ("touchMove", [{"x": x+46, "y": y}]), ("touchEnd", [])]:
            cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})
            if points:
                expect(canvas).to_have_attribute("data-state", "press" if kind=="touchStart" else "drag")
        expect(canvas).to_have_attribute("data-state", "idle")
        page.click("#genre")
        page.get_by_text("益智", exact=True).click()
        page.get_by_text("拼图", exact=True).click()
        page.get_by_text("棋牌", exact=True).click()
        expect(page.locator("#selected")).to_have_text("棋牌")
        page.get_by_text("五子棋", exact=True).click()
        page.click("#done")
        page.fill("#text", "棋盘上连接五颗星星")
        page.click("#send")
        expect(page.locator("#history .bubble")).to_contain_text("棋盘上连接五颗星星")
        expect(page.locator("#history .bubble")).to_have_count(1)
        page.reload()
        expect(page.locator("#selected")).to_have_text("棋牌 / 五子棋")
        page.click("#plan")
        page.fill("#details textarea", "连成一线有反馈")
        page.get_by_role("button", name="准备本地任务").click()
        expect(page.locator("#status")).to_have_text("待执行")
        tasks = list(tmp_path.glob("*/task.json"))
        assert len(tasks) == 1
        # 通过真实任务执行器导入本地样例，确认网页轮询能展示可玩版本。
        import subprocess
        import sys
        site = Path(__file__).parent / "fixtures" / "ripple"
        import shlex
        command = page.locator("#details code").filter(has_text="--source /path/to/site").inner_text()
        argv = shlex.split(command)
        assert argv[:4] == ["uv", "run", "--locked", "python"]
        assert Path(argv[argv.index("--library")+1]) == tmp_path.resolve()
        # 子进程也使用隔离配置，避免把样例写入本机真实存储。
        from pi_factory import deployment
        entry = ("import sys; from pathlib import Path; from pi_factory import deployment,game; "
                 "deployment.ENV=Path(sys.argv[1]); sys.exit(game.main(sys.argv[2:]))")
        assert argv[4:6] == ["-m","pi_factory.game"]
        subprocess.run([sys.executable, "-c", entry, str(deployment.ENV), *argv[6:-1], str(site)], check=True, timeout=40)
        expect(page.locator("#status")).to_have_text("可试玩", timeout=8000)
        expect(page.frame_locator("iframe").locator("h1")).to_have_text("一池微光")
        page.click("#chat")
        page.click("#genre")
        page.click("#clear")
        page.click("#done")
        page.fill("#text", "去掉棋盘，只留水波")
        page.click("#send")
        expect(page.locator("#history .bubble")).to_have_count(2)
        page.click("#plan")
        page.get_by_role("button", name="准备本地任务").click()
        expect(page.locator("#status")).to_have_text("待执行")
        page.reload()
        expect(page.locator("#selected")).to_have_text("游戏类型")
        expect(page.frame_locator("iframe").locator("h1")).to_have_text("一池微光")
        page.select_option("#projects", "cloud")
        expect(page.locator("#title")).to_have_text("揉散云朵")
        page.set_viewport_size({"width": 375, "height": 720})
        page.click("#playTab")
        expect(canvas).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors
        assert all(url.startswith("http://127.0.0.1:") for url in requests)
        browser.close()
