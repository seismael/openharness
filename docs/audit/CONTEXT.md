# Audit Context

## Target

- Repository: `https://github.com/seismael/openharness`
- Local workspace: `.`
- Audited commit: `0b48abe320d05a7e77483456913fe0f5462e246c`
- Delivery mode: Local filesystem (`docs/audit/`)
- User focus: End-to-end audit across all layers—from product idea, beneficial usage, and Skill-First native agent/subagent orchestration UX across `agy`, `opencode`, `claude`, and `codex` down to deep internal implementation, schemas, scripts, adapters, and 100% generic/domain-agnostic purity.

## Domain brief

- Problem space: Standardizing, measuring, certifying, and evolving AI-agent harnesses (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, skills, commands, subagents, hooks, and MCP servers) across coding agents (`agy` / Antigravity, `opencode`, `claude`, `codex`, `cursor`, `gemini`).
- Value proposition:
  1. **Skill-First Native Agent & Subagent Orchestration (The Core Product)**:
     - **`loop` (`skills/loop/`)**: Autonomous in-session continuous optimization engine invoked natively via `/loop "<target>"`. Uses the Director-Specialist pattern to delegate heavy read-only analysis to native subagents (`diagnostician`, `architect`, `verifier`, `synthesizer`), snapshots candidates in git, enforces dual-gate verification, and compounds durable memory in `.agents/loop/` and `.agents/knowledge/`.
     - **`audit` (`skills/audit/`)**: Evidence-backed repository and architecture audit protocol producing validated execution packets in `docs/audit/`.
     - **`characterize` (`skills/characterize/`)**: Host-native agent configuration tailoring backed by `change_bundle.py` with atomic backup and rollback.
     - **`enhance` (`skills/enhance/`)**: Session-history-driven harness optimization backed by `review_ledger.py`.
     - **`knowledge` (`skills/knowledge/`)**: Token-efficient, Markdown-link-indexed project wiki protocol (`.agents/knowledge/`) backed by `validate_knowledge.py`.
  2. **Bundled Deterministic Receipt & CI Engine (`skills/loop/scripts/openharness/`, OHP v0.2.0 / RFC-0001..0018)**:
     - Zero-dependency, model-free helper scripts bundled inside `skills/loop/scripts/` with capped 2500-byte canonical JSON receipts and uniform exit codes (`0` clean, `1` findings/drift, `2` usage/schema error, `3` ask) that the skills invoke behind the scenes and that CI runs on pull requests (`seismael/openharness@v0.2.0`).
- Key external constraints or conventions:
  - Python >= 3.10 standard library only for deterministic helper scripts; zero runtime model or network calls.
  - All receipts capped at 2500 UTF-8 bytes (`openharness.jsonio.MAX_RECEIPT_BYTES`).
  - Domain-agnostic protocol vocabulary enforced by `tests/test_generic_purity.py` and release boundary enforced by `tools/check_release.py`.
  - Mutation exactness policy (RFC-0018) enforced by `adapters/opencode/plugins/mutation-guard.ts` and `tools/check_mutation_policy.py`.

## Architecture map

- Entrypoints:
  - **Primary User Entrypoints (Native Skills)**: `skills/{loop,audit,characterize,enhance,knowledge}/SKILL.md`, installed into the user's host (`~/.gemini/antigravity-cli/skills/`, `~/.config/opencode/skills/`, `~/.claude/skills/`, `~/.agents/skills/`, or project `.agents/skills/`).
  - **Native Subagents & Commands**: `.agents/subagents/{diagnostician,architect,verifier,synthesizer}.yaml`, `adapters/opencode/commands/{loop,openharness}.md`, `adapters/opencode/agents/harness-editor.md`.
  - **Bundled Skill Helper Scripts**: `skills/loop/scripts/{init_loop.py,validate_loop.py,promote_tool.py,ast_slice.py,openharness_cli.py}`, `skills/audit/scripts/validate_audit.py`, `skills/characterize/scripts/change_bundle.py`, `skills/enhance/scripts/review_ledger.py`, `skills/knowledge/scripts/validate_knowledge.py`.
  - **Installers & Release Gates**: `tools/{install_skill.py,install_harness.py,mcp_server.py,check_release.py,check_version.py,check_mutation_policy.py,e2e_check.py,update_golden.py}`.
- Core deterministic modules (`skills/loop/scripts/openharness/`):
  - `manifest.py`, `drift.py`, `jsonio.py`, `schemas.py`, `journal.py`, `paths.py`, `digest.py`, `errors.py`, `receipts.py`, and 13 subcommands in `commands/`.
- State, data, and external boundaries:
  - Self-certification manifests at repo root: `harness.json`, `requirements.json`, `cases.json`, `policy.json`, `harness.lock`.
  - Normative JSON Schemas in `docs/standards/schemas/*.schema.json` and RFCs in `docs/standards/rfc-0001..0018*.md`.

