"""In-process regression tests for hardening fixes and bounded projections."""

from __future__ import annotations

import argparse
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from openharness import jsonio, schemas
from openharness.commands import audit, failures, init, lock, plan, select, verify
from skills.loop.scripts.ast_slice import slice_symbol


class HardeningTests(unittest.TestCase):
    def test_audit_serialize_compacts_files_before_dropping_findings(self):
        receipt = {
            "schema": schemas.RECEIPT,
            "manifest": "large",
            "fingerprint": "a" * 64,
            "components": [
                {
                    "id": "scripts",
                    "kind": "scripts",
                    "enabled": True,
                    "always_on": False,
                    "tokens": 1000,
                    "files": [f"scripts/helper_{i:03d}_module.py" for i in range(120)],
                }
            ],
            "totals": {
                "always_on_tokens": 0,
                "total_tokens": 1000,
                "files": 120,
                "components": 1,
            },
            "findings": [
                {
                    "code": "duplication.line",
                    "severity": "warn",
                    "component": "scripts",
                    "detail": "shared line example",
                }
            ],
            "counts": {"error": 0, "warn": 1, "info": 0},
            "truncated": False,
            "dropped_findings": 0,
            "ok": True,
        }
        original_len = len(receipt["findings"])
        encoded = audit.serialize(receipt)
        self.assertLessEqual(jsonio.byte_size(encoded), jsonio.MAX_BYTES)
        parsed = json.loads(encoded)
        self.assertTrue(parsed["truncated"])
        self.assertEqual(parsed["dropped_findings"], 0)
        self.assertEqual(len(parsed["findings"]), 1)
        self.assertEqual(parsed["components"][0]["file_count"], 120)
        self.assertEqual(len(receipt["findings"]), original_len)

    def test_lock_progressive_reducers_preserve_identity(self):
        payload = {
            "schema": schemas.LOCK_RECEIPT,
            "ok": False,
            "match": False,
            "drift": 24,
            "fingerprint": "b" * 64,
            "changes": [
                {
                    "change": "modified",
                    "component": "scripts",
                    "path": f"very/long/nested/path/component_{i:02d}/file.py",
                    "tokens_before": 10,
                    "tokens_after": 20,
                }
                for i in range(24)
            ],
            "component_ids": [f"comp-{i}" for i in range(40)],
        }
        encoded = jsonio.bounded(
            payload,
            (lock._drop_component_ids, lock._trim_changes, lock._drop_changes),
        )
        self.assertLessEqual(jsonio.byte_size(encoded), jsonio.MAX_BYTES)
        parsed = json.loads(encoded)
        self.assertEqual(parsed["fingerprint"], "b" * 64)
        self.assertEqual(parsed["drift"], 24)
        self.assertTrue(parsed["truncated"])

    def test_plan_format_text_bounds_large_drift(self):
        changes = [
            {
                "change": "added",
                "component": "skills",
                "path": f"skills/extra_component_with_long_name_{i:03d}/SKILL.md",
                "tokens_before": None,
                "tokens_after": 100,
            }
            for i in range(80)
        ]
        state = {"fingerprint_before": "a" * 64, "fingerprint_after": "b" * 64}
        rendered = plan.format_text("big", "harness.lock", state, changes)
        self.assertLessEqual(jsonio.byte_size(rendered), jsonio.MAX_BYTES)
        self.assertIn("more change(s) truncated", rendered)
        self.assertIn("drift: 80 change(s)", rendered)

    def test_verify_delta_verdict_and_bounded_immutability(self):
        self.assertIsNone(verify.delta_verdict(False, True, "maximize", 0.0))
        self.assertIsNone(verify.delta_verdict(0, True, "maximize", 0.0))
        findings = [
            {"code": "x", "severity": "error", "iteration": i, "detail": "d" * 300}
            for i in range(15)
        ]
        payload = {
            "schema": schemas.VERIFY,
            "entries": 15,
            "findings": findings,
            "counts": {"error": 15, "warn": 0, "info": 0},
            "truncated": False,
            "dropped_findings": 0,
            "ok": False,
        }
        encoded = verify.bounded(payload)
        self.assertLessEqual(jsonio.byte_size(encoded), jsonio.MAX_BYTES)
        self.assertEqual(len(findings), 15)

    def test_failures_excludes_boolean_iteration(self):
        result = failures.classify(
            [
                {"iteration": True, "failure": {"class": "tool-misuse"}},
                {"iteration": 1, "failure": {"class": "tool-misuse"}},
            ]
        )
        self.assertEqual(result["iterations"], 1)
        self.assertEqual(result["failures"], 2)

    def test_select_unseal_handles_corrupt_and_non_dict_seal(self):
        with tempfile.TemporaryDirectory(prefix="ohp_sel_") as tmp:
            root = Path(tmp)
            mapping = root / "mapping.json"
            mapping.write_text("{corrupt", encoding="utf-8")
            args = argparse.Namespace(
                candidates=str(root),
                choose=None,
                reason="",
                unseal=True,
                allow_unprobed=False,
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = select.run(args)
            self.assertEqual(rc, 2)
            self.assertIn("not valid JSON", buf.getvalue())

            mapping.write_text('["not", "a", "dict"]', encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = select.run(args)
            self.assertEqual(rc, 2)
            self.assertIn("invalid seal", buf.getvalue())

    def test_init_discovers_adapter_opencode_paths(self):
        with tempfile.TemporaryDirectory(prefix="ohp_init_adapter_") as tmp:
            root = Path(tmp)
            cmd = root / "adapters" / "opencode" / "commands" / "oh.md"
            agt = root / "adapters" / "opencode" / "agents" / "ed.md"
            cmd.parent.mkdir(parents=True)
            agt.parent.mkdir(parents=True)
            cmd.write_text("---\ndescription: cmd\n---\nBody\n", encoding="utf-8")
            agt.write_text("---\nmode: subagent\n---\nBody\n", encoding="utf-8")
            components = init.discover(root)
            ids = {item["id"] for item in components}
            self.assertIn("commands", ids)
            self.assertIn("subagents", ids)

    def test_ast_slice_does_not_regex_match_comments_in_valid_python(self):
        with tempfile.TemporaryDirectory(prefix="ohp_slice_") as tmp:
            py_file = Path(tmp) / "mod.py"
            py_file.write_text(
                "# def phantom_symbol(): pass\ndef real_symbol():\n    return 42\n",
                encoding="utf-8",
            )
            res = slice_symbol(py_file, "phantom_symbol")
            self.assertIn("error", res)


if __name__ == "__main__":
    unittest.main()
