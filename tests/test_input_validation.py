"""Invalid declarations, escaping paths, and unwritable outputs must not crash."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "loop" / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "harness"

sys.path.insert(0, str(SCRIPTS))

from openharness.commands.verify import delta_verdict  # noqa: E402
from openharness.manifest import load_manifest  # noqa: E402


def invoke(argv: list[str], workdir: Path) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(SCRIPTS), environment.get("PYTHONPATH", "")])
    )
    return subprocess.run(
        [sys.executable, "-B", "-m", "openharness", *argv],
        cwd=str(workdir),
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )


def write_manifest(path: Path, **overrides: object) -> Path:
    document = {
        "schema": "harness.manifest.v1",
        "name": "fixture",
        "root": ".",
        "components": [{"id": "agents", "kind": "system_prompt", "paths": ["AGENTS.md"]}],
    }
    document.update(overrides)
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


class ManifestValidationTests(unittest.TestCase):
    def test_absolute_path_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="ohp_manifest_") as temporary:
            manifest = write_manifest(
                Path(temporary) / "harness.json",
                components=[{"id": "agents", "kind": "system_prompt", "paths": ["/tmp/*"]}],
            )
            loaded, error = load_manifest(manifest)
            self.assertIsNone(loaded)
            self.assertIn("relative", error or "")

    def test_parent_path_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="ohp_manifest_") as temporary:
            manifest = write_manifest(
                Path(temporary) / "harness.json",
                components=[{"id": "agents", "kind": "system_prompt", "paths": ["../secret/*"]}],
            )
            loaded, error = load_manifest(manifest)
            self.assertIsNone(loaded)
            self.assertIn("relative", error or "")

    def test_absolute_root_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="ohp_manifest_") as temporary:
            manifest = write_manifest(Path(temporary) / "harness.json", root="/tmp")
            loaded, error = load_manifest(manifest)
            self.assertIsNone(loaded)
            self.assertIn("root", error or "")

    def test_cli_reports_usage_without_traceback(self):
        with tempfile.TemporaryDirectory(prefix="ohp_manifest_") as temporary:
            manifest = write_manifest(
                Path(temporary) / "harness.json",
                components=[{"id": "agents", "kind": "system_prompt", "paths": ["../secret/*"]}],
            )
            completed = invoke(["audit", "--manifest", str(manifest)], Path(temporary))
            self.assertEqual(completed.returncode, 2)
            self.assertNotIn("Traceback (most recent call last)", completed.stderr)
            self.assertFalse(json.loads(completed.stdout)["ok"])

    def test_escaping_markdown_link_is_reported(self):
        with tempfile.TemporaryDirectory(prefix="ohp_link_") as temporary:
            directory = Path(temporary)
            (directory / "AGENTS.md").write_text("[x](../../outside.md)\n", encoding="utf-8")
            write_manifest(directory / "harness.json")
            completed = invoke(["audit", "--manifest", "harness.json"], directory)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            receipt = json.loads(completed.stdout)
            self.assertIn("link.outside", {item["code"] for item in receipt["findings"]})


class CommandErrorTests(unittest.TestCase):
    def copy_fixture(self, temporary: str) -> Path:
        target = Path(temporary) / "harness"
        shutil.copytree(FIXTURE, target)
        return target

    def test_unwritable_case_receipt_returns_usage(self):
        with tempfile.TemporaryDirectory(prefix="ohp_cases_") as temporary:
            workdir = self.copy_fixture(temporary)
            directory = Path(temporary) / "receipt-dir"
            directory.mkdir()
            completed = invoke(
                [
                    "cases",
                    "--cases",
                    "cases-exec.json",
                    "--workdir",
                    ".",
                    "--receipt",
                    str(directory),
                ],
                workdir,
            )
            self.assertEqual(completed.returncode, 2)
            self.assertNotIn("Traceback (most recent call last)", completed.stderr)

    def test_unwritable_report_returns_usage(self):
        with tempfile.TemporaryDirectory(prefix="ohp_report_") as temporary:
            workdir = self.copy_fixture(temporary)
            directory = Path(temporary) / "report-dir"
            directory.mkdir()
            completed = invoke(
                [
                    "report",
                    "--manifest",
                    "harness.json",
                    "--format",
                    "markdown",
                    "--output",
                    str(directory),
                ],
                workdir,
            )
            self.assertEqual(completed.returncode, 2)
            self.assertNotIn("Traceback (most recent call last)", completed.stderr)

    def test_malformed_lock_returns_usage(self):
        with tempfile.TemporaryDirectory(prefix="ohp_lock_") as temporary:
            workdir = self.copy_fixture(temporary)
            bad_lock = workdir / "bad.lock"
            bad_lock.write_text(
                json.dumps(
                    {
                        "schema": "openharness.lock.v1",
                        "fingerprint": "a" * 64,
                        "components": "not-an-array",
                        "declarations": {},
                    }
                ),
                encoding="utf-8",
            )
            completed = invoke(
                ["plan", "--check", "--manifest", "harness.json", "--lock", "bad.lock"],
                workdir,
            )
            self.assertEqual(completed.returncode, 2)
            self.assertNotIn("Traceback (most recent call last)", completed.stderr)


class SelectGateTests(unittest.TestCase):
    def test_only_the_chosen_candidate_needs_a_receipt(self):
        with tempfile.TemporaryDirectory(prefix="ohp_select_") as temporary:
            candidates = Path(temporary) / "candidates"
            candidates.mkdir()
            (candidates / "alpha.txt").write_text("alpha\n", encoding="utf-8")
            (candidates / "bravo.txt").write_text("bravo\n", encoding="utf-8")

            created = invoke(["select", "--candidates", str(candidates)], Path(temporary))
            self.assertEqual(created.returncode, 0, created.stderr)
            mapping = json.loads((candidates / "mapping.json").read_text(encoding="utf-8"))
            chosen = sorted(mapping)[0]
            (candidates / f"{mapping[chosen]}.receipt.json").write_text("{}\n", encoding="utf-8")

            completed = invoke(
                [
                    "select",
                    "--candidates",
                    str(candidates),
                    "--choose",
                    chosen,
                    "--reason",
                    "observed",
                ],
                Path(temporary),
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            selection = json.loads((candidates / "selection.json").read_text(encoding="utf-8"))
            self.assertFalse(selection["unproven"])


class VerifyTypeTests(unittest.TestCase):
    def test_boolean_metric_is_not_numeric(self):
        self.assertIsNone(delta_verdict(True, 2, "maximize", 0.0))
        self.assertIsNone(delta_verdict(1, False, "maximize", 0.0))


class PolicyCaseTests(unittest.TestCase):
    def test_glob_matching_is_case_sensitive(self):
        with tempfile.TemporaryDirectory(prefix="ohp_policy_") as temporary:
            policy = Path(temporary) / "policy.json"
            policy.write_text(
                json.dumps(
                    {
                        "schema": "openharness.policy.v1",
                        "default": "ask",
                        "rules": [
                            {
                                "id": "upper",
                                "match": {"path_glob": "SRC/**"},
                                "verdict": "allow",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            completed = invoke(
                ["policy", "--policy", str(policy), "--path", "src/tool.py"],
                Path(temporary),
            )
            self.assertEqual(completed.returncode, 3, completed.stderr)
            self.assertEqual(json.loads(completed.stdout)["verdict"], "ask")


if __name__ == "__main__":
    unittest.main()
