"""An executed case receipt must be byte-identical for unchanged inputs."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "loop" / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "harness"


def invoke(argv: list[str], workdir: Path) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(SCRIPTS), environment.get("PYTHONPATH", "")])
    )
    return subprocess.run(
        [sys.executable, "-B", *argv],
        cwd=str(workdir),
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )


class CaseDeterminismTests(unittest.TestCase):
    def test_executed_case_receipt_is_byte_identical(self):
        outputs = []
        for _ in range(2):
            completed = invoke(
                [
                    "-m",
                    "openharness",
                    "cases",
                    "--cases",
                    "cases-exec.json",
                    "--workdir",
                    ".",
                ],
                FIXTURE,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertNotIn("Traceback (most recent call last)", completed.stderr)
            outputs.append(completed.stdout)
        self.assertEqual(outputs[0], outputs[1])
        self.assertNotIn('"ms"', outputs[0])

    def test_receipt_is_written_atomically(self):
        with tempfile.TemporaryDirectory(prefix="ohp_cases_") as temporary:
            receipt = Path(temporary) / "nested" / "probe.receipt.json"
            completed = invoke(
                [
                    "-m",
                    "openharness",
                    "cases",
                    "--cases",
                    "cases-exec.json",
                    "--workdir",
                    ".",
                    "--receipt",
                    str(receipt),
                ],
                FIXTURE,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertTrue(receipt.is_file())


if __name__ == "__main__":
    unittest.main()
