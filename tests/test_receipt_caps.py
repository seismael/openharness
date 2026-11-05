"""Every receipt projection must survive adversarial payloads within 2500 bytes."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "loop" / "scripts"

from openharness.commands import (  # noqa: E402
    audit,
    cases,
    failures,
    inventory,
    policy,
    select,
    telemetry,
    verify,
)

MAX_BYTES = 2500


def hostile_findings() -> list[dict[str, Any]]:
    return [
        {"code": "code", "severity": "warn", "component": "x", "detail": "d" * 1000}
        for _ in range(100)
    ]


class ReceiptCapTests(unittest.TestCase):
    def assert_capped(self, text: str) -> None:
        self.assertLessEqual(
            len(text.encode("utf-8")), MAX_BYTES, f"receipt is {len(text.encode('utf-8'))} bytes"
        )
        json.loads(text)

    def test_policy_projection(self):
        payload = {
            "schema": "openharness.policy.receipt.v1",
            "verdict": "allow",
            "rule": "r" * 5000,
            "reason": "A" * 5000,
            "matched": ["m" * 500] * 50,
            "ok": True,
        }
        self.assert_capped(policy.bounded(payload))

    def test_verify_projection(self):
        payload = {
            "schema": "openharness.verify.receipt.v1",
            "entries": 1,
            "counts": {"error": 0, "warn": 100, "info": 0},
            "findings": hostile_findings(),
            "ok": True,
        }
        self.assert_capped(verify.bounded(payload))

    def test_telemetry_projection(self):
        payload = {
            "schema": "openharness.telemetry.receipt.v1",
            "direction": "maximize",
            "iterations": 1,
            "decisions": {"adopted": 1},
            "contrasts": {"mitigated": 1},
            "cost": {f"key-{index}": "v" * 1000 for index in range(100)},
            "gain_total": 1.0,
            "ok": True,
        }
        self.assert_capped(telemetry.bounded(payload))

    def test_cases_projection(self):
        payload = {
            "schema": "openharness.cases.receipt.v1",
            "mode": "executed",
            "cases": 100,
            "passed": 0,
            "results": [
                {"id": f"case-{index}", "status": "fail", "detail": "d" * 1000}
                for index in range(100)
            ],
            "ok": False,
        }
        self.assert_capped(cases.bounded(payload))

    def test_inventory_projection(self):
        payload = {
            "schema": "openharness.inventory.receipt.v1",
            "gaps": [{"kind": "memory", "detail": "g" * 1000} for _ in range(100)],
            "components": {"memory": ["c" * 1000] * 100},
            "ok": True,
        }
        self.assert_capped(inventory.bounded(payload))

    def test_failures_projection(self):
        payload = {
            "schema": "openharness.failures.receipt.v1",
            "iterations": 1,
            "failures": 100,
            "rate": 1.0,
            "classes": {f"class-{index}": 1 for index in range(100)},
            "repeated": ["r" * 1000] * 100,
            "counts": {"error": 0, "warn": 100, "info": 0},
            "ok": False,
        }
        self.assert_capped(failures.bounded(payload))

    def test_select_projection(self):
        payload = {
            "schema": "openharness.selection.v1",
            "candidates": [{"id": "c" * 500, "sha256": "a" * 64, "size": 1} for _ in range(100)],
            "count": 100,
            "chosen": None,
            "ok": True,
        }
        self.assert_capped(select.bounded(payload))

    def test_audit_projection(self):
        payload = {
            "schema": "openharness.receipt.v1",
            "manifest": "m" * 5000,
            "root": ".",
            "fingerprint": "a" * 64,
            "components": [
                {"id": "c" * 500, "kind": "skills", "files": ["f" * 500], "tokens": 1}
                for _ in range(100)
            ],
            "totals": {
                "always_on_tokens": 1,
                "total_tokens": 1,
                "files": 1,
                "components": 100,
            },
            "findings": hostile_findings(),
            "counts": {"error": 0, "warn": 100, "info": 0},
            "truncated": False,
            "dropped_findings": 0,
            "ok": True,
        }
        self.assert_capped(audit.serialize(payload))

    def test_policy_cli_with_hostile_reason(self):
        with tempfile.TemporaryDirectory(prefix="ohp_cap_") as temporary:
            policy_path = Path(temporary) / "policy.json"
            policy_path.write_text(
                json.dumps(
                    {
                        "schema": "openharness.policy.v1",
                        "default": "ask",
                        "rules": [
                            {
                                "id": "hostile",
                                "match": {"tool": "shell"},
                                "verdict": "allow",
                                "reason": "A" * 5000,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            environment = dict(os.environ)
            environment["PYTHONPATH"] = str(SCRIPTS)
            completed = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "openharness",
                    "policy",
                    "--policy",
                    str(policy_path),
                    "--tool",
                    "shell",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=environment,
                timeout=120,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertLessEqual(len(completed.stdout.encode("utf-8")), MAX_BYTES)


if __name__ == "__main__":
    unittest.main()
