#!/usr/bin/env python3
"""Comprehensive conformance test suite for Open Harness Protocol (OHP).

Verifies schema contracts, internal skill initialization tools, multi-language
starter templates, polyglot archetypes, deterministic environment manifests,
and AST semantic code extraction under complete isolation.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS_DIR = ROOT / "docs" / "standards" / "schemas"
TEMPLATES_DIR = ROOT / "skills" / "loop" / "assets" / "templates"
SCRIPTS = ROOT / "skills" / "loop" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from skills.knowledge.scripts.validate_knowledge import validate_knowledge_base  # noqa: E402
from skills.loop.scripts.apply_packet import execute_packet  # noqa: E402
from skills.loop.scripts.ast_slice import (  # noqa: E402
    extract_polyglot_symbol,
    extract_python_symbol,
    list_polyglot_symbols,
    list_python_symbols,
    slice_symbol,
)
from skills.loop.scripts.init_loop import init_project  # noqa: E402
from skills.loop.scripts.validate_loop import _load_yaml, validate_loop  # noqa: E402


def _validate_schema(data, schema, is_flat_yaml: bool = False) -> list[str]:
    errors = []
    if not isinstance(data, dict):
        return [f"expected dict, got {type(data)}"]
    for req in schema.get("required", []):
        if req not in data:
            errors.append(f"missing required key: {req}")
    properties = schema.get("properties", {})
    for key, val in data.items():
        if key in properties:
            spec = properties[key]
            if "enum" in spec and val not in spec["enum"]:
                errors.append(f"invalid value for {key}: {val} not in {spec['enum']}")
            if "type" in spec:
                expected_type = spec["type"]
                type_map = {
                    "string": str,
                    "integer": int,
                    "number": (int, float),
                    "object": dict,
                    "array": list,
                    "boolean": bool,
                }
                if is_flat_yaml and (
                    expected_type in ("object", "array")
                    or (
                        isinstance(expected_type, list)
                        and any(t in ("object", "array") for t in expected_type)
                    )
                ):
                    continue
                if isinstance(expected_type, list):
                    valid = any(
                        val is None if t == "null" else isinstance(val, type_map.get(t, object))
                        for t in expected_type
                    )
                    if not valid:
                        errors.append(f"invalid type for {key}: {type(val)} not in {expected_type}")
                elif expected_type == "integer" and (
                    isinstance(val, bool) or not isinstance(val, int)
                ):
                    errors.append(f"invalid type for {key}: expected integer, got {type(val)}")
                elif expected_type in type_map and not isinstance(val, type_map[expected_type]):
                    errors.append(
                        f"invalid type for {key}: expected {expected_type}, got {type(val)}"
                    )
    return errors


class OHPConformanceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="ohp_test_"))

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_json_schemas_validity(self):
        """Verify all normative JSON schemas are valid and parseable."""
        schemas = [
            "profile.schema.json",
            "loop.schema.json",
            "journal.schema.json",
            "coverage.schema.json",
            "openharness.schema.json",
            "cases.schema.json",
            "requirements.schema.json",
            "policy.schema.json",
            "lock.schema.json",
            "context.schema.json",
        ]
        for s_name in schemas:
            schema_file = SCHEMAS_DIR / s_name
            self.assertTrue(schema_file.is_file(), f"Missing schema: {s_name}")
            data = json.loads(schema_file.read_text(encoding="utf-8"))
            self.assertIn("$schema", data)
            self.assertIn("type", data)
            self.assertEqual(data["type"], "object")

    def test_starter_templates_conformance(self):
        """Verify that Python, Rust, Go, and Node starter templates contain all required profile fields."""
        templates = [
            "profile.python.yaml",
            "profile.rust.yaml",
            "profile.go.yaml",
            "profile.node.yaml",
        ]
        required_fields = [
            "schema",
            "project",
            "target",
            "metric",
            "paths",
            "boundaries",
            "pipeline",
            "gates",
            "completion",
        ]
        for t_name in templates:
            t_file = TEMPLATES_DIR / t_name
            self.assertTrue(t_file.is_file(), f"Missing template: {t_name}")
            content = t_file.read_text(encoding="utf-8")
            data = _load_yaml(content)
            for req in required_fields:
                self.assertIn(req, data, f"Template {t_name} missing required field '{req}'")
            self.assertEqual(data["schema"], "loop.profile.v1")
            prof_schema = json.loads(
                (SCHEMAS_DIR / "profile.schema.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                _validate_schema(data, prof_schema, is_flat_yaml=True),
                [],
                f"Template {t_name} failed schema validation",
            )

        # Validate loop.template.json and coverage.template.json
        loop_tpl = json.loads((TEMPLATES_DIR / "loop.template.json").read_text(encoding="utf-8"))
        loop_schema = json.loads((SCHEMAS_DIR / "loop.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(_validate_schema(loop_tpl, loop_schema), [])

        cov_tpl = json.loads((TEMPLATES_DIR / "coverage.template.json").read_text(encoding="utf-8"))
        cov_schema = json.loads((SCHEMAS_DIR / "coverage.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(_validate_schema(cov_tpl, cov_schema), [])

    def test_init_project_and_validate_all_templates(self):
        """Verify init_project scaffolds compliant repositories for all supported language templates."""
        loop_schema = json.loads((SCHEMAS_DIR / "loop.schema.json").read_text(encoding="utf-8"))
        cov_schema = json.loads((SCHEMAS_DIR / "coverage.schema.json").read_text(encoding="utf-8"))
        prof_schema = json.loads((SCHEMAS_DIR / "profile.schema.json").read_text(encoding="utf-8"))

        for tmpl in ["python", "rust", "go", "node"]:
            proj_dir = self.temp_dir / f"proj_{tmpl}"
            proj_dir.mkdir(parents=True)

            rc = init_project(proj_dir, target=f"Optimize {tmpl} service", template=tmpl)
            self.assertEqual(rc, 0)

            # Validate directory structure
            loop_dir = proj_dir / ".agents" / "loop"
            knowledge_dir = proj_dir / ".agents" / "knowledge"
            self.assertTrue(loop_dir.is_dir())
            self.assertTrue((knowledge_dir / "profile.yaml").is_file())
            self.assertTrue((knowledge_dir / "invariants.md").is_file())
            self.assertTrue((loop_dir / "loop.json").is_file())
            self.assertTrue((loop_dir / "coverage.json").is_file())
            self.assertTrue((loop_dir / "plans" / "next_moves.json").is_file())

            # Validate against normative JSON schemas
            loop_data = json.loads((loop_dir / "loop.json").read_text(encoding="utf-8"))
            cov_data = json.loads((loop_dir / "coverage.json").read_text(encoding="utf-8"))
            prof_data = _load_yaml((knowledge_dir / "profile.yaml").read_text(encoding="utf-8"))
            self.assertEqual(_validate_schema(loop_data, loop_schema), [])
            self.assertEqual(_validate_schema(cov_data, cov_schema), [])
            self.assertEqual(_validate_schema(prof_data, prof_schema, is_flat_yaml=True), [])

            # Validate using internal validator
            errors = validate_loop(proj_dir)
            self.assertEqual(errors, [], f"Template {tmpl} produced validation errors: {errors}")

            # Validate knowledge base structure and links
            kb_errors = validate_knowledge_base(knowledge_dir)
            self.assertEqual(kb_errors, [], f"Template {tmpl} knowledge base errors: {kb_errors}")

    def test_polyglot_archetype_deep_conformance(self):
        """Verify 4 distinct polyglot project archetypes initialize with exact target semantics."""
        archetypes = [
            (
                "python",
                "Maximize inference batch throughput (> 1,000 samples/sec)",
                "python_bin",
            ),
            (
                "rust",
                "Eliminate all heap allocations on the hot path (zero alloc)",
                "test_cmd",
            ),
            ("go", "Reduce p99 database query latency under 5ms", "loop_dir"),
            (
                "node",
                "Reduce initial bundle size under 150KB and TTFB under 80ms",
                "scratch_dir",
            ),
        ]

        for tmpl, target_str, check_key in archetypes:
            proj_dir = self.temp_dir / f"archetype_{tmpl}"
            proj_dir.mkdir(parents=True)

            rc = init_project(proj_dir, target=target_str, template=tmpl)
            self.assertEqual(rc, 0)

            loop_dir = proj_dir / ".agents" / "loop"

            # Check env.json
            env_file = loop_dir / "env.json"
            self.assertTrue(env_file.is_file())
            env_data = json.loads(env_file.read_text(encoding="utf-8"))
            self.assertIn(check_key, env_data)
            self.assertEqual(env_data["project_name"], proj_dir.name)
            expected_cmd = {
                "python": "pytest",
                "rust": "cargo test",
                "go": "go test ./...",
                "node": "npm test",
            }[tmpl]
            self.assertEqual(env_data["test_cmd"], expected_cmd)
            self.assertNotIn("\\", env_data["loop_dir"])
            self.assertNotIn("\\", env_data["knowledge_dir"])
            self.assertNotIn("\\", env_data["scratch_dir"])

            # Check loop.json target preservation
            loop_data = json.loads((loop_dir / "loop.json").read_text(encoding="utf-8"))
            self.assertEqual(loop_data["target"], target_str)
            self.assertEqual(loop_data["status"], "ACTIVE")

            # Check profile.yaml target substitution
            profile_content = (proj_dir / ".agents" / "knowledge" / "profile.yaml").read_text(
                encoding="utf-8"
            )
            self.assertIn(target_str, profile_content)

            # Check subagent personas are created in both .agents/subagents/ and .opencode/agent/
            subagents_dir = proj_dir / ".agents" / "subagents"
            self.assertTrue(subagents_dir.is_dir())
            opencode_dir = proj_dir / ".opencode" / "agent"
            self.assertTrue(opencode_dir.is_dir())
            for persona in ["diagnostician", "architect", "verifier", "synthesizer"]:
                self.assertTrue(
                    (opencode_dir / f"{persona}.md").is_file(),
                    f"Missing OpenCode persona: {persona}",
                )
                self.assertTrue(
                    (subagents_dir / f"{persona}.yaml").is_file(),
                    f"Missing subagent persona: {persona}",
                )

    def test_init_host_selection(self):
        """Verify init_project respects --host configuration for personas."""
        # Generic host: only .agents/subagents/, no .opencode or .claude
        proj_gen = self.temp_dir / "proj_generic"
        proj_gen.mkdir(parents=True)
        rc = init_project(proj_gen, target="Generic optimization", host="generic")
        self.assertEqual(rc, 0)
        self.assertTrue((proj_gen / ".agents" / "subagents" / "architect.yaml").is_file())
        self.assertFalse((proj_gen / ".opencode").exists())
        self.assertFalse((proj_gen / ".claude").exists())

        # Claude host: .claude/agents/
        proj_claude = self.temp_dir / "proj_claude"
        proj_claude.mkdir(parents=True)
        rc = init_project(proj_claude, target="Claude optimization", host="claude")
        self.assertEqual(rc, 0)
        self.assertTrue((proj_claude / ".claude" / "agents" / "architect.md").is_file())
        self.assertFalse((proj_claude / ".opencode").exists())

    def test_polyglot_ast_slicing_integration(self):
        """Verify zero-dependency AST semantic slicing across Python, Rust, Go, and TypeScript."""
        # 1. Python Native AST
        py_code = (
            "import os\n\n"
            "class Engine:\n"
            "    def run(self):\n"
            "        pass\n\n"
            "def optimize_hot_path(x: int) -> int:\n"
            "    # Critical loop\n"
            "    y = x * 2\n"
            "    return y + 1\n\n"
            "def secondary():\n"
            "    pass\n"
        )
        res_py = extract_python_symbol(py_code, "engine.py", "optimize_hot_path")
        self.assertIsNotNone(res_py)
        self.assertEqual(res_py["symbol"], "optimize_hot_path")
        self.assertEqual(res_py["kind"], "function")
        self.assertEqual(res_py["start_line"], 7)
        self.assertEqual(res_py["end_line"], 10)
        self.assertIn("return y + 1", res_py["code"])

        # 2. Rust polyglot fallback
        rust_code = (
            "use std::sync::Arc;\n\n"
            "pub fn process_event(event_id: u64) -> Result<(), Error> {\n"
            "    let payload = fetch(event_id)?;\n"
            "    validate(&payload);\n"
            "    Ok(())\n"
            "}\n\n"
            "fn auxiliary() {}\n"
        )
        res_rust = extract_polyglot_symbol(rust_code, "lib.rs", "process_event")
        self.assertIsNotNone(res_rust)
        self.assertEqual(res_rust["symbol"], "process_event")
        self.assertEqual(res_rust["start_line"], 3)
        self.assertEqual(res_rust["end_line"], 7)
        self.assertIn("validate(&payload)", res_rust["code"])

        # 3. Go polyglot fallback
        go_code = (
            "package main\n\n"
            "func RouteQuery(ctx context.Context, q string) (*Result, error) {\n"
            "    resp := execute(q)\n"
            "    return resp, nil\n"
            "}\n"
        )
        res_go = extract_polyglot_symbol(go_code, "main.go", "RouteQuery")
        self.assertIsNotNone(res_go)
        self.assertEqual(res_go["symbol"], "RouteQuery")
        self.assertEqual(res_go["start_line"], 3)
        self.assertEqual(res_go["end_line"], 6)

        # 4. TypeScript/Node polyglot fallback
        ts_code = (
            "import { Request, Response } from 'express';\n\n"
            "export function handleMetrics(req: Request, res: Response) {\n"
            "    const report = buildReport();\n"
            "    res.json(report);\n"
            "}\n"
        )
        res_ts = extract_polyglot_symbol(ts_code, "handler.ts", "handleMetrics")
        self.assertIsNotNone(res_ts)
        self.assertEqual(res_ts["symbol"], "handleMetrics")
        self.assertEqual(res_ts["start_line"], 3)
        self.assertEqual(res_ts["end_line"], 6)

    def test_validate_detects_missing_seam(self):
        """Verify validate_loop reports an error when profile.yaml is missing."""
        loop_dir = self.temp_dir / ".agents" / "loop"
        loop_dir.mkdir(parents=True)
        (loop_dir / "loop.json").write_text('{"target": "t", "status": "ACTIVE"}', encoding="utf-8")
        (loop_dir / "coverage.json").write_text("{}", encoding="utf-8")

        errors = validate_loop(self.temp_dir)
        self.assertTrue(
            any("profile.yaml" in e for e in errors),
            f"Expected missing profile error, got: {errors}",
        )


class HarnessOptimizationConformanceTests(unittest.TestCase):
    """RFC-0009: the audit is deterministic, bounded, and refuses invalid manifests."""

    SCRIPT = ROOT / "skills" / "loop" / "scripts" / "openharness_audit.py"

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="ohp_harness_"))
        self.addCleanup(shutil.rmtree, self.temp_dir, ignore_errors=True)

    def write(self, relative, text):
        path = self.temp_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def manifest(self, components, budget=None):
        payload = {
            "schema": "harness.manifest.v1",
            "name": "conformance",
            "root": ".",
            "components": components,
        }
        if budget is not None:
            payload["budget"] = budget
        return self.write("harness.json", json.dumps(payload))

    def audit(self, path):
        return subprocess.run(
            [sys.executable, "-B", str(self.SCRIPT), "--manifest", str(path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def fixture(self):
        self.write("AGENTS.md", "When building, load the `build` skill.\n")
        self.write(
            "skills/build/SKILL.md",
            "---\nname: build\ndescription: Build things\n---\nBody\n",
        )
        return [
            {
                "id": "prompt",
                "kind": "system_prompt",
                "paths": ["AGENTS.md"],
                "always_on": True,
            },
            {"id": "build", "kind": "skills", "paths": ["skills/*/SKILL.md"]},
        ]

    def test_receipt_satisfies_bounded_projection(self):
        result = self.audit(self.manifest(self.fixture(), {"always_on_tokens": 1000}))
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertLessEqual(len(result.stdout.encode("utf-8")), 2500)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["schema"], "openharness.receipt.v1")
        for key in ("totals", "findings", "counts", "ok", "truncated"):
            self.assertIn(key, receipt)
        self.assertEqual(
            set(receipt["totals"]),
            {"always_on_tokens", "total_tokens", "files", "components"},
        )

    def test_audit_is_byte_identical_across_runs(self):
        path = self.manifest(self.fixture())
        self.assertEqual(self.audit(path).stdout, self.audit(path).stdout)

    def test_invalid_manifest_is_refused_without_receipt(self):
        path = self.manifest(self.fixture())
        path.write_text('{"schema": "harness.manifest.v0", "components": []}', encoding="utf-8")
        result = self.audit(path)
        self.assertEqual(result.returncode, 2)
        payload = json.loads(result.stdout)
        self.assertIn("error", payload)
        self.assertNotIn("totals", payload)

    def test_unreachable_component_is_an_error(self):
        components = self.fixture()
        self.write("AGENTS.md", "When deploying, read the runbook.\n")
        result = self.audit(self.manifest(components))
        self.assertEqual(result.returncode, 1)
        codes = [item["code"] for item in json.loads(result.stdout)["findings"]]
        self.assertIn("reachability.orphan", codes)

    def test_budget_violation_is_an_error(self):
        result = self.audit(self.manifest(self.fixture(), {"always_on_tokens": 1}))
        self.assertEqual(result.returncode, 1)
        codes = [item["code"] for item in json.loads(result.stdout)["findings"]]
        self.assertIn("budget.always_on_exceeded", codes)

    def test_reference_protocol_declares_scope_and_probe_rules(self):
        text = (ROOT / "skills" / "loop" / "references" / "openharness.md").read_text(
            encoding="utf-8"
        )
        for token in ("invariant", "local", "probe", "budget"):
            self.assertIn(token, text.lower())

    def test_opencode_adapter_uses_current_frontmatter(self):
        """V2 rejects the legacy `tools`/`permission` keys; keep the adapter loadable."""
        agent = (ROOT / "adapters" / "opencode" / "agents" / "harness-editor.md").read_text(
            encoding="utf-8"
        )
        command = (ROOT / "adapters" / "opencode" / "commands" / "openharness.md").read_text(
            encoding="utf-8"
        )
        self.assertTrue(agent.startswith("---\n"))
        self.assertIn("mode: subagent", agent)
        self.assertIn("permissions:", agent)
        for legacy in ("\ntools:", "\npermission:", "\ndisable:", "\nmaxSteps:"):
            self.assertNotIn(legacy, agent)
        self.assertIn("description:", command.split("---", 2)[1])
        self.assertNotIn("template:", command.split("---", 2)[1])

    def test_adapter_declares_every_component_kind(self):
        readme = (ROOT / "adapters" / "opencode" / "README.md").read_text(encoding="utf-8")
        for kind in (
            "system_prompt",
            "guardrails",
            "memory",
            "tool_guidance",
            "subagents",
            "skills",
            "scripts",
            "plugins",
        ):
            self.assertIn(f"`{kind}`", readme)


class ProtocolSeriesConformanceTests(unittest.TestCase):
    """RFC-0010 through RFC-0015: every declared mechanism has a contract and an artifact."""

    def read(self, relative):
        return (ROOT / relative).read_text(encoding="utf-8")

    def test_rfc_series_is_complete_and_indexed(self):
        index = self.read("docs/standards/README.md")
        for number in range(1, 19):
            label = f"rfc-{number:04d}"
            self.assertEqual(
                len(list((ROOT / "docs" / "standards").glob(f"{label}-*.md"))),
                1,
                f"missing or duplicated {label}",
            )
            self.assertIn(f"({label}-", index, f"{label} is not indexed")

    def test_journal_schema_declares_iteration_contract(self):
        schema = json.loads(self.read("docs/standards/schemas/journal.schema.json"))
        properties = schema["properties"]
        self.assertIn("preserved", properties["decision"]["enum"])
        self.assertEqual(properties["scope"]["enum"], ["invariant", "local"])
        self.assertEqual(
            properties["contrast"]["enum"],
            ["mitigated", "unchanged", "regressed", "unproven"],
        )
        self.assertEqual(properties["cases"]["type"], "array")
        self.assertEqual(
            set(properties["cost"]["properties"]),
            {"tokens_in", "tokens_out", "tool_calls", "retries", "wall_steps", "usd"},
        )
        self.assertEqual(properties["promote_global"]["type"], "boolean")
        self.assertIn("harness_fingerprint", properties)
        self.assertEqual(len(properties["failure"]["properties"]["class"]["enum"]), 9)

    def test_profile_and_cases_schema_agree_on_the_case_object(self):
        profile = json.loads(self.read("docs/standards/schemas/profile.schema.json"))
        cases = json.loads(self.read("docs/standards/schemas/cases.schema.json"))
        profile_case = profile["properties"]["cases"]["items"]
        standalone = cases["$defs"]["case"]
        self.assertEqual(set(profile_case["properties"]), set(standalone["properties"]))
        self.assertEqual(set(profile_case["required"]), {"id"})
        self.assertEqual(set(standalone["required"]), {"id", "command"})
        self.assertEqual(
            set(standalone["properties"]["expect"]["properties"]),
            {"exit_code", "stdout_contains", "artifact"},
        )
        self.assertFalse(standalone["properties"]["expect"]["additionalProperties"])

    def test_policy_schema_matches_the_evaluator_contract(self):
        schema = json.loads(self.read("docs/standards/schemas/policy.schema.json"))
        script = self.read("skills/loop/scripts/openharness/commands/policy.py")
        ids = self.read("skills/loop/scripts/openharness/schemas.py")
        self.assertEqual(schema["properties"]["schema"]["enum"], ["openharness.policy.v1"])
        self.assertIn('POLICY = "openharness.policy.v1"', ids)
        self.assertIn("CONTRACT = POLICY", script)
        self.assertEqual(schema["properties"]["default"]["default"], "ask")
        match = schema["$defs"]["rule"]["properties"]["match"]
        self.assertEqual(set(match["properties"]), {"tool", "path_glob", "command_regex"})
        self.assertEqual(match["minProperties"], 1)

    def test_every_protocol_script_has_a_regression_suite(self):
        scripts = ROOT / "skills" / "loop" / "scripts"
        for name in (
            "openharness_audit",
            "openharness_verify",
            "openharness_select",
            "openharness_cases",
            "openharness_telemetry",
            "openharness_inventory",
            "openharness_failures",
            "openharness_policy",
        ):
            self.assertTrue((scripts / f"{name}.py").is_file(), f"missing {name}.py")
            suite = scripts / f"test_{name}.py"
            self.assertTrue(suite.is_file(), f"missing test_{name}.py")
            self.assertIn(
                "def test_", suite.read_text(encoding="utf-8"), f"no tests in {suite.name}"
            )

    def test_references_are_linked_from_the_skill(self):
        skill = self.read("skills/loop/SKILL.md")
        for reference in (
            "contrastive-iteration.md",
            "measurement.md",
            "capability-and-failure.md",
            "openharness.md",
        ):
            self.assertTrue(
                (ROOT / "skills" / "loop" / "references" / reference).is_file(),
                f"missing reference {reference}",
            )
            self.assertIn(reference, skill)

    def test_subagent_personas_and_model_routing_contract(self):
        expected_tiers = {
            "architect": "pro",
            "diagnostician": "pro",
            "implementer": "flash",
            "verifier": "flash",
            "researcher": "flash",
            "synthesizer": "flash_lite",
        }
        agents_tpl_dir = ROOT / "skills" / "loop" / "assets" / "templates" / "agents"
        for persona, expected_tier in expected_tiers.items():
            tpl = agents_tpl_dir / f"{persona}.yaml"
            self.assertTrue(tpl.is_file(), f"missing subagent template {persona}.yaml")
            data = _load_yaml(tpl.read_text(encoding="utf-8"))
            self.assertEqual(data["name"], persona)
            self.assertEqual(data["mode"], "subagent")
            self.assertEqual(data["model_tier"], expected_tier)
            self.assertEqual(int(data["max_output_bytes"]), 2500)

        with tempfile.TemporaryDirectory(prefix="ohp_routing_") as tmpdir:
            proj = Path(tmpdir)
            skill_dir = proj / ".agents" / "skills" / "custom-profiler"
            skill_dir.mkdir(parents=True, exist_ok=True)
            (skill_dir / "SKILL.md").write_text(
                "---\nname: custom-profiler\n---\n", encoding="utf-8"
            )
            rc = init_project(proj, template="python", host="all")
            self.assertEqual(rc, 0)
            env_data = json.loads(
                (proj / ".agents" / "loop" / "env.json").read_text(encoding="utf-8")
            )
            self.assertIn("model_routing", env_data)
            for persona, expected_tier in expected_tiers.items():
                self.assertEqual(env_data["model_routing"][persona]["model_tier"], expected_tier)
                self.assertTrue((proj / ".agents" / "subagents" / f"{persona}.yaml").is_file())
                self.assertTrue((proj / ".opencode" / "agents" / f"{persona}.md").is_file())
            self.assertIn("discovered_skills", env_data)
            self.assertEqual(
                env_data["discovered_skills"].get("custom-profiler"),
                ".agents/skills/custom-profiler/SKILL.md",
            )
            self.assertTrue((proj / ".agents" / "loop" / "plans" / "active_packet.json").is_file())
            self.assertEqual(validate_loop(proj), [])

            # Corrupted active_packet.json must be caught by validate_loop
            pkt_path = proj / ".agents" / "loop" / "plans" / "active_packet.json"
            pkt_path.write_text(json.dumps({"schema": "invalid.v99"}), encoding="utf-8")
            errs = validate_loop(proj)
            self.assertTrue(any("invalid schema" in e for e in errs), errs)
            tpl_pkt = ROOT / "skills" / "loop" / "assets" / "templates" / "packet.template.json"
            shutil.copyfile(tpl_pkt, pkt_path)
            self.assertEqual(validate_loop(proj), [])

            # Invalid model_tier or max_output_bytes must be rejected by validate_loop
            bad_agent = proj / ".agents" / "subagents" / "diagnostician.yaml"
            bad_agent.write_text(
                "name: diagnostician\nrole: Bad\nmodel_tier: ultra_xl\nmax_output_bytes: 9000\n",
                encoding="utf-8",
            )
            errs = validate_loop(proj)
            self.assertTrue(any("invalid model_tier" in e for e in errs), errs)
            self.assertTrue(any("max_output_bytes" in e for e in errs), errs)

    def test_ast_slice_methods_polyglot_listing_and_byte_cap(self):
        py_code = "class Engine:\n    def run(self, x: int) -> int:\n        return x + 1\n"
        method_res = extract_python_symbol(py_code, "engine.py", "Engine.run")
        self.assertIsNotNone(method_res)
        self.assertEqual(method_res["kind"], "method")
        self.assertEqual(method_res["symbol"], "Engine.run")
        py_syms = {s["symbol"] for s in list_python_symbols(py_code, "engine.py")}
        self.assertIn("Engine.run", py_syms)

        ts_code = "export function handleMetrics(req) {\n  return 1;\n}\n"
        poly_syms = list_polyglot_symbols(ts_code)
        self.assertEqual(len(poly_syms), 1)
        self.assertEqual(poly_syms[0]["symbol"], "handleMetrics")

        with tempfile.TemporaryDirectory(prefix="ohp_ast_") as tmpdir:
            big_py = Path(tmpdir) / "big.py"
            big_py.write_text(
                "def huge():\n" + "".join(f"    v_{i} = {i}\n" for i in range(200)),
                encoding="utf-8",
            )
            sliced = slice_symbol(big_py, target_symbol="huge", max_bytes=500)
            self.assertTrue(sliced.get("truncated"))
            self.assertLessEqual(len(json.dumps(sliced, indent=2).encode("utf-8")), 500)

    def test_apply_packet_atomic_execution_and_rollback(self):
        with tempfile.TemporaryDirectory(prefix="ohp_pkt_") as tmpdir:
            proj = Path(tmpdir)
            self.assertEqual(init_project(proj, template="python", host="generic"), 0)
            self.assertTrue((proj / ".agents" / "loop" / "scripts" / "apply_packet.py").is_file())
            self.assertTrue((proj / ".agents" / "loop" / "scripts" / "ast_slice.py").is_file())

            src = proj / "calc.py"
            src.write_text("def compute(x):\n    return x + 1\n", encoding="utf-8")
            pkt_path = proj / ".agents" / "loop" / "plans" / "active_packet.json"

            # 1. Valid packet with whitespace-drifted anchor heals and passes verification
            pkt_path.write_text(
                json.dumps(
                    {
                        "schema": "loop.packet.v1",
                        "packet_id": "PKT-TEST-1",
                        "status": "READY",
                        "front": "improve",
                        "owner": "implementer",
                        "model_tier": "flash",
                        "target_files": ["calc.py"],
                        "edits": [
                            {
                                "path": "calc.py",
                                "anchor": "def compute(x):\n  return x + 1\n",
                                "replacement": "def compute(x):\n    return x * 2\n",
                            }
                        ],
                        "verification_commands": [
                            f'"{sys.executable}" -B -c "import calc; assert calc.compute(3) == 6"'
                        ],
                        "budgets": {
                            "max_files_touched": 3,
                            "max_lines_changed": 50,
                            "max_output_bytes": 2500,
                        },
                    }
                ),
                encoding="utf-8",
            )
            rc, receipt = execute_packet(proj)
            self.assertEqual(rc, 0, receipt)
            self.assertEqual(receipt["status"], "APPLIED")
            self.assertIn("return x * 2", src.read_text(encoding="utf-8"))

            # 2. Failing verification command triggers atomic rollback
            pkt_path.write_text(
                json.dumps(
                    {
                        "schema": "loop.packet.v1",
                        "packet_id": "PKT-TEST-2",
                        "status": "READY",
                        "front": "improve",
                        "owner": "implementer",
                        "model_tier": "flash",
                        "target_files": ["calc.py"],
                        "edits": [
                            {
                                "path": "calc.py",
                                "anchor": "def compute(x):\n    return x * 2\n",
                                "replacement": "def compute(x):\n    return 0\n",
                            }
                        ],
                        "verification_commands": [
                            f'"{sys.executable}" -B -c "raise SystemExit(1)"'
                        ],
                        "budgets": {
                            "max_files_touched": 3,
                            "max_lines_changed": 50,
                            "max_output_bytes": 2500,
                        },
                    }
                ),
                encoding="utf-8",
            )
            rc2, receipt2 = execute_packet(proj)
            self.assertEqual(rc2, 1)
            self.assertEqual(receipt2["status"], "ROLLED_BACK")
            self.assertIn("return x * 2", src.read_text(encoding="utf-8"))

            # 3. Single-Writer Lease rejects .agents/loop/loop.json mutation
            pkt_path.write_text(
                json.dumps(
                    {
                        "schema": "loop.packet.v1",
                        "packet_id": "PKT-TEST-3",
                        "status": "READY",
                        "front": "improve",
                        "owner": "implementer",
                        "model_tier": "flash",
                        "target_files": [".agents/loop/loop.json"],
                        "edits": [
                            {"path": ".agents/loop/loop.json", "anchor": "{", "replacement": "{"}
                        ],
                        "verification_commands": ["python -V"],
                    }
                ),
                encoding="utf-8",
            )
            rc3, receipt3 = execute_packet(proj)
            self.assertEqual(rc3, 2)
            self.assertEqual(receipt3["status"], "LEASE_VIOLATION")

    def test_domain_orchestration_and_completeness_contracts(self):
        """Verify domain grounding schema, orchestration env manifest, and packet completeness fields."""
        profile_schema = json.loads(
            (SCHEMAS_DIR / "profile.schema.json").read_text(encoding="utf-8")
        )
        domain_props = profile_schema["properties"]["domain"]["properties"]
        for key in (
            "classification",
            "aspects",
            "standards_and_protocols",
            "canonical_invariants",
            "evaluation_methodology",
        ):
            self.assertIn(key, domain_props)

        pkt_tpl = json.loads((TEMPLATES_DIR / "packet.template.json").read_text(encoding="utf-8"))
        self.assertIn("affected_layers", pkt_tpl)
        self.assertIn("cleanup_leftovers", pkt_tpl)

        with tempfile.TemporaryDirectory(prefix="ohp_orch_") as td:
            proj = Path(td)
            (proj / ".mcp.json").write_text(
                json.dumps({"mcpServers": {"context7": {"command": "npx"}}}),
                encoding="utf-8",
            )
            self.assertEqual(init_project(proj, target="Test parallel orchestration"), 0)
            env_data = json.loads(
                (proj / ".agents" / "loop" / "env.json").read_text(encoding="utf-8")
            )
            orch = env_data.get("orchestration", {})
            self.assertTrue(orch.get("parallel_readonly_fanout"))
            self.assertGreaterEqual(orch.get("max_parallel_readonly", 0), 2)
            self.assertTrue(orch.get("isolated_workspace_candidates"))
            self.assertLessEqual(orch.get("max_direct_calls_before_delegate", 99), 10)
            self.assertLessEqual(orch.get("max_sync_sleep_seconds", 99), 15)
            self.assertEqual(orch.get("max_retries_before_escalate"), 2)
            self.assertEqual(env_data.get("discovered_mcps", {}).get("context7"), ".mcp.json")
            self.assertIsInstance(env_data.get("discovered_tools"), list)


if __name__ == "__main__":
    unittest.main()
