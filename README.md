# OpenHarness

**Host-native autonomous agent skills, specialist subagent orchestration, and deterministic harness verification.**

OpenHarness gives AI coding agents—across **Google Antigravity (`agy`), OpenCode, Claude Code, Codex, and Gemini CLI**—a complete suite of 5 portable, self-contained native skills and specialized subagent orchestration. It runs 100% in-session without external background daemons or mandatory wrappers.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        AI Host Environment                             │
│       Google Antigravity (agy) │ OpenCode │ Claude Code │ Codex        │
├────────────────────────────────────────────────────────────────────────┤
│                     5 Native Agent Skills                              │
│   /loop "<target>"  │  /audit  │  /characterize  │  /enhance  │  /knowledge │
├────────────────────────────────────────────────────────────────────────┤
│                Specialist Subagent Orchestration                       │
│    Director (Main Session) ──► Diagnostician │ Architect │ Verifier    │
├────────────────────────────────────────────────────────────────────────┤
│             Deterministic Harness Engine & CI Gates                    │
│   Zero-dependency stdlib scripts (openharness_cli.py) │ harness.lock   │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 1. Five Native Skills

Every workflow belongs to one of five self-contained skills:

| Skill | Entry Point | Purpose |
| :--- | :--- | :--- |
| **`loop`** | `/loop "<target>"` | Autonomous continuous optimization engine. Iteratively executes diagnosis, candidate formulation, dual-gate verification, and knowledge compounding until the objective is reached. |
| **`audit`** | `/audit` | Comprehensive project audit (local workspace or remote URL) against goals, domain requirements, and production risks; produces structured implementation plans. |
| **`characterize`** | `/characterize` | Tailors an AI agent's native setup, instructions, models, and permissions to goals, domains, and cost constraints. |
| **`enhance`** | `/enhance` | Session-based agent enhancement: reviews actual interaction transcripts and optimizes instructions, workflows, and token efficiency. |
| **`knowledge`** | `/knowledge` | Maintains an indexed, token-frugal, Obsidian-compatible local Markdown wiki (`.agents/knowledge/`) to eliminate exploration and context drift across sessions. |

---

## 2. One-Command Native Installation

Install all 5 skills directly into your host agent's native discovery path in a single command:

```sh
# Antigravity CLI (~/.gemini/antigravity-cli/skills/)
python tools/install_skill.py --all --host agy

# OpenCode (~/.config/opencode/skills/)
python tools/install_skill.py --all --host opencode

# Claude Code (~/.claude/skills/)
python tools/install_skill.py --all --host claude

# Codex CLI (~/.agents/skills/)
python tools/install_skill.py --all --host codex

# Gemini CLI (~/.gemini/skills/)
python tools/install_skill.py --all --host gemini

# Project-local installation (.agents/skills/ in current repo)
python tools/install_skill.py --all --host agy --scope project
```

Once installed, your agent discovers the skills natively. No external runtime or CLI wrapper is required.

---

## 3. Subagent Orchestration & Token Economy

Complex engineering tasks fail when a single context window is flooded with search greps, compiler dumps, and raw logs. OpenHarness enforces a strict **Director-Specialist architecture**:

- **Parent Session (Director)**: Holds high-level state, enforces dual gates, and applies approved mutations. Never pollutes context with raw log dumps or multi-file AST scans.
- **Specialized Subagents** (`.agents/subagents/*.yaml` or host `.opencode/agent/*.md`, fanned out in parallel for read-only work):
  - `diagnostician` (`pro`): Root-cause causal analysis, profiler trace digestion, bottleneck localization.
  - `architect` (`pro`): Invariant preservation and vertical/horizontal Execution Packet formulation.
  - `implementer` (`flash`, Single-Writer Lease): Applies `active_packet.json` (`apply_packet.py`) with RFC-0018 exactness.
  - `verifier` (`flash`): Dual-gate verification, runtime parity checks, and incomplete-slice/regression audits.
  - `researcher` (`flash`): Fast AST symbol mapping, domain/standards discovery, and skill/MCP gap detection.
  - `synthesizer` (`flash_lite`): Multi-megabyte log digestion into byte-bounded projections (`≤ 2,500 bytes`).
- **Standard Unified Directory Structure**:
  - `.agents/knowledge/`: Bounded Map of Content (MOC) wiki (`index.md`, `invariants.md`, `architecture.md`, `capabilities.md`, `decisions.md`).
  - `.agents/subagents/`: Host-agnostic specialist persona declarations.
  - `.agents/loop/`: Durable state (`loop.json`, `coverage.json`, `env.json`), candidates, journals, and disposable scratchpad (`scratch/`).

---

## 4. Deterministic Harness Engine & CI Gating

Behind the scenes, the skills execute deterministic, zero-dependency helper scripts (`skills/loop/scripts/openharness_cli.py`) to measure the harness, produce 2,500-byte receipts, and verify invariants without network access or model calls.

For pull-request verification and CI gating, the same engine is available as a standalone package (`openharness`) or GitHub Action:

```sh
pipx install openharness       # optional standalone CLI
```

### GitHub Actions Pull Request Gate

```yaml
- uses: seismael/openharness@v0.2.0
  with:
    manifest: harness.json
    requirements: requirements.json
    lock: harness.lock
    comment: true
```

### The Deterministic Surface Contract

| Question | Command | Artifact |
| :--- | :--- | :--- |
| What is my harness, and is it coherent? | `openharness audit` | Bounded audit receipt |
| Where does the context budget go? | `openharness context` | Layered token receipt |
| Did the harness change, and where? | `openharness lock` / `plan` | `harness.lock`, attributed drift |
| Does a change actually help? | `openharness cases` / `verify` / `telemetry` | Case and journal receipts |
| Which capabilities are missing? | `openharness inventory` / `failures` | Gap and failure receipts |

---

## Compatibility and Standards

- **Python 3.10+**: Zero external dependencies; uses Python standard library exclusively.
- **Platforms**: Linux, macOS, and Windows.
- **Normative RFC Series**: Defined under [docs/standards/](docs/standards/README.md) with strict JSON Schemas in [docs/standards/schemas/](docs/standards/schemas/).
- **Guides**:
  - [Installation Guide](docs/INSTALLATION.md)
  - [Quickstart Guide](docs/QUICKSTART.md)
  - [Commands Reference](docs/COMMANDS.md)
  - [Exit Codes](docs/EXIT-CODES.md)
  - [Validation Protocol](docs/VALIDATION.md)

## License

Code is MIT. Protocol specifications CC-BY-4.0.
