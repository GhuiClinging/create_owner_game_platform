"""创游工程私有产物。按任务和尝试号定位，复用全局存储设置，不加入共享素材检索。"""

from contextlib import contextmanager
from io import BytesIO
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

from pi_factory import asset_library, asset_storage as storage, game_preview

# 任务编号和快照编号均由宿主生成，只接受各类产物的固定布局。
ID = r"[0-9a-f]{32}"
KEY = re.compile(
    rf"(?:packages/{ID}/[1-9]\d*/(?:source|web)\.zip|previews/{ID}/[1-9]\d*/site|"
    rf"evidence/{ID}/(?:[1-9]\d*/review|archive)|checkpoints/{ID}/(?:[1-9]\d*/{ID}|provided|confirmed))"
)
LIMIT = 512 * 1024 * 1024
EVIDENCE = re.compile(r"(?:[\w-]+\.png|audio-replay\.mp4|audio-sample\.wav)")


def library():
    return asset_library.Library(asset_library.location())


def slot(folder, group, leaf):
    if folder.is_symlink() or folder.parent.is_symlink():
        raise ValueError("任务目录不能为软链接")
    return f"{group}/{folder.parent.name}/{folder.name}/{leaf}"


def record(lib, name):
    if not KEY.fullmatch(name):
        raise ValueError("无效的工程对象编号")
    with lib.db() as db:
        return db.execute("SELECT * FROM project_objects WHERE name=?", (name,)).fetchone()


def valid_file(name):
    return (
        len(name) <= 240
        and "\\" not in name
        and "\x00" not in name
        and all(p and not p.startswith(".") and p != "node_modules" for p in name.split("/"))
    )


def pack(files):
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for path, data in sorted(files.items()):
            archive.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED, compresslevel=2)
    return out.getvalue()


