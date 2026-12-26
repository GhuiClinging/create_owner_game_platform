"""只用隔离管理库和离线回执，禁止访问真实供应商。"""

import json
import os
import subprocess
from io import BytesIO

import pytest
from PIL import Image

from pi_factory import costs, game, game_preview, models, studio_config, studio_image, studio_runs
from tests import test_studio_admin
from tests.test_studio import call, rejected

management = test_studio_admin.management
routes = list(models.IMAGE_MODELS)[-2:]
videos = list(models.VIDEO_MODELS)[:2]


def test_image_config_and_inheritance(management, tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "offline")
    auth = test_studio_admin.login(management)
    data = call(management, "admin", **auth)
    assert data["settings"]["image_models"] == []
    assert data["settings"]["video_models"] == []
    assert data["videoModels"] == models.VIDEO_MODELS
    assert data["imageModels"] == models.IMAGE_MODELS
    assert "modelRoles" not in data and "role_models" not in data["settings"]
    assert "offline" not in json.dumps(data)
    role = [{"model": "deepseek/deepseek-flash", "thinking": "high"}]
    for changes in [
        dict(image_models=["openrouter/unknown"]),
        dict(image_models=[routes[0]] * 2),
        dict(image_max_resolution="8K"),
        dict(video_models=[videos[0]] * 2),
        dict(video_models=routes),
        dict(video_max_seconds=121),
        dict(image_ratio="1:100"),
        dict(role_models={"视觉审查": role}),
        dict(role_models={"开发": []}),
        dict(role_models={"开发": role * 2}),
    ]:
        payload = dict(version=data["version"], settings={**data["settings"], **changes})
        rejected(422, management, "admin", payload, **auth)
    data["settings"].update(
        image_models=routes, video_models=videos, video_max_seconds=12
    )
    saved = call(management, "admin", dict(version=data["version"], settings=data["settings"]), **auth)
    previous = {
        k: v for k, v in saved["settings"].items() if not k.startswith(("role_", "image_", "video_"))
    }
    call(management, "admin", dict(version=saved["version"], settings=previous), **auth)
    cfg = studio_config.load()
    assert cfg.model_dump() == data["settings"]

    def record(prompt, attempt, worker, settings, choice, images):
        return choice.model

    monkeypatch.setattr(game, "_request", record)
    with studio_config.database() as db:
        db.execute("UPDATE preferences SET data=? WHERE id=1", (json.dumps({**data["settings"],"role_models":{"开发":role}}),))
    assert game.ask_pi("offline", {}, worker=object()) == cfg.model
    with studio_runs.scope(tmp_path, "look", "截图", "视觉审查"):
        assert game.ask_pi("offline", {}, images=[{}]) == cfg.model


def test_live_parameters_are_filtered_by_limits(monkeypatch):
    from types import SimpleNamespace

    cfg = SimpleNamespace(
        image_models=routes, video_models=videos, image_max_resolution="2K", video_max_seconds=8
    )
    directory = {
        routes[0]: {
            "supported_parameters": {
                "aspect_ratio": {"values": ["auto", "9:19.5", "8:1"]},
                "resolution": {"values": ["1K", "1.5K", "4K"]},
            }
        },
        videos[0]: dict(
            supported_durations=[-1, 4, 6, 9],
            generate_audio=True,
            supported_resolutions=["720p"],
            supported_aspect_ratios=["3:4"],
        ),
    }
    monkeypatch.setattr(models, "media_catalog", lambda *_: directory)
    (image,) = models.media_options(cfg, "images")
    assert image["ratios"] == ["9:19.5", "8:1"]
    assert not image["exact"] and image["levels"] == ["1K", "1.5K"]
    (video,) = models.media_options(cfg, "videos")
    assert video["durations"] == [4, 6] and video["ratios"] == ["3:4"]
    cfg.video_max_seconds = 2
    with pytest.raises(ValueError):
        models.media_options(cfg, "videos")
    cfg.video_models = []
    assert models.media_options(cfg, "videos") == []


