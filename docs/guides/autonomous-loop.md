# Guide: Running the Autonomous Optimization Loop Across AI Agent Hosts

This guide explains how to operate the generic, token-efficient, and deterministic **Autonomous Optimization Loop** across multiple AI coding agent environments including **Antigravity CLI/IDE**, **OpenCode**, **Claude Code**, and **Codex CLI**.

---

## 1. Overview of the Autonomous Loop

The Autonomous Optimization Loop is a structured, 5-stage engineering pipeline designed to allow AI agents to iteratively improve complex software repositories, systems, and quantitative models without human intervention at every intermediate step:

1. **Stage 1: Autonomous Reconnaissance & Invariant Mapping**
   - The agent reads `<project>/.agents/knowledge/index.md` (< 400 tokens) to orient paths, configs, and constraints without running blind `find` or `ls` scans.
2. **Stage 2: Empirical Gap Diagnosis & Causal Forensics**
   - The agent decomposes opportunity gaps between current performance and theoretical potential using CLI diagnostics.
3. **Stage 3: Surgical Candidate Formulation & Pre-Evaluation Snapshot Gate**
   - The agent makes minimal, targeted code/config edits and commits them to Git prior to running evaluations, ensuring immutable evaluation artifacts.
4. **Stage 4: Dual-Gate Verification & Synthetic Fixture Realignment**
   - The candidate is tested for both primary metric gain and invariant preservation. Test fixtures asserting outdated nominal values are updated cleanly in the same commit.
5. **Stage 5: Compounding Knowledge Persistence & Atomic Publication**
   - The agent appends receipts to `.agents/loop/journal.jsonl`, records decisions in `.agents/knowledge/decisions/`, updates the issue ledger, and pushes commits upstream.

### 1.1 Generic, agnostic, and front-driven

The loop engine is identical for every repository; a single declarative **project profile**
(`.agents/knowledge/profile.yaml`) supplies what to optimize, what to examine, how to run it,
and when to stop. Legacy `.agents/loop/knowledge/`, `.loop/knowledge/`, and `docs/knowledge/`
roots are read as fallbacks. The loop explores the project across **all fronts** — audit, discover,
research, diagnose, debug, improve, harden, performance, pipeline, knowledge, plan,
orientation — choosing the next move from accumulated evidence (defect > uncovered front >
largest diagnosed gap > structural candidate > parameter last), never a groundless sweep.
A **coverage ledger** (`.agents/loop/coverage.json`) proves every required front/sub-axis
reached a terminal status before the loop may finish. See
[front taxonomy](../../skills/loop/references/front-taxonomy.md),
[dispatch policy](../../skills/loop/references/dispatch-policy.md),
[coverage ledger](../../skills/loop/references/coverage-ledger.md),
[pipeline contract](../../skills/loop/references/pipeline-contract.md),
[project profile](../../skills/loop/references/project-profile.md),
[graceful control](../../skills/loop/references/graceful-control.md),
[agent ecosystem](../../skills/loop/references/agent-ecosystem.md),
[token economy](../../skills/loop/references/token-economy.md), and the
[in-session loop](../../skills/loop/references/in-session-loop.md).

The loop runs **100% in-session**: the agent is the engine, taking one atomic step at a time and
continuing until the target is met or it is stopped. Its architecture is cleanly partitioned into two roots under `.agents/`:
- **`.agents/loop/`**: Runtime state — `loop.json`, append-only `journal.jsonl`, `coverage.json`, `issues.jsonl`, `plans/`, sandboxed `scratch/`, and helper `scripts/`.
- **`.agents/knowledge/`**: Durable project knowledge — `profile.yaml`, bounded `index.md`, invariants, capabilities, baselines, and `decisions/`.
- **`.agents/skills/` and `.agents/subagents/`**: Project-useful executable assets created or used by the loop.

The loop can be stopped gracefully at any moment simply by saying "stop the loop" or placing `.agents/loop/STOP`. It persists current state in `.agents/loop/loop.json` and resumes seamlessly without losing progress. There are zero background daemons, wrappers, or external CLI processes.

---

## 2. Environment-Specific Instructions

### A. Google Antigravity (CLI & IDE)

In Antigravity CLI (`agy`) or Antigravity IDE:

1. **Skill Installation**:
   Install all 5 native skills (`loop`, `audit`, `characterize`, `enhance`, `knowledge`) with one command:
   ```bash
   python tools/install_skill.py --all --host agy
   ```
