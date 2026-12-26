"""通用任务回归。只使用本地静态文件和离线模型。"""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from pi_factory import game, game_preview, project_storage as objects

PROJECT = Path(__file__).resolve().parents[1]
HTML = """<!doctype html><html><head><style>
body {margin:0; height:100vh; background:#193048}
</style></head><body><button style="width:100%;height:100%;background:#16aca7"
onclick="this.style.background='#eaab51'; this.textContent='暖阳'">海风</button></body></html>"""


@pytest.fixture
def task(tmp_path):
    data = game.prepare(tmp_path / "games", "按住揉散云朵，无输赢和分数。画风自由",
                        ["按压有反馈", "允许重复操作"], [game.parse_action("click:80:120")])
    return tmp_path / "games" / data["id"]


@pytest.fixture
def site(tmp_path):
    source = tmp_path / "build"
    source.mkdir()
    (source / "index.html").write_text(HTML)
    return source


def test_free_brief_and_no_legacy_imports(tmp_path, task):
    data = json.loads((task / "task.json").read_bytes())
    assert "无输赢和分数" in data["prompt"]
    for old in ("Google", "Android", "slots", "teen-patti", "大厅", "五活动", "商店"):
        assert old not in data["prompt"]
    code = """
import sys
from pathlib import Path
from pi_factory import game
game.ROOT = Path(sys.argv[1])
game.main(['prepare', '星空涂鸦', '--expect', '划出星轨'])
assert not any('pi_factory.'+name in sys.modules for name in
    ('dispatcher', 'identity', 'preflight', 'gameplay', 'delivery', 'registry', 'engines', 'emulator'))
"""
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], cwd=PROJECT, check=True)


@pytest.mark.parametrize("value", ["click:1280:90", "drag:4:5:0:-1", "key:", "tap", "click:a:b"])
def test_bad_actions(value):
    with pytest.raises(ValueError):
        game.parse_action(value)


def test_prepare_invalid(tmp_path):
    with pytest.raises(ValueError):
        game.prepare(tmp_path, "  ", ["测试"], [])
    assert not list(tmp_path.iterdir())
    with pytest.raises(SystemExit):
        game.main(["resume", "../bad"])


