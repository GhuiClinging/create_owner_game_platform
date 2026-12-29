"""隔离的存储切换、离线 OSS 客户端和创作者素材选择。"""

import base64
import json
import os
from io import BytesIO
from urllib.request import Request, urlopen

import pytest
from PIL import Image

from pi_factory import asset_library as lib, asset_storage as store, asset_capture, game_preview
from tests import test_studio_admin, test_studio
from tests.test_asset_library import noise
from tests.test_studio import call, rejected

management = test_studio_admin.management
service = test_studio.service
CONFIG = dict(region="cn-hangzhou", bucket="test-games", prefix="games/demo")
PAIR = dict(access_key="fixture-oss-id", secret_key="fixture-oss-secret")


def test_storage(management, monkeypatch):
    import alibabacloud_oss_v2 as oss

    auth = test_studio_admin.login(management)
    library = lib.Library(lib.location())
    key = library.add(noise(), "wav", "a", "t", "local/sfx")
    start = call(management, "storage", **auth)
    assert start["backend"] == "local" and start["revision"] == 0 and not start["configured"]
    data = dict(backend="oss", revision=0, **CONFIG)
    rejected(422, management, "storage", data, **auth)
    rejected(422, management, "storage", dict(data, access_key="only"), **auth)
    rejected(422, management, "storage", dict(data, endpoint="https://example.org", **PAIR), **auth)
    rejected(422, management, "storage", dict(data, local_dir="../test", **PAIR), **auth)
    result = call(management, "storage", dict(data, **PAIR), **auth)
    assert result["configured"] and result == call(management, "storage", **auth)
    assert (library.folder / "storage.key").stat().st_mode & 0o777 == 0o600
    for value in PAIR.values():
        assert (
            value not in json.dumps(result)
            and value.encode() not in (library.folder / "index.sqlite3").read_bytes()
        )
    rejected(409, management, "storage", dict(data, **PAIR), **auth)
    rejected(422, management, "storage", dict(data, revision=1, bucket="another"), **auth)
    assert call(management, "storage", dict(data, revision=1), **auth)["configured"]
    target = store.Target(backend="oss", **CONFIG)
    assert isinstance(store.client(library, target), oss.Client)
    blobs = {}

    class Fake:
        def put_object(self, request):
            blobs[(request.bucket, request.key)] = request.body

        def get_object(self, request):
            content = blobs[(request.bucket, request.key)]
            return oss.GetObjectResult(content_length=len(content), body=BytesIO(content))

        def get_bucket_info(self, request):
            assert request.bucket == target.bucket

    monkeypatch.setattr(store, "client", lambda *_: Fake())
    assert call(management, "storage/check", {}, **auth)["ok"]
    assert library.read(library.get(key)) == noise()
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="3"/></svg>'
    cloud = library.add(svg, "svg", "a", "t", "demo")
    path = (target.bucket, "games/demo/images/" + lib.digest(svg) + ".svg")
    assert library.get(cloud)["object_key"] == path[1]
    assert blobs == {path: svg}
    assert call(
        management, "storage", dict(data, backend="local", local_dir="local/assets", revision=2), **auth
    )["configured"]
    local = library.add(svg + b" ", "svg", "a", "t", "demo")
    assert (library.folder / "local/assets" / store.name_for(library.get(local))).read_bytes() == svg + b" "
    assert library.get(cloud)["backend"] == "oss" and library.read(library.get(cloud, "other")) == svg
    blobs[path] = b"x" * len(svg)
    with pytest.raises(ValueError, match="校验"):
        library.read(library.get(cloud))
    (library.folder / "storage.key").rename(library.folder / "backup")
    rejected(422, management, "storage", dict(data, revision=3, **PAIR), **auth)
    assert not (library.folder / "storage.key").exists()


