---
updated_at: "2026-10-14T00:00:00Z"
commit_sha: "0000000"
---
# System Invariants & Non-Negotiable Rules

[[index|← Back to MOC]]

## 1. Architectural Axioms
- **Determinism**: Workflows must produce identical state transitions given identical inputs.
- **Single-Writer Mutability**: State modification is strictly isolated to designated execution sequencers.
- **Bounded Receipts**: Outputs and telemetry must obey defined byte and token ceilings.

## 2. Safety & Verification Boundaries
- **Dual-Gate Verification**: Every change must pass both local invariants and evaluation gates.
- **Zero Drift**: Manifests, schemas, and runtime locks must stay strictly synchronized.
