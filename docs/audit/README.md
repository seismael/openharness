# Audit: OpenHarness (`seismael/openharness`)

- Repository: `https://github.com/seismael/openharness`
- Audited commit: `0b48abe320d05a7e77483456913fe0f5462e246c`
- Focus: End-to-end audit across product idea, beneficial usage, skill-first native agent/subagent orchestration UX, CLI/skill boundaries, normative schemas, deterministic implementation, and 100% domain/host-agnostic purity.
- Status: Audit implementation complete (`17` accepted / `done` (`F-001`..`F-017`), `0` undecided, `0` deferred, `0` rejected, `0` blocked)

## Findings and plans

| ID | Kind | Priority | Severity | Confidence | Status | Plan | Depends on | Summary |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [F-001](findings/F-001.md) | defect | P0 | high | confirmed | accepted | done | — | Self-certification gate `openharness cases` (`hardening` case) and `unittest` discovery fail with `ModuleNotFoundError` outside `pytest` |
| [F-002](findings/F-002.md) | defect | P0 | high | confirmed | accepted | done | — | Normative OHP JSON Schemas (`loop`, `coverage`, `profile`) contradict `init_loop.py`, starter templates, validators, and `mcp_server.py` |
| [F-005](findings/F-005.md) | alignment | P0 | high | confirmed | accepted | done | F-002 | Polyglot, OS-path, host-agnostic, and 10 trading-vocabulary leaks in `init_loop.py`, `tools/`, `skills/loop/`, and `docs/` |
| [F-008](findings/F-008.md) | alignment | P0 | high | confirmed | accepted | done | F-001, F-005 | Restore Skill-First, Host-Native Agent & Subagent Orchestration Identity Across Entrypoints, Installers, and Skill References |
| [F-009](findings/F-009.md) | alignment | P0 | high | confirmed | accepted | done | F-002, F-005, F-008 | Target-Oriented Multi-Model Subagent Architecture, `researcher` Persona, and Deterministic Model Tier Routing |
| [F-010](findings/F-010.md) | alignment | P0 | high | confirmed | accepted | done | F-008, F-009 | Target-Oriented Cross-Skill Orchestration, Dynamic Skill Discovery, and Strict Separation of Concerns Across All 5 Core Skills |
| [F-012](findings/F-012.md) | alignment | P0 | high | confirmed | accepted | done | F-009..F-011 | Zero-Manual-Switch Planner-Executor Split, `implementer` (`flash`) Subagent, and Single-Writer Lease Protocol |
| [F-013](findings/F-013.md) | alignment | P0 | high | confirmed | accepted | done | F-010, F-012 | Autonomous 5-Phase Multi-Skill Lifecycle Router & Comprehensive `/goal`-Superior Execution Engine |
| [F-015](findings/F-015.md) | defect | P0 | high | confirmed | accepted | done | F-014 | Complete Target Workspace Tool Provisioning (`ast_slice.py`, `promote_tool.py`), Polyglot/Method AST Slicing with 2,500-Byte Projection Cap, and Single-Source Subagent Rendering |
| [F-016](findings/F-016.md) | opportunity | P0 | high | confirmed | accepted | done | F-014, F-015 | Deterministic Execution Packet Engine (`apply_packet.py`) — Single-Call RFC-0018 Anchor Verification, Atomic Multi-File Mutation, Narrow Verification, and Automatic Rollback |
| [F-003](findings/F-003.md) | defect | P1 | high | confirmed | accepted | done | F-002 | `init_loop.py` knowledge bootstrap fails `validate_knowledge.py` with dead links, and `skills/knowledge/assets/templates/` referenced by 4 skills is missing |
| [F-004](findings/F-004.md) | defect | P1 | medium | confirmed | accepted | done | — | `openharness report` ignores `--policy` when computing lockfile drift (`build_lock` overrides), causing false drift on custom policy paths |
| [F-011](findings/F-011.md) | alignment | P1 | medium | confirmed | accepted | done | F-005, F-008..F-010 | Complete Elimination of Residual `.loop/` Path Drift, Remaining Domain Jargon, and Host Guide Inconsistencies |
| [F-014](findings/F-014.md) | alignment | P1 | high | confirmed | accepted | done | F-012, F-013 | Deterministic Execution Packet Contract (`loop.packet.v1`), `init_loop.py` / `validate_loop.py` Wiring, and Full Conformance & Lock Certification |
| [F-017](findings/F-017.md) | alignment | P1 | medium | confirmed | accepted | done | F-015, F-016 | Full `harness.json` Lock Coverage of Template Assets, MCP Server 2,500-Byte Projection Enforcement & `loop_packet` Tool, and Token Budget Optimization |
| [F-006](findings/F-006.md) | defect | P2 | medium | confirmed | accepted | done | — | `tools/e2e_check.py` creates an uncleaned temporary directory at module import time |
| [F-007](findings/F-007.md) | defect | P2 | medium | confirmed | accepted | done | F-001..F-006, F-008 | `drift.py` subdirectory `root` resolution, RFC-0018/CLI contract test completeness, and final `harness.lock` certification |

## Topological execution outcome (All 17 findings complete)

- **Completed (`done`)**: `F-001` -> `F-002` -> `F-003` -> `F-004` -> `F-005` -> `F-006` -> `F-008` -> `F-007` -> `F-009` -> `F-010` -> `F-011` -> `F-012` -> `F-013` -> `F-014` -> `F-015` -> `F-016` -> `F-017`. All 17 packets fully implemented, verified, certified, and sealed under `harness.lock`.

## Next decision

- None — all 17 findings (`F-001` through `F-017`) are `accepted` and `done`.

## Local-agent execution contract

1. Read `audit.json`, `CONTEXT.md`, and the chosen accepted/ready packet plus direct prerequisites. Confirm current implementation authorization before mutating product files.
2. Inspect current files/contracts and compare them with the frozen baseline (`0b48abe320d05a7e77483456913fe0f5462e246c`) and relevant evidence, including callers/tests/configuration and prerequisite completion records. Audit-only changes do not invalidate source. If expected prerequisite changes touch a shared file (such as `init_loop.py`, `mcp_server.py`, `install_harness.py`, or `test_ohp_conformance.py`), record `revalidation` with the checked commit and evidence, then continue within existing authority. Block only on an unresolved contradiction, assumption, or material choice; record `block_reason` and `next_action`.
3. Work in dependency order (`F-001` -> `F-002` -> `F-003` -> `F-004` -> `F-005` -> `F-006` -> `F-008` -> `F-007`). A dependent task starts only after prerequisite implementation and checks actually complete. `ready` is not equivalent to `done`.
4. Implement the specified behavior and necessary in-scope repairs, following native project conventions (including RFC-0018 mutation exactness: always read exact line ranges before editing).
5. Run the specified checks and all project gates (`python -B tools/check_release.py`, `python -B tools/check_version.py`, `python -B tools/check_mutation_policy.py`, `python -B -m unittest discover -s tests -p "test_*.py" -q`, all 4 skill test lanes, `openharness audit --manifest harness.json`, `openharness lock --check`, `openharness plan --check`, and `openharness report --manifest harness.json --policy policy.json --cases cases.json --requirements requirements.json`).
6. Record task completion, touched files, implementation commit(s), and actual check outcomes in each packet; mark `"plan_status": "done"` in `audit.json` with a populated `completion` object (`reference`, `summary`, `checks`) and re-run `python -B skills/audit/scripts/validate_audit.py docs/audit`.
