"""管理操作只能修改临时配置，模型调用均由离线替身完成。"""

import json
import os
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError

import pytest
import uvicorn

from pi_factory import (
    admin,
    engineering,
    game,
    game_preview,
    studio_config,
    studio_runs,
    studio_skills,
    worker,
)
from pi_factory.studio_review import Supervisor
from tests.test_studio import call, rejected

pytest_plugins = ["tests.test_studio"]
real_ask = game.ask_pi


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    p = tmp_path / "studio.toml"
    p.write_bytes(studio_config.PATH.read_bytes())
    monkeypatch.setattr(studio_config, "PATH", p)

    def forbidden(*args, **kw):
        raise AssertionError("禁止外部推理")

    monkeypatch.setattr(game, "ask_pi", forbidden)
    studio_runs.initialize(tmp_path)


@pytest.fixture
def management(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                admin.application(tmp_path, port), proxy_headers=False, access_log=False, ws="none"
            )
        )
        thread = threading.Thread(target=server.run, args=([sock],), daemon=True)
        thread.start()
        try:
            for _ in range(300):
                if server.started:
                    break
                time.sleep(0.01)
            assert server.started
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def login(url, username="admin", password="test-owner-only"):
    res = call(url, "login", {"username": username, "password": password})
    return {"Authorization": "Bearer " + res["token"]}


@pytest.mark.parametrize("password", ["短", "a" * 512, "", "   "], ids=["short", "long", "empty", "spaces"])
def test_owner_password(monkeypatch, password):
    from pi_factory import deployment

    data = deployment.dotenv_values(deployment.ENV, interpolate=False)
    data["ADMIN_PASSWORD"] = password
    monkeypatch.setattr(deployment, "dotenv_values", lambda *args, **kwargs: data)
    deployment.deployment.cache_clear()
    if not password.strip():
        with pytest.raises(ValueError, match="密码不能为空"):
            deployment.deployment()
        return
    body = admin.Login(username=deployment.deployment().ADMIN_USERNAME, password=password)
    assert admin.Accounts().login(body)["owner"]


def test_staff_password(management):
    owner = login(management)
    change = {"username": "staff", "action": "create"}
    rejected(422, management, "accounts", dict(change, password=""), **owner)
    call(management, "accounts", dict(change, password="x"), **owner)
    login(management, "staff", "x")
    change["action"] = "reset"
    rejected(422, management, "accounts", dict(change, password="  "), **owner)
    call(management, "accounts", dict(change, password="x" * 512), **owner)
    login(management, "staff", "x" * 512)
    rejected(401, management, "login", {"username": "staff", "password": "x" * 256})


def test_separate_ports_and_roles(service, management):
    assert service != management
    for suffix in ("/admin", "/ui/admin.css", "/ui/admin.js", "/api/admin", "/api/login"):
        rejected(404, service, service + suffix)
    rejected(401, management, "admin")
    rejected(401, management, management + "/console")
    rejected(401, management, "login", {"username": "admin", "password": "wrong-password"})
    owner = login(management)
    other = {"username": "staff", "password": "new-staff-password"}
    call(management, "accounts", dict(other, action="create"), **owner)
    auth = login(management, **other)
    assert call(management, "admin", **auth)["settings"]
    rejected(403, management, "accounts", **auth)
    rejected(403, management, "accounts", dict(other, action="create"), **auth)
    rejected(403, management, "admin", Origin=service, **auth)
    call(
        management,
        "accounts",
        {"username": "staff", "action": "reset", "password": "replacement-test"},
        **owner,
    )
    rejected(401, management, "admin", **auth)
    rejected(401, management, "login", other)
    auth = login(management, "staff", "replacement-test")
    call(management, "accounts", {"username": "staff", "action": "disable"}, **owner)
    rejected(401, management, "admin", **auth)
    call(management, "accounts", {"username": "staff", "action": "enable"}, **owner)
    rejected(401, management, "admin", **auth)
    call(management, "logout", {}, **owner)
    rejected(401, management, "admin", **owner)


