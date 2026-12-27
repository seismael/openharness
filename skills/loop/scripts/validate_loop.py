#!/usr/bin/env python3
"""Validate the integrity, schema conformance, and token bounds of a project's .loop and .agents."""

import argparse
import json
import re
import sys
from pathlib import Path

from openharness.paths import resolve_knowledge_dir, resolve_state_dir

try:
    import yaml
except ImportError:
    yaml = None


def _parse_yaml_basic(text: str) -> dict:
    """Fallback parser for top-level YAML keys when PyYAML is not installed."""
    result = {}
    for line in text.splitlines():
        line = line.rstrip()
        if not line or line.strip().startswith("#"):
            continue
        # Match top-level keys: identifier followed by colon
        m = re.match(r"^([a-zA-Z0-9_\-\.]+)\s*:\s*(.*)$", line)
        if m:
            key = m.group(1).strip()
            val = m.group(2).strip()
            result[key] = val
    return result


def _load_yaml(text: str) -> dict:
    if yaml is not None:
        return yaml.safe_load(text)
    return _parse_yaml_basic(text)


def validate_loop(project_dir: Path) -> list[str]:
    errors = []
    agents_dir = project_dir / ".agents"

    # Resolve state canonical .agents/loop with legacy .loop fallback.
    if not (agents_dir / "loop").is_dir() and not (project_dir / ".loop").is_dir():
        errors.append("Missing loop directory (expected .agents/loop or .loop)")
        return errors
    loop_dir = resolve_state_dir(project_dir)
    knowledge_dir = resolve_knowledge_dir(project_dir)

    # Check env.json if present
    env_file = loop_dir / "env.json"
    if env_file.is_file():
        try:
            edata = json.loads(env_file.read_text(encoding="utf-8"))
            for req_key in ["python_bin", "test_cmd", "loop_dir"]:
                if req_key not in edata:
                    errors.append(f"{loop_dir.name}/env.json missing required key: '{req_key}'")
        except Exception as e:
            errors.append(f"{loop_dir.name}/env.json is invalid JSON: {e}")

    # Check loop.json
    loop_json_file = loop_dir / "loop.json"
    if not loop_json_file.is_file():
        errors.append(f"Missing {loop_dir.name}/loop.json")
    else:
        try:
            data = json.loads(loop_json_file.read_text(encoding="utf-8"))
            for key in ["target", "status"]:
                if key not in data:
                    errors.append(f"{loop_dir.name}/loop.json missing required key: '{key}'")
            if "schema" in data and data["schema"] != "loop.v1":
                errors.append(f"{loop_dir.name}/loop.json invalid schema: {data['schema']}")
            status_val = data.get("status", "")
            valid_statuses = {
                "ACTIVE",
                "DONE",
                "STOPPED",
                "PAUSED",
                "BLOCKED",
                "in_progress",
                "completed",
                "blocked",
                "running",
            }
            if status_val not in valid_statuses:
                errors.append(f"{loop_dir.name}/loop.json invalid status: {status_val}")
        except Exception as e:
            errors.append(f"{loop_dir.name}/loop.json is invalid JSON: {e}")

    # Check coverage.json
    coverage_file = loop_dir / "coverage.json"
    if not coverage_file.is_file():
        # Fallback check: knowledge-root ledger.
        alt_coverage = knowledge_dir / "coverage.json"
        if not alt_coverage.is_file():
            errors.append(
                f"Missing coverage ledger (expected {loop_dir.name}/coverage.json or knowledge/coverage.json)"
            )
    else:
        try:
            json.loads(coverage_file.read_text(encoding="utf-8"))
        except Exception as e:
            errors.append(f"{loop_dir.name}/coverage.json is invalid JSON: {e}")

    # Check profile.yaml in the resolved knowledge root.
    profile_file = knowledge_dir / "profile.yaml"
    if not profile_file.is_file():
        errors.append(
            "Missing profile.yaml (expected .agents/knowledge/profile.yaml; "
            "legacy .agents/loop/knowledge, .loop/knowledge, and docs/knowledge are also read)"
        )

    if profile_file.is_file():
        try:
            pdata = _load_yaml(profile_file.read_text(encoding="utf-8"))
            if not isinstance(pdata, dict):
                errors.append(f"{profile_file}: profile must be a YAML mapping")
            else:
                for req in [
                    "schema",
                    "project",
                    "target",
                    "metric",
                    "paths",
                    "boundaries",
                    "pipeline",
                    "gates",
                    "completion",
                ]:
                    if req not in pdata:
                        errors.append(f"{profile_file} missing required section: '{req}'")
        except Exception as e:
            errors.append(f"{profile_file} is invalid YAML: {e}")

    # Check index.md token bounds (< 400 words as bounded projection)
    index_file = knowledge_dir / "index.md"
    if index_file.is_file():
        text = index_file.read_text(encoding="utf-8")
        words = len(text.split())
        if words > 500:
            errors.append(f"{index_file} exceeds token bounds ({words} words > 500 words)")

    # Check root scratch contamination (INV-09 / AP-TOKEN-01)
    for p in project_dir.glob("_tmp_*.py"):
        errors.append(
            f"Root scratch contamination detected: {p.name} must be moved to {loop_dir.name}/scratch/"
        )
    for p in project_dir.glob("scratch*.py"):
        errors.append(
            f"Root scratch contamination detected: {p.name} must be moved to {loop_dir.name}/scratch/"
        )

    # Check plans/active_packet.json if present
    packet_file = loop_dir / "plans" / "active_packet.json"
    if packet_file.is_file():
        try:
            pkt = json.loads(packet_file.read_text(encoding="utf-8"))
            if pkt.get("schema") != "loop.packet.v1":
                errors.append(
                    f"{loop_dir.name}/plans/active_packet.json invalid schema: {pkt.get('schema')}"
                )
            for req_key in (
                "packet_id",
                "front",
                "planned_by",
                "executed_by",
                "edits",
                "verification_commands",
            ):
                if req_key not in pkt:
                    errors.append(
                        f"{loop_dir.name}/plans/active_packet.json missing required key: '{req_key}'"
                    )
        except Exception as e:
            errors.append(f"{loop_dir.name}/plans/active_packet.json is invalid JSON: {e}")

    # Check .agents subagents if directory exists
    valid_model_tiers = {"pro", "balanced", "flash", "flash_lite", "inherit"}
    if agents_dir.is_dir():
        subagents_dir = agents_dir / "subagents"
        if subagents_dir.is_dir():
            for sf in subagents_dir.glob("*.yaml"):
                try:
                    sdata = _load_yaml(sf.read_text(encoding="utf-8"))
                    if not isinstance(sdata, dict) or "name" not in sdata or "role" not in sdata:
                        errors.append(f"{sf}: subagent persona must define 'name' and 'role'")
                        continue
                    tier = sdata.get("model_tier")
                    if tier is not None and str(tier) not in valid_model_tiers:
                        errors.append(
                            f"{sf}: invalid model_tier '{tier}' (expected one of {sorted(valid_model_tiers)})"
                        )
                    max_bytes = sdata.get("max_output_bytes")
                    if max_bytes is not None:
                        try:
                            if int(max_bytes) > 2500 or int(max_bytes) <= 0:
                                errors.append(
                                    f"{sf}: max_output_bytes must be between 1 and 2500 (got {max_bytes})"
                                )
                        except (TypeError, ValueError):
                            errors.append(f"{sf}: max_output_bytes must be an integer <= 2500")
                    lease = sdata.get("write_lease")
                    if lease == "full":
                        errors.append(f"{sf}: subagent persona must not declare write_lease: full")
                    elif lease == "packet_only" and sf.stem != "implementer":
                        errors.append(
                            f"{sf}: only implementer may declare write_lease: packet_only"
                        )
                except Exception as e:
                    errors.append(f"{sf}: invalid YAML: {e}")

    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-dir", type=Path, default=Path.cwd(), help="Target repository directory"
    )
    args = parser.parse_args(argv)

    errors = validate_loop(args.project_dir.resolve())
    if errors:
        print(f"Validation FAILED for {args.project_dir}:", file=sys.stderr)
        for err in errors:
            print(f"- {err}", file=sys.stderr)
        return 1
    print(f"Validation PASSED for {args.project_dir}: standard .loop and .agents valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
