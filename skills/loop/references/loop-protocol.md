# Loop Protocol: Autonomous Continuous Optimization Engine

Detailed operational mechanics for executing a target-directed, endless, autonomous
optimization loop **in-session**. The engine is generic and portable; the
[project profile](../assets/templates/profile.template.yaml) supplies every project
specific. The loop itself is defined in the [in-session loop](in-session-loop.md),
[graceful control](graceful-control.md), [agent ecosystem](agent-ecosystem.md),
and [token economy](token-economy.md).

Runtime state lives under `.agents/loop/`; durable project knowledge lives under
`.agents/knowledge/`. A legacy project that still has `.loop/` or a knowledge root
under `.agents/loop/knowledge/`, `.loop/knowledge/`, or `docs/knowledge/` is read
from that location, and `init_loop.py` migrates an existing `.agents/loop/knowledge/`
directory to `.agents/knowledge/` when the canonical root does not yet exist.

---

## 1. Target Deconstruction & Formulation

From the profile (or a supplied target):

1. **Target Objective** — the scalar/vector `metric` to optimize (read from the profile).
2. **Operational Constraints** — `modes`, `boundaries`, stop criteria.
3. **Repository Context** — never ask the user for paths. Read `.agents/knowledge/index.md`,
   then `capabilities.md`, then the profile. If absent, execute auto-bootstrapping:
   - Scan package manifests (`Cargo.toml`, `go.mod`, `pyproject.toml`, `package.json`, `Makefile`).
   - Run capability discovery to identify native build, test, and benchmark surfaces.
   - Initialize `.agents/loop/` and `.agents/knowledge/` structures.
   - Seed `.agents/knowledge/index.md`, `capabilities.md`, `.agents/loop/coverage.json` (from `coverage.template.json`),
     and `.agents/knowledge/profile.yaml` (from `profile.template.yaml`) before proceeding.

Write the objective and its sub-targets to `.agents/loop/loop.json`.

---

## 2. The Front-Driven In-Session Loop

The loop dispatches over **fronts** (see [front taxonomy](front-taxonomy.md)), serializing main-tree adoptions one hypothesis at a time while fanning out independent read-only investigations and isolated-workspace probes in parallel:

1. **Orient**: Confirm repo state; read `loop.json`, `coverage.json`, `journal.jsonl` tail, and `profile.yaml` (`domain` grounding). Run `evaluate` once if no baseline exists.
2. **Check Stop**: On user stop directive or `.agents/loop/STOP`, set `status: STOPPED`, flush journal, and yield per [graceful control](graceful-control.md).
3. **Dispatch & Fan-Out**: Rank moves via [dispatch policy](dispatch-policy.md) into `plans/next_moves.json`. Launch $\ge 2$ disjoint read-only specialists concurrently per [agent ecosystem](agent-ecosystem.md). `architect`/`diagnostician` (`pro`) authors `plans/active_packet.json` (`affected_layers`, `cleanup_leftovers`).
4. **Diagnose**: Consume only $\le 2,500$-byte projections ([token economy](token-economy.md)) to localize the largest drag or opportunity.
5. **Candidate & Snapshot**: Under Single-Writer Lease, `implementer` (`flash`) applies `active_packet.json` (`apply_packet.py`, RFC-0018) and runs narrow checks; Director commits `feat(candidate): ...` (never evaluate an uncommitted tree).
6. **Evaluate & Dual-Gate**: Run `evaluate`/`experiment` headless. Require **Gate A** (strict metric gain) and **Gate B** (invariants, runtime parity, and vertical/horizontal completeness).
7. **Decide & Compound**: On pass, record in `decisions/log.md`, update `capabilities.md`, push, mark axis `ADOPTED`. On fail/inert, restore champion commit, log failure mode, mark `COVERED-EXHAUSTED` if frontier closed. Always update `coverage.json` and `journal.jsonl`.
8. **Continue**: Persist `loop.json` and recur immediately until target criteria + coverage complete, genuinely `BLOCKED`, or operator stops.

---

## 3. Completion

The loop may conclude only when **all** hold:

1. The [coverage ledger](coverage-ledger.md) is complete (every required axis terminal; no open defect).
2. The issue ledger (`.agents/loop/issues.jsonl`) has no open actionable item.
3. The `target` criteria are met (or the frontier is provably exhausted with empirical evidence).

On completion, set `.agents/loop/loop.json` `status: DONE`, summarize verified deltas, emit `<!-- GOAL_COMPLETE -->` (or `<!-- GOAL_CANCELLED -->` on operator cancellation), and yield.

## 4. Boundaries

This is development tooling. It obeys `profile.modes` and `profile.boundaries`, never
performs a production action, and never weakens determinism, safety, or correctness.
