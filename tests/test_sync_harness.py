"""End-to-end unit tests for tools/sync_harness.py in an isolated home directory."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYNC_TOOL = ROOT / "tools" / "sync_harness.py"


class SyncHarnessTests(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(SYNC_TOOL), *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_apply_and_check_zero_drift_preserving_unmanaged_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "home"
            # Pre-seed unmanaged skill and existing Antigravity config.json settings
            unmanaged = fake_home / ".agents" / "skills" / "custom-external"
            unmanaged.mkdir(parents=True)
            (unmanaged / "SKILL.md").write_text("---\nname: custom-external\ndescription: x\n---\n")

            cfg_dir = fake_home / ".gemini" / "config"
            cfg_dir.mkdir(parents=True)
            (cfg_dir / "config.json").write_text(
                json.dumps(
                    {
                        "plugins": {"swarm": {"enabled": True}},
                        "userSettings": {"permissionPreset": "AGENT_PERMISSION_PRESET_TURBO"},
                    }
                ),
                encoding="utf-8",
            )
            (fake_home / ".config" / "opencode").mkdir(parents=True)

            # Check fails before apply
            pre = self._run("--check", "--home", str(fake_home))
            self.assertEqual(pre.returncode, 1)

            # Apply succeeds and preserves unmanaged skills + userSettings
            applied = self._run("--apply", "--home", str(fake_home))
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertTrue((unmanaged / "SKILL.md").is_file())
            self.assertTrue(
                (fake_home / ".agents" / "skills" / "loop" / "scripts" / "stop_guard.py").is_file()
            )
            self.assertTrue(
                (
                    fake_home / ".gemini" / "config" / "plugins" / "openharness" / "hooks.json"
                ).is_file()
            )
            self.assertTrue((fake_home / ".gemini" / "GEMINI.md").is_file())
            self.assertTrue((fake_home / ".agents" / "PROTOCOL.md").is_file())
            self.assertTrue((fake_home / ".config" / "opencode" / "AGENTS.md").is_file())

            cfg = json.loads((cfg_dir / "config.json").read_text(encoding="utf-8"))
            self.assertTrue(cfg["plugins"]["swarm"]["enabled"])
            self.assertTrue(cfg["plugins"]["openharness"]["enabled"])
            self.assertEqual(
                cfg["userSettings"]["permissionPreset"], "AGENT_PERMISSION_PRESET_TURBO"
            )

            cli_cfg = json.loads(
                (fake_home / ".gemini" / "antigravity-cli" / "settings.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(cli_cfg["model"], "Orchestrator (Carbon)")
            self.assertEqual(cli_cfg["orchestrator"]["planner"], "Gemini Carbon (Medium)")
            self.assertEqual(cli_cfg["orchestrator"]["executor"], "Gemini Helium (Medium)")

            # Check passes with zero drift
            chk = self._run("--check", "--home", str(fake_home))
            self.assertEqual(chk.returncode, 0, chk.stderr)

            # Mutating one deployed file triggers drift detection, and --apply heals it
            (fake_home / ".gemini" / "GEMINI.md").write_text("drifted\n", encoding="utf-8")
            drifted = self._run("--check", "--home", str(fake_home))
            self.assertEqual(drifted.returncode, 1)

            healed = self._run("--apply", "--home", str(fake_home))
            self.assertEqual(healed.returncode, 0, healed.stderr)
            self.assertEqual(self._run("--check", "--home", str(fake_home)).returncode, 0)


if __name__ == "__main__":
    unittest.main()
