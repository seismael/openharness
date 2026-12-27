#!/usr/bin/env python3
"""Install the mutation-exactness policy and its runtime guard.

One canonical source (``harness/policy/mutation-exactness.md`` plus the adapter
plugin) is deployed to every instruction surface as a managed block. ``--check``
compares the deployed bytes with the source and exits non-zero on drift, so a
copy cannot silently lose the rule.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLICY = ROOT / "harness" / "policy" / "mutation-exactness.md"
PLUGIN = ROOT / "adapters" / "opencode" / "plugins" / "mutation-guard.ts"
CORE = ROOT / "adapters" / "opencode" / "plugins" / "mutation-guard-core.mjs"

BEGIN = "<!-- BEGIN mutation-exactness (managed by openharness) -->"
LEGACY_BEGIN = "<!-- BEGIN mutation-exactness (managed by agentic-tools) -->"
END = "<!-- END mutation-exactness -->"


def managed_block() -> str:
    body = POLICY.read_text(encoding="utf-8").strip()
    return f"{BEGIN}\n{body}\n{END}\n"


def apply_managed_block(existing: str, block: str) -> str:
    """Replace the managed region, or append it when the file has none."""
    if LEGACY_BEGIN in existing:
        existing = existing.replace(LEGACY_BEGIN, BEGIN)
    start = existing.find(BEGIN)
    stop = existing.find(END)
    if start != -1 and stop != -1 and stop > start:
        tail = existing[stop + len(END) :]
        if tail.startswith("\r\n"):
            tail = tail[2:]
        elif tail.startswith("\n"):
            tail = tail[1:]
        return existing[:start] + block + tail
    prefix = existing.rstrip()
    if not prefix:
        return block
    return f"{prefix}\n\n{block}"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan(
    home: Path, project: Path | None = None, host: str = "opencode"
) -> list[tuple[Path, Path]]:
    """Return (source, destination) pairs for files copied verbatim."""
    if host in ("agy", "codex", "generic", "claude"):
        return []
    config = home / ".config" / "opencode"
    pairs = [
        (PLUGIN, config / "plugins" / PLUGIN.name),
        (CORE, config / "plugins" / CORE.name),
        (POLICY, config / "harness" / POLICY.name),
    ]
    if project is not None:
        pairs.append((PLUGIN, project / ".opencode" / "plugins" / PLUGIN.name))
        pairs.append((CORE, project / ".opencode" / "plugins" / CORE.name))
    return pairs


def instruction_targets(
    home: Path, project: Path | None = None, host: str = "opencode"
) -> list[Path]:
    if host == "claude":
        targets = [home / ".claude" / "CLAUDE.md", home / "CLAUDE.md"]
        if project is not None:
            targets.extend([project / "CLAUDE.md", project / "AGENTS.md"])
        return targets
    if host == "all":
        targets = [
            home / ".config" / "opencode" / "AGENTS.md",
            home / "AGENTS.md",
            home / "GEMINI.md",
            home / "CLAUDE.md",
            home / ".claude" / "CLAUDE.md",
            home / ".codex" / "AGENTS.md",
        ]
        if project is not None:
            targets.extend([project / "AGENTS.md", project / "GEMINI.md", project / "CLAUDE.md"])
        return targets
    if host == "codex":
        targets = [home / ".codex" / "AGENTS.md", home / "AGENTS.md"]
        if project is not None:
            targets.append(project / "AGENTS.md")
        return targets
    if host == "agy":
        targets = [home / "AGENTS.md"]
        if project is not None:
            targets.extend([project / "AGENTS.md", project / "GEMINI.md"])
        return targets
    if host == "generic":
        targets = [home / "AGENTS.md"]
        if project is not None:
            targets.append(project / "AGENTS.md")
        return targets
    targets = [home / ".config" / "opencode" / "AGENTS.md", home / "AGENTS.md"]
    if project is not None:
        targets.append(project / "AGENTS.md")
    return targets


def deploy(
    home: Path, project: Path | None = None, check: bool = False, host: str = "opencode"
) -> list[str]:
    """Deploy or verify the policy. Returns drift descriptions."""
    problems: list[str] = []
    block = managed_block()
    for source, destination in plan(home, project, host=host):
        if check:
            if not destination.is_file():
                problems.append(f"missing {destination}")
            elif _digest(destination) != _digest(source):
                problems.append(f"drift {destination}")
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    for target in instruction_targets(home, project, host=host):
        if check:
            if not target.is_file():
                problems.append(f"missing {target}")
                continue
            if block not in target.read_text(encoding="utf-8"):
                problems.append(f"drift {target}: managed block absent or changed")
            continue
        existing = target.read_text(encoding="utf-8") if target.is_file() else ""
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(apply_managed_block(existing, block), encoding="utf-8")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--project", type=Path, default=None)
    parser.add_argument(
        "--host",
        choices=["opencode", "agy", "claude", "codex", "generic", "all"],
        default="opencode",
        help="Target host environment to deploy instructions and guardrails",
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    problems = deploy(args.home, args.project, check=args.check, host=args.host)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    print("mutation policy: conforming" if args.check else "mutation policy: installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
