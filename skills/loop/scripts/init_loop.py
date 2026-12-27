#!/usr/bin/env python3
"""Initialize the standard .agents/loop or legacy .loop directory structures for a project."""

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = SCRIPTS_DIR.parent / "assets" / "templates"
KNOWLEDGE_TEMPLATES_DIR = SCRIPTS_DIR.parent.parent / "knowledge" / "assets" / "templates"
HELPER_SCRIPTS = ("ast_slice.py", "apply_packet.py", "promote_tool.py", "validate_loop.py")
DEFAULT_TEST_CMD = {
    "python": "pytest",
    "rust": "cargo test",
    "go": "go test ./...",
    "node": "npm test",
}
DEFAULT_MODEL_ROUTING = {
    "director": {
        "model_tier": "pro",
        "role": "Executive Orchestrator & Sole Mutator",
    },
    "architect": {
        "model_tier": "pro",
        "escalate_to": "pro",
        "matched_fronts": ["improve", "plan"],
        "max_output_bytes": 2500,
    },
    "diagnostician": {
        "model_tier": "pro",
        "escalate_to": "pro",
        "matched_fronts": ["diagnose", "debug", "performance"],
        "max_output_bytes": 2500,
    },
    "implementer": {
        "model_tier": "flash",
        "escalate_to": "pro",
        "write_lease": "packet_only",
        "matched_fronts": ["debug", "improve", "harden", "pipeline"],
        "max_output_bytes": 2500,
    },
    "verifier": {
        "model_tier": "flash",
        "escalate_to": "pro",
        "matched_fronts": ["audit", "harden", "debug"],
        "max_output_bytes": 2500,
    },
    "researcher": {
        "model_tier": "flash",
        "escalate_to": "pro",
        "matched_fronts": ["orient", "discover", "research"],
        "max_output_bytes": 2500,
    },
    "synthesizer": {
        "model_tier": "flash_lite",
        "escalate_to": "flash",
        "matched_fronts": ["pipeline", "knowledge", "research"],
        "max_output_bytes": 2500,
    },
}


def discover_skills(target_dir: Path) -> dict[str, str]:
    """Discover installed skills across workspace skill roots."""
    discovered: dict[str, str] = {}
    candidate_roots = [
        target_dir / ".agents" / "skills",
        target_dir / ".opencode" / "skills",
        target_dir / ".claude" / "skills",
        target_dir / "skills",
    ]
    for root in candidate_roots:
        if not root.is_dir():
            continue
        for skill_md in sorted(root.glob("*/SKILL.md")):
            skill_name = skill_md.parent.name
            if skill_name not in discovered:
                discovered[skill_name] = skill_md.relative_to(target_dir).as_posix()
    return discovered


