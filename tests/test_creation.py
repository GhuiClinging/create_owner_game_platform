"""第五阶段。真实工作台 + 受控 pi 响应，永不访问外部供应商。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import threading
import time
import uuid

import pytest

from pi_factory import creation, game, game_preview
from tests.test_studio import call, rejected

pytest_plugins = ["tests.test_studio"]

READY = dict(status="ready", reply="试试点亮星星。", intent="点击星星，不计时",
             design="点击后星星点亮，再点复原", assumptions=["蓝色夜空"],
             checks=["点击切换颜色"], actions=["click:640:360"])
HTML = """<!doctype html><html lang="zh"><meta charset="utf-8"><style>
body{background:#ace;margin:0}button{width:100vw;height:100vh;font-size:48px;background:#21416b;color:white}
</style><button onclick="this.style.background='#f08';this.textContent='已点亮'">点星星</button></html>"""


def message(mode="discuss", text="点亮星星", **changes):
    return dict(dict(mode=mode, text=text, requestId=uuid.uuid4().hex, revision=0), **changes)


def wait(service, key, target):
    for _ in range(150):
        state = call(service, "projects/" + key)
        job = state["messages"][-1]["ai"]
        if job["stage"] == target:
            return state
        if job["stage"] not in creation.ACTIVE:
            pytest.fail(f"期望 {target}，实际 {job['stage']} {job.get('error')}")
        time.sleep(.035)
    pytest.fail(f"超时 {job['stage']}")


def action(state, command="confirm"):
    return dict(revision=state["revision"], action=command, token=state["messages"][-1]["ai"]["token"])


@pytest.fixture
def calls(monkeypatch):
    prompts = []

    def ask(prompt, receipt):
        prompts.append(prompt)
        receipt["model"] = "test/local"
        if prompt.startswith(creation.PLAN_PROMPT):
            view = json.loads(prompt[len(creation.PLAN_PROMPT):])["viewport"]
            return json.dumps(dict(READY, actions=["click:120:360"]) if view["width"] < 640 else READY)
        return HTML

    monkeypatch.setattr(game, "ask_pi", ask)
    monkeypatch.setattr(game_preview, "play", lambda *_: {})
    return prompts


def test_author_attached_once_to_project_and_usage(service, calls, tmp_path):
    from pi_factory import studio_runs

    first = message()
    key = call(service, "messages", first, **{"X-Studio-Author": "a"*32})["id"]
    assert wait(service, key, "awaiting")["author"] == "a"*32
    call(service, "messages", message("ask", "请问能单手玩吗", project=key, revision=1),
         **{"X-Studio-Author": "b"*32})
    call(service, "messages", message(text="调整大小", project=key, revision=1),
         **{"X-Studio-Author": "b"*32})
    wait(service, key, "awaiting")
    runs = studio_runs.recent(tmp_path)
    assert len(runs)==3
    assert all(r["author"]=="a"*32 and r["project"]==key for r in runs)
    assert all("a"*32 not in prompt for prompt in calls)
    rejected(422, service, "messages", message(), **{"X-Studio-Author": "invalid"})


def test_discuss_confirm_once_and_modify(service, calls, tmp_path):
    first = message(genre=["棋牌", "五子棋"])
    key = call(service, "messages", first)["id"]
    path = "projects/" + key
    old = wait(service, key, "awaiting")
    assert call(service, "messages", first)["id"] == key
    assert len(calls) == 1 and not old["versions"] and not list(tmp_path.glob("*/task.json"))
    rejected(409, service, path + "/prepare", dict(revision=1, checks="不绕过"))
    call(service, "messages", message(text="不用棋盘，点一下就好", project=key, revision=1))
    updated = wait(service, key, "awaiting")
    assert "五子棋" not in calls[-1] and "点一下" in calls[-1]
    assert "previousPlan" in calls[-1]
    rejected(409, service, path + "/decision", action(old))
    call(service, path + "/decision", action(updated))
    rejected(409, service, path + "/decision", action(updated))
    done = wait(service, key, "ready")
    assert len(calls) == 3
    version = done["versions"][0]
    assert version["actions"] == [game.parse_action("click:640:360")]
    assert version["design"]["assumptions"] == ["蓝色夜空"]
    task = tmp_path / version["id"] / "task.json"
    original = task.read_bytes()
    assert json.loads(original)["approval"]["source"] == "confirmed"
    call(service, "messages", message("direct", "把星星改大", project=key, revision=2))
    second = wait(service, key, "ready")
    assert len(second["versions"]) == 2 and len(calls) == 5
    assert second["versions"][-1]["baseline"] == version["id"]
    assert HTML in calls[-1] and "把星星改大" in calls[-1] and task.read_bytes() == original


@pytest.mark.parametrize("genre", [[], ["益智"], ["益智", "拼图"]])
@pytest.mark.parametrize("brief", ["来点轻松的", "点击右上角按钮后复原", "棋牌和音乐融合", "不要拼图，想整理彩砂"])
def test_intent_inputs(genre, brief, calls):
    creation.propose([dict(text=brief, genre=genre)], "discuss", {})
    data = json.loads(calls[0].removeprefix(creation.PLAN_PROMPT))
    assert data["conversation"] == [brief] and data.get("genreHint", []) == genre
    assert "genreHint" not in data or genre


@pytest.mark.parametrize("mode", ["discuss", "direct"])
def test_no_unsafe_development(service, calls, mode, tmp_path):
    key = call(service, "messages", message(mode, "做血腥暴力的游戏"))["id"]
    blocked = wait(service, key, "blocked")
    assert not calls and not list(tmp_path.glob("*/task.json"))
    rejected(409, service, "projects/" + key + "/decision", action(blocked))
    assert not game.unsafe_content("不要血腥暴力")


def test_clarification_invalid_plan_retry_and_cancel(service, calls, monkeypatch):
    replies = iter(['{"status":"clarify","reply":"星星还是花朵？"}',
                    json.dumps(dict(READY, actions=["click:9000:360"])), json.dumps(READY)])
    monkeypatch.setattr(game, "ask_pi", lambda *_: next(replies))
    key = call(service, "messages", message())["id"]
    path = "projects/" + key + "/decision"
    first = wait(service, key, "clarify")
    rejected(409, service, path, action(first))
    call(service, "messages", message(text="第一种", project=key, revision=1))
    failed = wait(service, key, "failed")
    call(service, path, action(failed, "retry"))
    ready = wait(service, key, "awaiting")
    rejected(409, service, path, action(failed, "retry"))
    call(service, path, action(ready, "cancel"))
    assert not wait(service, key, "stopped")["versions"]
    rejected(409, service, path, action(ready))


def test_stop_in_user_text_and_blocked_generated_page(service, monkeypatch, calls, tmp_path):
    key = call(service, "messages", message("direct", "先别做"))["id"]
    assert not wait(service, key, "clarify")["versions"] and not calls
    monkeypatch.setattr(game, "ask_pi", lambda prompt, _: json.dumps(READY) if
                        prompt.startswith(creation.PLAN_PROMPT) else "<html>血腥暴力</html>")
    key = call(service, "messages", message("direct"))["id"]
    failed = wait(service, key, "failed")
    assert "未通过基础检查" in failed["versions"][0]["error"]
    assert not list(tmp_path.glob("*/1/site/*"))


def test_stop_and_refresh(service, monkeypatch, calls):
    release = threading.Event()
    original = game.ask_pi

    def slow(*args):
        release.wait(5)
        return original(*args)

    monkeypatch.setattr(game, "ask_pi", slow)
    try:
        msg = message("direct")
        key = call(service, "messages", msg)["id"]
        assert call(service, "messages", msg)["id"] == key
        pending = wait(service, key, "planning")
        progress = message("follow", "现在做到哪了？", project=key, revision=1)
        call(service, "messages", progress)
        call(service, "messages", progress)
        saved = call(service, "projects/" + key)
        assert saved["revision"] == 1 and len(saved["messages"][0]["dialogue"]) == 1
        assert "分析需求" in saved["messages"][0]["dialogue"][0]["reply"]
        call(service, "projects/" + key + "/decision", action(pending, "stop"))
    finally:
        release.set()
    assert not wait(service, key, "stopped")["versions"]
    assert len(calls) <= 1


def test_repair_bounded_and_environment_retry_free(service, monkeypatch, calls):
    def fail(*_):
        raise game_preview.PlayError("试玩时出错：星星无响应")

    monkeypatch.setattr(game_preview, "play", fail)
    key = call(service, "messages", message("direct"))["id"]
    state = wait(service, key, "failed")
    repair = json.loads(calls[-1].splitlines()[-1])
    assert len(calls) == 3 and repair["source"] == HTML and "星星无响应" in repair["error"]
    assert state["versions"][0]["tries"] == 2

    def unavailable(*_):
        raise ValueError("找不到浏览器")

    monkeypatch.setattr(game_preview, "play", unavailable)
    key = call(service, "messages", message("direct"))["id"]
    state = wait(service, key, "failed")
    assert len(calls) == 5
    monkeypatch.setattr(game_preview, "play", lambda *_: {})
    call(service, "projects/" + key + "/decision", action(state, "retry"))
    version = wait(service, key, "ready")["versions"][0]
    assert len(calls) == 5 and version["tries"] == 2 and version["evidence"][-1]["source"] == 1


def test_static_page_not_delivered_and_blocked_history_filtered(service, monkeypatch, calls):
    key = call(service, "messages", message("direct", "血腥暴力"))["id"]
    wait(service, key, "blocked")
    monkeypatch.setattr(game_preview, "play", lambda *_: {"visualChange": False})
    call(service, "messages", message("direct", "改成点亮星星", project=key, revision=1))
    state = wait(service, key, "failed")
    assert state["versions"][0]["brief"] == "改成点亮星星"
    assert "没有可见反馈" in calls[-1]
    assert state["versions"][0]["tries"] == 2


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_two_modes_with_real_pi_and_browser(service, tmp_path, monkeypatch):
    from playwright.sync_api import sync_playwright, expect

    repo = Path(__file__).resolve().parents[1]
    agent = tmp_path / "mock-agent"
    agent.mkdir()
    (agent / "models.json").write_text(json.dumps({"providers": {"fixture": {
        "baseUrl": "https://pi-retry.invalid/v1", "api": "openai-completions", "apiKey": "fixture",
        "models": [{"id": "fixture", "name": "Fixture", "contextWindow": 131072, "maxTokens": 4096}],
    }}}))
    fixture = (repo / "tests/fixtures/pi-retry-provider.mjs").read_text()
    provider = tmp_path / "provider.mjs"
    provider.write_text(fixture.replace('content: "ok"', 'content: process.env.PI_TEST_REPLY'))
    fixture_config = game.studio_config.load().model_copy(update={"model":"fixture/fixture","supervisor":False,"disabled_skills":[]})
    monkeypatch.setattr(game.studio_config, "load", lambda: fixture_config)
    monkeypatch.setattr(game.models, "request_env", lambda _: {})
    original = game.rpc_turn
    prompts = []
    bad = "<html><body>test<script>throw Error('wrongColor')</script></body></html>"

    def invoke(argv, cwd, env, prompt, cancelled):
        if isinstance(argv, list) and argv[0] == str(repo / "bin/pi"):
            assert "--no-tools" in argv and "--no-extensions" in argv
            assert argv[1:3] == ["--mode", "rpc"]
            assert ("--system-prompt" in argv) == prompt.startswith(creation.PLAN_PROMPT)
            prompts.append(prompt)
            reply = json.dumps(READY) if prompt.startswith(creation.PLAN_PROMPT) else (
                bad if len(prompts) == 2 else HTML)
            env.pop("OPENROUTER_API_KEY", None)
            env.update(HOME=str(tmp_path), PI_CODING_AGENT_DIR=str(agent),
                                 PI_TEST_CALLS=str(tmp_path / "calls"), PI_TEST_OUTCOMES='["ok"]',
                                 PI_TEST_REPLY=reply)
            argv += ["-e", str(provider)]
        return original(argv, cwd, env, prompt, cancelled)

    monkeypatch.setattr(game, "rpc_turn", invoke)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(service)
        for mode in ("先讨论", "快速原型"):
            page.click("#new")
            expect(page.locator("#projects")).to_have_value("new")
            page.get_by_role("button", name=mode, exact=True).click()
            page.fill("#text", "点亮一颗星星，不计时。")
            page.click("#send")
            expect(page.locator("#history .bubble")).to_have_count(1)
            if mode == "先讨论":
                expect(page.locator("#status")).to_have_text("待确认", timeout=30000)
                page.reload()
                assert len(prompts) == 1 and not list(tmp_path.glob("*/task.json"))
                page.get_by_role("button", name="确认制作").click()
            expect(page.locator("#status")).to_have_text("可试玩", timeout=60000)
            star = page.frame_locator("iframe").locator("button")
            # 与正式游戏的跨源试玩一致，等浏览器完成首帧合成后只点击一次。
            expect(star).to_be_visible()
            star.evaluate("el => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))")
            star.click()
            expect(star).to_have_text("已点亮")
            page.reload()
            expect(page.locator("#status")).to_have_text("可试玩")
            if mode == "先讨论":
                assert "wrongColor" in prompts[2] and bad in prompts[2]
        assert len(prompts) == 5 and not errors
        author = page.evaluate("localStorage.getItem('chuangyou.author')")
        assert author and len(author) == 32
        assert {job["author"] for job in game.studio_runs.recent(tmp_path)} == {author}
        assert len(list(tmp_path.glob("*/task.json"))) == 2
        browser.close()


def follow(key, rev, text, mode="follow", **kwargs):
    return message(mode, text, project=key, revision=rev, **kwargs)


def test_paused_discussion_and_resume(service, calls, monkeypatch):
    started = threading.Event()
    original = game.ask_pi

    def slow(prompt, receipt):
        if not started.is_set():
            started.set()
            for _ in range(300):
                if game.cancel_requested.get()():
                    raise ValueError("cancelled")
                time.sleep(.01)
            raise AssertionError("未收到中断")
        if prompt.startswith("仅回答"):
            return "竖屏更适合单手操作。"
        return original(prompt, receipt)

    monkeypatch.setattr(game, "ask_pi", slow)
    key = call(service, "messages", message("direct"))["id"]
    assert started.wait(3)
    path = "projects/" + key
    old = wait(service, key, "planning")
    call(service, path + "/decision", action(old, "pause"))
    paused = wait(service, key, "paused")
    call(service, "messages", follow(key, 1, "如果改成竖屏会怎样？"))
    for _ in range(100):
        chat = call(service, path)["messages"][-1]["dialogue"]
        if "单手" in chat[0]["reply"]:
            break
        time.sleep(.01)
    assert "单手" in chat[0]["reply"] and not calls
    assert wait(service, key, "paused")["revision"] == 1
    call(service, "messages", follow(key, 1, "改为手机竖版"))
    updated = wait(service, key, "awaiting")
    assert updated["revision"] == 2 and not updated["versions"]
    assert "会怎样" not in calls[-1]
    rejected(409, service, path + "/decision", action(paused, "resume"))
    call(service, path + "/decision", action(updated))
    assert wait(service, key, "ready")["versions"][0]["viewport"]["input"] == "touch"


@pytest.mark.parametrize("when", ["planning", "building", "preview"])
def test_merge_late_result(service, calls, monkeypatch, tmp_path, when):
    entered, release = threading.Event(), threading.Event()
    original = game.ask_pi

    def hold():
        if not entered.is_set():
            entered.set()
            release.wait(6)

    def late(prompt, receipt):
        if prompt.startswith(creation.PLAN_PROMPT) and when == "planning":
            hold()
        if not prompt.startswith(creation.PLAN_PROMPT) and when == "building":
            hold()
        return original(prompt, receipt)

    def play(*args):
        if when == "preview":
            hold()
        return {}

    monkeypatch.setattr(game, "ask_pi", late)
    monkeypatch.setattr(game_preview, "play", play)
    key = call(service, "messages", message("direct", "做个横屏点星星"))["id"]
    assert entered.wait(3)
    path = "projects/" + key
    old = call(service, path)
    try:
        for n, change in enumerate(("手机竖屏，单手操作，其他规则不变", "不计时", "再加无限模式"), 1):
            msg = follow(key, n, change)
            call(service, "messages", msg)
            call(service, "messages", msg)
        queued = call(service, path)
        assert queued["revision"] == 4 and queued["messages"][-1]["ai"]["stage"] == "queued"
        rejected(409, service, path + "/decision", action(old, "stop"))
        rejected(409, service, "messages", follow(key, 1, "过时的要求"))
    finally:
        release.set()
    result = wait(service, key, "ready")
    assert all(m["ai"]["stage"] == "replaced" for m in result["messages"][:-1])
    assert [v["status"] for v in result["versions"]].count("preview_ready") == 1
    version = result["versions"][-1]
    assert version["viewport"]["height"] == 844 and version["viewport"]["input"] == "touch"
    assert all(word in calls[-1] for word in ("手机竖屏", "不计时", "无限模式"))
    assert len([p for p in calls if p.startswith(creation.PLAN_PROMPT)]) == 2
    assert '"checkpoint"' in calls[-2]
    if when == "preview":
        assert result["versions"][0]["status"] == "unpublished"
        assert version["baseline"] == result["versions"][0]["id"]
        rejected(404, service, call(service, "projects")["play"] + version["baseline"] + "/index.html")


def test_pause_after_source_restart_without_new_charge(service, calls, monkeypatch, tmp_path):
    import sqlite3
    entered, release = threading.Event(), threading.Event()

    def slow(*args):
        entered.set()
        release.wait(5)
        return {}

    monkeypatch.setattr(game_preview, "play", slow)
    key = call(service, "messages", message("direct"))["id"]
    assert entered.wait(3)
    try:
        call(service, "messages", follow(key, 1, "暂停任务"))
        wait(service, key, "pausing")
    finally:
        release.set()
    state = wait(service, key, "paused")
    assert state["versions"][-1]["status"] == "unpublished"
    call(service, "messages", follow(key, 1, "继续刚才的任务"))
    done = wait(service, key, "ready")
    assert len(calls) == 2 and done["versions"][-1]["tries"] == 1
    # 模拟服务写完试玩结果后退出，释放了项目锁但尚未写入最终状态。
    job = done["messages"][-1]["ai"]
    job["stage"] = "building"
    with sqlite3.connect(tmp_path / "studio.sqlite3") as db:
        creation.write(db, key, 1, job)
    failed = wait(service, key, "failed")
    assert "中断" in failed["messages"][-1]["ai"]["error"] and len(calls) == 2
    call(service, "projects/" + key + "/decision", action(failed, "retry"))
    assert wait(service, key, "ready")["versions"][-1]["tries"] == 1 and len(calls) == 2


@pytest.mark.parametrize("strategy", ["recheck", "rebuild", "patch"])
def test_strategy_and_target(service, calls, monkeypatch, strategy):
    key = call(service, "messages", message("direct"))["id"]
    wait(service, key, "ready")
    original = game.ask_pi

    def revise(prompt, receipt):
        answer = original(prompt, receipt)
        if prompt.startswith(creation.PLAN_PROMPT):
            return json.dumps(dict(READY, actions=["click:120:760"], strategy=strategy))
        return answer

    monkeypatch.setattr(game, "ask_pi", revise)
    call(service, "messages", follow(key, 1, "用新的操作验收", "direct", device="mobile", orientation="portrait"))
    version = wait(service, key, "ready")["versions"][-1]
    assert version["viewport"]["width"] == 390
    assert len(calls) == (3 if strategy == "recheck" else 4)
    assert bool(version["baseline"]) == (strategy != "rebuild")
    assert (HTML in calls[-1]) == (strategy == "patch")


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_live_workbench(service, calls, monkeypatch, tmp_path):
    from playwright.sync_api import sync_playwright, expect
    original = game.ask_pi
    def delayed(prompt, receipt):
        if not calls:
            calls.append(prompt)
            for _ in range(800):
                if game.cancel_requested.get()():
                    raise ValueError("已暂停")
                time.sleep(.025)
        return original(prompt, receipt)

    monkeypatch.setattr(game, "ask_pi", delayed)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(service)
        expect(page.locator("#projects")).to_have_value("cloud")
        page.click("#new")
        expect(page.locator("#projects")).to_have_value("new")
        page.get_by_text("快速原型", exact=True).click()
        page.fill("#text", "做个点亮星星的玩具")
        page.click("#send")
        expect(page.locator("#pause")).to_be_visible()
        page.fill("#text", "现在做到哪了？")
        page.click("#send")
        expect(page.locator("#history")).to_contain_text("最近保存：需求记录")
        page.click("#pause")
        expect(page.locator("#status")).to_have_text("已暂停")
        page.reload()
        expect(page.locator("#pause")).to_have_text("继续制作")
        page.click("#target")
        page.select_option("#platform", "mobile")
        page.select_option("#orientation", "portrait")
        page.click("#applyTarget")
        page.fill("#text", "支持单手玩")
        page.click("#send")
        expect(page.locator("#status")).to_have_text("待确认")
        page.get_by_role("button", name="确认制作").click()
        expect(page.locator("#status")).to_have_text("可试玩")
        page.click("#plan")
        expect(page.locator("#details")).to_contain_text("390 × 844")
        page.click("#chat")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.locator("#send").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors
        browser.close()


def test_rpc_pause_with_real_pi_and_offline_provider(service, tmp_path, monkeypatch):
    """真实 pi 在等待供应商时接收 abort。仅注册本地测试供应商。"""
    agent = tmp_path / "fixture-rpc"
    agent.mkdir()
    (agent / "models.json").write_text(json.dumps({"providers": {"fixture": {
        "baseUrl": "https://pi-retry.invalid/v1", "api": "openai-completions", "apiKey": "fixture",
        "models": [{"id": "fixture", "name": "Fixture", "contextWindow": 131072, "maxTokens": 4096}],
    }}}))
    provider = tmp_path / "paused.mjs"
    provider.write_text("""import {appendFileSync} from 'node:fs'
    export default function(){
      globalThis.fetch=async(_,opts)=>{
        appendFileSync(process.env.PI_TEST_CALLS,'started')
        return new Promise((resolve,reject)=>opts.signal.addEventListener('abort',()=>{
          appendFileSync(process.env.PI_TEST_CALLS,'-aborted')
          reject(new Error('cancelled'))
        }))
      }
    }""")
    fixture_config = game.studio_config.load().model_copy(update={"model":"fixture/fixture","supervisor":False,"disabled_skills":[]})
    monkeypatch.setattr(game.studio_config, "load", lambda: fixture_config)
    monkeypatch.setattr(game.models, "request_env", lambda _: {})
    log = tmp_path / "calls"
    original = game.rpc_turn

    def invoke(argv, cwd, env, prompt, cancelled):
        env.pop("OPENROUTER_API_KEY", None)
        env.update(HOME=str(tmp_path), PI_CODING_AGENT_DIR=str(agent), PI_TEST_CALLS=str(log))
        return original([*argv, "-e", str(provider)], cwd, env, prompt, cancelled)

    monkeypatch.setattr(game, "rpc_turn", invoke)
    key = call(service, "messages", message("direct"))["id"]
    try:
        for _ in range(300):
            if log.exists():
                break
            time.sleep(.04)
        assert log.exists()
    finally:
        call(service, "messages", follow(key, 1, "暂停"))
    assert not wait(service, key, "paused")["versions"]
    assert log.read_text() == "started-aborted"


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_portrait_touch_and_landscape_preview(tmp_path):
    files = {"index.html": b"""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
    <style>body{background:navy;touch-action:none;height:100vh;margin:0;color:white}</style>
    <body>tap<script>
    addEventListener('pointerdown', e=>{
        if(innerWidth===390 && innerHeight===844 && e.pointerType==='touch' && e.clientY>720)
          document.body.style.background='purple';
        if(innerWidth===844 && innerHeight===390 && e.pointerType==='touch' && e.clientX>720)
          document.body.style.background='green'
    })</script></body>"""}
    for direction, action in (("portrait", "click:110:760"), ("landscape", "drag:740:180:250:250")):
        view = creation.viewport(creation.target("", "mobile", direction))
        result = game_preview.play(files, [game.parse_action(action, view)], tmp_path, view)
        assert result["visualChange"] and result["viewport"] == view
        with pytest.raises(ValueError):
            game.parse_action("click:900:760", view)


def test_screen_choice_and_explicit_constraints(monkeypatch):
    assert creation.target("改成手机竖屏，不要横版") == dict(device="mobile", orientation="portrait")
    assert creation.target("PC端与手机同时支持")["device"] == "both"
    payload = dict(READY, screen="mobile-portrait", actions=["click:110:800"])
    monkeypatch.setattr(game, "ask_pi", lambda *_: json.dumps(payload))
    assert creation.propose([dict(text="单手操作", genre=[])], "direct", {}).screen == "mobile-portrait"
    with pytest.raises(ValueError):
        creation.propose([dict(text="只要电脑横版", genre=[])], "direct", {})


def test_timeout_uncertain_cost_and_dedup(service, monkeypatch):
    import subprocess
    seen = []

    def timeout(prompt, receipt):
        seen.append(prompt)
        receipt["model"] = "fixture"
        raise subprocess.TimeoutExpired("offline-pi", 600)

    monkeypatch.setattr(game, "ask_pi", timeout)
    msg = message("direct")
    key = call(service, "messages", msg)["id"]
    failed = wait(service, key, "failed")
    assert failed["messages"][0]["ai"]["calls"] == [{"model": "fixture"}]
    assert call(service, "messages", msg)["id"] == key
    rejected(409, service, "projects/" + key + "/decision", action(failed, "resume"))
    assert wait(service, key, "failed")["revision"] == 1 and len(seen) == 1
