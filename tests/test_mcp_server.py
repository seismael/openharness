"""JSON-RPC 2.0 and MCP protocol compliance tests for tools/mcp_server.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import mcp_server

ROOT = Path(__file__).resolve().parent.parent


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(prefix="ohp_mcp_")
        self.addCleanup(self.tempdir.cleanup)
        self.root = Path(self.tempdir.name)

    def test_initialize_reports_openharness_identity(self):
        response = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize"}, self.root
        )
        assert response is not None
        self.assertEqual(response["result"]["serverInfo"]["name"], "openharness")
        self.assertEqual(response["id"], 1)

    def test_notifications_return_no_response(self):
        self.assertIsNone(
            mcp_server.handle_request(
                {"jsonrpc": "2.0", "method": "notifications/initialized"}, self.root
            )
        )
        self.assertIsNone(
            mcp_server.handle_request(
                {"jsonrpc": "2.0", "method": "notifications/cancelled"}, self.root
            )
        )

    def test_ping_returns_empty_result(self):
        response = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 7, "method": "ping"}, self.root
        )
        assert response is not None
        self.assertEqual(response["result"], {})
        self.assertEqual(response["id"], 7)

    def test_invalid_request_and_null_arguments_handled(self):
        invalid = mcp_server.handle_request("not-an-object", self.root)  # type: ignore[arg-type]
        assert invalid is not None
        self.assertEqual(invalid["error"]["code"], -32600)

        call = mcp_server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "loop_journal", "arguments": None},
            },
            self.root,
        )
        assert call is not None
        payload = json.loads(call["result"]["content"][0]["text"])
        self.assertEqual(payload["entries"], [])

    def test_journal_limit_clamps_and_rejects_non_int(self):
        journal = self.root / ".agents" / "loop" / "journal.jsonl"
        journal.parent.mkdir(parents=True)
        journal.write_text(
            "\n".join(json.dumps({"iteration": i}) for i in range(1, 6)) + "\n",
            encoding="utf-8",
        )
        zero = mcp_server.tool_loop_journal(self.root, {"limit": 0})
        self.assertEqual(len(zero["entries"]), 1)
        self.assertEqual(zero["entries"][0]["iteration"], 5)

        bad_bool = mcp_server.tool_loop_journal(self.root, {"limit": True})
        self.assertIn("error", bad_bool)

        bad_str = mcp_server.tool_loop_journal(self.root, {"limit": "5"})
        self.assertIn("error", bad_str)

    def test_stdio_emits_parse_error_on_malformed_json(self):
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "tools" / "mcp_server.py")],
            input="{bad json\n"
            + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
            + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 3, "method": "ping"})
            + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["error"]["code"], -32700)
        self.assertEqual(lines[1]["id"], 3)
        self.assertEqual(lines[1]["result"], {})


if __name__ == "__main__":
    unittest.main()
