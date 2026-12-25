# Agent Ecosystem: On-Demand Specialists and Subagents

The optimization loop operates using the **Director-Specialist Pattern**.
The main in-session loop acts as the **Director** (the sole writer to the project codebase and git).
To preserve tokens and ensure deep domain rigor, the Director delegates bounded analysis to
**Specialists** hosted under **`.agents/`**.

---

## 1. Directory Structure: `.agents/`

```
<project-root>/
└── .agents/
    ├── skills/                  # Installed portable skills
    │   ├── loop/                # The in-session loop engine
    │   ├── audit/               # Domain risk and codebase audit
    │   ├── knowledge/           # Indexed wiki manager
    │   ├── characterize/        # Agent setup tailoring
    │   └── enhance/             # Workflow and efficiency tuner
    └── subagents/               # Specialized personas (built on demand)
        ├── diagnostician.yaml   # Causal root-cause and bottleneck specialist
        ├── architect.yaml       # Structural design and invariant specialist
        ├── verifier.yaml        # Dual-gate and regression verification specialist
        └── synthesizer.yaml     # Log digestion and bounded projection specialist
```

---

## 2. Standard Specialist Personas

When tackling complex optimization, the loop deploys or invokes standard specialized personas:

### A. Diagnostician (`.agents/subagents/diagnostician.yaml`)
- **Role**: Causal Root-Cause & Profiling Specialist.
- **Tools**: Read-only (file viewing, grep, benchmark/profiler analysis).
- **Mandate**: Localizes the single dominant component of drag, latency, memory leak, or opportunity gap.
- **Contract**: Never suggests random code changes; produces a falsifiable hypothesis with exact `file:line` citations.

### B. Architect (`.agents/subagents/architect.yaml`)
- **Role**: Structural Design & Invariant Specialist.
- **Tools**: Read-only codebase synthesis and architecture modeling.
- **Mandate**: Formulates minimal, decoupled mechanism changes (not just parameter tweaks). Ensures zero violations of project architectural boundaries and invariants.
- **Contract**: Emits a targeted, atomic candidate plan specifying the minimal diff required.

### C. Verifier (`.agents/subagents/verifier.yaml`)
- **Role**: Dual-Gate Verification & Regression Specialist.
- **Tools**: Read-only test execution and artifact inspection.
- **Mandate**: Validates both Gate A (primary metric gain) and Gate B (zero invariant regression).
- **Contract**: Validates whether test fixtures were updated nominally or if real regressions occurred.

### D. Synthesizer (`.agents/subagents/synthesizer.yaml`)
- **Role**: Log Digestion & Bounded Projection Specialist.
- **Tools**: Read-only log parsing and AST summarization.
- **Mandate**: Consumes multi-megabyte evaluator outputs, trace files, or compiler errors and boils them down to a strictly bounded projection (≤ 2,500 bytes).
- **Contract**: Never dumps raw logs into conversation context.

---

## 3. Dynamic On-Demand Subagent Generation

When the loop encounters a novel project domain (e.g. GPU kernel optimization, distributed consensus,
smart contract formal verification), it dynamically builds a new specialist under `.agents/subagents/`:

1. **Detect Need**: A sub-axis in `.loop/coverage.json` requires domain-specific tooling or heavy AST inspection.
2. **Materialize Persona**: The loop writes `.agents/subagents/<specialist>.yaml` defining:
   - System prompt with domain axioms and boundary constraints.
   - Required read-only tools.
   - Strict return format contract (≤ 2,500 bytes with line references).
3. **Invoke across Harnesses**:
   - **Antigravity / Generic**:
     ```yaml
     Subagent:
       TypeName: research
       Role: "Causal Forensics Specialist"
       Prompt: "Analyze missed trades in .agents/loop/scratch/gap.json. Identify top 3 suppressions with path:line."
     ```
   - **OpenCode**:
     ```javascript
     subagent({
       agent: "diagnostician", // or "researcher", "verifier", "synthesizer"
       description: "Analyze missed trades in gap.json",
       prompt: "OBJECTIVE: Produce <= 20 lines identifying top 3 suppressions with path:line evidence. Read-only."
     })
     ```
   - **Claude Code / MCP**:
     Invoke `run_command` via isolated child agent or MCP subagent server.
