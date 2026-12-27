# ruff: noqa: E402
"""Release metadata must agree with the shipped version and install surface."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import check_version


class ReleaseMetadataTests(unittest.TestCase):
    def test_all_surfaces_declare_one_version(self):
        versions = check_version.declared_versions()
        self.assertEqual(set(versions.values()), {versions["pyproject.toml"]})
        self.assertTrue(all(versions.values()), versions)

    def test_tag_matches_declared_version(self):
        version = check_version.declared_versions()["pyproject.toml"]
        self.assertEqual(check_version.main(["--tag", f"v{version}"]), 0)
        self.assertEqual(check_version.main(["--tag", "v9.9.9"]), 1)

    def test_install_examples_use_an_existing_release(self):
        version = check_version.declared_versions()["pyproject.toml"]
        for document in ("README.md", "docs/INSTALLATION.md", "docs/QUICKSTART.md"):
            text = (ROOT / document).read_text(encoding="utf-8")
            self.assertNotIn("seismael/openharness@v1", text, document)
            self.assertIn(f"seismael/openharness@v{version}", text, document)


if __name__ == "__main__":
    unittest.main()
