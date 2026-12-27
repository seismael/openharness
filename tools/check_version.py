#!/usr/bin/env python3
"""Prove that every shipped metadata surface declares one version."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT_VERSION = re.compile(r'(?ms)^\[project\].*?^version\s*=\s*"([^"]+)"')
PACKAGE_VERSION = re.compile(r'^__version__\s*=\s*"([^"]+)"', re.MULTILINE)
CITATION_VERSION = re.compile(r"^version:\s*(\S+)", re.MULTILINE)
MCP_VERSION = re.compile(r'"serverInfo":\s*\{[^}]*"version":\s*"([^"]+)"')


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def declared_versions() -> dict[str, str]:
    """Return the version each metadata surface declares."""
    plugin = json.loads(read(".claude-plugin/plugin.json"))
    marketplace = json.loads(read("marketplace.json"))
    try:
        lock = json.loads(read("harness.lock"))
    except (OSError, ValueError):
        lock = {}
    package = PACKAGE_VERSION.search(read("skills/loop/scripts/openharness/__init__.py"))
    project = PROJECT_VERSION.search(read("pyproject.toml"))
    citation = CITATION_VERSION.search(read("CITATION.cff"))
    mcp = MCP_VERSION.search(read("tools/mcp_server.py"))
    plugins = marketplace.get("plugins") or []
    first = plugins[0] if isinstance(plugins, list) and plugins else {}
    generator = lock.get("generator") if isinstance(lock, dict) else {}
    versions = {
        "pyproject.toml": project.group(1) if project else "",
        "openharness.__version__": package.group(1) if package else "",
        "marketplace.json": str(first.get("version", "")) if isinstance(first, dict) else "",
        ".claude-plugin/plugin.json": str(plugin.get("version", "")),
        "CITATION.cff": citation.group(1) if citation else "",
        "tools/mcp_server.py": mcp.group(1) if mcp else "",
        "harness.lock": str(generator.get("version", "")) if isinstance(generator, dict) else "",
    }
    return versions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Release tag that must match the declared version")
    args = parser.parse_args(argv)

    versions = declared_versions()
    expected = versions["pyproject.toml"]
    problems = [
        f"{name}: {value or 'missing'} != {expected or 'missing'}"
        for name, value in versions.items()
        if value != expected or not value
    ]
    if not expected:
        problems.append("pyproject.toml: no project version")
    if args.tag:
        tag = args.tag[1:] if args.tag.startswith("v") else args.tag
        if tag != expected:
            problems.append(f"tag: {args.tag} != {expected}")
    if problems:
        print("Version check failed:\n" + "\n".join(f"- {problem}" for problem in problems))
        return 1
    print(f"Version check passed: {expected}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