def update(**kw):
    cfg = studio_config.load()
    studio_config.update(
        studio_config.Change(
            version=studio_config.version(cfg),
            settings=studio_config.Settings.model_validate({**cfg.model_dump(), **kw}),
        )
    )


def test_admin_permissions_and_hot_reload(management, tmp_path, monkeypatch):
    service = management
    monkeypatch.setenv("OPENROUTER_API_KEY", "private-test-router-value")
    auth = login(service)
    rejected(403, service, "admin", Origin="https://invalid.example")
    data = call(service, "admin", **auth)
    assert data["providers"]["openrouter"] == {
        "name": "OpenRouter",
        "variable": "OPENROUTER_API_KEY",
        "configured": True,
    }
    assert "private-test-router-value" not in json.dumps(data)
    payload = {"settings": data["settings"], "version": data["version"]}
    settings = payload["settings"]
    settings.update(thinking="high", max_tokens=0, max_seconds=0)
    rejected(422, service, "admin", payload, **auth)
    settings.update(max_tokens=80, disabled_skills=["../bad"])
    rejected(422, service, "admin", payload, **auth)
    settings["disabled_skills"] = ["card-game"]
    with studio_runs.scope(tmp_path, "key", "offline") as result:
        run = studio_runs.current.get()
        run.observe({"type": "message_end", "message": {"role": "assistant", "usage": {"totalTokens": 90}}})
        assert call(service, "admin", payload, **auth)["runs"][0]["tokens"] == 90
        with pytest.raises(studio_runs.BudgetError, match="Token"):
            run.check(True)
        rejected(409, service, "admin", payload, **auth)
        cfg = studio_config.load()
        assert cfg.thinking == "high" and "card-game" not in studio_skills.materials(cfg)
        update(max_tokens=180)
        run.check(True)
        result["status"] = "ready"
    assert not call(service, "admin", **auth)["runs"][0]["active"]
    with studio_runs.scope(tmp_path, "key", "offline"):
        assert studio_runs.current.get().job["tokens"] == 90
        studio_runs.current.get().observe({"type": "message_end", "message": {"role": "assistant"}})
        with pytest.raises(studio_runs.BudgetError, match="用量"):
            studio_runs.check(True)


def test_post_commit_mismatch(management):
    auth = login(management)
    data = call(management, "admin", **auth)
    with studio_config.database() as db:
        db.executescript("""
            CREATE TRIGGER ignore_change BEFORE UPDATE ON preferences
            BEGIN SELECT RAISE(IGNORE); END;
            CREATE TRIGGER wrong_account AFTER INSERT ON managers
            BEGIN UPDATE managers SET enabled=0 WHERE name=NEW.name; END;
        """)
    settings = dict(data["settings"], max_tokens=999)
    rejected(409, management, "admin", dict(version=data["version"], settings=settings), **auth)
    assert studio_config.load().model_dump() == data["settings"]
    rejected(409, management, "accounts", dict(action="create", username="staff", password="x"), **auth)
    assert call(management, "accounts", **auth) == [{"username": "staff", "enabled": False}]


def test_settings_validation_and_older_page(management):
    auth = login(management)
    update(independent_qa=False)
    data = call(management, "admin", **auth)
    settings = data["settings"]

    def submit(**changes):
        payload = {"settings": {**settings, **changes}, "version": data["version"]}
        return call(management, "admin", payload, **auth)

    for changes, hint in [
        ({"unknown_field": "private-test"}, "重启"),
        ({"max_seconds": 0, "max_tokens": 0}, "不能同时为 0"),
        ({"fallbacks": [{"model": settings["model"], "thinking": "high"}]}, "不能重复"),
        ({"parallel_projects": 17}, "并行工程数"),
    ]:
        with pytest.raises(HTTPError) as error:
            submit(**changes)
        with error.value as response:
            assert response.code == 422
            detail = json.load(response)["detail"]
            assert hint in detail and "private-test" not in detail
    settings.pop("independent_qa")
    submit(supervisor=True)
    assert studio_config.load().supervisor and not studio_config.load().independent_qa


