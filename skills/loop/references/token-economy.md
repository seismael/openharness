# Token Economy: Maximizing Performance at Lowest Token Usage

Token efficiency is a primary operational constraint. Every token wasted on unprojected logs, redundant scans, or chatter degrades reasoning and inflates latency.

## 1. The Nine Pillars of Token Economy

- **Pillar 0 — Deterministic Environment Manifest (`env.json`)**: Never run exploratory `grep`/`find` for python binaries, test runners, or skills. Read `.agents/loop/env.json` directly (`python_bin`, `test_cmd`, `tools`, `discovered_skills`, `model_routing`), saving 2–4 discovery calls per turn.
- **Pillar 1 — Index-First Navigation ($< 400$ tokens)**: Never run open-ended tree scans (`find .`, `ls -R`). Start at `.agents/knowledge/index.md` (with legacy fallbacks) and open only the single relevant leaf (`invariants.md`, `capabilities.md`, `baselines.md`, `decisions/log.md`).
- **Pillar 2 — Byte-Bounded Context Projections ($\le 2,500$ bytes)**: Never stream raw logs or multi-megabyte JSON into context. Consume pre-projected views capped at **2,500 bytes per artifact** (`pytest -q --tb=short`, `jq`, or targeted line ranges).
- **Pillar 3 — Sandboxed Scratchpad (`.agents/loop/scratch/` & `scripts/`)**: Never write temporary scripts in the repository root. Temporary probes go in `.agents/loop/scratch/`; reusable deterministic helpers go in `.agents/loop/scripts/`.
- **Pillar 4 — Subagent Air-Gapping**: Delegate searches ($> 3$ files) and large log analysis ($> 50\text{ KB}$) to `.agents/subagents/` returning $\le 2,500$-byte summaries with `file:line` citations.
- **Pillar 5 — Frontier Memory & Zero Repetition**: Consult `do_not_repeat` in `loop.json` and `decisions/log.md` during Orient; prune closed frontiers immediately.
- **Pillar 6 — Semantic AST Slicing ($\le 250$ tokens)**: When *inspecting* code, extract only the target symbol via `python .agents/loop/scripts/ast_slice.py <file> <symbol>` (or `--list`) instead of reading whole files. **Exemption — mutation exactness**: immediately before any `edit`, read the exact target line range and copy its verbatim bytes as the anchor.
- **Pillar 7 — Prefix Stabilization**: Keep static system instructions, `env.json`, and `profile.yaml` as an invariant prefix for KV-cache reuse.
- **Pillar 8 — Mutation Exactness (RFC-0018)**: Derive every anchor from the target's current disk bytes (or apply packets deterministically via `apply_packet.py`). New/scratch files are written once, never write-then-edit. After a failed match, read the target range and retry once with verbatim text. See `docs/standards/rfc-0018-mutation-exactness.md`.

## 2. Ultra-Lean Dynamic Step Projections ($< 500$ Tokens)

Inject only the active move and the last **2 journal entries** ($\le 200$ tokens), never the full `journal.jsonl`:

```markdown
# Autonomous Loop Step {step_number}
**Target:** {target_summary} | **Move:** {current_move_title} (.agents/loop/plans/next_moves.json)
**Previous:** {last_step_status} ({last_step_summary}) | **Env:** `.agents/loop/env.json` & `.agents/knowledge/index.md`
```

## 3. Iteration Token Budget

| Phase | Budget | Actions |
| :--- | :--- | :--- |
| **0. Orient & Dispatch** | 350 – 700 tokens | Read `env.json`, `loop.json`, `index.md`, last 2 journal entries; pick #1 move. |
| **1. Diagnose & Plan** | 400 – 800 tokens | Ingest $\le 2,500$-byte diagnostic projection; write `active_packet.json`. |
| **2. Candidate & Gate** | 800 – 1,500 tokens | Read target lines verbatim (or run `apply_packet.py`), snapshot, run dual gates. |
| **3. Compound & Recur** | 150 – 300 tokens | Update decisions log, `coverage.json`, `journal.jsonl`, and recur immediately. |
| **Total per Iteration** | **1,600 – 3,200 tokens** | **>10x more token-efficient than ad-hoc chat loops.** |

## 4. Disqualifying Anti-Patterns

1. Conversational pleasantries or standalone text turns without a tool call.
2. Dumping raw test/build logs into context or reading whole files for exploration.
3. Exploratory `find`/`grep` across virtual environments or writing scratch files in the repo root.
4. Re-running failed evaluations without changing mechanism or data.
5. Micro-edit/micro-shell ping-pong (serializing dozens of single-line edits/commands instead of batching via `apply_packet.py`) or triggering slow full-release/deploy builds on every small fix instead of a fast inner-loop check.
