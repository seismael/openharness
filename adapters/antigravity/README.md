# Google Antigravity Adapter (`agy` CLI & Antigravity IDE)

Native global plugin and lifecycle hook bundle for Google Antigravity (`agy` CLI,
Antigravity IDE, and Antigravity 2.0).

## Components

- `plugin.json` — Native Antigravity plugin manifest installed at
  `~/.gemini/config/plugins/openharness/plugin.json` and enabled in
  `~/.gemini/config/config.json`.
- `hooks.json` — Three-stage deterministic completeness lifecycle hooks:
  1. **`PreInvocation` (`invocationNum == 0`)**: On explicit `/loop` activation,
     removes stale `.agents/loop/STOP` sentinels, binds `owner_conversation_id` to
     the calling root conversation, normalizes `IN_PROGRESS` to `ACTIVE`, and
     injects one compact (`<= 160` token) state digest per turn.
  2. **`PreToolUse` (`write_file|edit_file|invoke_subagent`)**:
     - Enforces cost-optimal subagent model routing on `invoke_subagent`: when `Model` is
       omitted or `"inherit"`, routes `architect` escalations to `"Gemini Carbon (Medium)"`
       and all routine workers (`research`, `self`, `verifier`, `synthesizer`,
       `diagnostician`) to `"Gemini Helium (Medium)"` (leaving built-in media/UI agents
       like `image-generator` untouched).
     - Blocks cross-session clobbering of active `loop.json` files, rejects staged/phased
       front names (`phase1_*`), and denies premature transitions to `DONE` / `COMPLETED`
       until `completeness_gate.py` verifies `loop_id` parity, zero open issues/fronts,
       HEAD-bound `receipts.json`, and zero forbidden diff markers.
  3. **`Stop` (`stop_guard.py`)**: Isolates concurrent conversations via
     `owner_conversation_id`, enforces continuation across all active statuses
     (`ACTIVE`, `IN_PROGRESS`, `RUNNING`), verifies full completion receipts on
     `DONE`, and logs all decisions to stderr and `.agents/loop/hook_events.jsonl`.
- **Orchestrator Model Routing (`~/.gemini/antigravity-cli/settings.json`)**:
  `sync_harness.py` configures and drift-checks `"model": "Orchestrator (Carbon)"` with
  `"planner": "Gemini Carbon (Medium)"` (orchestration, 2-strike re-planning, and
  completeness sign-off only) paired with `"executor": "Gemini Helium (Medium)"`
  (all implementation, search, edits, builds, and tests).

## Installation & Drift Check

```bash
python3 tools/sync_harness.py --apply
python3 tools/sync_harness.py --check
```