2. **Autonomous Loop Activation (`/loop "<target>"`):**
   Launch with the `/loop` slash command and target description for continuous, non-stop autonomous execution:
   ```
   /loop "Execute the autonomous continuous optimization loop on this repository following skills/loop/SKILL.md to achieve the target objective in .agents/knowledge/profile.yaml."
   ```
   *(Note: This uses the specialized in-session `/loop` skill, cleanly separated from Antigravity's native `/goal` command to prevent any behavioral or naming collisions.)*
   
   The agent autonomously:
   1. Reads `.agents/knowledge/index.md`, `profile.yaml`, and `.agents/loop/env.json` (`model_routing` and `discovered_skills`) to orient paths, metrics, and closed frontiers.
   2. Follows the dispatch priority ladder (defect > uncovered front > diagnosed gap > mechanism).
   3. Consumes only byte-bounded projections (<= 2500 bytes per artifact); never writes ad-hoc extraction scripts.
   4. Formulates minimal falsifiable candidates, committing working tree before evaluating.
   5. Enforces dual-gate verification (primary metric improvement + zero invariant regressions).
   6. Records findings in `.agents/knowledge/decisions/`, updates `.agents/loop/coverage.json` and `loop.json`, and recurs immediately without conversational chatter.
3. **Native Execution Features**:
   - The agent operates continuously under `/loop` until completion criteria are met or genuinely blocked.
   - The agent uses `invoke_subagent` with model-tiered routing (`Model="pro"` for `architect`/`diagnostician`, `Model="flash"` for `verifier`/`researcher`, `Model="flash_lite"` for `synthesizer`) to delegate raw artifact digestion and multi-file exploration to read-only subagents, consuming only compact summaries (<= 2500 bytes).
   - The agent maintains absolute token frugality and zero conversational chatter.

---

### B. OpenCode

In OpenCode:

1. **Skill & Subagent Configuration**:
   Install all 5 skills and the native OpenCode adapter (`/loop`, `/openharness`, and `harness-editor` + specialist subagents):
   ```bash
   python tools/install_skill.py --all --host opencode
   python tools/install_harness.py --to . --host opencode
   ```
2. **Initial Prompt**:
   ```
   /loop "Achieve the target objective in .agents/knowledge/profile.yaml while upholding all repository invariants."
   ```
3. **Tips for OpenCode**:
   - The `/loop` command automatically activates `skills/loop/SKILL.md` and delegates exploration to `.opencode/agents/{diagnostician,architect,verifier,researcher,synthesizer}.md`.
   - Ensure OpenCode's terminal permissions allow running git commits and tests.

---

### C. Claude Code

In Claude Code (`claude` CLI):

1. **Skill & Subagent Configuration**:
   Install all 5 skills and scaffold `.claude/agents/`:
   ```bash
   python tools/install_skill.py --all --host claude
   python skills/loop/scripts/init_loop.py --target-dir . --host claude
   ```
2. **Initial Prompt**:
   ```
   /loop "Start the autonomous optimization cycle following skills/loop/SKILL.md. Check .agents/knowledge/index.md, run the baseline evaluation, and close the dominant opportunity gap."
   ```
3. **Tips for Claude Code**:
   - Instruct Claude Code to keep individual terminal outputs bounded (`head -n 50` or using structured JSON).
   - Use git commands cleanly without leaving uncommitted files.

---

### D. OpenAI Codex CLI

In OpenAI Codex CLI:

1. **Skill Configuration**:
   Install all 5 skills via:
   ```bash
   python tools/install_skill.py --all --host codex
   ```
2. **Command / Prompt**:
   ```
   $loop Run the autonomous optimization loop following skills/loop/SKILL.md.
   Focus on maximizing the target objective while strictly upholding project invariants.
   Commit working tree before each evaluation run and document all accepted findings.
   ```

---

## 3. Best Practices for Human Supervisors

- **Permissions**: Grant the agent terminal execution and git permissions so it can autonomously commit, evaluate, test, and push.
- **Knowledge Base as Source of Truth**: Encourage the agent to read and update `.agents/knowledge/` leaves (`invariants.md`, `decisions/`, `capabilities.md`). This guarantees that context survives session restarts and context truncations.
- **Pre-Evaluation Snapshots**: Ensure the agent always commits candidate code before running evaluations. Dirty worktrees cause evaluator provenance checks to fail.
- **Verification Gates**: Never accept candidates that fail invariant unit tests, even if they show short-term metric improvements.
