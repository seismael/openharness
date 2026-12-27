// Unit tests for the pure anchor resolver. Run with: node --test <this file>

import assert from "node:assert/strict"
import test from "node:test"

import { checkShellCommand, nearestHunk, resolveAnchor, tokenize } from "./mutation-guard-core.mjs"

test("tokenize keeps original ranges", () => {
  const { tokens, ranges } = tokenize("a  b\nc")
  assert.deepEqual(tokens, ["a", "b", "c"])
  assert.deepEqual(ranges, [
    [0, 1],
    [3, 4],
    [5, 6],
  ])
})

test("exact anchor is allowed unchanged", () => {
  const verdict = resolveAnchor("alpha\nbeta\n", "alpha\nbeta\n", "gamma\n")
  assert.equal(verdict.action, "ok")
})

test("formatter-reflowed anchor is healed to the current bytes", () => {
  const fileText = "x = 1\nstrict = [row for row in rows if row]\ny = 2\n"
  const stale = "strict = [\n    row\n    for row in rows\n    if row\n]\n"
  const verdict = resolveAnchor(fileText, stale, "strict = []\n")
  assert.equal(verdict.action, "heal")
  assert.equal(verdict.anchor, "strict = [row for row in rows if row]")
})

test("healed anchor preserves CRLF and indentation", () => {
  const fileText = "def f():\r\n    value = 1\r\n    return value\r\n"
  const stale = "def f():\n    value = 1\n    return value\n"
  const verdict = resolveAnchor(fileText, stale, "def f():\n    return 2\n")
  assert.equal(verdict.action, "heal")
  assert.equal(verdict.anchor, "def f():\r\n    value = 1\r\n    return value")
})

test("already applied is detected for a distinctive multi-line replacement", () => {
  const verdict = resolveAnchor(
    "keep\nfirst_new\nsecond_new\n",
    "old_one\nold_two\n",
    "first_new\nsecond_new\n",
  )
  assert.equal(verdict.action, "applied")
})

test("healed anchor keeps the line indentation the agent must match", () => {
  const fileText = "def f():\n    value = 1\n    return value\n"
  const stale = "  value = 1\n  return value\n"
  const verdict = resolveAnchor(fileText, stale, "    value = 2\n    return value\n")
  assert.equal(verdict.action, "heal")
  assert.equal(verdict.anchor, "    value = 1\n    return value")
})

test("short replacement is never treated as already applied", () => {
  const verdict = resolveAnchor("keep\npass\n", "old_line\n", "pass")
  assert.equal(verdict.action, "fail")
})

test("ambiguous normalised match is refused, never healed", () => {
  const fileText = "value  =  1\nvalue = 1\n"
  const verdict = resolveAnchor(fileText, "value =  1", "value = 2")
  assert.equal(verdict.action, "fail")
  assert.match(verdict.message, /more than one region/)
})

test("absent anchor is refused with a bounded, line-numbered hunk", () => {
  const fileText = Array.from({ length: 40 }, (_, i) => `line ${i + 1}`).join("\n")
  const verdict = resolveAnchor(fileText, "def missing_symbol():\n    pass\n", "x = 1")
  assert.equal(verdict.action, "fail")
  assert.match(verdict.message, /absent/)
  assert.match(verdict.hunk, /\s+1 \| line 1/)
  assert.ok(verdict.hunk.length <= 2100)
})

test("nearest hunk centres on the anchor's first line", () => {
  const fileText = Array.from({ length: 40 }, (_, i) => `line ${i + 1}`).join("\n")
  const hunk = nearestHunk(fileText, "line 20\nnext")
  assert.match(hunk, /20 \| line 20/)
  assert.match(hunk, /12 \| line 12/)
  assert.match(hunk, /28 \| line 28/)
})

test("empty anchor is a no-op", () => {
  assert.equal(resolveAnchor("anything", "", "x").action, "ok")
})

test("an identifier substring is never healed", () => {
  const verdict = resolveAnchor("const max = 1\n", "ax =1", "const max = 2\n")
  assert.equal(verdict.action, "fail")
})

test("checkShellCommand blocks synchronous sleeps >= 60s and allows short waits", () => {
  assert.equal(checkShellCommand("Start-Sleep -Seconds 900; echo hi").action, "block")
  assert.equal(checkShellCommand("sleep 120 && ls").action, "block")
  assert.equal(checkShellCommand("sleep 2m").action, "block")
  assert.equal(checkShellCommand("Start-Sleep -Seconds 5; curl localhost").action, "ok")
  assert.equal(checkShellCommand("sleep 10").action, "ok")
  assert.equal(checkShellCommand("pytest -q").action, "ok")
})
