# In-Session Loop: The Self-Contained Autonomous Engine

The loop is **not a daemon, plugin, or external wrapper**. The agent performs it **inside its own session**: reading durable state from `.agents/`, taking **one atomic step at a time**, recording the outcome, and continuing immediately.

## 1. Unified `.agents/` Directory Standard

```
<project-root>/.agents/
├── loop/        # loop.json, env.json, journal.jsonl, coverage.json, issues.jsonl, STOP,
│                # plans/ (master_plan.md, next_moves.json, active_packet.json),
│                # scratch/ (sandboxed probes), scripts/ (ast_slice.py, apply_packet.py, promote_tool.py, validate_loop.py)
├── knowledge/   # index.md (<400 tok), profile.yaml, architecture.md, data_topology.md,
│                # invariants.md, capabilities.md, baselines.md, decisions.md, known_defects.md, decisions/log.md
├── skills/      # Installed and dynamically synthesized skills
└── subagents/   # diagnostician.yaml, architect.yaml, implementer.yaml, verifier.yaml, researcher.yaml, synthesizer.yaml
```
*(Legacy `.loop/` and `.agents/loop/knowledge/`, `.loop/knowledge/`, or `docs/knowledge/` are supported as read fallbacks.)*

## 2. The In-Session Execution Cycle

```
repeat
  1. Read state     .agents/loop/loop.json + coverage.json + journal.jsonl tail + knowledge/index.md
  2. Check stop     if "stop the loop" or STOP sentinel present -> persist, set STOPPED, yield cleanly
  3. Dispatch       choose single next step (dispatch policy); record in plans/next_moves.json
  4. Delegate       delegate exploration/planning to .agents/subagents/; write plans/active_packet.json
  5. Act            apply packet (implementer: flash via apply_packet.py or Director); commit snapshot (feat(candidate): ...)
  6. Verify         run dual gates (Gate A objective + Gate B invariants) via verifier (flash)
  7. Persist        append journal.jsonl; update coverage.json, loop.json, decisions/log.md
  8. Continue       go to 1 immediately
until target is met with coverage complete, or blocked, or operator says stop
```

- **The Zero-Yield Rule**: Never emit a text-only turn without a tool call while work remains (`finish_reason: "stop"` halts the host). Co-emit progress summaries alongside the next tool call.
- **One step at a time (with parallel fan-out)**: Every iteration has its own hypothesis, snapshot, and gate receipt on the main tree; fan out independent read-only investigations and isolated-workspace candidate probes **concurrently** within the step.
- **Compaction immunity**: All state lives on disk in `.agents/loop/` and `.agents/knowledge/`. After host compaction or session restart, read `loop.json` and resume immediately — see [graceful control](graceful-control.md).

## 3. Durable State Reference

| File | Purpose | Shape |
| :--- | :--- | :--- |
| `.agents/loop/loop.json` | Target, status, sub-targets, resume pointer | `{target, status: ACTIVE\|DONE\|STOPPED\|BLOCKED, sub_targets, updated_at}` |
| `.agents/loop/coverage.json` | Breadth proof across required fronts | see [coverage ledger](coverage-ledger.md) |
| `.agents/loop/journal.jsonl` | Append-only step record | `{step, front, axis, action, evidence, outcome, ts}` |
| `.agents/loop/issues.jsonl` | Canonical findings ledger | schema `loop.issue.v1` |
| `.agents/loop/plans/` | Roadmaps, move queue, active packet | `master_plan.md`, `next_moves.json`, `active_packet.json` (`loop.packet.v1`) |
| `.agents/knowledge/` | Durable project wiki | `index.md`, `invariants.md`, `capabilities.md`, `decisions/` |
| `.agents/loop/scratch/` & `scripts/` | Sandboxed probes & deterministic helpers | `ast_slice.py`, `apply_packet.py`, `promote_tool.py`, `validate_loop.py` |

## 4. Delegation, Token Economy & Portability

- **Director-Specialist Delegation**: The Director owns git commits and `loop.json`. Analytical subagents are read-only; `implementer` (`flash`) applies `active_packet.json` under the Single-Writer Lease — see [agent ecosystem](agent-ecosystem.md).
- **Token Economy**: Navigate via `index.md` ($< 400$ tokens), cap projections at $\le 2,500$ bytes, slice symbols via `ast_slice.py`, and check `do_not_repeat` — see [token economy](token-economy.md).
- **Portability**: Runs identically across Antigravity, OpenCode, Claude Code, and Codex with zero external dependencies.
