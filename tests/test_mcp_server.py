"""The MCP surface must report what it can and cannot verify."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import mcp_server


class McpServerTests(unittest.TestCase):
    def request(self, method: str, root: Path, **params: object) -> dict:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return mcp_server.handle_request(payload, root)

    def test_initialize_and_tools_list(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mcp_") as temporary:
            root = Path(temporary)
            initialized = self.request("initialize", root)
            self.assertEqual(initialized["result"]["protocolVersion"], "2024-11-05")
            listed = self.request("tools/list", root)
            names = {tool["name"] for tool in listed["result"]["tools"]}
            self.assertEqual(names, {"loop_status", "loop_step", "loop_journal", "loop_verify"})

    def test_loop_status_reads_state(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mcp_") as temporary:
            root = Path(temporary)
            loop = root / ".agents" / "loop"
            loop.mkdir(parents=True)
            (loop / "loop.json").write_text(
                json.dumps({"status": "running", "iteration": 3, "champion": {"id": "a"}}),
                encoding="utf-8",
            )
            response = self.request("tools/call", root, name="loop_status", arguments={})
            result = json.loads(response["result"]["content"][0]["text"])
            self.assertEqual(result["status"], "running")
            self.assertEqual(result["iteration"], 3)

    def test_loop_verify_does_not_claim_verification(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mcp_") as temporary:
            root = Path(temporary)
            knowledge = root / ".agents" / "loop" / "knowledge"
            knowledge.mkdir(parents=True)
            (knowledge / "profile.yaml").write_text("schema: loop.profile.v1\n", encoding="utf-8")
            response = self.request("tools/call", root, name="loop_verify", arguments={})
            result = json.loads(response["result"]["content"][0]["text"])
            self.assertEqual(result["status"], "declared")
            self.assertFalse(result["verified"])

    def test_unknown_tool_and_method(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mcp_") as temporary:
            root = Path(temporary)
            unknown = self.request("tools/call", root, name="nope", arguments={})
            self.assertEqual(unknown["error"]["code"], -32601)
            unsupported = self.request("other/method", root)
            self.assertEqual(unsupported["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