4. **Consume Bounded Output**: The main director ingests only the compact summary (<= 2,500 bytes) and applies the change.

---

## 4. Director-Only Write Invariant

To guarantee absolute determinism and prevent race conditions:
- **Subagents are strictly read-only analysts.** They never edit files, stage commits, or push branches.
- **The main session Director is the sole writer.** It reviews evidence from specialists, applies the minimal surgical diff, commits the pre-evaluation snapshot, and executes adoption.
- **Context Protection Guarantee:** Heavy file scans (> 3 files) and multi-megabyte artifact parsing (> 50 KB) MUST be executed in subagents, shielding the Director's context window from explosive token expansion.

---

## 5. External Capability Acquisition & Trust Gate

The Director may dynamically discover and install external **MCP servers, skills, agents/subagents, or CLI tools** when a real goal gap exists and the host permits installation — **never blindly**. Unknown, unverified, or unsafe candidates fail closed.

### 5.1 Five-Stage Acquisition Lifecycle

1. **Need Check (No Duplicates):** Check `openharness inventory`, `capabilities.md`, and host-installed tools first. Reuse an existing vetted capability before adding a new one.
2. **Candidate Discovery (Reputable Sources First):** Prefer official vendor/organization registries, verified marketplace entries, canonical package registries (PyPI, npm, crates.io, Go modules), and transparent open-source repositories. Avoid random forks, typosquats, or anonymous paste URLs.
3. **Fail-Closed Trust & Security Evaluation (Mandatory Before Install):** Score every candidate on the five gates below. A failure or missing evidence on any gate **blocks installation** (`REJECT`).
4. **Pinned Install & Real Smoke Probe:** Install an **exact version, tag, or commit SHA** (never unpinned `@latest` in persistent configs). Run a bounded real probe (`--version` / `--help`, MCP `initialize` + `tools/list`, or skill frontmatter/link check) before relying on the capability.
5. **Register or Roll Back:**
   - **On PASS:** Record exact name, kind (`mcp` | `skill` | `agent` | `tool`), source URL, pinned version/SHA, granted permissions, and smoke-probe result in `capabilities.md` (and update `harness.json` / `harness.lock` if part of the declared surface).
   - **On FAIL:** Uninstall/remove immediately, record the rejection rationale in `decisions.md` so future loops do not re-evaluate the same candidate, and select the next vetted candidate or synthesize a minimal local helper (RFC-0008).

### 5.2 Mandatory Evaluation Gates

| Gate | Requirement (Fail-Closed) | Immediate Reject Signal |
| :--- | :--- | :--- |
| **Provenance** | Official vendor, verified publisher, or auditable OSS repo with clear ownership. | Anonymous source, unverified fork, or mismatched org/package name (typosquat). |
| **Reputation & Maintenance** | Active maintenance, real adoption/reviews, documented changelog or release history. | Abandoned, negative security/rating reports, or suspicious brand-new single-file drop. |
| **Security & Least Privilege** | Auditable source or signed/attested artifact; minimal scopes; explicit permission boundary. | Unreviewed remote shell pipes (`curl \| sh`), obfuscated code, symlink escapes, credential exfiltration, or excessive permissions. |
| **Compatibility & Runtime** | Matches host OS/runtime with clean isolated install and no breaking dependency conflicts. | Unpinned transitive installs or conflicts with declared lockfiles/toolchains. |
| **Context & Token Cost** | Bounded tool/schema footprint; loads on demand instead of bloating always-on context. | Massive always-on tool catalog or verbose uncompacted outputs that waste tokens. |

### 5.3 Honest Enforcement Boundary

- **Deterministic (`adapter` / local scripts):** Version pinning, manifest registration, `harness.lock` hashing, symlink rejection (`tools/install_skill.py`), and smoke-probe exit codes.
- **Advisory (`documented`):** Source reputation lookup, rating assessment, and permission judgment depend on the host runtime's network/search tools and policy model (see RFC-0015). If the host lacks evidence to verify a gate, it MUST treat the gate as **unverified** and refuse installation.
