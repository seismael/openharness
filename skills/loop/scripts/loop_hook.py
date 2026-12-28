#!/usr/bin/env python3
"""Antigravity `PreInvocation` and `PreToolUse` lifecycle hooks for OpenHarness loops.

Follows the strict Antigravity protojson hook contracts:
  - `PreInvocation` (`invocationNum == 0` only):
      1. When the user explicitly invokes `/loop` (and is not requesting a stop or `/plan`),
         auto-clears any stale `.agents/loop/STOP` sentinel, binds `owner_conversation_id`
         to `conversationId`, and normalizes `IN_PROGRESS` -> `ACTIVE`.
      2. For the owning conversation of an active loop, injects one compact (`<= 160` token)
         state digest at turn start (`invocationNum == 0`), debounced per turn so context
         compaction never causes frontier amnesia.
  - `PreToolUse` (`write_file` / `edit_file` targeting `loop.json`):
      1. Prevents another conversation from mutating an active loop owned by a different
         `owner_conversation_id`.
      2. Prevents writing staged/phased front identifiers (`phase1_*`, `stage2_*`).
      3. Blocks premature transitions to `DONE` / `COMPLETED` until `completeness_gate.py`
         verifies 100% completion (`loop_id` parity, 0 open issues/fronts, HEAD-bound
         `receipts.json`, and 0 forbidden diff markers).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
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
    evaluate_completeness,
    find_loop_dir,
    load_profile,
)
from stop_guard import (  # noqa: E402
    _count_durable_continuations,
    _count_open_actionable_issues,
    _inspect_coverage,
    append_hook_event,
    resolve_workspace,
)

LOOP_CMD_RE = re.compile(r"^\s*(?:/goal\s+)?/loop(?:\s|$|\")", re.IGNORECASE)
PLAN_CMD_RE = re.compile(r"^\s*/plan\b", re.IGNORECASE)
STOP_INTENT_RE = re.compile(
    r"(?:\bstop\s+the\s+loop\b|\bpause\s+the\s+loop\b|touch\s+\S*STOP\b)",
    re.IGNORECASE,
)
PHASED_FRONT_RE = re.compile(r"^(?:phase|stage|milestone)[_-]?\d+(?:$|[^0-9a-zA-Z])", re.IGNORECASE)
SHELL_DONE_RE = re.compile(r"""["']?(?:DONE|COMPLETED)["']?""", re.IGNORECASE)
SHELL_MUTATOR_RE = re.compile(
    r"(?:\b(?:python3?|jq|sed|perl|node|ruby|tee|cp|mv)\b|>|<<)",
    re.IGNORECASE,
)


def _is_explicit_loop_activation(user_input: str) -> bool:
    if not user_input:
        return False
    text = user_input.strip()
    m = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    if PLAN_CMD_RE.search(text) or STOP_INTENT_RE.search(text):
        return False
    return bool(LOOP_CMD_RE.search(text))


def handle_pre_invocation(payload: dict[str, Any], workspace: Path) -> dict[str, Any]:
    invocation_num = payload.get("invocationNum", 0)
    if invocation_num != 0:
        return {}

    conv_id = str(payload.get("conversationId") or "").strip()
    root_id = str(payload.get("rootConversationId") or "").strip()
    if conv_id and root_id and conv_id != root_id:
        return {}

    loop_dir = find_loop_dir(workspace)
    if loop_dir is None:
        return {}

    last_input = str(payload.get("lastUserInput") or "")
    explicit_loop = _is_explicit_loop_activation(last_input)
    loop_json_path = loop_dir / "loop.json"

    try:
        state = json.loads(loop_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(state, dict):
        return {}

    mutated = False
    removed_stop = False
    archived_prev = False

    if explicit_loop:
        stop_file = loop_dir / "STOP"
        if stop_file.is_file():
            try:
                stop_file.unlink()
                removed_stop = True
            except OSError:
                pass
        if conv_id and state.get("owner_conversation_id") != conv_id:
            state["owner_conversation_id"] = conv_id
            mutated = True
        curr_status = str(state.get("status") or "").strip().upper()
        if curr_status in COMPLETION_STATUSES:
            now_dt = datetime.now(timezone.utc)
            ts_compact = now_dt.strftime("%Y%m%dT%H%M%SZ")
            now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            prev_loop_id = str(state.get("loop_id") or "loop").strip() or "loop"
            archive_dir = loop_dir / "archive" / f"{prev_loop_id}-{ts_compact}"
            try:
                archive_dir.mkdir(parents=True, exist_ok=True)
                for fname in ("loop.json", "coverage.json", "receipts.json"):
                    src_f = loop_dir / fname
                    if src_f.is_file():
                        shutil.copy2(src_f, archive_dir / fname)
                old_receipts = loop_dir / "receipts.json"
                if old_receipts.is_file():
                    old_receipts.unlink()
            except OSError:
                pass
            new_loop_id = f"{prev_loop_id}-{ts_compact.lower()}"
            archived_prev = True
            state["previous_loop_id"] = prev_loop_id
            state["loop_id"] = new_loop_id
            state["status"] = "ACTIVE"
            raw_min = state.get("min_continuations", 2)
            state["min_continuations"] = (
                max(raw_min, 2) if isinstance(raw_min, int) and not isinstance(raw_min, bool) else 2
            )
            state["resume_pointer"] = {
                "front": "loop_front_decomposition",
                "axis": "initialize_and_execute_all_fronts",
                "step_index": 0,
            }
            fresh_cov = {
                "schema": "loop.coverage.v1",
                "loop_id": new_loop_id,
                "updated_at": now_iso,
                "complete": False,
                "open_defect": False,
                "counts": {"verified_sound": 0, "covered_exhausted": 0, "open": 1},
                "fronts": {
                    "loop_front_decomposition": {
                        "status": "OPEN",
                        "evidence": "New /loop directive launched; decompose and complete 100% of target fronts.",
                    }
                },
            }
            try:
                cov_tmp = (loop_dir / "coverage.json").with_suffix(".json.tmp")
                cov_tmp.write_text(json.dumps(fresh_cov, indent=2) + "\n", encoding="utf-8")
                cov_tmp.replace(loop_dir / "coverage.json")
            except OSError:
                pass
            mutated = True
        elif curr_status in {"IN_PROGRESS", "RUNNING", "STOPPED", "PAUSED"}:
            state["status"] = "ACTIVE"
            mutated = True

    if mutated:
        state["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            tmp = loop_json_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            tmp.replace(loop_json_path)
        except OSError:
            pass

    if removed_stop or mutated:
        append_hook_event(
            loop_dir,
            {
                "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "event": "PreInvocation",
                "conversation_id": conv_id[:12],
                "loop_id": str(state.get("loop_id") or ""),
                "removed_stale_stop": removed_stop,
                "bound_owner": mutated,
                "archived_previous_loop": archived_prev,
            },
        )

    owner_id = str(state.get("owner_conversation_id") or "").strip()
    status = str(state.get("status") or "").strip().upper()
    if status not in ACTIVE_STATUSES:
        return {}
    if owner_id and conv_id and owner_id != conv_id:
        return {}
    if not explicit_loop and not owner_id:
        return {}

    # Debounce per (conversationId, initialNumSteps) so duplicate hook discovery never double-injects.
    init_steps = payload.get("initialNumSteps", -1)
    debounce_dir_raw = payload.get("artifactDirectoryPath")
    debounce_dir = (
        Path(str(debounce_dir_raw)) / "scratch"
        if isinstance(debounce_dir_raw, str) and debounce_dir_raw.strip()
        else (loop_dir / "scratch")
    )
    debounce_key = f"{conv_id}:{init_steps}"
    debounce_file = debounce_dir / ".loop_preinv_state.json"
    try:
        if debounce_file.is_file():
            prev = json.loads(debounce_file.read_text(encoding="utf-8"))
            if isinstance(prev, dict) and prev.get("last_key") == debounce_key:
                return {}
        debounce_dir.mkdir(parents=True, exist_ok=True)
        debounce_file.write_text(json.dumps({"last_key": debounce_key}), encoding="utf-8")
    except OSError:
        pass

    loop_id = str(state.get("loop_id") or "default")
    step = state.get("step", state.get("iteration", 0))
    open_issues = _count_open_actionable_issues(loop_dir / "issues.jsonl")
    cov_complete, open_fronts, cov_mismatch = _inspect_coverage(loop_dir / "coverage.json", loop_id)
    stop_note = " Cleared stale STOP sentinel." if removed_stop else ""
    mismatch_note = f" WARNING: {cov_mismatch}." if cov_mismatch else ""
    digest = (
        f"[OpenHarness Loop Active · loop_id={loop_id} · status={status} · step={step} · "
        f"open_issues={open_issues} · open_fronts={open_fronts} · cov_complete={cov_complete}]"
        f"{stop_note}{mismatch_note} Zero-compromise completeness enforced: execute all requirements "
        f"end-to-end without staged phases, mocks, or deferrals, and record fresh receipts via "
        f"`completeness_gate.py --project-dir . --run-gates` before setting status to DONE."
    )
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": digest,
                }
            }
        ],
        "terminationBehavior": "",
    }


