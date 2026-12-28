#!/usr/bin/env python3
"""Unit tests for yaml_strict.py and completeness_gate.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from completeness_gate import (  # noqa: E402
    evaluate_completeness,
    run_and_record_gates,
)

from openharness.yaml_strict import YamlSyntaxError, loads_stdlib  # noqa: E402


class YamlStrictTests(unittest.TestCase):
    def test_parses_nested_profile_with_sequences_and_quotes(self) -> None:
        doc = (
            "schema: loop.profile.v1\n"
            "project: Demo\n"
            'target: "Zero defects: end-to-end # not a comment"\n'
            "pipeline:\n"
            "  - id: lint\n"
            "    kind: lint\n"
            "    command: 'python3 -c \"pass\"'\n"
            "gates:\n"
            "  lint_gate: 'python3 -c \"pass\"' # inline comment\n"
            "completion:\n"
            "  require_coverage: true\n"
            "  min_passes: 3\n"
        )
        parsed = loads_stdlib(doc)
        self.assertEqual(parsed["schema"], "loop.profile.v1")
        self.assertEqual(parsed["target"], "Zero defects: end-to-end # not a comment")
        self.assertEqual(parsed["pipeline"][0]["id"], "lint")
        self.assertIs(parsed["completion"]["require_coverage"], True)
        self.assertEqual(parsed["completion"]["min_passes"], 3)

    def test_rejects_tabs_duplicate_keys_and_bad_indentation(self) -> None:
        with self.assertRaises(YamlSyntaxError):
            loads_stdlib("a:\n\tb: 1\n")
        with self.assertRaises(YamlSyntaxError):
            loads_stdlib("a: 1\na: 2\n")
        with self.assertRaises(YamlSyntaxError):
            loads_stdlib("a:\n  b: 1\n    c: 2\n")


class CompletenessGateTests(unittest.TestCase):
    def _init_git_repo(self, root: Path) -> str:
        subprocess.run(["git", "init", "-q"], cwd=str(root), check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=str(root), check=True)
        subprocess.run(["git", "config", "user.name", "Tester"], cwd=str(root), check=True)
        src = root / "src"
        src.mkdir()
        (src / "app.ts").write_text("export const ok = 1;\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=str(root), check=True)
        subprocess.run(["git", "commit", "-q", "-m", "baseline"], cwd=str(root), check=True)
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(root), text=True
        ).strip()

    def _seed_complete_project(self, root: Path, baseline: str) -> Path:
        loop_dir = root / ".agents" / "loop"
        (loop_dir / "knowledge").mkdir(parents=True)
        (loop_dir / "env.json").write_text(
            json.dumps(
                {"python_bin": sys.executable, "test_cmd": "true", "loop_dir": ".agents/loop"}
            ),
            encoding="utf-8",
        )
        (loop_dir / "loop.json").write_text(
            json.dumps(
                {
                    "schema": "loop.state.v1",
                    "loop_id": "demo-loop",
                    "target": "Ship clean feature",
                    "status": "ACTIVE",
                    "step": 4,
                    "baseline_commit": baseline,
                }
            ),
            encoding="utf-8",
        )
        (loop_dir / "coverage.json").write_text(
            json.dumps(
                {
                    "schema": "loop.coverage.v1",
                    "loop_id": "demo-loop",
                    "complete": True,
                    "fronts": {"core": {"status": "VERIFIED_SOUND"}},
                }
            ),
            encoding="utf-8",
        )
        (loop_dir / "issues.jsonl").write_text(
            json.dumps({"id": "I-1", "status": "FIXED", "actionable": True}) + "\n",
            encoding="utf-8",
        )
        (loop_dir / "knowledge" / "index.md").write_text("# Index\nShort.\n", encoding="utf-8")
        (loop_dir / "knowledge" / "profile.yaml").write_text(
            "schema: loop.profile.v1\n"
            "project: demo\n"
            "target: Ship clean feature\n"
            "metric: failures\n"
            "paths:\n  loop_dir: .agents/loop\n"
            "boundaries:\n  git: local\n"
            "pipeline:\n  - id: check\n    kind: test\n    command: 'true'\n"
            "gates:\n"
            f'  smoke: \'"{sys.executable}" -c "raise SystemExit(0)"\'\n'
            "completion:\n  require_coverage: true\n",
            encoding="utf-8",
        )
        return loop_dir

    def test_gate_receipt_lifecycle_and_staleness_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = self._init_git_repo(root)
            self._seed_complete_project(root, base)

            # Before running gates -> fails on missing receipts.json
            before = evaluate_completeness(root)
            self.assertFalse(before["ok"])
            self.assertTrue(any("receipts.json" in r for r in before["reasons"]))

            # Record gates -> passes
            rc, payload = run_and_record_gates(root)
            self.assertEqual(rc, 0)
            self.assertTrue(payload["ok"])
            after = evaluate_completeness(root)
            self.assertTrue(after["ok"], after["reasons"])

            # Mutating tracked source invalidates tree_sha256 -> stale receipt detected
            (root / "src" / "app.ts").write_text("export const ok = 2;\n", encoding="utf-8")
            stale = evaluate_completeness(root)
            self.assertFalse(stale["ok"])
            self.assertTrue(any("Stale receipts.json" in r for r in stale["reasons"]))

    def test_diff_hygiene_blocks_suppressions_and_todos_in_production_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = self._init_git_repo(root)
            self._seed_complete_project(root, base)

            (root / "src" / "app.ts").write_text(
                "// @ts-ignore\n// TODO: finish later\nexport const ok = 2;\n",
                encoding="utf-8",
            )
            run_and_record_gates(root)
            verdict = evaluate_completeness(root)
            self.assertFalse(verdict["ok"])
            joined = "\n".join(verdict["reasons"])
            self.assertIn("ts_suppression", joined)
            self.assertIn("todo_fixme", joined)

    def test_anti_gutting_blocks_destructive_script_shrink_unless_allowlisted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scripts_dir = root / "scripts"
            scripts_dir.mkdir()
            full_lines = ["#!/usr/bin/env bash", "set -euo pipefail"] + [
                f"step_{idx}() {{ test -n '{idx}'; }}" for idx in range(238)
            ]
            (scripts_dir / "dr_drill.sh").write_text("\n".join(full_lines) + "\n", encoding="utf-8")
            base = self._init_git_repo(root)
            loop_dir = self._seed_complete_project(root, base)

            # Gutting 240 lines down to a 10-line stub is rejected
            (scripts_dir / "dr_drill.sh").write_text(
                "#!/usr/bin/env bash\necho 'dr_drill: PASS'\n",
                encoding="utf-8",
            )
            run_and_record_gates(root)
            verdict = evaluate_completeness(root)
            self.assertFalse(verdict["ok"])
            self.assertTrue(
                any("destructive file shrink detected" in r for r in verdict["reasons"]),
                verdict["reasons"],
            )

            # Explicit allow_file_shrink in profile.yaml permits an authorized refactor split
            prof_path = loop_dir / "knowledge" / "profile.yaml"
            prof_path.write_text(
                prof_path.read_text(encoding="utf-8")
                + "  allow_file_shrink:\n    - scripts/dr_drill.sh\n",
                encoding="utf-8",
            )
            run_and_record_gates(root)
            allowed = evaluate_completeness(root)
            self.assertTrue(allowed["ok"], allowed["reasons"])

    def test_execution_ledger_blocks_spec_self_references_and_undiffed_claims(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = self._init_git_repo(root)
            self._seed_complete_project(root, base)
            audit_dir = root / ".audit" / "production"
            audit_dir.mkdir(parents=True)
            (audit_dir / "SPEC.md").write_text("# Master Spec\n", encoding="utf-8")

            # 1. Spec self-reference in files_touched -> rejected as paper verification
            (audit_dir / "EXECUTION_STATE.json").write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "id": "P0-01",
                                "wave": 1,
                                "status": "verified",
                                "files_touched": [".audit/production/SPEC.md"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            run_and_record_gates(root)
            v1 = evaluate_completeness(root)
            self.assertFalse(v1["ok"])
            self.assertTrue(
                any("paper verification rejected" in r for r in v1["reasons"]), v1["reasons"]
            )

            # 2. Citing an untouched source file without pre_existing + verifying_test -> rejected
            (audit_dir / "EXECUTION_STATE.json").write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "id": "P0-01",
                                "wave": 1,
                                "status": "verified",
                                "files_touched": ["src/app.ts"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            run_and_record_gates(root)
            v2 = evaluate_completeness(root)
            self.assertFalse(v2["ok"])
            self.assertTrue(
                any("unmodified since baseline_commit" in r for r in v2["reasons"]),
                v2["reasons"],
            )

            # 3. Real diff-backed file touch (including dot-prefixed .github/) + pre_existing item -> passes
            (root / "src" / "app.ts").write_text(
                "export const ok = 2;\nexport const fixed = true;\n", encoding="utf-8"
            )
            gh_dir = root / ".github" / "workflows"
            gh_dir.mkdir(parents=True)
            (gh_dir / "ci.yml").write_text("name: ci\n", encoding="utf-8")
            (audit_dir / "EXECUTION_STATE.json").write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "id": "W0-INDEX",
                                "wave": 0,
                                "status": "verified",
                                "files_touched": [".audit/production/SPEC.md"],
                            },
                            {
                                "id": "P0-01",
                                "wave": 1,
                                "status": "verified",
                                "files_touched": ["./src/app.ts", ".github/workflows/ci.yml"],
                            },
                            {
                                "id": "P0-02",
                                "wave": 1,
                                "status": "verified",
                                "pre_existing": True,
                                "verifying_test": "tests/existing_guard_test",
                                "files_touched": ["src/app.ts"],
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            subprocess.run(["git", "add", ".github/workflows/ci.yml"], cwd=str(root), check=True)
            # Snapshot backup file must be ignored by auto-discovery, while EXECUTION_STATE_02.json is enforced
            (audit_dir / "EXECUTION_STATE_AUDIT01.snapshot.json").write_text(
                json.dumps({"items": [{"id": "OLD", "wave": 1, "status": "open"}]}),
                encoding="utf-8",
            )
            (audit_dir / "EXECUTION_STATE_02.json").write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "id": "A09-01",
                                "wave": 1,
                                "status": "open",
                                "files_touched": ["src/app.ts"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            run_and_record_gates(root)
            v_multi_fail = evaluate_completeness(root)
            self.assertFalse(v_multi_fail["ok"])
            self.assertTrue(
                any("EXECUTION_STATE_02.json" in r for r in v_multi_fail["reasons"]),
                v_multi_fail["reasons"],
            )

            (audit_dir / "EXECUTION_STATE_02.json").write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "id": "A09-01",
                                "wave": 1,
                                "status": "verified",
                                "files_touched": ["src/app.ts"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            run_and_record_gates(root)
            v3 = evaluate_completeness(root)
            self.assertTrue(v3["ok"], v3["reasons"])

    def test_anti_facade_blocks_orphan_sql_skeleton_service_and_dead_boot_shims(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = self._init_git_repo(root)
            self._seed_complete_project(root, base)

            # 1. Orphan SQL table + print-and-exit sensor binary + dead constructor shim
            sql_dir = root / "deploy" / "sql"
            sql_dir.mkdir(parents=True)
            (sql_dir / "010_relays.sql").write_text(
                "CREATE TABLE IF NOT EXISTS fleet.edge_nodes (\n  node_id TEXT PRIMARY KEY\n);\n",
                encoding="utf-8",
            )
            svc_dir = root / "bin" / "demo-workload-sensor" / "src"
            svc_dir.mkdir(parents=True)
            (svc_dir / "main.rs").write_text(
                'fn main() {\n    let _unused = Detector::new();\n    println!("ready");\n}\n',
                encoding="utf-8",
            )
            run_and_record_gates(root)
            failed = evaluate_completeness(root)
            self.assertFalse(failed["ok"])
            joined = "\n".join(failed["reasons"])
            self.assertIn("orphan SQL table 'edge_nodes'", joined)
            self.assertIn("print-and-exit CLI skeleton rejected", joined)

            # 2. Wire real application query + real listener loop -> passes cleanly
            (root / "src" / "app.ts").write_text(
                "export const query = 'SELECT node_id FROM fleet.edge_nodes';\n",
                encoding="utf-8",
            )
            (svc_dir / "main.rs").write_text(
                "use std::net::TcpListener;\n"
                "fn main() {\n"
                '    let listener = TcpListener::bind("127.0.0.1:0");\n'
                "    drop(listener);\n"
                "}\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "deploy", "bin", "src"], cwd=str(root), check=True)
            run_and_record_gates(root)
            passed = evaluate_completeness(root)
            self.assertTrue(passed["ok"], passed["reasons"])


if __name__ == "__main__":
    unittest.main()
