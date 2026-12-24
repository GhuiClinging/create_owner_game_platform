"""管理操作只能修改临时配置，模型调用均由离线替身完成。"""

import json
import os
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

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
        page.locator("[name=max_seconds]").fill("4321")
        page.get_by_label("主模型推理强度").select_option("high")
        page.locator("#append").click()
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
        page.locator("#config summary").click()
        page.locator("[value=card-game]").uncheck()
        page.locator("#save").click()
        expect(page.locator("#saveState")).to_have_text("设置已保存")
        page.reload()
        sign_in()
        expect(page.locator(".choice")).to_have_count(4)
        expect(page.get_by_label("备用 2供应商")).to_have_value("deepseek")
        expect(page.get_by_label("备用 2", exact=True)).to_have_value("deepseek/deepseek-flash")
        expect(page.get_by_label("备用 2推理强度")).to_have_value("max")
        expect(page.get_by_label("备用 3供应商")).to_have_value("openai")
        expect(page.get_by_label("主模型", exact=True)).to_have_value("openrouter/openai/gpt-5.4")
        expect(page.get_by_label("备用 1推理强度")).to_have_value("high")
        expect(page.locator("[name=max_seconds]")).to_have_value("4321")
        expect(page.locator("[value=card-game]")).not_to_be_checked()
        with studio_runs.scope(tmp_path, "job", "测试牌局"):
            expect(page.locator("#active")).to_have_text("1", timeout=7000)
        for width in (360, 1280):
            page.set_viewport_size({"width": width, "height": 800})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.locator("#team summary").click()
        page.locator("#createUser [name=username]").fill("teststaff")
        page.locator("#createUser [name=password]").fill("x")
        page.locator("#createUser button").click()
        expect(page.locator("#users b")).to_have_text("teststaff")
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
        browser.close()
