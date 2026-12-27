# Self-Evolution: Dynamic Capabilities and Deep Thinking Protocol

The autonomous loop is an **agnostic, self-evolving engineering engine**. Given an open-ended directive via `/loop "<target>"`, the loop derives the objective function, establishes baseline metrics, synthesizes tools and specialist agents on demand, and compounds indexed knowledge in `.agents/knowledge/` and `.agents/loop/`.

## 1. Agnostic Target Deconstruction & Target Archetypes

When activated, the loop grounds the target autonomously:
1. **Target Analysis**: Parse intent into one of the 5 Canonical Target Archetypes.
2. **System Discovery**: Inspect `.agents/knowledge/index.md`, `.agents/loop/env.json`, and discovered skills.
3. **Metric & Invariant Grounding**: Identify the authoritative metric pipeline (`Gate A`), theoretical bounds, and hard invariants (`Gate B`).

| Archetype | Example `/loop "<target>"` | Primary Metric (`Gate A`) | Invariant Gate (`Gate B`) | Primary Skills & Subagents |
| :--- | :--- | :--- | :--- | :--- |
| **1. Quantitative Metric Optimization** | `"reduce p99 latency under 5ms"` | Benchmark scalar (`p99_ms`, `rps`) | Zero test/lint regressions | Domain profiler + `diagnostician` (`pro`), `architect` (`pro`) |
| **2. Convergence & Quality Floor** | `"achieve 95% coverage and 0 type errors"` | Coverage % / error count $\to 0$ | All existing suites pass | `audit`, `verifier` (`flash`), `architect` (`pro`) |
| **3. Audit & Backlog Resolution** | `"resolve all ready findings in docs/audit"` | Completed ready packets (`done_count`) | `validate_audit.py` + all repo gates | `audit`, `knowledge`, `verifier` (`flash`), `architect` (`pro`) |
| **4. Resource & Stability Boundary** | `"eliminate memory leaks under 10k load"` | Heap growth / RSS slope $\to 0$ | Throughput & correctness preserved | Leak/stress skill + `diagnostician` (`pro`), `synthesizer` (`flash_lite`) |
| **5. Structural Refactoring** | `"decouple storage engine into traits"` | Coupling count / boundary check | 100% behavioral & benchmark parity | `architect` (`pro`), `researcher` (`flash`), `verifier` (`flash`) |

### Separation of Concerns Across Core Skills

| Core Skill | Owned Surface | Responsibility | Handshake with `loop` |
| :--- | :--- | :--- | :--- |
| **`characterize`** | Host config & `change_bundle.py` | Initial host/model routing & permissions | Seeds `.agents/knowledge/` before loop execution |
| **`knowledge`** | `.agents/knowledge/` & `validate_knowledge.py` | Bounded MOC ($\le 400$-token index, $\le 3\text{ KB}$ leaves) | Read on `orient`; compounded after every step |
| **`audit`** | `docs/audit/` & `validate_audit.py` | Read-only goal/risk critique & execution packets | Invoked on `audit` front or supplies ready packets |
| **`loop`** | `.agents/loop/`, `.agents/subagents/`, `openharness` | In-session target-directed autonomous execution | Orchestrates skills, model-tiered subagents, and dual gates |
| **`enhance`** | `.enhance/` & `review_ledger.py` | Post-session transcript & telemetry optimization | Tunes instructions and model routing from `journal.jsonl` |

## 2. Just-In-Time Capability Synthesis & On-Demand Acquisition

- **A. Sandboxed Scratch Scripts (`.agents/loop/scratch/`)**: One-off probes and parsers; never written in repository root; output capped at $\le 2,500$ bytes.
- **B. Project Helper Scripts (`.agents/loop/scripts/`)**: Reusable stdlib CLI utilities promoted via `promote_tool.py` and registered in `env.json` and `capabilities.md`.
- **C. Specialist Agent Personas (`.agents/subagents/<persona>.yaml`)**: Model-tiered agents returning $\le 2,500$-byte summaries with `path:line` evidence.
- **D. Custom Project Skills (`.agents/skills/`)**: Multi-step workflows packaged with a standard `SKILL.md`.
- **E. On-Demand External Acquisition (Skills, MCPs, Agents)**:
  1. *Gap Detection*: Match `profile.yaml` (`domain`) needs against `env.json` (`discovered_skills`, `discovered_mcps`) and `.agents/subagents/`. Reuse local first; acquire only for a high-leverage gap.
  2. *Trusted Provenance & Policy Gate*: Acquire ONLY from reputable first-party/official registries or verified maintainer repos with pinned version/commit. Inspect manifests, permissions, and credential scope first; never pipe unverified remote scripts to a shell. Respect `openharness policy` (`ask` before host-global installs or secret wiring).
  3. *Project-Scoped Install & Registry*: Stage in `.agents/skills/`, project MCP config, or `.agents/subagents/`; log source, pinned version, and purpose in `.agents/knowledge/capabilities.md` and `env.json`.
  4. *Usage Evaluation & Prune Gate*: Treat every acquired skill, MCP, or agent as a harness candidate (RFC-0009). Adopt only on measured Gate A/B or token/step gain; prune/disable dead weight and record why in `do_not_repeat`.

## 3. Sequential Deep Thinking Cycle

1. **Sense & Orient**: Read `loop.json`, `plans/next_moves.json`, `STOP` sentinel, and `.agents/knowledge/index.md`.
2. **Causal Gap Diagnosis**: Localize the single dominant gap via diagnostics or subagents; formulate a falsifiable hypothesis.
3. **Surgical Candidate Formulation**: Write minimal diff (or apply `plans/active_packet.json` via `implementer`); commit snapshot (`feat(candidate): ...`).
4. **Dual-Gate Verification**: **Gate A** (primary metric gain) + **Gate B** (zero invariant or test regression).
5. **Knowledge Compounding**: Append to `journal.jsonl`, update `coverage.json`, `issues.jsonl`, `.agents/knowledge/` leaves, and `plans/next_moves.json`.

## 4. The 4-Tier Cognitive Depth Ladder & Escalation (RFC-0007)

1. **Tier 1 (Surface Parameters)**: Thresholds, multipliers, or config constants.
2. **Tier 2 (Structural & Algorithmic Diffs)**: Execution order, data structures, hot-path caching.
3. **Tier 3 (Subsystem & Interface Decoupling)**: State-machine refactoring, boundary isolation, lock-free queues.
4. **Tier 4 (First-Principles & Mathematical Reformulation)**: Metric interrogation, denominator bias fixes, causal counterfactuals.

**Mandatory Depth Escalation Rule:** If two consecutive evaluations at Tier $N$ fail or improve the target by $< 1\%$, Tier $N$ is saturated; the engine MUST escalate to Tier $N+1$.

## 5. Autonomous Tool Promotion & Indexed Memory (RFC-0008)

- **Tool Promotion**: Author probe in `.agents/loop/scratch/` $\to$ verify stdlib-only and $\le 2,500$-byte output $\to$ promote via `promote_tool.py` to `.agents/loop/scripts/` $\to$ register in `env.json` and `capabilities.md`.
- **Token Frugality**: Navigate via `index.md` ($< 400$ tokens), cap outputs at $\le 2,500$ bytes, inspect code via `ast_slice.py` ($\le 250$ tokens), and persist lessons in append-only disk files.

## See Also
- [In-Session Loop](in-session-loop.md) | [Agent Ecosystem](agent-ecosystem.md) | [Token Economy](token-economy.md) | [Graceful Control](graceful-control.md) | [Loop Protocol](loop-protocol.md)