## Checks executed

- `python -B tools/check_release.py`: Passed (`Release checks passed: 5 skill bundle(s)`).
- `python -B tools/check_version.py`: Passed (`version 0.2.0 consistent across 9 surfaces`).
- `python -B tools/check_mutation_policy.py`: Passed (`mutation policy: conforming`).
- `python -B skills/loop/scripts/openharness_cli.py audit --manifest harness.json`: Exited `0` (`fingerprint`: `a2842e28c736c60a6e21cd69138e26af8310f4a988aab308f4387f81e2193340`).
- `python -B skills/loop/scripts/openharness_cli.py lock --check --manifest harness.json`: Exited `0` (`match: true`).
- `python -B skills/loop/scripts/openharness_cli.py plan --check --manifest harness.json`: Exited `0` (`no drift`).
- `python -B skills/loop/scripts/openharness_cli.py verify --manifest harness.json --requirements requirements.json`: Exited `0`.
- `python -B skills/loop/scripts/openharness_cli.py policy --manifest harness.json --policy policy.json --cases cases.json --requirements requirements.json`: Exited `0`.
- `python -B skills/loop/scripts/openharness_cli.py cases --cases cases.json --only hardening --workdir .`: **Failed** (exit code `1`, `ModuleNotFoundError: No module named 'mcp_server'` in `unittest`).
- `python -B -m unittest discover -s tests -q`: **Failed** (`Ran 161 tests`, `FAILED (errors=4)` in `test_mcp_server`, `test_production_hardening`, `test_release_metadata`, `test_tools_units`).
- `python -B -m unittest discover -s skills/{characterize,enhance,audit,knowledge}/scripts -p "test_*.py" -q`: Passed (8, 8, 32, and 4 tests respectively).

## Initial assessment

- **Strengths**:
  - The 5 skill protocols (`loop`, `audit`, `characterize`, `enhance`, `knowledge`), the Director-Specialist subagent model, the mutation-exactness guardrail (`RFC-0018`), and the stdlib-only deterministic receipt engine (`skills/loop/scripts/openharness/`) are deeply thought out.
- **Substantiated gaps**:
  - **Architectural & UX Inversion (`F-008`, `P0`)**: `README.md`, `docs/QUICKSTART.md`, `docs/INSTALLATION.md`, and `skills/loop/references/openharness.md` present the project as an external CLI (`pipx install openharness`) rather than a **Skill-First, Native Agent & Subagent Orchestration System** installed directly into `agy`, `opencode`, `claude`, or `codex`. Moreover, `tools/install_skill.py` lacks one-command `--all --host <host>` installation, and `skills/loop/references/openharness.md` calls bare `openharness` instead of the bundled `scripts/openharness_cli.py`.
  - **Self-certification & test runner break (`F-001`, `P0`)**: `openharness cases` (`hardening` case) and `python -B -m unittest` fail outside `pytest` due to missing `sys.path` bootstrapping in 4 test modules.
  - **Normative schema vs. runtime/template divergence (`F-002`, `P0`)**: `docs/standards/schemas/{loop,coverage,profile}.schema.json` contradict `init_loop.py`, `validate_loop.py`, `validate_knowledge.py`, `tools/mcp_server.py`, and `skills/loop/assets/templates/`.
  - **Polyglot, host-agnostic, and trading-domain leaks (`F-005`, `P0`)**: `init_loop.py` hardcodes `"pytest"`, emits Windows backslashes in `env.json`, and unconditionally writes `.opencode/agent/*.md`; `mcp_server.py` reports `agentic-loop-mcp` `1.0.0`; `install_harness.py` stamps `managed by agentic-tools`; and 10 trading-specific phrases (`net profit`, `missed trades`, `trade ticks`, `candles`, `Sharpe ratio`, `net PnL`) remain in `skills/loop/` and `docs/`.
  - **Broken knowledge bootstrap & missing templates (`F-003`, `P1`)**: `init_loop.py` writes `.agents/knowledge/index.md` with 3 dead links, and `skills/knowledge/assets/templates/` (referenced by 4 skills) is missing.
  - **CLI `--policy` override omission in `report` (`F-004`, `P1`)**: `openharness report` omits `"policy": args.policy` when computing lockfile drift.
  - **Import-time temp directory leak in `tools/e2e_check.py` (`F-006`, `P2`)**: `WORK = Path(tempfile.mkdtemp(prefix="ohp_e2e_"))` executes at module import time and is never cleaned up.
  - **`drift.py` subdirectory `root` resolution & conformance test completeness (`F-007`, `P2`)**: `drift.py` resolves `root` against `cwd` when `stats is None`; `test_ohp_conformance.py` omits `RFC-0018`; `test_cli_contract.py` omits `context`.
