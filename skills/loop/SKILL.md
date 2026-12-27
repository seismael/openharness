---
name: loop
description: Autonomous continuous optimization engine for polyglot software engineering, distributed systems, and performance tuning. Takes a single target description via `/loop "<target>"` and runs endless autonomous iterative cycles of diagnosis, candidate formulation, pre-evaluation snapshot, dual-gate verification, and knowledge compounding without stopping or asking intermediate questions. Runs entirely in-session, sequentially and self-managed, with no external process or plugin.
---

# Loop (Autonomous Continuous Optimization Engine)

Run an endless, autonomous, target-directed optimization loop **inside this session**. The user supplies a single target via `/loop "<target>"` (e.g. `/loop "maximize request throughput"` or `/loop "reduce p99 latency under 5ms"`). The agent reads durable state (`.agents/loop/loop.json` or fallback `.loop/loop.json`), takes **one atomic step at a time**, records it, and continues sequentially until the target is met, blocked, or stopped.

The loop is **generic, agnostic, and portable** via the unified **`.agents/`** architecture:
- **`.agents/loop/`**: State (`loop.json`), journal (`journal.jsonl`), coverage (`coverage.json`), issues (`issues.jsonl`), plans (`plans/`), sandboxed scratchpad (`scratch/`), helper scripts (`scripts/`), and manifest (`env.json`).
- **`.agents/knowledge/`**: Bounded Map of Content wiki (`index.md`, `profile.yaml`, `architecture.md`, `data_topology.md`, `invariants.md`, `capabilities.md`, `decisions.md`, `known_defects.md`).
- **`.agents/skills/`**: Installed and synthesized project skills.
- **`.agents/subagents/`**: Model-tiered personas (`diagnostician`, `architect`, `implementer`, `verifier`, `researcher`, `synthesizer`).

It explores across **all fronts** — orient, discover, audit, diagnose, research, debug, improve, harden, performance, pipeline, knowledge, plan — deciding the next step from evidence. See [in-session loop](references/in-session-loop.md), [self-evolution](references/self-evolution.md), [graceful control](references/graceful-control.md), [agent ecosystem](references/agent-ecosystem.md), [token economy](references/token-economy.md), [front taxonomy](references/front-taxonomy.md), [dispatch policy](references/dispatch-policy.md), [coverage ledger](references/coverage-ledger.md), [measurement](references/measurement.md), [capability and failure](references/capability-and-failure.md), [pipeline contract](references/pipeline-contract.md), and [project profile](references/project-profile.md).

## Operating Contract

