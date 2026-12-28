#!/usr/bin/env python3
"""Unit tests for Antigravity PreInvocation and PreToolUse hooks in loop_hook.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
HOOK_SCRIPT = SCRIPT_DIR / "loop_hook.py"


def _invoke(event: str, payload: dict, workspace: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT), "--event", event],
        input=json.dumps({**payload, "cwd": str(workspace), "workspacePaths": [str(workspace)]}),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


class LoopHookTests(unittest.TestCase):
    def _seed(self, root: Path, status: str = "IN_PROGRESS", owner: str | None = None) -> Path:
        loop_dir = root / ".agents" / "loop"
        (loop_dir / "knowledge").mkdir(parents=True)
        (loop_dir / "env.json").write_text(
            json.dumps(
                {"python_bin": sys.executable, "test_cmd": "true", "loop_dir": ".agents/loop"}
            ),
            encoding="utf-8",
        )
        (loop_dir / "loop.json").write_text(
            json.dumps(
                {
                    "loop_id": "ux-loop",
                    "owner_conversation_id": owner,
                    "target": "Complete UX overhaul",
                    "status": status,
                    "step": 3,
                }
            ),
            encoding="utf-8",
        )
        (loop_dir / "coverage.json").write_text(
            json.dumps(
                {
                    "loop_id": "ux-loop",
                    "complete": False,
                    "fronts": {"rail": {"status": "OPEN"}},
                }
            ),
            encoding="utf-8",
        )
        (loop_dir / "knowledge" / "index.md").write_text("# Index\n", encoding="utf-8")
        (loop_dir / "knowledge" / "profile.yaml").write_text(
            "schema: loop.profile.v1\n"
            "project: demo\n"
            "target: Complete UX overhaul\n"
            "metric: issues\n"
            "paths:\n  loop_dir: .agents/loop\n"
            "boundaries:\n  git: local\n"
            "pipeline:\n  - id: p\n    kind: test\n    command: 'true'\n"
            "gates:\n  tests: true\n"
            "completion:\n  require_coverage: true\n",
            encoding="utf-8",
        )
        return loop_dir

    def test_pre_invocation_clears_stale_stop_binds_owner_and_debounces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = self._seed(root, status="IN_PROGRESS", owner=None)
            stop_file = loop_dir / "STOP"
            stop_file.write_text("", encoding="utf-8")

            out = _invoke(
                "PreInvocation",
                {
                    "invocationNum": 0,
                    "initialNumSteps": 4,
                    "conversationId": "conv-alpha-111",
                    "rootConversationId": "conv-alpha-111",
                    "lastUserInput": '<USER_REQUEST>/goal /loop "Finish everything"</USER_REQUEST>',
                },
                root,
            )
            self.assertFalse(stop_file.exists(), "Stale STOP sentinel must be auto-cleared")
            updated = json.loads((loop_dir / "loop.json").read_text(encoding="utf-8"))
            self.assertEqual(updated["owner_conversation_id"], "conv-alpha-111")
            self.assertEqual(updated["status"], "ACTIVE")
            self.assertIn("injectSteps", out)

            # Second call with same (conversationId, initialNumSteps) is debounced
            dup = _invoke(
                "PreInvocation",
                {
                    "invocationNum": 0,
                    "initialNumSteps": 4,
                    "conversationId": "conv-alpha-111",
                    "lastUserInput": '<USER_REQUEST>/goal /loop "Finish everything"</USER_REQUEST>',
                },
                root,
            )
            self.assertEqual(dup, {})

    def test_pre_invocation_archives_previous_done_loop_and_resets_coverage_on_new_loop(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = self._seed(root, status="DONE", owner="conv-old")
            (loop_dir / "coverage.json").write_text(
                json.dumps(
                    {
                        "loop_id": "ux-loop",
                        "complete": True,
                        "fronts": {"rail": {"status": "VERIFIED_SOUND"}},
                    }
                ),
                encoding="utf-8",
            )
            (loop_dir / "receipts.json").write_text('{"ok": true}\n', encoding="utf-8")
            (loop_dir / "STOP").write_text("", encoding="utf-8")

            out = _invoke(
                "PreInvocation",
                {
                    "invocationNum": 0,
                    "initialNumSteps": 10,
                    "conversationId": "conv-same-or-new",
                    "rootConversationId": "conv-same-or-new",
                    "lastUserInput": '<USER_REQUEST>/goal /loop "Execute AUDIT-01.md end to end"</USER_REQUEST>',
                },
                root,
            )
            self.assertIn("injectSteps", out)
            self.assertFalse((loop_dir / "STOP").exists())
            self.assertFalse((loop_dir / "receipts.json").exists())

            archives = list((loop_dir / "archive").glob("ux-loop-*"))
            self.assertEqual(len(archives), 1)
            self.assertTrue((archives[0] / "loop.json").is_file())
            self.assertTrue((archives[0] / "coverage.json").is_file())
            self.assertTrue((archives[0] / "receipts.json").is_file())

            new_loop = json.loads((loop_dir / "loop.json").read_text(encoding="utf-8"))
            new_cov = json.loads((loop_dir / "coverage.json").read_text(encoding="utf-8"))
            self.assertEqual(new_loop["status"], "ACTIVE")
            self.assertEqual(new_loop["owner_conversation_id"], "conv-same-or-new")
            self.assertEqual(new_loop["loop_id"], new_cov["loop_id"])
            self.assertFalse(new_cov["complete"])

    def test_pre_invocation_ignores_plan_command_and_other_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = self._seed(root, status="ACTIVE", owner="conv-owner-1")
            (loop_dir / "STOP").write_text("", encoding="utf-8")

            plan_out = _invoke(
                "PreInvocation",
                {
                    "invocationNum": 0,
                    "initialNumSteps": 1,
                    "conversationId": "conv-other-2",
                    "lastUserInput": "<USER_REQUEST>/plan how should /loop work?</USER_REQUEST>",
                },
                root,
            )
            self.assertEqual(plan_out, {})
            self.assertTrue((loop_dir / "STOP").exists())
            state = json.loads((loop_dir / "loop.json").read_text(encoding="utf-8"))
            self.assertEqual(state["owner_conversation_id"], "conv-owner-1")

    def test_pre_tool_use_denies_premature_done_phased_front_and_cross_session_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = self._seed(root, status="ACTIVE", owner="conv-owner-1")
            loop_json = loop_dir / "loop.json"

            # 1. Cross-session clobber blocked
            cross = _invoke(
                "PreToolUse",
                {
                    "conversationId": "conv-intruder-9",
                    "toolCall": {
                        "name": "write_file",
                        "args": {
                            "Path": str(loop_json),
                            "Content": json.dumps(
                                {"loop_id": "ux-loop", "target": "x", "status": "ACTIVE"}
                            ),
                        },
                    },
                },
                root,
            )
            self.assertEqual(cross["decision"], "deny")

            # 2. Phased front naming blocked
            phased = _invoke(
                "PreToolUse",
                {
                    "conversationId": "conv-owner-1",
                    "toolCall": {
                        "name": "write_file",
                        "args": {
                            "Path": str(loop_json),
                            "Content": json.dumps(
                                {
                                    "loop_id": "ux-loop",
                                    "target": "Complete UX overhaul",
                                    "status": "ACTIVE",
                                    "resume_pointer": {"front": "phase2_deferred_routes"},
                                }
                            ),
                        },
                    },
                },
                root,
            )
            self.assertEqual(phased["decision"], "deny")
            self.assertIn("Phased front name", phased["reason"])

            # 3. Premature DONE blocked while coverage is incomplete
            premature = _invoke(
                "PreToolUse",
                {
                    "conversationId": "conv-owner-1",
                    "toolCall": {
                        "name": "edit_file",
                        "args": {
                            "Path": str(loop_json),
                            "Target": '"status": "ACTIVE"',
                            "Replacement": '"status": "DONE"',
                        },
                    },
                },
                root,
            )
            self.assertEqual(premature["decision"], "deny")
            self.assertIn("Completeness gate DENIED", premature["reason"])

            # 4. Once coverage is complete, DONE is allowed
            (loop_dir / "coverage.json").write_text(
                json.dumps(
                    {
                        "loop_id": "ux-loop",
                        "complete": True,
                        "fronts": {"rail": {"status": "VERIFIED_SOUND"}},
                    }
                ),
                encoding="utf-8",
            )
            allowed = _invoke(
                "PreToolUse",
                {
                    "conversationId": "conv-owner-1",
                    "toolCall": {
                        "name": "edit_file",
                        "args": {
                            "Path": str(loop_json),
                            "Target": '"status": "ACTIVE"',
                            "Replacement": '"status": "DONE"',
                        },
                    },
                },
                root,
            )
            self.assertEqual(allowed, {"decision": "allow"})

    def test_pre_tool_use_routes_inherit_subagents_to_helium_and_architect_to_carbon_medium(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Routine research/verifier subagent with omitted or 'inherit' Model -> Helium (Medium)
            worker = _invoke(
                "PreToolUse",
                {
                    "toolCall": {
                        "name": "invoke_subagent",
                        "args": {
                            "TypeName": "research",
                            "Role": "Codebase Researcher",
                            "Model": "inherit",
                            "Prompt": "Find callers",
                        },
                    }
                },
                root,
            )
            self.assertEqual(
                worker,
                {"decision": "allow", "overwrite": {"Model": "Gemini Helium (Medium)"}},
            )

            # 2. Architect escalation subagent with omitted Model -> Carbon (Medium)
            arch = _invoke(
                "PreToolUse",
                {
                    "toolCall": {
                        "name": "invoke_subagent",
                        "args": {
                            "TypeName": "self",
                            "Role": "Architect Escalation",
                            "Prompt": "Redesign interface",
                        },
                    }
                },
                root,
            )
            self.assertEqual(
                arch,
                {"decision": "allow", "overwrite": {"Model": "Gemini Carbon (Medium)"}},
            )

            # 3. Built-in media subagent untouched
            img = _invoke(
                "PreToolUse",
                {
                    "toolCall": {
                        "name": "invoke_subagent",
                        "args": {
                            "TypeName": "image-generator",
                            "Role": "Icon Designer",
                            "Prompt": "Draw logo",
                        },
                    }
                },
                root,
            )
            self.assertEqual(img, {"decision": "allow"})

            # 4. Explicit caller Model selection honored without overwrite
            explicit = _invoke(
                "PreToolUse",
                {
                    "toolCall": {
                        "name": "invoke_subagent",
                        "args": {
                            "TypeName": "research",
                            "Role": "Fast Scanner",
                            "Model": "flash_lite",
                            "Prompt": "Quick scan",
                        },
                    }
                },
                root,
            )
            self.assertEqual(explicit, {"decision": "allow"})

    def test_pre_tool_use_blocks_shell_done_bypass_and_min_continuations_downgrade(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = self._seed(root, status="ACTIVE", owner="conv-owner-1")
            prof = loop_dir / "knowledge" / "profile.yaml"
            prof.write_text(
                prof.read_text(encoding="utf-8") + "  min_continuations: 2\n",
                encoding="utf-8",
            )

            # 1. Ordinary shell commands and read-only loop.json inspection pass fast-path
            fast = _invoke(
                "PreToolUse",
                {
                    "conversationId": "conv-owner-1",
                    "toolCall": {
                        "name": "run_command",
                        "args": {"CommandLine": "cat .agents/loop/loop.json"},
                    },
                },
                root,
            )
            self.assertEqual(fast, {"decision": "allow"})

            # 2. Shell script trying to force loop.json DONE while coverage is open is denied
            shell_bypass = _invoke(
                "PreToolUse",
                {
                    "conversationId": "conv-owner-1",
                    "toolCall": {
                        "name": "run_command",
                        "args": {
                            "CommandLine": (
                                "python3 -c \"import json; p='.agents/loop/loop.json'; "
                                "d=json.loads(open(p).read()); d['status']='DONE'; "
                                "open(p,'w').write(json.dumps(d))\""
                            )
                        },
                    },
                },
                root,
            )
            self.assertEqual(shell_bypass["decision"], "deny")
            self.assertIn("DENIED shell mutation", shell_bypass["reason"])

            # 3. Downgrading min_continuations below profile.yaml completion.min_continuations is denied
            downgrade = _invoke(
                "PreToolUse",
                {
                    "conversationId": "conv-owner-1",
                    "toolCall": {
                        "name": "write_file",
                        "args": {
                            "Path": str(loop_dir / "loop.json"),
                            "Content": json.dumps(
                                {
                                    "loop_id": "ux-loop",
                                    "target": "Complete UX overhaul",
                                    "status": "ACTIVE",
                                    "min_continuations": 0,
                                }
                            ),
                        },
                    },
                },
                root,
            )
            self.assertEqual(downgrade["decision"], "deny")
            self.assertIn("min_continuations", downgrade["reason"])

            # 4. Even after coverage is complete, writing DONE is denied until 2 durable min_cont passes run
            (loop_dir / "coverage.json").write_text(
                json.dumps(
                    {
                        "loop_id": "ux-loop",
                        "complete": True,
                        "fronts": {"rail": {"status": "VERIFIED_SOUND"}},
                    }
                ),
                encoding="utf-8",
            )
            before_passes = _invoke(
                "PreToolUse",
                {
                    "conversationId": "conv-owner-1",
                    "toolCall": {
                        "name": "edit_file",
                        "args": {
                            "Path": str(loop_dir / "loop.json"),
                            "Target": '"status": "ACTIVE"',
                            "Replacement": '"status": "DONE"',
                        },
                    },
                },
                root,
            )
            self.assertEqual(before_passes["decision"], "deny")
            self.assertIn("0/2 required", before_passes["reason"])

            # After 2 durable min_cont passes for ux-loop are recorded, DONE is allowed
            row = json.dumps(
                {
                    "event": "Stop",
                    "decision": "continue",
                    "phase": "min_cont",
                    "loop_id": "ux-loop",
                    "reason": "deep-exploration minimum not yet met",
                }
            )
            (loop_dir / "hook_events.jsonl").write_text(f"{row}\n{row}\n", encoding="utf-8")
            after_passes = _invoke(
                "PreToolUse",
                {
                    "conversationId": "conv-owner-1",
                    "toolCall": {
                        "name": "edit_file",
                        "args": {
                            "Path": str(loop_dir / "loop.json"),
                            "Target": '"status": "ACTIVE"',
                            "Replacement": '"status": "DONE"',
                        },
                    },
                },
                root,
            )
            self.assertEqual(after_passes, {"decision": "allow"})


if __name__ == "__main__":
    unittest.main()