def unpack(data):
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if (
                not entries
                or len(entries) > 4096
                or sum(i.file_size for i in entries) > LIMIT
                or len(set(archive.namelist())) != len(entries)
                or any(not valid_file(i.filename) for i in entries)
            ):
                raise ValueError("存储包内容异常")
            return {i.filename: archive.read(i) for i in entries}
    except (BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise ValueError("工程存储包损坏") from exc


def local_tree(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError("工程目录不可用")
    files = {}
    for p in path.rglob("*"):
        key = p.relative_to(path).as_posix()
        if p.is_symlink() or not valid_file(key) or not (p.is_dir() or p.is_file()):
            raise ValueError("工程文件路径异常")
        if p.is_file():
            files[key] = p.read_bytes()
    return files


def digest(data):
    return game_preview.fingerprint(data) if isinstance(data, dict) else asset_library.digest(data)


def fetch(lib, row):
    target = storage.StoredTarget.model_validate_json(row["target"])
    name = row["name"]
    bundle = not name.startswith("packages/")
    if target.backend == "local":
        path = storage.local_path(lib, target, name)
        data = local_tree(path) if bundle else path.read_bytes()
    else:
        raw = storage.remote(lib, target, name, row["size"])
        if asset_library.digest(raw) != row["sha"]:
            raise ValueError("远端工程对象摘要不符")
        return unpack(raw) if bundle else raw
    if digest(data) != row["sha"]:
        raise ValueError("本地工程对象已变化")
    return data


def get(name):
    lib = library()
    row = record(lib, name)
    return fetch(lib, row) if row else None


def put(name, data, *, migration_target=None):
    """上传并回读后才发布索引。正常写入不可覆盖，迁移只允许切换同内容的位置。"""
    lib = library()
    row = record(lib, name)
    tree = isinstance(data, dict)
    if tree == name.startswith("packages/") or not data:
        raise ValueError("工程对象类型错误")
    size = sum(map(len, data.values())) if tree else len(data)
    if name.startswith("previews/"):
        validate_site(data)
    if size > LIMIT or tree and (len(data) > 4096 or not all(map(valid_file, data))):
        raise ValueError("工程对象路径或容量异常")
    with lib.db() as db:
        active, _ = storage.active(db)
    if migration_target is not None and (active != migration_target or active.backend != "oss"):
        raise ValueError("迁移目标已变化")
    if row:
        old = storage.StoredTarget.model_validate_json(row["target"])
        if fetch(lib, row) != data:
            raise ValueError("同一任务产物内容冲突")
        if migration_target is None or old.backend == "oss":
            return old
    if active.backend == "oss":
        raw = pack(data) if tree else data
        key = "/".join(filter(None, (active.prefix, name))) + (".zip" if tree else "")
        target = storage.StoredTarget(**active.model_dump(), object_key=key)
        checked = storage.remote(lib, target, name + ".zip" if tree else name, len(raw), raw)
        if checked != raw or tree and unpack(checked) != data:
            raise ValueError("OSS 工程对象回读不一致")
        sha, size = asset_library.digest(raw), len(raw)
    else:
        target = storage.StoredTarget(**active.model_dump())
        path = storage.local_path(lib, target, name)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            with TemporaryDirectory(dir=path.parent) as temp:
                staging = Path(temp) / "data"
                if tree:
                    for suffix, raw in data.items():
                        file = staging / suffix
                        file.parent.mkdir(parents=True, exist_ok=True)
                        file.write_bytes(raw)
                else:
                    staging.write_bytes(data)
                os.replace(staging, path)
        sha = digest(data)
        if (local_tree(path) if tree else path.read_bytes()) != data:
            raise ValueError("本地工程对象回读不一致")
    with lib.db() as db:
        if row:
            cursor = db.execute(
                "UPDATE project_objects SET target=?,sha=?,size=? WHERE name=? AND target=? AND sha=?",
                (target.model_dump_json(), sha, size, name, row["target"], row["sha"]),
            )
        else:
            cursor = db.execute(
                "INSERT OR IGNORE INTO project_objects VALUES(?,?,?,?)",
                (name, target.model_dump_json(), sha, size),
            )
        if cursor.rowcount != 1:
            raise ValueError("工程对象索引已变更")
    saved = record(lib, name)
    if (
        not saved
        or saved["target"] != target.model_dump_json()
        or saved["sha"] != sha
        or saved["size"] != size
    ):
        raise ValueError("无法确认工程对象索引")
    return target


def local_location(name):
    lib = library()
    row = record(lib, name)
    if row:
        target = storage.StoredTarget.model_validate_json(row["target"])
        if target.backend == "local":
            return storage.local_path(lib, target, name)
    return None


def validate_site(data):
    if not data.get("index.html", b"").strip() or any(
        Path(k).suffix.lower() not in game_preview.ASSETS for k in data
    ):
        raise ValueError("试玩文件无效")


def site(folder):
    data = get(slot(folder, "previews", "site"))
    if data is None:
        return game_preview.read_site(folder / "site")
    validate_site(data)
    return data


def preview_location(folder):
    name = slot(folder, "previews", "site")
    local = local_location(name)
    if local:
        return str(local / "index.html")
    if not record(library(), name):
        return str(folder / "site" / "index.html")
    return "storage://" + name + "/index.html"


def evidence_files(folder):
    if folder.is_symlink():
        raise ValueError("证据目录异常")
    files = {}
    for path in folder.iterdir():
        if EVIDENCE.fullmatch(path.name):
            if path.is_symlink() or not path.is_file():
                raise ValueError("证据文件异常")
            files[path.name] = path.read_bytes()
    return files


def evidence(folder):
    return get(slot(folder, "evidence", "review")) or evidence_files(folder)


@contextmanager
def collecting(folder):
    """验收工具共享一次性文件目录，包括失败时已经生成的证据。"""
    with TemporaryDirectory(prefix="cy-review-") as tmp:
        work = Path(tmp)
        try:
            yield work
        finally:
            files = evidence_files(work)
            if files:
                put(slot(folder, "evidence", "review"), files)