def discover_mcps(target_dir: Path) -> dict[str, str]:
    """Discover configured MCP servers across project config files (read-only)."""
    discovered: dict[str, str] = {}
    candidates = [
        target_dir / ".mcp.json",
        target_dir / "opencode.json",
        target_dir / ".cursor" / "mcp.json",
        target_dir / ".claude" / "mcp.json",
    ]
    for cfg in candidates:
        if not cfg.is_file():
            continue
        try:
            payload = json.loads(cfg.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue
        for key in ("mcpServers", "mcp"):
            servers = payload.get(key)
            if isinstance(servers, dict):
                rel = cfg.relative_to(target_dir).as_posix()
                for name in sorted(servers):
                    if isinstance(name, str) and name not in discovered:
                        discovered[name] = rel
    return discovered


def discover_tools() -> list[str]:
    """Return available standard CLI tools on PATH (read-only)."""
    probe = (
        "git",
        "rg",
        "jq",
        "gh",
        "docker",
        "node",
        "python",
        "cargo",
        "go",
        "pytest",
        "ruff",
        "mypy",
        "playwright",
    )
    return [name for name in probe if shutil.which(name)]


def init_project(
    target_dir: Path,
    target: str = "",
    force: bool = False,
    use_legacy_dual: bool = False,
    template: str = "python",
    host: str = "all",
) -> int:
    agents_dir = target_dir / ".agents"
    if use_legacy_dual:
        loop_dir = target_dir / ".loop"
    else:
        # Default canonical: unified under .agents/loop
        # If legacy .loop already exists and .agents/loop doesn't, respect .loop unless force
        if (target_dir / ".loop").is_dir() and not (agents_dir / "loop").is_dir() and not force:
            loop_dir = target_dir / ".loop"
        else:
            loop_dir = agents_dir / "loop"

    # Durable knowledge is a sibling of the loop state, not a child of it.
    if loop_dir == agents_dir / "loop":
        knowledge_dir = agents_dir / "knowledge"
        legacy_knowledge = loop_dir / "knowledge"
        if legacy_knowledge.is_dir() and not knowledge_dir.exists():
            shutil.move(str(legacy_knowledge), str(knowledge_dir))
            print(
                "Migrated "
                f"{legacy_knowledge.relative_to(target_dir)} -> "
                f"{knowledge_dir.relative_to(target_dir)}"
            )
    else:
        knowledge_dir = loop_dir / "knowledge"

    # Create subdirectories
    for d in [
        loop_dir / "plans",
        knowledge_dir / "decisions",
        loop_dir / "scratch",
        loop_dir / "scripts",
        agents_dir / "skills",
        agents_dir / "subagents",
    ]:
        d.mkdir(parents=True, exist_ok=True)

    # 0. Initialize env.json (Deterministic Environment Manifest)
    env_json_path = loop_dir / "env.json"
    if not env_json_path.exists() or force:
        python_bin = "python"
        for venv_cand in [
            target_dir / ".venv" / "Scripts" / "python.exe",
            target_dir / ".venv" / "bin" / "python",
            target_dir / "venv" / "Scripts" / "python.exe",
            target_dir / "venv" / "bin" / "python",
        ]:
            if venv_cand.exists():
                try:
                    python_bin = venv_cand.relative_to(target_dir).as_posix()
                except ValueError:
                    python_bin = venv_cand.as_posix()
                break

        test_cmd = DEFAULT_TEST_CMD.get(template, "pytest")
        scripts_rel = (loop_dir / "scripts").relative_to(target_dir).as_posix()

        env_data = {
            "project_name": target_dir.name or "project",
            "python_bin": python_bin,
            "test_cmd": test_cmd,
            "fast_check_cmd": test_cmd,
            "full_gate_cmd": test_cmd,
            "entry_point": "",
            "loop_dir": loop_dir.relative_to(target_dir).as_posix(),
            "knowledge_dir": knowledge_dir.relative_to(target_dir).as_posix(),
            "scratch_dir": (loop_dir / "scratch").relative_to(target_dir).as_posix(),
            "tools": {
                "ast_slice": f"{python_bin} -B {scripts_rel}/ast_slice.py",
                "apply_packet": f"{python_bin} -B {scripts_rel}/apply_packet.py",
                "promote_tool": f"{python_bin} -B {scripts_rel}/promote_tool.py",
                "validate_loop": f"{python_bin} -B {scripts_rel}/validate_loop.py",
            },
            "model_routing": DEFAULT_MODEL_ROUTING,
            "orchestration": {
                "parallel_readonly_fanout": True,
                "max_parallel_readonly": 4,
                "isolated_workspace_candidates": True,
                "packet_first_min_edits": 2,
                "max_direct_calls_before_delegate": 10,
                "max_sync_sleep_seconds": 15,
                "max_retries_before_escalate": 2,
            },
            "discovered_skills": discover_skills(target_dir),
            "discovered_mcps": discover_mcps(target_dir),
            "discovered_tools": discover_tools(),
        }
        env_json_path.write_text(json.dumps(env_data, indent=2) + "\n", encoding="utf-8")
        print(f"Created {env_json_path.relative_to(target_dir)}")

    # 0b. Copy deterministic loop helper scripts into .agents/loop/scripts/
    for script_name in HELPER_SCRIPTS:
        src_script = SCRIPTS_DIR / script_name
        dst_script = loop_dir / "scripts" / script_name
        if src_script.is_file() and (not dst_script.exists() or force):
            shutil.copyfile(src_script, dst_script)

    # 1. Initialize loop.json
    loop_json_path = loop_dir / "loop.json"
    if not loop_json_path.exists() or force:
        tpl_path = TEMPLATES_DIR / "loop.template.json"
        if tpl_path.exists():
            data = json.loads(tpl_path.read_text(encoding="utf-8"))
        else:
            data = {
                "schema": "loop.v1",
                "loop_id": target_dir.name or "default",
                "target": target or "Optimize system performance without regressions",
                "status": "ACTIVE",
                "step": 0,
                "stopped_at_step": None,
                "resume_pointer": {"front": "orient", "axis": "baseline", "step_index": 0},
                "sub_targets": [],
                "do_not_repeat": [],
            }
        if target:
            data["target"] = target
        loop_json_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"Created {loop_json_path.relative_to(target_dir)}")

    # 2. Initialize coverage.json
    coverage_path = loop_dir / "coverage.json"
    if not coverage_path.exists() or force:
        tpl_cov = TEMPLATES_DIR / "coverage.template.json"
        if tpl_cov.exists():
            shutil.copyfile(tpl_cov, coverage_path)
            print(f"Created {coverage_path.relative_to(target_dir)}")

    # 3. Initialize knowledge/profile.yaml
    profile_path = knowledge_dir / "profile.yaml"
    if not profile_path.exists() or force:
        tpl_prof = TEMPLATES_DIR / f"profile.{template}.yaml"
        if not tpl_prof.exists():
            tpl_prof = TEMPLATES_DIR / "profile.template.yaml"
        if tpl_prof.exists():
            content = tpl_prof.read_text(encoding="utf-8")
            if target:
                content = content.replace(
                    "<one-sentence target description the loop is working on / optimizing>", target
                )
                content = re.sub(r'target:\s*".*?"', f'target: "{target}"', content)
            profile_path.write_text(content, encoding="utf-8")
            print(f"Created {profile_path.relative_to(target_dir)}")

    # 4. Initialize core knowledge leaves
    core_leaves = [
        "architecture.md",
        "data_topology.md",
        "invariants.md",
        "capabilities.md",
        "decisions.md",
        "known_defects.md",
    ]
    for leaf in core_leaves:
        leaf_path = knowledge_dir / leaf
        if not leaf_path.exists() or force:
            tpl_leaf = KNOWLEDGE_TEMPLATES_DIR / leaf
            if tpl_leaf.is_file():
                shutil.copyfile(tpl_leaf, leaf_path)
            else:
                leaf_path.write_text(
                    f"# {Path(leaf).stem.replace('_', ' ').title()}\n\n[[index|← Back to MOC]]\n",
                    encoding="utf-8",
                )
            print(f"Created {leaf_path.relative_to(target_dir)}")

    # Initialize baselines.md and decisions/log.md
    baselines_path = knowledge_dir / "baselines.md"
    if not baselines_path.exists() or force:
        baselines_content = (
            "# Baselines & Verification Receipts\n\n"
            "[[index|← Back to MOC]]\n\n"
            "## Baseline Metric Receipts\n"
            "- Initial target metric and benchmark receipts recorded here.\n"
        )
        baselines_path.write_text(baselines_content, encoding="utf-8")
        print(f"Created {baselines_path.relative_to(target_dir)}")

    decisions_dir = knowledge_dir / "decisions"
    decisions_dir.mkdir(parents=True, exist_ok=True)
    decision_log_path = decisions_dir / "log.md"
    if not decision_log_path.exists() or force:
        log_content = (
            "# Candidate Decision Log\n\n"
            "[[index|← Back to MOC]]\n\n"
            "Cumulative log of accepted, rejected, and unproven candidate mutations.\n"
        )
        decision_log_path.write_text(log_content, encoding="utf-8")
        print(f"Created {decision_log_path.relative_to(target_dir)}")

    # 5. Initialize plans/next_moves.json
    moves_path = loop_dir / "plans" / "next_moves.json"
    if not moves_path.exists() or force:
        initial_moves = [
            {
                "id": "M01",
                "front": "orient",
                "description": "Establish ground truth and verify clean baseline",
                "ev": 10.0,
            },
            {
                "id": "M02",
                "front": "audit",
                "description": "Audit system interfaces and boundary assertions",
                "ev": 8.5,
            },
            {
                "id": "M03",
                "front": "diagnose",
                "description": "Run diagnostic probes to locate dominant loss vectors",
                "ev": 8.0,
            },
        ]
        moves_path.write_text(json.dumps(initial_moves, indent=2) + "\n", encoding="utf-8")
        print(f"Created {moves_path.relative_to(target_dir)}")

    packet_path = loop_dir / "plans" / "active_packet.json"
    if not packet_path.exists() or force:
        tpl_pkt = TEMPLATES_DIR / "packet.template.json"
        if tpl_pkt.exists():
            shutil.copyfile(tpl_pkt, packet_path)
            print(f"Created {packet_path.relative_to(target_dir)}")

    # 6. Initialize knowledge/index.md
    index_path = knowledge_dir / "index.md"
    if not index_path.exists() or force:
        index_content = (
            "# Project Knowledge Index\n\n"
            f"Knowledge root for {target_dir.name}. Bounded entrypoint (< 400 tokens).\n\n"
            "## Core Documents\n"
            "- [Profile](profile.yaml) — Declarative project boundaries and fronts\n"
            "- [Architecture](architecture.md) — System topology, component boundaries, entry points\n"
            "- [Data Topology](data_topology.md) — Verified locations of configs, runtime logs, reports\n"
            "- [Invariants](invariants.md) — Non-negotiable boundaries and safety constraints\n"
            "- [Capabilities](capabilities.md) — Discovered CLI tools, test runners, benchmarks\n"
            "- [Baselines](baselines.md) — Metric receipts and champion records\n"
            "- [Decisions](decisions.md) — Chronological log of accepted architectural choices\n"
            "- [Decision Log](decisions/log.md) — Cumulative accepted and rejected candidates\n"
            "- [Known Defects](known_defects.md) — Confirmed architectural bugs and anti-patterns\n"
        )
        index_path.write_text(index_content, encoding="utf-8")
        print(f"Created {index_path.relative_to(target_dir)}")

    # 7. Initialize .agents/subagents/ and host-specific agent discovery personas
    agents_tpl_dir = TEMPLATES_DIR / "agents"
    personas: dict[str, str] = {}
    if agents_tpl_dir.exists():
        for agent_file in sorted(agents_tpl_dir.glob("*.yaml")):
            dest = agents_dir / "subagents" / agent_file.name
            if not dest.exists() or force:
                shutil.copyfile(agent_file, dest)
                print(f"Created {dest.relative_to(target_dir)}")
            raw_yaml = agent_file.read_text(encoding="utf-8")
            name = agent_file.stem
            desc_m = re.search(r'^description:\s*"?([^"\n]+)"?', raw_yaml, re.MULTILINE)
            tier_m = re.search(r"^model_tier:\s*(\S+)", raw_yaml, re.MULTILINE)
            lease_m = re.search(r"^write_lease:\s*(\S+)", raw_yaml, re.MULTILINE)
            prompt_idx = raw_yaml.find("system_prompt:")
            prompt = ""
            if prompt_idx != -1:
                raw_lines = raw_yaml[prompt_idx:].splitlines()[1:]
                prompt = "\n".join(
                    line[2:] if line.startswith("  ") else line for line in raw_lines
                ).strip()
            desc = desc_m.group(1) if desc_m else f"{name.title()} specialist"
            tier = tier_m.group(1) if tier_m else "flash"
            lease_line = f"write_lease: {lease_m.group(1)}\n" if lease_m else ""
            personas[f"{name}.md"] = (
                f"---\n"
                f"description: {desc}\n"
                f"mode: subagent\n"
                f"model_tier: {tier}\n"
                f"temperature: 0.0\n"
                f"{lease_line}"
                f"max_output_bytes: 2500\n"
                f"---\n\n"
                f"# {name.title()} Specialist\n\n"
                f"{prompt}\n"
            )

    if host in ("all", "opencode"):
        for subfolder in ("agent", "agents"):
            opencode_agent_dir = target_dir / ".opencode" / subfolder
            opencode_agent_dir.mkdir(parents=True, exist_ok=True)
            for fname, pcontent in personas.items():
                pdest = opencode_agent_dir / fname
                if not pdest.exists() or force:
                    pdest.write_text(pcontent, encoding="utf-8")
                    print(f"Created {pdest.relative_to(target_dir)}")

    if host in ("all", "claude"):
        claude_agent_dir = target_dir / ".claude" / "agents"
        claude_agent_dir.mkdir(parents=True, exist_ok=True)
        for fname, pcontent in personas.items():
            pdest = claude_agent_dir / fname
            if not pdest.exists() or force:
                pdest.write_text(pcontent, encoding="utf-8")
                print(f"Created {pdest.relative_to(target_dir)}")

    print(
        f"Project initialized successfully at {target_dir} (loop state at {loop_dir.relative_to(target_dir)})"
    )
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target-dir", type=Path, default=Path.cwd(), help="Target repository directory"
    )
    parser.add_argument(
        "--template",
        choices=["python", "rust", "go", "node"],
        default="python",
        help="Starter template profile",
    )
    parser.add_argument("--target", type=str, default="", help="High-level loop target objective")
    parser.add_argument(
        "--host",
        choices=["all", "opencode", "claude", "agy", "codex", "generic"],
        default="all",
        help="Host agent discovery layout to scaffold",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite existing files")
    parser.add_argument(
        "--legacy-dual",
        action="store_true",
        help="Initialize separate root .loop directory instead of unified .agents/loop",
    )
    args = parser.parse_args(argv)

    return init_project(
        args.target_dir.resolve(),
        args.target,
        args.force,
        args.legacy_dual,
        args.template,
        args.host,
    )


if __name__ == "__main__":
    sys.exit(main())
