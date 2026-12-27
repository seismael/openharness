# RFC-0006: Subagent Orchestration & Dynamic Skill Activation Protocol

- **RFC Number:** 0006
- **Title:** Subagent Orchestration & Dynamic Skill Activation Protocol
- **Status:** Proposed Standard
- **Category:** Standards Track
- **Version:** 1.0.0-draft
- **Date:** October 2026
- **Authors:** Seismael & Antigravity Advanced Agentic Engineering Team

---

## Abstract

This document defines the normative requirements for **Subagent Orchestration** and **Dynamic Skill Activation** in the Open Harness Protocol (OHP). First-generation autonomous loops frequently exhibit "monolithic inline execution," where a single executive agent executes deep codebase searches, heavy multi-megabyte log parsing, indicator calculation, and code modifications within a single parent context window. This behavior inflates context to millions of tokens, accelerates context compaction, degrades reasoning depth, and induces false handoff anxiety. RFC-0006 specifies an **Orchestrator-Worker Split**, defines strict **Delegation Thresholds**, establishes the **Front-to-Skill Dynamic Activation Ladder**, and details native harness adaptation across OpenCode, Claude Code, and Antigravity.

---

## 1. Terminology & Conformance

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in BCP 14 [RFC 2119].

- **Session Orchestrator (Parent Agent):** The top-level executive agent running inside the primary session. It holds the loop state machine, decides the active move, executes git commits, and enforces invariant gates.
- **Worker Subagent (Child Agent):** An isolated, ephemeral, read-only agent spawned to perform deep exploratory searches, AST cross-references, or log digestion in a segregated context window.
- **Dynamic Skill Activation:** The explicit, in-session loading of domain-specific instructions and procedures into context only when the corresponding engineering front is active.

---

## 2. Motivation: The Monolithic Context Degradation Anti-Pattern

Empirical analysis of long-running autonomous loop sessions demonstrates that when agents perform all actions monolithically:
1. **Context Bloat:** 1,000+ tool calls (grepping tens of files, reading wide test suites, inspecting 80MB execution logs) inflate the parent context past 2M tokens.
2. **Context Compaction Disruption:** Frequent automated compactions discard nuanced transient observations, requiring repeated re-orientation.
3. **Budget & Handoff Anxiety:** As context grows, models exhibit learned hesitations, falsely concluding that large context mandates terminating the loop and yielding to the user.
4. **Skill Neglect:** Specialized domain skills registered in the environment sit completely unused because the agent relies on raw shell commands and generic pretraining rather than formal skill runbooks.

---

## 3. The Orchestrator-Worker Architecture

OHP mandates a strict functional separation between executive decisions and exploratory compute:

```
┌─────────────────────────────────────────────────────────────┐
│                 PARENT SESSION ORCHESTRATOR                 │
│  - Owns .agents/loop/ (loop.json, journal.jsonl)            │
│  - Evaluates Dual Gates (RFC-0002)                          │
│  - Dispatches Moves via Expected Value (RFC-0003)           │
│  - Applies Code Diffs & Makes Semantic Git Commits          │
│  - Context Budget: Terse, Bounded, Permanent State Only     │
└──────────────┬───────────────────────────────┬──────────────┘
               │                               │
       Spawns Subagents                Loads Specialized Skills
       (Isolated Contexts)             (Front-Specific Knowledge)
               │                               │
               ▼                               ▼
┌─────────────────────────────┐ ┌─────────────────────────────┐
│     SPECIALIZED WORKERS     │ │    DYNAMIC DOMAIN SKILLS    │
│  - Diagnostician (Forensics)│ │  - Latency / Profiling      │
│  - Architect (Design/Specs) │ │  - Resource Leak Diagnosis  │
│  - Implementer (Builder)    │ │  - Cross-Workload Matrix    │
│  - Verifier (Gate Audits)   │ │  - Formal Specification     │
│  - Synthesizer (Log Bounds) │ │  * Loaded dynamically       │
│  * Output: <= 2,500 bytes   │ │                             │
└─────────────────────────────┘ └─────────────────────────────┘
```

---

## 4. Mandatory Subagent Delegation Thresholds

An OHP Orchestrator **MUST NOT** perform deep exploration or large-scale data digestion directly in its main conversation turn. An Orchestrator **SHALL** delegate the task to a read-only subagent whenever any of the following conditions are met:

1. **Broad File System Exploration:** Any task requiring inspection or pattern-matching across $> 3$ files where the target path is not pre-known.
2. **Heavy File Digestion:** Reading or parsing any log, dataset partition, or ledger exceeding $50\text{ KB}$ (e.g. `traces.jsonl`, `metrics.jsonl`, `decisions.jsonl`).
3. **Spec Alignment & Cross-Reference Sweeps:** Auditing adherence across multiple normative documents or work packages.
4. **Multi-Step Diagnostic Probing:** Formulating counterfactual loss attribution that requires multi-query iterative scripting.

### 4.1 Subagent Contract & Deliverable Bounds
When dispatching a subagent, the Orchestrator MUST enforce:
- **Single-Writer Lease & Read-Only Invariant:** Analytical subagents (`architect`, `diagnostician`, `verifier`, `researcher`, `synthesizer`) MUST NOT edit code, delete files, or make git commits (`permissions.edit: deny`). Under an approved Execution Packet (`loop.packet.v1`), only the `implementer` specialist (`model_tier: flash`, `write_lease: packet_only`) may apply declared file edits with RFC-0018 mutation exactness.
- **Director Git Exclusivity:** Subagents MUST NEVER make git commits, reset branches, or mutate `.agents/loop/loop.json` (`permissions.git_mutation: deny`).
- **Strict Output Projection:** Subagents MUST return a structured, bounded finding or receipt $\le 2,500$ bytes containing:
  1. Root cause summary or execution status ($\le 5$ bullet points).
  2. Exact evidence locations (`path:line` format) or modified ranges.
  3. Actionable recommendation or verification command exit code.

