# ruff: noqa: E402
"""The MCP surface must report what it can and cannot verify."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
SCRIPTS = ROOT / "skills" / "loop" / "scripts"
for _p in (TOOLS, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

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
            self.assertEqual(initialized["result"]["serverInfo"]["name"], "openharness-mcp")
            self.assertEqual(initialized["result"]["serverInfo"]["version"], "0.2.0")
            listed = self.request("tools/list", root)
            names = {tool["name"] for tool in listed["result"]["tools"]}
            self.assertEqual(
                names,
                {"loop_status", "loop_step", "loop_journal", "loop_verify", "loop_packet"},
            )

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

    def test_loop_status_reads_init_project_state(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mcp_") as temporary:
            root = Path(temporary)
            from init_loop import init_project

            self.assertEqual(init_project(root, target="optimize test"), 0)
            response = self.request("tools/call", root, name="loop_status", arguments={})
            result = json.loads(response["result"]["content"][0]["text"])
            self.assertEqual(result["status"], "ACTIVE")
            self.assertEqual(result["iteration"], 0)
            self.assertIn("id", result["champion"])
            self.assertEqual(result["active_front"], "orient")
            self.assertIn("coverage_summary", result)
            self.assertIn("active_packet", result)
            self.assertIn("model_routing", result)

            pkt_resp = self.request(
                "tools/call", root, name="loop_packet", arguments={"action": "status"}
            )
            pkt_data = json.loads(pkt_resp["result"]["content"][0]["text"])
            self.assertEqual(pkt_data["schema"], "loop.packet.v1")

            # Verify 2500-byte cap on oversized journal entries
            journal = root / ".agents" / "loop" / "journal.jsonl"
            journal.write_text(
                "\n".join(json.dumps({"step": i, "blob": "x" * 400}) for i in range(20)) + "\n",
                encoding="utf-8",
            )
            j_resp = self.request("tools/call", root, name="loop_journal", arguments={"limit": 20})
            j_text = j_resp["result"]["content"][0]["text"]
            self.assertLessEqual(len(j_text.encode("utf-8")), 2500)

    def test_loop_verify_does_not_claim_verification(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mcp_") as temporary:
            root = Path(temporary)
            knowledge = root / ".agents" / "knowledge"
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
            bad_args = self.request("tools/call", root, name="loop_status", arguments="not-a-dict")
            self.assertEqual(bad_args["error"]["code"], -32602)

    def test_bounded_json_always_valid_utf8_json(self):
        huge = {"status": "ACTIVE", "blob": "é" * 3000}
        rendered = mcp_server._bounded_json(huge)
        self.assertLessEqual(len(rendered.encode("utf-8")), 2500)
        parsed = json.loads(rendered)
        self.assertTrue(parsed["truncated"])

    def test_mcp_initialize_list_step_journal_and_packet_branches(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mcp_full_") as temporary:
            root = Path(temporary)
            init_resp = self.request("initialize", root)
            self.assertEqual(init_resp["result"]["serverInfo"]["name"], "openharness-mcp")
            list_resp = self.request("tools/list", root)
            names = {t["name"] for t in list_resp["result"]["tools"]}
            self.assertIn("loop_packet", names)

            # Empty loop_step & loop_journal before init
            step_empty = json.loads(
                self.request("tools/call", root, name="loop_step", arguments={})["result"][
                    "content"
                ][0]["text"]
            )
            self.assertTrue(step_empty["queue_empty"])
            j_empty = json.loads(
                self.request("tools/call", root, name="loop_journal", arguments={"limit": 5})[
                    "result"
                ]["content"][0]["text"]
            )
            self.assertEqual(j_empty["entries"], [])
            j_bad = json.loads(
                self.request("tools/call", root, name="loop_journal", arguments={"limit": 0})[
                    "result"
                ]["content"][0]["text"]
            )
            self.assertIn("error", j_bad)

            # Initialized workspace: loop_step + loop_packet dry_run
            from skills.loop.scripts.init_loop import init_project

            init_project(root, target="MCP branch coverage test")
            step_ok = json.loads(
                self.request("tools/call", root, name="loop_step", arguments={})["result"][
                    "content"
                ][0]["text"]
            )
            self.assertFalse(step_ok["queue_empty"])
            pkt_dry = json.loads(
                self.request(
                    "tools/call", root, name="loop_packet", arguments={"action": "dry_run"}
                )["result"]["content"][0]["text"]
            )
            self.assertIn("status", pkt_dry)


if __name__ == "__main__":
    unittest.main()
