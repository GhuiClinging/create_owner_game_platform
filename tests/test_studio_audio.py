"""只在隔离的作品和配置中运行。音频接口无真实请求。"""

import json
import os
import subprocess
from io import BytesIO
from zipfile import ZipFile

import pytest

from pi_factory import (
    delivery_web,
    game_preview,
    models,
    studio_config,
    studio_image,
    studio_skills,
    worker,
)
from tests import test_studio_admin
from tests.test_studio import call, rejected

management = test_studio_admin.management
music = list(models.MUSIC_MODELS)


def test_audio_policy(management, monkeypatch, tmp_path):
    auth = test_studio_admin.login(management)
    data = call(management, "admin", **auth)
    cfg = data["settings"]
    assert data["musicModels"] == models.MUSIC_MODELS and "modelRoles" not in data
    assert set(data["listeners"]) >= {"xiaomi/mimo-v2.6-pro","xiaomi/mimo-v2.6-flash","qwen/qwen3.8-omni-flash"}
    assert not cfg["music_models"] and not cfg["sound_design"] and cfg["local_sfx"]
    assert cfg["project_mib"] > 16
    with pytest.raises(ValueError):
        models.media_key()
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    for update in [
        dict(audio_review_fallback="xiaomi/mimo-v2.6-pro"),
        dict(audio_review_model="unknown"),
        dict(audio_review_model="xiaomi/mimo-v2.6-pro", audio_review_fallback="xiaomi/mimo-v2.6-pro"),
        dict(music_models=music[:2]),
        dict(music_models=[music[0]] * 2),
        dict(music_models=list(models.VIDEO_MODELS)[:1]),
        dict(music_models=music[1:], music_max_seconds=30),
        dict(sfx_max_seconds=31),
        dict(project_mib=97),
    ]:
        rejected(422, management, "admin", dict(version=data["version"], settings=cfg | update), **auth)
    settings = cfg | dict(music_models=music[1:], music_max_seconds=90, sound_design=True, local_sfx=False)
    value = call(management, "admin", dict(settings=settings, version=data["version"]), **auth)
    legacy = {
        k: v
        for k, v in settings.items()
        if k not in ("music_models", "music_max_seconds", "sound_design", "local_sfx")
    }
    call(management, "admin", dict(settings=legacy, version=value["version"]), **auth)
    actual = studio_config.load()
    assert actual.model_dump() == settings
    guide = studio_skills.instructions(actual, "开发", tmp_path)
    docs = json.loads((tmp_path / "catalog.json").read_text())
    for name in ("game-sound-design", "author-game-foley", "build-game-audio-feedback", "audio-and-sound"):
        assert name in guide and docs[name] not in guide
    assert "游戏声音设计" in studio_skills.instructions(actual, "声音设计", tmp_path)
    actual.disabled_skills = ["game-sound-design"]
    assert "游戏声音设计" not in studio_skills.instructions(actual, "声音设计", tmp_path)


