#!/usr/bin/env python3
"""Deterministic Packet Executor (packet_mutator) for loop.packet.v1.

Executes pre-planned surgical edits from .agents/loop/plans/active_packet.json
in a single zero-token call with RFC-0018 anchor verification, whitespace-drift
healing, nearest-hunk failure diagnostics, optional verification execution, and
atomic multi-file rollback on failure. Output is capped at <= 2,500 bytes.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

MAX_RECEIPT_BYTES = 2500
HUNK_RADIUS = 6
MAX_HUNK_CHARS = 800
FORBIDDEN_TARGETS = {".git", "loop.json"}


def _compact_ws(text: str) -> tuple[str, list[int]]:
    chars: list[str] = []
    idx_map: list[int] = []
    for idx, ch in enumerate(text):
        if not ch.isspace():
            chars.append(ch)
            idx_map.append(idx)
    return "".join(chars), idx_map


def nearest_hunk(file_text: str, anchor: str) -> str:
    lines = file_text.splitlines()
    anchor_lines = [ln.strip() for ln in anchor.splitlines() if ln.strip()]
    center = 0
    if anchor_lines:
        first = anchor_lines[0]
        for idx, ln in enumerate(lines):
            if ln.strip() == first or first in ln:
                center = idx
                break
    start = max(0, center - HUNK_RADIUS)
    stop = min(len(lines), center + HUNK_RADIUS + 1)
    rendered = [f"{i + 1:5d} | {lines[i]}" for i in range(start, stop)]
    hunk = "\n".join(rendered)
    return f"{hunk[:MAX_HUNK_CHARS]}\n..." if len(hunk) > MAX_HUNK_CHARS else hunk


def resolve_anchor(file_text: str, anchor: str, replace_all: bool = False) -> dict[str, Any]:
    if not anchor:
        return {"action": "fail", "message": "empty target_anchor"}
    exact_count = file_text.count(anchor)
    if exact_count == 1 or (exact_count > 1 and replace_all):
        return {"action": "ok", "anchor": anchor, "healed": False}
    if exact_count > 1:
        return {
            "action": "fail",
            "message": f"ambiguous target_anchor ({exact_count} matches)",
            "hunk": nearest_hunk(file_text, anchor),
        }
    comp_file, file_map = _compact_ws(file_text)
    comp_anchor, _ = _compact_ws(anchor)
    if not comp_anchor:
        return {"action": "fail", "message": "whitespace-only target_anchor"}
    pos = comp_file.find(comp_anchor)
    if pos != -1 and comp_file.find(comp_anchor, pos + 1) == -1:
        start_idx = file_map[pos]
        end_idx = file_map[pos + len(comp_anchor) - 1] + 1
        return {
            "action": "heal",
            "anchor": file_text[start_idx:end_idx],
            "healed": True,
        }
    return {
        "action": "fail",
        "message": "target_anchor not found on disk (RFC-0018 violation)",
        "hunk": nearest_hunk(file_text, anchor),
    }


def _bounded_receipt(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    if len(raw.encode("utf-8")) <= MAX_RECEIPT_BYTES:
        return raw
    trimmed = dict(payload)
    trimmed["truncated"] = True
    if "hunk" in trimmed and isinstance(trimmed["hunk"], str):
        trimmed["hunk"] = trimmed["hunk"][:300] + "..."
    if "verification" in trimmed and isinstance(trimmed["verification"], list):
        for item in trimmed["verification"]:
            if isinstance(item, dict) and "detail" in item:
                item["detail"] = str(item["detail"])[:160]
    raw = json.dumps(trimmed, sort_keys=True, separators=(",", ":"))
    if len(raw.encode("utf-8")) <= MAX_RECEIPT_BYTES:
        return raw
    trimmed.pop("hunk", None)
    trimmed.pop("verification", None)
    return json.dumps(trimmed, sort_keys=True, separators=(",", ":"))[:MAX_RECEIPT_BYTES]


def _resolve_packet_path(project_dir: Path, packet_path: Path | None) -> Path:
    if packet_path is not None:
        return packet_path.resolve()
    for rel in (".agents/loop/plans/active_packet.json", ".loop/plans/active_packet.json"):
        cand = project_dir / rel
        if cand.is_file():
            return cand
    return project_dir / ".agents" / "loop" / "plans" / "active_packet.json"


def execute_packet(
    project_dir: Path,
    packet_path: Path | None = None,
    run_verify: bool = True,
    rollback_on_fail: bool = True,
    dry_run: bool = False,
    timeout_s: int = 120,
) -> tuple[int, dict[str, Any]]:
    project_dir = project_dir.resolve()
    pkt_file = _resolve_packet_path(project_dir, packet_path)
    if not pkt_file.is_file():
        return 2, {
            "schema": "loop.packet.receipt.v1",
            "ok": False,
            "status": "INVALID",
            "error": f"Packet not found: {pkt_file}",
        }
    try:
        pkt = json.loads(pkt_file.read_text(encoding="utf-8"))
    except Exception as exc:
        return 2, {
            "schema": "loop.packet.receipt.v1",
            "ok": False,
            "status": "INVALID",
            "error": f"Invalid JSON in packet: {exc}",
        }

    if not isinstance(pkt, dict) or pkt.get("schema") != "loop.packet.v1":
        return 2, {
            "schema": "loop.packet.receipt.v1",
            "ok": False,
            "status": "INVALID",
            "error": f"Invalid packet schema: {pkt.get('schema') if isinstance(pkt, dict) else type(pkt)}",
        }

    packet_id = str(pkt.get("packet_id", "PKT-000"))
    edits = pkt.get("edits")
    verify_cmds = pkt.get("verification_commands")
    if not isinstance(edits, list) or not isinstance(verify_cmds, list):
        return 2, {
            "schema": "loop.packet.receipt.v1",
            "packet_id": packet_id,
            "ok": False,
            "status": "INVALID",
            "error": "'edits' and 'verification_commands' must be lists",
        }

    backups: dict[Path, str] = {}
    staged: dict[Path, str] = {}
    modified_ranges: list[str] = []
    healed_count = 0

    for idx, edit in enumerate(edits):
        if not isinstance(edit, dict):
            return 2, {
                "schema": "loop.packet.receipt.v1",
                "packet_id": packet_id,
                "ok": False,
                "status": "INVALID",
                "error": f"Edit #{idx} must be an object",
            }
        rel_path = edit.get("path") or edit.get("file") or ""
        anchor = (
            edit.get("target_anchor")
            if "target_anchor" in edit
            else edit.get("anchor", edit.get("old_string", edit.get("old", "")))
        )
        replacement = (
            edit.get("replacement")
            if "replacement" in edit
            else edit.get("new_string", edit.get("new", ""))
        )
        replace_all = bool(edit.get("replace_all", False))

        if not rel_path or not isinstance(rel_path, str):
            return 2, {
                "schema": "loop.packet.receipt.v1",
                "packet_id": packet_id,
                "ok": False,
                "status": "INVALID",
                "error": f"Edit #{idx} missing 'path'",
            }
        target_file = (project_dir / rel_path).resolve()
        if project_dir != target_file and project_dir not in target_file.parents:
            return 2, {
                "schema": "loop.packet.receipt.v1",
                "packet_id": packet_id,
                "ok": False,
                "status": "LEASE_VIOLATION",
                "error": f"Path escapes workspace root: {rel_path}",
            }
        rel_posix = target_file.relative_to(project_dir).as_posix()
        if (
            ".git/" in f"/{rel_posix}/"
            or rel_posix.endswith("/loop.json")
            or rel_posix == "loop.json"
        ):
            return 2, {
                "schema": "loop.packet.receipt.v1",
                "packet_id": packet_id,
                "ok": False,
                "status": "LEASE_VIOLATION",
                "error": f"Single-Writer Lease forbids mutating {rel_posix}",
            }
        if not target_file.is_file():
            return 1, {
                "schema": "loop.packet.receipt.v1",
                "packet_id": packet_id,
                "ok": False,
                "status": "ANCHOR_FAILED",
                "file": rel_posix,
                "error": f"Target file does not exist: {rel_posix}",
            }

        current_text = staged.get(target_file)
        if current_text is None:
            current_text = target_file.read_text(encoding="utf-8")
            backups[target_file] = current_text

        resolution = resolve_anchor(current_text, str(anchor), replace_all=replace_all)
        if resolution["action"] == "fail":
            return 1, {
                "schema": "loop.packet.receipt.v1",
                "packet_id": packet_id,
                "ok": False,
                "status": "ANCHOR_FAILED",
                "file": rel_posix,
                "error": resolution["message"],
                "hunk": resolution.get("hunk", ""),
            }

        true_anchor = resolution["anchor"]
        if resolution.get("healed"):
            healed_count += 1
        pos = current_text.find(true_anchor)
        start_line = current_text[:pos].count("\n") + 1
        end_line = start_line + str(replacement).count("\n")
        if replace_all:
            updated_text = current_text.replace(true_anchor, str(replacement))
        else:
            updated_text = current_text.replace(true_anchor, str(replacement), 1)
        staged[target_file] = updated_text
        modified_ranges.append(f"{rel_posix}:{start_line}-{end_line}")

    if dry_run:
        return 0, {
            "schema": "loop.packet.receipt.v1",
            "packet_id": packet_id,
            "ok": True,
            "status": "DRY_RUN_OK",
            "modified_files": modified_ranges,
            "healed_anchors": healed_count,
            "verification": [],
            "truncated": False,
        }

    for target_file, updated_text in staged.items():
        target_file.write_text(updated_text, encoding="utf-8")

    verification_results: list[dict[str, Any]] = []
    verify_ok = True
    if run_verify and verify_cmds:
        with tempfile.TemporaryDirectory(prefix="ohp_pkt_pyc_") as pyc_dir:
            env = os.environ.copy()
            env["PYTHONPYCACHEPREFIX"] = pyc_dir
            for cmd in verify_cmds:
                if not isinstance(cmd, str) or not cmd.strip():
                    continue
                try:
                    proc = subprocess.run(
                        cmd,
                        cwd=str(project_dir),
                        shell=True,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=timeout_s,
                        env=env,
                    )
                    code = int(proc.returncode)
                    out_tail = (proc.stdout + "\n" + proc.stderr).strip()[-240:]
                except subprocess.TimeoutExpired:
                    code = 124
                    out_tail = f"timeout after {timeout_s}s"
                verification_results.append(
                    {"command": cmd, "exit_code": code, "detail": out_tail if code != 0 else ""}
                )
                if code != 0:
                    verify_ok = False
                    break

    if not verify_ok:
        if rollback_on_fail:
            for target_file, original_text in backups.items():
                target_file.write_text(original_text, encoding="utf-8")
            pkt["status"] = "ROLLED_BACK"
            status_label = "ROLLED_BACK"
        else:
            pkt["status"] = "VERIFY_FAILED"
            status_label = "VERIFY_FAILED"
        pkt_file.write_text(json.dumps(pkt, indent=2) + "\n", encoding="utf-8")
        return 1, {
            "schema": "loop.packet.receipt.v1",
            "packet_id": packet_id,
            "ok": False,
            "status": status_label,
            "modified_files": modified_ranges,
            "healed_anchors": healed_count,
            "verification": verification_results,
            "truncated": False,
        }

    pkt["status"] = "APPLIED"
    pkt_file.write_text(json.dumps(pkt, indent=2) + "\n", encoding="utf-8")
    return 0, {
        "schema": "loop.packet.receipt.v1",
        "packet_id": packet_id,
        "ok": True,
        "status": "APPLIED",
        "modified_files": modified_ranges,
        "healed_anchors": healed_count,
        "verification": verification_results,
        "truncated": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", type=Path, default=Path.cwd(), help="Target project root")
    parser.add_argument("--packet", type=Path, default=None, help="Path to packet JSON")
    parser.add_argument("--dry-run", action="store_true", help="Validate anchors without writing")
    parser.add_argument("--no-verify", action="store_true", help="Skip verification_commands")
    parser.add_argument(
        "--no-rollback",
        action="store_true",
        help="Keep file edits on disk even if a verification command fails",
    )
    parser.add_argument("--timeout", type=int, default=120, help="Per-command timeout in seconds")
    args = parser.parse_args(argv)

    code, receipt = execute_packet(
        project_dir=args.project_dir,
        packet_path=args.packet,
        run_verify=not args.no_verify,
        rollback_on_fail=not args.no_rollback,
        dry_run=args.dry_run,
        timeout_s=args.timeout,
    )
    print(_bounded_receipt(receipt))
    return code


if __name__ == "__main__":
    sys.exit(main())
