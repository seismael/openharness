#!/usr/bin/env python3
"""Antigravity native `Stop` hook guard for the generic `.agents/loop/` engine.

Enforces deterministic zero-compromise loop continuation and completion gates:
  - Treats `ACTIVE`, `IN_PROGRESS`, and `RUNNING` (case-insensitive) as active loop states.
  - Isolates concurrent sessions via `owner_conversation_id` so unrelated conversations
    in the same workspace are never hijacked.
  - Enforces `loop_id` parity between `loop.json` and `coverage.json` so stale ledgers
    from prior runs cannot bypass completion checks.
  - Enforces `completeness_gate.py` (schema validity, coverage exhaustion, zero open
    actionable issues, HEAD-bound executable gate receipts, and zero forbidden diff markers).
  - Logs BOTH `allow_stop` and `continue` decisions to stderr and `.agents/loop/hook_events.jsonl`.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from completeness_gate import (  # noqa: E402
    ACTIVE_STATUSES,
    COMPLETION_STATUSES,
    INACTIVE_STATUSES,
    TERMINAL_COVERAGE_STATUSES,
    evaluate_completeness,
    find_loop_dir,
    load_profile,
    normalize_coverage_status,
)

DEFAULT_MAX_CONTINUATIONS = 500
MAX_HOOK_LOG_LINES = 500
NON_CONTINUABLE_REASONS = frozenset(
    {
        "USER_CANCELED",
        "ERROR",
        "MAX_INVOCATIONS",
        "MAX_FORCED_INVOCATIONS",
        "MAX_TOKEN_BUDGET_EXCEEDED",
        "TERMINAL_CUSTOM_HOOK",
    }
)


def append_hook_event(loop_dir: Path | None, record: dict[str, Any]) -> None:
    if loop_dir is None or not loop_dir.is_dir():
        return
    log_path = loop_dir / "hook_events.jsonl"
    try:
        lines: list[str] = []
        if log_path.is_file():
            lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        lines.append(json.dumps(record, separators=(",", ":")))
        if len(lines) > MAX_HOOK_LOG_LINES:
            lines = lines[-MAX_HOOK_LOG_LINES:]
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


def _allow(
    reason: str,
    *,
    loop_dir: Path | None = None,
    conv_id: str = "",
    exec_num: int = 0,
    loop_id: str = "",
) -> dict[str, Any]:
    print(f"stop_guard: allow_stop ({reason})", file=sys.stderr)
    record: dict[str, Any] = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "event": "Stop",
        "decision": "allow_stop",
        "reason": reason,
        "conversation_id": conv_id[:12],
        "execution_num": exec_num,
    }
    if loop_id:
        record["loop_id"] = loop_id
    append_hook_event(loop_dir, record)
    return {"decision": "allow_stop"}


def _continue(
    reason: str,
    *,
    loop_dir: Path | None = None,
    conv_id: str = "",
    exec_num: int = 0,
    loop_id: str = "",
    phase: str = "active",
) -> dict[str, Any]:
    summary = reason.splitlines()[0][:180]
    print(f"stop_guard: continue ({summary})", file=sys.stderr)
    record: dict[str, Any] = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "event": "Stop",
        "decision": "continue",
        "phase": phase,
        "reason": summary,
        "conversation_id": conv_id[:12],
        "execution_num": exec_num,
    }
    if loop_id:
        record["loop_id"] = loop_id
    append_hook_event(loop_dir, record)
    return {"decision": "continue", "reason": reason}


def _count_durable_continuations(loop_dir: Path, expected_loop_id: str) -> tuple[int, int]:
    """Count durable (total_continues, min_cont_continues) across reactive wakeups.

    Antigravity resets volatile `payload["executionNum"]` back to 0 whenever an async
    subagent (`invoke_subagent`) or background `run_command` finishes and triggers a
    reactive wakeup. Counting durable `Stop -> continue` records scoped to the active
    `loop_id` ensures `min_continuations` and `max_continuations` advance monotonically.
    """
    log_path = loop_dir / "hook_events.jsonl"
    if not log_path.is_file():
        return 0, 0
    total = 0
    min_cont = 0
    try:
        rows = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return 0, 0

    for raw in rows:
        txt = raw.strip()
        if not txt:
            continue
        try:
            row = json.loads(txt)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict):
            continue
        if row.get("event") == "PreInvocation" and row.get("archived_previous_loop") is True:
            total = 0
            min_cont = 0
            continue
        if row.get("event") != "Stop" or row.get("decision") != "continue":
            continue
        row_loop_id = str(row.get("loop_id") or "").strip()
        if expected_loop_id and row_loop_id != expected_loop_id:
            continue
        total += 1
        phase = str(row.get("phase") or "").strip()
        reason_text = str(row.get("reason") or "")
        if phase == "min_cont" or "deep-exploration minimum not yet met" in reason_text:
            min_cont += 1
    return total, min_cont


def resolve_workspace(payload: dict[str, Any]) -> Path:
    env_root = os.environ.get("LOOP_WORKSPACE_ROOT")
    if env_root:
        return Path(env_root).resolve()
    ws_paths = payload.get("workspacePaths")
    if isinstance(ws_paths, list):
        for item in ws_paths:
            if isinstance(item, str) and item.strip():
                candidate = Path(item).resolve()
                if find_loop_dir(candidate) is not None:
                    return candidate
        for item in ws_paths:
            if isinstance(item, str) and item.strip():
                return Path(item).resolve()
    cwd_raw = payload.get("cwd") or os.getcwd()
    return Path(str(cwd_raw)).resolve()


def _count_open_actionable_issues(issues_path: Path) -> int:
    if not issues_path.is_file():
        return 0
    count = 0
    try:
        with issues_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                text = line.strip()
                if not text:
                    continue
                row = json.loads(text)
                if (
                    isinstance(row, dict)
                    and str(row.get("status", "")).upper() == "OPEN"
                    and bool(row.get("actionable", True))
                ):
                    count += 1
    except (OSError, json.JSONDecodeError):
        return 0
    return count


def _inspect_coverage(coverage_path: Path, expected_loop_id: str) -> tuple[bool, int, str | None]:
    """Return (complete, open_entries_count, mismatch_error)."""
    if not coverage_path.is_file():
        return False, 1, None
    try:
        data = json.loads(coverage_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False, 1, "invalid JSON in coverage.json"
    if not isinstance(data, dict):
        return False, 1, "coverage.json root is not an object"

    cov_loop_id = str(data.get("loop_id") or "").strip()
    if expected_loop_id:
        if cov_loop_id == "<loop-id>":
            return False, 1, "coverage.json loop_id is still placeholder '<loop-id>'"
        if cov_loop_id and cov_loop_id != expected_loop_id:
            return (
                False,
                1,
                f"coverage.json loop_id={cov_loop_id!r} != loop.json loop_id={expected_loop_id!r}",
            )

    complete = data.get("complete") is True
    fronts = data.get("fronts")
    if not isinstance(fronts, dict):
        return complete, (0 if complete else 1), None

    open_count = 0
    for front_val in fronts.values():
        if not isinstance(front_val, dict):
            continue
        if normalize_coverage_status(front_val.get("status")) not in TERMINAL_COVERAGE_STATUSES:
            open_count += 1
            continue
        sub_axes = front_val.get("sub_axes")
        if isinstance(sub_axes, dict):
            for axis_val in sub_axes.values():
                if (
                    isinstance(axis_val, dict)
                    and normalize_coverage_status(axis_val.get("status"))
                    not in TERMINAL_COVERAGE_STATUSES
                ):
                    open_count += 1
    return complete, open_count, None


def _has_profile(workspace: Path, loop_dir: Path) -> bool:
    return (loop_dir / "knowledge" / "profile.yaml").is_file() or (
        workspace / "docs" / "knowledge" / "profile.yaml"
    ).is_file()


def evaluate_stop(payload: dict[str, Any], workspace: Path) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "").strip()
    root_id = str(payload.get("rootConversationId") or "").strip()
    exec_raw = payload.get("executionNum", 0)
    exec_num = exec_raw if isinstance(exec_raw, int) and not isinstance(exec_raw, bool) else 0

    if conv_id and root_id and conv_id != root_id:
        return _allow(
            "subagent conversation (only root orchestrator owns the loop)",
            conv_id=conv_id,
            exec_num=exec_num,
        )

    loop_dir = find_loop_dir(workspace)
    if loop_dir is None:
        return _allow("no loop.json found", conv_id=conv_id, exec_num=exec_num)

    if (loop_dir / "STOP").exists():
        return _allow(
            "STOP sentinel present",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
        )

    termination_reason = str(payload.get("terminationReason", "")).upper()
    if termination_reason in NON_CONTINUABLE_REASONS:
        return _allow(
            f"terminationReason={termination_reason}",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
        )

    if payload.get("fullyIdle") is False:
        return _allow(
            "background tasks or subagents still running (fullyIdle=false)",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
        )

    try:
        state = json.loads((loop_dir / "loop.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return _allow(
            f"unreadable loop.json: {exc}",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
        )

    if not isinstance(state, dict):
        return _allow(
            "loop.json root is not an object",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
        )

    # Cross-session isolation: never hijack unrelated conversations in the same workspace.
    owner_id = str(state.get("owner_conversation_id") or "").strip()
    if owner_id and conv_id and conv_id != owner_id:
        return _allow(
            f"loop owned by conversation {owner_id[:8]} (current={conv_id[:8]})",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
        )

    env_cap = os.environ.get("LOOP_MAX_CONTINUATIONS")
    if env_cap and env_cap.isdigit():
        max_continuations = int(env_cap)
    else:
        raw_cap = state.get("max_continuations", DEFAULT_MAX_CONTINUATIONS)
        max_continuations = (
            raw_cap
            if isinstance(raw_cap, int) and not isinstance(raw_cap, bool) and raw_cap >= 0
            else DEFAULT_MAX_CONTINUATIONS
        )

    raw_status = str(state.get("status", "")).strip()
    status = raw_status.upper()

    if status in INACTIVE_STATUSES:
        return _allow(
            f"loop status is {status}",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
        )

    if not status:
        return _allow(
            "loop status is unset",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
        )

    loop_id = str(state.get("loop_id") or "").strip()
    total_durable, min_cont_durable = _count_durable_continuations(loop_dir, loop_id)
    effective_total = max(exec_num, total_durable)
    effective_audit_passes = max(exec_num, min_cont_durable)

    if effective_total >= max_continuations:
        return _allow(
            f"continuation count {effective_total} (executionNum={exec_num}) reached cap {max_continuations}",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
            loop_id=loop_id,
        )

    if status not in ACTIVE_STATUSES and status not in COMPLETION_STATUSES:
        return _continue(
            f"Invalid loop.json status {raw_status!r} rejected by stop_guard. "
            "Set status to 'ACTIVE' to continue work or 'STOPPED' if explicitly halted by user.",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
            loop_id=loop_id,
            phase="status_reject",
        )

    open_actionable = _count_open_actionable_issues(loop_dir / "issues.jsonl")
    cov_complete, open_fronts, cov_mismatch = _inspect_coverage(loop_dir / "coverage.json", loop_id)

    raw_min = state.get("min_continuations", 0)
    min_continuations = (
        raw_min
        if isinstance(raw_min, int) and not isinstance(raw_min, bool) and raw_min >= 0
        else 0
    )
    has_prof = _has_profile(workspace, loop_dir)
    if has_prof:
        profile, _ = load_profile(workspace, loop_dir)
        if isinstance(profile, dict) and isinstance(profile.get("completion"), dict):
            prof_min = profile["completion"].get("min_continuations", 0)
            if (
                isinstance(prof_min, int)
                and not isinstance(prof_min, bool)
                and prof_min > min_continuations
            ):
                min_continuations = prof_min

    rel_stop = f"{loop_dir.relative_to(workspace)}/STOP"

    if status in COMPLETION_STATUSES:
        if cov_mismatch:
            return _continue(
                f"Premature {status} REJECTED by stop_guard ({cov_mismatch}). "
                "Update coverage.json for the active loop_id and verify every front before closing. "
                f"(Continuation {effective_total + 1}/{max_continuations}; create {rel_stop} to stop cleanly.)",
                loop_dir=loop_dir,
                conv_id=conv_id,
                exec_num=exec_num,
                loop_id=loop_id,
                phase="ledger_reject",
            )
        if open_actionable > 0 or not cov_complete or open_fronts > 0:
            return _continue(
                f"Premature {status} REJECTED by stop_guard "
                f"(open_actionable_issues={open_actionable}, coverage_complete={cov_complete}, "
                f"open_coverage_entries={open_fronts}). Reset status to ACTIVE and finish all "
                f"open fronts/issues before closing. (Continuation {effective_total + 1}/{max_continuations}; "
                f"create {rel_stop} to stop cleanly.)",
                loop_dir=loop_dir,
                conv_id=conv_id,
                exec_num=exec_num,
                loop_id=loop_id,
                phase="ledger_reject",
            )
        if effective_audit_passes < min_continuations:
            return _continue(
                f"Premature {status} REJECTED by stop_guard: deep-exploration minimum not yet met "
                f"(audit_passes={effective_audit_passes} < min_continuations={min_continuations}, "
                f"executionNum={exec_num}). "
                "Do NOT close early. Reset status to ACTIVE and run a fresh adversarial audit pass "
                "(read-only subagents verifying 100% spec-to-code wiring: zero print-and-exit daemon "
                "main() skeletons, zero orphan SQL tables without live queries, zero hardcoded [] or "
                "flag-echoing route/CLI stubs, zero `let _ =` dead boot calls, and full deploy/UI wiring). "
                f"(Continuation {effective_total + 1}/{max_continuations}; create {rel_stop} to stop cleanly.)",
                loop_dir=loop_dir,
                conv_id=conv_id,
                exec_num=exec_num,
                loop_id=loop_id,
                phase="min_cont",
            )
        if has_prof:
            verdict = evaluate_completeness(workspace)
            if not verdict["ok"]:
                summary = "; ".join(verdict["reasons"][:3])
                return _continue(
                    f"Loop completion blocked by completeness_gate: {summary}. "
                    "Resolve every failing check and run `completeness_gate.py --project-dir . --run-gates` "
                    "before marking DONE.",
                    loop_dir=loop_dir,
                    conv_id=conv_id,
                    exec_num=exec_num,
                    loop_id=loop_id,
                    phase="gate_reject",
                )
        return _allow(
            "coverage complete, zero open issues, min_continuations met, completeness gate OK",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
            loop_id=loop_id,
        )

    # status is in ACTIVE_STATUSES ("ACTIVE", "IN_PROGRESS", "RUNNING")
    if cov_mismatch is None and open_actionable == 0 and cov_complete and open_fronts == 0:
        if effective_audit_passes < min_continuations:
            return _continue(
                f"Loop is {status} and deep-exploration minimum not yet met "
                f"(audit_passes={effective_audit_passes} < min_continuations={min_continuations}, "
                f"executionNum={exec_num}). "
                "Spawn a fresh adversarial audit pass (read-only subagents auditing every changed/new "
                "binary, SQL table, route, CLI command, BPF/kernel hook, UI view, and deploy manifest "
                "for facade stubs, hardcoded [] responses, or unwired `let _ =` boot shims) and fix "
                "every real gap end-to-end. "
                f"(Continuation {effective_total + 1}/{max_continuations}; create {rel_stop} to stop cleanly.)",
                loop_dir=loop_dir,
                conv_id=conv_id,
                exec_num=exec_num,
                loop_id=loop_id,
                phase="min_cont",
            )
        if has_prof:
            verdict = evaluate_completeness(workspace)
            if not verdict["ok"]:
                summary = "; ".join(verdict["reasons"][:3])
                return _continue(
                    f"Loop completion blocked by completeness_gate: {summary}. "
                    "Resolve every failing check and record fresh gate receipts before stopping.",
                    loop_dir=loop_dir,
                    conv_id=conv_id,
                    exec_num=exec_num,
                    loop_id=loop_id,
                    phase="gate_reject",
                )
        return _allow(
            "coverage complete and zero open actionable issues",
            loop_dir=loop_dir,
            conv_id=conv_id,
            exec_num=exec_num,
            loop_id=loop_id,
        )

    step = state.get("step", state.get("iteration", "?"))
    resume = state.get("resume_pointer")
    if isinstance(resume, dict):
        front = resume.get("front", "unknown")
        axis = resume.get("axis", "unknown")
        ptr_desc = f"{front} / {axis}"
    else:
        ptr_desc = str(resume or "next actionable front")

    mismatch_note = f", ledger_warning={cov_mismatch}" if cov_mismatch else ""
    return _continue(
        f"Loop is {status} (step={step}, open_actionable_issues={open_actionable}, "
        f"coverage_complete={cov_complete}{mismatch_note}). Do NOT emit a text-only checkpoint "
        f"while active and do NOT split remaining work into deferred phases. Continue immediately "
        f"from resume_pointer ({ptr_desc}): implement, verify real gates, commit locally, update "
        f"loop.json/issues.jsonl/coverage.json/receipts.json, and chain the next step. "
        f"(Continuation {effective_total + 1}/{max_continuations}; create {rel_stop} to stop cleanly.)",
        loop_dir=loop_dir,
        conv_id=conv_id,
        exec_num=exec_num,
        loop_id=loop_id,
        phase="active",
    )


def main() -> int:
    try:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
        if not isinstance(payload, dict):
            payload = {}
    except json.JSONDecodeError:
        payload = {}

    workspace = resolve_workspace(payload)
    decision = evaluate_stop(payload, workspace)
    print(json.dumps(decision))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