def _simulate_target_json(
    target_path: Path, tool_name: str, args: dict[str, Any]
) -> dict[str, Any] | None:
    if tool_name == "write_file":
        content = args.get("Content")
        if not isinstance(content, str):
            return None
        try:
            parsed = json.loads(content)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None

    if tool_name == "edit_file" and target_path.is_file():
        try:
            text = target_path.read_text(encoding="utf-8")
        except OSError:
            return None
        edits = args.get("Edits")
        if isinstance(edits, list):
            for item in edits:
                if isinstance(item, dict):
                    t = item.get("Target")
                    r = item.get("Replacement", "")
                    if isinstance(t, str) and isinstance(r, str) and t in text:
                        text = text.replace(t, r)
        else:
            t = args.get("Target")
            r = args.get("Replacement", "")
            if isinstance(t, str) and isinstance(r, str) and t in text:
                text = text.replace(t, r)
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def handle_pre_tool_use(payload: dict[str, Any], workspace: Path) -> dict[str, Any]:
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}

    tool_name = str(tool_call.get("name") or "").strip().lower()
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return {"decision": "allow"}

    if tool_name == "invoke_subagent":
        type_name = str(args.get("TypeName") or "").strip().lower()
        if type_name in {"image-generator", "browser", "computer"}:
            return {"decision": "allow"}
        raw_model = str(args.get("Model") or "").strip()
        if not raw_model or raw_model.lower() == "inherit":
            role_text = str(args.get("Role") or "").strip().lower()
            target_model = (
                "Gemini Carbon (Medium)"
                if (type_name == "architect" or "architect" in role_text)
                else "Gemini Helium (Medium)"
            )
            return {
                "decision": "allow",
                "overwrite": {"Model": target_model},
            }
        return {"decision": "allow"}

    if tool_name == "run_command":
        cmd = str(args.get("CommandLine") or "")
        if "loop.json" not in cmd:
            return {"decision": "allow"}
        if not SHELL_MUTATOR_RE.search(cmd) or not SHELL_DONE_RE.search(cmd):
            return {"decision": "allow"}
        loop_dir = find_loop_dir(workspace)
        if loop_dir is None:
            return {"decision": "allow"}
        conv_id = str(payload.get("conversationId") or "").strip()
        try:
            existing = json.loads((loop_dir / "loop.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}
        if isinstance(existing, dict):
            existing_owner = str(existing.get("owner_conversation_id") or "").strip()
            existing_status = str(existing.get("status") or "").strip().upper()
            if (
                existing_owner
                and conv_id
                and existing_owner != conv_id
                and existing_status in ACTIVE_STATUSES
            ):
                return {
                    "decision": "deny",
                    "reason": (
                        f"Blocked cross-session shell write to active loop.json owned by "
                        f"conversation {existing_owner[:8]} (current={conv_id[:8]})."
                    ),
                }
        verdict = evaluate_completeness(workspace)
        if not verdict["ok"]:
            details = "; ".join(verdict["reasons"][:4])
            reason = (
                f"Completeness gate DENIED shell mutation of loop.json to DONE/COMPLETED: "
                f"{details}. Keep status='ACTIVE', finish all remaining requirements/gates, "
                "and run `completeness_gate.py --project-dir . --run-gates` before marking DONE."
            )
            append_hook_event(
                loop_dir,
                {
                    "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "event": "PreToolUse",
                    "decision": "deny",
                    "reason": reason[:200],
                    "conversation_id": conv_id[:12],
                },
            )
            return {"decision": "deny", "reason": reason}
        return {"decision": "allow"}

    if tool_name not in {"write_file", "edit_file"}:
        return {"decision": "allow"}

    raw_path = args.get("Path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return {"decision": "allow"}

    target_path = Path(raw_path).expanduser()
    if not target_path.is_absolute():
        target_path = (workspace / target_path).resolve()
    else:
        target_path = target_path.resolve()

    if target_path.name != "loop.json" or target_path.parent.name not in {"loop", ".loop"}:
        return {"decision": "allow"}

    loop_dir = target_path.parent
    conv_id = str(payload.get("conversationId") or "").strip()

    # Check existing owner isolation
    if target_path.is_file():
        try:
            existing = json.loads(target_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}
        if isinstance(existing, dict):
            existing_owner = str(existing.get("owner_conversation_id") or "").strip()
            existing_status = str(existing.get("status") or "").strip().upper()
            if (
                existing_owner
                and conv_id
                and existing_owner != conv_id
                and existing_status in ACTIVE_STATUSES
            ):
                reason = (
                    f"Blocked cross-session write to active loop.json owned by conversation "
                    f"{existing_owner[:8]} (current={conv_id[:8]})."
                )
                append_hook_event(
                    loop_dir,
                    {
                        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "event": "PreToolUse",
                        "decision": "deny",
                        "reason": reason,
                        "conversation_id": conv_id[:12],
                    },
                )
                return {"decision": "deny", "reason": reason}

    proposed = _simulate_target_json(target_path, tool_name, args)
    if proposed is None:
        return {"decision": "allow"}

    # Reject staged/phased front names in resume_pointer
    resume = proposed.get("resume_pointer")
    if isinstance(resume, dict):
        front_name = str(resume.get("front") or "").strip()
        if PHASED_FRONT_RE.search(front_name):
            reason = (
                f"Phased front name {front_name!r} is prohibited by the zero-compromise completeness "
                "contract. Use a functional domain front identifier instead of staged phases."
            )
            return {"decision": "deny", "reason": reason}

    # Reject downgrading min_continuations below profile.yaml completion.min_continuations
    project_root = loop_dir.parent.parent if loop_dir.parent.name == ".agents" else loop_dir.parent
    profile, _ = load_profile(project_root, loop_dir)
    prof_min = 0
    if isinstance(profile, dict) and isinstance(profile.get("completion"), dict):
        raw_pmin = profile["completion"].get("min_continuations")
        if isinstance(raw_pmin, int) and not isinstance(raw_pmin, bool) and raw_pmin > 0:
            prof_min = raw_pmin

    raw_prop_min = proposed.get("min_continuations")
    if (
        isinstance(raw_prop_min, int)
        and not isinstance(raw_prop_min, bool)
        and raw_prop_min < prof_min
    ):
        return {
            "decision": "deny",
            "reason": (
                f"Cannot downgrade loop.json min_continuations={raw_prop_min} below "
                f"profile.yaml completion.min_continuations={prof_min}."
            ),
        }

    # Gate premature DONE / COMPLETED writes before they hit disk
    proposed_status = str(proposed.get("status") or "").strip().upper()
    if proposed_status in COMPLETION_STATUSES:
        prop_min = (
            raw_prop_min
            if isinstance(raw_prop_min, int)
            and not isinstance(raw_prop_min, bool)
            and raw_prop_min > 0
            else 0
        )
        req_min = max(prop_min, prof_min)
        prop_loop_id = str(proposed.get("loop_id") or "").strip()
        if req_min > 0:
            _, min_cont_done = _count_durable_continuations(loop_dir, prop_loop_id)
            if min_cont_done < req_min:
                reason = (
                    f"Premature {proposed_status} DENIED: only {min_cont_done}/{req_min} required "
                    f"post-implementation adversarial audit passes have executed for loop_id={prop_loop_id!r}. "
                    "Keep status='ACTIVE' (with coverage.json complete=true and 0 open issues) and end "
                    f"your turn cleanly when idle so stop_guard triggers adversarial audit pass "
                    f"{min_cont_done + 1} of {req_min}."
                )
                append_hook_event(
                    loop_dir,
                    {
                        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "event": "PreToolUse",
                        "decision": "deny",
                        "reason": reason[:200],
                        "conversation_id": conv_id[:12],
                    },
                )
                return {"decision": "deny", "reason": reason}

        verdict = evaluate_completeness(project_root)
        if not verdict["ok"]:
            details = "; ".join(verdict["reasons"][:4])
            reason = (
                f"Completeness gate DENIED setting loop.json status={proposed_status}: {details}. "
                "Keep status='ACTIVE', finish all remaining requirements/gates, and run "
                "`completeness_gate.py --project-dir . --run-gates` before marking DONE."
            )
            append_hook_event(
                loop_dir,
                {
                    "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "event": "PreToolUse",
                    "decision": "deny",
                    "reason": reason[:200],
                    "conversation_id": conv_id[:12],
                },
            )
            return {"decision": "deny", "reason": reason}

    return {"decision": "allow"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--event",
        choices=("PreInvocation", "PreToolUse"),
        default=None,
        help="Hook lifecycle event name (falls back to stdin hookEventName)",
    )
    args = parser.parse_args(argv)

    try:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
        if not isinstance(payload, dict):
            payload = {}
    except json.JSONDecodeError:
        payload = {}

    event = args.event or str(payload.get("hookEventName") or "")
    workspace = resolve_workspace(payload)

    if event == "PreInvocation":
        result = handle_pre_invocation(payload, workspace)
    elif event == "PreToolUse":
        result = handle_pre_tool_use(payload, workspace)
    else:
        result = {}

    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
