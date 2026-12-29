"""离线验证降级策略，不需要供应商凭据。"""

import json
import subprocess

import pytest

from pi_factory import game, studio_config, studio_runs
from pi_factory.models import catalog


@pytest.mark.parametrize(
    ("route", "host"),
    [
        ("deepseek/deepseek-flash", "api.deepseek.com"),
        ("openrouter/deepseek/deepseek-v4.1-flash", "openrouter.ai"),
        ("openai/gpt-5.4", "api.openai.com"),
        ("openrouter/openai/gpt-5.4", "openrouter.ai"),
    ],
)
def test_pi_offline_route(tmp_path, monkeypatch, route, host):
    """真实 pi 编码请求，在内存拦截 fetch，模拟认证失败，不记录任何请求头。"""
    cfg = studio_config.load()
    cfg.model = route
    cfg.thinking = "high"
    studio_config.update(
        studio_config.Change(version=studio_config.version(studio_config.load()), settings=cfg)
    )
    provider, model = route.split("/", 1)
    variable = provider.upper() + "_API_KEY"
    monkeypatch.setenv(variable, "offline-routing-only")
    extension = tmp_path / "offline.mjs"
    extension.write_text("""
import { writeFileSync } from 'node:fs'
export default function(){
  globalThis.fetch = async (url, init) => {
    const request = new Request(url, init)
    const body = await request.json()
    writeFileSync(process.env.PI_TEST_ROUTE, JSON.stringify({
      host: new URL(request.url).hostname, model:body.model,
      authenticated: request.headers.get('authorization') === 'Bearer offline-routing-only'
    }))
    return Response.json({error:{message:'offline unauthorized'}},{status:401})
  }
}
""")
    sent = tmp_path / "request.json"
    run = subprocess.run

    def intercept(argv, **kwargs):
        if "--provider" in argv:
            argv = [*argv, "-e", str(extension)]
            kwargs["env"].update(HOME=str(tmp_path), PI_TEST_ROUTE=str(sent))
            kwargs["timeout"] = 15
        return run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", intercept)
    with pytest.raises(ValueError, match="身份验证失败"):
        game.ask_pi("offline", {})
    assert json.loads(sent.read_text()) == {"host": host, "model": model, "authenticated": True}


def test_catalog_and_disabled_routes(monkeypatch):
    supported = catalog()
    assert {"openrouter/openai/gpt-5.4", "openai/gpt-5.4"} <= supported.keys()
    assert supported["deepseek/deepseek-flash"] == ["high", "max"]
    assert supported["openrouter/deepseek/deepseek-v4.1-flash"] == ["high", "max"]
    assert all(
        route.startswith(
            ("deepseek/deepseek-", "openai/gpt-", "openrouter/deepseek/deepseek-", "openrouter/openai/gpt-")
        )
        for route in supported
    )
    cfg = studio_config.load()
    old = cfg.model_copy(update={"model": "openrouter/anthropic/claude-sonnet-4.5"})
    with pytest.raises(ValueError, match="未适配"):
        studio_config.update(studio_config.Change(version=studio_config.version(cfg), settings=old))
    monkeypatch.setattr(studio_config, "load", lambda: old)
    monkeypatch.setattr(game.agent_runtime, "node_version", lambda: ("v24.0.0", ""))
    with pytest.raises(ValueError, match="未适配"):
        game.ask_pi("offline", {})


def test_missing_key_does_not_borrow_or_switch(monkeypatch, chain):
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    calls = fake(monkeypatch, ["503 overloaded"])
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
        game.ask_pi("offline", {})
    assert len(calls) == 1


def test_deployment_precedence_and_no_secret_in_admin(monkeypatch):
    from pydantic import SecretStr

    from pi_factory import deployment, models

    monkeypatch.setattr(deployment.deployment(), "DEEPSEEK_API_KEY", SecretStr("local-test-key"))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "process-test-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-test-key")
    choice = studio_config.ModelChoice(model="deepseek/deepseek-flash", thinking="max")
    assert models.request_env(choice) == {"DEEPSEEK_API_KEY": "local-test-key"}
    status = models.providers()
    assert status["deepseek"]["configured"] and not status["openai"]["configured"]
    assert "test-key" not in json.dumps(status)


