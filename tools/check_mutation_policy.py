#!/usr/bin/env python3
"""Verify that the mutation-exactness policy is present and not contradicted.

The policy (RFC-0018) only works when every always-on surface states it and no
surface still carries the unqualified "never read the same file twice" rule that
made anchors stale. This checker is deterministic and runs in CI.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

POLICY = Path("harness/policy/mutation-exactness.md")
RFC = Path("docs/standards/rfc-0018-mutation-exactness.md")
INDEX = Path("docs/standards/README.md")
LOOP_ECONOMY = Path("skills/loop/references/token-economy.md")
LOOP_SKILL = Path("skills/loop/SKILL.md")
AUDIT_SKILL = Path("skills/audit/SKILL.md")
GUARD = Path("adapters/opencode/plugins/mutation-guard.ts")
CORE = Path("adapters/opencode/plugins/mutation-guard-core.mjs")

BANNED = re.compile(r"never read the same file twice", re.IGNORECASE)
SCAN_SUFFIXES = {".md", ".py", ".ts", ".mjs", ".json", ".yaml", ".yml"}
SCAN_ROOTS = ("skills", "docs", "adapters", "harness")
SCAN_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "README.md", "CONTRIBUTING.md")


def _text(root: Path, relative: Path) -> str:
    path = root / relative
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def scan(root: Path = ROOT) -> list[str]:
    """Return policy violations; an empty list means conforming."""
    problems: list[str] = []

    policy = _text(root, POLICY)
    if "Normative rules" not in policy:
        problems.append(f"{POLICY}: missing normative rules")
    if "MUST be derived from the target file's current bytes" not in policy:
        problems.append(f"{POLICY}: missing anchor provenance rule")
    if "exempt" not in policy.lower():
        problems.append(f"{POLICY}: missing token-economy exemption")
    if "format-on-write" not in policy and "formats on write" not in policy:
        problems.append(f"{POLICY}: missing host format-on-write rule")

    if not (root / RFC).is_file():
        problems.append(f"{RFC}: missing")
    if "(rfc-0018-" not in _text(root, INDEX):
        problems.append(f"{INDEX}: RFC-0018 is not indexed")

    economy = _text(root, LOOP_ECONOMY)
    if "Mutation Exactness" not in economy:
        problems.append(f"{LOOP_ECONOMY}: missing Mutation Exactness pillar")
    if "exempt" not in economy.lower():
        problems.append(f"{LOOP_ECONOMY}: missing mutation-read exemption")

    if "rfc-0018" not in _text(root, LOOP_SKILL).lower():
        problems.append(f"{LOOP_SKILL}: does not reference mutation exactness")
    if "re-read the exact text" not in _text(root, AUDIT_SKILL).lower():
        problems.append(f"{AUDIT_SKILL}: does not require an exact mutation read")

    if not (root / GUARD).is_file():
        problems.append(f"{GUARD}: missing runtime guard")
    elif "./mutation-guard-core.mjs" not in _text(root, GUARD):
        problems.append(f"{GUARD}: guard does not import its core")
    if not (root / CORE).is_file():
        problems.append(f"{CORE}: missing guard core")

    for relative in SCAN_FILES:
        text = _text(root, Path(relative))
        if BANNED.search(text):
            problems.append(f"{relative}: unqualified no-re-read rule")
    for name in SCAN_ROOTS:
        base = root / name
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix not in SCAN_SUFFIXES:
                continue
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if BANNED.search(text):
                problems.append(f"{path.relative_to(root)}: unqualified no-re-read rule")
    return problems


def main() -> int:
    problems = scan(ROOT)
    if problems:
        for problem in problems:
            print(f"{problem}", file=sys.stderr)
        print(f"mutation policy: {len(problems)} violation(s)", file=sys.stderr)
        return 1
    print("mutation policy: conforming")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
