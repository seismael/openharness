# Project Profile: The Agnostic Seam

Everything project-specific lives in one declarative file, `.agents/knowledge/profile.yaml`.
The loop engine and its cognition are identical for every repository; the profile tells
them *what to optimize, what to examine, how to run it, and when to stop*. This is what
makes the loop generically and agnostically reusable without touching engine code.

A ready-to-edit copy is at [profile.template.yaml](../assets/templates/profile.template.yaml).
Shape and semantics:

```yaml
schema: loop.profile.v1
project: <name>
target: "<one-sentence target description the loop is working on / optimizing>"
metric: "<the objective scalar/vector and how to read it>"
predicate: "<the success predicate, if any>"        # optional; enables loop-completion
modes: [eval]                                     # allowed run modes; never a forbidden one
domain:                                           # populated in orient/discover to ground reasoning in domain specifics
  classification: "<domain>"
  aspects: ["<aspect-a>"]
  standards_and_protocols: ["<RFCs, specs, schemas>"]
  canonical_invariants: ["<domain correctness laws>"]
  evaluation_methodology: "<how experts benchmark/falsify in this domain>"
paths:
  loop: .agents/loop                           # runtime state, plans, and scratch
  agents: .agents                              # native skills and on-demand subagent personas
  coverage: .agents/loop/coverage.json
  knowledge: .agents/knowledge                 # durable project wiki
boundaries:                                       # the fixed safety envelope
  - "<invariant the loop must never weaken>"
fronts:                                           # coverage surface (see front-taxonomy)
  debug:
    required: true
    sub_axes: [a, b, ...]
  improve:
    required: true
    sub_axes: [algorithm, caching, concurrency, serialization, ...]
pipeline:                                         # see pipeline-contract
  - {id: evaluate, kind: evaluate, command: "<cli>", artifact: "<path>"}
gates:                                            # see below
  objective: "<how a candidate improves the target>"
  invariants: "<the test/lint commands that must stay green>"
completion:
  rule: "<target criteria met | coverage complete | budget>"
  require_coverage: true
  require_delivery: true                          # clean tree, HEAD == origin
```

## Field semantics

- **`target` / `metric` / `predicate`** — the loop optimizes `metric` toward `target`; if `predicate` is present
  the host may declare `completed` when it is met *and* coverage is complete.
- **`domain`** — optional structured grounding populated during `orient`/`discover` (`classification`, `aspects`,
  `standards_and_protocols`, `canonical_invariants`, `evaluation_methodology`). Keeps the engine generic while
  ensuring every hypothesis respects the project's real protocols, standards, and practitioner rigor.
- **`paths`** — canonical paths for loop operation:
  - `loop`: runtime state under `.agents/loop/` (`loop.json`, plans, scratch, journal).
  - `agents`: standard `.agents` directory holding installed skills and on-demand specialized personas (`subagents/`).
  - `coverage`: breadth guarantee ledger (default `.agents/loop/coverage.json`).
  - `knowledge`: durable indexed project wiki (default `.agents/knowledge`).
  - Legacy `.loop/` state and knowledge under `.agents/loop/knowledge/`, `.loop/knowledge/`, or
    `docs/knowledge/` are read as fallbacks; new writes go to the canonical paths.
- **`modes`** — the allowed run modes. The engine must refuse anything outside them; a
  profile never lists a forbidden mode.
- **`boundaries`** — the fixed envelope (determinism, safety, correctness). The loop may
  explore any direction *inside* it; it never weakens an item here.
- **`fronts`** — the coverage surface. `required: false` bounds a front out of the
  completion gate with a reason. Sub-axis names are the project's own.
- **`pipeline` / `gates`** — how work is executed and verified (see
  [pipeline-contract.md](pipeline-contract.md)).
- **`completion`** — when the loop may stop: target criteria met, coverage complete, or budget.

## Rules

- **One seam.** No project detail belongs in the engine. If the engine needs a new knob,
  add it to the profile schema, not to engine code.
- **Honest.** Every command must be real and runnable; never invent a capability (fall
  back to `discover`).
- **Validated.** The knowledge validator checks the profile's shape and that every front
  sub-axis and pipeline id is non-empty and unique.

---

## Multi-Ecosystem Examples (Domain Agnosticism)

| Ecosystem | Target & Metric | Pipeline (`evaluate` / `diagnose`) | Invariant Gate |
| :--- | :--- | :--- | :--- |
| **Rust (`Cargo.toml`)** | P99 lookup `< 100us` (`cargo bench`) | `cargo bench --bench lookup` / `cargo flamegraph` | `cargo test && cargo clippy -- -D warnings` |
| **Go (`go.mod`)** | Zero dispatch allocs (`allocs/op == 0`) | `go test -bench=BenchmarkDispatch -benchmem` / `-gcflags='-m'` | `go test -race ./... && golangci-lint run` |