@pytest.fixture
def chain(monkeypatch):
    cfg = studio_config.load()
    choices = ["deepseek/deepseek-flash", "openai/gpt-5.4"]
    cfg.fallbacks = [studio_config.ModelChoice(model=m, thinking="high") for m in choices]
    studio_config.update(
        studio_config.Change(version=studio_config.version(studio_config.load()), settings=cfg)
    )
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-offline")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek")
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai")
    monkeypatch.setattr(game.agent_runtime, "node_version", lambda: ("v24.0.0", ""))
    return [cfg.model, *choices]


def fake(monkeypatch, outcomes):
    calls = []

    def request(argv, **kw):
        provider = argv[argv.index("--provider") + 1]
        calls.append((provider + "/" + argv[argv.index("--model") + 1], argv[argv.index("--thinking") + 1]))
        assert [k for k in kw["env"] if k.endswith("_API_KEY")] == [provider.upper() + "_API_KEY"]
        assert "ADMIN_PASSWORD" not in kw["env"]
        error = outcomes.pop(0)
        message = {
            "role": "assistant",
            "stopReason": "error" if error else "stop",
            "errorMessage": error,
            "content": [{"type": "text", "text": "done"}],
        }
        return subprocess.CompletedProcess(
            argv, 0, json.dumps({"type": "message_end", "message": message}) + '\n{"type":"agent_end"}'
        )

    monkeypatch.setattr(subprocess, "run", request)
    return calls


def test_structured_output_starts_fresh_then_moves_forward(monkeypatch, chain):
    calls = fake(monkeypatch, [""]*6)
    seen = []
    receipt = {}
    def ask(feedback):
        seen.append(feedback)
        answer = game.ask_pi("offline",receipt)
        if len(seen)<6:
            raise game.InvalidReply("缺少边界" if len(seen)==1 else "第 2 组不变量错误")
        return answer
    assert game.corrected("测试",receipt,ask,previous="旧稿反馈")=="done"
    assert [m for m,_ in calls]==[chain[0]]*3+[chain[1]]*2+[chain[2]]
    assert "缺少边界" in seen[2] and "不变量" in seen[2]
    assert len(receipt["corrections"])==5 and "_modelStart" not in receipt
    from pi_factory import engineering
    cfg = studio_config.load()
    assert engineering.next_repair_route(dict(model=chain[0]),cfg)==chain[1]
    assert engineering.next_repair_route(dict(model=chain[-1]),cfg) is None


def test_order_and_stop_on_success(monkeypatch, chain):
    calls = fake(monkeypatch, ["HTTP 429", "503 overloaded", ""])
    record = {}
    assert game.ask_pi("offline", record) == "done"
    assert [m[0] for m in calls] == chain
    assert [m[1] for m in calls] == ["max", "high", "high"]
    assert [s["next"] for s in record["switches"]] == chain[1:]


@pytest.mark.parametrize(
    ("error","diagnostic"),
    [("401 unauthorized","身份验证失败"), ("402 payment required","额度不足"), ("content filter","内容限制"),
     ("bad tool","没有正常完成"), ("quota exceeded 429","配额"), ("403 forbidden","模型权限")],
)
def test_permanent_failures_do_not_switch(monkeypatch, chain, error, diagnostic):
    calls = fake(monkeypatch, [error+" private-data"])
    receipt = {}
    with pytest.raises(ValueError,match=diagnostic) as exc:
        game.corrected("独立测试",receipt,lambda _:game.ask_pi("offline", receipt))
    assert "private-data" not in str(exc.value)
    assert len(calls) == 1


def test_invalid_chain_and_persistence(chain):
    settings = studio_config.load()
    assert settings.fallbacks[0].model == chain[1]
    invalid = settings.model_dump()
    invalid["fallbacks"][0]["model"] = chain[0]
    with pytest.raises(ValueError):
        studio_config.Settings.model_validate(invalid)
    settings.fallbacks[0].model = "openrouter/unknown/not-adapted"
    with pytest.raises(ValueError, match="未适配"):
        studio_config.update(
            studio_config.Change(version=studio_config.version(studio_config.load()), settings=settings)
        )


def test_cancellation_and_shared_limit(monkeypatch, chain, tmp_path):
    studio_runs.initialize(tmp_path)

    def interrupted(*args, **kw):
        raise studio_runs.BudgetError("预算")

    monkeypatch.setattr(game, "_request", interrupted)
    record = {}
    with pytest.raises(studio_runs.BudgetError):
        game.ask_pi("offline", record)
    marker = game.cancel_requested.set(lambda: True)
    try:
        with pytest.raises(ValueError, match="取消"):
            game.ask_pi("offline", record)
    finally:
        game.cancel_requested.reset(marker)
    assert "switches" not in record
