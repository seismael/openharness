#!/usr/bin/env python3
"""Copy one bundled skill to an explicitly chosen, new directory."""

import argparse
import hashlib
import os
import re
import shutil
import sys
import tempfile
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


def report(message, error=False):
    stream = sys.stderr if error else sys.stdout
    encoding = stream.encoding or "utf-8"
    print(message.encode(encoding, "backslashreplace").decode(encoding), file=stream)


def ignored(name):
    """Exclude local caches and runtime database/log files from a copy."""
    lower = name.lower()
    base = re.sub(r"-(?:wal|shm|journal)$", "", lower)
    return name in IGNORED_DIRS or base.endswith(IGNORED_SUFFIXES)


def reject_symlink_ancestors(path):
    for candidate in (path, *path.parents):
        if candidate.is_symlink():
            raise ValueError(f"Symlinks are not supported: {candidate}")


def inspect_source(source):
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", required=True, help="Bundled skill directory name")
    parser.add_argument(
        "--to",
        required=True,
        metavar="EXACT_DESTINATION",
        help="New directory that will contain SKILL.md",
    )
    parser.add_argument("--check", action="store_true", help="Validate and report; write nothing")
    parser.add_argument(
        "--sync",
        action="store_true",
        help="Atomically replace an existing destination directory from the bundled skill",
    )
    parser.add_argument(
        "--diff",
        action="store_true",
        help="Verify existing destination matches bundled skill byte-for-byte; exit 1 on drift",
    )
    args = parser.parse_args(argv)
    try:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.skill) or len(args.skill) > 64:
            raise ValueError(
                "Skill must be a lowercase, hyphen-separated name (up to 64 characters)"
            )
        repository = Path(os.path.abspath(__file__)).parent.parent
        source = repository / "skills" / args.skill
        requested_destination = Path(os.path.expanduser(args.to)).absolute()
        reject_symlink_ancestors(requested_destination)
        destination = Path(os.path.abspath(requested_destination))
        reject_symlink_ancestors(source)
        reject_symlink_ancestors(destination)
        if not source.is_dir() or not (source / "SKILL.md").is_file():
            raise ValueError(f"Bundled skill not found: {args.skill}")
        if destination == source or source in destination.parents:
            raise ValueError("Destination must not be inside the source skill")
        files = inspect_source(source)

        if args.diff:
            if not destination.is_dir():
                report(f"Drift: destination missing or not a directory: {destination}", error=True)
                return 1
            dest_files = inspect_source(destination)
            src_map = {
                rel.as_posix(): hashlib.sha256((source / rel).read_bytes()).hexdigest()
                for rel in files
            }
            dst_map = {
                rel.as_posix(): hashlib.sha256((destination / rel).read_bytes()).hexdigest()
                for rel in dest_files
            }
            if src_map != dst_map:
                only_src = sorted(set(src_map) - set(dst_map))
                only_dst = sorted(set(dst_map) - set(src_map))
                changed = sorted(
                    k for k in (set(src_map) & set(dst_map)) if src_map[k] != dst_map[k]
                )
                report(
                    f"Drift detected in {args.skill} ({destination}): "
                    f"missing={only_src}, extra={only_dst}, modified={changed}",
                    error=True,
                )
                return 1
            report(f"In sync: {args.skill} ({len(files)} files match {destination})")
            return 0

        if destination.exists() and not args.sync:
            raise ValueError(f"Destination already exists; refusing to overwrite: {destination}")
        if destination.exists() and not destination.is_dir():
            raise ValueError(f"Destination exists and is not a directory: {destination}")

        if args.check:
            verb = "sync" if (args.sync and destination.exists()) else "copy"
            report(f"Check passed: would {verb} {len(files)} files from {source} to {destination}")
            return 0

        if args.sync and destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            staging_root = Path(
                tempfile.mkdtemp(prefix=f".{args.skill}_stage_", dir=str(destination.parent))
            )
            staged = staging_root / args.skill
            backup = staging_root / "backup"
            try:
                shutil.copytree(
                    source,
                    staged,
                    ignore=lambda directory, names: [name for name in names if ignored(name)],
                )
                destination.rename(backup)
                staged.rename(destination)
            except Exception:
                if not destination.exists() and backup.exists():
                    backup.rename(destination)
                raise
            finally:
                shutil.rmtree(staging_root, ignore_errors=True)
            report(f"Synced {args.skill}: {len(files)} files updated at {destination}")
            return 0

        shutil.copytree(
            source,
            destination,
            ignore=lambda directory, names: [name for name in names if ignored(name)],
        )
        report(f"Installed {args.skill}: {len(files)} files copied to {destination}")
        return 0
    except (OSError, ValueError) as error:
        report(f"Error: {error}", error=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
