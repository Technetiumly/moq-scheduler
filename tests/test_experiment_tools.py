import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "testbed" / "cpp"


class TestExperimentTools(unittest.TestCase):
    def test_patch_files_exist(self):
        for name in ["libquicr-priority-hybrid-ttl.patch", "laps-wire-ttl.patch",
                     "moq-shaper-ge-loss.patch"]:
            path = CPP / "patches" / name
            self.assertTrue(path.is_file() and path.stat().st_size > 0, name)

    def test_shaper_ge_loss_patch_present(self):
        patch = (CPP / "patches" / "moq-shaper-ge-loss.patch").read_text(encoding="utf-8")
        self.assertIn("loss_burst", patch)
        self.assertIn("ge_bad", patch)

    def test_multiflow_runner_present(self):
        src = (CPP / "server_multiflow_matrix.py").read_text(encoding="utf-8")
        for token in ["netem", "bw25", "kf_publisher", "kf_subscriber"]:
            self.assertIn(token, src)


if __name__ == "__main__":
    unittest.main()
