import re
import unittest
from math import isfinite

from tests.helpers import RESULTS, read_csv

CORE_COLUMNS = [
    "profile",
    "mode",
    "rep",
    "objects",
    "bytes",
    "p50_ms",
    "p95_ms",
    "kf_p50_ms",
    "kf_p95_ms",
    "sub_rc",
    "dir",
]
ALTERNATE_SCHEMA_FILES = {
    "summary_e2e_netem_n10.csv",
    "summary_moq_netem_direct_n10.csv",
    "summary_moq_netem_relay_n10.csv",
    "summary_e2e_1080p2M_n5.csv",
    "summary_e2e_1080p4M_n5.csv",
    "summary_e2e_1080p2M_multisub_n3.csv",
}


class TestSummaryCsvContract(unittest.TestCase):
    def assert_coverage(self, name, profiles, modes, reps):
        _, rows = read_csv(name)
        self.assertEqual({r["profile"] for r in rows}, set(profiles), name)
        self.assertEqual({r["mode"] for r in rows}, set(modes), name)
        for profile in profiles:
            for mode in modes:
                group = [r for r in rows if r["profile"] == profile and r["mode"] == mode]
                self.assertEqual(len(group), reps, f"{name} {profile}/{mode}")
                self.assertEqual(len({r["rep"] for r in group}), reps, f"{name} {profile}/{mode}")

    def test_core_summary_csvs_have_documented_columns_and_valid_rows(self):
        files = sorted(
            p for p in RESULTS.glob("summary_*.csv") if p.name not in ALTERNATE_SCHEMA_FILES
        )
        self.assertTrue(files)
        for path in files:
            with self.subTest(file=path.name):
                fields, rows = read_csv(path.name)
                self.assertTrue(set(CORE_COLUMNS).issubset(fields), path.name)
                self.assertGreater(len(rows), 0, path.name)
                for row in rows:
                    self.assertGreaterEqual(int(row["rep"]), 0)
                    self.assertEqual(int(row["sub_rc"]), 0)
                    for field in ["objects", "bytes", "p50_ms", "p95_ms", "kf_p50_ms", "kf_p95_ms"]:
                        value = float(row[field])
                        self.assertTrue(isfinite(value), f"{path.name}: {field}")
                    self.assertGreaterEqual(float(row["objects"]), 0)
                    self.assertGreaterEqual(float(row["bytes"]), 0)
                    self.assertLessEqual(float(row["p50_ms"]), float(row["p95_ms"]))
                    self.assertLessEqual(float(row["kf_p50_ms"]), float(row["kf_p95_ms"]))

    def test_final_n20_matrix_coverage(self):
        self.assert_coverage(
            "summary_final_n20.csv",
            profiles=["loss10", "loss20", "bw1"],
            modes=["fifo", "keyframe"],
            reps=20,
        )

    def test_sweep_ablation_and_sensitivity_coverage(self):
        _, sweep = read_csv("summary_sweep_ttl_loss10.csv")
        sweep_modes = {r["mode"] for r in sweep}
        self.assertIn("fifo", sweep_modes)
        ttl_modes = sweep_modes - {"fifo"}
        self.assertEqual(len(ttl_modes), 6)
        ttls = {re.search(r"(\d+)$", mode).group(1) for mode in ttl_modes}
        self.assertEqual(ttls, {"1000", "1500", "2000", "2500", "3000", "5000"})
        for mode in sweep_modes:
            rows = [r for r in sweep if r["mode"] == mode]
            self.assertEqual(len(rows), 20, mode)
            self.assertEqual(len({r["rep"] for r in rows}), 20, mode)

        self.assert_coverage(
            "summary_ablation_loss10.csv",
            profiles=["loss10"],
            modes=["fifo", "prio", "ttl", "keyframe500", "keyframe2000"],
            reps=20,
        )

        _, sensitivity = read_csv("summary_sensitivity_loss20.csv")
        modes = {r["mode"] for r in sensitivity}
        self.assertEqual(len(modes), 5)
        self.assertIn("fifo", modes)
        self.assertTrue(any("ttl1000" in m and "prio" not in m for m in modes))
        self.assertTrue(any("ttl2000" in m for m in modes))
        self.assertTrue(any("ttl3000" in m for m in modes))
        self.assertTrue(any("prio64" in m and "ttl1000" in m for m in modes))
        for mode in modes:
            self.assertEqual(len([r for r in sensitivity if r["mode"] == mode]), 20, mode)

    def test_relay_patched_coverage(self):
        self.assert_coverage(
            "summary_relay_patched_n20.csv",
            profiles=["loss10", "loss20"],
            modes=["fifo", "keyframe"],
            reps=20,
        )
        self.assert_coverage(
            "summary_relay_patched_n50.csv",
            profiles=["loss10", "loss20"],
            modes=["fifo", "keyframe"],
            reps=50,
        )

    def test_uniform_and_adaptive_baseline_coverage(self):
        self.assert_coverage(
            "summary_uniform_baseline_n20.csv",
            profiles=["loss10", "loss20"],
            modes=["fifo", "keyframe2000", "uniform2000"],
            reps=20,
        )
        self.assert_coverage(
            "summary_adaptive_ttl_n20.csv",
            profiles=["loss10", "loss20"],
            modes=["fifo", "keyframe2000", "adaptive"],
            reps=20,
        )

    def test_1080p_sequence_batches_coverage(self):
        for name in [
            "summary_seq_aspen_2M.csv",
            "summary_seq_aspen_4M.csv",
            "summary_seq_aspen_8M.csv",
        ]:
            self.assert_coverage(
                name,
                profiles=["loss10", "bw2"],
                modes=["fifo", "keyframe"],
                reps=10,
            )
        self.assert_coverage(
            "summary_seq_redkayak_4M.csv",
            profiles=["loss10"],
            modes=["fifo", "keyframe"],
            reps=10,
        )

    def test_real_1080p_ttl1k_archives_parse(self):
        for name in [
            "summary_seq_aspen_2M_ttl1k.csv",
            "summary_seq_aspen_4M_ttl1k.csv",
            "summary_seq_aspen_8M_ttl1k.csv",
        ]:
            self.assert_coverage(
                name,
                profiles=["loss10", "bw2"],
                modes=["ttl1000"],
                reps=10,
            )
        self.assert_coverage(
            "summary_seq_redkayak_4M_ttl1k.csv",
            profiles=["loss10"],
            modes=["ttl1000"],
            reps=10,
        )

    def test_stock_relay_n20_coverage(self):
        _, rows = read_csv("compare_final_stock_n20.csv")
        self.assertEqual({r["profile"] for r in rows}, {"loss10", "loss20"})
        self.assertEqual({r["mode"] for r in rows}, {"fifo", "keyframe"})
        for profile in ["loss10", "loss20"]:
            for mode in ["fifo", "keyframe"]:
                group = [r for r in rows if r["profile"] == profile and r["mode"] == mode]
                self.assertEqual(len(group), 20)
                self.assertEqual(len({r["rep"] for r in group}), 20)

    def test_1080p_n20_batches_coverage(self):
        for name in [
            "summary_seq_aspen_2M_ttl1k_n20.csv",
            "summary_seq_aspen_4M_ttl1k_n20.csv",
            "summary_seq_aspen_8M_ttl1k_n20.csv",
        ]:
            self.assert_coverage(
                name,
                profiles=["loss10", "bw2"],
                modes=["fifo", "ttl1000"],
                reps=20,
            )
        self.assert_coverage(
            "summary_seq_redkayak_4M_ttl1k_n20.csv",
            profiles=["loss10"],
            modes=["fifo", "ttl1000"],
            reps=20,
        )

    def test_dropcap_batches_coverage(self):
        self.assert_coverage(
            "summary_dropcap_640_n20.csv",
            profiles=["loss10", "loss20"],
            modes=["fifo", "keyframe2000", "adaptive", "adaptive_cap50"],
            reps=20,
        )
        self.assert_coverage(
            "summary_dropcap_aspen2M_loss10_n10.csv",
            profiles=["loss10"],
            modes=["fifo", "ttl1000", "ttl2000", "ttl2000_cap30",
                   "ttl2000_cap50", "adaptive_cap50"],
            reps=10,
        )
        self.assert_coverage(
            "summary_dropcap_aspen2M_loss10_n20.csv",
            profiles=["loss10"],
            modes=["fifo", "ttl1000", "ttl2000", "adaptive", "adaptive_cap50"],
            reps=20,
        )

    def test_congestion_control_batches_coverage(self):
        modes640 = ["fifo_bbr", "keyframe_bbr", "fifo_c4", "keyframe_c4",
                    "keyframe_cubic"]
        self.assert_coverage(
            "summary_cc_640_n20.csv",
            profiles=["loss10", "loss20", "bw1"],
            modes=modes640,
            reps=20,
        )
        modes1080 = ["fifo_bbr", "keyframe_bbr", "fifo_c4",
                     "keyframe_c4_ttl1k", "keyframe_c4_ttl2k"]
        self.assert_coverage(
            "summary_cc_aspen2M_1080p_n10.csv",
            profiles=["loss10", "bw2"],
            modes=modes1080,
            reps=10,
        )
        self.assert_coverage(
            "summary_cc_aspen2M_1080p_n20.csv",
            profiles=["loss10"],
            modes=modes1080,
            reps=20,
        )

    def test_multisub_batches_coverage(self):
        self.assert_coverage(
            "summary_multisub_loss10_bw1.csv",
            profiles=["loss10", "bw1"],
            modes=["fifo", "keyframe"],
            reps=10,
        )
        self.assert_coverage(
            "summary_multisub_loss10_loss20.csv",
            profiles=["loss10", "loss20"],
            modes=["fifo", "keyframe"],
            reps=10,
        )

    def test_compare_files_coverage(self):
        expected = {
            "compare_bw1_ttl2000.csv": 8,
            "compare_final_loss10.csv": 8,
            "compare_final_loss20.csv": 5,
        }
        for name, reps in expected.items():
            with self.subTest(file=name):
                _, rows = read_csv(name)
                self.assertEqual({r["mode"] for r in rows}, {"fifo", "keyframe"})
                for mode in ["fifo", "keyframe"]:
                    group = [r for r in rows if r["mode"] == mode]
                    self.assertEqual(len(group), reps)
                    self.assertEqual(len({r["rep"] for r in group}), reps)

    def test_kernel_netem_moq_coverage(self):
        columns = [
            "profile",
            "mode",
            "rep",
            "p50_ms",
            "p95_ms",
            "kf_p50_ms",
            "kf_p95_ms",
            "psnr_t",
            "eff_fps",
            "freeze",
        ]
        expected_modes = {
            "summary_moq_netem_direct_n10.csv": ["direct_fifo", "direct_keyframe"],
            "summary_moq_netem_relay_n10.csv": ["relay_fifo", "relay_keyframe"],
        }
        for name, modes in expected_modes.items():
            with self.subTest(file=name):
                fields, rows = read_csv(name)
                self.assertTrue(set(columns).issubset(fields))
                self.assertEqual({r["profile"] for r in rows}, {"loss10", "loss20", "bw1"})
                self.assertEqual({r["mode"] for r in rows}, set(modes))
                for profile in ["loss10", "loss20", "bw1"]:
                    for mode in modes:
                        group = [r for r in rows if r["profile"] == profile and r["mode"] == mode]
                        self.assertEqual(len(group), 10, f"{name} {profile}/{mode}")
                        self.assertEqual(len({r["rep"] for r in group}), 10)
                for row in rows:
                    self.assertLessEqual(float(row["p50_ms"]), float(row["p95_ms"]))
                    self.assertLessEqual(float(row["kf_p50_ms"]), float(row["kf_p95_ms"]))

    def test_e2e_netem_baseline_coverage(self):
        fields, rows = read_csv("summary_e2e_netem_n10.csv")
        for column in ["profile", "scheme", "rep", "p50_ms", "p95_ms", "wall_fps", "fit_fps", "freeze", "psnr_t"]:
            self.assertIn(column, fields)
        self.assertEqual({r["profile"] for r in rows}, {"loss10", "loss20", "bw1"})
        self.assertEqual({r["scheme"] for r in rows}, {"hls", "webrtc"})
        for profile in ["loss10", "loss20", "bw1"]:
            for scheme in ["hls", "webrtc"]:
                group = [r for r in rows if r["profile"] == profile and r["scheme"] == scheme]
                self.assertEqual(len(group), 10, f"{profile}/{scheme}")
                self.assertEqual(len({r["rep"] for r in group}), 10)
        for row in rows:
            self.assertLessEqual(float(row["p50_ms"]), float(row["p95_ms"]))

    def test_e2e_1080p_and_multisub_coverage(self):
        cases = {
            "summary_e2e_1080p2M_n5.csv": (["loss10", "bw2"], 5),
            "summary_e2e_1080p4M_n5.csv": (["loss10", "bw2"], 5),
            "summary_e2e_1080p2M_multisub_n3.csv": (["loss10", "bw1"], 3),
        }
        for name, (profiles, reps) in cases.items():
            with self.subTest(file=name):
                fields, rows = read_csv(name)
                for column in ["profile", "scheme", "rep", "p50_ms", "p95_ms",
                               "fit_fps", "freeze", "psnr_t"]:
                    self.assertIn(column, fields)
                self.assertEqual({r["profile"] for r in rows}, set(profiles))
                self.assertEqual({r["scheme"] for r in rows}, {"hls", "webrtc"})
                for profile in profiles:
                    for scheme in ["hls", "webrtc"]:
                        group = [r for r in rows if r["profile"] == profile and r["scheme"] == scheme]
                        self.assertEqual(len(group), reps, f"{name} {profile}/{scheme}")
                        self.assertEqual(len({r["rep"] for r in group}), reps)
                for row in rows:
                    self.assertLessEqual(float(row["p50_ms"]), float(row["p95_ms"]))


