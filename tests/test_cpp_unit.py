import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "testbed" / "cpp"
SRC = CPP / "tests" / "test_kf_common.cpp"


class TestCppUnit(unittest.TestCase):
    def test_cmake_registers_native_test(self):
        cmake = (CPP / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("include(CTest)", cmake)
        self.assertIn("test_kf_common", cmake)
        self.assertIn("add_test(NAME kf_common COMMAND test_kf_common)", cmake)
        self.assertIn("add_test(NAME kf_scheduling COMMAND test_kf_scheduling)", cmake)
        self.assertIn("add_test(NAME kf_reassembly COMMAND test_kf_reassembly)", cmake)
        self.assertIn("add_test(NAME wire_ttl COMMAND test_wire_ttl)", cmake)
        self.assertIn("add_test(NAME wire_ttl_serialization COMMAND test_wire_ttl_serialization)", cmake)
        self.assertIn("add_test(NAME laps_wire_ttl_integration COMMAND test_laps_wire_ttl_integration)", cmake)
        self.assertIn("add_test(NAME priority_integration COMMAND test_priority_integration)", cmake)
        self.assertTrue(SRC.is_file())

    def test_compile_and_run_native_tests(self):
        gxx = shutil.which("g++")
        if gxx is None and os.name == "nt":
            candidate = Path("C:/msys64/ucrt64/bin/g++.exe")
            if candidate.is_file():
                gxx = str(candidate)
        if gxx is None:
            self.skipTest("g++ not available")
        tests = ["test_kf_common", "test_kf_scheduling", "test_kf_reassembly"]
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ.copy()
            env["PATH"] = str(Path(gxx).parent) + os.pathsep + env.get("PATH", "")
            for name in tests:
                src = CPP / "tests" / (name + ".cpp")
                self.assertTrue(src.is_file(), str(src))
                out = Path(tmp) / (name + (".exe" if os.name == "nt" else ""))
                cp = subprocess.run(
                    [gxx, "-std=c++20", "-I", str(CPP), str(src), "-o", str(out)],
                    capture_output=True, text=True,
                )
                self.assertEqual(cp.returncode, 0, cp.stderr)
                run = subprocess.run([str(out)], capture_output=True, text=True, env=env)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertIn(name + ": OK", run.stdout)


if __name__ == "__main__":
    unittest.main()
