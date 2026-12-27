# RFC-0004: Streaming Output Projection & Radical Token Economics

- **RFC Number:** 0004
- **Title:** Streaming Output Projection & Radical Token Economics
- **Status:** Proposed Standard
- **Category:** Standards Track
- **Version:** 1.0.0-draft
- **Date:** October 2026
- **Authors:** Seismael & Antigravity Advanced Agentic Engineering Team

---

## Abstract

This document defines the normative requirements for **Streaming Output Projection** and **Radical Token Economics** in the Open Harness Protocol (OHP). Unconstrained AI coding agents rapidly deplete LLM context windows by streaming raw compilation, test runner, and benchmark outputs directly into conversational history. This specification mandates process-level stdout suppression, single-line scalar JSON projection wrapping, context prefix invariance, and prompt cache alignment, enabling multi-hour, multi-day autonomous research sessions at substantially lower operating expense than unprojected streaming.

---

## 1. Terminology & Conformance

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in BCP 14 [RFC 2119].

**Output Projection:** The process of capturing a command's raw multi-megabyte terminal output, redirecting it to disk or `/dev/null`, and extracting only the minimal scalar metrics required by the cognitive engine.

---

## 2. Motivation: The Token Burn Catastrophe

In standard agentic frameworks, executing a test suite or benchmark results in thousands of lines of terminal output being echoed directly into the agent's context window.

```
Standard Agent:
LLM -> runs pytest -> 25,000 tokens of raw stdout streamed into context
Result: Context window saturates in 15 turns; costs $15–$50/hour; triggers lossy compaction.

OHP Engine:
LLM -> runs pytest | Out-Null -> reads single-line scalar JSON receipt (150 tokens)
Result (illustrative, not a measured benchmark): bounded per-turn context; cost and
cache behaviour depend on the host and model provider.
```

OHP eliminates token waste through two core mechanisms: **Projection Filtering** and **Prefix Invariance**.

---

## 3. Output Projection Filtering Contract

An OHP engine MUST NOT stream raw stdout or stderr of evaluation pipelines into the LLM context.

### 3.1 Process-Level Suppression
All commands executed as part of the pipeline defined in `profile.yaml` SHALL suppress stdout at the operating system process boundary:
- **Windows PowerShell:** `command | Out-Null` or `command > $null 2>&1`
- **POSIX Shells:** `command > /dev/null 2>&1`

### 3.2 Scalar JSON Receipts
Evaluation results MUST be written to an artifact file (e.g., `target/results.json`, `build/receipt.json`).
- The engine SHALL extract only the specific scalar keys declared in `profile.yaml`:
  Example: `{"throughput_rps": 1042.50, "p99_latency_ms": 8.42, "tests_passed": 1280}`
- The projected receipt returned to the model context MUST NOT exceed **2,500 bytes** (~500 tokens), targeting a nominal budget of **150–250 tokens per turn**.

---

## 4. Context Prefix Invariance & Prompt Caching

Modern LLM inference providers (Anthropic, DeepSeek, Google, OpenAI) implement KV-cache prompt caching: static prompt prefixes that remain byte-identical across requests are served from GPU memory at an 80%–90% price discount and near-zero latency.

### 4.1 Byte-Static Prefix Rule
To maximize prompt cache hit rates, an OHP engine MUST maintain static prefix ordering:
1. **Head (Static):** System prompt, protocol rules, tool definitions, declarative seam (`profile.yaml`), system invariants (`invariants.md`), toolchain manifest (`env.json`).
2. **Middle (Infrequent):** Architectural wiki summary (`knowledge/index.md`).
3. **Tail (Dynamic):** Active turn receipts, current iteration candidate diff, latest scalar outcome.

An engine MUST NOT insert dynamic timestamps, random IDs, or changing counters into the static prefix head.

### 4.2 Cache Alignment
Conformance is the byte-static prefix, not a measured hit rate. An OHP-compliant engine MUST keep the prefix described in 4.1 byte-identical across iterations so a host that implements prompt caching can reuse it. Any cache-hit or discount figure is host-reported and MUST NOT be presented as a protocol measurement.

---

## 5. Automated Context Compaction Invariance

When long-running agent sessions reach maximum context capacity:
1. The host runtime's automated summarization or compaction algorithm MAY truncate conversation history.
2. Because all OHP state is durably persisted on disk (`loop.json`, `journal.jsonl`, `decisions/`, `coverage.json`), the engine **survives context compaction with zero cognitive drift**.
3. Upon compaction, the engine resumes seamlessly by re-reading `loop.json` and continuing the dispatch cycle.

---

## 6. Non-Normative Illustration

> [!NOTE]
> Projection wrapping bounds what a turn returns to the model; the resulting cost and cache behaviour depend on the host, model provider, and workload. No cost or cache figure is a conformance claim.

A host that suppresses raw output and reads a scalar receipt returns a bounded observation per turn. Whether that is cheaper than streaming depends on the provider's token accounting and cache policy, which this protocol does not measure. Deterministic conformance is limited to the observable contract: raw output is not streamed, the receipt is bounded, and the static prefix is byte-identical.
