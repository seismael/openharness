// OpenCode V2 runtime guard for RFC-0018 mutation exactness.
//
// Before an `edit` executes, verify that `oldString` exists in the target's
// current bytes. Whitespace-only drift (the common result of a formatter run
// between a write and an edit) is repaired in place; a genuinely stale anchor
// is refused with the nearest verbatim hunk so the next attempt cannot guess.
//
// The guard never writes a file and fails open when the target cannot be read.

import { readFileSync, statSync } from "node:fs"
import { isAbsolute, resolve } from "node:path"

import { checkShellCommand, resolveAnchor } from "./mutation-guard-core.mjs"

const MAX_BYTES = 2_000_000

function targetPath(input: any, event: any, ctx: any): string | undefined {
  const raw = input?.path ?? input?.filePath ?? input?.file
  if (typeof raw !== "string" || raw.length === 0) return undefined
  if (isAbsolute(raw)) return raw
  const base =
    event?.directory ?? event?.cwd ?? ctx?.location?.directory ?? process.cwd()
  return resolve(base, raw)
}

export default {
  id: "mutation-guard",
  async setup(ctx: any) {
    const api = ctx?.tool ?? ctx?.session
    if (!api || typeof api.hook !== "function") return
    await api.hook("execute.before", (event: any) => {
      if (!event) return
      if (event.tool === "shell" || event.tool === "bash") {
        const cmd = event.input?.command
        const shellVerdict = checkShellCommand(cmd)
        if (shellVerdict.action === "block") {
          throw new Error(`[mutation-guard] ${shellVerdict.message}.`)
        }
        return
      }
      if (event.tool !== "edit") return
      const input = event.input
      if (!input || typeof input.oldString !== "string") return
      const path = targetPath(input, event, ctx)
      if (!path) return
      let text: string
      try {
        if (statSync(path).size > MAX_BYTES) return
        text = readFileSync(path, "utf8")
      } catch {
        return
      }
      if (text.length > MAX_BYTES) return
      const verdict = resolveAnchor(text, input.oldString, input.newString ?? "")
      if (verdict.action === "heal") {
        input.oldString = verdict.anchor
        return
      }
      if (verdict.action === "applied") {
        throw new Error(
          `[mutation-guard] ${path}: the replacement text is already on disk. ` +
            "The edit is already applied; do not retry it. Re-read the target only if a different change is needed.",
        )
      }
      if (verdict.action === "fail") {
        throw new Error(
          `[mutation-guard] ${path}: ${verdict.message}. ` +
            "The anchor must be copied verbatim from the target. Current bytes near the intended change:\n" +
            `${verdict.hunk}\n` +
            "Re-issue the edit with an anchor taken from this text.",
        )
      }
    })
  },
}
