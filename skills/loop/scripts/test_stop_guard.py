#!/usr/bin/env python3
"""Unit and CLI-contract tests for stop_guard.py (Antigravity Stop hook schema)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "stop_guard.py"


def _run_hook_full(
    payload: dict,
    workspace: Path | None = None,
    extra_env: dict[str, str] | None = None,
) -> tuple[dict, str]:
    env = dict(os.environ)
    env.pop("LOOP_WORKSPACE_ROOT", None)
    env.pop("LOOP_MAX_CONTINUATIONS", None)
    if workspace is not None:
        env["LOOP_WORKSPACE_ROOT"] = str(workspace)
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return json.loads(proc.stdout), proc.stderr


def _run_hook(
    payload: dict,
    workspace: Path | None = None,
    extra_env: dict[str, str] | None = None,
) -> dict:
    res, _ = _run_hook_full(payload, workspace=workspace, extra_env=extra_env)
    return res


def _seed_loop(
    root: Path,
    state: dict,
    *,
    complete: bool = False,
    issues: list[dict] | None = None,
    cov_loop_id: str | None = None,
) -> Path:
    loop_dir = root / ".agents" / "loop"
    loop_dir.mkdir(parents=True, exist_ok=True)
    (loop_dir / "loop.json").write_text(json.dumps(state), encoding="utf-8")
    cov_payload: dict = {"complete": complete}
    if cov_loop_id is not None:
        cov_payload["loop_id"] = cov_loop_id
    elif "loop_id" in state:
        cov_payload["loop_id"] = state["loop_id"]
    (loop_dir / "coverage.json").write_text(
        json.dumps(cov_payload),
        encoding="utf-8",
    )
    lines = [json.dumps(row) for row in (issues or [])]
    (loop_dir / "issues.jsonl").write_text(
        "\n".join(lines) + ("\n" if lines else ""),
        encoding="utf-8",
    )
    return loop_dir


class StopGuardTests(unittest.TestCase):
    def test_no_loop_json_allows_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = _run_hook(
                {"executionNum": 0, "terminationReason": "NO_TOOL_CALL", "fullyIdle": True},
                Path(tmp),
            )
            self.assertEqual(res, {"decision": "allow_stop"})

    def test_subagent_conversation_allows_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(root, {"status": "ACTIVE", "step": 3})
            res = _run_hook(
                {
                    "executionNum": 0,
                    "terminationReason": "NO_TOOL_CALL",
                    "fullyIdle": True,
                    "conversationId": "subagent-123",
                    "rootConversationId": "parent-000",
                },
                root,
            )
            self.assertEqual(res, {"decision": "allow_stop"})

    def test_cross_session_owner_isolation_prevents_hijack(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(
                root,
                {
                    "loop_id": "main-work",
                    "owner_conversation_id": "owner-conv-1111",
                    "status": "ACTIVE",
                    "step": 12,
                },
                complete=False,
            )
            # Unrelated root conversation stops cleanly without hijack
            unrelated = _run_hook(
                {
                    "executionNum": 0,
                    "terminationReason": "NO_TOOL_CALL",
                    "fullyIdle": True,
                    "conversationId": "review-conv-9999",
                    "rootConversationId": "review-conv-9999",
                },
                root,
            )
            self.assertEqual(unrelated, {"decision": "allow_stop"})

            # Owning conversation is still enforced to continue
            owner = _run_hook(
                {
                    "executionNum": 0,
                    "terminationReason": "NO_TOOL_CALL",
                    "fullyIdle": True,
                    "conversationId": "owner-conv-1111",
                    "rootConversationId": "owner-conv-1111",
                },
                root,
            )
            self.assertEqual(owner["decision"], "continue")

    def test_in_progress_and_running_statuses_block_premature_stop(self) -> None:
        for active_alias in ("IN_PROGRESS", "in_progress", "RUNNING", "ACTIVE"):
            with self.subTest(status=active_alias), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                loop_dir = _seed_loop(root, {"status": active_alias, "step": 5}, complete=False)
                res, stderr = _run_hook_full(
                    {"executionNum": 0, "terminationReason": "NO_TOOL_CALL", "fullyIdle": True},
                    root,
                )
                self.assertEqual(res["decision"], "continue")
                self.assertIn("stop_guard: continue", stderr)
                self.assertTrue((loop_dir / "hook_events.jsonl").is_file())

    def test_stale_coverage_loop_id_mismatch_blocks_done_and_active(self) -> None:
        for st in ("DONE", "ACTIVE", "IN_PROGRESS"):
            with self.subTest(status=st), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                loop_dir = _seed_loop(
                    root,
                    {"loop_id": "new-ia-loop", "status": st, "step": 10},
                    complete=True,
                    issues=[],
                    cov_loop_id="old-audit-loop",
                )
                (loop_dir / "coverage.json").write_text(
                    json.dumps(
                        {
                            "loop_id": "old-audit-loop",
                            "complete": True,
                            "fronts": {"ux": {"status": "VERIFIED_SOUND"}},
                        }
                    ),
                    encoding="utf-8",
                )
                res = _run_hook({"executionNum": 5, "fullyIdle": True}, root)
                self.assertEqual(res["decision"], "continue")
                self.assertIn("old-audit-loop", res["reason"])

    def test_stop_sentinel_allows_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = _seed_loop(root, {"status": "ACTIVE", "step": 3})
            (loop_dir / "STOP").write_text("", encoding="utf-8")
            res = _run_hook(
                {"executionNum": 0, "terminationReason": "NO_TOOL_CALL", "fullyIdle": True},
                root,
            )
            self.assertEqual(res, {"decision": "allow_stop"})

    def test_user_canceled_and_error_allow_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(root, {"status": "ACTIVE", "step": 3})
            for reason in (
                "USER_CANCELED",
                "ERROR",
                "MAX_INVOCATIONS",
                "MAX_TOKEN_BUDGET_EXCEEDED",
            ):
                res = _run_hook(
                    {"executionNum": 0, "terminationReason": reason, "fullyIdle": True},
                    root,
                )
                self.assertEqual(res, {"decision": "allow_stop"}, reason)

    def test_not_fully_idle_allows_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(root, {"status": "ACTIVE", "step": 3})
            res = _run_hook(
                {"executionNum": 0, "terminationReason": "NO_TOOL_CALL", "fullyIdle": False},
                root,
            )
            self.assertEqual(res, {"decision": "allow_stop"})

    def test_inactive_status_allows_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(root, {"status": "STOPPED", "step": 3})
            res = _run_hook({"executionNum": 0, "fullyIdle": True}, root)
            self.assertEqual(res, {"decision": "allow_stop"})

    def test_active_with_open_issue_continues(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(
                root,
                {
                    "status": "ACTIVE",
                    "step": 7,
                    "resume_pointer": {"front": "security_hardening", "axis": "ssrf"},
                },
                complete=False,
                issues=[{"id": "ISS-1", "status": "OPEN", "actionable": True}],
            )
            res = _run_hook(
                {
                    "executionNum": 2,
                    "terminationReason": "NO_TOOL_CALL",
                    "fullyIdle": True,
                    "continuationActive": True,
                },
                root,
            )
            self.assertEqual(res["decision"], "continue")
            self.assertIn("step=7", res["reason"])
            self.assertIn("open_actionable_issues=1", res["reason"])
            self.assertIn("security_hardening / ssrf", res["reason"])
            self.assertIn("3/500", res["reason"])

    def test_workspace_paths_resolved_without_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(root, {"status": "ACTIVE", "step": 2})
            res = _run_hook(
                {
                    "executionNum": 0,
                    "terminationReason": "NO_TOOL_CALL",
                    "fullyIdle": True,
                    "workspacePaths": [str(root)],
                },
                workspace=None,
            )
            self.assertEqual(res["decision"], "continue")
            self.assertIn("step=2", res["reason"])

    def test_execution_num_cap_allows_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(root, {"status": "ACTIVE", "step": 4, "max_continuations": 5})
            res = _run_hook({"executionNum": 5, "fullyIdle": True}, root)
            self.assertEqual(res, {"decision": "allow_stop"})

    def test_env_continuation_cap_overrides_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(root, {"status": "ACTIVE", "step": 4, "max_continuations": 50})
            res = _run_hook(
                {"executionNum": 2, "fullyIdle": True},
                root,
                extra_env={"LOOP_MAX_CONTINUATIONS": "2"},
            )
            self.assertEqual(res, {"decision": "allow_stop"})

    def test_corrupt_loop_json_allows_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = root / ".agents" / "loop"
            loop_dir.mkdir(parents=True)
            (loop_dir / "loop.json").write_text("{not-json", encoding="utf-8")
            res = _run_hook({"executionNum": 0, "fullyIdle": True}, root)
            self.assertEqual(res, {"decision": "allow_stop"})

    def test_fallback_dot_loop_directory_works(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = root / ".loop"
            loop_dir.mkdir(parents=True)
            (loop_dir / "loop.json").write_text(
                json.dumps({"status": "ACTIVE", "step": 1}),
                encoding="utf-8",
            )
            res = _run_hook({"executionNum": 0, "fullyIdle": True}, root)
            self.assertEqual(res["decision"], "continue")
            self.assertIn(".loop/STOP", res["reason"])

    def test_premature_done_with_open_issue_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(
                root,
                {"status": "DONE", "step": 4},
                complete=True,
                issues=[{"id": "ISS-9", "status": "OPEN", "actionable": True}],
            )
            res = _run_hook({"executionNum": 1, "fullyIdle": True}, root)
            self.assertEqual(res["decision"], "continue")
            self.assertIn("Premature DONE REJECTED", res["reason"])
            self.assertIn("open_actionable_issues=1", res["reason"])

    def test_premature_done_below_min_continuations_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_loop(
                root,
                {"status": "DONE", "step": 4, "min_continuations": 10},
                complete=True,
                issues=[],
            )
            res = _run_hook({"executionNum": 3, "fullyIdle": True}, root)
            self.assertEqual(res["decision"], "continue")
            self.assertIn("min_continuations=10", res["reason"])

    def test_premature_done_with_open_coverage_sub_axis_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = _seed_loop(root, {"status": "DONE", "step": 5}, complete=True, issues=[])
            (loop_dir / "coverage.json").write_text(
                json.dumps(
                    {
                        "complete": True,
                        "fronts": {
                            "ux": {
                                "status": "VERIFIED_SOUND",
                                "sub_axes": {"sub": {"status": "OPEN"}},
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            res = _run_hook({"executionNum": 0, "fullyIdle": True}, root)
            self.assertEqual(res["decision"], "continue")
            self.assertIn("open_coverage_entries=1", res["reason"])

    def test_done_blocked_when_declared_executable_gate_receipt_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = _seed_loop(
                root,
                {
                    "loop_id": "test-loop",
                    "target": "test target",
                    "status": "DONE",
                    "step": 8,
                    "min_continuations": 1,
                },
                complete=True,
                issues=[],
            )
            (loop_dir / "coverage.json").write_text(
                json.dumps(
                    {
                        "loop_id": "test-loop",
                        "complete": True,
                        "fronts": {"ux": {"status": "COVERED-SOUND"}},
                    }
                ),
                encoding="utf-8",
            )
            knowledge_dir = loop_dir / "knowledge"
            knowledge_dir.mkdir(parents=True, exist_ok=True)
            (knowledge_dir / "profile.yaml").write_text(
                "schema: loop.profile.v1\n"
                "project: test\n"
                "target: test\n"
                "metric: errors\n"
                "paths:\n  root: .\n"
                "boundaries:\n  push: false\n"
                "pipeline:\n  - id: t\n    kind: test\n    command: 'true'\n"
                "gates:\n  unit_suite: 'python3 -c \"pass\"'\n"
                "completion:\n  predicate: errors == 0\n",
                encoding="utf-8",
            )
            res = _run_hook({"executionNum": 2, "fullyIdle": True}, root)
            self.assertEqual(res["decision"], "continue")
            self.assertIn("receipts.json", res["reason"])

    def test_done_meeting_all_guards_allows_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = _seed_loop(
                root,
                {
                    "loop_id": "test-loop",
                    "target": "test target",
                    "metric": "errors",
                    "predicate": "errors == 0",
                    "status": "DONE",
                    "step": 20,
                    "min_continuations": 5,
                },
                complete=True,
                issues=[],
            )
            (loop_dir / "coverage.json").write_text(
                json.dumps(
                    {
                        "loop_id": "test-loop",
                        "complete": True,
                        "fronts": {
                            "ux": {
                                "status": "VERIFIED_SOUND",
                                "sub_axes": {"sub": {"status": "VERIFIED_SOUND"}},
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            (loop_dir / "env.json").write_text(
                json.dumps(
                    {"loop_dir": ".agents/loop", "python_bin": "python3", "test_cmd": "true"}
                ),
                encoding="utf-8",
            )
            knowledge_dir = loop_dir / "knowledge"
            knowledge_dir.mkdir(parents=True, exist_ok=True)
            (knowledge_dir / "profile.yaml").write_text(
                "schema: loop.profile.v1\n"
                "project: test\n"
                "target: test\n"
                "metric: errors\n"
                "paths:\n  root: .\n"
                "boundaries:\n  push: false\n"
                "pipeline:\n  test: true\n"
                "gates:\n  tests: true\n"
                "completion:\n  predicate: errors == 0\n",
                encoding="utf-8",
            )
            res = _run_hook({"executionNum": 5, "fullyIdle": True}, root)
            self.assertEqual(res, {"decision": "allow_stop"})

    def test_reactive_wakeup_execution_num_zero_advances_via_durable_hook_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = _seed_loop(
                root,
                {
                    "loop_id": "active-ga-loop",
                    "target": "ship full platform",
                    "metric": "errors",
                    "predicate": "errors == 0",
                    "status": "DONE",
                    "step": 30,
                    "min_continuations": 0,
                },
                complete=True,
                issues=[],
            )
            (loop_dir / "coverage.json").write_text(
                json.dumps(
                    {
                        "loop_id": "active-ga-loop",
                        "complete": True,
                        "fronts": {"core": {"status": "VERIFIED_SOUND"}},
                    }
                ),
                encoding="utf-8",
            )
            (loop_dir / "env.json").write_text(
                json.dumps(
                    {"loop_dir": ".agents/loop", "python_bin": "python3", "test_cmd": "true"}
                ),
                encoding="utf-8",
            )
            knowledge_dir = loop_dir / "knowledge"
            knowledge_dir.mkdir(parents=True, exist_ok=True)
            # profile.yaml enforces min_continuations=2 even if loop.json tried 0
            (knowledge_dir / "profile.yaml").write_text(
                "schema: loop.profile.v1\n"
                "project: test\n"
                "target: ship full platform\n"
                "metric: errors\n"
                "paths:\n  root: .\n"
                "boundaries:\n  push: false\n"
                "pipeline:\n  test: true\n"
                "gates:\n  tests: true\n"
                "completion:\n  predicate: errors == 0\n  min_continuations: 2\n",
                encoding="utf-8",
            )
            # Seed both an untagged legacy event AND an archived_previous_loop boundary whose
            # auto-generated PreInvocation loop_id differs from the renamed active loop_id:
            # neither must leak into active-ga-loop!
            (loop_dir / "hook_events.jsonl").write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "ts": "2026-01-01T00:00:00Z",
                                "event": "Stop",
                                "decision": "continue",
                                "reason": "Premature DONE REJECTED by stop_guard: deep-exploration minimum not yet met",
                            }
                        ),
                        json.dumps(
                            {
                                "ts": "2026-01-01T00:01:00Z",
                                "event": "PreInvocation",
                                "loop_id": "prev-loop-20260101t000100z",
                                "archived_previous_loop": True,
                            }
                        ),
                        json.dumps(
                            {
                                "ts": "2026-01-01T00:02:00Z",
                                "event": "Stop",
                                "decision": "continue",
                                "phase": "min_cont",
                                "loop_id": "older-loop",
                                "reason": "deep-exploration minimum not yet met",
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            # Pass 1: Antigravity sends executionNum=0 -> requires audit pass 1 of 2
            r1 = _run_hook({"executionNum": 0, "fullyIdle": True}, root)
            self.assertEqual(r1["decision"], "continue")
            self.assertIn("audit_passes=0 < min_continuations=2", r1["reason"])

            # Subagent runs (`fullyIdle=False` -> allow_stop) and reactive wakeup resets executionNum=0
            idle_wait = _run_hook({"executionNum": 0, "fullyIdle": False}, root)
            self.assertEqual(idle_wait, {"decision": "allow_stop"})

            # Pass 2: executionNum is STILL 0 after reactive wakeup, but durable audit_passes=1
            r2 = _run_hook({"executionNum": 0, "fullyIdle": True}, root)
            self.assertEqual(r2["decision"], "continue")
            self.assertIn("audit_passes=1 < min_continuations=2", r2["reason"])

            # Pass 3: after second subagent audit wakeup (executionNum=0), audit_passes=2 >= 2 -> allow_stop!
            r3 = _run_hook({"executionNum": 0, "fullyIdle": True}, root)
            self.assertEqual(r3, {"decision": "allow_stop"})


if __name__ == "__main__":
    unittest.main()
