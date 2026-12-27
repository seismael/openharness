#!/usr/bin/env python3
"""Copy one or all bundled skills to explicitly chosen host directories."""

import argparse
import os
import re
import shutil
import sys
from pathlib import Path

IGNORED_DIRS = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".cache",
    "node_modules",
    ".git",
    "logs",
    "state",
}
IGNORED_SUFFIXES = (".pyc", ".pyo", ".log", ".sqlite", ".sqlite3", ".db", ".egg-info", ".dist-info")

BUNDLED_SKILLS = ("loop", "audit", "characterize", "enhance", "knowledge")

HOSTS = {
    "agy": {
        "user": lambda home, proj: home / ".gemini" / "antigravity-cli" / "skills",
        "project": lambda home, proj: proj / ".agents" / "skills",
    },
    "agy-ide": {
        "user": lambda home, proj: home / ".gemini" / "config" / "skills",
        "project": lambda home, proj: proj / ".agents" / "skills",
    },
    "opencode": {
        "user": lambda home, proj: home / ".config" / "opencode" / "skills",
        "project": lambda home, proj: proj / ".opencode" / "skills",
    },
    "claude": {
        "user": lambda home, proj: home / ".claude" / "skills",
        "project": lambda home, proj: proj / ".claude" / "skills",
    },
    "codex": {
        "user": lambda home, proj: home / ".agents" / "skills",
        "project": lambda home, proj: proj / ".agents" / "skills",
    },
    "gemini": {
        "user": lambda home, proj: home / ".gemini" / "skills",
        "project": lambda home, proj: proj / ".gemini" / "skills",
    },
    "agents": {
        "user": lambda home, proj: home / ".agents" / "skills",
        "project": lambda home, proj: proj / ".agents" / "skills",
    },
}


def resolve_host_skill_root(host: str, scope: str, home: Path, project: Path) -> Path:
    if host not in HOSTS:
        raise ValueError(f"Unknown host '{host}'. Supported: {', '.join(HOSTS)}")
    if scope not in ("user", "project"):
        raise ValueError("Scope must be 'user' or 'project'")
    return HOSTS[host][scope](home, project)


def report(message: str, error: bool = False) -> None:
    stream = sys.stderr if error else sys.stdout
    encoding = stream.encoding or "utf-8"
    print(message.encode(encoding, "backslashreplace").decode(encoding), file=stream)


def ignored(name: str) -> bool:
    """Exclude local caches and runtime database/log files from a copy."""
    lower = name.lower()
    base = re.sub(r"-(?:wal|shm|journal)$", "", lower)
    return name in IGNORED_DIRS or base.endswith(IGNORED_SUFFIXES)


def reject_symlink_ancestors(path: Path) -> None:
    for candidate in (path, *path.parents):
        if candidate.is_symlink():
            raise ValueError(f"Symlinks are not supported: {candidate}")


def inspect_source(source: Path) -> list[Path]:
    """Check the whole bundle before copying, including excluded entries."""
    files = []
    for directory, directories, filenames in os.walk(source, followlinks=False):
        for name in directories + filenames:
            entry = Path(directory) / name
            if entry.is_symlink():
                raise ValueError(f"Symlinks are not supported: {entry}")
            if not (entry.is_file() or entry.is_dir()):
                raise ValueError(f"Unsupported file type: {entry}")
            relative = entry.relative_to(source)
            if entry.is_file() and not any(ignored(part) for part in relative.parts):
                files.append(relative)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", help="Bundled skill directory name")
    parser.add_argument(
        "--all",
        action="store_true",
        help="Install all bundled skills (loop, audit, characterize, enhance, knowledge)",
    )
    parser.add_argument(
        "--to",
        metavar="EXACT_DESTINATION",
        help="Destination directory (for single skill: contains SKILL.md; for --all: contains skill subdirs)",
    )
    parser.add_argument(
        "--host",
        choices=list(HOSTS.keys()),
        help="Target host agent environment (resolves vendor skill discovery root)",
    )
    parser.add_argument(
        "--scope",
        choices=["user", "project"],
        default="user",
        help="Installation scope when using --host (default: user)",
    )
    parser.add_argument(
        "--home",
        type=Path,
        default=Path.home(),
        help="User home directory (used for user-scope host resolution)",
    )
    parser.add_argument(
        "--project",
        type=Path,
        default=Path.cwd(),
        help="Project root directory (used for project-scope host resolution)",
    )
    parser.add_argument("--check", action="store_true", help="Validate and report; write nothing")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite destination directory if it already exists",
    )
    args = parser.parse_args(argv)
    try:
        if bool(args.skill) == bool(args.all):
            raise ValueError("Specify exactly one of --skill <name> or --all")
        if bool(args.to) == bool(args.host):
            raise ValueError("Specify exactly one of --to <destination> or --host <host_name>")

        skills_to_install = list(BUNDLED_SKILLS) if args.all else [args.skill]
        repository = Path(os.path.abspath(__file__)).parent.parent

        destinations = []
        if args.host:
            root = resolve_host_skill_root(
                args.host,
                args.scope,
                Path(os.path.expanduser(args.home)).absolute(),
                Path(os.path.expanduser(args.project)).absolute(),
            )
            for s in skills_to_install:
                destinations.append((s, root / s))
        elif args.all:
            root = Path(os.path.expanduser(args.to)).absolute()
            for s in skills_to_install:
                destinations.append((s, root / s))
        else:
            destinations.append((args.skill, Path(os.path.expanduser(args.to)).absolute()))

        for s_name, dest in destinations:
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", s_name) or len(s_name) > 64:
                raise ValueError(
                    "Skill must be a lowercase, hyphen-separated name (up to 64 characters)"
                )
            source = repository / "skills" / s_name
            reject_symlink_ancestors(dest)
            destination = Path(os.path.abspath(dest))
            reject_symlink_ancestors(source)
            reject_symlink_ancestors(destination)
            if not source.is_dir() or not (source / "SKILL.md").is_file():
                raise ValueError(f"Bundled skill not found: {s_name}")
            if destination == source or source in destination.parents:
                raise ValueError("Destination must not be inside the source skill")
            if destination.exists() and not args.force:
                raise ValueError(
                    f"Destination already exists; refusing to overwrite: {destination}"
                )

        for s_name, dest in destinations:
            source = repository / "skills" / s_name
            destination = Path(os.path.abspath(dest))
            files = inspect_source(source)
            if args.check:
                status = "would overwrite" if destination.exists() else "would copy"
                report(f"Check passed: {status} {len(files)} files from {source} to {destination}")
                continue
            if destination.exists() and args.force:
                shutil.rmtree(destination)
            shutil.copytree(
                source,
                destination,
                ignore=lambda directory, names: [name for name in names if ignored(name)],
            )
            report(f"Installed {s_name}: {len(files)} files copied to {destination}")

        return 0
    except (OSError, ValueError) as error:
        report(f"Error: {error}", error=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
