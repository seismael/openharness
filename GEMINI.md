# OpenHarness: Gemini & Antigravity Instructions

> Canonical repository instructions are maintained in [AGENTS.md](AGENTS.md).

## Core Mandates
1. **Product Scope**: Every change belongs to one of the five protocol skills (`loop`, `audit`, `characterize`, `enhance`, `knowledge`) or the `openharness` CLI package (`skills/loop/scripts/openharness/`). Load only the single product skill relevant to the task.
2. **Domain-Agnostic Purity**: Normative protocol files, guides, templates, and skills must contain zero instance/domain vocabulary (enforced by `tests/test_generic_purity.py`).
3. **Deterministic & Byte-Bounded CLI**: All `openharness` commands call no model and no network, cap stdout receipts at `<= 2500` bytes, and exit with `0` (clean), `1` (findings/drift), `2` (usage/invalid input), or `3` (ask).
4. **Zero-Chatter & Complete Implementation**: Emit no conversational filler. Implement every requirement, schema update, RFC alignment, and regression test completely.
5. **Mutation Exactness (RFC-0018)**: Read the exact target line range on disk immediately before every `edit` and use its verbatim bytes as the anchor. Write new files once; never write-then-edit.
6. **Verification Gate**: Run `python -B tools/check_release.py`, `pytest -q`, and `python -B skills/loop/scripts/openharness_cli.py lock --check` (or `lock` when intentionally updating the harness surface).
