#!/usr/bin/env python3
"""Deterministic fail-closed Completeness & Executable Receipt Gate for `.agents/loop/`.

Verifies all six completion invariants before a loop is permitted to transition
to `DONE` / `COMPLETED` or terminate cleanly:
  1. Structural & schema validity (`validate_loop.py` passes with 0 errors).
  2. Coverage ledger identity & exhaustion (`coverage.json.loop_id == loop.json.loop_id`,
     `complete == true`, and 0 non-terminal fronts or sub-axes).
  3. Issue ledger closure (`0` open actionable issues in `issues.jsonl`).
  4. Pending move closure (`0` unexecuted moves in `plans/next_moves.json` or `sub_targets`).
  5. HEAD-bound executable gate receipts (`.agents/loop/receipts.json` proves every
     executable gate declared in `profile.yaml` exited `0` against the current git tree
     fingerprint when `require_receipts` is enabled).
  6. Zero-leftover / zero-mock / zero-suppression diff hygiene (`baseline_commit..HEAD`
     plus working tree adds zero forbidden markers in non-test production files and leaves
     zero scratch files in the repository root).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from validate_loop import validate_loop  # noqa: E402

from openharness.yaml_strict import YamlSyntaxError  # noqa: E402
from openharness.yaml_strict import loads as load_yaml  # noqa: E402

ACTIVE_STATUSES = frozenset({"ACTIVE", "IN_PROGRESS", "RUNNING"})
COMPLETION_STATUSES = frozenset({"DONE", "COMPLETED"})
INACTIVE_STATUSES = frozenset({"STOPPED", "PAUSED", "BLOCKED", "CANCELLED"})

TERMINAL_COVERAGE_STATUSES = frozenset(
    {
        "VERIFIED_SOUND",
        "COVERED_EXHAUSTED",
        "COVERED_SOUND",
        "COVERED",
        "EXHAUSTED",
        "BLOCKED",
        "NOT_APPLICABLE",
    }
)

FORBIDDEN_DIFF_MARKERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("todo_fixme", re.compile(r"\b(?:TODO|FIXME|TBD|XXX)\b(?:\s*[:(\[])")),
    ("rust_unimplemented", re.compile(r"\b(?:unimplemented|todo)!\s*\(")),
    ("ts_suppression", re.compile(r"@ts-(?:ignore|expect-error)\b")),
    ("eslint_suppression", re.compile(r"\beslint-disable(?:-next-line|-line)?\b")),
    ("rust_allow_suppression", re.compile(r"#\s*!\s*\[\s*allow\s*\(|#\s*\[\s*allow\s*\(")),
    (
        "placeholder_artifact",
        re.compile(
            r"\bReplace placeholder with\b|\"0\"\.repeat\(\s*(?:32|64|128)\s*\)",
            re.IGNORECASE,
        ),
    ),
    (
        "rust_dead_enum_touch",
        re.compile(
            r"^\s*let\s+_\s*=\s*(?:\(\s*)?[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)+\s*[,;]"
        ),
    ),
    (
        "rust_discarded_ctor",
        re.compile(
            r"^\s*let\s+_(?:[A-Za-z0-9_]+)?\s*=\s*[A-Za-z_][A-Za-z0-9_:]*::(?:new|default)\s*\("
        ),
    ),
)

SQL_CREATE_TABLE_RE = re.compile(
    r"^\+\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[A-Za-z_][A-Za-z0-9_]*\.)?([A-Za-z_][A-Za-z0-9_]*)\b",
    re.IGNORECASE,
)
SERVICE_BIN_DIR_RE = re.compile(
    r"(?:^|/)(?:bin|cmd)/([A-Za-z0-9_-]+-(?:daemon|server|relay|sensor|admission|webhook|ingest|gateway|proxy))/",
    re.IGNORECASE,
)
SERVICE_RUNTIME_PRIMITIVES: tuple[str, ...] = (
    "TcpListener",
    "UnixListener",
    "UnixStream",
    "UdpSocket",
    "tokio::net",
    "tokio::main",
    "hyper",
    "axum",
    "tonic",
    "actix",
    "Server::",
    ".bind(",
    ".accept(",
    "listen(",
    "epoll",
    "poll(",
    "seccomp",
    "ioctl",
    "netlink",
    "ListenAndServe",
    "net.Listen",
    "loop {",
)
APP_SOURCE_EXTS = frozenset(
    {".rs", ".ts", ".tsx", ".js", ".mjs", ".py", ".go", ".java", ".kt", ".cs", ".rb", ".php"}
)

TEST_PATH_PATTERN = re.compile(
    r"(?:^|/)(?:tests?|__tests__|specs?|fixtures?|benches)(?:/|$)"
    r"|(?:_test\.py|^test_.*\.py|\.test\.[tj]sx?$|\.spec\.[tj]sx?$|_tests?\.rs$)",
    re.IGNORECASE,
)

NON_EXECUTABLE_GATE_KEYS = frozenset({"objective", "invariants", "guardrails"})
MAX_OUTPUT_PREVIEW_BYTES = 2000


def normalize_coverage_status(raw: Any) -> str:
    return str(raw or "").strip().upper().replace("-", "_")


def find_loop_dir(project_dir: Path) -> Path | None:
    for rel in (".agents/loop", ".loop"):
        cand = project_dir / rel
        if (cand / "loop.json").is_file():
            return cand
    return None


def compute_tree_fingerprint(project_dir: Path) -> dict[str, Any]:
    """Compute a deterministic fingerprint of HEAD + tracked working-tree mutations."""
    head = "NO_GIT"
    tracked_dirty = ""
    try:
        proc_head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc_head.returncode == 0:
            head = proc_head.stdout.strip()
        proc_diff = subprocess.run(
            [
                "git",
                "diff",
                "--no-ext-diff",
                "HEAD",
                "--",
                ".",
                ":(exclude).agents/loop/receipts.json",
                ":(exclude).loop/receipts.json",
            ],
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
        if proc_diff.returncode == 0:
            tracked_dirty = proc_diff.stdout
    except (OSError, subprocess.SubprocessError):
        pass
    digest = hashlib.sha256(f"{head}\n{tracked_dirty}".encode()).hexdigest()
    return {
        "head_commit": head,
        "dirty": bool(tracked_dirty.strip()),
        "tree_sha256": digest,
    }


def load_profile(project_dir: Path, loop_dir: Path) -> tuple[dict[str, Any] | None, str | None]:
    for cand in (
        loop_dir / "knowledge" / "profile.yaml",
        project_dir / "docs" / "knowledge" / "profile.yaml",
    ):
        if cand.is_file():
            try:
                parsed = load_yaml(cand.read_text(encoding="utf-8"))
            except (OSError, YamlSyntaxError) as exc:
                return None, f"{cand}: invalid YAML: {exc}"
            if not isinstance(parsed, dict):
                return None, f"{cand}: profile root must be a mapping"
            return parsed, None
    return None, "missing profile.yaml"


def extract_executable_gates(profile: dict[str, Any]) -> dict[str, str]:
    """Extract executable shell commands from `profile.gates` (when command-mapped)."""
    executable: dict[str, str] = {}
    gates = profile.get("gates")
    if isinstance(gates, dict):
        for key, val in gates.items():
            if key in NON_EXECUTABLE_GATE_KEYS or not isinstance(val, str):
                continue
            cmd = val.strip()
            # Heuristic: descriptive prose rules (e.g. "All unit tests pass") are not commands;
            # profile.yaml command maps contain executable invocations without trailing periods.
            if cmd and not cmd.endswith("."):
                executable[str(key)] = cmd
    return executable


def _build_gate_env(project_dir: Path, loop_dir: Path) -> dict[str, str]:
    env = dict(os.environ)
    extra_bins: list[str] = []
    env_file = loop_dir / "env.json"
    if env_file.is_file():
        try:
            edata = json.loads(env_file.read_text(encoding="utf-8"))
            if isinstance(edata, dict):
                for key, val in edata.items():
                    if key.endswith("_bin") and isinstance(val, str) and "/" in val:
                        parent = str(Path(val).expanduser().parent)
                        if parent not in extra_bins and Path(parent).is_dir():
                            extra_bins.append(parent)
        except (OSError, json.JSONDecodeError):
            pass
    if extra_bins:
        current_path = env.get("PATH", "")
        env["PATH"] = os.pathsep.join([*extra_bins, current_path])
    return env


def run_and_record_gates(
    project_dir: Path,
    only_gate: str | None = None,
    timeout_seconds: int = 600,
) -> tuple[int, dict[str, Any]]:
    """Execute declared executable gates and persist HEAD-bound `.agents/loop/receipts.json`."""
    loop_dir = find_loop_dir(project_dir)
    if loop_dir is None:
        return 2, {"ok": False, "error": "Missing .agents/loop/loop.json"}

    try:
        loop_state = json.loads((loop_dir / "loop.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return 2, {"ok": False, "error": f"Invalid loop.json: {exc}"}

    profile, err = load_profile(project_dir, loop_dir)
    if profile is None:
        return 2, {"ok": False, "error": err or "Unable to load profile.yaml"}

    gates = extract_executable_gates(profile)
    if only_gate is not None:
        if only_gate not in gates:
            return 2, {
                "ok": False,
                "error": f"Unknown gate {only_gate!r}; available: {sorted(gates)}",
            }
        gates = {only_gate: gates[only_gate]}

    receipts_path = loop_dir / "receipts.json"
    existing_gates: dict[str, Any] = {}
    if receipts_path.is_file():
        try:
            prev = json.loads(receipts_path.read_text(encoding="utf-8"))
            if isinstance(prev, dict) and isinstance(prev.get("gates"), dict):
                fp_now = compute_tree_fingerprint(project_dir)
                if prev.get("tree_sha256") == fp_now["tree_sha256"]:
                    existing_gates = dict(prev["gates"])
        except (OSError, json.JSONDecodeError):
            existing_gates = {}

    env = _build_gate_env(project_dir, loop_dir)
    fp_before = compute_tree_fingerprint(project_dir)
    all_ok = True

    for gate_id, cmd in gates.items():
        started = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                shell=True,
                cwd=str(project_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
                check=False,
            )
            rc = proc.returncode
            combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        except subprocess.TimeoutExpired:
            rc = 124
            combined = f"Gate {gate_id!r} timed out after {timeout_seconds}s"
        elapsed_ms = int((time.monotonic() - started) * 1000)
        if len(combined.encode("utf-8")) > MAX_OUTPUT_PREVIEW_BYTES:
            combined = combined[-MAX_OUTPUT_PREVIEW_BYTES:]
        existing_gates[gate_id] = {
            "command": cmd,
            "command_sha256": hashlib.sha256(cmd.encode("utf-8")).hexdigest(),
            "exit_code": rc,
            "duration_ms": elapsed_ms,
            "verified_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "output_tail": combined,
        }
        if rc != 0:
            all_ok = False

    fp_after = compute_tree_fingerprint(project_dir)
    payload: dict[str, Any] = {
        "schema": "loop.receipts.v1",
        "loop_id": loop_state.get("loop_id", "default"),
        "head_commit": fp_after["head_commit"],
        "dirty": fp_after["dirty"],
        "tree_sha256": fp_after["tree_sha256"],
        "tree_mutated_during_gates": fp_before["tree_sha256"] != fp_after["tree_sha256"],
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gates": existing_gates,
        "ok": all_ok and (fp_before["tree_sha256"] == fp_after["tree_sha256"]),
    }
    tmp_path = receipts_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(receipts_path)
    return (0 if payload["ok"] else 1), payload


def _resolve_git_rev_range(project_dir: Path, baseline_commit: str | None) -> list[str]:
    if baseline_commit and re.fullmatch(r"[0-9a-fA-F]{6,40}", baseline_commit):
        chk = subprocess.run(
            ["git", "cat-file", "-e", f"{baseline_commit}^{{commit}}"],
            cwd=str(project_dir),
            capture_output=True,
            timeout=5,
            check=False,
        )
        if chk.returncode == 0:
            return [baseline_commit]
    return ["HEAD"]


def scan_diff_hygiene(
    project_dir: Path,
    baseline_commit: str | None,
    *,
    forbid_markers: bool = True,
    forbid_destructive_shrink: bool = True,
    allow_file_shrink: list[str] | None = None,
) -> list[str]:
    """Scan production diff since baseline_commit for forbidden markers and gutted files."""
    violations: list[str] = []
    if not (project_dir / ".git").exists():
        return violations

    rev_range = _resolve_git_rev_range(project_dir, baseline_commit)

    if forbid_markers:
        try:
            proc = subprocess.run(
                ["git", "diff", "--unified=0", "--no-color", *rev_range],
                cwd=str(project_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            proc = None

        if proc is not None and proc.returncode == 0:
            current_file = ""
            skip_file = False
            for line in proc.stdout.splitlines():
                if line.startswith("+++ b/"):
                    current_file = line[6:].strip()
                    skip_file = (
                        not current_file
                        or current_file.startswith((".agents/", ".loop/", "docs/"))
                        or current_file.endswith((".md", ".json", ".lock", ".yaml", ".yml", ".txt"))
                        or bool(TEST_PATH_PATTERN.search(current_file))
                    )
                    continue
                if skip_file or not line.startswith("+") or line.startswith("+++"):
                    continue
                added = line[1:]
                for label, pattern in FORBIDDEN_DIFF_MARKERS:
                    if pattern.search(added):
                        snippet = added.strip()[:90]
                        violations.append(
                            f"{current_file}: forbidden {label} in added line ({snippet})"
                        )
                        if len(violations) >= 10:
                            return violations

    if forbid_destructive_shrink:
        allowed = [str(item).strip() for item in (allow_file_shrink or []) if str(item).strip()]
        try:
            numstat = subprocess.run(
                ["git", "diff", "--numstat", "--no-renames", *rev_range],
                cwd=str(project_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            numstat = None

        if numstat is not None and numstat.returncode == 0:
            for row in numstat.stdout.splitlines():
                parts = row.split("\t", 2)
                if len(parts) != 3 or parts[0] == "-" or parts[1] == "-":
                    continue
                try:
                    added_n = int(parts[0])
                    deleted_n = int(parts[1])
                except ValueError:
                    continue
                rel_path = parts[2].strip()
                if (
                    not rel_path
                    or rel_path.startswith((".agents/", ".loop/", ".audit/", "docs/"))
                    or rel_path.endswith(
                        (".md", ".json", ".lock", ".yaml", ".yml", ".txt", ".snap", ".svg")
                    )
                ):
                    continue
                if any(
                    rel_path == pat or rel_path.startswith(pat.rstrip("/") + "/") for pat in allowed
                ):
                    continue
                disk_file = project_dir / rel_path
                if not disk_file.is_file():
                    continue
                net_removed = deleted_n - added_n
                if net_removed < 60:
                    continue
                try:
                    current_lines = len(
                        disk_file.read_text(encoding="utf-8", errors="replace").splitlines()
                    )
                except OSError:
                    continue
                orig_lines = current_lines + net_removed
                if orig_lines >= 80 and current_lines * 100 <= orig_lines * 30:
                    violations.append(
                        f"{rel_path}: destructive file shrink detected ({orig_lines} -> {current_lines} lines, "
                        f"-{net_removed} net; restore full implementation or authorize split in "
                        "profile.yaml completion.allow_file_shrink)"
                    )
                    if len(violations) >= 10:
                        return violations
    return violations


def _verify_single_execution_ledger(
    project_dir: Path,
    ledger_path: Path,
    baseline_commit: str | None,
    comp_dict: dict[str, Any],
) -> list[str]:
    rel_label = str(ledger_path.relative_to(project_dir))
    try:
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{rel_label}: invalid JSON ({exc})"]
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return [f"{rel_label}: root must contain an 'items' list"]

    items = data["items"]
    if not items:
        return [f"{rel_label}: 'items' list is empty"]

    changed_files: set[str] = set()
    require_diff = comp_dict.get("require_diff_backed_ledger", True) is not False
    has_baseline_diff = False
    if require_diff and (project_dir / ".git").exists() and baseline_commit:
        rev_range = _resolve_git_rev_range(project_dir, baseline_commit)
        if rev_range != ["HEAD"]:
            try:
                proc = subprocess.run(
                    ["git", "diff", "--name-only", *rev_range],
                    cwd=str(project_dir),
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                if proc.returncode == 0:
                    has_baseline_diff = True
                    changed_files = {p.strip() for p in proc.stdout.splitlines() if p.strip()}
            except (OSError, subprocess.SubprocessError):
                pass

    unverified_ids: list[str] = []
    paper_ids: list[str] = []
    undiffed_ids: list[str] = []
    missing_paths: list[str] = []

    for row in items:
        if not isinstance(row, dict):
            continue
        item_id = str(row.get("id") or "?").strip()
        status = str(row.get("status") or "").strip().lower()
        if status not in {"verified", "done", "completed", "not_applicable"}:
            unverified_ids.append(f"{item_id}({status or 'unset'})")
            continue
        if status == "not_applicable":
            continue

        wave = row.get("wave")
        kind = str(row.get("kind") or row.get("category") or "").strip().lower()
        if wave == 0 or kind in {"index", "meta", "ledger"}:
            continue

        touched = row.get("files_touched")
        if not isinstance(touched, list) or not touched:
            paper_ids.append(f"{item_id}(empty files_touched)")
            continue

        norm_paths: list[str] = []
        for raw_p in touched:
            if not isinstance(raw_p, str) or not raw_p.strip():
                continue
            rel_p = raw_p.strip().removeprefix("./")
            norm_paths.append(rel_p)
            if not (project_dir / rel_p).exists():
                missing_paths.append(f"{item_id}:{rel_p}")

        real_impl_paths = [
            p for p in norm_paths if not p.startswith((".audit/", ".agents/", ".loop/"))
        ]
        if not real_impl_paths:
            paper_ids.append(item_id)
            continue

        is_doc_item = kind in {"doc", "docs", "documentation"} or item_id.upper().startswith("DOC")
        if not is_doc_item and all(p.endswith(".md") for p in real_impl_paths):
            paper_ids.append(f"{item_id}(markdown-only)")
            continue

        if has_baseline_diff:
            pre_existing = row.get("pre_existing") is True and bool(
                str(row.get("verifying_test") or "").strip()
            )
            if not pre_existing and not any(p in changed_files for p in real_impl_paths):
                undiffed_ids.append(item_id)

    errors: list[str] = []
    if unverified_ids:
        errors.append(
            f"{rel_label}: {len(unverified_ids)} unverified item(s): {', '.join(unverified_ids[:6])}"
        )
    if missing_paths:
        errors.append(
            f"{rel_label}: non-existent files_touched path(s): {', '.join(missing_paths[:5])}"
        )
    if paper_ids:
        errors.append(
            f"{rel_label}: {len(paper_ids)} item(s) lack real non-.audit source/test files in "
            f"files_touched (paper verification rejected): {', '.join(paper_ids[:6])}"
        )
    if undiffed_ids:
        errors.append(
            f"{rel_label}: {len(undiffed_ids)} item(s) cite only files unmodified since "
            "baseline_commit without pre_existing=true + verifying_test: "
            + ", ".join(undiffed_ids[:6])
        )
    return errors


def verify_execution_ledger(
    project_dir: Path,
    baseline_commit: str | None,
    comp_dict: dict[str, Any],
) -> list[str]:
    """Reject incomplete or spec-self-referential ('paper-verified') execution ledgers."""
    ledger_cfg = comp_dict.get("execution_ledger", "auto")
    if ledger_cfg is False:
        return []

    ledger_paths: list[Path] = []
    errors: list[str] = []
    if isinstance(ledger_cfg, list):
        for entry in ledger_cfg:
            if isinstance(entry, str) and entry.strip():
                cand = project_dir / entry.strip()
                if not cand.is_file():
                    errors.append(f"Missing declared execution_ledger {entry.strip()}")
                else:
                    ledger_paths.append(cand)
    elif isinstance(ledger_cfg, str) and ledger_cfg.strip() and ledger_cfg.strip() != "auto":
        cand = project_dir / ledger_cfg.strip()
        if not cand.is_file():
            return [f"Missing declared execution_ledger {ledger_cfg.strip()}"]
        ledger_paths.append(cand)
    else:
        for rel_dir, prefix in (
            (".agents/loop", "execution_state"),
            (".audit/production", "EXECUTION_STATE"),
        ):
            dpath = project_dir / rel_dir
            if not dpath.is_dir():
                continue
            for cand in sorted(dpath.glob(f"{prefix}*.json")):
                low = cand.name.lower()
                if ".snapshot." in low or ".bak." in low or low.endswith("_snapshot.json"):
                    continue
                ledger_paths.append(cand)

    for lpath in ledger_paths:
        errors.extend(
            _verify_single_execution_ledger(project_dir, lpath, baseline_commit, comp_dict)
        )
    return errors


def verify_no_facade_artifacts(
    project_dir: Path,
    baseline_commit: str | None,
    comp_dict: dict[str, Any],
) -> list[str]:
    """Detect orphan SQL migration tables and print-and-exit service/sensor binary skeletons."""
    if comp_dict.get("forbid_facades", True) is False or not (project_dir / ".git").exists():
        return []

    raw_allow = comp_dict.get("allow_facade_paths")
    allowed = (
        [str(x).strip() for x in raw_allow if isinstance(x, str) and str(x).strip()]
        if isinstance(raw_allow, list)
        else []
    )
    rev_range = _resolve_git_rev_range(project_dir, baseline_commit)

    try:
        changed_proc = subprocess.run(
            ["git", "diff", "--name-only", *rev_range],
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        untracked_proc = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if changed_proc.returncode != 0:
        return []

    untracked_set = (
        {p.strip() for p in untracked_proc.stdout.splitlines() if p.strip()}
        if untracked_proc.returncode == 0
        else set()
    )
    raw_candidates = {
        p.strip() for p in changed_proc.stdout.splitlines() if p.strip()
    } | untracked_set
    changed_paths = sorted(
        p
        for p in raw_candidates
        if not any(p == pat or p.startswith(pat.rstrip("/") + "/") for pat in allowed)
    )
    violations: list[str] = []

    # 1. Print-and-exit service/daemon/relay/sensor/admission binary skeleton check
    checked_service_roots: set[str] = set()
    for rel_p in changed_paths:
        if TEST_PATH_PATTERN.search(rel_p):
            continue
        m_svc = SERVICE_BIN_DIR_RE.search(rel_p)
        if not m_svc or not (rel_p.endswith("/main.rs") or rel_p.endswith("/main.go")):
            continue
        svc_root_rel = rel_p[: m_svc.end()].rstrip("/")
        if svc_root_rel in checked_service_roots:
            continue
        checked_service_roots.add(svc_root_rel)
        svc_root = project_dir / svc_root_rel
        if not svc_root.is_dir():
            continue
        combined_src: list[str] = []
        for src_file in svc_root.rglob("*"):
            if not src_file.is_file() or src_file.suffix not in {".rs", ".go"}:
                continue
            s_rel = str(src_file.relative_to(project_dir))
            if TEST_PATH_PATTERN.search(s_rel):
                continue
            try:
                raw_txt = src_file.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if src_file.suffix == ".rs":
                raw_txt = raw_txt.split("#[cfg(test)]", 1)[0]
            combined_src.append(raw_txt)
        joined_src = "\n".join(combined_src)
        if joined_src and not any(tok in joined_src for tok in SERVICE_RUNTIME_PRIMITIVES):
            violations.append(
                f"{rel_p}: service/sensor binary has no listener, event loop, IPC socket, or OS "
                "supervision primitive (print-and-exit CLI skeleton rejected)"
            )

    # 2. Orphan SQL migration table check (CREATE TABLE in diff with 0 non-test application callers)
    sql_files = [
        p
        for p in changed_paths
        if p.endswith(".sql") and not TEST_PATH_PATTERN.search(p) and (project_dir / p).is_file()
    ]
    if sql_files:
        created_tables: list[tuple[str, str]] = []
        seen_tables: set[str] = set()
        tracked_sql = [p for p in sql_files if p not in untracked_set]
        if tracked_sql:
            try:
                sql_diff = subprocess.run(
                    ["git", "diff", "--unified=0", "--no-color", *rev_range, "--", *tracked_sql],
                    cwd=str(project_dir),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                sql_diff = None

            if sql_diff is not None and sql_diff.returncode == 0:
                curr_sql = ""
                for line in sql_diff.stdout.splitlines():
                    if line.startswith("+++ b/"):
                        curr_sql = line[6:].strip()
                        continue
                    m_tbl = SQL_CREATE_TABLE_RE.match(line)
                    if m_tbl and curr_sql:
                        tname = m_tbl.group(1)
                        if (
                            tname.lower() not in {"schema_migrations", "migrations"}
                            and tname not in seen_tables
                        ):
                            seen_tables.add(tname)
                            created_tables.append((curr_sql, tname))

        for usql in (p for p in sql_files if p in untracked_set):
            try:
                utxt = (project_dir / usql).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for raw_line in utxt.splitlines():
                m_tbl = SQL_CREATE_TABLE_RE.match("+" + raw_line)
                if m_tbl:
                    tname = m_tbl.group(1)
                    if (
                        tname.lower() not in {"schema_migrations", "migrations"}
                        and tname not in seen_tables
                    ):
                        seen_tables.add(tname)
                        created_tables.append((usql, tname))

        if created_tables:
            try:
                ls_proc = subprocess.run(
                    ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                    cwd=str(project_dir),
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                all_files = ls_proc.stdout.splitlines() if ls_proc.returncode == 0 else []
            except (OSError, subprocess.SubprocessError):
                all_files = []

            app_corpus_parts: list[str] = []
            for cand_rel in all_files:
                if (
                    not cand_rel
                    or cand_rel.startswith((".agents/", ".loop/", ".audit/", "docs/"))
                    or Path(cand_rel).suffix not in APP_SOURCE_EXTS
                    or TEST_PATH_PATTERN.search(cand_rel)
                ):
                    continue
                cpath = project_dir / cand_rel
                if not cpath.is_file():
                    continue
                try:
                    txt = cpath.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if cpath.suffix == ".rs":
                    txt = txt.split("#[cfg(test)]", 1)[0]
                app_corpus_parts.append(txt)
            app_corpus = "\n".join(app_corpus_parts)

            for sql_rel, tname in created_tables:
                if tname not in app_corpus:
                    violations.append(
                        f"{sql_rel}: orphan SQL table {tname!r} has zero non-test application "
                        "queries/references across production source files"
                    )
                    if len(violations) >= 10:
                        break
    return violations


def evaluate_completeness(project_dir: Path) -> dict[str, Any]:
    """Evaluate all 6 deterministic completeness gates without mutating repository files."""
    project_dir = project_dir.resolve()
    reasons: list[str] = []

    loop_dir = find_loop_dir(project_dir)
    if loop_dir is None:
        return {"ok": False, "reasons": ["Missing .agents/loop/loop.json"]}

    # 1. Structural & schema check
    val_errors = validate_loop(project_dir)
    if val_errors:
        reasons.extend(val_errors)

    try:
        state = json.loads((loop_dir / "loop.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "reasons": [f"Unreadable loop.json: {exc}"]}
    if not isinstance(state, dict):
        return {"ok": False, "reasons": ["loop.json root must be a JSON object"]}

    loop_id = str(state.get("loop_id") or "").strip()

    # 2. Coverage ledger parity & exhaustion
    cov_path = loop_dir / "coverage.json"
    open_fronts = 0
    cov_complete = False
    if not cov_path.is_file():
        reasons.append("Missing coverage.json")
    else:
        try:
            cov = json.loads(cov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            reasons.append(f"Invalid coverage.json: {exc}")
            cov = {}
        if isinstance(cov, dict):
            cov_loop_id = str(cov.get("loop_id") or "").strip()
            if loop_id and cov_loop_id and cov_loop_id != "<loop-id>" and cov_loop_id != loop_id:
                reasons.append(
                    f"Stale coverage.json: loop_id={cov_loop_id!r} does not match loop.json loop_id={loop_id!r}"
                )
            elif loop_id and cov_loop_id == "<loop-id>":
                reasons.append(
                    "Uninitialized coverage.json: loop_id is still template placeholder '<loop-id>'"
                )
            cov_complete = cov.get("complete") is True
            if not cov_complete:
                reasons.append("coverage.json has complete != true")
            fronts = cov.get("fronts")
            if isinstance(fronts, dict):
                if not fronts:
                    reasons.append("coverage.json fronts map is empty")
                for _front_name, front_val in fronts.items():
                    if not isinstance(front_val, dict):
                        continue
                    if (
                        normalize_coverage_status(front_val.get("status"))
                        not in TERMINAL_COVERAGE_STATUSES
                    ):
                        open_fronts += 1
                    sub_axes = front_val.get("sub_axes")
                    if isinstance(sub_axes, dict):
                        for axis_val in sub_axes.values():
                            if (
                                isinstance(axis_val, dict)
                                and normalize_coverage_status(axis_val.get("status"))
                                not in TERMINAL_COVERAGE_STATUSES
                            ):
                                open_fronts += 1
            else:
                reasons.append("coverage.json missing 'fronts' object")
            if open_fronts > 0:
                reasons.append(
                    f"coverage.json still has {open_fronts} non-terminal front/sub-axis entries"
                )

    # 3. Open actionable issues
    open_issues = 0
    issues_path = loop_dir / "issues.jsonl"
    if issues_path.is_file():
        try:
            for raw in issues_path.read_text(encoding="utf-8").splitlines():
                txt = raw.strip()
                if not txt:
                    continue
                row = json.loads(txt)
                if (
                    isinstance(row, dict)
                    and str(row.get("status", "")).upper() == "OPEN"
                    and bool(row.get("actionable", True))
                ):
                    open_issues += 1
        except (OSError, json.JSONDecodeError) as exc:
            reasons.append(f"Invalid issues.jsonl: {exc}")
    if open_issues > 0:
        reasons.append(f"issues.jsonl has {open_issues} OPEN actionable issue(s)")

    # 4. Pending sub_targets / next_moves
    sub_targets = state.get("sub_targets")
    if isinstance(sub_targets, list):
        pending_subs = [
            st
            for st in sub_targets
            if isinstance(st, dict)
            and str(st.get("status", "OPEN")).upper()
            not in {"DONE", "COMPLETED", "VERIFIED", "SKIPPED_EXTERNAL_BLOCKER"}
        ]
        if pending_subs:
            reasons.append(f"loop.json has {len(pending_subs)} unfinished sub_targets")

    # 5. Profile & HEAD-bound executable gate receipts
    profile, prof_err = load_profile(project_dir, loop_dir)
    if profile is None:
        reasons.append(prof_err or "Missing profile.yaml")
    else:
        completion_cfg = profile.get("completion")
        comp_dict = completion_cfg if isinstance(completion_cfg, dict) else {}
        req_receipts = comp_dict.get("require_receipts", "auto")
        forbid_markers = comp_dict.get("forbid_markers", True) is not False

        exec_gates = extract_executable_gates(profile)
        enforce_receipts = (req_receipts is True) or (req_receipts == "auto" and bool(exec_gates))
        if enforce_receipts and exec_gates:
            receipts_rel = str(state.get("receipts_path") or "").strip()
            receipts_path = (
                (project_dir / receipts_rel) if receipts_rel else (loop_dir / "receipts.json")
            )
            if not receipts_path.is_file():
                reasons.append(
                    f"Missing executable gate receipt file {receipts_path.relative_to(project_dir)} "
                    f"for {len(exec_gates)} declared gate(s); run `completeness_gate.py --project-dir . --run-gates`"
                )
            else:
                try:
                    rdata = json.loads(receipts_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    rdata = {}
                    reasons.append(f"Invalid receipts.json: {exc}")
                if isinstance(rdata, dict):
                    fp_now = compute_tree_fingerprint(project_dir)
                    if rdata.get("tree_sha256") != fp_now["tree_sha256"]:
                        reasons.append(
                            "Stale receipts.json: repository HEAD or working tree changed since gates were verified"
                        )
                    if loop_id and rdata.get("loop_id") and rdata.get("loop_id") != loop_id:
                        reasons.append(
                            f"Stale receipts.json: loop_id={rdata.get('loop_id')!r} != {loop_id!r}"
                        )
                    gates_raw = rdata.get("gates")
                    recorded: dict[str, Any] = gates_raw if isinstance(gates_raw, dict) else {}
                    missing_or_failed: list[str] = []
                    for gid, gcmd in exec_gates.items():
                        entry = recorded.get(gid)
                        cmd_hash = hashlib.sha256(gcmd.encode("utf-8")).hexdigest()
                        if not isinstance(entry, dict):
                            missing_or_failed.append(f"{gid}(unverified)")
                        elif entry.get("exit_code") != 0:
                            missing_or_failed.append(f"{gid}(exit={entry.get('exit_code')})")
                        elif entry.get("command_sha256") != cmd_hash:
                            missing_or_failed.append(f"{gid}(command_changed)")
                    if missing_or_failed:
                        reasons.append(
                            "Unverified or failing declared gates in receipts.json: "
                            + ", ".join(missing_or_failed)
                        )

        # 6. Diff hygiene & anti-gutting scan + execution ledger + anti-facade audit
        forbid_shrink = comp_dict.get("forbid_destructive_shrink", True) is not False
        raw_allow_shrink = comp_dict.get("allow_file_shrink")
        allow_shrink = (
            [str(x) for x in raw_allow_shrink if isinstance(x, str)]
            if isinstance(raw_allow_shrink, list)
            else None
        )
        baseline = state.get("baseline_commit")
        baseline_str = str(baseline) if isinstance(baseline, str) else None
        if forbid_markers or forbid_shrink:
            hygiene_issues = scan_diff_hygiene(
                project_dir,
                baseline_str,
                forbid_markers=forbid_markers,
                forbid_destructive_shrink=forbid_shrink,
                allow_file_shrink=allow_shrink,
            )
            reasons.extend(hygiene_issues)

        reasons.extend(verify_execution_ledger(project_dir, baseline_str, comp_dict))
        reasons.extend(verify_no_facade_artifacts(project_dir, baseline_str, comp_dict))

    return {
        "ok": len(reasons) == 0,
        "loop_id": loop_id,
        "open_actionable_issues": open_issues,
        "open_coverage_entries": open_fronts,
        "coverage_complete": cov_complete,
        "reasons": reasons,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path.cwd(),
        help="Target repository root directory",
    )
    parser.add_argument(
        "--run-gates",
        action="store_true",
        help="Execute declared executable gates in profile.yaml and write HEAD-bound receipts.json",
    )
    parser.add_argument(
        "--only-gate",
        type=str,
        default=None,
        help="Run and record a single named gate into receipts.json",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="Per-gate execution timeout in seconds (default: 600)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit compact JSON verdict on stdout",
    )
    args = parser.parse_args(argv)
    project_dir = args.project_dir.resolve()

    if args.run_gates or args.only_gate:
        rc, gate_receipt = run_and_record_gates(
            project_dir,
            only_gate=args.only_gate,
            timeout_seconds=args.timeout,
        )
        if args.only_gate:
            if args.json:
                print(json.dumps(gate_receipt))
            elif rc != 0:
                print(f"Gate run FAILED: {json.dumps(gate_receipt)}", file=sys.stderr)
            else:
                print(f"Recorded passing gate receipt for {args.only_gate!r}.")
            return rc
        if rc != 0 and not args.json:
            print("One or more declared gates failed during --run-gates.", file=sys.stderr)

    verdict = evaluate_completeness(project_dir)
    if args.json:
        print(json.dumps(verdict))
    elif verdict["ok"]:
        print(f"Completeness gate PASSED for {project_dir} (loop_id={verdict.get('loop_id')!r}).")
    else:
        print(f"Completeness gate FAILED for {project_dir}:", file=sys.stderr)
        for reason in verdict["reasons"]:
            print(f"- {reason}", file=sys.stderr)
    return 0 if verdict["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
