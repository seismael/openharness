"""Anonymize candidate deliverables and record an adoption choice (RFC-0010)."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from .. import jsonio
from ..digest import sha256_file
from ..errors import EXIT_FINDINGS, EXIT_OK, EXIT_USAGE, OpenHarnessError
from ..schemas import SELECTION

HELP = "anonymize candidates and record a choice"
DESCRIPTION = "Anonymize candidates and record a choice."

SKIP_SUFFIXES = (".receipt.json", ".selection.json", ".mapping.json")
CONTRACT = SELECTION


def bounded(payload: dict[str, Any]) -> str:
    return jsonio.bounded(payload, (jsonio.shrink,))


def discover(directory: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(directory.iterdir()):
        if not path.is_file():
            continue
        if path.name.endswith(SKIP_SUFFIXES) or path.name in {
            "selection.json",
            "mapping.json",
        }:
            continue
        files.append(path)
    return files


def anonymize(files: list[Path]) -> dict[str, dict[str, Any]]:
    """Name candidates by content order so the label carries no authoring signal."""
    hashed = [(sha256_file(path), path) for path in files]
    hashed.sort(key=lambda item: item[0])
    anon: dict[str, dict[str, Any]] = {}
    for index, (digest_value, path) in enumerate(hashed):
        label = f"cand-{chr(ord('a') + index)}" if index < 26 else f"cand-{index + 1}"
        anon[label] = {"path": path, "sha256": digest_value}
    return anon


def missing_receipt(directory: Path, chosen: str) -> list[str]:
    """Return the chosen candidate when its probe receipt is absent."""
    name = chosen
    mapping_path = directory / "mapping.json"
    if mapping_path.is_file():
        mapping = jsonio.read_json(mapping_path, "mapping")
        if isinstance(mapping, dict) and isinstance(mapping.get(chosen), str):
            name = mapping[chosen]
    return [] if (directory / f"{name}.receipt.json").is_file() else [name]


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--candidates", required=True, help="Directory holding candidate outputs")
    parser.add_argument("--choose", help="Anonymous candidate id to adopt")
    parser.add_argument("--reason", default="", help="Observation supporting the choice")
    parser.add_argument("--unseal", action="store_true", help="Print the sealed mapping")
    parser.add_argument(
        "--allow-unprobed",
        action="store_true",
        help="Permit choosing a candidate without a probe receipt (recorded as unproven)",
    )


def run(args: argparse.Namespace) -> int:
    directory = Path(args.candidates)
    if not directory.is_dir():
        print(jsonio.spaced({"schema": CONTRACT, "ok": False, "error": "not a directory"}))
        return EXIT_USAGE

    selection_path = directory / "selection.json"
    mapping_path = directory / "mapping.json"

    if args.unseal:
        if not mapping_path.is_file():
            print(jsonio.spaced({"schema": CONTRACT, "ok": False, "error": "no seal"}))
            return EXIT_USAGE
        try:
            print(mapping_path.read_text(encoding="utf-8-sig").strip())
        except OSError as error:
            print(
                jsonio.spaced(
                    {"schema": CONTRACT, "ok": False, "error": f"cannot read seal: {error}"}
                )
            )
            return EXIT_USAGE
        return EXIT_OK

    files = discover(directory)
    if not files:
        print(jsonio.spaced({"schema": CONTRACT, "ok": False, "error": "no candidates"}))
        return EXIT_USAGE

    if not selection_path.is_file():
        anon = anonymize(files)
        mapping = {label: str(entry["path"].name) for label, entry in anon.items()}
        jsonio.write_text(mapping_path, jsonio.pretty(mapping) + "\n")
        selection: dict[str, Any] = {
            "schema": CONTRACT,
            "count": len(anon),
            "candidates": [
                {
                    "id": label,
                    "sha256": entry["sha256"],
                    "size": entry["path"].stat().st_size,
                }
                for label, entry in anon.items()
            ],
            "chosen": None,
            "reason": "",
            "mode": "existing-output",
            "ok": True,
        }
        jsonio.write_text(selection_path, jsonio.pretty(selection) + "\n")
        print(bounded(selection))
        return EXIT_OK

    try:
        selection = jsonio.read_json(selection_path, "selection")
    except OpenHarnessError as error:
        print(jsonio.spaced({"schema": CONTRACT, "ok": False, "error": error.message}))
        return EXIT_USAGE
    if not isinstance(selection, dict):
        print(
            jsonio.spaced({"schema": CONTRACT, "ok": False, "error": "selection must be an object"})
        )
        return EXIT_USAGE
    if not args.choose:
        print(bounded(selection))
        return EXIT_OK

    valid = {item["id"] for item in selection.get("candidates", [])}
    if args.choose not in valid:
        print(
            jsonio.spaced(
                {
                    "schema": CONTRACT,
                    "ok": False,
                    "error": f"unknown candidate {args.choose}",
                }
            )
        )
        return EXIT_USAGE
    if not args.reason.strip():
        print(jsonio.spaced({"schema": CONTRACT, "ok": False, "error": "reason required"}))
        return EXIT_USAGE

    try:
        missing = missing_receipt(directory, args.choose)
    except OpenHarnessError as error:
        print(jsonio.spaced({"schema": CONTRACT, "ok": False, "error": error.message}))
        return EXIT_USAGE
    if missing and not args.allow_unprobed:
        print(
            jsonio.spaced(
                {
                    "schema": CONTRACT,
                    "ok": False,
                    "error": "candidate lacks a probe receipt",
                    "missing": missing,
                }
            )
        )
        return EXIT_FINDINGS

    selection["chosen"] = args.choose
    selection["reason"] = args.reason.strip()
    selection["mode"] = "existing-output"
    selection["unproven"] = bool(missing)
    selection["ok"] = True
    try:
        jsonio.write_text(selection_path, jsonio.pretty(selection) + "\n")
    except OSError as error:
        print(
            jsonio.spaced(
                {"schema": CONTRACT, "ok": False, "error": f"cannot write selection: {error}"}
            )
        )
        return EXIT_USAGE
    print(bounded(selection))
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    configure(parser)
    return run(parser.parse_args(argv))
