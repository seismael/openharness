# ruff: noqa: E402
"""Regression tests for the production-hardening pass.

Each case pins a defect that let a gate certify state it did not measure, or
let a deterministic receipt drift outside its contract.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "loop" / "scripts"
TOOLS = ROOT / "tools"
for _extra in (SCRIPTS, TOOLS):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from init_loop import init_project
from mcp_server import get_knowledge_dir, handle_request, tool_loop_journal

from openharness import drift, jsonio, paths
from openharness.commands import cases, inventory, policy
from openharness.commands.report import _junit


def component(identifier: str = "a") -> dict:
    return {
        "id": identifier,
        "kind": "system_prompt",
        "enabled": True,
        "always_on": False,
        "tokens": 10,
        "files": [],
    }


def lock_document() -> dict:
    return {
        "schema": "openharness.lock.v1",
        "manifest": {"name": "x", "root": "."},
        "fingerprint": "a" * 64,
        "budget": {"always_on_tokens": 1, "total_tokens": 10},
        "totals": {"total_tokens": 10},
        "components": [component()],
        "declarations": {},
        "generator": {"name": "openharness", "version": "0.2.0"},
    }


class DriftIntegrityTests(unittest.TestCase):
    def changes_after(self, mutate) -> set[str]:
        locked = lock_document()
        actual = copy.deepcopy(locked)
        mutate(actual)
        return {item["change"] for item in drift.compare(locked, actual)}

    def test_budget_only_change_is_drift(self):
        self.assertIn(
            "budget-changed", self.changes_after(lambda doc: doc["budget"].update(total_tokens=11))
        )

    def test_generator_change_is_not_drift(self):
        self.assertEqual(
            self.changes_after(lambda doc: doc["generator"].update(version="9.9.9")), set()
        )

    def test_manifest_change_is_drift(self):
        self.assertIn(
            "manifest-changed",
            self.changes_after(lambda doc: doc["manifest"].update(name="y")),
        )

    def test_component_flags_are_drift(self):
        self.assertIn(
            "component-flags",
            self.changes_after(lambda doc: doc["components"][0].update(always_on=True)),
        )

    def test_component_records_without_stats_resolves_subdirectory_manifest(self):
        with tempfile.TemporaryDirectory(prefix="ohp_drift_") as temporary:
            root = Path(temporary)
            sub = root / "sub"
            sub.mkdir()
            (sub / "AGENTS.md").write_text("content\n", encoding="utf-8")
            receipt = {
                "manifest": str(sub / "harness.json"),
                "root": ".",
                "components": [
                    {
                        "id": "agents",
                        "kind": "system_prompt",
                        "enabled": True,
                        "always_on": True,
                        "tokens": 1,
                        "files": ["AGENTS.md"],
                    }
                ],
            }
            records = drift.component_records(receipt, stats=None)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["files"][0]["path"], "AGENTS.md")
            self.assertTrue(records[0]["files"][0]["sha256"])


class KnowledgeLayoutTests(unittest.TestCase):
    def test_resolver_prefers_canonical_knowledge_root(self):
        with tempfile.TemporaryDirectory(prefix="ohp_paths_") as temporary:
            root = Path(temporary)
            (root / ".agents" / "knowledge").mkdir(parents=True)
            (root / "docs" / "knowledge").mkdir(parents=True)
            self.assertEqual(paths.resolve_knowledge_dir(root), root / ".agents" / "knowledge")

    def test_resolver_reads_each_legacy_root_in_order(self):
        with tempfile.TemporaryDirectory(prefix="ohp_paths_") as temporary:
            root = Path(temporary)
            for relative in (".agents/loop/knowledge", ".loop/knowledge", "docs/knowledge"):
                (root / relative).mkdir(parents=True)
                self.assertEqual(paths.resolve_knowledge_dir(root), root / relative)
                shutil.rmtree(root / relative)

    def test_resolver_returns_canonical_when_nothing_exists(self):
        with tempfile.TemporaryDirectory(prefix="ohp_paths_") as temporary:
            root = Path(temporary)
            self.assertEqual(paths.resolve_knowledge_dir(root), root / ".agents" / "knowledge")
            self.assertFalse((root / ".agents" / "knowledge").exists())
            created = paths.resolve_knowledge_dir(root, create=True)
            self.assertTrue(created.is_dir())

    def test_init_writes_knowledge_beside_the_state_directory(self):
        with tempfile.TemporaryDirectory(prefix="ohp_init_") as temporary:
            root = Path(temporary)
            self.assertEqual(init_project(root, target="raise the score"), 0)
            self.assertTrue((root / ".agents" / "knowledge" / "profile.yaml").is_file())
            self.assertFalse((root / ".agents" / "loop" / "knowledge").exists())

    def test_init_migrates_legacy_knowledge_directory(self):
        with tempfile.TemporaryDirectory(prefix="ohp_init_") as temporary:
            root = Path(temporary)
            legacy = root / ".agents" / "loop" / "knowledge"
            legacy.mkdir(parents=True)
            (legacy / "index.md").write_text("# Legacy\n", encoding="utf-8")
            self.assertEqual(init_project(root, target="raise the score"), 0)
            migrated = root / ".agents" / "knowledge" / "index.md"
            self.assertTrue(migrated.is_file())
            self.assertFalse(legacy.exists())

    def test_mcp_reads_the_canonical_knowledge_root(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mcp_") as temporary:
            root = Path(temporary)
            canonical = root / ".agents" / "knowledge"
            canonical.mkdir(parents=True)
            self.assertEqual(get_knowledge_dir(root), canonical)

    def test_mcp_reads_legacy_knowledge_when_canonical_is_absent(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mcp_") as temporary:
            root = Path(temporary)
            legacy = root / ".loop" / "knowledge"
            legacy.mkdir(parents=True)
            self.assertEqual(get_knowledge_dir(root), legacy)


class ReceiptHardeningTests(unittest.TestCase):
    def test_non_finite_numbers_are_rejected(self):
        with self.assertRaises(ValueError):
            jsonio.compact({"value": float("nan")})
        with self.assertRaises(ValueError):
            jsonio.spaced({"value": float("inf")})

    def test_error_receipt_is_capped(self):
        text = jsonio.spaced({"schema": "x", "ok": False, "error": "e" * 10000})
        self.assertLessEqual(len(text.encode("utf-8")), jsonio.MAX_BYTES)

    def test_empty_case_selection_does_not_pass(self):
        receipt = cases.execute_cases([], ROOT)
        self.assertEqual(receipt["cases"], 0)
        self.assertFalse(receipt["ok"])

    def test_declared_but_empty_requirements_does_not_pass(self):
        with tempfile.TemporaryDirectory(prefix="ohp_hard_") as temporary:
            root = Path(temporary)
            (root / "AGENTS.md").write_text("instructions\n", encoding="utf-8")
            manifest = {
                "schema": "harness.manifest.v1",
                "name": "fixture",
                "root": ".",
                "components": [
                    {
                        "id": "agents",
                        "kind": "system_prompt",
                        "paths": ["AGENTS.md"],
                    }
                ],
            }
            manifest_path = root / "harness.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            declared = inventory.build(manifest, manifest_path, [], declared=True)
            self.assertFalse(declared["ok"])
            undeclared = inventory.build(manifest, manifest_path, [], declared=False)
            self.assertTrue(undeclared["ok"])

    def test_policy_blocks_case_execution(self):
        with tempfile.TemporaryDirectory(prefix="ohp_hard_") as temporary:
            root = Path(temporary)
            policy_path = root / "policy.json"
            policy_path.write_text(
                json.dumps(
                    {
                        "schema": "openharness.policy.v1",
                        "default": "deny",
                        "rules": [],
                    }
                ),
                encoding="utf-8",
            )
            document = policy.load_policy(policy_path)
            record = cases.evaluate(
                {"id": "blocked", "command": 'python -c "print(1)"'},
                root,
                policy=document,
            )
            self.assertEqual(record["status"], "blocked")
            self.assertIn("policy deny", record["detail"])

    def test_junit_does_not_fail_on_warnings(self):
        report = {
            "audit": {
                "findings": [
                    {"component": "a", "code": "w", "detail": "notice", "severity": "warn"}
                ]
            },
            "inventory": None,
        }
        text = _junit(report)
        self.assertNotIn("<failure", text)
        self.assertIn("<skipped", text)
        self.assertIn('skipped="1"', text)


class NonFiniteInputTests(unittest.TestCase):
    def run_script(self, script: str, *args: str) -> subprocess.CompletedProcess:
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as handle:
            handle.write("{}\n")
            journal = handle.name
        self.addCleanup(Path(journal).unlink)
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / script), *args, "--journal", journal],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )

    def test_verify_rejects_non_finite_tolerance(self):
        result = self.run_script("openharness_verify.py", "--tolerance", "nan")
        self.assertEqual(result.returncode, 2, result.stdout)

    def test_telemetry_rejects_non_finite_tolerance(self):
        result = self.run_script("openharness_telemetry.py", "--tolerance", "inf")
        self.assertEqual(result.returncode, 2, result.stdout)


class DeterminismTests(unittest.TestCase):
    FORBIDDEN = re.compile(
        r"^\s*(?:import|from)\s+"
        r"(?:socket|ssl|http|urllib\.request|urllib\.error|ftplib|smtplib|telnetlib|"
        r"requests|httpx|aiohttp)\b",
        re.MULTILINE,
    )

    def test_deterministic_surfaces_import_no_network_client(self):
        targets = sorted((ROOT / "skills" / "loop" / "scripts" / "openharness").rglob("*.py"))
        targets.append(ROOT / "tools" / "mcp_server.py")
        offenders = [
            str(path.relative_to(ROOT))
            for path in targets
            if self.FORBIDDEN.search(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(offenders, [], "network-capable imports: " + ", ".join(offenders))


class McpHardeningTests(unittest.TestCase):
    def test_invalid_params_returns_jsonrpc_error(self):
        response = handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": []}, ROOT
        )
        self.assertEqual(response["error"]["code"], -32602)

    def test_notification_gets_no_response(self):
        self.assertIsNone(handle_request({"jsonrpc": "2.0", "method": "other/method"}, ROOT))

    def test_journal_limit_is_bounded(self):
        with tempfile.TemporaryDirectory(prefix="ohp_hard_") as temporary:
            root = Path(temporary)
            self.assertIn("error", tool_loop_journal(root, {"limit": 0}))
            self.assertIn("error", tool_loop_journal(root, {"limit": -1}))
            self.assertIn("error", tool_loop_journal(root, {"limit": True}))


class SelfCertificationTests(unittest.TestCase):
    def matched(self, patterns: list[str]) -> set[Path]:
        files: set[Path] = set()
        for pattern in patterns:
            files |= {path.resolve() for path in ROOT.glob(pattern) if path.is_file()}
        return files

    def test_every_runtime_script_is_in_the_manifest(self):
        manifest = json.loads((ROOT / "harness.json").read_text(encoding="utf-8"))
        declared = self.matched([path for part in manifest["components"] for path in part["paths"]])
        runtime = {
            path.resolve()
            for path in ROOT.glob("skills/*/scripts/**/*.py")
            if path.is_file()
            and not path.name.startswith("test_")
            and "__pycache__" not in path.parts
        }
        self.assertLessEqual(runtime, declared)

    def test_policy_and_action_are_certified(self):
        manifest = json.loads((ROOT / "harness.json").read_text(encoding="utf-8"))
        declared = self.matched([path for part in manifest["components"] for path in part["paths"]])
        self.assertIn((ROOT / "harness/policy/mutation-exactness.md").resolve(), declared)
        self.assertIn((ROOT / "action.yml").resolve(), declared)

    def test_loop_adapter_and_skill_metadata_are_certified(self):
        manifest = json.loads((ROOT / "harness.json").read_text(encoding="utf-8"))
        declared = self.matched([path for part in manifest["components"] for path in part["paths"]])
        expected = [
            "adapters/opencode/commands/loop.md",
            "skills/loop/agents/openai.yaml",
            "skills/loop/assets/icon.svg",
            "skills/knowledge/agents/openai.yaml",
            "skills/knowledge/assets/icon.svg",
        ]
        for relative in expected:
            self.assertIn((ROOT / relative).resolve(), declared, relative)


if __name__ == "__main__":
    unittest.main()
