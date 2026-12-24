#!/usr/bin/env python3
"""D32 阶段 1：把 pi 运行时与 web-search 依赖闭包同步进 agent/。

只做 vendor：版本锁、依赖闭包解析、嵌套版本保留、清单与第三方声明。
不读取/不写入任何凭据；不修改 config、pi_factory、templates、pipeline。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NoReturn

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENT_DIR = REPO_ROOT / "agent"

# 清单忽略规则与校验器共用同一实现（tools/ 以脚本方式运行，需显式加入仓库根）。
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from pi_factory.agent_runtime import (  # noqa: E402
    _safe_manifest_rel as is_safe_manifest_rel,
    is_ignored_artifact as is_ignored_artifact_rel,
)

PI_PACKAGE = "@earendil-works/pi-coding-agent"
PI_VERSION = "0.86.1"
CONNECTION_RETRY_PATCH = REPO_ROOT / "tools/runtime-patches/pi-0.86.1-connection-retry.patch"
PI_RUNTIME_EXTERNALS = (
    "@earendil-works/chord",
    "typebox",
    "jiti",
    "@silvia-odwyer/photon-node",
)
PI_RUNTIME_EXTERNAL_VERSIONS = {
    "@earendil-works/chord": "0.86.1",
    "typebox": "1.3.27",
    "jiti": "2.7.0",
    "@silvia-odwyer/photon-node": "0.3.4",
}
WEB_SEARCH_DEST = AGENT_DIR / "extensions" / "web-search"

WEB_SEARCH_PACKAGE = "@tian.zuo/pi-web-search"
WEB_SEARCH_VERSION = "0.8.1"

LICENSE_FILE_NAMES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "license", "LICENCE")
# `.gitmodules` 是上游包的 VCS 元数据，运行时不需要；macOS 沙箱也禁止在仓库内创建该文件名。
COPY_IGNORE = ("node_modules", ".gitmodules")


def fail(message: str) -> NoReturn:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def read_package(path: Path) -> dict:
    package_json = path / "package.json"
    if not package_json.is_file():
        fail(f"missing package.json: {package_json}")
    import json

    try:
        with package_json.open(encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        fail(f"cannot read {package_json}: {exc}")
    if not isinstance(data, dict):
        fail(f"package.json is not an object: {package_json}")
    return data


def validate_package(source: Path, expected_name: str, expected_version: str) -> dict:
    if not source.is_dir():
        fail(f"source is not a directory: {source}")
    data = read_package(source)
    name = data.get("name")
    version = data.get("version")
    if name != expected_name:
        fail(f"unexpected package name: {name!r} (expected {expected_name!r})")
    if version != expected_version:
        fail(f"unexpected {name} version: {version!r} (expected {expected_version!r})")
    return data


def is_relative_to(path: Path, base: Path) -> bool:
    try:
        path.relative_to(base)
        return True
    except ValueError:
        return False


def resolve_dep(from_dir: Path, name: str) -> Path | None:
    current = from_dir.resolve()
    while True:
        candidate = current / "node_modules" / name
        if (candidate / "package.json").is_file():
            return candidate.resolve()
        if current.parent == current:
            return None
        current = current.parent


def find_npm_root(source: Path) -> Path:
    for parent in source.resolve().parents:
        if parent.name == "node_modules":
            return parent
    fail(f"source is not inside a node_modules tree: {source}")


def assert_no_symlinks(root: Path, *, skip_node_modules: bool) -> None:
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(dirpath)
        if base.is_symlink():
            fail(f"symlink is not allowed: {base}")
        if skip_node_modules and "node_modules" in base.relative_to(root).parts:
            dirnames[:] = []
            continue
        # 检查 node_modules 本身及其直接子项，避免链接依赖被 realpath 静默解引用。
        if skip_node_modules and "node_modules" in dirnames:
            node_modules = base / "node_modules"
            if node_modules.is_symlink():
                fail(f"symlink is not allowed: {node_modules}")
            try:
                for entry in node_modules.iterdir():
                    if entry.is_symlink():
                        fail(f"symlink is not allowed: {entry}")
            except OSError as exc:
                fail(f"cannot inspect {node_modules}: {exc}")
            dirnames.remove("node_modules")
        for name in list(dirnames):
            if (base / name).is_symlink():
                fail(f"symlink is not allowed: {base / name}")
        for name in filenames:
            path = base / name
            if path.is_symlink():
                fail(f"symlink is not allowed: {path}")


def tree_stats(root: Path, *, skip_node_modules: bool) -> tuple[int, int]:
    files = 0
    total_bytes = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(dirpath)
        if skip_node_modules and "node_modules" in base.relative_to(root).parts:
            dirnames[:] = []
            continue
        if skip_node_modules and "node_modules" in dirnames:
            dirnames.remove("node_modules")
        for name in filenames:
            if name == ".gitmodules":
                continue
            path = base / name
            if path.is_symlink() or not path.is_file():
                continue
            files += 1
            total_bytes += path.stat().st_size
    return files, total_bytes


def package_info(path: Path) -> dict:
    data = read_package(path)
    license_value = data.get("license")
    if isinstance(license_value, dict):
        license_value = license_value.get("type")
    license_file = next(
        (name for name in LICENSE_FILE_NAMES if (path / name).is_file()), None
    )
    files, total_bytes = tree_stats(path, skip_node_modules=True)
    return {
        "path": path,
        "name": data.get("name"),
        "version": data.get("version"),
        "license": license_value,
        "license_file": license_file,
        "files": files,
        "bytes": total_bytes,
    }


def resolve_closure(root: Path) -> dict:
    npm_root = find_npm_root(root)
    source_nm = root / "node_modules"
    root = root.resolve()
    seen: dict[Path, dict] = {}
    missing_deps: list[str] = []
    missing_optional: list[str] = []
    optional_edges: list[tuple[str, str]] = []
    peers: list[tuple[str, str]] = []
    stack = [root]

    while stack:
        path = stack.pop().resolve()
        if path in seen:
            continue
        info = package_info(path)
        seen[path] = info
        data = read_package(path)
        dependencies = data.get("dependencies") or {}
        optional = data.get("optionalDependencies") or {}
        for name in dependencies:
            resolved = resolve_dep(path, name)
            if resolved is None:
                missing_deps.append(f"{info['name']}@{info['version']} -> {name}")
            else:
                stack.append(resolved)
        for name in optional:
            resolved = resolve_dep(path, name)
            if resolved is None:
                missing_optional.append(f"{info['name']}@{info['version']} -> {name}")
            else:
                optional_edges.append((info["name"], name))
                stack.append(resolved)
        for name in (data.get("peerDependencies") or {}):
            peers.append((info["name"], name))

    packages = sorted(seen.values(), key=lambda item: (item["name"] or "", item["version"] or "", str(item["path"])))
    unique_names = {item["name"] for item in packages if item["name"]}
    total_files = sum(item["files"] for item in packages)
    total_bytes = sum(item["bytes"] for item in packages)
    return {
        "root": root,
        "npm_root": npm_root,
        "source_nm": source_nm,
        "packages": packages,
        "unique_names": unique_names,
        "missing_deps": missing_deps,
        "missing_optional": missing_optional,
        "optional_edges": optional_edges,
        "peers": peers,
        "files": total_files,
        "bytes": total_bytes,
    }


def validate_closure_lock(closure: dict) -> Path | None:
    lock_path = closure["npm_root"].parent / "package-lock.json"
    if not lock_path.is_file():
        print(
            f"WARNING: no source package-lock.json at {lock_path}; closure versions are not pinned",
            file=sys.stderr,
        )
        return None
    try:
        data = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        fail(f"cannot read {lock_path}: {exc}")
    packages = data.get("packages") if isinstance(data, dict) else None
    if not isinstance(packages, dict):
        fail(f"package-lock has no packages map: {lock_path}")
    for info in closure["packages"]:
        try:
            rel = info["path"].relative_to(closure["npm_root"]).as_posix()
        except ValueError:
            fail(f"package is outside npm root: {info['path']}")
        key = "node_modules/" + rel
        entry = packages.get(key)
        if not isinstance(entry, dict):
            fail(f"package-lock missing entry: {key}")
        if entry.get("version") != info["version"]:
            fail(
                f"package-lock version mismatch for {key}: "
                f"{entry.get('version')!r} != {info['version']!r}"
            )
    return lock_path


def dest_rel(path: Path, closure: dict) -> Path:
    path = path.resolve()
    source_nm = closure["source_nm"].resolve()
    npm_root = closure["npm_root"].resolve()
    if source_nm.is_dir() and is_relative_to(path, source_nm):
        return path.relative_to(source_nm)
    if is_relative_to(path, npm_root):
        return path.relative_to(npm_root)
    fail(f"dependency resolves outside node_modules roots: {path}")


def copy_package(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns(*COPY_IGNORE),
        copy_function=shutil.copy2,
        dirs_exist_ok=True,
    )


def check_dest(raw_dest: Path, kind: str, source: Path) -> Path:
    if AGENT_DIR.is_symlink():
        fail(f"agent directory must not be a symlink: {AGENT_DIR}")
    extensions_dir = AGENT_DIR / "extensions"
    if extensions_dir.is_symlink():
        fail(f"extensions directory must not be a symlink: {extensions_dir}")
    if raw_dest.is_symlink():
        fail(f"destination must not be a symlink: {raw_dest}")
    dest = raw_dest.resolve()
    agent = AGENT_DIR.resolve()
    if kind == "runtime":
        expected = (agent / "runtime").resolve()
        if dest != expected:
            fail(f"runtime destination must be {expected}, got {dest}")
    else:
        expected = (agent / "extensions" / "web-search").resolve()
        if dest != expected:
            fail(f"extension destination must be {expected}, got {dest}")
    resolved_source = source.resolve()
    if is_relative_to(dest, resolved_source) or is_relative_to(resolved_source, dest):
        fail(f"source and destination overlap: {resolved_source} / {dest}")
    return dest


def swap(staging: Path, dest: Path) -> Path | None:
    if dest.is_symlink():
        fail(f"destination must not be a symlink: {dest}")
    backup = dest.with_name(dest.name + f".old-{os.getpid()}")
    if backup.exists() or backup.is_symlink():
        fail(f"stale backup exists, inspect and remove it first: {backup}")
    had_dest = dest.exists()
    try:
        if had_dest:
            os.rename(dest, backup)
        os.rename(staging, dest)
    except BaseException:
        if had_dest and backup.exists() and not dest.exists():
            os.rename(backup, dest)
        raise
    return backup if had_dest else None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.tmp-", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def is_ignored_artifact(path: Path, agent: Path) -> bool:
    return is_ignored_artifact_rel(path.relative_to(agent).as_posix())


def _git_ignored(paths: list[Path]) -> list[str]:
    """返回会被 .gitignore 跳过、因而不会出现在新克隆中的路径。"""
    if not paths:
        return []
    try:
        rel = [path.relative_to(REPO_ROOT).as_posix() for path in paths]
    except ValueError:
        fail("manifest path is outside repo root")
    try:
        proc = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "check-ignore", "--stdin"],
            input="\n".join(rel) + "\n",
            text=True,
            errors="replace",
            capture_output=True,
            check=False,
        )
    except OSError as exc:
        print(f"WARNING: cannot run git check-ignore: {exc}", file=sys.stderr)
        return []
    if proc.returncode not in (0, 1):
        print(
            f"WARNING: git check-ignore exited {proc.returncode}: {proc.stderr.strip()}",
            file=sys.stderr,
        )
        return []
    return [line for line in proc.stdout.splitlines() if line]


def write_manifest(manifest: Path, *, require_extensions: bool = False) -> int:
    agent = AGENT_DIR
    if agent.is_symlink():
        fail(f"symlinked agent tree is not allowed: {agent}")
    files: list[Path] = []
    runtime = agent / "runtime"
    extensions = agent / "extensions"
    for tree in (runtime, extensions):
        if tree.is_symlink():
            fail(f"symlinked tree is not allowed: {tree}")
        if not tree.exists():
            if tree == runtime:
                fail(f"missing runtime tree: {runtime}")
            if require_extensions:
                fail(f"missing extensions tree: {extensions}")
            continue
        if not tree.is_dir():
            fail(f"not a directory: {tree}")
        if tree == extensions and require_extensions and not WEB_SEARCH_DEST.exists():
            fail(f"missing web-search tree: {WEB_SEARCH_DEST}")
        for path in tree.rglob("*"):
            if path.is_symlink():
                fail(f"symlink is not allowed: {path}")
            if path.is_dir():
                continue
            if is_ignored_artifact(path, agent):
                continue
            if not path.is_file():
                fail(f"not a regular file: {path}")
            files.append(path)
    if not files:
        fail("no files found under agent/runtime or agent/extensions")
    files.sort(key=lambda path: path.relative_to(agent).as_posix())
    rels: list[str] = []
    for path in files:
        rel = path.relative_to(agent).as_posix()
        if not is_safe_manifest_rel(rel):
            fail(f"filename cannot be represented in MANIFEST: {rel!r}")
        rels.append(rel)
    ignored = _git_ignored(files)
    if ignored:
        shown = ", ".join(ignored[:5])
        extra = f" (+{len(ignored) - 5} more)" if len(ignored) > 5 else ""
        fail(
            "vendor file(s) are gitignored and would be missing from a fresh clone: "
            f"{shown}{extra}"
        )
    lines = [f"{sha256_file(path)}  {rel}" for path, rel in zip(files, rels)]
    atomic_write(manifest, "\n".join(lines) + "\n")
    return len(lines)


def render_notices(closure: dict, version: str) -> str:
    rows = []
    vendored_root = WEB_SEARCH_DEST.relative_to(REPO_ROOT).as_posix()
    for info in closure["packages"]:
        if not info["license"]:
            fail(f"missing license field: {info['name']}@{info['version']}")
        if not info["license_file"]:
            fail(f"missing license file: {info['name']}@{info['version']}")
        if info["path"] == closure["root"]:
            vendored = vendored_root + "/"
        else:
            vendored = vendored_root + "/node_modules/" + dest_rel(info["path"], closure).as_posix()
        rows.append(
            f"| `{info['name']}` | {info['version']} | {info['license']} | "
            f"`{vendored}` | `{info['license_file']}` |"
        )
    unique_names = len(closure["unique_names"])
    header = (
        "# Third-Party Notices — web-search vendor\n\n"
        f"Source: {WEB_SEARCH_PACKAGE} {version}\n"
        f"Closure: {len(closure['packages'])} packages / {unique_names} unique names, "
        f"{closure['files']:,} files, {closure['bytes'] / 1024 / 1024:.2f} MiB\n"
        "Policy: dependencies + installed optionalDependencies; peerDependencies excluded (host-provided).\n\n"
        "| Package | Version | License | Vendored path | License file |\n"
        "|---|---|---|---|---|\n"
    )
    peer_rows = [f"- `{parent}` -> `{name}`" for parent, name in sorted(set(closure["peers"]))]
    optional_rows = [f"- `{parent}` -> `{name}`" for parent, name in sorted(set(closure["optional_edges"]))]
    body = "\n".join(rows) + "\n\nHost-provided peers:\n" + "\n".join(peer_rows) + "\n"
    if optional_rows:
        body += "\nOptional dependency edges (installed and vendored):\n" + "\n".join(optional_rows) + "\n"
    if closure["missing_optional"]:
        body += "\nOptional dependencies not installed:\n" + "\n".join(
            f"- {item}" for item in closure["missing_optional"]
        ) + "\n"
    return header + body


def write_notices(closure: dict, version: str) -> Path:
    path = AGENT_DIR / "THIRD-PARTY-NOTICES.md"
    atomic_write(path, render_notices(closure, version))
    return path


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def print_runtime_result(dest: Path, files: int, total_bytes: int, version: str) -> None:
    print(
        f"runtime: {PI_PACKAGE}@{version} -> {display_path(dest)}",
        file=sys.stdout,
    )
    externals = ",".join(
        f"{name}@{PI_RUNTIME_EXTERNAL_VERSIONS[name]}" for name in PI_RUNTIME_EXTERNALS
    )
    print(f"  files={files} bytes={total_bytes} externals={externals}")


def print_extension_result(dest: Path, closure: dict, version: str) -> None:
    optional = ",".join(
        sorted({f"{name}@{next((info['version'] for info in closure['packages'] if info['name'] == name), '?')}" for _, name in closure["optional_edges"]})
    )
    print(f"extension: {WEB_SEARCH_PACKAGE}@{version} -> {display_path(dest)}")
    print(
        f"  closure={len(closure['packages'])} packages / {len(closure['unique_names'])} unique names, "
        f"files={closure['files']} bytes={closure['bytes']}"
    )
    if optional:
        print(f"  optional={optional}")
    print(f"  peers={','.join(sorted({name for _, name in closure['peers']}))} (host-provided)")


def apply_connection_retry_patch(staging: Path) -> None:
    """在替换现有运行时前应用固定版本补丁，也允许从已打补丁的同版源包同步。"""
    command = ["git", "apply", "--directory", str(staging.relative_to(REPO_ROOT))]
    patch = str(CONNECTION_RETRY_PATCH)
    applied = subprocess.run([*command, patch], cwd=REPO_ROOT, capture_output=True, text=True)
    if applied.returncode == 0:
        return
    checked = subprocess.run([*command, "--reverse", "--check", patch], cwd=REPO_ROOT, capture_output=True)
    if checked.returncode != 0:
        fail(f"runtime connection retry patch does not match the source: {applied.stderr.strip()}")


def sync_runtime(source: Path, dest: Path, manifest: Path, *, expect_version: str, dry_run: bool) -> None:
    validate_package(source, PI_PACKAGE, expect_version)
    cli_entry = source / "dist" / "bundle" / "cli.js"
    if not cli_entry.is_file():
        fail(f"missing runtime entry: {cli_entry}")
    assert_no_symlinks(source, skip_node_modules=True)
    external_stats: dict[str, tuple[int, int]] = {}
    for name in PI_RUNTIME_EXTERNALS:
        package_dir = source / "node_modules" / name
        if not (package_dir / "package.json").is_file():
            fail(f"missing runtime external: {package_dir}")
        package = read_package(package_dir)
        expected_version = PI_RUNTIME_EXTERNAL_VERSIONS[name]
        if package.get("version") != expected_version:
            fail(
                f"unexpected {name} version: {package.get('version')!r} "
                f"(expected {expected_version!r})"
            )
        assert_no_symlinks(package_dir, skip_node_modules=False)
        external_stats[name] = tree_stats(package_dir, skip_node_modules=False)

    if dry_run:
        files, total_bytes = tree_stats(source, skip_node_modules=True)
        for name, (pkg_files, pkg_bytes) in external_stats.items():
            files += pkg_files
            total_bytes += pkg_bytes
        print(f"DRY-RUN runtime: {source} -> {dest}")
        externals = ",".join(
            f"{name}@{PI_RUNTIME_EXTERNAL_VERSIONS[name]}" for name in PI_RUNTIME_EXTERNALS
        )
        print(f"  files={files} bytes={total_bytes} externals={externals}")
        print(f"  local patch: {CONNECTION_RETRY_PATCH.name}")
        return

    dest = check_dest(dest, "runtime", source)
    staging = dest.with_name(dest.name + f".tmp-{os.getpid()}")
    if staging.exists():
        shutil.rmtree(staging)
    backup = None
    try:
        copy_package(source, staging)
        apply_connection_retry_patch(staging)
        for name in PI_RUNTIME_EXTERNALS:
            shutil.copytree(
                source / "node_modules" / name,
                staging / "node_modules" / name,
                ignore=shutil.ignore_patterns(".gitmodules"),
                copy_function=shutil.copy2,
            )
        backup = swap(staging, dest)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    success = False
    try:
        files, total_bytes = tree_stats(dest, skip_node_modules=False)
        manifest_lines = write_manifest(
            manifest,
            require_extensions=(AGENT_DIR / "extensions").exists(),
        )
        success = True
    except BaseException:
        if backup is not None and backup.exists():
            if dest.exists():
                shutil.rmtree(dest)
            os.rename(backup, dest)
        elif dest.exists():
            shutil.rmtree(dest)
        raise
    finally:
        if success and backup is not None and backup.exists():
            try:
                shutil.rmtree(backup)
            except OSError as exc:
                print(f"WARNING: cannot remove backup {backup}: {exc}", file=sys.stderr)
    print_runtime_result(dest, files, total_bytes, expect_version)
    print(f"manifest: {display_path(manifest)} lines={manifest_lines} sha256={sha256_file(manifest)}")


def sync_extension(source: Path, dest: Path, manifest: Path, *, expect_version: str, with_deps: bool, dry_run: bool) -> None:
    validate_package(source, WEB_SEARCH_PACKAGE, expect_version)
    if not (source / "index.ts").is_file():
        fail(f"missing extension entry: {source / 'index.ts'}")
    if not with_deps:
        fail("extension subcommand requires --with-deps")
    assert_no_symlinks(source, skip_node_modules=True)

    closure = resolve_closure(source)
    if closure["missing_deps"]:
        for item in closure["missing_deps"]:
            print(f"ERROR: missing dependency: {item}", file=sys.stderr)
        fail(f"{len(closure['missing_deps'])} required dependency/dependencies missing")
    if closure["missing_optional"]:
        for item in closure["missing_optional"]:
            print(f"WARNING: optional dependency not installed: {item}", file=sys.stderr)
    lock_path = validate_closure_lock(closure)
    for info in closure["packages"]:
        assert_no_symlinks(info["path"], skip_node_modules=True)
    notices_text = render_notices(closure, expect_version)
    dest = check_dest(dest, "extension", source)

    if dry_run:
        print(f"DRY-RUN extension: {source} -> {dest}")
        print_extension_result(dest, closure, expect_version)
        print(f"  packages={len(closure['packages'])} files={closure['files']} bytes={closure['bytes']}")
        return

    copy_items = [
        (info, dest_rel(info["path"], closure))
        for info in closure["packages"]
        if info["path"] != closure["root"]
    ]
    if len({rel.as_posix() for _, rel in copy_items}) != len(copy_items):
        fail("dependency destination path collision")
    # 先浅后深：父包先落盘，嵌套依赖再写入其 node_modules，避免空父目录导致的 FileExistsError。
    copy_items.sort(key=lambda item: (len(item[1].parts), item[1].as_posix()))

    notices = AGENT_DIR / "THIRD-PARTY-NOTICES.md"
    old_notices = notices.read_text(encoding="utf-8") if notices.is_file() else None
    lock_target = AGENT_DIR / "VENDOR.lock.json"
    old_lock = lock_target.read_text(encoding="utf-8") if lock_target.is_file() else None
    lock_text: str | None = None
    if lock_path is None:
        print(
            "WARNING: no source package-lock.json; existing agent/VENDOR.lock.json "
            "(if any) is left unchanged and may not match this vendor tree",
            file=sys.stderr,
        )
    else:
        try:
            lock_text = lock_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            fail(f"cannot read vendor lock {lock_path}: {exc}")
    lock_written = False
    staging = dest.with_name(dest.name + f".tmp-{os.getpid()}")
    if staging.exists():
        shutil.rmtree(staging)
    backup = None
    try:
        copy_package(source, staging)
        for info, rel in copy_items:
            copy_package(info["path"], staging / "node_modules" / rel)
        backup = swap(staging, dest)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    success = False
    try:
        atomic_write(notices, notices_text)
        if lock_text is not None:
            atomic_write(lock_target, lock_text)
            lock_written = True
        manifest_lines = write_manifest(manifest, require_extensions=True)
        success = True
    except BaseException:
        if backup is not None and backup.exists():
            if dest.exists():
                shutil.rmtree(dest)
            os.rename(backup, dest)
        elif dest.exists():
            shutil.rmtree(dest)
        try:
            if old_notices is None:
                try:
                    notices.unlink()
                except FileNotFoundError:
                    pass
            else:
                atomic_write(notices, old_notices)
        except OSError:
            pass
        if lock_text is not None:
            try:
                if old_lock is None:
                    try:
                        lock_target.unlink()
                    except FileNotFoundError:
                        pass
                else:
                    atomic_write(lock_target, old_lock)
            except OSError:
                pass
        raise
    finally:
        if success and backup is not None and backup.exists():
            try:
                shutil.rmtree(backup)
            except OSError as exc:
                print(f"WARNING: cannot remove backup {backup}: {exc}", file=sys.stderr)
    print_extension_result(dest, closure, expect_version)
    print(f"notices: {notices.relative_to(REPO_ROOT)}")
    if lock_written:
        print(f"lock: {display_path(AGENT_DIR / 'VENDOR.lock.json')}")
    print(f"manifest: {display_path(manifest)} lines={manifest_lines} sha256={sha256_file(manifest)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="D32 phase 1: vendor pi runtime and extensions")
    subparsers = parser.add_subparsers(dest="command", required=True)

    runtime = subparsers.add_parser("runtime", help="vendor the pi runtime")
    runtime.add_argument("--source", required=True, type=Path)
    runtime.add_argument("--dest", required=True, type=Path)
    runtime.add_argument("--manifest", type=Path, default=AGENT_DIR / "MANIFEST.sha256")
    runtime.add_argument("--expect-version", default=PI_VERSION)
    runtime.add_argument("--dry-run", action="store_true")

    extension = subparsers.add_parser("extension", help="vendor an extension with its dependency closure")
    extension.add_argument("--source", required=True, type=Path)
    extension.add_argument("--dest", required=True, type=Path)
    extension.add_argument("--with-deps", action="store_true")
    extension.add_argument("--manifest", type=Path, default=AGENT_DIR / "MANIFEST.sha256")
    extension.add_argument("--expect-version", default=WEB_SEARCH_VERSION)
    extension.add_argument("--dry-run", action="store_true")

    manifest = subparsers.add_parser(
        "manifest",
        help="regenerate MANIFEST.sha256 from agent/runtime and agent/extensions",
    )
    manifest.add_argument(
        "--manifest", type=Path, default=AGENT_DIR / "MANIFEST.sha256"
    )

    args = parser.parse_args()
    if args.command == "runtime":
        sync_runtime(
            args.source,
            args.dest,
            args.manifest,
            expect_version=args.expect_version,
            dry_run=args.dry_run,
        )
    elif args.command == "extension":
        sync_extension(
            args.source,
            args.dest,
            args.manifest,
            expect_version=args.expect_version,
            with_deps=args.with_deps,
            dry_run=args.dry_run,
        )
    elif args.command == "manifest":
        lines = write_manifest(args.manifest, require_extensions=True)
        print(
            f"manifest: {display_path(args.manifest)} "
            f"lines={lines} sha256={sha256_file(args.manifest)}"
        )
    else:  # pragma: no cover - argparse 已限制取值
        parser.error(f"unknown command: {args.command}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
