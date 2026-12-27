#!/usr/bin/env python3
"""Zero-dependency Model Context Protocol (MCP) server for Open Harness Protocol (OHP).

Exposes .agents/loop state, moves, and verification tools to MCP-compatible
IDEs and agents (Cursor, Windsurf, Claude Desktop, Antigravity).
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

MAX_MCP_BYTES = 2500


def _bounded_json(payload: dict) -> str:
    rendered = json.dumps(payload, indent=2)
    if len(rendered.encode("utf-8")) <= MAX_MCP_BYTES:
        return rendered
    compact = json.dumps(payload, separators=(",", ":"))
    if len(compact.encode("utf-8")) <= MAX_MCP_BYTES:
        return compact
    trimmed = dict(payload)
    trimmed["truncated"] = True
    if "entries" in trimmed and isinstance(trimmed["entries"], list):
        entries = list(trimmed["entries"])
        while (
            entries
            and len(
                json.dumps({**trimmed, "entries": entries}, separators=(",", ":")).encode("utf-8")
            )
            > MAX_MCP_BYTES
        ):
            entries.pop(0)
        trimmed["entries"] = entries
        out = json.dumps(trimmed, separators=(",", ":"))
        if len(out.encode("utf-8")) <= MAX_MCP_BYTES:
            return out
    # Progressively drop largest non-essential keys while preserving valid JSON <= MAX_MCP_BYTES
    for key in sorted(
        (k for k in trimmed if k not in ("truncated", "status", "error", "schema")),
        key=lambda k: len(json.dumps(trimmed[k], separators=(",", ":")).encode("utf-8")),
        reverse=True,
    ):
        trimmed.pop(key, None)
        out = json.dumps(trimmed, separators=(",", ":"))
        if len(out.encode("utf-8")) <= MAX_MCP_BYTES:
            return out
    return json.dumps(
        {"truncated": True, "error": "payload exceeded 2500-byte cap"}, separators=(",", ":")
    )


def get_loop_dir(root: Path) -> Path:
    for relative in (".agents/loop", ".loop"):
        candidate = root / relative
        if candidate.is_dir():
            return candidate
    return root / ".agents" / "loop"


def get_knowledge_dir(root: Path) -> Path:
    for relative in (
        ".agents/knowledge",
        ".agents/loop/knowledge",
        ".loop/knowledge",
        "docs/knowledge",
    ):
        candidate = root / relative
        if candidate.is_dir():
            return candidate
    return root / ".agents" / "knowledge"


def tool_loop_status(root: Path, _args: dict) -> dict:
    loop_dir = get_loop_dir(root)
    state_file = loop_dir / "loop.json"
    if not state_file.is_file():
        return {
            "error": f"No active loop found at {state_file}. Initialize .agents/loop or run skills/loop/scripts/init_loop.py first."
        }
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        iteration = data.get("iteration")
        if iteration is None:
            iteration = data.get("step", 0)
        champion = data.get("champion")
        if champion is None:
            champion = data.get("incumbent", {})
        active_front = data.get("active_front")
        if not active_front:
            resume_pointer = data.get("resume_pointer")
            if isinstance(resume_pointer, dict):
                active_front = resume_pointer.get("front", "orient")
            else:
                active_front = "orient"
        res: dict[str, Any] = {
            "status": data.get("status", "unknown"),
            "iteration": iteration,
            "champion": champion,
            "active_front": active_front,
            "loop_path": str(loop_dir),
            "knowledge_path": str(get_knowledge_dir(root)),
        }
        cov_file = loop_dir / "coverage.json"
        if cov_file.is_file():
            cov = json.loads(cov_file.read_text(encoding="utf-8"))
            fronts = cov.get("fronts", {}) if isinstance(cov, dict) else {}
            term = sum(
                1
                for f in fronts.values()
                if isinstance(f, dict)
                and str(f.get("status", "")).upper() in ("ADOPTED", "COVERED-EXHAUSTED", "NA")
            )
            res["coverage_summary"] = {
                "total_fronts": len(fronts),
                "terminal_fronts": term,
                "unexplored_fronts": len(fronts) - term,
            }
        active_pkt = loop_dir.joinpath("plans", "active_packet.json")
        if active_pkt.is_file():
            packet_obj = json.loads(active_pkt.read_text(encoding="utf-8"))
            if isinstance(packet_obj, dict):
                res["active_packet"] = {
                    "packet_id": packet_obj.get("packet_id"),
                    "status": packet_obj.get("status"),
                    "front": packet_obj.get("front"),
                }
        env_file = loop_dir / "env.json"
        if env_file.is_file():
            env = json.loads(env_file.read_text(encoding="utf-8"))
            if isinstance(env, dict):
                res["discovered_skills"] = sorted(list((env.get("discovered_skills") or {}).keys()))
                res["discovered_mcps"] = sorted(list((env.get("discovered_mcps") or {}).keys()))
                if isinstance(env.get("orchestration"), dict):
                    res["orchestration"] = env["orchestration"]
                res["model_routing"] = {
                    k: v.get("model_tier")
                    for k, v in (env.get("model_routing") or {}).items()
                    if isinstance(v, dict)
                }
        return res
    except Exception as exc:
        return {"error": f"Failed to parse loop state: {exc}"}


def tool_loop_step(root: Path, _args: dict) -> dict:
    loop_dir = get_loop_dir(root)
    moves_file = loop_dir / "plans" / "next_moves.json"
    if not moves_file.is_file():
        return {
            "queue_empty": True,
            "directive": "Escalate to First-Principles Diagnostics (diagnose/research front) to replenish next_moves.json.",
        }
    try:
        moves = json.loads(moves_file.read_text(encoding="utf-8"))
        if not isinstance(moves, list) or not moves:
            return {
                "queue_empty": True,
                "directive": "Escalate to First-Principles Diagnostics to synthesize 2-3 new hypotheses.",
            }
        top_move = moves[0]
        return {
            "queue_empty": False,
            "next_move": top_move,
            "remaining_queue_length": len(moves) - 1,
        }
    except Exception as exc:
        return {"error": f"Failed to read next_moves.json: {exc}"}


def tool_loop_journal(root: Path, args: dict) -> dict:
    limit = args.get("limit", 5)
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        return {"error": "limit must be an integer 1..100"}
    loop_dir = get_loop_dir(root)
    journal_file = loop_dir / "journal.jsonl"
    if not journal_file.is_file():
        return {"entries": [], "count": 0}
    try:
        lines = [
            line.strip()
            for line in journal_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        recent = [json.loads(line) for line in lines[-limit:]]
        return {"entries": recent, "total_recorded": len(lines)}
    except Exception as exc:
        return {"error": f"Failed to parse journal.jsonl: {exc}"}


def tool_loop_verify(root: Path, _args: dict) -> dict:
    profile_file = get_knowledge_dir(root) / "profile.yaml"
    if not profile_file.is_file():
        return {
            "error": "Missing profile.yaml in the project knowledge root "
            "(.agents/knowledge, with legacy fallbacks)."
        }
    return {
        "status": "declared",
        "verified": False,
        "message": "This surface does not execute the pipeline. Run the commands declared in profile.yaml under projection wrapping, then record the receipt.",
    }


def tool_loop_packet(root: Path, args: dict) -> dict:
    action = str((args or {}).get("action", "status"))
    packet_file = get_loop_dir(root) / "plans" / "active_packet.json"
    if action == "status":
        if not packet_file.is_file():
            return {"error": f"No active packet found at {packet_file}"}
        try:
            return json.loads(packet_file.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"error": f"Failed to parse active_packet.json: {exc}"}
    if action in ("dry_run", "apply"):
        scripts_dir = Path(__file__).resolve().parent.parent / "skills" / "loop" / "scripts"
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        from apply_packet import execute_packet

        _, receipt = execute_packet(
            project_dir=root,
            packet_path=packet_file,
            run_verify=bool((args or {}).get("verify", True)),
            rollback_on_fail=bool((args or {}).get("rollback_on_fail", True)),
            dry_run=(action == "dry_run"),
        )
        return receipt
    return {"error": f"Invalid action '{action}' (expected 'status', 'dry_run', or 'apply')"}


TOOLS: dict[str, dict[str, Any]] = {
    "loop_status": {
        "description": "Inspect active champion, iteration, current front, coverage, skills, and status of the autonomous loop.",
        "inputSchema": {"type": "object", "properties": {}},
        "handler": tool_loop_status,
    },
    "loop_step": {
        "description": "Get the highest Expected-Value move from next_moves.json or replenishment directive.",
        "inputSchema": {"type": "object", "properties": {}},
        "handler": tool_loop_step,
    },
    "loop_journal": {
        "description": "Read recent chronological audit entries and receipts from journal.jsonl.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 5}},
        },
        "handler": tool_loop_journal,
    },
    "loop_verify": {
        "description": "Check verification readiness and rules from repository profile.yaml.",
        "inputSchema": {"type": "object", "properties": {}},
        "handler": tool_loop_verify,
    },
    "loop_packet": {
        "description": "Inspect, dry-run validate, or deterministically apply .agents/loop/plans/active_packet.json (loop.packet.v1).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "dry_run", "apply"],
                    "default": "status",
                },
                "verify": {"type": "boolean", "default": True},
                "rollback_on_fail": {"type": "boolean", "default": True},
            },
        },
        "handler": tool_loop_packet,
    },
}


def handle_request(request: dict, root: Path) -> dict | None:
    if not isinstance(request, dict):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "Invalid Request"},
        }
    msg_id = request.get("id")
    method = request.get("method")
    params = request.get("params", {})
    if not isinstance(params, dict):
        if msg_id is None:
            return None
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32602, "message": "Invalid params"},
        }

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "openharness-mcp", "version": "0.2.0"},
            },
        }

    if method == "tools/list":
        tools_list = [
            {
                "name": name,
                "description": spec["description"],
                "inputSchema": spec["inputSchema"],
            }
            for name, spec in TOOLS.items()
        ]
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": tools_list}}

    if method == "tools/call":
        tool_name = params.get("name")
        raw_args = params.get("arguments")
        arguments = {} if raw_args is None else raw_args
        if not isinstance(arguments, dict):
            if msg_id is None:
                return None
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32602, "message": "arguments must be an object"},
            }
        if tool_name not in TOOLS:
            if msg_id is None:
                return None
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
            }
        result = TOOLS[tool_name]["handler"](root, arguments)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {"content": [{"type": "text", "text": _bounded_json(result)}]},
        }

    if msg_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not supported: {method}"},
    }


def main() -> None:
    root = Path(
        os.environ.get(
            "OPENHARNESS_ROOT",
            os.environ.get("AGENTIC_LOOP_ROOT", os.environ.get("OPENLOOP_ROOT", os.getcwd())),
        )
    ).resolve()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue
        try:
            response = handle_request(request, root)
        except (OSError, ValueError, TypeError) as error:
            response = {
                "jsonrpc": "2.0",
                "id": request.get("id") if isinstance(request, dict) else None,
                "error": {"code": -32603, "message": str(error)},
            }
        if response is None:
            continue
        sys.stdout.write(json.dumps(response) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
