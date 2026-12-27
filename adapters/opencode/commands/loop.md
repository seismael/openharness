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
   and coverage; otherwise continue until blocked or explicitly stopped, emitting `<!-- GOAL_COMPLETE -->`.

Keep observations $\le 2500$ bytes. Ground `profile.yaml` (`domain`) and resolve missing skills/MCPs/tools from trusted first-party sources during `orient`/`discover`. **Hard breakers**: never run blocking `sleep`/`Start-Sleep >= 15s` or `while`-wait polling loops (detach long jobs with timeout/log and work in parallel); never run $> 10$ consecutive direct `read`/`grep`/`shell` calls without fanning out $\ge 2$ read-only specialists concurrently (`researcher`/`verifier` `flash`, `diagnostician` `pro`, `synthesizer` `flash_lite`), nor $> 3$ serial edits to one file without `apply_packet.py`; after 2 failed retries, escalate to `diagnostician` (`pro`) instead of brute-forcing. Separate fast inner-loop checks (`< 15s`) from batched heavy release/deploy gates (`> 60s`), deliver complete vertical/horizontal slices with zero stubs/leftovers, and checkpoint/rotate sessions after major milestones.