def test_agent_usage_by_route_and_resume(tmp_path, monkeypatch):
    from pi_factory import models
    from types import SimpleNamespace

    cfg = studio_config.load()
    backup = studio_config.ModelChoice(model="openai/gpt-5.4", thinking="high")
    update(fallbacks=[backup])
    monkeypatch.setattr(models, "request_env", lambda _: {})
    monkeypatch.setattr(game, "ask_pi", real_ask)

    def invoke(argv, *args, **kwargs):
        failed = "openrouter" in argv
        event = {"type": "message_end", "message": {"role":"assistant",
                 "content":[{"type":"text","text":"private-response"}],
                 "stopReason":"error" if failed else "stop", "errorMessage":"429" if failed else "",
                 "usage":{"input":10,"cacheRead":6,"output":2,"cost":{"total":0.0123}}}}
        run = studio_runs.current.get()
        run.observe(dict(event, type="message_update"))
        run.observe(event)
        return SimpleNamespace(returncode=0, stdout=json.dumps(event)+'\n{"type":"agent_end"}')

    monkeypatch.setattr(game, "rpc_turn", invoke)
    for _ in range(2):
        with studio_runs.scope(tmp_path,"key","用量","策划"):
            game.ask_pi("private-question",{})
    job = studio_runs.recent(tmp_path)[0]
    assert "private" not in json.dumps(job)
    assert job["calls"]==4 and job["tokens"]==72
    primary, second = job["agents"]
    assert primary["model"]==cfg.model and primary["failed"]==2
    assert second["model"]==backup.model and second["failed"]==0
    for row in (primary,second):
        assert row["usd"]=="0.0246" and row["cacheRead"]==12 and row["tokens"]==36
        assert row["calls"]==2 and row["messages"]==2 and row["running"]==0


def test_supervisor_feedback_and_block(tmp_path, monkeypatch):
    ready = threading.Event()
    proceed = threading.Event()

    def review(prompt, receipt):
        assert studio_runs.role.get() == "监督" and "secret.png" not in prompt
        assert studio_runs.current.get()
        ready.set()
        assert proceed.wait(3)
        return json.dumps({"blocker": True, "feedback": "按钮重叠"})

    monkeypatch.setattr(game, "ask_pi", review)
    attempt = {}
    files = {k: b"" for k in ("index.html", "style.css", "src/main.ts", "play.json", "secret.png")}
    with studio_runs.scope(tmp_path, "key", "example"):
        with Supervisor({}, attempt, lambda: False) as session:
            session.submit(files, "a")
            assert ready.wait(3) and studio_runs.recent(tmp_path)[0]["reviewing"]
            proceed.set()
            session.future.result(timeout=3)
            assert "按钮重叠" in session.poll()
            with pytest.raises(game_preview.PlayError, match="按钮重叠"):
                session.finish(files, "a")
        assert len(attempt["reviews"]) == 1
        assert not studio_runs.recent(tmp_path)[0]["reviewing"]


def test_parallel_slots_and_budget(tmp_path, monkeypatch):
    update(parallel_projects=2, max_seconds=10, max_tokens=0)
    (tmp_path / ".locks").mkdir()
    barrier = threading.Barrier(2, timeout=3)

    def run(task, *args):
        barrier.wait()
        return task.name

    monkeypatch.setattr(engineering, "run_attempts", run)
    with ThreadPoolExecutor(2) as pool:
        jobs = [
            pool.submit(engineering.develop, tmp_path / k, {}, lambda *_: True, lambda: False) for k in "ab"
        ]
        assert [j.result(timeout=4) for j in jobs] == ["a", "b"]
    with studio_runs.scope(tmp_path, "other", "example"):
        studio_runs.current.get().start -= 11
        with pytest.raises(studio_runs.BudgetError, match="时长"):
            studio_runs.check()


