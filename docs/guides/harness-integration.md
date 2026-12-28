# Universal Harness Integration Guide

How to integrate **OpenHarness** and the **Open Harness Protocol (OHP)** natively across all major AI agent runtimes and developer environments.

---

## Supported Agent Runtimes

| Harness | Integration Mechanism | Command / Activation | Memory Persistence |
| :--- | :--- | :--- | :--- |
| **Claude Code** | Native Plugin / Skills directory | `/loop "<target>"`, `/audit` | `.agents/loop/` |
| **Google Antigravity (CLI & IDE)** | Native Skills + Slash Commands | `/loop "<target>"`, Subagents | `.agents/loop/` |
| **OpenCode** | Global / Workspace Skills | Headless in-session prompt | `.agents/loop/` + DB |
| **Cursor / Windsurf** | Model Context Protocol (MCP) + Rules | MCP Tools: `loop_status`, etc. | `.agents/loop/` |
| **Headless CI/CD (GitHub Actions)** | Native Agent Runner (`opencode run`, `claude -p`) | Scheduled nightly cron | Git PR with receipts |

---

## 1. Anthropic Claude Code

Claude Code supports OpenHarness either via its official plugin system or via direct skill installation.

### Option A: Plugin Installation (Recommended)
Add the marketplace and install with two commands:
```bash
/plugin marketplace add seismael/openharness
/plugin install openharness@openharness-marketplace
```

### Option B: Local Project Installation
Copy the skills directly to `.claude/skills/` in your repository:
```bash
python tools/install_skill.py --skill loop --to .claude/skills/loop
python tools/install_skill.py --skill audit --to .claude/skills/audit
```

### Launching the Autonomous Loop in Claude Code
```bash
/loop "Optimize database connection pooling in src/db.rs to reduce P99 query latency under 5ms without increasing memory"
```

---

## 2. Google Antigravity (CLI & IDE)

Antigravity natively discovers Agent Skills placed in the user directory or project root.

### Installation
Synchronize all bundled skills, the native global lifecycle plugin (`PreInvocation`,
`PreToolUse`, and `Stop` completeness guards), and the global protocol across both
`agy` CLI and Antigravity IDE in one command:
```bash
python3 tools/sync_harness.py --apply
python3 tools/sync_harness.py --check
```
Or install individual skills directly into `~/.agents/skills/`:
```bash
python3 tools/install_skill.py --skill loop --to ~/.agents/skills/loop --sync
python3 tools/install_skill.py --skill audit --to ~/.agents/skills/audit --sync
python3 tools/install_skill.py --skill knowledge --to ~/.agents/skills/knowledge --sync
```

### Usage in Antigravity
Launch with the slash command:
```bash
/loop "Execute autonomous loop on this repository to achieve target in docs/knowledge/profile.yaml"
```
Antigravity automatically leverages `invoke_subagent` to delegate high-volume diagnostic analysis to read-only subagents, preserving the primary context window.

---

## 3. OpenCode

OpenCode discovers skills from `~/.config/opencode/skills/` or repository-level `.opencode/skills/`.

### Installation
```bash
# Workspace-specific installation
python tools/install_skill.py --skill loop --to .opencode/skills/loop
python tools/install_skill.py --skill knowledge --to .opencode/skills/knowledge
```

### Execution
Initiate an in-session loop with the standard prompt:
```text
Execute the autonomous optimization loop according to skills/loop/SKILL.md:
- Target is declared in .agents/loop/knowledge/profile.yaml.
- Stage minimal candidates via git snapshots before running benchmarks.
- Enforce dual-gate verification (gain + zero regressions).
- Record all results in .agents/loop/journal.jsonl.
```

### Harness optimization adapter
The OpenCode adapter installs the `/openharness` command and a read-only `harness-editor`
subagent, bound to the native V2 surfaces (`AGENTS.md`, `.opencode/agents/`,
`.opencode/skills/`, `.opencode/plugins/`):

```bash
mkdir -p .opencode/commands .opencode/agents
cp adapters/opencode/commands/openharness.md .opencode/commands/openharness.md
cp adapters/opencode/agents/harness-editor.md .opencode/agents/harness-editor.md
openharness init
openharness audit --manifest harness.json
openharness lock
```

