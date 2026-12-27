---
updated_at: "2026-10-14T00:00:00Z"
commit_sha: "0000000"
---
# Data Topology & File Locations

[[index|← Back to MOC]]

## Verified Repository & Runtime Paths

| Category | Path | Lifecycle / Mutability | Notes |
| :--- | :--- | :--- | :--- |
| **Active Config** | `config/` | Immutable at runtime | Primary parameters |
| **Execution Runs** | `runs/` | Mutable runtime outputs | Execution journals |
| **System Logs** | `logs/` | Append-only logs | Diagnostic traces |
| **Telemetry** | `reports/` | Generated post-run | Metric summaries |
| **Fixtures** | `tests/fixtures/` | Read-only input data | Test inputs |
| **Scratch Space** | `tmp/` | Disposable scratch | Working directories |
