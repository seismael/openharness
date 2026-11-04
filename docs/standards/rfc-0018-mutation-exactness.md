# RFC-0018: Mutation Exactness

- **RFC Number:** 0018
- **Title:** Mutation Exactness
- **Status:** Proposed Standard (Working Draft)
- **Category:** Standards Track
- **Version:** 1.0.0-draft
- **Date:** November 2026
- **Authors:** Seismael & Antigravity Advanced Agentic Engineering Team

---

## Abstract

This document defines **mutation exactness**: the requirement that a file
mutation replaces text that is present in the target's current bytes. It
separates *exploration* reads, which may be projected or partial, from
*mutation* reads, which must be verbatim. It also defines the invalidation
events that make a captured anchor stale, the runtime guard that validates an
anchor before the tool executes, and the conformance checks that keep the rule
deployed.

---

## 1. Terminology & Conformance

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD",
"SHOULD NOT", "RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be
interpreted as described in BCP 14 [RFC 2119].

- **Anchor:** The text a mutating call declares it will replace.
- **Mutation read:** A read of the exact range an anchor will replace.
- **Invalidation event:** Any write, formatter run, hook, or external change
  that alters the target after an anchor was captured.
- **Stale anchor:** An anchor that is absent from the target's current bytes.
- **Heal:** Replacing a stale anchor with the uniquely matching verbatim text
  from the target, without changing the intended edit.

---

## 2. Motivation

A context policy optimises for tokens: it forbids re-reading a file and prefers
projected views. A mutation tool requires the opposite: it matches the anchor
byte for byte. When an always-on policy states only the first rule, agents
construct anchors from memory or from the text they just submitted, and any
formatter that rewrites the file between the write and the edit guarantees a
stale anchor. The failure is structural: it reproduces on every project that
combines a token-economy prompt with a formatting hook.

Mutation exactness resolves the conflict by scope. Exploration remains frugal.
Mutation is always exact.

---

## 3. The Invariant

1. An anchor MUST be derived from the target's current bytes.
2. The mutation read MUST follow the most recent invalidation event.
3. The mutation read is REQUIRED even when the same file was read earlier in
   the session, and MUST NOT be suppressed by a token-economy rule.
4. A file created in this session MUST be written once with the final content.
   A write-then-edit chain on that file is a policy violation.
5. After a failed match, the agent MUST perform a mutation read and retry
   exactly once. A second guessed anchor is a policy violation.

---

## 4. Invalidation Events

The following events invalidate every anchor captured before them:

- a `write` to the same file;
- a formatter or format-on-save hook;
- a hook or external process that rewrites the file;
- a concurrent writer in the same worktree.

The on-disk bytes are authoritative. Tool input is evidence of intent, not of
content. A formatter is a writer and therefore an invalidation event even when
the change is whitespace-only.

Because the invalidation is invisible to the agent, a host that formats on write
MUST either surface the formatted bytes before the next mutation or disable
format-on-write. Formatting then belongs to the verification step, where the
agent runs the project's own formatter and reads the result.

---

## 5. Runtime Guard

A conforming adapter MAY validate every edit before execution:

1. **Exact** - the anchor is present; allow the call unchanged.
2. **Heal** - the anchor is absent but matches the target's tokens uniquely
   after whitespace normalisation; replace the anchor with the verbatim text.
3. **Applied** - the anchor is absent and the replacement text is already
   present; report the edit as already applied and do not execute it.
4. **Refuse** - no match exists; fail with the nearest verbatim hunk and its
   line range so the next attempt cannot guess.

The guard MUST NOT alter the replacement text, MUST NOT write the file, and
MUST fail open when the target cannot be read.

---

## 6. Failure Classification

Mutation staleness is a **`context-loss`** instance under RFC-0014: the current
bytes were available but not in context when the mutation was formed. It is
recorded with evidence naming the anchor, the invalidation event, and the
recovery. A recurrence of the same class is a harness gap, not an incident.

---

## 7. Conformance

A repository conforms when:

- this RFC is indexed and its policy is present in the installed instructions;
- `adapters/opencode/plugins/mutation-guard.ts` and its core ship together;
- `tools/check_mutation_policy.py` exits `0`;
- `tests/test_mutation_guard.py` passes, including the write-format-edit case;
- `cases.json` declares the `mutation-exactness` case;
- `harness.lock` matches the current surface.

---

## 8. Security & Safety

The guard reads only the declared target, never mutates files, and fails open.
Refusal messages contain a bounded hunk (at most 40 lines, 2000 bytes) and no
secrets beyond the file content already visible to the agent. The guard is an
adapter-level control; it does not replace host permissions or the policy
evaluator of RFC-0015.