def test_audio_stream_and_effect():
    script = """
import assert from 'node:assert/strict'
import {readMusic, renderEffect, registerAudio} from './pi_factory/project_audio.mjs'
const payload = {duration:0.08,layers:[{wave:'triangle',gain:0.8},{wave:'noise',delay:0.02}]}
const wav=renderEffect(payload,1)
assert.deepEqual(wav,renderEffect(payload,1))
assert.throws(()=>renderEffect({...payload,duration:2},1))
assert.throws(()=>renderEffect({...payload,layers:[{wave:'invalid'}]},1))
assert.throws(()=>renderEffect({...payload,layers:[{wave:'sine',delay:-1}]},1))
const broken=new Response('data: {"choices":[{"delta":{"audio":{"data":"YQ=="}}}]}\\n\\n')
await assert.rejects(readMusic(broken,1024))
await assert.rejects(readMusic(new Response('data: {"error":{}}\\n\\n'),1024))
process.env.CHUANGYOU_MUSIC=JSON.stringify(['openrouter/google/lyria-4','openrouter/google/lyria-3-pro-preview'])
process.env.CHUANGYOU_MUSIC_SECONDS='120'
let calls=0, music
globalThis.fetch=async()=>{calls++;return new Response(null,{status:401})}
registerAudio({registerTool(t){music=t}},'')
const args={prompt:'测试描述',duration:60}
await assert.rejects(music.execute('',{...args,duration:121}))
await assert.rejects(music.execute('',{...args,prompt:'https://example.com'}))
await music.execute('',args)
await music.execute('',args)
assert.equal(calls,1)
for(const status of [429,503,403]){
  registerAudio({registerTool(t){music=t}},'')
  const requested=[]
  globalThis.fetch=async(_,options)=>{
    requested.push(JSON.parse(options.body).model)
    return Response.json({error:{message:'model not available in this region'}},{status:requested.length===1?status:401})
  }
  const failed=await music.execute('',args)
  assert.deepEqual(requested,['google/lyria-4','google/lyria-3-pro-preview'])
  assert.deepEqual(failed.details.attempts.map(a=>a.status),[status,401])
}
registerAudio({registerTool(t){music=t}},'')
globalThis.fetch=async()=>{calls++;return new Response('incomplete',{status:200})}
const interrupted=await music.execute('',args)
assert.equal(interrupted.details.attempts[0].phase,'stream')
assert.equal(calls,2)
process.stdout.write(wav)
"""
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e", script],
        cwd=studio_config.ROOT,
        env={"PATH": os.environ["PATH"]},
    )
    assert studio_image.check_audio(raw, "wav", 1) == 0.08
    with pytest.raises(ValueError):
        studio_image.check_audio(raw[:44] + bytes(len(raw) - 44), "wav", 1)
    with pytest.raises(ValueError):
        studio_image.check_audio(raw, "mp3", 1)


@pytest.mark.skipif(os.getenv("CHUANGYOU_TEST_ENGINE") != "1", reason="需要本机 Docker")
def test_project_capacity_across_worker_and_zip(tmp_path):
    files = {"assets/large.bin": bytes(17 * worker.MIB)}
    with pytest.raises(ValueError):
        worker.validate(files, 16 * worker.MIB)
    with worker.Worker(limit=24 * worker.MIB) as dev:
        dev.seed(files)
        snapshot = dev.files()
    worker.save_files(tmp_path / "sample", snapshot)
    stored = worker.read_files(tmp_path / "sample", game_preview.fingerprint(files))
    with ZipFile(BytesIO(delivery_web.archive(stored))) as z:
        assert z.read("assets/large.bin") == files["assets/large.bin"]


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="显式启用浏览器")
def test_sound_controls(management, monkeypatch):
    from playwright.sync_api import expect, sync_playwright

    monkeypatch.setenv("OPENROUTER_API_KEY", "offline")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(management)
        page.locator("[name=username]").fill("admin")
        page.locator("[name=password]").fill("test-owner-only")
        page.locator("#login button").click()
        page.locator("[data-view=config]").click()
        page.locator("#audioTab").click()
        page.select_option("#audioReview","xiaomi/mimo-v2.6-flash")
        page.select_option("#audioFallback","xiaomi/mimo-v2.6-pro")
        page.select_option("#audioFallback","qwen/qwen3.8-omni-flash")
        expect(page.locator('#audioFallback option[value="xiaomi/mimo-v2.6-flash"]')).to_have_js_property("disabled", True)
        page.locator("#musicPrimary").select_option(music[0])
        expect(page.locator("#musicFallback")).to_be_disabled()
        page.locator("#musicPrimary").select_option(music[2])
        page.locator("#musicFallback").select_option(music[1])
        page.locator("#musicMaxSeconds").fill("85")
        page.locator("#soundDesign").check()
        page.locator("#localSfx").select_option("off")
        expect(page.locator("#sfxMaxSeconds")).to_be_disabled()
        page.locator("#localSfx").select_option("on")
        page.locator("#sfxMaxSeconds").fill("7")
        page.locator("[data-pane=limits]").click()
        page.locator("#projectMiB").fill("64")
        page.locator("#save").click()
        expect(page.locator("#feedback")).to_have_text("保存成功")
        page.locator("#reload").click()
        expect(page.locator("#feedback")).to_have_text("刷新成功")
        cfg = studio_config.load()
        assert cfg.project_mib == 64 and cfg.sound_design and cfg.sfx_max_seconds == 7
        assert cfg.music_models == [music[2], music[1]] and cfg.music_max_seconds == 85
        assert cfg.audio_review_model=="xiaomi/mimo-v2.6-flash" and cfg.audio_review_fallback=="qwen/qwen3.8-omni-flash"
        page.locator("[data-pane=routes]").click()
        page.locator("#audioTab").click()
        expect(page.locator("#musicFallback")).to_have_value(music[1])
        expect(page.locator("#audioReview")).to_have_value(cfg.audio_review_model)
        expect(page.locator("#audioFallback")).to_have_value(cfg.audio_review_fallback)
        for width in (360, 820, 1440):
            page.set_viewport_size(dict(width=width, height=820))
            assert page.locator("#editor").evaluate("e=>e.scrollWidth<=e.clientWidth")
        browser.close()


