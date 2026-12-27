---
updated_at: "2026-10-14T00:00:00Z"
commit_sha: "0000000"
---
# Project Capabilities & Tooling Registry

[[index|← Back to MOC]]

## Command-Line Surfaces
| Capability | Invoke | Purpose |
| :--- | :--- | :--- |
| `primary-cli` | `run-tool --help` | Primary execution surface |

## Engines, Libraries & Subsystems
| Component | Path | Public Entry | Purpose |
| :--- | :--- | :--- | :--- |
| `core-engine` | `src/engine` | `engine.run()` | Core execution routines |

## Verification Lanes
| Lane | Command | Scope |
| :--- | :--- | :--- |
| `unit-tests` | `pytest` | Unit test validation |