def test_catalog_not_loaded_when_development_starts(management, monkeypatch):
    from types import SimpleNamespace

    cfg = studio_config.load()
    cfg.video_models = videos
    cfg.local_sfx = False

    def unavailable(*args):
        raise AssertionError("不应提前加载媒体目录")

    def inspect(argv, cwd, env, prompt, *args):
        assert "media_specs" in prompt
        assert (
            argv[argv.index("--tools") + 1] == "project_shell,project_write,project_skill,project_playtest,media_specs,project_video"
        )
        assert "CHUANGYOU_VIDEOS" not in env and "CHUANGYOU_MEDIA_CONFIG" in env
        raise InterruptedError

    monkeypatch.setenv("OPENROUTER_API_KEY","offline")
    monkeypatch.setattr(models, "media_catalog", unavailable)
    monkeypatch.setattr(game, "rpc_turn", inspect)
    with pytest.raises(InterruptedError):
        game._invoke(
            "test", {}, SimpleNamespace(id="a" * 64, checkpoint=None), cfg, cfg, None, "pi", {}, "开发"
        )


def test_video_rejects_external_locations_and_duplicate_requests():
    script = """
import {registerVideo} from './pi_factory/project_video.mjs'
import assert from 'node:assert/strict'
let tool
const spec={ratios:['9:16','1:1'],levels:['720p'],durations:[6],audio:true}
process.env.CHUANGYOU_VIDEOS=JSON.stringify([{model:'openrouter/primary',...spec},
  {model:'openrouter/backup',...spec,ratios:['1:1']}])
registerVideo({registerTool(value){tool=value}},'')
const args={ratio:'9:16',resolution:'720p',duration:6,prompt:'水面'}
const seen=[]
globalThis.fetch=async(url,opts)=>{
  seen.push(url)
  if(seen.length<3)return new Response(null,{status:429})
  return Response.json({status:'pending',polling_url:'https://outside.invalid/api/v1/videos/1'})
}
await assert.rejects(()=>tool.execute('',{...args,duration:99}))
await tool.execute('',args)
assert.equal(seen.length,1)
const second={...args,ratio:'1:1'}
await tool.execute('',second)
await tool.execute('',second)
assert.deepEqual(seen,Array(3).fill('https://openrouter.ai/api/v1/videos'))
"""
    subprocess.run(["node", "--input-type=module", "-e", script], check=True, cwd=studio_config.ROOT)


def test_dynamic_dimensions():
    script = """
import {dimensions} from './pi_factory/project_image.mjs'
import assert from 'node:assert/strict'
const config={levels:['1K','1.5K','2K'],ratios:['1:1','9:16','21:9'],exact:true}
assert.throws(()=>dimensions({},config))
assert.throws(()=>dimensions({size:'1080x1920'},{...config,exact:false}))
assert.equal(dimensions({ratio:'21:9',resolution:'1.5K'},config).resolution,'1.5K')
assert.deepEqual(dimensions({size:'1080x1920'},config),{size:'1080x1920'})
assert.deepEqual(dimensions({ratio:'21:9',resolution:'2K'},config),{aspect_ratio:'21:9',resolution:'2K'})
for(const input of [{size:'4096x4096'},{ratio:'1:4'},{resolution:'4K'},{size:'128x128'},
                     {size:'2048x128'},{size:'1024x1024',ratio:'1:1'}]){
  assert.throws(()=>dimensions(input,config))
}
"""
    subprocess.run(["node", "--input-type=module", "-e", script], check=True, cwd=studio_config.ROOT)


def test_invalid_image_does_not_enter_workspace():
    buf = BytesIO()
    Image.new("RGB", (1024, 1024), "white").save(buf, "PNG")
    for data, cap, size in [
        (b"bad", 1150000, "1:1"),
        (buf.getvalue(), 1150000, "9:16"),
        (buf.getvalue(), 1150000, "1080x1920"),
        (buf.getvalue(), 4600000, "1:1"),
        (buf.getvalue(), 1024, "1:1"),
    ]:
        with pytest.raises((OSError, ValueError)):
            studio_image.store("1" * 64, data, cap, size)


