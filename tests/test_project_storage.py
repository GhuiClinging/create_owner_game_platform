"""工程产物独立索引、切换、异常和旧任务迁移的离线回归。"""

import json
from io import BytesIO
from types import SimpleNamespace

import pytest

from pi_factory import (
    asset_library,
    asset_storage as store,
    project_storage as objects,
    delivery_web,
    engineering,
)
from tools import migrate_game_storage as migration

TASK = "a" * 32
SNAP = "b" * 32
SITE = {"index.html": b"<html>game</html>", "images/img.png": b"test"}
CONFIG = dict(bucket="demo-private", region="cn-beijing", prefix="games")


@pytest.fixture
def cloud(tmp_path, monkeypatch):
    monkeypatch.setattr(asset_library, "location", lambda: tmp_path / "objects")
    blobs = {}

    class Client:
        def put_object(self, request):
            assert request.forbid_overwrite
            assert request.key not in blobs
            blobs[request.key] = request.body

        def get_object(self, request):
            data = blobs[request.key]
            return SimpleNamespace(content_length=len(data), body=BytesIO(data))

        def get_bucket_info(self, request):
            assert request.bucket == CONFIG["bucket"]

    monkeypatch.setattr(store, "client", lambda *_: Client())
    return blobs


def enable():
    store.save(
        objects.library(),
        store.Settings(backend="oss", revision=0, **CONFIG, access_key="demo", secret_key="private"),
    )


def test_switch_and_digest(tmp_path, cloud):
    folder = tmp_path / TASK / "1"
    checkpoint = objects.slot(folder, "checkpoints", SNAP)
    objects.put(checkpoint, SITE)
    enable()
    assert objects.get(checkpoint) == SITE
    name = objects.slot(folder, "previews", "site")
    objects.put(name, SITE)
    assert objects.preview_location(folder).startswith("storage://")
    with objects.collecting(folder) as tmp:
        (tmp / "qa-1.png").write_bytes(b"png")
        (tmp / "audio-sample.wav").write_bytes(b"audio")
        (tmp / "audio-replay.mp4").write_bytes(b"video")
        (tmp / "notes.txt").write_bytes(b"ignored")
    assert not tmp.exists()
    assert objects.evidence(folder) == {
        "qa-1.png": b"png",
        "audio-sample.wav": b"audio",
        "audio-replay.mp4": b"video",
    }
    assert not folder.exists()
    store.save(objects.library(), store.Settings(backend="local", revision=1))
    assert objects.site(folder) == SITE
    with pytest.raises(ValueError, match="冲突"):
        objects.put(name, {"index.html": b"new"})
    key = "games/" + name + ".zip"
    cloud[key] = bytes(len(cloud[key]))
    with pytest.raises(ValueError, match="摘要"):
        objects.site(folder)
    with pytest.raises(ValueError):
        objects.put(name + "/../../test", SITE)
    with pytest.raises(ValueError):
        objects.put(checkpoint, {"../path": b"x"})


def test_no_index_on_corrupt_upload(cloud, monkeypatch):
    enable()
    name = f"previews/{TASK}/1/site"
    monkeypatch.setattr(store, "remote", lambda *args: b"damaged")
    with pytest.raises(ValueError, match="回读"):
        objects.put(name, SITE)
    assert objects.get(name) is None


def test_migrate_replay_and_prune(tmp_path, cloud):
    lib = objects.library()
    image = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="5"/></svg>'
    asset = lib.add(image, "svg", "demo", "task", "demo")
    original = lib.folder / store.name_for(lib.get(asset))
    enable()
    root = tmp_path / "games"
    task = root / TASK
    folder = task / "1"
    for name, files in (("site", SITE), (SNAP, {"src/main.ts": b"start()"})):
        for key, data in files.items():
            path = folder / name / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    package = objects.pack(SITE)
    (folder / "web.zip").write_bytes(package)
    duplicate = root / "download-test" / "web.zip"
    duplicate.parent.mkdir()
    duplicate.write_bytes(package)
    (folder / "start.png").write_bytes(b"sample")
    (folder / "preview.json").write_text("{}")
    (folder / "keep.txt").write_text("untouched")
    state = dict(
        id=TASK,
        kind="project",
        status="preview_ready",
        spec={},
        attempts=[dict(number=1)],
        candidate=dict(number=1, sha256=objects.digest(SITE)),
        source=dict(number=1, snapshot=SNAP, sha256=objects.digest({"src/main.ts": b"start()"})),
        downloads={"web": objects.digest(package)},
    )
    meta = task / "task.json"
    meta.write_text(json.dumps(state))

    def run(mode):
        migration.run([(root, True)], "demo-private", "games", mode)

    run("plan")
    assert not cloud
    run("apply")
    run("apply")
    assert len(cloud) == 5
    key = f"games/packages/{TASK}/1/web.zip"
    cloud[key] = bytes(len(package))
    with pytest.raises(ValueError, match="摘要"):
        run("prune")
    assert original.exists() and duplicate.exists() and (folder / "start.png").exists()
    cloud[key] = package
    run("prune")
    assert not original.exists() and not duplicate.exists() and not (folder / "web.zip").exists()
    assert meta.exists() and (folder / "preview.json").exists() and (folder / "keep.txt").exists()
    assert delivery_web.download(task, state, "web") == package and objects.site(folder) == SITE
    assert objects.evidence(folder) == {"start.png": b"sample"}
    assert engineering.source_files(task, state["source"]) == {"src/main.ts": b"start()"}
    assert lib.read(lib.get(asset)) == image
    run("plan")
