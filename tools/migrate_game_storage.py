"""创游旧版任务目录迁往当前 OSS。预检、上传和二次核验清理分别执行。"""

import argparse
from collections import Counter
from contextlib import ExitStack, closing
import fcntl
import json
from pathlib import Path
import re
import sqlite3

from pi_factory import (
    asset_storage as store,
    asset_library,
    project_storage as objects,
    game_preview,
    worker,
)


def safe(path):
    if path.resolve() != path.absolute() or not path.is_file():
        raise ValueError(f"文件路径异常 {path}")
    return path.read_bytes()


def inventory(root, locks, acceptance=False):
    """只接收任务记录对应的产物，任务元数据、日志和 SQLite 永远不入包。"""
    entries = {}
    downloads = {}
    tasks = {}

    def add(name, path, expected=None):
        if isinstance(path, dict):
            paths = path
        elif path.is_dir():
            paths = {k: path / k for k in objects.local_tree(path)}
        else:
            paths = {"": path}
        if not paths:
            return
        data = contents(paths)
        if expected and objects.digest(data) != expected:
            raise ValueError(f"历史任务摘要不符 {name}")
        if name.startswith("checkpoints/"):
            worker.validate(data)
        if not objects.KEY.fullmatch(name) or not all(not k or objects.valid_file(k) for k in paths):
            raise ValueError("旧项目路径无效")
        if name in entries and entries[name] != paths:
            raise ValueError("产物路径冲突")
        entries[name] = paths

    for meta in sorted(root.glob("*/task.json")):
        task = meta.parent
        if not re.fullmatch(objects.ID, task.name):
            continue
        lock = task / "execution.lock"
        if lock.exists():
            if lock.resolve() != lock.absolute():
                raise ValueError("锁路径异常")
            fcntl.flock(locks.enter_context(lock.open("rb")), fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = json.loads(safe(meta))
        if state["id"] != task.name or state["status"] == "running":
            raise ValueError("任务编号不符或尚在执行")
        tasks[task.name] = asset_library.digest(safe(meta))
        candidate = state.get("candidate") or {}
        sources = {
            s["snapshot"]: s["sha256"]
            for s in [state.get("source")]
            + [c.get("source") for a in state["attempts"] for c in a.get("checkpoints", [])]
            if s
        }
        for a in state["attempts"]:
            folder = task / str(int(a["number"]))
            if folder.is_symlink():
                raise ValueError("任务路径异常")
            if not folder.is_dir():
                continue
            if candidate.get("number") == a["number"]:
                if (folder / "site" / "index.html").is_file():
                    game_preview.read_site(folder / "site")
                    add(objects.slot(folder, "previews", "site"), folder / "site", candidate["sha256"])
                for kind, sha in state.get("downloads", {}).items():
                    if kind not in ("web", "source"):
                        continue
                    file = folder / (kind + ".zip")
                    name = objects.slot(folder, "packages", file.name)
                    if file.is_file():
                        add(name, file, sha)
                        downloads[(file.name, sha)] = name
            for sub in folder.iterdir():
                if re.fullmatch(objects.ID, sub.name) and sub.is_dir():
                    add(objects.slot(folder, "checkpoints", sub.name), sub, sources.get(sub.name))
            add(
                objects.slot(folder, "evidence", "review"),
                {k: folder / k for k in objects.evidence_files(folder)},
            )
        if ref := state.get("reference"):
            if not re.fullmatch(objects.ID, ref["id"]):
                raise ValueError("原型编号无效")
            confirmed = root / ".confirmed" / ref["id"]
            if (confirmed / "index.html").is_file():
                add(f"checkpoints/{ref['id']}/confirmed", confirmed, ref["sha256"])
        if items := state["spec"].get("assets"):
            provided = task / "provided"
            if provided.is_dir() and any(p.is_file() for p in provided.rglob("*")):
                paths = {}
                for item in items:
                    key = item["path"]
                    if (
                        not re.fullmatch(r"assets/user-[\w-]+\.webp", key)
                        or asset_library.digest(safe(provided / key)) != item["sha256"]
                    ):
                        raise ValueError("原始素材已变化")
                    paths[key] = provided / key
                add(f"checkpoints/{task.name}/provided", paths)
    copies = {}
    if acceptance and tasks:
        # 只整理指定的早期验收库。独立下载副本须与同类任务包完全相同。
        for path in root.glob("download-*/*.zip"):
            if name := downloads.get((path.name, asset_library.digest(safe(path)))):
                copies[path] = name
        images = {}
        for path in root.rglob("*.png"):
            rel = path.relative_to(root)
            if len(rel.parts) == 1 or rel.parts[0].startswith(
                ("download-", "audit-", "hand-audit-", "check-", "recheck-")
            ):
                if safe(path).startswith(b"\x89PNG\r\n\x1a\n"):
                    images[rel.as_posix()] = path
        key = asset_library.digest("\n".join(sorted(tasks)).encode())[:32]
        add(f"evidence/{key}/archive", images)
    return entries, copies, tasks


def contents(paths):
    return safe(paths[""]) if "" in paths else {key: safe(path) for key, path in paths.items()}


def matches(saved, target, key):
    return saved == store.StoredTarget(**target.model_dump(), object_key=key)


def run(roots, bucket, prefix, mode):
    folder = asset_library.location()
    with closing(sqlite3.connect((folder / "index.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        target, revision = store.active(db)
        if target.backend != "oss" or target.prefix != prefix or target.bucket != bucket:
            raise ValueError("请核实当前 OSS Bucket 和目录")
        assets = {
            store.name_for(row): row for row in db.execute("SELECT DISTINCT kind,sha,ext,size FROM assets")
        }
        local = {
            name: store.StoredTarget.model_validate_json(raw)
            for name, raw in db.execute("SELECT name,target FROM storage_objects")
        }
    with ExitStack() as locks:
        entries, copies, metadata = {}, {}, {}
        for root, acceptance in roots:
            if root.resolve() != root.absolute() or not root.is_dir():
                raise ValueError("请检查作品库路径")
            items, extra, tasks = inventory(root, locks, acceptance)
            if entries.keys() & items.keys():
                raise ValueError("不同作品库存在同名对象")
            entries.update(items)
            copies.update(extra)
            metadata.update({root / task / "task.json": sha for task, sha in tasks.items()})
        originals = {}
        for name, row in assets.items():
            old = local.get(name, store.StoredTarget())
            # 旧版默认目录，或当前配置仍保留的本地子目录。
            path = folder / (old.local_dir if old.backend == "local" else target.local_dir) / name
            if old.backend == "local" or path.is_file():
                if asset_library.digest(safe(path)) != row["sha"]:
                    raise ValueError("素材摘要不符")
                originals[name] = path
        files = {
            p: asset_library.digest(safe(p))
            for p in [
                *(p for paths in entries.values() for p in paths.values()),
                *copies,
                *originals.values(),
            ]
        }
        print(
            "任务",
            len(metadata),
            "对象",
            Counter(name.split("/")[0] for name in entries),
            "素材",
            len(originals),
            "重复包",
            len(copies),
            "本地文件",
            len(files),
            "字节",
            sum(p.stat().st_size for p in files),
            flush=True,
        )
        if mode == "plan":
            return
        lib = objects.library()

        def check_target():
            with lib.db() as db:
                if store.active(db) != (target, revision):
                    raise ValueError("存储设置已变化")

        def remote_key(name):
            return "/".join(filter(None, (target.prefix, name)))

        check_target()
        store.check_bucket(lib)
        for idx, (name, paths) in enumerate(entries.items(), 1):
            data = contents(paths)
            if mode == "apply":
                objects.put(name, data, migration_target=target)
            row = objects.record(lib, name)
            key = remote_key(name) + (".zip" if isinstance(data, dict) else "")
            if not row or not matches(store.StoredTarget.model_validate_json(row["target"]), target, key):
                raise ValueError(f"工程对象未关联指定 OSS {name}")
            if mode != "apply" and objects.fetch(lib, row) != data:
                raise ValueError(f"工程对象回读不符 {name}")
            if idx % 10 == 0:
                print("已核对工程对象", idx, flush=True)
        for name, path in originals.items():
            data = safe(path)
            row = assets[name]
            key = remote_key(store.OSS_DIRECTORIES[row["kind"]] + "/" + path.name)
            old = local.get(name, store.StoredTarget())
            if mode == "apply" and old.backend == "local":
                check_target()
                saved = store.StoredTarget(**target.model_dump(), object_key=key)
                if store.remote(lib, saved, name, len(data), data) != data:
                    raise ValueError("素材上传回读不符")
                with lib.db() as db:
                    db.execute("BEGIN IMMEDIATE")
                    if store.active(db) != (target, revision) or store.target_for(lib, name) != old:
                        raise ValueError("素材索引已变化")
                    db.execute(
                        "INSERT OR REPLACE INTO storage_objects VALUES(?,?)",
                        (name, saved.model_dump_json()),
                    )
            if not matches(store.target_for(lib, name), target, key) or lib.read(row) != data:
                raise ValueError("素材索引或内容不符")
        for path, name in copies.items():
            if safe(path) != contents(entries[name]):
                raise ValueError("下载副本不符")
        check_target()
        for path, sha in {**metadata, **files}.items():
            if asset_library.digest(safe(path)) != sha:
                raise ValueError("核对期间本地文件有变动")
        print("索引与回读核对完成", len(entries) + len(originals), flush=True)
        if mode == "prune":
            for path, sha in files.items():
                if asset_library.digest(safe(path)) != sha:
                    raise ValueError("清理前文件有变动")
                path.unlink()
            print("已清理经验证的本地副本", len(files))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--include-acceptance", action="store_true")
    parser.add_argument("--mode", choices=["plan", "apply", "verify", "prune"], default="plan")
    args = parser.parse_args()
    roots = [(Path("output/games"), False)]
    if args.include_acceptance:
        roots.extend((Path("prep/scratch") / name, True) for name in ("accept5", "accept711"))
    run(roots, args.bucket, args.prefix, args.mode)