def test_launcher_runs_outside_checkout(tmp_path):
    result = subprocess.run(
        [str(PROJECT / "bin/linkcat"), "check"], cwd=tmp_path, capture_output=True, text=True,
        env={"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}, check=True)
    assert json.loads(result.stdout)["python"] == str(PROJECT / ".venv/bin/python")


def test_resume_after_preview_error_without_model(task, monkeypatch):
    def fail(*args):
        raise ValueError("浏览器暂不可用")

    monkeypatch.setattr(game, "generate", lambda *args: {"index.html": HTML.encode()})
    monkeypatch.setattr(game_preview, "play", fail)
    result = game.execute(task, use_pi=True)
    assert result["status"] == "failed"
    assert result["attempts"][0]["step"] == "preview"
    monkeypatch.setattr(game, "generate", lambda *args: pytest.fail("不能重复调用模型"))
    with pytest.raises(ValueError, match="已有源码"):
        game.execute(task, use_pi=True, resume=True)
    monkeypatch.setattr(game_preview, "play", lambda *args: {})
    result = game.execute(task, resume=True)
    assert result["status"] == "preview_ready"
    assert result["pendingChecks"] == result["spec"]["checks"]
    assert [entry["source"] for entry in result["attempts"]] == [1, 1]
    assert Path(result["preview"]).read_text() == HTML
    with pytest.raises(ValueError):
        game.execute(task, resume=True)


def test_source_drift_and_repair(task, site, monkeypatch):
    monkeypatch.setattr(game_preview, "play", lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        game.execute(task, source=site)
    assert json.loads((task / "task.json").read_text())["status"] == "interrupted"
    (objects.local_location(objects.slot(task/"1","previews","site")) / "index.html").write_text("changed")
    result = game.execute(task, resume=True)
    assert "已变化" in result["attempts"][-1]["error"]
    monkeypatch.setattr(game_preview, "play", lambda *args: {})
    result = game.execute(task, source=site, resume=True)
    assert result["candidate"]["number"] == 3
    assert Path(result["preview"]).read_text() == HTML


def test_lock_and_source_safety(task, site):
    with (task / "execution.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(ValueError, match="执行"):
            game.execute(task, source=site)
    (site / "alias.js").symlink_to(task / "task.json")
    result = game.execute(task, source=site)
    assert result["status"] == "failed"
    assert "软链接" in result["attempts"][0]["error"]
    assert "candidate" not in result
    with pytest.raises(ValueError, match="缺少源码"):
        game.execute(task, resume=True)


def test_no_implicit_cost_or_legacy_env(task, monkeypatch):
    game.models.catalog()
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture-only")
    monkeypatch.setenv("ANDROID_HOME", "/missing")
    monkeypatch.setenv("JAVA_HOME", "/missing")
    monkeypatch.setattr(game.agent_runtime, "node_version", lambda: ("v24.0.0", ""))
    calls = []

    def invoke(argv, **kwargs):
        calls.append(argv)
        assert "--no-tools" in argv and "--no-approve" in argv
        assert "ANDROID_HOME" not in kwargs["env"] and "JAVA_HOME" not in kwargs["env"]
        assert "揉散云朵" in kwargs["input"]
        return subprocess.CompletedProcess(argv, 1, "", "fixture-only")

    monkeypatch.setattr(subprocess, "run", invoke)
    with pytest.raises(ValueError):
        game.execute(task)
    assert not calls
    failed = game.execute(task, use_pi=True)
    assert len(calls) == 1 and failed["status"] == "failed"
    assert "fixture-only" not in (task / "task.json").read_text()


def test_real_pi_offline_transport(tmp_path, monkeypatch):
    """运行实际 bin/pi，使用仓库测试供应商拦截请求，禁止向外发起推理。"""
    agent = tmp_path / "agent"
    agent.mkdir()
    models = {"providers": {"fixture": {
        "baseUrl": "https://pi-retry.invalid/v1", "api": "openai-completions", "apiKey": "test",
        "models": [{"id": "fixture", "name": "Fixture", "contextWindow": 131072, "maxTokens": 1024}],
    }}}
    (agent / "models.json").write_text(json.dumps(models))
    fixture = (PROJECT / "tests/fixtures/pi-retry-provider.mjs").read_text()
    provider = tmp_path / "fixture.mjs"
    provider.write_text(fixture.replace('content: "ok"', 'content: ' + json.dumps(HTML)))
    fixture_config = game.studio_config.load().model_copy(update={"model":"fixture/fixture","supervisor":False,"disabled_skills":[]})
    monkeypatch.setattr(game.studio_config, "load", lambda: fixture_config)
    monkeypatch.setattr(game.models, "request_env", lambda _: {})
    original = subprocess.run

    def invoke(argv, **kwargs):
        if argv[0] == str(PROJECT / "bin/pi"):
            argv += ["-e", str(provider)]
            kwargs["env"].update(HOME=str(tmp_path), PI_CODING_AGENT_DIR=str(agent),
                                 PI_TEST_CALLS=str(tmp_path / "calls"), PI_TEST_OUTCOMES='["ok"]')
        return original(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", invoke)
    attempt = {}
    assert game.generate("制作色彩玩具", attempt)["index.html"] == HTML.encode()
    assert attempt["model"] == "fixture/fixture"
    assert len((tmp_path / "calls").read_text().splitlines()) == 1


@pytest.mark.skipif(os.environ.get("LINKCAT_TEST_BROWSER") != "1", reason="显式启用真实 Chrome")
def test_browser_end_to_end(task, site):
    (site / "index.html").write_text("<script>throw Error('broken')</script>")
    result = game.execute(task, source=site)
    assert result["status"] == "failed" and "broken" in result["attempts"][-1]["error"]
    (site / "index.html").write_text(HTML)
    result = game.execute(task, source=site, resume=True)
    assert result["status"] == "preview_ready"
    images = objects.evidence(task / "2")
    assert images["start.png"] != images["step-1.png"]
    assert not list((task/"2").glob("*.png"))
    assert (task / "2/preview.json").is_file()
