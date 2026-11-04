"""In-process coverage for the repository tooling that gates releases."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import check_release
import install_harness
import install_skill

ROOT = Path(__file__).resolve().parent.parent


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


class InstallHarnessTests(unittest.TestCase):
    def test_deploy_then_check_is_clean(self):
        with tempfile.TemporaryDirectory(prefix="ohp_home_") as temporary:
            home = Path(temporary) / "home"
            project = Path(temporary) / "project"
            self.assertEqual(install_harness.deploy(home, project), [])
            self.assertEqual(install_harness.deploy(home, project, check=True), [])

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


class CheckReleaseTests(unittest.TestCase):
    def test_flat_string_parses_quoted_and_plain_values(self):
        self.assertEqual(check_release.flat_string('"quoted"'), "quoted")
        self.assertEqual(check_release.flat_string("'single'"), "single")
        self.assertEqual(check_release.flat_string("plain text"), "plain text")
        with self.assertRaises(ValueError):
            check_release.flat_string("{not a string}")

    def test_repository_release_surface_is_clean(self):
        self.assertEqual(check_release.main(), 0)


if __name__ == "__main__":
    unittest.main()
