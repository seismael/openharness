# Quickstart

OpenHarness operates on two complementary levels:
1. **In-Session Native Skills**: Autonomous optimization, auditing, setup, and knowledge management running directly inside your agent session (`agy`, `opencode`, `claude`, `codex`).
2. **Deterministic Harness Engine**: An internal zero-dependency helper and CI gate that declares, locks, measures, and proves the harness surface.

---

## Part 1: Native In-Tool Workflow (30 Seconds)

### 1. Install the 5 Skills into your AI Host

Run from a cloned or downloaded copy of this repository:

```sh
# For Google Antigravity (agy):
python tools/install_skill.py --all --host agy

# For OpenCode:
python tools/install_skill.py --all --host opencode

# For Claude Code:
python tools/install_skill.py --all --host claude

# For Codex CLI:
python tools/install_skill.py --all --host codex
```

### 2. Run Natively Inside Your Agent Session

Once installed, open your coding agent in any project repository and trigger workflows using natural commands:

- **Configure the Agent**: Run `/characterize` to tailor instructions, permissions, and models to your project.
- **Maintain Knowledge**: Run `/knowledge` to build and verify a token-frugal `.agents/knowledge/` Map of Content wiki.
- **Audit the Codebase**: Run `/audit` to identify defects, gaps, and architectural improvements with structured plan handoffs.
- **Optimize Autonomously**: Run `/loop "maximize end-to-end throughput across all endpoints"` to start continuous iterative cycles of diagnosis, candidate snapshot, dual-gate verification, and compounding.
- **Enhance Performance**: Run `/enhance` to review session interaction logs and refine agent efficiency.

During active execution, your agent acts as the executive Director, fanning out independent read-only specialists (`diagnostician`, `architect`, `verifier`, `researcher`, `synthesizer`) in parallel and delegating packet edits to `implementer` (`flash`) under Single-Writer Lease.

---

## Part 2: Under the Hood & CI Gating

Behind the scenes, the skills run the bundled deterministic engine (`skills/loop/scripts/openharness_cli.py`) to generate byte-bounded receipts (`≤ 2,500 bytes`) and guarantee zero drift.

You can also use this engine directly for CI verification and pull-request gating:

### 1. Discover the Harness Surface

```sh
openharness init
```

This scans your repository for instructions (`AGENTS.md`, `CLAUDE.md`), skills, subagents, and tools, creating `harness.json` and `harness.lock`.

### 2. Audit the Harness

```sh
openharness audit --manifest harness.json
```

Verifies component reachability, checks for dead links, and validates always-on token budgets.

### 3. Lock and Check Drift

```sh
openharness lock              # write harness.lock
openharness plan --check      # exit 0 when code matches lock, 1 on drift
```

### 4. Gate in GitHub Actions

Add this step to your pull request workflow:

```yaml
name: harness
on: [pull_request]
jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: seismael/openharness@v0.2.0
        with:
          manifest: harness.json
          requirements: requirements.json
          lock: harness.lock
          comment: true
```

---

## Where to Go Next

- Learn how the skills coordinate: [Loop Skill](../skills/loop/SKILL.md) and [Audit Skill](../skills/audit/SKILL.md).
- Detailed installation options: [docs/INSTALLATION.md](INSTALLATION.md).
- Deterministic CLI command reference: [docs/COMMANDS.md](COMMANDS.md).
- Protocol standards and schemas: [docs/standards/README.md](standards/README.md).