class TestPsnrSummaryContract(unittest.TestCase):
    PSNR_COLUMNS = [
        "tag",
        "group",
        "n",
        "eff_fps",
        "eff_fps_sd",
        "freeze",
        "freeze_sd",
        "psnr_t",
        "psnr_t_sd",
        "ssim_t",
        "ssim_t_sd",
        "psnr_freeze",
    ]

    def assert_psnr_groups(self, name, expected_tag_groups):
        fields, rows = read_csv(name)
        self.assertTrue(set(self.PSNR_COLUMNS).issubset(fields), name)
        for tag, groups in expected_tag_groups.items():
            for group in groups:
                match = [r for r in rows if r["tag"] == tag and r["group"] == group]
                self.assertEqual(len(match), 1, f"{name}: {tag}/{group}")
                self.assertGreater(int(match[0]["n"]), 0)
                self.assertTrue(isfinite(float(match[0]["psnr_t"])))

    def test_main_psnr_summary_coverage(self):
        self.assert_psnr_groups(
            "psnr_summary.csv",
            {
                "final_n20": [
                    "loss10_fifo",
                    "loss10_keyframe",
                    "loss20_fifo",
                    "loss20_keyframe",
                    "bw1_fifo",
                    "bw1_keyframe",
                ]
            },
        )
        _, rows = read_csv("psnr_summary.csv")
        for row in rows:
            if row["tag"] == "final_n20":
                self.assertEqual(int(row["n"]), 20)

    def test_relay_patched_psnr_summary_coverage(self):
        self.assert_psnr_groups(
            "psnr_summary_relay_patched.csv",
            {
                "relay_patched_n20": [
                    "loss10_fifo",
                    "loss10_keyframe",
                    "loss20_fifo",
                    "loss20_keyframe",
                ]
            },
        )

    def test_extra_psnr_summary_coverage(self):
        self.assert_psnr_groups(
            "psnr_summary_extra.csv",
            {
                "relay_patched_n50": ["loss10_fifo", "loss10_keyframe", "loss20_fifo", "loss20_keyframe"],
                "uniform_baseline_n20": [
                    "loss10_fifo",
                    "loss10_keyframe2000",
                    "loss10_uniform2000",
                    "loss20_fifo",
                    "loss20_keyframe2000",
                    "loss20_uniform2000",
                ],
                "adaptive_ttl_n20": [
                    "loss10_adaptive",
                    "loss10_fifo",
                    "loss10_keyframe2000",
                    "loss20_adaptive",
                    "loss20_fifo",
                    "loss20_keyframe2000",
                ],
                "seq_aspen_2M": ["loss10_fifo", "loss10_keyframe", "bw2_fifo", "bw2_keyframe"],
                "seq_aspen_4M": ["loss10_fifo", "loss10_keyframe", "bw2_fifo", "bw2_keyframe"],
                "seq_aspen_8M": ["loss10_fifo", "loss10_keyframe", "bw2_fifo", "bw2_keyframe"],
                "seq_redkayak_4M": ["loss10_fifo", "loss10_keyframe"],
                "multisub_loss10_bw1": [
                    "loss10_fifo",
                    "loss10_keyframe",
                    "bw1_fifo",
                    "bw1_keyframe",
                ],
                "multisub_loss10_loss20": [
                    "loss10_fifo",
                    "loss10_keyframe",
                    "loss20_fifo",
                    "loss20_keyframe",
                ],
                "dropcap_640_n20": [
                    "loss10_fifo",
                    "loss10_keyframe2000",
                    "loss10_adaptive",
                    "loss10_adaptive_cap50",
                    "loss20_fifo",
                    "loss20_keyframe2000",
                    "loss20_adaptive",
                    "loss20_adaptive_cap50",
                ],
                "dropcap_aspen2M_loss10_n10": [
                    "loss10_fifo",
                    "loss10_ttl1000",
                    "loss10_ttl2000",
                    "loss10_ttl2000_cap30",
                    "loss10_ttl2000_cap50",
                    "loss10_adaptive_cap50",
                ],
                "dropcap_aspen2M_loss10_n20": [
                    "loss10_fifo",
                    "loss10_ttl1000",
                    "loss10_ttl2000",
                    "loss10_adaptive",
                    "loss10_adaptive_cap50",
                ],
                "seq_aspen_2M_ttl1k_n20": [
                    "loss10_fifo", "loss10_ttl1000", "bw2_fifo", "bw2_ttl1000",
                ],
                "seq_aspen_4M_ttl1k_n20": [
                    "loss10_fifo", "loss10_ttl1000", "bw2_fifo", "bw2_ttl1000",
                ],
                "seq_aspen_8M_ttl1k_n20": [
                    "loss10_fifo", "loss10_ttl1000", "bw2_fifo", "bw2_ttl1000",
                ],
                "seq_redkayak_4M_ttl1k_n20": ["loss10_fifo", "loss10_ttl1000"],
                "cc_640_n20": [
                    f"{p}_{m}" for p in ["loss10", "loss20", "bw1"]
                    for m in ["fifo_bbr", "keyframe_bbr", "fifo_c4", "keyframe_c4", "keyframe_cubic"]
                ],
                "cc_aspen2M_1080p_n10": [
                    f"{p}_{m}" for p in ["loss10", "bw2"]
                    for m in ["fifo_bbr", "keyframe_bbr", "fifo_c4", "keyframe_c4_ttl1k", "keyframe_c4_ttl2k"]
                ],
                "cc_aspen2M_1080p_n20": [
                    "loss10_fifo_bbr", "loss10_keyframe_bbr", "loss10_fifo_c4",
                    "loss10_keyframe_c4_ttl1k", "loss10_keyframe_c4_ttl2k",
                ],
            },
        )
