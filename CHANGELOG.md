# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `openharness context`: a deterministic context budget (RFC-0017) that splits
  enabled tokens into `resident`, `loadable`, and `executable` layers, reports
  per-kind totals, the largest components, one named lever per component, and
  headroom against every declared budget. `--check` gates on an exceeded budget
  and `--format text` prints a human projection.
- `context.schema.json`: the normative context-budget receipt contract.
- `py.typed`: the package now ships inline type information.
- `tools/e2e_check.py`: end-to-end validation outside the source tree. It builds
  the wheel and sdist, installs each in a clean environment, exercises every
  command, exit code, format, and workflow, emulates the composite action and
  skill bundle, and proves committed bytes on a clean clone. `--quick` keeps the
  fast legs, and CI runs it on every push and pull request.
- RFC-0018 mutation exactness, its OpenCode runtime guard, the managed policy
  installer, and the policy conformance checker.
- `tools/check_version.py` and `requirements-dev.txt`: one declared version
  across every metadata surface, and a pinned, reproducible development
  toolchain.
- `requirements.schema.json`: the normative contract for declared capability
  requirements, indexed beside the other OHP schemas.
- An OpenCode `/loop` command and `openai.yaml`/icon metadata for the `loop` and
  `knowledge` skills, so both are discoverable without a host-specific shim.
- A shared knowledge layout: `.agents/knowledge/` is canonical and
  `.agents/loop/knowledge/`, `.loop/knowledge/`, and `docs/knowledge/` are read
  as ordered legacy fallbacks. `init_loop.py` migrates an existing
  `.agents/loop/knowledge/` directory and records `knowledge_dir` in `env.json`.

### Changed

- Audit, lock, plan, and report share one measurement pass. Each declared file
  is read once as exact bytes; the fingerprint is computed from those same
  hashes instead of re-reading the tree.
- `report --execute` accepts `--workdir` and hashes the same declarations it
  evaluates.
- Drift now detects a changed budget, manifest, or component `enabled`/`always_on`
  flag, while a generator version change stays non-drift as RFC-0016 requires.
- JUnit output reports only error findings as failures; warnings and info are
  skipped, so a healthy audit no longer fails a CI reporter.

### Fixed

- `cases --only` now filters in dry-run mode and rejects unknown ids instead of
  silently ignoring the selection.
- `report --execute` validates the working directory instead of failing deep in
  the runner.
- Declaration paths outside the manifest directory stay relative in the lock
  (RFC-0016 §5).
- `select` writes `selection.json` and `mapping.json` atomically.
- Every bounded receipt is now hard-capped at 2500 bytes: a hostile payload can
  no longer exceed the limit through an unshrunk projection.
- Platform-dependent tests no longer skip. Symlink, hardlink, and POSIX-mode
  preconditions are simulated deterministically, so the whole suite runs on
  every OS.
- Generated-directory ignore rules are anchored to the repository root, so
  fixture skill directories named `build` are committed rather than silently
  ignored. A repository-state test fails when a fixture file is untracked.
- The release scan ignores generated caches and package metadata instead of
  treating a checkout as broken after a test run. Private state directories are
  still refused, and a regression test covers both sides.
- The composite action loads on GitHub: a step `env` mapping that the runner
  rejected was replaced by an evaluated input, so the report comment can read
  the configured path.
- The hardlink guard is simulated with a proxy that preserves platform stat
  attributes, so the Windows test no longer fails on `st_file_attributes`.
- Audit receipts report the declared relative `root`, and case receipts no
  longer carry wall-clock milliseconds, so identical inputs stay byte-identical.
- Absolute, drive-qualified, and `..` manifest paths are rejected with exit `2`;
  markdown links that escape the manifest root are reported instead of probed.
- `select` requires a probe receipt only for the chosen candidate, lock loading
  validates field types, policy path globs are case-sensitive on every host, and
  `verify` rejects string case lists and boolean metrics.
- Release publishing now depends on the full validation workflow and on the tag
  matching the declared version; every action is pinned by commit SHA.
- The Claude plugin metadata declares the shipped version and no longer
  advertises command files that do not exist.
- Non-finite numbers are rejected on read and write, `verify`/`telemetry` reject
  a non-finite tolerance, and every error receipt is hard-capped.
- An empty case selection or a declared-but-empty requirements set no longer
  certifies success. `cases`/`report --execute` can require a policy `allow`
  verdict for every executed command.
- The MCP server rejects invalid params, suppresses notification responses,
  bounds journal limits, and returns a JSON-RPC error instead of crashing.

## [0.2.0] - 2026-10-24

### Added

- A single `openharness` command with thirteen subcommands: `init`, `lock`,
  `plan`, `audit`, `context`, `verify`, `select`, `cases`, `telemetry`,
  `inventory`, `failures`, `policy`, and `report`.
- `harness.lock`: a content-addressed lockfile covering the harness
  fingerprint, per-component file hashes and token estimates, budget, and the
  hashes of the policy, cases, and requirements declarations (RFC-0016).
- `openharness plan`: file-level drift attribution (`~` modified, `+` added,
  `-` removed, declaration changes) with `--check` for CI.
- `openharness init`: zero-config discovery of `AGENTS.md`, `CLAUDE.md`,
  host instruction files, skills, commands, subagents, scripts, MCP surfaces,
  policy, and memory. It never overwrites an existing manifest.
- `openharness report`: one composed document in JSON, Markdown, SARIF 2.1.0,
  or JUnit XML, with an optional `--execute` for declared cases.
- A composite GitHub Action and a PyPI release workflow with OIDC trusted
  publishing and build provenance.
- Golden command snapshots (`tests/golden`) that freeze the byte-level output
  of every command before and after the package refactor.
- A 64-character harness fingerprint remains the join key across audit,
  inventory, cases, journal verification, lock, and report.

### Changed

- The eight protocol commands are now thin compatibility shims over the
  `openharness` package. All existing script paths keep working; the shims will
  be removed at 2.0.
- The unified CLI uses one exit-code contract: `0` clean, `1` findings or
  drift, `2` usage or invalid input, `3` ask.
- The repository is linted with Ruff, type-checked with mypy, tested with
  pytest, and measured for coverage.
- Documentation is reorganised around install, concepts, commands, exit codes,
  schemas, compatibility, security, and governance.

### Fixed

- Repeated `bounded`, `load_entries`, and numeric-coercion helpers were
  consolidated, so a limit change cannot apply to one command and not another.
- `--command` on the policy command no longer collides with the subcommand
  destination.

## [0.1.0] - 2026-10-24

### Added

- RFC-0009 through RFC-0015: harness audit, contrastive iteration, telemetry,
  declared cases, capability inventory, failure taxonomy, and portable policy.
- Deterministic, model-free helpers for every declared mechanism, each bounded
  at 2500 bytes and byte-identical for identical input.
- The OpenCode adapter, the self-declared harness in this repository, and
  end-to-end composition tests.

[Unreleased]: https://github.com/seismael/openharness/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/seismael/openharness/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/seismael/openharness/releases/tag/v0.1.0
