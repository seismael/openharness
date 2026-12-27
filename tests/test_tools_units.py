# ruff: noqa: E402
"""In-process coverage for the repository tooling that gates releases."""

from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import check_release
import install_harness
import install_skill


class InstallSkillTests(unittest.TestCase):
    def test_check_mode_writes_nothing(self):
        with tempfile.TemporaryDirectory(prefix="ohp_skill_") as temporary:
            destination = Path(temporary) / "loop"
            self.assertEqual(
                install_skill.main(["--skill", "loop", "--to", str(destination), "--check"]),
                0,
            )
            self.assertFalse(destination.exists())

    def test_existing_destination_is_refused(self):
        with tempfile.TemporaryDirectory(prefix="ohp_skill_") as temporary:
            destination = Path(temporary) / "loop"
            destination.mkdir()
            self.assertEqual(
                install_skill.main(["--skill", "loop", "--to", str(destination)]),
                1,
            )

    def test_invalid_name_is_refused(self):
        with tempfile.TemporaryDirectory(prefix="ohp_skill_") as temporary:
            self.assertEqual(
                install_skill.main(["--skill", "Loop!", "--to", str(Path(temporary) / "x")]),
                1,
            )

    def test_install_all_skills_to_host(self):
        with tempfile.TemporaryDirectory(prefix="ohp_host_") as temporary:
            home = Path(temporary) / "home"
            project = Path(temporary) / "project"
            rc = install_skill.main(
                [
                    "--all",
                    "--host",
                    "agy",
                    "--home",
                    str(home),
                    "--project",
                    str(project),
                ]
            )
            self.assertEqual(rc, 0)
            skills_dir = home / ".gemini" / "antigravity-cli" / "skills"
            for skill in ("loop", "audit", "characterize", "enhance", "knowledge"):
                self.assertTrue((skills_dir / skill / "SKILL.md").is_file())


class InstallHarnessTests(unittest.TestCase):
    def test_deploy_then_check_is_clean(self):
        with tempfile.TemporaryDirectory(prefix="ohp_home_") as temporary:
            home = Path(temporary) / "home"
            project = Path(temporary) / "project"
            self.assertEqual(install_harness.deploy(home, project), [])
            self.assertEqual(install_harness.deploy(home, project, check=True), [])

    def test_deploy_host_agy_does_not_create_opencode_plugins(self):
        with tempfile.TemporaryDirectory(prefix="ohp_home_") as temporary:
            home = Path(temporary) / "home"
            project = Path(temporary) / "project"
            self.assertEqual(install_harness.deploy(home, project, host="agy"), [])
            self.assertTrue((project / "AGENTS.md").is_file())
            self.assertFalse((project / ".opencode").exists())
            self.assertFalse((home / ".config" / "opencode").exists())

    def test_modified_instruction_is_reported(self):
        with tempfile.TemporaryDirectory(prefix="ohp_home_") as temporary:
            home = Path(temporary) / "home"
            project = Path(temporary) / "project"
            install_harness.deploy(home, project)
            target = project / "AGENTS.md"
            target.write_text(
                target.read_text(encoding="utf-8").replace(
                    "Mutation Exactness Policy", "Changed Policy"
                ),
                encoding="utf-8",
            )
            problems = install_harness.deploy(home, project, check=True)
            self.assertTrue(any("managed block" in problem for problem in problems))

    def test_main_check_returns_zero_after_deploy(self):
        with tempfile.TemporaryDirectory(prefix="ohp_home_") as temporary:
            home = Path(temporary) / "home"
            project = Path(temporary) / "project"
            self.assertEqual(
                install_harness.main(["--home", str(home), "--project", str(project)]), 0
            )
            self.assertEqual(
                install_harness.main(["--home", str(home), "--project", str(project), "--check"]),
                0,
            )

    def test_deploy_all_hosts_and_legacy_migration(self):
        with tempfile.TemporaryDirectory(prefix="ohp_hosts_") as temporary:
            home = Path(temporary) / "home"
            project = Path(temporary) / "project"
            for host in ("claude", "codex", "generic", "all"):
                self.assertEqual(install_harness.deploy(home, project, host=host), [])
                self.assertEqual(install_harness.deploy(home, project, check=True, host=host), [])
            self.assertTrue((home / ".codex" / "AGENTS.md").is_file())
            self.assertTrue((project / "CLAUDE.md").is_file())
            self.assertTrue((project / "GEMINI.md").is_file())

            # Legacy marker migration + tail without leading newline preserved
            block = install_harness.managed_block()
            legacy = f"{install_harness.LEGACY_BEGIN}\nold\n{install_harness.END}TAIL"
            updated = install_harness.apply_managed_block(legacy, block)
            self.assertTrue(updated.endswith("TAIL"))
            self.assertIn(install_harness.BEGIN, updated)

    def test_install_skill_rejects_mutually_exclusive_flags(self):
        with tempfile.TemporaryDirectory(prefix="ohp_mut_") as temporary:
            self.assertNotEqual(
                install_skill.main(["--skill", "loop", "--all", "--to", temporary]), 0
            )
            self.assertNotEqual(
                install_skill.main(["--all", "--to", temporary, "--host", "agy"]), 0
            )


class CheckReleaseTests(unittest.TestCase):
    def test_flat_string_parses_quoted_and_plain_values(self):
        self.assertEqual(check_release.flat_string('"quoted"'), "quoted")
        self.assertEqual(check_release.flat_string("'single'"), "single")
        self.assertEqual(check_release.flat_string("plain text"), "plain text")
        with self.assertRaises(ValueError):
            check_release.flat_string("{not a string}")

    def test_repository_release_surface_is_clean(self):
        self.assertEqual(check_release.main(), 0)


class E2ECheckTests(unittest.TestCase):
    def test_importing_e2e_check_has_no_tempdir_side_effects(self):
        before = set(Path(tempfile.gettempdir()).glob("ohp_e2e_*"))
        importlib.import_module("e2e_check")

        after = set(Path(tempfile.gettempdir()).glob("ohp_e2e_*"))
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