- **Single-Sentence Activation & Grounding**: User specifies `/loop "<target>"`. Autonomously discover the metric pipeline, invariants, and theoretical bounds from code and data without asking unnecessary questions.
- **Just-In-Time Capability Evolution & On-Demand Acquisition**: Author probes in `.agents/loop/scratch/`, promote helpers to `.agents/loop/scripts/`, materialize subagents in `.agents/subagents/`, and synthesize or acquire reputable first-party skills/MCPs on demand (verifying provenance, permissions, and host policy, registering in `capabilities.md`/`env.json`, and pruning any capability that fails to deliver measured value — see [self-evolution](references/self-evolution.md)).
- **Sequential Deep Thinking**: Sense, diagnose, hypothesize with data, execute minimal change, dual-gate verify, compound knowledge, and evolve plans.
- **Graceful Stop & Resume**: Stop anytime via `"stop the loop"`, `"pause"`, or `.agents/loop/STOP` sentinel; flush journal, set `status: "STOPPED"` with resume pointer, and yield. Resume immediately via `/loop` or `/loop continue`.
- **Zero Chatter & Zero Standalone Yield**: Emit terse progress summaries ONLY alongside the next tool call. Never emit a chat-only turn without a tool call while active (`finish_reason: "stop"` halts execution).
- **Profile-Driven Boot & Domain Grounding**: Read [project profile](references/project-profile.md) (`.agents/knowledge/profile.yaml`, with legacy fallbacks); if absent, bootstrap the wiki, run capability discovery, and seed `index.md`, `capabilities.md`, and `profile.yaml`. During `orient`/`discover`, ingest project docs/specs and populate `profile.yaml`'s `domain` block (`classification`, `aspects`, `standards_and_protocols`, `canonical_invariants`, `evaluation_methodology`) from manifests, schemas, and authoritative primary sources—keeping the loop engine generic while grounding every subsequent step in the domain's real protocols, core value, and practitioner rigor.
- **Continuous In-Session Chaining**: Chain steps mechanically (`write journal/loop.json` -> `read plans/next_moves.json` -> `execute next step`) without yielding — see [in-session loop](references/in-session-loop.md).
- **Compaction & Session Hygiene**: All state lives on disk in `.agents/loop/` + `.agents/knowledge/`. After a major milestone or repeated compactions, checkpoint a clean resume pointer in `loop.json` and rotate to a fresh session rather than dragging a bloated multi-day context.
- **Token Economy & Circuit Breakers**: Read `.agents/loop/env.json` (`python_bin`, `fast_check_cmd`, `full_gate_cmd`, `orchestration`, `discovered_{skills,mcps,tools}`). Cap projections at $\le 2,500$ bytes; keep probes in `.agents/loop/scratch/`. **Hard breakers**: (1) never run synchronous `sleep`/`Start-Sleep >= 15s` or `while`-wait polling loops—launch long jobs detached with timeout/log, work on another front/subagent, and kill/diagnose zero-progress jobs after 2 checks; (2) never run $> 10$ consecutive direct `read`/`grep`/`shell` calls without parallel subagent fan-out, nor $> 3$ serial edits to one file without `apply_packet.py`; (3) after 2 failed retries on the same mechanism, stop brute-forcing—escalate to `diagnostician` (`pro`) or acquire the missing tool/skill/MCP from a trusted first-party source.
- **Multi-Model Subagent Orchestration & Parallel Fan-Out**: The parent Director (`model_tier: pro` / `inherit`) owns git and loop state. Launch $\ge 2$ independent read-only specialists (`researcher`, `diagnostician`, `verifier`, `synthesizer`) **concurrently in the same turn** whenever disjoint modules, logs ($> 50\text{ KB}$), or test lanes need analysis (each returning $\le 2,500$-byte receipts with `path:line`); use isolated workspaces (`branch`/`share` or worktrees) for parallel candidate probes while keeping main-tree writes under Single-Writer Lease:
  - `architect` (`pro`): Tier 2–4 structural design and invariant checks (`improve`, `plan`).
  - `diagnostician` (`pro`): Root-cause localization and bottleneck attribution (`diagnose`, `debug`, `performance`).
  - `implementer` (`flash`, Single-Writer Lease, escalate to `pro`): Applies `plans/active_packet.json` (`apply_packet.py`) with RFC-0018 exactness and runs narrow checks (`debug`, `improve`, `harden`, `pipeline`).
  - `verifier` (`flash`, escalate to `pro`): Dual-gate and fixture verification (`audit`, `harden`, `debug`).
  - `researcher` (`flash`, escalate to `pro`): Fast AST symbol mapping (`ast_slice.py --list`) and capability discovery (`orient`, `discover`, `research`).
  - `synthesizer` (`flash_lite`, escalate to `flash`): Digests $> 50\text{ KB}$ logs into $\le 2,500$-byte projections (`pipeline`, `knowledge`, `research`).
- **Cross-Skill Orchestration & Separation of Concerns**: Inspect `discovered_skills` in `env.json` and `capabilities.md` before each front:
  - `knowledge` (`validate_knowledge.py`): MOC indexing and leaf compaction (`knowledge` front).
  - `audit` (`validate_audit.py`): Contract critique and `docs/audit/audit.json` packet ingestion (`audit` front).
  - `characterize` (`change_bundle.py`) for initial host setup; `enhance` (`review_ledger.py`) for post-session telemetry tuning.
  - Dynamically invoke any matching domain skill in `.agents/skills/`.
