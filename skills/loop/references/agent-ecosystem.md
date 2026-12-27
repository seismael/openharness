# Agent Ecosystem: On-Demand Specialists and Subagents

The loop uses the **Director-Specialist Pattern**: the main session acts as the **Director** (the sole owner of git commits and `loop.json` state), delegating bounded analysis and packet execution to **Specialists** under `.agents/subagents/`.

## 1. Standard Specialist Personas & Multi-Model Tiering

| Specialist | `model_tier` | Host Routing (`agy` / `opencode` / `claude` / `codex`) | Matched Fronts | Mandate & Contract ($\le 2,500$ B output) |
| :--- | :--- | :--- | :--- | :--- |
| **Director** (Main) | `pro` (`inherit`) | `inherit` | All (Executive & Git Owner) | Holds state, commits snapshots, evaluates dual gates; escalates depth Tier $N \to N+1$ after 2 stalls |
| **`architect`** | `pro` | `pro` / `pro` / `opus` / `gpt-5` | `improve`, `plan` | Read-only structural design, interface decoupling, and `active_packet.json` authoring |
| **`diagnostician`** | `pro` | `pro` / `pro` / `sonnet` / `gpt-5` | `diagnose`, `debug`, `performance` | Read-only causal root-cause localization and profiler attribution with `file:line` citations |
| **`implementer`** | `flash` | `flash` / `flash` / `sonnet` / `gpt-5-mini` | `debug`, `improve`, `harden`, `pipeline` | Single-Writer Lease (`write_lease: packet_only`): runs `apply_packet.py` on `active_packet.json` (RFC-0018) |
| **`verifier`** | `flash` | `flash` / `flash` / `sonnet` / `gpt-5-mini` | `audit`, `harden`, `debug` | Read-only Gate A (metric) + Gate B (invariants) and fixture vs regression verification |
| **`researcher`** | `flash` | `flash` / `flash` / `haiku` / `gpt-5-mini` | `orient`, `discover`, `research` | Read-only AST symbol mapping (`ast_slice.py --list`), manifest & skill discovery |
| **`synthesizer`** | `flash_lite` | `flash_lite` / `flash_lite` / `haiku` / `gpt-5-nano` | `pipeline`, `knowledge`, `research` | Read-only digestion of $> 50\text{ KB}$ logs/traces into $\le 2,500$-byte projections |

## 2. Dynamic On-Demand Subagent Generation & Invocation

When a front requires specialized domain analysis, materialize `.agents/subagents/<specialist>.yaml` with `model_tier`, `max_output_bytes: 2500`, and `permissions: {edit: deny, write: deny, git_mutation: deny}`, then invoke via the host's native subagent tool:
- **Antigravity**: `invoke_subagent(TypeName="research"|"self", Model="pro"|"flash"|"flash_lite", Role=..., Prompt=...)`
- **OpenCode / Claude Code**: Invoke `.opencode/agent/<persona>.md` or `.claude/agents/<persona>.md` (rendered automatically by `init_loop.py` from `skills/loop/assets/templates/agents/*.yaml`).

## 3. Single-Writer Lease & Adaptive Planner-Executor Split

- **Analytical Specialists (`architect`, `diagnostician`, `verifier`, `researcher`, `synthesizer`) are strictly read-only** (`permissions.edit: deny`).
- **Adaptive Planner-Executor Split**:
  - When the main session runs on a high-reasoning model (`pro` / `opus`), it plans `active_packet.json` (`loop.packet.v1`) and delegates mechanical edits and narrow verification to `implementer` (`flash`, running `python -B .agents/loop/scripts/apply_packet.py`), saving 70–85% of thinking quota.
  - When the main session runs on a fast model (`flash` / `sonnet`), it delegates Tier 2–4 causal forensics and design to `diagnostician` (`pro`) and `architect` (`pro`), then executes the returned packet at `flash` cost.
- **Single-Writer Lease & Git Exclusivity**: At most one agent mutates the main working tree at any moment (Director OR one `implementer` executing `active_packet.json`). Only the Director executes `git commit`, `git reset`, `git push`, and `loop.json` updates.
- **Parallel Read/Diagnose/Verify Fan-Out**: Never serialize independent read-only work. Whenever $\ge 2$ disjoint modules, fronts, logs ($> 50\text{ KB}$), or test lanes need analysis, dispatch `researcher` (`flash`), `diagnostician` (`pro`), `verifier` (`flash`), and `synthesizer` (`flash_lite`) **concurrently in the same turn**, each returning $\le 2,500$ bytes.
- **Isolated-Workspace Candidate Parallelism**: When the host supports isolated workspaces (`Workspace="branch"`/`"share"` or git worktrees), run competing structural hypotheses or non-overlapping packets concurrently, dual-gate each in isolation, and have the Director adopt only the verified winner.