def image_event():
    return {
        "type": "tool_execution_end",
        "toolName": "project_image",
        "result": {
            "details": {
                "attempts": [
                    dict(model=routes[0], success=False, requested="1K 9:16", size="1K 9:16", seconds=1),
                    dict(
                        model=routes[1],
                        success=True,
                        requested="1K 9:16",
                        size="768x1344",
                        seconds=3,
                        billing=dict(
                            schemaVersion=1,
                            currency="USD",
                            source="provider_reported",
                            cost=0.029,
                            usage={"totalTokens": 1009},
                        ),
                    ),
                ]
            }
        },
    }


def test_image_count_and_cost(tmp_path):
    studio_runs.initialize(tmp_path)
    event = image_event()
    for _ in range(2):
        with studio_runs.scope(tmp_path, "game", "离线"):
            studio_runs.current.get().observe(event)
    row = studio_runs.recent(tmp_path)[0]
    assert row["tokens"] == 0 and row["calls"] == 0
    first, second = row["imageUsage"]
    assert first["unknownCost"] == 2 and first["images"] == 0
    assert second["images"] == 2 and second["usd"] == "0.058"
    assert second["imageTokens"] == 2018
    acc = costs.CostAccumulator()
    acc.observe(event)
    assert acc.to_payload()["actual_usd"]["image"] == "0.029"
    assert acc.unpriced_total == 1


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="显式启用浏览器")
def test_image_admin(management, tmp_path, monkeypatch):
    from playwright.sync_api import expect, sync_playwright

    monkeypatch.setenv("OPENROUTER_API_KEY", "offline")
    with studio_runs.scope(tmp_path, "game", "测试"):
        studio_runs.current.get().observe(image_event())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(management)
        page.locator("[name=username]").fill("admin")
        page.locator("[name=password]").fill("test-owner-only")
        page.locator("#login button").click()
        expect(page.locator("#imageCount")).to_have_text("1")
        expect(page.locator("#totalCost")).to_have_text("$0.029 *")
        page.locator("#imageCount").click()
        expect(page.locator("#roleFilter")).to_have_value("图片生成")
        expect(page.locator("#imageRows")).to_contain_text("768x1344")
        expect(page.locator("#imageSummary")).to_contain_text("成功 1 张 / 2 次请求")
        page.locator("#modelFilter").select_option(routes[1])
        expect(page.locator("#agentCost")).to_have_text("$0.029")
        page.locator("[data-view=config]").click()
        expect(page.locator("#modelTarget")).to_have_count(0)
        page.get_by_label("主模型供应商", exact=True).select_option("deepseek")
        page.get_by_label("主模型", exact=True).select_option("deepseek/deepseek-flash")
        page.locator("[data-mode=pictures]").click()
        page.locator("#imagePrimary").select_option(routes[0])
        page.locator("#imageMax").select_option("4K")
        page.locator("#imageFallback").select_option(routes[1])
        page.locator("[data-mode=videos]").click()
        page.locator("#videoPrimary").select_option(videos[0])
        page.locator("#videoFallback").select_option(videos[1])
        page.locator("#videoMaxSeconds").fill("12")
        page.locator("#save").click()
        expect(page.locator("#feedback")).to_have_text("保存成功")
        page.locator("#reload").click()
        expect(page.locator("#feedback")).to_have_text("刷新成功")
        cfg = studio_config.load()
        assert cfg.image_models == routes and cfg.image_max_resolution == "4K"
        assert cfg.video_models == videos and cfg.video_max_seconds == 12
        expect(page.locator("#videoFallback")).to_have_value(videos[1])
        page.locator("[data-mode=pictures]").click()
        expect(page.locator("#imagePrimary")).to_have_value(routes[0])
        assert cfg.model == "deepseek/deepseek-flash"
        for width in (360, 820, 1280, 1600):
            page.set_viewport_size({"width": width, "height": 760})
            assert page.locator("#editor").evaluate("e=>e.scrollWidth<=e.clientWidth")
            page.locator("[data-view=home]").click()
            assert page.locator(".stats").evaluate("e=>e.scrollWidth<=e.clientWidth")
            page.locator("[data-view=config]").click()
        browser.close()