---

## 5. Generic Semantic Front-to-Skill Matching Protocol

An OHP Orchestrator operating within an environment exposing modular domain skills MUST NOT ignore registered skills. Prior to dispatching work on an engineering front, the Orchestrator SHALL dynamically inspect available host skills (`.agents/skills/`, `.opencode/skills/`, or host tools) and bind them to the active engineering front according to their semantic archetypes.

### 5.1 Canonical Semantic Front-to-Skill & Model-Tier Dispatch Matrix

| Canonical Front | Target Objective / Operation | Matched Core / Domain Skill Archetype | Dedicated Persona | `model_tier` (Escalate) |
| :--- | :--- | :--- | :--- | :--- |
| **`orient`** | Baseline verification, worktree integrity, profile & wiki boot | `knowledge`, `characterize` | `researcher` | `flash` (`pro`) |
| **`discover`** | Inventory CLI surfaces, benchmarks, and installed skills | `knowledge`, `*-discovery` | `researcher` | `flash` (`pro`) |
| **`audit`** | Interface compliance, safety boundary checks, static linting | `audit`, `*-audit`, `*-lint`, `*-security` | `verifier` | `flash` (`pro`) |
| **`diagnose`** | Bottleneck profiling, latency decomposition, error clustering | `*-diagnosis`, `*-profiling`, `*-metrics` | `diagnostician` | `pro` (`pro`) |
| **`research`** | Theoretical bounds, literature/spec review, capability mining | `*-research`, `*-spec`, `*-oracle` | `researcher` / `synthesizer` | `flash` (`pro`) |
| **`debug`** | Root-cause defect isolation, minimal repro, regression fix | `*-debug`, `*-diagnosis`, `audit` | `diagnostician` (`pro`) $\to$ `implementer` (`flash`) $\to$ `verifier` (`flash`) | `pro` / `flash` |
| **`improve`** | Algorithmic refactoring, caching, data structure optimization | `*-optimization`, `*-refactor`, `*-tuning` | `architect` (`pro`) $\to$ `implementer` (`flash`) | `pro` / `flash` |
| **`harden`** | Regression defense, determinism checks, edge-case testing | `*-validation`, `*-fuzzing`, `*-testing` | `verifier` (`flash`) $\to$ `implementer` (`flash`) | `flash` (`pro`) |
| **`performance`** | Hardware ceiling comparison, flamegraph/memory profiling | `*-profiling`, `*-benchmark`, `*-performance` | `diagnostician` | `pro` (`pro`) |
| **`pipeline`** | Build system, CI matrix, receipt aggregation | `*-pipeline`, `*-ci`, `*-build` | `synthesizer` (`flash_lite`) $\to$ `implementer` (`flash`) | `flash_lite` (`flash`) |
| **`knowledge`** | Map of Content indexing, invariant compounding | `knowledge`, `enhance`, `*-docs` | `synthesizer` | `flash_lite` (`flash`) |
| **`plan`** | Sub-target decomposition, EV ranking, structural roadmapping | `audit`, `*-planning` | `architect` | `pro` (`pro`) |

---

## 6. Harness Persona Harmonization & Multi-Model Tiering

To guarantee complete portability and optimal token cost-efficiency across agent harnesses, project scaffolding MUST declare the 6 specialized agent personas (`diagnostician`, `architect`, `implementer`, `verifier`, `researcher`, `synthesizer`) with explicit `model_tier` (`pro`, `flash`, `flash_lite`) and `max_output_bytes: 2500` in formats natively discoverable by each host runtime:

1. **OpenCode:** Materialized as Markdown definitions in `.opencode/agent/<name>.md` and `.opencode/agents/<name>.md` with `model_tier`, `temperature: 0.0`, and `max_output_bytes: 2500` frontmatter.
2. **Claude Code / MCP:** Materialized as Markdown definitions in `.claude/agents/<name>.md` and tool definitions in `tools/mcp_server.py`.
3. **Antigravity / Generic OHP:** Materialized as declarative YAML descriptors in `.agents/subagents/<name>.yaml` with `model_tier`, `model_routing`, `escalate_to`, `matched_fronts`, `max_output_bytes: 2500`, and `permissions`, plus `model_routing` and `discovered_skills` in `.agents/loop/env.json`.

Scaffolding tools (such as `skills/loop/scripts/init_loop.py`) MUST generate `.agents/subagents/*.yaml` and host-specific agent descriptors to ensure zero runtime friction across all environments.

---

## 7. Non-Normative Case Study: Generic Skill Mapping

> [!NOTE]
> The mapping below illustrates how a project binds its own domain-specific skills into OHP's generic canonical fronts. The skill names are illustrative; the fronts are the protocol's.

| Canonical Front | Domain Skill | Assigned Role |
| :--- | :--- | :--- |
| `diagnose` | `bottleneck-profiling` (locate the dominant loss) | Diagnostician |
| `diagnose` | `failure-reproduction` (minimal causal repro) | Diagnostician |
| `improve` | `scenario-generalization` (behavior across cases) | Verifier |
| `improve` | `experiment-design` (combinatorial matrix testing) | Architect |
| `research` | `theoretical-limit-analysis` (oracle comparison) | Synthesizer |
| `harden` | `holdout-discipline` (overfitting prevention) | Verifier |
