import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_help(relative_path):
    return subprocess.run(
        [sys.executable, str(ROOT / relative_path), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


class TestCliContract(unittest.TestCase):
    def test_server_matrix_exposes_readme_flags(self):
        proc = run_help("testbed/cpp/server_matrix.py")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        help_text = proc.stdout + proc.stderr
        for flag in ["--profiles", "--modes", "--reps", "--dur", "--lanes", "--extra", "--tag"]:
            self.assertIn(flag, help_text)

    def test_documented_entrypoints_show_help(self):
        entrypoints = [
            "testbed/cpp/server_relay_matrix.py",
            "testbed/cpp/server_multisub_matrix.py",
            "testbed/analysis/make_figures.py",
            "testbed/e2e/run_e2e_matrix.py",
            "testbed/e2e/run_e2e_multisub.py",
            "testbed/e2e/run_moq_netem.py",
            "testbed/e2e/analyze_e2e.py",
            "testbed/e2e/analyze_moq_netem.py",
        ]
        for entry in entrypoints:
            with self.subTest(entry=entry):
                proc = run_help(entry)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("usage:", (proc.stdout + proc.stderr).lower())
