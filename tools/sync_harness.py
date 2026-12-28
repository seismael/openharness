#!/usr/bin/env python3
"""Synchronize and verify OpenHarness skills, Antigravity global plugin, and global protocols.

Deploys canonical artifacts from the OpenHarness repository to user-level agent
directories (`~/.agents/skills/`, `~/.gemini/config/plugins/openharness/`,
`~/.gemini/GEMINI.md`, `~/.agents/PROTOCOL.md`, and `~/.config/opencode/AGENTS.md`)
with deterministic SHA-256 drift detection (`--check`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import install_skill  # noqa: E402

MANAGED_SKILLS: tuple[str, ...] = ("audit", "characterize", "enhance", "knowledge", "loop")
PLUGIN_FILES: tuple[str, ...] = ("plugin.json", "hooks.json", "README.md", "assets/logo.svg")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.tmp")
    tmp.write_bytes(data)
    tmp.replace(target)


def _protocol_targets(home: Path, include_opencode: bool) -> list[Path]:
    targets = [
        home / ".agents" / "PROTOCOL.md",
        home / ".gemini" / "GEMINI.md",
    ]
    opencode_dir = home / ".config" / "opencode"
    if include_opencode or opencode_dir.is_dir():
        targets.append(opencode_dir / "AGENTS.md")
    return targets


def sync_all(
    home: Path,
    *,
    apply_changes: bool,
    include_opencode: bool = False,
    repo_root: Path = ROOT,
) -> tuple[int, list[str]]:
    """Apply or check cross-system synchronization against `home`."""
    home = home.expanduser().resolve()
    drift: list[str] = []
    actions: list[str] = []

    # 1. Bundled skills -> <home>/.agents/skills/<skill>
    skills_dest_root = home / ".agents" / "skills"
    for skill in MANAGED_SKILLS:
        dest = skills_dest_root / skill
        if apply_changes:
            rc = install_skill.main(["--skill", skill, "--to", str(dest), "--sync"])
            if rc != 0:
                drift.append(f"Failed syncing skill {skill} to {dest}")
            else:
                actions.append(f"skill:{skill} -> {dest}")
        else:
            rc = install_skill.main(["--skill", skill, "--to", str(dest), "--diff"])
            if rc != 0:
                drift.append(f"Skill drift: {skill} ({dest})")

    # 2. Native Antigravity plugin -> <home>/.gemini/config/plugins/openharness/
    plugin_src_dir = repo_root / "adapters" / "antigravity"
    plugin_dst_dir = home / ".gemini" / "config" / "plugins" / "openharness"
    for fname in PLUGIN_FILES:
        src_file = plugin_src_dir / fname
        dst_file = plugin_dst_dir / fname
        if not src_file.is_file():
            drift.append(f"Missing upstream adapter file: {src_file}")
            continue
        src_bytes = src_file.read_bytes()
        if apply_changes:
            _atomic_write_bytes(dst_file, src_bytes)
            actions.append(f"plugin:{fname} -> {dst_file}")
        else:
            if not dst_file.is_file() or dst_file.read_bytes() != src_bytes:
                drift.append(f"Antigravity plugin drift: {dst_file}")

    # 3. Enable plugin in <home>/.gemini/config/config.json (preserving all userSettings)
    agy_cfg_path = home / ".gemini" / "config" / "config.json"
    cfg_data: dict[str, Any] = {}
    cfg_valid = True
    if agy_cfg_path.is_file():
        try:
            loaded = json.loads(agy_cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg_data = loaded
            else:
                cfg_valid = False
        except (OSError, json.JSONDecodeError):
            cfg_valid = False

    if not cfg_valid:
        drift.append(f"Malformed JSON in {agy_cfg_path}")
    else:
        plugins_map = cfg_data.get("plugins")
        enabled_now = (
            isinstance(plugins_map, dict)
            and isinstance(plugins_map.get("openharness"), dict)
            and plugins_map["openharness"].get("enabled") is True
        )
        if apply_changes:
            if not isinstance(plugins_map, dict):
                plugins_map = {}
                cfg_data["plugins"] = plugins_map
            plugins_map["openharness"] = {"enabled": True}
            _atomic_write_bytes(
                agy_cfg_path, (json.dumps(cfg_data, indent=2) + "\n").encode("utf-8")
            )
            actions.append(f"config:plugins.openharness.enabled=true -> {agy_cfg_path}")
        elif not enabled_now:
            drift.append(
                f"Antigravity config.json does not have plugins.openharness.enabled=true ({agy_cfg_path})"
            )

    # 3b. Enforce cost-optimal Orchestrator pairing in <home>/.gemini/antigravity-cli/settings.json
    cli_settings_path = home / ".gemini" / "antigravity-cli" / "settings.json"
    cli_data: dict[str, Any] = {}
    cli_valid = True
    if cli_settings_path.is_file():
        try:
            loaded_cli = json.loads(cli_settings_path.read_text(encoding="utf-8"))
            if isinstance(loaded_cli, dict):
                cli_data = loaded_cli
            else:
                cli_valid = False
        except (OSError, json.JSONDecodeError):
            cli_valid = False

    expected_schema = "https://antigravity.google/schemas/v1/settings.json"
    expected_model = "Orchestrator (Carbon)"
    expected_orch = {
        "executor": "Gemini Helium (Medium)",
        "planner": "Gemini Carbon (Medium)",
    }
    if not cli_valid:
        drift.append(f"Malformed JSON in {cli_settings_path}")
    else:
        orch_now = cli_data.get("orchestrator")
        cli_aligned = (
            cli_data.get("$schema") == expected_schema
            and cli_data.get("model") == expected_model
            and isinstance(orch_now, dict)
            and orch_now.get("planner") == expected_orch["planner"]
            and orch_now.get("executor") == expected_orch["executor"]
        )
        if apply_changes:
            merged_cli: dict[str, Any] = {"$schema": expected_schema}
            for k, v in cli_data.items():
                if k != "$schema":
                    merged_cli[k] = v
            merged_cli["model"] = expected_model
            merged_cli["orchestrator"] = dict(expected_orch)
            _atomic_write_bytes(
                cli_settings_path,
                (json.dumps(merged_cli, indent=2) + "\n").encode("utf-8"),
            )
            actions.append(
                f"cli_settings:Orchestrator(Carbon=Medium,Helium=Medium) -> {cli_settings_path}"
            )
        elif not cli_aligned:
            drift.append(f"Antigravity CLI settings.json orchestrator drift ({cli_settings_path})")

    # 4. Canonical Global Protocol -> PROTOCOL.md, GEMINI.md, (optional) opencode/AGENTS.md
    proto_src = repo_root / "adapters" / "shared" / "GLOBAL_PROTOCOL.md"
    if not proto_src.is_file():
        drift.append(f"Missing upstream protocol: {proto_src}")
    else:
        proto_bytes = proto_src.read_bytes()
        for target in _protocol_targets(home, include_opencode):
            if apply_changes:
                _atomic_write_bytes(target, proto_bytes)
                actions.append(f"protocol:{_sha256(target)[:12]} -> {target}")
            else:
                if not target.is_file() or target.read_bytes() != proto_bytes:
                    drift.append(f"Global protocol drift: {target}")

    if apply_changes and not drift:
        # Post-apply self-verification pass
        verify_rc, verify_drift = sync_all(
            home,
            apply_changes=False,
            include_opencode=include_opencode,
            repo_root=repo_root,
        )
        if verify_rc != 0:
            return 1, verify_drift
        return 0, actions

    return (0 if not drift else 1), (drift if drift else actions)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Atomically deploy skills, Antigravity plugin, and global protocol",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="Verify zero SHA-256 drift across all deployed targets (read-only)",
    )
    parser.add_argument(
        "--home",
        type=Path,
        default=Path.home(),
        help="Target user home directory (default: ~)",
    )
    parser.add_argument(
        "--include-opencode",
        action="store_true",
        help="Create ~/.config/opencode/AGENTS.md even if ~/.config/opencode does not exist yet",
    )
    args = parser.parse_args(argv)

    rc, messages = sync_all(
        args.home,
        apply_changes=args.apply,
        include_opencode=args.include_opencode,
    )
    stream = sys.stdout if rc == 0 else sys.stderr
    header = (
        "sync_harness PASSED (zero cross-system drift)"
        if (rc == 0 and args.check)
        else ("sync_harness APPLIED cleanly" if rc == 0 else "sync_harness FAILED")
    )
    print(f"{header}:", file=stream)
    for msg in messages:
        print(f"  - {msg}", file=stream)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