def test_oss_directories_and_old_records(tmp_path, monkeypatch):
    library = lib.Library(tmp_path)
    saved = store.save(library, store.Settings(backend="oss", revision=0, **CONFIG, **PAIR))
    blobs = {}

    def remote(lib, target, name, size, data=None):
        key = target.key_for(name)
        if data is not None:
            blobs[key] = data
        return blobs[key]

    monkeypatch.setattr(store, "remote", remote)
    folders = dict(image="images", music="musics", effect="sounds", video="videos", resource="others")
    assert saved["directories"] == folders and set(folders) == set(lib.LABELS)
    for kind, folder in folders.items():
        data = kind.encode()
        sha = lib.digest(data)
        store.write(library, kind, sha, "bin", data)
        assert blobs[f"games/demo/{folder}/{sha}.bin"] == data

    legacy = dict(kind="effect", sha=lib.digest(b"old"), ext="wav", size=3)
    name = store.name_for(legacy)
    blobs["games/demo/" + name] = b"old"
    with library.db() as db:
        db.execute(
            "INSERT INTO storage_objects VALUES(?,?)",
            (name, store.Target(backend="oss", **CONFIG).model_dump_json()),
        )
    store.save(library, store.Settings(backend="local", revision=1))
    assert store.read(library, legacy) == b"old"
    assert (
        store.read(library, dict(kind="effect", sha=lib.digest(b"effect"), ext="bin", size=6)) == b"effect"
    )


def test_oss_sdk_offline(tmp_path, monkeypatch):
    """在网络边界截获请求，让 SDK 实际构造和解析对象读写。"""
    import requests

    library = lib.Library(tmp_path)
    store.save(library, store.Settings(backend="oss", revision=0, **CONFIG, **PAIR))
    content = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
    calls = []

    def transport(self, method, url, **options):
        calls.append((method, url, options["allow_redirects"]))
        if method == "PUT":
            body = options["data"]
            assert (body if isinstance(body, bytes) else b"".join(body)) == content
        data = content if method == "GET" else b""
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Length"] = str(len(data))
        response.raw = BytesIO(data)
        return response

    monkeypatch.setattr(requests.Session, "request", transport)
    key = library.add(content, "svg", "a", "b", "demo")
    assert library.read(library.get(key)) == content
    url = (
        "https://test-games.oss-cn-hangzhou.aliyuncs.com/games/demo/images/" + lib.digest(content) + ".svg"
    )
    assert calls == [(method, url, False) for method in ("PUT", "GET", "GET")]


def test_first_start_backfill(tmp_path, monkeypatch):
    from pi_factory import game_preview

    root = tmp_path / "games"
    task = root / ("1" * 32)
    target = task / "1" / "site"
    target.mkdir(parents=True)
    files = {"index.html": b"<html><svg><path/></svg></html>"}
    (target / "index.html").write_bytes(files["index.html"])
    (task / "task.json").write_text(
        json.dumps(dict(candidate=dict(number=1, sha256=game_preview.fingerprint(files))))
    )
    asset_capture.backfill(root)
    library = lib.Library(lib.location())
    assert library.search(kind="image")["total"] == 1
    row = library.search()["items"][0]
    batch = lib.Removal(confirmed=True, items=[dict(id=row["id"], revision=row["revision"])])
    assert library.remove(batch, "admin")["deleted"] == [row["id"]]
    assert asset_capture.history(root, library) == {"indexed": 0, "skipped": 0}
    assert (target / "index.html").read_bytes() == files["index.html"]
    asset_capture.Capture(library, "game", "new").collect(files)
    assert library.search()["total"] == 1
    monkeypatch.setattr(asset_capture, "history", lambda *_: pytest.fail("完整补录后不应重复扫描"))
    asset_capture.backfill(root)


