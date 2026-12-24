"""``pi_factory.agent_runtime`` 单元测试（离线；不触网；不写仓库 state/output）。

设计依据：``docs/D32-阶段3-测试实施方案.md`` §4。
运行：``python3 -m unittest tests.test_agent_runtime -v``
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pi_factory import agent_runtime

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
PI_VERSION = "0.86.1"
SMOKE_COMMANDS = [
    "image-gen",
    "web-search",
    "websearch-usage",
    "websearch-order",
    "websearch-auth",
]


def test_repository_manifest_matches_runtime():
    root = Path(__file__).resolve().parents[1]
    for line in (root / "agent/MANIFEST.sha256").read_text().splitlines():
        digest, path = line.split(maxsplit=1)
        assert agent_runtime.sha256_file(root / "agent" / path) == digest


class FakeRepo:
    """临时仓库：``agent/`` 两棵树 + ``bin/pi`` + 清单。"""

    def __init__(self, root: Path) -> None:
        self.root = root
        (self.root / "agent" / "runtime" / "dist" / "bundle").mkdir(parents=True)
        (self.root / "agent" / "extensions" / "web-search").mkdir(parents=True)
        (self.root / "agent" / "runtime" / "dist" / "bundle" / "cli.js").write_text(
            "// minimal cli\n", encoding="utf-8"
        )
        (self.root / "agent" / "extensions" / "web-search" / "index.ts").write_text(
            "// extension\n", encoding="utf-8"
        )
        (self.root / "bin").mkdir()
        pi = self.root / "bin" / "pi"
        pi.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "--version" ]; then echo "0.86.1"; exit 0; fi\n'
            "exit 0\n",
            encoding="utf-8",
        )
        pi.chmod(0o755)
        self.write_manifest()

    def write_manifest(self) -> Path:
        manifest = self.root / "agent" / "MANIFEST.sha256"
        lines: list[str] = []
        for path in sorted((self.root / "agent").rglob("*")):
            if path.is_file() and path.name != "MANIFEST.sha256":
                rel = path.relative_to(self.root / "agent").as_posix()
                digest = agent_runtime.sha256_file(path)
                lines.append(f"{digest}  {rel}")
        manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return manifest

    def manifest_path(self) -> Path:
        return self.root / "agent" / "MANIFEST.sha256"

    def tamper(self, rel: str, data: bytes = b"tampered") -> None:
        path = self.root / "agent" / rel
        path.write_bytes(data)

    def remove(self, rel: str) -> None:
        (self.root / "agent" / rel).unlink()

    def add(self, rel: str, data: bytes = b"x") -> Path:
        path = self.root / "agent" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def symlink(self, rel: str, target: Path | str) -> None:
        path = self.root / "agent" / rel
        if path.exists() or path.is_symlink():
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(target)

    def environment(self, **pi: object) -> dict[str, object]:
        return {"pi": pi} if pi else {}


class FakeRepoTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = FakeRepo(self.tmp)

    def _capture(self, fn, *args, **kwargs):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fn(*args, **kwargs)
        return code, out.getvalue(), err.getvalue()

    def _run_main(self, argv: list[str]) -> tuple[int, str, str]:
        return self._capture(agent_runtime.main, argv)


# --------------------------------------------------------------------------- #
# A. 运行时定位
# --------------------------------------------------------------------------- #


class SelectRuntimeTests(FakeRepoTestCase):
    def test_explicit_wins(self) -> None:
        selection = agent_runtime.select_runtime(
            explicit=Path("/opt/homebrew/bin/pi"),
            environment=self.repo.environment(runtime="bin/pi"),
            root=self.tmp,
            environ={"PATH": ""},
        )
        self.assertEqual(selection.source, agent_runtime.SOURCE_EXPLICIT)
        self.assertEqual(selection.bin, "/opt/homebrew/bin/pi")

    def test_env_wins_over_config(self) -> None:
        selection = agent_runtime.select_runtime(
            explicit=None,
            environment=self.repo.environment(runtime="bin/pi"),
            root=self.tmp,
            environ={agent_runtime.ENV_PI_BIN: str(self.repo.root / "bin" / "pi"), "PATH": ""},
        )
        self.assertEqual(selection.source, agent_runtime.SOURCE_ENV)
        self.assertEqual(selection.bin, str(self.repo.root / "bin" / "pi"))

    def test_config_wins_over_path(self) -> None:
        selection = agent_runtime.select_runtime(
            explicit=None,
            environment=self.repo.environment(runtime="bin/pi"),
            root=self.tmp,
            environ={"PATH": ""},
        )
        self.assertEqual(selection.source, agent_runtime.SOURCE_REPO)
        self.assertEqual(selection.bin, str((self.repo.root / "bin" / "pi").resolve()))
        self.assertEqual(selection.configured, "bin/pi")

    def test_path_fallback(self) -> None:
        with mock.patch.object(agent_runtime, "_which", return_value="/usr/bin/pi"):
            selection = agent_runtime.select_runtime(
                explicit=None,
                environment={},
                root=self.tmp,
                environ={"PATH": "/usr/bin"},
            )
        self.assertEqual(selection.source, agent_runtime.SOURCE_PATH)
        self.assertEqual(selection.bin, "/usr/bin/pi")

    def test_config_missing_raises_bin_missing(self) -> None:
        with self.assertRaises(agent_runtime.AgentRuntimeError) as ctx:
            agent_runtime.select_runtime(
                explicit=None,
                environment=self.repo.environment(runtime="bin/missing-pi"),
                root=self.tmp,
                environ={"PATH": ""},
            )
        self.assertEqual(ctx.exception.code, agent_runtime.ERROR_BIN_MISSING)

    def test_config_absolute_rejected(self) -> None:
        with self.assertRaises(agent_runtime.AgentRuntimeError) as ctx:
            agent_runtime.select_runtime(
                explicit=None,
                environment=self.repo.environment(runtime="/usr/bin/pi"),
                root=self.tmp,
                environ={"PATH": ""},
            )
        self.assertEqual(ctx.exception.code, agent_runtime.ERROR_CONFIG_INVALID)

    def test_config_escape_rejected(self) -> None:
        with self.assertRaises(agent_runtime.AgentRuntimeError) as ctx:
            agent_runtime.select_runtime(
                explicit=None,
                environment=self.repo.environment(runtime="../pi"),
                root=self.tmp,
                environ={"PATH": ""},
            )
        self.assertEqual(ctx.exception.code, agent_runtime.ERROR_CONFIG_INVALID)

    def test_default_pi_bin_missing_returns_none(self) -> None:
        self.assertIsNone(
            agent_runtime.default_pi_bin(
                self.repo.environment(runtime="bin/missing-pi"), self.tmp
            )
        )

    def test_default_pi_bin_valid_returns_absolute(self) -> None:
        value = agent_runtime.default_pi_bin(
            self.repo.environment(runtime="bin/pi"), self.tmp
        )
        self.assertEqual(value, str((self.repo.root / "bin" / "pi").resolve()))


# --------------------------------------------------------------------------- #
# B. 清单路径
# --------------------------------------------------------------------------- #


class ManifestPathTests(FakeRepoTestCase):
    def test_default_path(self) -> None:
        path = agent_runtime.manifest_path({}, self.tmp)
        self.assertEqual(path, self.tmp.resolve() / "agent" / "MANIFEST.sha256")

    def test_custom_relative(self) -> None:
        path = agent_runtime.manifest_path({"pi": {"manifest": "custom/MANIFEST"}}, self.tmp)
        self.assertEqual(path, self.tmp.resolve() / "custom" / "MANIFEST")

    def test_absolute_rejected(self) -> None:
        with self.assertRaises(agent_runtime.AgentRuntimeError) as ctx:
            agent_runtime.manifest_path({"pi": {"manifest": "/abs/MANIFEST"}}, self.tmp)
        self.assertEqual(ctx.exception.code, agent_runtime.ERROR_CONFIG_INVALID)


# --------------------------------------------------------------------------- #
# C. 清单校验
# --------------------------------------------------------------------------- #


class VerifyManifestTests(FakeRepoTestCase):
    def verify(self) -> tuple[bool, list[str]]:
        return agent_runtime.verify_manifest(
            self.repo.root / "agent", self.repo.manifest_path()
        )

    def test_all_green(self) -> None:
        ok, errors = self.verify()
        self.assertTrue(ok, errors)
        self.assertEqual(errors, [])

    def test_detects_tamper(self) -> None:
        self.repo.tamper("runtime/dist/bundle/cli.js")
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertTrue(any(e.startswith("mismatch:") for e in errors), errors)

    def test_detects_missing(self) -> None:
        self.repo.remove("runtime/dist/bundle/cli.js")
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertTrue(any(e.startswith("missing:") for e in errors), errors)

    def test_ignores_finder_artifacts(self) -> None:
        # .DS_Store / .claude 任意位置忽略；暂存/备份目录名含 .tmp- / .old-
        self.repo.add("runtime/.DS_Store")
        self.repo.add("runtime/.claude/keep")
        self.repo.add("extensions/web-search.tmp-cache/keep.txt")
        self.repo.add("extensions/web-search.old-backup/keep.txt")
        ok, errors = self.verify()
        self.assertTrue(ok, errors)

    def test_rejects_tree_symlink(self) -> None:
        target = self.tmp / "elsewhere"
        target.mkdir()
        self.repo.symlink("runtime", target)
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertIn("symlink:runtime", errors)

    def test_rejects_file_symlink(self) -> None:
        target = self.tmp / "target.js"
        target.write_text("// target\n", encoding="utf-8")
        self.repo.symlink("extensions/web-search/index.ts", target)
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertTrue(any(e.startswith("symlink:") for e in errors), errors)

    def test_unsafe_path(self) -> None:
        self.repo.manifest_path().write_text(
            "0" * 64 + "  ../escape\n", encoding="utf-8"
        )
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertTrue(any(e.startswith("unsafe:") for e in errors), errors)

    def test_duplicate_entry(self) -> None:
        rel = "runtime/dist/bundle/cli.js"
        digest = agent_runtime.sha256_file(self.repo.root / "agent" / rel)
        self.repo.manifest_path().write_text(
            f"{digest}  {rel}\n{digest}  {rel}\n", encoding="utf-8"
        )
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertTrue(any(e.startswith("duplicate:") for e in errors), errors)

    def test_malformed_line(self) -> None:
        self.repo.manifest_path().write_text("not-a-sha  path\n", encoding="utf-8")
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertTrue(any(e.startswith("malformed:") for e in errors), errors)

    def test_unexpected_file(self) -> None:
        self.repo.add("runtime/extra.js")
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertTrue(any(e.startswith("unexpected:") for e in errors), errors)

    def test_missing_manifest(self) -> None:
        self.repo.manifest_path().unlink()
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertTrue(any(e.startswith("manifest-missing:") for e in errors), errors)

    def test_tree_missing(self) -> None:
        shutil.rmtree(self.repo.root / "agent" / "extensions")
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertIn("tree-missing:extensions", errors)

    def test_truncates_errors(self) -> None:
        # 保留原有 2 个文件（哈希正确），再追加 51 个错哈希文件 → 51 个 mismatch
        lines: list[str] = []
        for path in sorted((self.repo.root / "agent").rglob("*")):
            if path.is_file() and path.name != "MANIFEST.sha256":
                rel = path.relative_to(self.repo.root / "agent").as_posix()
                lines.append(f"{agent_runtime.sha256_file(path)}  {rel}")
        for index in range(51):
            rel = f"runtime/bulk/f{index:02d}.js"
            path = self.repo.root / "agent" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
            lines.append(f"{'0' * 64}  {rel}")
        self.repo.manifest_path().write_text("\n".join(lines) + "\n", encoding="utf-8")
        ok, errors = self.verify()
        self.assertFalse(ok)
        self.assertIn("... 1 more", errors[-1])


# --------------------------------------------------------------------------- #
# D. Node 版本
# --------------------------------------------------------------------------- #


class NodeVersionTests(unittest.TestCase):
    def test_parses_valid(self) -> None:
        with mock.patch.object(agent_runtime, "_which", return_value="/usr/bin/node"), \
             mock.patch.object(subprocess, "run", return_value=mock.Mock(
                 returncode=0, stdout="v22.22.0\n", stderr=""
             )):
            version, error = agent_runtime.node_version({"PATH": "/usr/bin"})
        self.assertEqual(version, "v22.22.0")
        self.assertEqual(error, "")
        self.assertTrue(agent_runtime.node_version_ok(version or ""))

    def test_rejects_old(self) -> None:
        with mock.patch.object(agent_runtime, "_which", return_value="/usr/bin/node"), \
             mock.patch.object(subprocess, "run", return_value=mock.Mock(
                 returncode=0, stdout="v20.0.0\n", stderr=""
             )):
            version, _ = agent_runtime.node_version({"PATH": "/usr/bin"})
        self.assertFalse(agent_runtime.node_version_ok(version or ""))

    def test_missing_node(self) -> None:
        with mock.patch.object(agent_runtime, "_which", return_value=None):
            version, error = agent_runtime.node_version({"PATH": ""})
        self.assertIsNone(version)
        self.assertIn("not found", error)

    def test_pi_factory_node_override(self) -> None:
        with mock.patch.object(agent_runtime, "_which", return_value="/opt/node"), \
             mock.patch.object(subprocess, "run", return_value=mock.Mock(
                 returncode=0, stdout="v22.22.0\n", stderr=""
             )):
            version, _ = agent_runtime.node_version(
                {agent_runtime.ENV_PI_NODE: "/opt/node", "PATH": ""}
            )
        self.assertEqual(version, "v22.22.0")

    def test_parse_invalid(self) -> None:
        self.assertIsNone(agent_runtime.parse_node_version("garbage"))
        self.assertIsNone(agent_runtime.parse_node_version("22.19"))


# --------------------------------------------------------------------------- #
# E. 运行时指纹
# --------------------------------------------------------------------------- #


class FingerprintTests(FakeRepoTestCase):
    def _selection(self, source: str = agent_runtime.SOURCE_REPO) -> agent_runtime.RuntimeSelection:
        return agent_runtime.RuntimeSelection(
            bin=str(self.repo.root / "bin" / "pi"), source=source, configured="bin/pi"
        )

    def test_managed_repo(self) -> None:
        payload = agent_runtime.runtime_fingerprint(
            self._selection(),
            bin_path=str(self.repo.root / "bin" / "pi"),
            version=PI_VERSION,
            environment=self.repo.environment(runtime="bin/pi"),
            root=self.tmp,
        )
        self.assertEqual(payload["source"], agent_runtime.SOURCE_REPO)
        self.assertEqual(payload["bin"], str(self.repo.root / "bin" / "pi"))
        self.assertEqual(payload["version"], PI_VERSION)
        self.assertEqual(
            payload["manifest_sha256"],
            agent_runtime.sha256_file(self.repo.manifest_path()),
        )

    def test_not_managed_path(self) -> None:
        payload = agent_runtime.runtime_fingerprint(
            agent_runtime.RuntimeSelection(bin="/usr/bin/pi", source=agent_runtime.SOURCE_PATH),
            bin_path="/usr/bin/pi",
            version=PI_VERSION,
            environment={},
            root=self.tmp,
        )
        self.assertEqual(payload["source"], agent_runtime.SOURCE_PATH)
        self.assertIsNone(payload["manifest_sha256"])

    def test_managed_manifest_missing(self) -> None:
        self.repo.manifest_path().unlink()
        payload = agent_runtime.runtime_fingerprint(
            self._selection(),
            bin_path=str(self.repo.root / "bin" / "pi"),
            version=PI_VERSION,
            environment=self.repo.environment(runtime="bin/pi"),
            root=self.tmp,
        )
        self.assertIsNone(payload["manifest_sha256"])


# --------------------------------------------------------------------------- #
# F. RPC 冒烟（mock subprocess）
# --------------------------------------------------------------------------- #


def _response(command: str, *, success: bool = True, data: object = None) -> dict:
    return {"type": "response", "command": command, "success": success, "data": data or {}}


def _state_response(model: str = "~deepseek/deepseek-flash-latest") -> dict:
    return _response("get_state", data={"model": {"id": model}})


def _commands_response(commands: list[str]) -> dict:
    return _response(
        "get_commands", data={"commands": [{"name": name} for name in commands]}
    )


def _stdout(*objects: object) -> str:
    return "\n".join(json.dumps(obj) for obj in objects) + "\n"


class RpcSmokeTests(unittest.TestCase):
    def _run(self, stdout: str = "", stderr: str = "", code: int = 0, **kwargs):
        proc = mock.Mock(returncode=code, stdout=stdout, stderr=stderr)
        with mock.patch.object(subprocess, "run", return_value=proc):
            return agent_runtime.rpc_smoke(
                Path("/tmp/pi"), [Path("/tmp/ext.js")], **kwargs
            )

    def test_success(self) -> None:
        result = self._run(
            stdout=_stdout(_state_response(), _commands_response(SMOKE_COMMANDS))
        )
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["missing_commands"], [])
        self.assertEqual(result["commands"], sorted(SMOKE_COMMANDS))

    def test_missing_command(self) -> None:
        result = self._run(
            stdout=_stdout(_state_response(), _commands_response(SMOKE_COMMANDS[:-1]))
        )
        self.assertFalse(result["ok"])
        self.assertIn(SMOKE_COMMANDS[-1], result["missing_commands"])

    def test_extension_error(self) -> None:
        result = self._run(
            stdout=_stdout(
                _state_response(),
                _commands_response(SMOKE_COMMANDS),
                {"type": "extension_error", "success": False},
            )
        )
        self.assertFalse(result["ok"])
        self.assertTrue(result["extension_error_events"])

    def test_bad_stdout_lines(self) -> None:
        result = self._run(
            stdout="not json\n" + _stdout(_state_response(), _commands_response(SMOKE_COMMANDS))
        )
        self.assertFalse(result["ok"])
        self.assertTrue(result["stdout_bad_lines"])

    def test_timeout(self) -> None:
        with mock.patch.object(
            subprocess, "run", side_effect=subprocess.TimeoutExpired(cmd="pi", timeout=1)
        ):
            result = agent_runtime.rpc_smoke(Path("/tmp/pi"), [Path("/tmp/ext.js")])
        self.assertFalse(result["ok"])
        self.assertTrue(result["timed_out"])

    def test_oserror(self) -> None:
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("missing")):
            result = agent_runtime.rpc_smoke(Path("/tmp/pi"), [Path("/tmp/ext.js")])
        self.assertFalse(result["ok"])
        self.assertIn("FileNotFoundError", str(result["error"]))

    def test_stderr_extension_hits(self) -> None:
        result = self._run(
            stdout=_stdout(_state_response(), _commands_response(SMOKE_COMMANDS)),
            stderr="Failed to load extension 'x'\n",
        )
        self.assertFalse(result["ok"])
        self.assertTrue(result["stderr_extension_hits"])


# --------------------------------------------------------------------------- #
# G. CLI
# --------------------------------------------------------------------------- #


class CliTests(FakeRepoTestCase):
    def test_verify_ok(self) -> None:
        code, out, _ = self._run_main(["verify", "--root", str(self.tmp)])
        self.assertEqual(code, 0, out)
        payload = json.loads(out)
        self.assertTrue(payload["ok"], payload)
        self.assertTrue(payload["runtime_entry_exists"])

    def test_verify_fails_without_entry(self) -> None:
        self.repo.remove("runtime/dist/bundle/cli.js")
        code, out, _ = self._run_main(["verify", "--root", str(self.tmp)])
        self.assertEqual(code, 1, out)
        payload = json.loads(out)
        self.assertFalse(payload["ok"])
        self.assertTrue(any("runtime-entry-missing" in e for e in payload["errors"]))

    def test_fingerprint_ok(self) -> None:
        code, out, _ = self._run_main(
            ["fingerprint", "--root", str(self.tmp), "--pi-bin", str(self.repo.root / "bin" / "pi")]
        )
        self.assertEqual(code, 0, out)
        payload = json.loads(out)
        self.assertTrue(payload["ok"], payload)
        self.assertEqual(payload["source"], agent_runtime.SOURCE_EXPLICIT)

    def test_fingerprint_missing_bin(self) -> None:
        code, out, _ = self._run_main(
            ["fingerprint", "--root", str(self.tmp), "--pi-bin", str(self.tmp / "missing")]
        )
        self.assertEqual(code, 1, out)
        payload = json.loads(out)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], agent_runtime.ERROR_BIN_MISSING)

    def test_smoke_requires_ext(self) -> None:
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                agent_runtime.main(["smoke", "--pi-bin", str(self.repo.root / "bin" / "pi")])

    def test_smoke_ok(self) -> None:
        with mock.patch.object(
            agent_runtime, "rpc_smoke", return_value={"ok": True, "commands": SMOKE_COMMANDS}
        ):
            code, out, _ = self._run_main(
                [
                    "smoke",
                    "--pi-bin",
                    str(self.repo.root / "bin" / "pi"),
                    "-e",
                    str(self.repo.root / "agent" / "extensions" / "web-search" / "index.ts"),
                ]
            )
        self.assertEqual(code, 0, out)
        self.assertTrue(json.loads(out)["ok"])


# --------------------------------------------------------------------------- #
# H. 真实 vendor 冒烟（无 vendor / 无 Node 时 skip）
# --------------------------------------------------------------------------- #


class RealVendorSmokeTests(unittest.TestCase):
    @unittest.skipUnless((ROOT / "agent").is_dir(), "agent/ vendor not present")
    def test_manifest_verifies_real_tree(self) -> None:
        ok, errors = agent_runtime.verify_manifest(
            ROOT / "agent", ROOT / "agent" / "MANIFEST.sha256"
        )
        self.assertTrue(ok, errors[:10])

    @unittest.skipUnless(
        NODE and (ROOT / "bin" / "pi").is_file(), "node or bin/pi not present"
    )
    def test_bin_version(self) -> None:
        proc = subprocess.run(
            [str(ROOT / "bin" / "pi"), "--version"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), PI_VERSION)

    @unittest.skipUnless(
        NODE and (ROOT / "bin" / "pi").is_file() and (ROOT / "agent" / "extensions" / "web-search").is_dir(),
        "node or vendored extensions not present",
    )
    def test_rpc_smoke_loads_extensions(self) -> None:
        result = agent_runtime.rpc_smoke(
            ROOT / "bin" / "pi",
            [
                ROOT / "agent" / "extensions" / "web-search" / "index.ts",
                ROOT / "agent" / "extensions" / "image-gen" / "dist" / "index.js",
            ],
            timeout=60,
        )
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["missing_commands"], [])
        self.assertEqual(result["extension_error_events"], [])


if __name__ == "__main__":
    unittest.main()