See **[adapters/opencode/README.md](../../adapters/opencode/README.md)** for the kind
bindings and a starter `harness.json`. The audit is deterministic and model-free; adoption
still requires a probe receipt for the exact harness state (RFC-0009). The lockfile records
the accepted state so a later edit becomes an attributed drift line (RFC-0016).

The adapter command exposes one sub-mode per command. The commands implement RFC-0009
through RFC-0017 and all ship inside the installed skill; without a console script, use
`python <skill>/scripts/openharness_cli.py <command>`:

| Command | Question | RFC |
| :--- | :--- | :--- |
| `init` | What harness already exists here? | — |
| `lock` | What state did we accept? | 0016 |
| `plan` | What changed since we accepted it? | 0016 |
| `audit` | What is the surface, and does it hold together? | 0009 |
| `verify` | Is this journal entry coherent? | 0010 |
| `select` | Which output wins, without knowing its author? | 0010 |
| `cases` | Did the declared cases behave as expected? | 0012 |
| `telemetry` | What did the effort cost and what did it buy? | 0011 |
| `inventory` | Which declared capabilities actually exist? | 0013 |
| `failures` | Why did iterations fail, and is a class recurring? | 0014 |
| `policy` | Is this action allowed, denied, or undecided? | 0015 |
| `report` | What is the whole picture in one artifact? | — |

Declare the surface in `harness.json`, the required kinds in `requirements.json`, the
evaluation inputs in `cases.json`, and the guardrails in `policy.json`. The repository runs
all four, plus the committed `harness.lock`, against itself in CI, so the declarations
cannot drift from the tree.

---

## 4. Cursor & Windsurf (via MCP Server)

For IDE-based agents like Cursor and Windsurf, OpenHarness provides a zero-dependency **Model Context Protocol (MCP)** server: `tools/mcp_server.py`.

### Configuring MCP in Cursor
Add the following to your Cursor MCP configuration (`~/.cursor/mcp.json` or project settings):

```json
{
  "mcpServers": {
    "agentic-loop": {
      "command": "python",
      "args": ["tools/mcp_server.py"],
      "env": {
        "AGENTIC_LOOP_ROOT": "."
      }
    }
  }
}
```

### Available MCP Tools
- **`loop_status`**: Returns current iteration, champion commit, metric ground truth, and active front.
- **`loop_step`**: Returns the highest Expected-Value move from `plans/next_moves.json`.
- **`loop_verify`**: Checks that the project seam and `profile.yaml` are present; it is not the journal-contract validator. That validator is `openharness_verify.py` in the `loop` skill (RFC-0010).
- **`loop_journal`**: Fetches recent chronological iteration receipts from `journal.jsonl`.

### Project Rule Integration (`.cursorrules`)
Include the following directive in `.cursorrules`:
```text
When executing autonomous optimization or refactoring tasks:
1. Always check loop state using the `loop_status` tool.
2. Commit working tree changes before running evaluations (`feat(candidate): ...`).
3. If tests or invariants fail, immediately roll back (`git reset --hard HEAD~1`).
4. Suppress verbose CLI output and return scalar JSON receipts only.
```

---

## 5. Headless CI/CD Runners (GitHub Actions)

Deploy OHP as an overnight research workflow running on a scheduled cron:

```yaml
name: Nightly Autonomous Optimization
on:
  schedule:
    - cron: '0 23 * * *' # Every night at 11:00 PM UTC

jobs:
  optimize:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Set up Environment
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Execute Overnight Autonomous Loop
        env:
          OPENCODE_API_KEY: ${{ secrets.DEEPSEEK_API_KEY }}
        run: |
          opencode run --prompt "/loop 'Execute nightly autonomous optimization per .agents/loop/knowledge/profile.yaml'"

      - name: Create Pull Request with Mathematical Receipts
        uses: peter-evans/create-pull-request@v6
        with:
          title: "Autonomous Optimization: Verified Invariant-Safe Improvements"
          branch: "agents/nightly-improvements"
          body-path: ".agents/loop/plans/nightly_pr_summary.md"
```
