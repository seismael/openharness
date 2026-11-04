#!/usr/bin/env python3
"""Conformance for RFC-0018: the guard behaves, and the policy is deployed."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, TOOLS / filename)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(TOOLS))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(TOOLS))
    return module


policy = _load("check_mutation_policy_under_test", "check_mutation_policy.py")
installer = _load("install_harness_under_test", "install_harness.py")


class MutationGuardTests(unittest.TestCase):
    def test_resolver_suite_passes_under_node(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not available")
        result = subprocess.run(
            [
                node,
                "--test",
                str(ROOT / "adapters" / "opencode" / "plugins" / "mutation-guard.test.mjs"),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_repository_policy_is_conforming(self):
        self.assertEqual(policy.scan(ROOT), [])

    def test_unqualified_no_reread_rule_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for relative in (
                "harness/policy/mutation-exactness.md",
                "docs/standards/README.md",
                "skills/loop/references/token-economy.md",
                "skills/loop/SKILL.md",
                "skills/audit/SKILL.md",
                "adapters/opencode/plugins/mutation-guard.ts",
                "adapters/opencode/plugins/mutation-guard-core.mjs",
                "docs/standards/rfc-0018-mutation-exactness.md",
            ):
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / relative, root / relative)
            readme = root / "skills" / "loop" / "references" / "token-economy.md"
            readme.write_text(
                readme.read_text(encoding="utf-8") + "\nnever read the same file twice\n",
                encoding="utf-8",
            )
            problems = policy.scan(root)
            self.assertTrue(any("unqualified no-re-read" in problem for problem in problems))


class InstallHarnessTests(unittest.TestCase):
    def test_deploy_then_check_is_clean_and_detects_drift(self):
        with tempfile.TemporaryDirectory() as name:
            home = Path(name)
            self.assertEqual(installer.deploy(home), [])
            self.assertEqual(installer.deploy(home, check=True), [])
            target = home / ".config" / "opencode" / "AGENTS.md"
            original = target.read_text(encoding="utf-8")
            target.write_text(
                original.replace("Mutation Exactness Policy", "Edited Policy"),
                encoding="utf-8",
            )
            problems = installer.deploy(home, check=True)
            self.assertTrue(any("managed block" in problem for problem in problems), problems)

    def test_managed_block_replaces_previous_region(self):
        block = installer.managed_block()
        existing = f"# Title\n{installer.BEGIN}\nold\n{installer.END}\ntail\n"
        merged = installer.apply_managed_block(existing, block)
        self.assertEqual(merged.count(installer.BEGIN), 1)
        self.assertIn("Normative rules", merged)
        self.assertTrue(merged.startswith("# Title"))
        self.assertTrue(merged.endswith("tail\n"))

    def test_project_deployment_copies_guard(self):
        with tempfile.TemporaryDirectory() as name:
            home = Path(name) / "home"
            project = Path(name) / "project"
            self.assertEqual(installer.deploy(home, project), [])
            self.assertTrue((project / ".opencode" / "plugins" / "mutation-guard.ts").is_file())
            self.assertTrue((project / "AGENTS.md").is_file())


if __name__ == "__main__":
    unittest.main()
