"""``tools/sync_agent_runtime.py`` 的 manifest 子命令测试（离线、hermetic）。"""

from __future__ import annotations

import importlib.util
import io
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "sync_agent_runtime.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("d32_sync_agent_runtime", TOOL)
    if spec is None or spec.loader is None:  # pragma: no cover - 解释器异常
        raise RuntimeError(f"cannot load {TOOL}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ManifestCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.agent = self.root / "agent"
        files = {
            "runtime/dist/bundle/cli.js": b"cli",
            "extensions/web-search/index.ts": b"web",
            "extensions/image-gen/dist/index.js": b"image",
            "extensions/context-guard/index.ts": b"ctx",
        }
        for rel, data in files.items():
            path = self.agent / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (self.agent / "extensions" / ".DS_Store").write_bytes(b"junk")
        (self.agent / "extensions" / "image-gen.tmp-1").write_bytes(b"junk")
        self.manifest = self.agent / "MANIFEST.sha256"
        self.module = load_tool()

    def run_main(self, *argv: str):
        patches = [
            mock.patch.object(self.module, "AGENT_DIR", self.agent),
            mock.patch.object(self.module, "REPO_ROOT", self.root),
            mock.patch.object(
                self.module,
                "WEB_SEARCH_DEST",
                self.agent / "extensions" / "web-search",
            ),
            mock.patch.object(self.module, "_git_ignored", lambda paths: []),
            mock.patch.object(sys, "argv", ["sync_agent_runtime.py", *argv]),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = self.module.main()
        return rc, out.getvalue(), err.getvalue()

    def test_manifest_subcommand_regenerates(self) -> None:
        rc, out, err = self.run_main("manifest", "--manifest", str(self.manifest))
        self.assertEqual(rc, 0, err)
        text = self.manifest.read_text(encoding="utf-8")
        self.assertIn("extensions/image-gen/dist/index.js", text)
        self.assertIn("extensions/context-guard/index.ts", text)
        self.assertIn("extensions/web-search/index.ts", text)
        self.assertNotIn(".DS_Store", text)
        self.assertNotIn(".tmp-", text)
        self.assertIn("lines=", out)
        self.assertIn("sha256=", out)

    def test_manifest_requires_web_search(self) -> None:
        shutil.rmtree(self.agent / "extensions" / "web-search")
        with self.assertRaises(SystemExit) as caught:
            self.run_main("manifest", "--manifest", str(self.manifest))
        self.assertEqual(caught.exception.code, 1)
        self.assertFalse(self.manifest.exists())


if __name__ == "__main__":
    unittest.main()
