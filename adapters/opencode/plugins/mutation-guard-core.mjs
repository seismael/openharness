// Pure anchor resolution for the mutation guard.
//
// The edit contract requires byte-exact text. A formatter or hook can rewrite a
// file between the write and the edit, leaving the anchor stale. These helpers
// decide what to do without touching the filesystem, so they are testable on
// their own (see mutation-guard.test.mjs).

const MAX_HUNK_LINES = 40;
const MAX_HUNK_CHARS = 2000;
const HUNK_RADIUS = 8;

/**
 * Split text into whitespace-delimited tokens with their original ranges while
 * preserving the original separators.
 *
 * @param {string} text
 * @returns {{tokens: string[], ranges: Array<[number, number]>}}
 */
export function tokenize(text) {
  const tokens = [];
  const ranges = [];
  for (const match of text.matchAll(/\S+/g)) {
    tokens.push(match[0]);
    ranges.push([match.index, match.index + match[0].length]);
  }
  return { tokens, ranges };
}

/**
 * Remove whitespace while remembering where each surviving character came from.
 * Whitespace-only drift (reflow, indentation, line endings) therefore compares
 * equal, and a match maps back to the true bytes.
 *
 * @param {string} text
 * @returns {{text: string, map: number[]}}
 */
export function compact(text) {
  let out = "";
  const map = [];
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (!/\s/.test(character)) {
      out += character;
      map.push(index);
    }
  }
  return { text: out, map };
}

/**
 * Count non-overlapping occurrences of a needle in a haystack.
 *
 * @param {string} haystack
 * @param {string} needle
 * @returns {number}
 */
export function countOccurrences(haystack, needle) {
  let count = 0;
  let position = haystack.indexOf(needle);
  while (position !== -1) {
    count += 1;
    position = haystack.indexOf(needle, position + 1);
  }
  return count;
}

/**
 * Build a bounded, line-numbered view of the region nearest to the anchor so a
 * refusal can be acted on without another blind guess.
 *
 * @param {string} fileText
 * @param {string} oldString
 * @returns {string}
 */
export function nearestHunk(fileText, oldString) {
  const lines = fileText.split(/\r\n|\n|\r/);
  const anchorLines = oldString
    .split(/\r\n|\n|\r/)
    .map((line) => line.trim())
    .filter((line) => line.length > 0);
  let centre = -1;
  if (anchorLines.length > 0) {
    const first = anchorLines[0];
    centre = lines.findIndex((line) => line.trim() === first || line.includes(first));
    if (centre < 0 && anchorLines.length > 1) {
      const second = anchorLines[1];
      centre = lines.findIndex((line) => line.trim() === second || line.includes(second));
    }
  }
  if (centre < 0) centre = 0;
  const start = Math.max(0, centre - HUNK_RADIUS);
  const stop = Math.min(lines.length, centre + HUNK_RADIUS + 1);
  const body = [];
  for (let index = start; index < stop; index += 1) {
    body.push(`${String(index + 1).padStart(5, " ")} | ${lines[index]}`);
  }
  let hunk = body.join("\n");
  if (hunk.length > MAX_HUNK_CHARS) hunk = `${hunk.slice(0, MAX_HUNK_CHARS)}\n...`;
  return hunk;
}

/**
 * Decide how an edit anchor relates to the current file text.
 *
 * @param {string} fileText current bytes of the target
 * @param {string} oldString declared anchor
 * @param {string} newString declared replacement
 * @returns {{action: "ok"|"heal"|"applied"|"fail", anchor?: string, hunk?: string, message?: string}}
 */
export function resolveAnchor(fileText, oldString, newString) {
  if (typeof oldString !== "string" || oldString.length === 0) {
    return { action: "ok" };
  }
  if (fileText.includes(oldString)) {
    return { action: "ok" };
  }
  // "Already applied" is only safe for a distinctive replacement: a short
  // string can occur for unrelated reasons and refusing the edit would block
  // legitimate work. Require a multi-line or long replacement that is unique.
  if (
    typeof newString === "string" &&
    newString !== oldString &&
    (newString.includes("\n") || newString.length >= 80) &&
    countOccurrences(fileText, newString) === 1
  ) {
    return {
      action: "applied",
      message: "the replacement text is already present in the target",
    };
  }
  const source = compact(fileText);
  const needle = compact(oldString).text;
  if (needle.length > 0 && countOccurrences(source.text, needle) === 1) {
    const position = source.text.indexOf(needle);
    const end = position + needle.length - 1;
    const startIndex = source.map[position];
    const endIndex = source.map[end];
    const before = startIndex > 0 ? fileText[startIndex - 1] : "";
    const after = endIndex + 1 < fileText.length ? fileText[endIndex + 1] : "";
    const word = /[A-Za-z0-9_$]/;
    const boundarySafe =
      !(word.test(needle[0]) && word.test(before)) &&
      !(word.test(needle[needle.length - 1]) && word.test(after));
    if (boundarySafe) {
      let begin = startIndex;
      const lineStart = fileText.lastIndexOf("\n", startIndex - 1) + 1;
      if (/^[ \t]*$/.test(fileText.slice(lineStart, startIndex))) begin = lineStart;
      return { action: "heal", anchor: fileText.slice(begin, endIndex + 1) };
    }
  }
  const occurrences = needle.length > 0 ? countOccurrences(source.text, needle) : 0;
  return {
    action: "fail",
    hunk: nearestHunk(fileText, oldString),
    message:
      occurrences > 1
        ? "the anchor matches more than one region after normalisation; make it unique"
        : "the anchor is absent from the current bytes",
  };
}

const LONG_SLEEP_RE =
  /(?:^|[;&|\n])\s*(?:Start-Sleep(?:\s+-s(?:econds)?)?\s+(\d+)|sleep\s+(\d+(?:\.\d+)?)([smh]?))(?:\s|$|[;&|\n])/gi;

/**
 * Block long synchronous sleeps (>= 60s) that stall autonomous sessions.
 * Short waits (< 60s) are permitted.
 */
export function checkShellCommand(command) {
  if (typeof command !== "string" || !command) return { action: "ok" };
  LONG_SLEEP_RE.lastIndex = 0;
  let match;
  while ((match = LONG_SLEEP_RE.exec(command)) !== null) {
    let seconds = 0;
    if (match[1]) {
      seconds = Number(match[1]);
    } else if (match[2]) {
      const val = Number(match[2]);
      const unit = (match[3] || "s").toLowerCase();
      seconds = unit === "h" ? val * 3600 : unit === "m" ? val * 60 : val;
    }
    if (seconds >= 60) {
      return {
        action: "block",
        seconds,
        message:
          `blocking synchronous sleep (${seconds}s >= 60s) stalls the session; ` +
          "launch long jobs detached with a timeout/log file and work on an independent front or subagent instead",
      };
    }
  }
  return { action: "ok" };
}