- **4-Tier Depth Escalation**: Classify moves into Tier 1 (Parameters), Tier 2 (Algorithmic), Tier 3 (Subsystem), or Tier 4 (First-Principles). After two consecutive stalls ($< 1\%$ gain) at Tier $N$, escalate to Tier $N+1$ — see [self-evolution](references/self-evolution.md).
- **Semantic AST Slicing & Mutation Exactness**: Inspect code via `python .agents/loop/scripts/ast_slice.py <file> <symbol>` ($\le 250$ tokens) instead of reading whole files. Immediately before any `edit`, read the exact target lines and use verbatim bytes as the anchor ([mutation exactness](references/token-economy.md), RFC-0018); batch multi-location edits through `apply_packet.py` rather than retrying uncoordinated raw edits.
- **End-to-End Completeness (Vertical & Horizontal)**: Deliver complete, production-grade slices—never stubs, note-only capabilities, or half-wired changes. Propagate contract/core changes vertically (`core` $\rightarrow$ `CLI/API` $\rightarrow$ `UI` $\rightarrow$ `tests` $\rightarrow$ `docs/schemas`) and horizontally across all callers/adapters, removing superseded leftovers in the same packet.
- **Frontier Discipline & Continuous Hypothesis Generation**: Check `decisions/` and `do_not_repeat` in `loop.json` to avoid repeating closed axes. When `next_moves.json` empties, never halt — escalate to First-Principles Diagnostics to synthesize new structural hypotheses. In headless `eval` mode, the engine has full authority to test hypotheses.
- **Coverage & Evidence-Based Dispatch**: Maintain the [coverage ledger](references/coverage-ledger.md) until all required axes are terminal. Rank moves via [dispatch policy](references/dispatch-policy.md): defect > uncovered front > largest diagnosed gap > structural candidate > parameter (last) > hygiene.
- **Harness Discipline**: Audit the harness [deterministically](references/openharness.md) before changing it, then run a [contrastive iteration](references/contrastive-iteration.md): declare `scope` and deficiency, probe declared cases under matched conditions, classify the contrast, and adopt only with a receipt. Read [case declarations and telemetry](references/measurement.md) and classify failures with [capability and failure](references/capability-and-failure.md).
- **Pipeline, Snapshot & Tiered Dual-Gate Verification**: Run declared [pipeline](references/pipeline-contract.md) stages. Separate **inner-loop fast gates** (`fast_check_cmd`, $< 15\text{s}$ narrow compile/test/typecheck per packet) from **outer-loop heavy gates** (`full_gate_cmd`, $> 60\text{s}$ full release builds/deploys batched once per milestone, using local fast storage/caching). Commit a snapshot (`feat(candidate): ...`) before evaluation; promote only on **Gate A (Primary Metric Gain)** + **Gate B (Invariant Soundness)**. On failure, revert and record; on pass, compound and push.

---

## The Execution Cycle

```
1. Orient          -- .agents/loop/loop.json + knowledge + capabilities; ensure a current baseline (researcher: flash)
2. Check Stop      -- verify no STOP sentinel (.agents/loop/STOP) or user stop directive
3. Dispatch        -- choose next front/step by dispatch policy; record in plans/next_moves.json
4. Plan & Packet   -- diagnostician (pro) / architect (pro) writes active_packet.json (loop.packet.v1)
5. Implement       -- implementer (flash) applies packet under Single-Writer Lease; runs narrow check
6. Snapshot        -- Director commits pre-evaluation snapshot (feat(candidate): ...)
7. Evaluate+Gate   -- pipeline run; Gate A (metric) + Gate B (invariants) via verifier (flash)
8. Compound        -- adopt (commit+push) or revert; update knowledge AND coverage ledger
9. Continue        -- immediately; when target is met + coverage complete, set status: "DONE"
                      and emit <!-- GOAL_COMPLETE --> (or <!-- GOAL_CANCELLED --> on operator stop)
```

Full lifecycle mechanics, including the sequential in-session loop, graceful control, and resume
semantics, are in the [loop protocol](references/loop-protocol.md).
