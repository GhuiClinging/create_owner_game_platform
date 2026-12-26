"""临时素材库、离线声音和实际 Chrome。"""

import json
import os
import random
import wave
from io import BytesIO
from urllib.request import Request, urlopen

import pytest

from pi_factory import (
    asset_library as lib,
    asset_tool,
    sound_edit,
    game_preview,
    sound_review,
    quality,
    studio_config,
    studio_image,
    worker,
)
from tests import test_studio_admin
from tests.test_studio import call, rejected

management = test_studio_admin.management


def noise():
    buf = BytesIO()
    with wave.open(buf, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(random.Random(4).randbytes(32000))
    return buf.getvalue()


def meta(row):
    return {
        "title": "按钮点击",
        "tags": "水滴",
        "revision": row["revision"],
    }


def test_library_permissions_and_edits(tmp_path, monkeypatch):
    library = lib.Library(tmp_path)
    data = noise()
    key = library.add(data, "wav", "a", "t", "local/sfx", "点击")
    assert key == library.add(data, "wav", "a", "t2", "local/sfx")
    other = library.add(data, "wav", "b", "t", "local/sfx")
    assert key == other and len(list(tmp_path.rglob("*.wav"))) == 1
    assert library.search("tap", project="a")["total"] == 1
    assert library.search("tap", project="b")["total"] == 1

    def run(op, ready=True, **args):
        return asset_tool.run(library, "b", "new", "c", 123, op, ready, dict(id=key, **args))

    assert run("asset_inspect")["title"] == "点击"
    library.update(key, lib.Meta(**meta(library.get(key))), "admin")
    assert run("asset_search", kind="effect", query="bubble")["items"][0]["id"] == key
    assert "project" not in run("asset_inspect")
    with pytest.raises(ValueError):
        run("asset_import", False)
    monkeypatch.setattr(studio_image, "put_asset", lambda c, d, e, limit: {"sha256": lib.digest(d)})
    assert run("asset_import")["asset"]["sha256"] == lib.digest(data)
    assert run("audio_validate")["duration"] == 1
    for op, values, duration in [
        ("trim", {"start": 0.1, "end": 0.6}, 0.5),
        ("loop", {"loop": 0.1}, 0.9),
        ("adjust", {"gain": -3, "pitch": 2, "speed": 1.1}, 0.91),
        ("fade", {"fade_in": 0.02, "fade_out": 0.1}, 1),
        ("mix", {"mix": other, "mix_gain": -12, "offset": 0.1}, 1),
    ]:
        result = run("audio_" + op, edit=values)
        assert abs(result["metadata"]["duration"] - duration) < 0.05
        assert result["scope"] == "public" and library.get(result["id"])["project"] == "b"
    assert library.read(library.get(key)) == data
    with pytest.raises(ValueError):
        run("audio_adjust", edit={"gain": 80})
    assert library.get(result["id"], "third")["scope"] == "public"
    with library.db() as db:
        db.execute("UPDATE assets SET scope='private'")
    assert lib.Library(tmp_path).get(key, "another")["scope"] == "public"


def test_history_with_and_without_receipts(tmp_path):
    library = lib.Library(tmp_path / "lib")
    root = tmp_path / "projects"
    task = root / ("a" * 32)
    data = noise()
    name = "assets/ai-" + lib.digest(data)[:20] + ".wav"
    files = {
        name: data,
        "assets/drawn.svg": b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="3"/></svg>',
        "assets/user-note.wav": data,
    }
    snapshot = "b" * 32
    worker.save_files(task / "1" / snapshot, files)
    state = dict(
        approval={"project": "1" * 32},
        generated={lib.digest(data): "local/sfx"},
        source={"number": 1, "snapshot": snapshot, "sha256": game_preview.fingerprint(files)},
    )
    (task / "task.json").write_text(json.dumps(state))
    for _ in range(2):
        assert lib.archive_history(root, library) == {"indexed": 2, "skipped": 0}
    assert library.search()["total"] == 2
    item = library.get(library.search(kind="effect")["items"][0]["id"])
    assert len(item["history"]) == 2 and item["scope"] == "public"


def test_admin_library(management):
    library = lib.Library(lib.location())
    key = library.add(noise(), "wav", "a", "t", "local/sfx", "泡泡")
    auth = test_studio_admin.login(management)
    call(management, "accounts", dict(username="helper", password="hi", action="create"), **auth)
    helper = test_studio_admin.login(management, "helper", "hi")
    path = "assets/" + key
    rejected(401, management, "assets")
    rejected(403, management, "storage", **helper)
    rejected(403, management, "storage", {}, **helper)
    assert call(management, path, **helper)["id"] == key
    assert call(management, "assets?kind=effect", **auth)["total"] == 1
    with urlopen(Request(management + "/api/" + path + "/content", headers=auth)) as res:
        assert res.read() == noise()
    body = meta(library.get(key))
    assert call(management, path + "/update", body, **auth)["scope"] == "public"
    rejected(409, management, path + "/update", body, **auth)
    result = call(management, path + "/edit", {"title": "短促", "edit": {"end": 0.3}}, **helper)
    assert result["parents"] == [key] and result["scope"] == "public"
    assert call(management, path, **auth)["history"][0]["action"] == "剪辑"


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要本机浏览器")
def test_admin_clip(management):
    from playwright.sync_api import sync_playwright, expect

    library = lib.Library(lib.location())
    library.add(noise(), "wav", "a", "t", "local/sfx", "泡泡")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(management)
        page.fill("[name=username]", "admin")
        page.fill("[name=password]", "test-owner-only")
        page.click("#login button")
        page.click("[data-view=library]")
        page.click("[data-kind=effect]")
        page.click("#assetList button")
        page.click("#assetEdit summary")
        page.fill("#clipForm [name=end]", "0.5")
        page.click("#playRange")
        page.click("#clipForm .primary")
        expect(page.locator("#assetMessage")).to_have_text("已另存，可试听新版本")
        expect(page.locator("#assetInfo [name=scope]")).to_have_count(0)
        page.click("#assetInfo .primary")
        expect(page.locator("#assetMessage")).to_have_text("保存成功")
        for width in (390, 840, 1440):
            page.set_viewport_size({"width": width, "height": 800})
            for selector in ["#assetDialog", "#library"]:
                assert page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        browser.close()


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要本机浏览器")
def test_play_audio(tmp_path):
    files = {
        "index.html": b'<meta name="viewport" content="width=device-width,initial-scale=1"><button>Go</button><script src="./main.js"></script>',
        "main.js": b"""let n=0
const btn=document.querySelector('button')
btn.onclick=()=>{btn.textContent=String(++n)
const ctx=new AudioContext(), osc=ctx.createOscillator(), gain=ctx.createGain()
gain.gain.value=0.05
osc.connect(gain).connect(ctx.destination)
osc.start();osc.stop(ctx.currentTime+.18)}""",
    }
    results = game_preview.verify_game(
        files,
        [{"click": "button", "changed": "button"}] * 2,
        tmp_path,
        {"width": 390, "height": 844, "input": "touch"},
        lambda: False,
    )
    assert results[0]["sound"]["events"]
    sample = tmp_path / "audio-sample.wav"
    assert not sound_edit.analyze(sample.read_bytes(), "wav")["silent"]
    assert sound_review.montage(tmp_path, results[0])
    assert (tmp_path / "audio-replay.mp4").stat().st_size > 500
    results[0]["sound"]["events"].append({"kind": "decodeError"})
    with pytest.raises(game_preview.PlayError):
        quality.review_sound(
            tmp_path, {"candidate": {"sha256": "x"}}, {"tests": results}, studio_config.load(), False
        )


def test_audio_listener(monkeypatch):
    class Offline:
        status = 200

        def __init__(self, host, **kw):
            assert host == "openrouter.ai"

        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/api/v1/responses"
            data = json.loads(body)["input"][0]["content"][-1]
            assert data["input_audio"]["format"] == "wav"

        def getresponse(self):
            return self

        def read(self, limit):
            return b'{"output":[{"type":"message","content":[{"type":"output_text","text":"ok"}]}]}'

        def close(self):
            pass

    monkeypatch.setattr(sound_review, "HTTPSConnection", Offline)
    monkeypatch.setattr(sound_review.models, "media_key", lambda: "offline")
    assert sound_review.listen("openai/gpt-audio-mini", noise()) == "ok"
