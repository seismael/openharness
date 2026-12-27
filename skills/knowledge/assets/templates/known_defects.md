---
updated_at: "2026-10-14T00:00:00Z"
commit_sha: "0000000"
---
# Known Defects & Architectural Anti-Patterns

[[index|← Back to MOC]]

Confirmed system failure modes, algorithmic traps, and anti-patterns identified in previous audits.

---

### [DEF-001] Baseline Verification Gap
- **Subsystem**: `verification`
- **Root Cause**: Verification commands executed without fixed seeds.
- **Symptom**: Intermittent failures in nondeterministic environments.
- **Mandated Prevention**: Always pin execution seeds and environment parameters.