def test_confirmed_removal_and_shared_file(management):
    auth = test_studio_admin.login(management)
    library = lib.Library(lib.location())
    key = library.add(b"{}", "json", "p", "t", "demo", "parameters")
    shared = library.add(b"{}", "json", "p", "t", "demo", "parameters", params={"a":1})
    other = library.add(b'{"x":1}', "json", "p", "t", "demo", "parameters")
    library.record(key, "p", "t", "导入")
    rows = call(management, "assets?kind=resource", **auth)["items"]
    assert len(rows) == 3 and len({r["fingerprint"] for r in rows}) == 2
    assert call(management, "assets?query=%23"+lib.digest(b"{}")[:10], **auth)["total"] == 2
    local = library.folder / store.name_for(library.get(key))
    def entry(k):
        return dict(id=k, revision=1)
    batch = dict(confirmed=True, items=[entry(key)])
    rejected(401, management, "assets/delete", batch)
    rejected(422, management, "assets/delete", dict(batch, confirmed=False), **auth)
    rejected(422, management, "assets/delete", dict(batch, items=[entry("../test")]), **auth)
    rejected(422, management, "assets/delete", dict(batch, items=[entry(key)]*2), **auth)
    blocked = call(management, "assets/delete", batch, **auth)
    assert not blocked["deleted"] and "共用" in blocked["failed"][0]["reason"] and local.exists()
    library.update(other, lib.Meta(title="new", revision=1), "admin")
    batch["items"].extend([entry(shared),entry(other)])
    result = call(management, "assets/delete", batch, **auth)
    assert set(result["deleted"]) == {key, shared} and result["failed"][0]["id"] == other
    assert not local.exists() and library.read(library.get(other)) == b'{"x":1}'
    rejected(404, management, "assets/"+key, **auth)
    with library.db() as db:
        assert not db.execute("SELECT * FROM uses WHERE asset=?", (key,)).fetchone()
        assert db.execute("SELECT count(*) FROM storage_objects").fetchone()[0] == 1


def test_remove_checks_original_storage_and_partial_failure(management, monkeypatch):
    import alibabacloud_oss_v2 as oss

    auth = test_studio_admin.login(management)
    library = lib.Library(lib.location())
    store.save(library, store.Settings(backend="local",local_dir="original",revision=0))
    local = library.add(b"local", "bin", "p", "t", "demo")
    path = library.folder/"original"/store.name_for(library.get(local))
    store.save(library, store.Settings(backend="oss", revision=1, **CONFIG, **PAIR))
    blobs = {}
    def remote(lib, target, name, size, data=None):
        if data is not None:
            blobs[target.key_for(name)] = data
        return blobs[target.key_for(name)]
    monkeypatch.setattr(store, "remote", remote)
    cloud = library.add(b"cloud", "bin", "p", "t", "demo")
    name = library.get(cloud)["object_key"]
    store.save(library, store.Settings(backend="local", revision=2))
    class Client:
        mode = "permission"
        def get_object_meta(self, request):
            assert request.key == name and request.bucket == CONFIG["bucket"]
            return oss.GetObjectMetaResult(content_length=5, version_id="current")
        def delete_object(self, request):
            assert request.key == name and request.bucket == CONFIG["bucket"] and request.version_id=="current"
            if self.mode == "permission":
                raise PermissionError("private-error")
            if self.mode == "ok":
                blobs.pop(request.key)
            return oss.DeleteObjectResult(version_id="current")
        def is_object_exist(self, bucket, key, version_id):
            assert version_id == "current"
            return key in blobs
    client = Client()
    monkeypatch.setattr(store, "client", lambda *_:client)
    def remove(*keys):
        batch = dict(confirmed=True, items=[dict(id=k,revision=1) for k in keys])
        return call(management, "assets/delete", batch, **auth)
    result = remove(local, cloud)
    assert result["deleted"] == [local] and result["failed"][0]["id"] == cloud
    assert not path.exists() and "private-error" not in str(result)
    client.mode = "unchanged"
    assert remove(cloud)["failed"] and library.read(library.get(cloud)) == b"cloud"
    client.mode = "ok"
    assert remove(cloud) == {"deleted":[cloud], "failed":[]} and not blobs
    assert library.search()["total"] == 0