def test_tool_and_playtest_length_do_not_limit_development():
    workspace = worker.Worker()
    for _ in range(100):
        workspace.checkpoint({})
    assert workspace.steps == 100
    actions = [{"click": "button", "color": "button"}] * 28
    assert game_preview.scenarios(json.dumps(actions)) == actions


def test_skill_directory_is_explicit_and_lazy(tmp_path):
    cfg = studio_config.load().model_copy(update={"disabled_skills": ["card-game"]})
    guide = studio_skills.instructions(cfg, "开发", tmp_path)
    docs = json.loads((tmp_path / "catalog.json").read_text())
    index = docs.pop("genre-index")
    assert set(docs) == set(studio_skills.SKILLS) - {"card-game"}
    assert "mahjong" in index and "card-game" not in index
    assert "genre-index" in guide
    assert all(word not in guide + engineering.PROMPT for word in ("发牌", "选牌", "纸牌", "麻将", "三消"))
    assert "card-game" not in guide and "touch-interaction" in guide
    assert all(body and body not in guide for body in docs.values())
    assert not studio_skills.instructions(cfg, "答疑", tmp_path)
    cfg.disabled_skills = [k for k, v in studio_skills.SKILLS.items() if v[0] == "genres"]
    assert "genre-index" not in studio_skills.instructions(cfg, "开发", tmp_path)
    assert "genre-index" not in json.loads((tmp_path / "catalog.json").read_text())


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="显式启用浏览器")
@pytest.mark.parametrize("legacy", [True, False])
def test_save_openrouter_fallback(management, legacy):
    from playwright.sync_api import expect, sync_playwright

    update(thinking="high")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()

        def old_api(route):
            if route.request.method == "POST" and "independent_qa" in route.request.post_data_json["settings"]:
                route.fulfill(status=422, json={"detail": "旧服务无法识别新字段"})
                return
            response = route.fetch()
            data = response.json()
            data["settings"].pop("independent_qa")
            route.fulfill(response=response, json=data)

        if legacy:
            page.route(management + "/api/admin", old_api)

        def sign_in():
            page.goto(management)
            page.locator("[name=username]").fill("admin")
            page.locator("[name=password]").fill("test-owner-only")
            page.locator("#login button").click()
            expect(page.locator("#signal")).to_have_text("已连接")

        sign_in()
        page.locator("[data-view=config]").click()
        page.locator("[data-pane=quality]").click()
        qa = page.locator("[name=independent_qa]")
        if legacy:
            expect(qa).to_be_disabled(timeout=1500)
            expect(page.get_by_text("重启创游", exact=False)).to_be_visible()
        else:
            expect(qa).to_be_checked()
        page.locator("[data-pane=routes]").click()
        page.locator("#append").click()
        fallback = "openrouter/openai/gpt-6-astra"
        page.get_by_label("备用 1", exact=True).select_option(fallback)
        page.locator("[data-pane=quality]").click()
        page.locator("[name=supervisor]").check()
        page.locator("#save").click()
        expect(page.locator("#feedback")).to_have_text("保存成功")
        cfg = studio_config.load()
        assert cfg.supervisor and cfg.independent_qa
        assert cfg.fallbacks == [studio_config.ModelChoice(model=fallback, thinking="high")]
        sign_in()
        expect(page.get_by_label("备用 1", exact=True)).to_have_value(fallback)
        expect(page.locator("[name=supervisor]")).to_be_checked()
        browser.close()


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="显式启用浏览器")
def test_monitor_paging_and_polling(management, tmp_path):
    from playwright.sync_api import expect, sync_playwright

    for i in range(12):
        with studio_runs.scope(tmp_path, f"job-{i}", f"测试工程 {i}") as result:
            result["status"] = "failed" if i == 0 else "ready"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.goto(management)
        page.locator("[name=username]").fill("admin")
        page.locator("[name=password]").fill("test-owner-only")
        page.locator("#login button").click()
        expect(page.locator("#latest .brief")).to_have_count(5)
        page.locator("#allRuns").click()
        expect(page.locator("#runs details")).to_have_count(10)
        page.locator("#next").click()
        expect(page.locator("#runs details")).to_have_count(2)
        page.locator("#filter").select_option("failed")
        expect(page.locator("#runs details")).to_have_count(1)
        page.locator("#runs summary").click()
        with studio_runs.scope(tmp_path, "new-job", "新增工程"):
            expect(page.locator("#total")).to_have_text("13", timeout=7000)
            expect(page.locator("#runs .detail")).to_be_visible()
            expect(page.locator("#filter")).to_have_value("failed")
            page.locator("[data-view=home]").click()
            page.locator("#allRuns").click()
            expect(page.locator("#matches")).to_have_text("共 13 条")
        browser.close()


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="显式启用浏览器")
def test_overview_shortcuts(management, tmp_path):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(7000)
        page.goto(management)
        page.locator("[name=username]").fill("admin")
        page.locator("[name=password]").fill("test-owner-only")
        page.locator("#login button").click()
        expect(page.locator("#total")).to_have_text("0")
        page.locator("#tokens").click()
        expect(page.locator("#tokenHelp")).to_contain_text("暂无 Token")
        page.keyboard.press("Escape")
        page.locator("[data-stat=all]").press("Enter")
        expect(page.locator("#matches")).to_have_text("共 0 条")
        page.locator("#query").fill("旧筛选")
        page.locator("[data-view=home]").click()
        with studio_runs.scope(tmp_path, "finished", "已结束"):
            studio_runs.record("结算", tokens=120)
        with studio_runs.scope(tmp_path, "review", "复核任务"), studio_runs.scope(tmp_path, "dev", "开发任务"):
            # 同时有执行任务和监督任务，检查筛选结果及历史用量回退。
            studio_runs.current.get().record("检查", reviewing=True, tokens=80)
            expect(page.locator("#active")).to_have_text("2")
            expect(page.locator("#reviews")).to_have_text("1")
            for card, status, count in [("active", "active", 2), ("reviews", "reviewing", 1), ("total", "all", 3)]:
                page.locator("#" + card).click()
                expect(page.locator("#taskView")).to_be_visible()
                expect(page.locator("#filter")).to_have_value(status)
                expect(page.locator("#query")).to_have_value("")
                expect(page.locator("#matches")).to_have_text(f"共 {count} 条")
                page.locator("[data-view=home]").click()
            page.locator("#tokens").click()
            expect(page.locator("#tokenTotal")).to_have_text("200 Token")
            expect(page.locator("#tokenRows b")).to_have_text(["120", "80"])
            page.locator("#tokenGroup").select_option("day")
            assert sum(map(int, page.locator("#tokenRows b").all_text_contents())) == 200
            assert page.locator("#tokenDetail").evaluate("e=>e.scrollWidth<=e.clientWidth")
            page.locator("#closeTokens").click()
            expect(page.locator("#tokenDetail")).to_be_hidden()
        browser.close()


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="显式启用浏览器")
def test_admin_feedback(management, monkeypatch):
    from playwright.sync_api import expect, sync_playwright

    release = threading.Event()
    save = studio_config.update

    def slow_save(change):
        assert release.wait(8)
        return save(change)

    monkeypatch.setattr(studio_config, "update", slow_save)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page(viewport={"width": 390, "height": 780})
        page.goto(management)
        page.locator("[name=username]").fill("admin")
        page.locator("[name=password]").fill("test-owner-only")
        page.locator("#login button").click()
        expect(page.locator("#signal")).to_have_text("已连接")
        toast = page.locator("#feedback")
        expect(toast).to_be_hidden()
        page.locator("[data-view=config]").click()
        page.locator("[data-pane=limits]").click()
        minutes = page.locator("[name=max_minutes]")
        minutes.fill("44")
        page.locator("#editor").evaluate("e=>e.scrollTop=100")
        page.locator("#save").click()
        try:
            expect(page.locator("#save")).to_have_attribute("aria-busy", "true")
            expect(page.locator("#reload")).to_be_disabled()
            expect(toast).to_be_hidden()
            assert studio_config.load().max_seconds != 44 * 60
        finally:
            release.set()
        expect(toast).to_have_text("保存成功")
        expect(toast).to_be_in_viewport(ratio=1)
        assert studio_config.load().max_seconds == 44 * 60
        assert page.locator("#editor").evaluate("e=>e.scrollTop") == 100
        assert toast.evaluate("e=>e.getBoundingClientRect().bottom") <= page.locator("#save").bounding_box()["y"]
        expect(toast).to_be_hidden(timeout=3000)
        update(max_seconds=29 * 60)
        page.locator("#reload").click()
        expect(toast).to_have_text("刷新成功")
        expect(minutes).to_have_value("29")
        expect(page.locator("#limits")).to_be_visible()
        with studio_config.database() as db:
            db.executescript("""
                CREATE TRIGGER reject_save BEFORE UPDATE ON preferences
                BEGIN SELECT RAISE(IGNORE); END;
            """)
        minutes.fill("33")
        page.locator("#save").click()
        expect(toast).to_contain_text("回读结果不一致")
        expect(page.locator("#saveState")).to_contain_text("无法确认保存")
        expect(page.locator("#dirty")).to_be_visible()
        expect(minutes).to_have_value("33")
        assert studio_config.load().max_seconds == 29 * 60
        browser.close()


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="显式启用浏览器")
def test_admin_web(management, tmp_path):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()

        def sign_in():
            page.goto(management)
            page.locator("[name=username]").fill("admin")
            page.locator("[name=password]").fill("test-owner-only")
            page.locator("#login button").click()

        sign_in()
        expect(page.locator("#signal")).to_have_text("已连接")
        expect(page.locator("#home")).to_be_visible()
        expect(page.locator("#config")).to_be_hidden()
        page.locator("#editSettings").click()
        page.locator("[data-pane=quality]").click()
        expect(page.locator("[name=independent_qa]")).to_be_checked()
        page.locator("[name=independent_qa]").uncheck()
        page.locator("[data-pane=limits]").click()
        expect(page.locator("[name=max_minutes]")).to_have_value("180")
        expect(page.locator("#hint_max_minutes")).to_have_text("3 小时")
        expect(page.locator("#hint_test_seconds")).to_have_text("1 分 30 秒")
        page.locator("[name=max_minutes]").fill("0")
        page.locator("[data-pane=routes]").click()
        page.locator("#save").click()
        expect(page.locator("#limits")).to_be_visible()
        expect(page.locator("#saveState")).to_contain_text("不能同时为 0")
        page.locator("[name=max_minutes]").fill("72.5")
        expect(page.locator("#hint_max_minutes")).to_have_text("1 小时 12 分 30 秒")
        page.locator("[data-pane=routes]").click()
        page.get_by_label("主模型推理强度").select_option("high")
        page.locator("#append").click()
        page.locator("[data-pane=guides]").click()
        page.locator("#save").click()
        expect(page.locator("#routes")).to_be_visible()
        page.get_by_label("备用 1", exact=True).select_option("openrouter/openai/gpt-5.4")
        page.get_by_text("上移", exact=True).click()
        page.locator("#append").click()
        page.get_by_label("备用 2供应商").select_option("deepseek")
        expect(page.get_by_text("未配置 DEEPSEEK_API_KEY", exact=False)).to_be_visible()
        page.get_by_label("备用 2", exact=True).select_option("deepseek/deepseek-flash")
        page.get_by_label("备用 2推理强度").select_option("max")
        page.locator("#append").click()
        page.get_by_label("备用 3供应商").select_option("openai")
        page.get_by_label("备用 3", exact=True).select_option("openai/gpt-5.4")
        page.locator("[data-pane=guides]").click()
        page.locator("[value=card-game]").uncheck()
        page.locator("[data-view=home]").click()
        expect(page.locator("#dirty")).to_be_visible()
        page.locator("[data-view=config]").click()
        expect(page.locator("[value=card-game]")).not_to_be_checked()
        page.locator("#save").click()
        expect(page.locator("#feedback")).to_have_text("保存成功")
        expect(page.locator("#dirty")).to_be_hidden()
        page.reload()
        sign_in()
        page.locator("[data-view=config]").click()
        expect(page.locator(".choice")).to_have_count(4)
        expect(page.get_by_label("备用 2供应商")).to_have_value("deepseek")
        expect(page.get_by_label("备用 2", exact=True)).to_have_value("deepseek/deepseek-flash")
        expect(page.get_by_label("备用 2推理强度")).to_have_value("max")
        expect(page.get_by_label("备用 3供应商")).to_have_value("openai")
        expect(page.get_by_label("主模型", exact=True)).to_have_value("openrouter/openai/gpt-5.4")
        expect(page.get_by_label("备用 1推理强度")).to_have_value("high")
        expect(page.locator("[name=max_minutes]")).to_have_value("72.5")
        assert studio_config.load().max_seconds == 4350
        expect(page.locator("[name=independent_qa]")).not_to_be_checked()
        expect(page.locator("[value=card-game]")).not_to_be_checked()
        page.locator("[data-view=home]").click()
        with studio_runs.scope(tmp_path, "job", "测试牌局"):
            expect(page.locator("#active")).to_have_text("1", timeout=7000)
            page.locator("#allRuns").click()
            page.locator("#filter").select_option("active")
            page.locator("#runs summary").click()
            expect(page.locator("#runs .detail")).to_contain_text("推理")
            page.locator("#query").fill("未匹配")
            expect(page.locator("#matches")).to_have_text("共 0 条")
            page.locator("#query").fill("")
            expect(page.locator("#runs")).to_contain_text("测试牌局")
        for width in (360, 1280, 1920):
            page.set_viewport_size({"width": width, "height": 760})
            for view in ("home", "monitor", "team", "config"):
                page.locator(f"[data-view={view}]").click()
                expect(page.locator(".page:visible")).to_have_count(1)
                assert page.evaluate(
                    "document.documentElement.scrollWidth<=innerWidth && "
                    "document.documentElement.scrollHeight<=innerHeight"
                )
            for pane in ("guides", "quality", "limits", "routes"):
                page.locator(f"[data-pane={pane}]").click()
                expect(page.locator("#save")).to_be_in_viewport(ratio=1)
                assert page.locator("#editor").evaluate("e=>e.scrollWidth<=e.clientWidth")
        page.locator("[data-view=team]").click()
        page.locator("#createUser [name=username]").fill("teststaff")
        page.locator("#createUser [name=password]").fill("x")
        page.locator("#createUser button").hover()
        assert page.locator("#createUser button").evaluate(
            "button=>getComputedStyle(button).color==='rgb(255, 255, 255)'"
        )
        page.locator("#createUser button").click()
        expect(page.locator("#users b")).to_have_text("teststaff")
        expect(page.locator("#feedback")).to_have_text("管理员创建成功")
        assert page.locator("#users form button").evaluate("button=>button.scrollWidth<=button.clientWidth")
        page.locator("#users input").fill("a" * 512)
        expect(page.locator("#users input")).to_have_value("a" * 512)
        with page.expect_response(management + "/api/accounts") as reset:
            page.locator("#users form button").click()
        assert reset.value.ok
        page.locator("#logout").click()
        expect(page.locator("#login")).to_be_visible()
        page.locator("#login [name=username]").fill("teststaff")
        page.locator("#login [name=password]").fill("a" * 512)
        expect(page.locator("#login [name=password]")).to_have_value("a" * 512)
        page.locator("#login button").click()
        expect(page.locator("#signal")).to_have_text("已连接")
        expect(page.locator("#team")).to_be_hidden()
        expect(page.locator("[data-view=team]")).to_be_hidden()
        page.click("[data-view=config]")
        expect(page.locator("[data-pane=storage]")).to_be_hidden()
        browser.close()