def test_regional_denial_and_auth(monkeypatch):
    from pi_factory import sound_review
    cfg = studio_config.load().model_copy(update=dict(audio_review_model="openai/gpt-audio-mini",
                                                       audio_review_fallback="xiaomi/mimo-v2.6-flash"))
    calls = []
    monkeypatch.setattr(sound_review,"_regional_denials",{})
    def listen(model, sample):
        calls.append(model)
        if model==cfg.audio_review_model:
            raise sound_review.provider_error(403,{"error":{"message":"Model is not available in your region. private"}})
        return "ok"
    monkeypatch.setattr(sound_review,"listen",listen)
    for cached in (False,True):
        receipt = {}
        sound_review.listen_routes(cfg,b"fixture",receipt)
        assert receipt["listener"]==cfg.audio_review_fallback and receipt["listening"]=="ok"
        assert "listenerError" not in receipt
        assert receipt["listenerFailures"][0]["cached"] is cached and "private" not in str(receipt)
    assert calls==[cfg.audio_review_model,cfg.audio_review_fallback,cfg.audio_review_fallback]
    sound_review._regional_denials.clear()
    def denied(model,sample):
        assert model==cfg.audio_review_model
        raise sound_review.provider_error(403,{"error":{"message":"private"}})
    monkeypatch.setattr(sound_review,"listen",denied)
    receipt = {}
    sound_review.listen_routes(cfg,b"fixture",receipt)
    assert not sound_review.unavailable() and "听感待人工" in receipt["warning"]


def test_audio_routes_only_switch_on_eligible_errors(monkeypatch):
    from pi_factory import sound_review
    cfg = studio_config.load().model_copy(update=dict(audio_review_model="xiaomi/mimo-v2.6-flash",
                                                       audio_review_fallback="xiaomi/mimo-v2.6-pro"))
    monkeypatch.setattr(sound_review, "_regional_denials", {})
    for status in (400, 401, 402, 403, 404, 429, 503):
        calls = []
        def listen(model, sample):
            calls.append(model)
            if model == cfg.audio_review_model:
                raise sound_review.provider_error(status,{})
            return "ok"
        monkeypatch.setattr(sound_review,"listen",listen)
        receipt = {}
        sound_review.listen_routes(cfg,b"fixture",receipt)
        allowed = status in (404,429,503)
        assert calls == [cfg.audio_review_model] + ([cfg.audio_review_fallback] if allowed else [])
        assert ("listening" in receipt) == allowed
        assert ("warning" in receipt) != allowed