def test_delete_sdk_requests(tmp_path, monkeypatch):
    import requests

    library = lib.Library(tmp_path)
    store.save(library, store.Settings(backend="oss", revision=0, **CONFIG, **PAIR))
    calls = []
    def transport(self, method, url, **options):
        calls.append((method,url))
        response = requests.Response()
        deleted = any(m=="DELETE" for m,_ in calls)
        response.status_code = 204 if method=="DELETE" else 404 if deleted else 200
        response.headers["Date"] = "Mon, 28 Dec 2026 01:00:00 GMT"
        response.headers["Content-Length"] = str(0 if deleted else 3)
        response.raw = BytesIO(b"abc" if method=="GET" else b"")
        return response
    monkeypatch.setattr(requests.Session, "request", transport)
    key = library.add(b"abc", "bin", "p", "t", "demo")
    result = library.remove(lib.Removal(confirmed=True,items=[dict(id=key,revision=1)]), "admin")
    assert result["deleted"] == [key], (calls, result)
    assert [m for m,_ in calls] == ["PUT","GET","HEAD","DELETE","HEAD"]
    assert calls[-2][1].endswith("/games/demo/others/"+lib.digest(b"abc")+".bin")


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要本机浏览器")
def test_select_asset_pages_and_delete(management, tmp_path):
    from playwright.sync_api import sync_playwright, expect

    library = lib.Library(lib.location())
    for i in range(21):
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="{i+4}" fill="#6557df"/></svg>'
        library.add(svg.encode(), "svg", "p", "t", "工程素材", "内嵌矢量图")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page(viewport={"width":1366,"height":820})
        page.set_default_timeout(6000)
        errors=[]
        page.on("pageerror",lambda exc:errors.append(str(exc)))
        page.goto(management)
        page.fill("[name=username]", "admin")
        page.fill("[name=password]", "test-owner-only")
        page.click("#login button")
        page.click("[data-view=library]")
        page.click("[data-kind=image]")
        expect(page.locator("#assetList img").first).to_be_visible()
        page.check("#selectAssets")
        expect(page.locator("#assetSelected")).to_have_text("已选 20 项")
        page.click("#clearAssets")
        page.locator("#assetList input").first.check()
        page.locator("#assetList input").nth(1).check()
        page.screenshot(path=tmp_path/"selection.png")
        page.click("#nextAssets")
        expect(page.locator("#assetList input")).to_have_count(1)
        page.check("#selectAssets")
        expect(page.locator("#assetSelected")).to_have_text("已选 3 项")
        page.click("#deleteAssets")
        expect(page.locator("#deleteTitle")).to_contain_text("3 项")
        page.click("#cancelDelete")
        assert library.search()["total"] == 21
        page.set_viewport_size({"width":390,"height":844})
        page.click("#deleteAssets")
        page.screenshot(path=tmp_path/"confirm.png")
        assert page.locator("#library").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        page.click("#confirmDelete")
        expect(page.locator("#assetCount")).to_contain_text("共 18 项")
        expect(page.locator("#batchAssets")).to_be_hidden()
        page.locator("#assetList button").first.click()
        page.click("#deleteAsset")
        page.click("#confirmDelete")
        expect(page.locator("#assetCount")).to_contain_text("共 17 项")
        assert len(list(library.folder.rglob("*.svg"))) == 17 and not errors
        stale = library.search()["items"][0]
        page.locator("#assetList input").first.check()
        page.locator("#assetList input").nth(1).check()
        page.click("#deleteAssets")
        library.update(stale["id"], lib.Meta(title="已修改", revision=1), "admin")
        page.click("#confirmDelete")
        expect(page.locator("#deleteTitle")).to_contain_text("已删除 1 项，另有 1 项未确认")
        expect(page.locator("#deleteList")).to_contain_text("素材已修改")
        page.click("#cancelDelete")
        expect(page.locator("#assetCount")).to_contain_text("共 16 项")
        page.locator("#assetList input").first.check()
        page.click("#deleteAssets")
        page.click("#confirmDelete")
        expect(page.locator("#assetCount")).to_contain_text("共 15 项")
        assert len(list(library.folder.rglob("*.svg"))) == 15 and not errors
        browser.close()


