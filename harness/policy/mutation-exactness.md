# Mutation Exactness Policy

A file mutation is correct only when the text it replaces is the text that is
currently on disk.

## Normative rules

1. An anchor (`oldString`) MUST be derived from the target file's current bytes.
2. The exact target range MUST be read after the most recent `write`, formatter
   run, or external change. This read is mandatory and is **exempt** from every
   token-economy, projection, or no-re-read rule.
3. New and scratch files MUST be written once with `write`. A write-then-edit
   chain on a file the agent just created is forbidden.
4. If an anchor cannot be found, the agent MUST read the target range and retry
   exactly once with the verbatim text. It MUST NOT guess a second anchor.
5. A formatter or hook that rewrites a file invalidates every anchor captured
   before it ran. The on-disk bytes, not the tool input, are authoritative.
6. Exploration MAY use projected views, AST slices, or partial reads. Mutation
   may not: the replaced span is always read verbatim.

## Host configuration

An editor or host that formats on write is an invalidation event. It MUST be
disabled when the agent cannot observe the formatted bytes before its next
edit. Formatting belongs to the verification step, where the agent runs the
project's own formatter and then reads the exact bytes it will mutate next.

## Enforcement

- Standard: `docs/standards/rfc-0018-mutation-exactness.md`.
- Runtime: `adapters/opencode/plugins/mutation-guard.ts` validates every edit
  anchor and repairs whitespace-only drift before the tool runs.
- Deployment: `tools/install_harness.py` installs this policy as a managed
  block and copies the guard, with `--check` drift detection.
- Conformance: `tools/check_mutation_policy.py` and
  `tests/test_mutation_guard.py`.
