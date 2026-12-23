"""Hermetic installer, permission and diagnostic checks."""

import contextlib
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install
from codex_mcp.client import turn_policy
from codex_mcp.telemetry import TelemetryStore


class InstallerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "isolated home 测试"
        self.root.mkdir()
        self.target = self.root / "hagemdex"
        self.entry = None
        self.fail_verify = False
        for mock in (
            patch.object(Path, "home", return_value=self.root),
            patch.object(install, "invoke", side_effect=self.invoke),
        ):
            mock.start()
            self.addCleanup(mock.stop)

    def invoke(self, cmd, **kwargs):
        if cmd[1] != "plugin":
            if self.fail_verify:
                raise install.Failure(4, "check_codex_login")
            self.assertIn("HAGEMDEX_DATA", kwargs["env"])
            self.assertNotIn("hgd_execute_handoff", kwargs["data"])
            return "\n".join(
                json.dumps({"id": i, "result": value})
                for i, value in enumerate(
                    [
                        {"serverInfo": {"name": "hagemdex"}},
                        {"tools": [{"name": "hgd_execute_handoff"}]},
                        {"contents": [{}]},
                        {"structuredContent": {"models": [{"id": "mock"}]}},
                    ]
                )
            )
        action = cmd[2]
        if action == "list":
            return json.dumps([self.entry] if self.entry else [])
        if action == "install":
            import shutil

            shutil.copytree(cmd[3], self.target, dirs_exist_ok=True)
            self.entry = {"name": "hagemdex", "enabled": False, "path": str(self.target)}
        if action in ("enable", "disable"):
            self.entry["enabled"] = action == "enable"
        if action == "uninstall":
            self.entry = None
        return ""

    def test_install_update_rollback_uninstall(self):
        result = {}
        for action in ["install", "install", "verify", "update"]:
            install.deploy(action, "agy", "example", result)
            self.assertTrue(self.entry["enabled"])
        before = (self.target / "mcp_config.json").read_bytes()
        self.fail_verify = True
        with self.assertRaises(install.Failure):
            install.deploy("update", "agy", "broken", result)
        self.assertEqual(result["rollback"], "restored")
        self.assertEqual((self.target / "mcp_config.json").read_bytes(), before)
        install.deploy("uninstall", "agy", "example", result)
        self.assertIsNone(self.entry)

    def test_agent_error_contract(self):
        output = io.StringIO()
        with patch.object(install, "discover", return_value=(None, None)), patch.object(
            install, "capabilities", return_value={"agy": False}
        ), patch.object(sys, "argv", ["install.py", "doctor", "--json"]), contextlib.redirect_stdout(
            output
        ):
            self.assertEqual(install.main(), 2)
        self.assertEqual(json.loads(output.getvalue())["code"], 2)

    def test_policy_mapping(self):
        self.assertEqual(turn_policy("read-only", str(self.root)), {"type": "readOnly"})
        self.assertTrue(turn_policy("workspace-network", str(self.root))["networkAccess"])
        self.assertFalse(turn_policy("workspace-write", str(self.root))["networkAccess"])
        with self.assertRaises(ValueError):
            turn_policy("invalid", str(self.root))

    def test_diagnostics(self):
        log = self.root / "events.jsonl"
        store = TelemetryStore(log)
        for flag in ("0", "1"):
            with patch.dict(os.environ, HAGEMDEX_DIAGNOSTICS=flag):
                call = store.start_call(
                    tool="test",
                    model=None,
                    reasoning_effort=None,
                    sandbox="read-only",
                    cwd=str(self.root),
                    prompt="secret-test-marker",
                )
                store.finish_call(call, status="completed", summary_preview="secret-test-marker")
                self.assertEqual(log.exists(), flag == "1")
        self.assertNotIn("secret-test-marker", log.read_text())
        self.assertNotIn("cwd", json.loads(log.read_text()))
