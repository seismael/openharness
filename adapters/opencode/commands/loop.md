---
description: Run an autonomous, dual-gated optimization loop toward a target
---

Run the `loop` skill for $ARGUMENTS.

Resolve the installed `loop` skill directory, read `SKILL.md` and the
`references/` files it links, and follow them exactly. Do not invent a variant.

1. **Boot from project state.** Read `.agents/knowledge/index.md`, then the project
   profile at `.agents/knowledge/profile.yaml` (legacy `.agents/loop/knowledge/`,
   `.loop/knowledge/`, and `docs/knowledge/` are read as fallbacks). If no profile
   exists, derive the objective from the request and bootstrap the canonical roots.
   Never ask the user where the project files are.
2. **Ground the metric.** Establish the authoritative evaluation command and a clean
   baseline before changing anything.
3. **Run one atomic step per turn.** Select the next move by the dispatch policy,
   persist it to `.agents/loop/journal.jsonl`, and continue immediately. Do not yield
   for conversational summaries while actionable work remains.
4. **Dual-gate every candidate.** Accept only a strict objective gain with every
   invariant green; otherwise restore the recorded champion commit and record the
   rejection. Never weaken a gate to make a candidate pass.
5. **Compound knowledge.** Update the coverage ledger, issue ledger, and the relevant
   `.agents/knowledge/` leaves after each decision. Reuse the existing wiki instead of
   re-exploring the repository.
6. **Stop only on the declared condition.** Completion requires the target criteria
   and coverage; otherwise continue until blocked or explicitly stopped.

Keep every observation byte-bounded (≤ 2500 bytes per artifact). Delegate broad,
read-only exploration to subagents and consume only their compact summaries.