def test_shared_upload_and_history(service, tmp_path):
    image = BytesIO()
    Image.new("RGB", (24, 16), "navy").save(image, "PNG")
    picture = dict(name="tile", authorized=True, data=base64.b64encode(image.getvalue()).decode())
    call(service, "messages", dict(revision=0, text="离线测试", picture=picture))
    (item,) = call(service, "materials")["items"]
    assert item["ext"] == "webp" and not {"project", "history", "task", "model", "backend"} & item.keys()
    rejected(403, service, "materials", **{"X-Studio-Request": ""})
    with urlopen(
        Request(service + "/api/materials/" + item["id"], headers={"X-Studio-Request": "studio"})
    ) as result:
        assert Image.open(BytesIO(result.read())).size == (24, 16)
    library = lib.Library(tmp_path / "new")
    assert asset_capture.history(tmp_path, library) == {"indexed": 1, "skipped": 0}
    files = {
        "index.html": b'<svg><path/></svg><audio src="data:audio/wav;base64,'
        + base64.b64encode(noise())
        + b'"></audio>',
        "tests/ignore.wav": noise(),
        "x.svg": b"<svg><script/></svg>",
    }
    capture = asset_capture.Capture(library, "a", "t", {lib.digest(noise()): "library/unknown"})
    capture.collect(files)
    assert len(capture.keys) == 2 and len(capture.errors) == 1
    assert library.search()["total"] == 3


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要本机浏览器")
def test_settings_and_picker(management, service):
    from playwright.sync_api import sync_playwright, expect

    library = lib.Library(lib.location())
    key = library.add(noise(), "wav", "a", "t", "local/sfx", "泡泡")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.set_default_timeout(4500)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(management)
        page.fill("[name=username]", "admin")
        page.fill("[name=password]", "test-owner-only")
        page.click("#login button")
        page.click("[data-view=library]")
        expect(page.locator("#library #storageForm, #storageSettings")).to_have_count(0)
        page.click("[data-view=config]")
        page.click("[data-pane=limits]")
        page.fill("[name=max_minutes]", "75")
        page.click("[data-pane=storage]")
        expect(page.locator("#storageCurrent")).to_contain_text("本地磁盘")
        expect(page.locator("#save")).to_be_hidden()
        expect(page.locator("#storageForm [value=local]")).to_be_checked()
        page.check("#storageForm [value=oss]")
        for name, value in {**CONFIG, **PAIR}.items():
            page.fill(f"#storageForm [name={name}]", value)
        for directory in ("images", "musics", "sounds", "videos", "others", "packages", "previews", "checkpoints", "evidence"):
            expect(page.locator("#ossDirectories")).to_contain_text("games/demo/" + directory + "/")

        def fits(selector):
            for width in (390, 1280):
                page.set_viewport_size({"width": width, "height": 810})
                assert page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth+1")

        fits("#editor")
        fits("#storageActions")
        page.click("[data-pane=limits]")
        expect(page.locator("[name=max_minutes]")).to_have_value("75")
        page.click("[data-pane=storage]")
        expect(page.locator("#storageForm [name=bucket]")).to_have_value(CONFIG["bucket"])
        page.click("#storageSave")
        expect(page.locator("#feedback")).to_have_text("存储设置已保存")
        expect(page.locator("#dirty")).to_be_visible()
        expect(page.locator("#storageCurrent")).to_contain_text("阿里云 OSS")
        page.click("#storageReload")
        expect(page.locator("#feedback")).to_have_text("存储设置已刷新")
        expect(page.locator("#ossStatus")).to_contain_text("已配置")
        for name in PAIR:
            expect(page.locator(f"#storageForm [name={name}]")).to_have_value("")
        page.check("#storageForm [value=local]")
        page.click("#storageSave")
        expect(page.locator("#storageCurrent")).to_contain_text("本地磁盘")
        page.click("[data-pane=limits]")
        expect(page.locator("[name=max_minutes]")).to_have_value("75")
        assert store.status(library)["backend"] == "local" and store.status(library)["configured"]
        page.goto(service)
        page.click("#materials")
        expect(page.locator("#materialList")).to_contain_text("泡泡")
        page.click("#materialList button:first-of-type")
        expect(page.locator("#materialPreview audio")).to_be_visible()
        fits("#materialPicker")
        page.click("#materialList .primary")
        assert key in page.input_value("#text") and not errors
        image=BytesIO()
        Image.new("RGB",(96,64),"teal").save(image,"WEBP")
        library.add(image.getvalue(),"webp","a","t","local/image","拼图")
        page.click("#materials")
        page.select_option("#materialType","image")
        expect(page.locator("#materialList")).to_contain_text("拼图")
        page.click("#materialList button:first-of-type")
        page.get_by_text("添加到画布",exact=True).click()
        expect(page.locator("#attachBoard")).to_be_enabled()
        page.locator("#layers").click()
        page.locator("#layerScale").press("ArrowDown")
        fits("#materialPicker")
        page.click("#attachBoard")
        expect(page.locator("#picture")).to_contain_text("user-board-")
        assert not errors
        browser.close()
