"""D34：本机凭据存储/注入单元测试（绝不使用真实 ~/.linkcat/credentials.json）。"""

from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pi_factory import credentials

SECRET = "sk-or-test-0123456789abcdef"


class CredentialsStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.path = self.root / ".linkcat" / "credentials.json"

    def save(self, value: str = SECRET, path: Path | None = None):
        return credentials.save(
            credentials.OPENROUTER, value, path=path or self.path
        )

    # -- 基本读写 -------------------------------------------------------------

    def test_save_load_roundtrip_and_permissions(self) -> None:
        result = self.save()
        self.assertFalse(result.rebuilt)
        self.assertTrue(self.path.is_file())
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o700)
        self.assertEqual(credentials.load(self.path), {credentials.OPENROUTER: SECRET})
        self.assertEqual(
            credentials.read_value(credentials.OPENROUTER, self.path), SECRET
        )

    def test_overwrite_and_no_backup(self) -> None:
        self.save(SECRET)
        newer = "sk-or-test-fedcba9876543210"
        self.save(newer)
        self.assertEqual(credentials.load(self.path)[credentials.OPENROUTER], newer)
        backups = [item.name for item in self.path.parent.iterdir() if ".bak" in item.name]
        self.assertEqual(backups, [])

    def test_empty_value_deletes(self) -> None:
        self.save()
        self.assertTrue(self.path.is_file())
        self.save("")
        self.assertFalse(self.path.exists())

    def test_delete_keeps_unknown_keys(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "credentials": {
                        credentials.OPENROUTER: SECRET,
                        "future_credential": "future-value",
                    },
                }
            ),
            encoding="utf-8",
        )
        self.assertTrue(credentials.delete(credentials.OPENROUTER, self.path))
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertNotIn(credentials.OPENROUTER, payload["credentials"])
        self.assertEqual(payload["credentials"]["future_credential"], "future-value")

    def test_delete_corrupt_file_removes_it(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text("not json", encoding="utf-8")
        self.assertTrue(credentials.delete(credentials.OPENROUTER, self.path))
        self.assertFalse(self.path.exists())

    # -- 校验 ---------------------------------------------------------------

    def test_validation_never_echoes_value(self) -> None:
        cases = [
            "short",
            "sk-or-test value",
            "sk-or-test\nvalue",
            "sk-or-" + "x" * (credentials.MAX_SECRET_LENGTH + 1),
        ]
        for value in cases:
            with self.subTest(value=repr(value)):
                with self.assertRaises(credentials.CredentialsError) as caught:
                    self.save(value)
                self.assertNotIn(value, str(caught.exception))
        self.assertFalse(self.path.exists())

    def test_non_openrouter_prefix_only_warns(self) -> None:
        result = self.save("abcdefgh12345678")
        self.assertTrue(result.warnings)
        self.assertIn("sk-or-", " ".join(result.warnings))
        self.assertEqual(
            credentials.load(self.path)[credentials.OPENROUTER], "abcdefgh12345678"
        )

    def test_unknown_name_rejected(self) -> None:
        with self.assertRaises(credentials.CredentialsError):
            credentials.save("not_a_credential", SECRET, path=self.path)
        with self.assertRaises(credentials.CredentialsError):
            credentials.read_value("not_a_credential", self.path)

    # -- 文件异常 -------------------------------------------------------------

    def test_missing_file_is_empty(self) -> None:
        self.assertEqual(credentials.load(self.path), {})
        self.assertFalse(
            credentials.state(
                credentials.OPENROUTER, environ={}, path=self.path
            ).present
        )

    def test_corrupt_file_reports_error_without_value(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text("not json " + SECRET, encoding="utf-8")
        with self.assertRaises(credentials.CredentialsError) as caught:
            credentials.load(self.path)
        self.assertNotIn(SECRET, str(caught.exception))
        state = credentials.state(
            credentials.OPENROUTER, environ={}, path=self.path
        )
        self.assertFalse(state.present)
        self.assertIsNotNone(state.error)
        self.assertNotIn(SECRET, state.error or "")

    def test_save_rebuilds_corrupt_file(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text("not json", encoding="utf-8")
        result = self.save()
        self.assertTrue(result.rebuilt)
        self.assertIn("重建", " ".join(result.warnings))
        self.assertEqual(credentials.load(self.path)[credentials.OPENROUTER], SECRET)

    def test_newer_version_is_refused(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text(
            json.dumps({"version": 2, "credentials": {}}), encoding="utf-8"
        )
        for action in (
            lambda: credentials.load(self.path),
            lambda: self.save(),
            lambda: credentials.delete(credentials.OPENROUTER, self.path),
        ):
            with self.assertRaises(credentials.CredentialsError):
                action()
        self.assertTrue(self.path.is_file())

    def test_symlink_is_refused(self) -> None:
        target = self.root / "target.json"
        target.write_text("{}", encoding="utf-8")
        self.path.parent.mkdir(parents=True)
        self.path.symlink_to(target)
        with self.assertRaises(credentials.CredentialsError):
            credentials.load(self.path)
        with self.assertRaises(credentials.CredentialsError):
            self.save()
        self.assertEqual(target.read_text(encoding="utf-8"), "{}")

    def test_oversized_file_is_refused(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"x" * (credentials.MAX_FILE_BYTES + 1))
        with self.assertRaises(credentials.CredentialsError):
            credentials.load(self.path)

    def test_read_does_not_change_permissions(self) -> None:
        """D33/D34 只读契约：读取路径不得 chmod 凭据文件（写路径才收紧）。"""
        self.save()
        os.chmod(self.path, 0o644)
        credentials.load(self.path)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o644)

    def test_permission_warning_is_reported_without_write(self) -> None:
        self.save()
        os.chmod(self.path, 0o644)
        state = credentials.state(
            credentials.OPENROUTER, environ={}, path=self.path
        )
        self.assertTrue(state.present)
        self.assertIsNotNone(state.warning)
        self.assertIn("权限", state.warning or "")
        self.assertNotIn(SECRET, state.warning or "")
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o644)

    # -- 状态与注入 -----------------------------------------------------------

    def test_state_sources(self) -> None:
        self.assertFalse(
            credentials.state(
                credentials.OPENROUTER, environ={}, path=self.path
            ).present
        )
        self.save()
        stored = credentials.state(
            credentials.OPENROUTER, environ={}, path=self.path
        )
        self.assertTrue(stored.present)
        self.assertEqual(stored.source, "stored")
        env_state = credentials.state(
            credentials.OPENROUTER,
            environ={credentials.ENV_VARS[credentials.OPENROUTER]: "sk-or-env"},
            path=self.path,
        )
        self.assertTrue(env_state.present)
        self.assertEqual(env_state.source, "env")

    def test_apply_fills_missing_only(self) -> None:
        self.save()
        env: dict[str, str] = {}
        result = credentials.apply_to_environ(env, path=self.path)
        self.assertEqual(result.applied, (credentials.OPENROUTER,))
        self.assertEqual(env[credentials.ENV_VARS[credentials.OPENROUTER]], SECRET)

        env2 = {credentials.ENV_VARS[credentials.OPENROUTER]: "sk-or-env-wins"}
        result2 = credentials.apply_to_environ(env2, path=self.path)
        self.assertEqual(result2.applied, ())
        self.assertEqual(
            env2[credentials.ENV_VARS[credentials.OPENROUTER]], "sk-or-env-wins"
        )

    def test_apply_with_env_present_does_not_read_corrupt_file(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text("not json", encoding="utf-8")
        env = {credentials.ENV_VARS[credentials.OPENROUTER]: "sk-or-env"}
        result = credentials.apply_to_environ(env, path=self.path)
        self.assertEqual(result.applied, ())
        self.assertEqual(result.warnings, ())

    def test_apply_with_corrupt_file_warns(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text("not json", encoding="utf-8")
        os.chmod(self.path, 0o600)  # 隔离权限警告，只断言损坏文件警告
        env: dict[str, str] = {}
        result = credentials.apply_to_environ(env, path=self.path)
        self.assertEqual(result.applied, ())
        self.assertEqual(len(result.warnings), 1)
        self.assertNotIn("not json", result.warnings[0])

    # -- 路径 ---------------------------------------------------------------

    def test_default_path_home(self) -> None:
        expected = self.root / ".linkcat" / "credentials.json"
        with mock.patch.dict(
            os.environ, {credentials.ENV_PATH_OVERRIDE: ""}, clear=False
        ):
            self.assertEqual(credentials.default_path(home=self.root), expected)

    def test_path_override_must_be_absolute(self) -> None:
        with mock.patch.dict(
            os.environ,
            {credentials.ENV_PATH_OVERRIDE: "relative/credentials.json"},
            clear=False,
        ):
            with self.assertRaises(credentials.CredentialsError):
                credentials.default_path()

    def test_path_override_is_used(self) -> None:
        explicit = self.root / "explicit.json"
        with mock.patch.dict(
            os.environ, {credentials.ENV_PATH_OVERRIDE: str(explicit)}, clear=False
        ):
            self.assertEqual(credentials.default_path(), explicit)
            credentials.save(credentials.OPENROUTER, SECRET)
        self.assertTrue(explicit.is_file())
        self.assertEqual(credentials.load(explicit)[credentials.OPENROUTER], SECRET)


if __name__ == "__main__":
    unittest.main()
