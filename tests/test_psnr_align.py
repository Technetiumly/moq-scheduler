import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "psnr_align", ROOT / "testbed" / "analysis" / "psnr_align.py"
)
psnr_align = importlib.util.module_from_spec(spec)
spec.loader.exec_module(psnr_align)


class TestTimelineUnwrap(unittest.TestCase):
    def test_monotonic_matches(self):
        u = psnr_align.unwrap_timeline([0, 1, 2, 3, 5], 570)
        self.assertEqual(u, [0, 1, 2, 3, 5])

    def test_small_backward_noise_does_not_wrap_a_clip(self):
        u = psnr_align.unwrap_timeline([42, 41, 42, 41, 42], 570)
        self.assertEqual(u, [42, 41, 42, 41, 42])

    def test_large_forward_step_is_preserved(self):
        u = psnr_align.unwrap_timeline([0, 100, 200], 570)
        self.assertEqual(u, [0, 100, 200])

    def test_clip_loop_wrap_stays_monotonic(self):
        u = psnr_align.unwrap_timeline([568, 569, 0, 1], 570)
        self.assertEqual(u, [568, 569, 570, 571])

    def test_noisy_oscillation_stays_bounded(self):
        match = [42, 41] * 200
        u = psnr_align.unwrap_timeline(match, 570)
        self.assertLessEqual(max(u) - min(u), 2)

    def test_decode_and_timeline_guards_present(self):
        src = (ROOT / "testbed" / "analysis" / "psnr_align.py").read_text(encoding="utf-8")
        self.assertIn("decode_anomaly", src)
        self.assertIn("timeline_drift", src)
        self.assertIn("-frames:v", src)


if __name__ == "__main__":
    unittest.main()
