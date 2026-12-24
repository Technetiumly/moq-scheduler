import re
import unittest
from statistics import mean

from tests.helpers import metric_mean, mode_mean, psnr_row, read_csv, reduction


class TestDirectModeClaims(unittest.TestCase):
    def test_final_n20_latency_table_matches_readme(self):
        _, rows = read_csv("summary_final_n20.csv")
        expected = {
            ("loss10", "fifo"): {"objects": 301.5, "p50_ms": 1027.9, "p95_ms": 4264.5},
            ("loss10", "keyframe"): {
                "objects": 302.4,
                "p50_ms": 649.1,
                "p95_ms": 1930.8,
                "kf_p50_ms": 720.6,
                "kf_p95_ms": 1349.5,
            },
            ("loss20", "fifo"): {"objects": 76.2, "p50_ms": 2590.6, "p95_ms": 5357.5},
            ("loss20", "keyframe"): {
                "objects": 69.5,
                "p50_ms": 1208.5,
                "p95_ms": 4492.3,
                "kf_p50_ms": 3960.9,
                "kf_p95_ms": 6381.4,
            },
            ("bw1", "fifo"): {"objects": 173.9, "p50_ms": 2717.7, "p95_ms": 5061.8},
            ("bw1", "keyframe"): {
                "objects": 169.4,
                "p50_ms": 1080.8,
                "p95_ms": 2241.3,
                "kf_p50_ms": 1239.8,
                "kf_p95_ms": 1900.9,
            },
        }
        for (profile, mode), metrics in expected.items():
            for field, value in metrics.items():
                with self.subTest(profile=profile, mode=mode, field=field):
                    self.assertAlmostEqual(
                        metric_mean(rows, profile, mode, field), value, delta=0.06
                    )

    def test_final_n20_psnr_table_matches_readme(self):
        _, rows = read_csv("psnr_summary.csv")
        expected = {
            ("loss10", "fifo"): 83.56,
            ("loss10", "keyframe"): 78.28,
            ("loss20", "fifo"): 37.66,
            ("loss20", "keyframe"): 32.98,
            ("bw1", "fifo"): 57.09,
            ("bw1", "keyframe"): 53.98,
        }
        for (profile, mode), value in expected.items():
            with self.subTest(profile=profile, mode=mode):
                row = psnr_row(rows, "final_n20", f"{profile}_{mode}")
                self.assertAlmostEqual(float(row["psnr_t"]), value, delta=0.01)

    def test_keyframe_mode_reduces_latency_under_three_profiles(self):
        _, rows = read_csv("summary_final_n20.csv")
        p95_gains = {}
        for profile in ["loss10", "loss20", "bw1"]:
            with self.subTest(profile=profile):
                fifo_p50 = metric_mean(rows, profile, "fifo", "p50_ms")
                kf_p50 = metric_mean(rows, profile, "keyframe", "p50_ms")
                fifo_p95 = metric_mean(rows, profile, "fifo", "p95_ms")
                kf_p95 = metric_mean(rows, profile, "keyframe", "p95_ms")
                self.assertGreaterEqual(reduction(fifo_p50, kf_p50), 0.30)
                p95_gains[profile] = reduction(fifo_p95, kf_p95)
                self.assertGreaterEqual(p95_gains[profile], 0.15)
        for profile in ["loss10", "bw1"]:
            self.assertGreaterEqual(p95_gains[profile], 0.50)

    def test_ttl_sweep_p95_increases_with_ttl_and_low_ttls_beat_fifo(self):
        _, rows = read_csv("summary_sweep_ttl_loss10.csv")
        fifo_p95 = metric_mean(rows, "loss10", "fifo", "p95_ms")
        by_ttl = {}
        for mode in {r["mode"] for r in rows if r["mode"] != "fifo"}:
            ttl = int(re.search(r"(\d+)$", mode).group(1))
            by_ttl[ttl] = metric_mean(rows, "loss10", mode, "p95_ms")
        ttls = sorted(by_ttl)
        self.assertEqual(ttls, [1000, 1500, 2000, 2500, 3000, 5000])
        for ttl in ttls[:-1]:
            self.assertLess(by_ttl[ttl], fifo_p95)
        self.assertLess(by_ttl[ttls[-1]], 1.02 * fifo_p95)
        ordered = [by_ttl[ttl] for ttl in ttls]
        self.assertTrue(all(a < b for a, b in zip(ordered, ordered[1:])))

    def test_ablation_latency_gain_comes_mainly_from_ttl(self):
        _, rows = read_csv("summary_ablation_loss10.csv")
        fifo_p95 = metric_mean(rows, "loss10", "fifo", "p95_ms")
        prio_p95 = metric_mean(rows, "loss10", "prio", "p95_ms")
        ttl_p95 = metric_mean(rows, "loss10", "ttl", "p95_ms")
        kf500_p95 = metric_mean(rows, "loss10", "keyframe500", "p95_ms")
        kf2000_p95 = metric_mean(rows, "loss10", "keyframe2000", "p95_ms")
        self.assertGreaterEqual(prio_p95, 0.95 * fifo_p95)
        self.assertLess(ttl_p95, 0.5 * fifo_p95)
        self.assertLess(abs(kf500_p95 - ttl_p95) / ttl_p95, 0.05)
        self.assertLess(kf2000_p95, fifo_p95)

    def test_uniform_ttl_baseline_drops_keyframes_and_hurts_loss20(self):
        _, rows = read_csv("summary_uniform_baseline_n20.csv")
        uniform_kf_p95 = metric_mean(rows, "loss10", "uniform2000", "kf_p95_ms")
        aware_kf_p95 = metric_mean(rows, "loss10", "keyframe2000", "kf_p95_ms")
        self.assertAlmostEqual(uniform_kf_p95, 1945.9, delta=1.0)
        self.assertAlmostEqual(aware_kf_p95, 1296.6, delta=1.0)
        self.assertGreater(uniform_kf_p95, 1.4 * aware_kf_p95)

        uniform_objects = metric_mean(rows, "loss20", "uniform2000", "objects")
        aware_objects = metric_mean(rows, "loss20", "keyframe2000", "objects")
        self.assertLess(uniform_objects, aware_objects)

        _, psnr_rows = read_csv("psnr_summary_extra.csv")
        uniform_psnr = float(
            psnr_row(psnr_rows, "uniform_baseline_n20", "loss20_uniform2000")["psnr_t"]
        )
        aware_psnr = float(
            psnr_row(psnr_rows, "uniform_baseline_n20", "loss20_keyframe2000")["psnr_t"]
        )
        self.assertLess(uniform_psnr, aware_psnr)

    def test_adaptive_ttl_matches_readme(self):
        _, rows = read_csv("summary_adaptive_ttl_n20.csv")
        expected = {
            ("loss10", "p50_ms"): 558.4,
            ("loss10", "p95_ms"): 1431.7,
            ("loss20", "p50_ms"): 1094.0,
            ("loss20", "p95_ms"): 3389.0,
        }
        for (profile, field), value in expected.items():
            with self.subTest(profile=profile, field=field):
                self.assertAlmostEqual(
                    metric_mean(rows, profile, "adaptive", field), value, delta=0.06
                )
        _, psnr_rows = read_csv("psnr_summary_extra.csv")
        for profile, value in [("loss10", 75.25), ("loss20", 35.69)]:
            row = psnr_row(psnr_rows, "adaptive_ttl_n20", f"{profile}_adaptive")
            self.assertAlmostEqual(float(row["psnr_t"]), value, delta=0.01)


class TestRelayModeClaims(unittest.TestCase):
    def test_patched_relay_n20_reductions(self):
        _, rows = read_csv("summary_relay_patched_n20.csv")
        expected = {
            ("loss10", "p50_ms"): 0.42,
            ("loss10", "p95_ms"): 0.57,
            ("loss20", "p50_ms"): 0.57,
            ("loss20", "p95_ms"): 0.19,
        }
        for (profile, field), value in expected.items():
            with self.subTest(profile=profile, field=field):
                calc = reduction(
                    metric_mean(rows, profile, "fifo", field),
                    metric_mean(rows, profile, "keyframe", field),
                )
                self.assertAlmostEqual(calc, value, delta=0.01)

    def test_patched_relay_n50_replication(self):
        _, rows = read_csv("summary_relay_patched_n50.csv")
        for profile, value in [("loss10", 0.56), ("loss20", 0.17)]:
            with self.subTest(profile=profile):
                calc = reduction(
                    metric_mean(rows, profile, "fifo", "p95_ms"),
                    metric_mean(rows, profile, "keyframe", "p95_ms"),
                )
                self.assertAlmostEqual(calc, value, delta=0.01)

    def test_patched_relay_psnr_loss(self):
        _, rows = read_csv("psnr_summary_relay_patched.csv")
        for profile, loss in [("loss10", 4.58), ("loss20", 3.47)]:
            with self.subTest(profile=profile):
                fifo = float(
                    psnr_row(rows, "relay_patched_n20", f"{profile}_fifo")["psnr_t"]
                )
                keyframe = float(
                    psnr_row(rows, "relay_patched_n20", f"{profile}_keyframe")["psnr_t"]
                )
                self.assertAlmostEqual(fifo - keyframe, loss, delta=0.01)

    def test_stock_relay_loses_most_of_the_p95_gain(self):
        for name in ["compare_final_loss10.csv", "compare_final_loss20.csv"]:
            with self.subTest(file=name):
                _, rows = read_csv(name)
                gain = reduction(
                    mode_mean(rows, "fifo", "p95_ms"),
                    mode_mean(rows, "keyframe", "p95_ms"),
                )
                self.assertLess(gain, 0.10)

    def test_direct_bw1_small_sample_compare_holds_gain(self):
        _, rows = read_csv("compare_bw1_ttl2000.csv")
        gain = reduction(
            mode_mean(rows, "fifo", "p95_ms"),
            mode_mean(rows, "keyframe", "p95_ms"),
        )
        self.assertGreater(gain, 0.50)


class Test1080pAndMultisubClaims(unittest.TestCase):
    def test_1080p_latency_reductions_match_stated_ranges(self):
        files = [
            "summary_seq_aspen_2M.csv",
            "summary_seq_aspen_4M.csv",
            "summary_seq_aspen_8M.csv",
            "summary_seq_redkayak_4M.csv",
        ]
        checked = 0
        for name in files:
            _, rows = read_csv(name)
            for profile in {r["profile"] for r in rows}:
                with self.subTest(file=name, profile=profile):
                    p50_gain = reduction(
                        metric_mean(rows, profile, "fifo", "p50_ms"),
                        metric_mean(rows, profile, "keyframe", "p50_ms"),
                    )
                    p95_gain = reduction(
                        metric_mean(rows, profile, "fifo", "p95_ms"),
                        metric_mean(rows, profile, "keyframe", "p95_ms"),
                    )
                    self.assertGreaterEqual(p50_gain, 0.46)
                    self.assertLessEqual(p50_gain, 0.64)
                    self.assertGreaterEqual(p95_gain, 0.16)
                    self.assertLessEqual(p95_gain, 0.58)
                    checked += 1
        self.assertEqual(checked, 7)

    def test_1080p_psnr_range_and_aspen_2m_outlier(self):
        _, rows = read_csv("psnr_summary_extra.csv")
        tags = {
            "seq_aspen_2M": ["bw2", "loss10"],
            "seq_aspen_4M": ["bw2", "loss10"],
            "seq_aspen_8M": ["bw2", "loss10"],
            "seq_redkayak_4M": ["loss10"],
        }
        for tag, profiles in tags.items():
            for profile in profiles:
                fifo = float(psnr_row(rows, tag, f"{profile}_fifo")["psnr_t"])
                keyframe = float(psnr_row(rows, tag, f"{profile}_keyframe")["psnr_t"])
                delta = keyframe - fifo
                if tag == "seq_aspen_2M" and profile == "loss10":
                    self.assertAlmostEqual(fifo, 93.71, delta=0.01)
                    self.assertAlmostEqual(keyframe, 56.02, delta=0.01)
                    freeze_fifo = float(psnr_row(rows, tag, "loss10_fifo")["freeze"])
                    freeze_kf = float(psnr_row(rows, tag, "loss10_keyframe")["freeze"])
                    self.assertAlmostEqual(freeze_fifo, 0.068, delta=0.001)
                    self.assertAlmostEqual(freeze_kf, 0.503, delta=0.001)
                else:
                    self.assertGreaterEqual(delta, -5.69)
                    self.assertLessEqual(delta, 0.80)

    def test_multisub_both_receivers_improve_without_starvation(self):
        for name in ["summary_multisub_loss10_bw1.csv", "summary_multisub_loss10_loss20.csv"]:
            _, rows = read_csv(name)
            for profile in {r["profile"] for r in rows}:
                with self.subTest(file=name, profile=profile):
                    self.assertLess(
                        metric_mean(rows, profile, "keyframe", "p50_ms"),
                        metric_mean(rows, profile, "fifo", "p50_ms"),
                    )
                    self.assertLess(
                        metric_mean(rows, profile, "keyframe", "p95_ms"),
                        metric_mean(rows, profile, "fifo", "p95_ms"),
                    )
                    self.assertGreaterEqual(
                        metric_mean(rows, profile, "keyframe", "objects"),
                        0.90 * metric_mean(rows, profile, "fifo", "objects"),
                    )


    def test_stock_relay_n20_p95_gain_stays_small(self):
        _, rows = read_csv("compare_final_stock_n20.csv")
        for profile, p50_gain in [("loss10", 0.23), ("loss20", 0.27)]:
            with self.subTest(profile=profile):
                p50 = reduction(
                    metric_mean(rows, profile, "fifo", "p50_ms"),
                    metric_mean(rows, profile, "keyframe", "p50_ms"),
                )
                p95 = reduction(
                    metric_mean(rows, profile, "fifo", "p95_ms"),
                    metric_mean(rows, profile, "keyframe", "p95_ms"),
                )
                self.assertAlmostEqual(p50, p50_gain, delta=0.01)
                self.assertLess(p95, 0.10)

    def test_1080p_n20_latency_reductions(self):
        files = [
            "summary_seq_aspen_2M_ttl1k_n20.csv",
            "summary_seq_aspen_4M_ttl1k_n20.csv",
            "summary_seq_aspen_8M_ttl1k_n20.csv",
            "summary_seq_redkayak_4M_ttl1k_n20.csv",
        ]
        checked = 0
        for name in files:
            _, rows = read_csv(name)
            for profile in {r["profile"] for r in rows}:
                with self.subTest(file=name, profile=profile):
                    p50_gain = reduction(
                        metric_mean(rows, profile, "fifo", "p50_ms"),
                        metric_mean(rows, profile, "ttl1000", "p50_ms"),
                    )
                    p95_gain = reduction(
                        metric_mean(rows, profile, "fifo", "p95_ms"),
                        metric_mean(rows, profile, "ttl1000", "p95_ms"),
                    )
                    self.assertGreaterEqual(p50_gain, 0.55)
                    self.assertLessEqual(p50_gain, 0.80)
                    self.assertGreaterEqual(p95_gain, 0.35)
                    self.assertLessEqual(p95_gain, 0.80)
                    self.assertGreaterEqual(
                        metric_mean(rows, profile, "ttl1000", "objects"),
                        0.90 * metric_mean(rows, profile, "fifo", "objects"),
                    )
                    checked += 1
        self.assertEqual(checked, 7)

    def test_1080p_n20_psnr_rows(self):
        _, rows = read_csv("psnr_summary_extra.csv")
        expected = {
            ("seq_aspen_2M_ttl1k_n20", "loss10_ttl1000"): 80.96,
            ("seq_aspen_2M_ttl1k_n20", "bw2_ttl1000"): 93.73,
            ("seq_aspen_4M_ttl1k_n20", "loss10_ttl1000"): 49.74,
            ("seq_aspen_4M_ttl1k_n20", "bw2_ttl1000"): 55.09,
            ("seq_aspen_8M_ttl1k_n20", "loss10_ttl1000"): 28.84,
            ("seq_aspen_8M_ttl1k_n20", "bw2_ttl1000"): 32.17,
            ("seq_redkayak_4M_ttl1k_n20", "loss10_ttl1000"): 45.39,
        }
        for (tag, group), value in expected.items():
            with self.subTest(tag=tag, group=group):
                row = psnr_row(rows, tag, group)
                self.assertAlmostEqual(float(row["psnr_t"]), value, delta=0.05)


class TestDropCapClaims(unittest.TestCase):
    def test_640_dropcap_adaptive_best_latency_and_quality_tradeoff(self):
        _, rows = read_csv("summary_dropcap_640_n20.csv")
        for profile in ["loss10", "loss20"]:
            with self.subTest(profile=profile):
                adaptive_p50 = metric_mean(rows, profile, "adaptive", "p50_ms")
                adaptive_p95 = metric_mean(rows, profile, "adaptive", "p95_ms")
                self.assertLess(adaptive_p50, metric_mean(rows, profile, "keyframe2000", "p50_ms"))
                self.assertLess(adaptive_p95, metric_mean(rows, profile, "keyframe2000", "p95_ms"))
                self.assertLess(adaptive_p50, metric_mean(rows, profile, "adaptive_cap50", "p50_ms"))
                self.assertLess(adaptive_p95, metric_mean(rows, profile, "adaptive_cap50", "p95_ms"))
        _, psnr = read_csv("psnr_summary_extra.csv")
        for group, value in [
            ("loss10_adaptive", 76.01),
            ("loss10_adaptive_cap50", 76.38),
            ("loss20_adaptive", 33.52),
            ("loss20_adaptive_cap50", 37.62),
        ]:
            row = psnr_row(psnr, "dropcap_640_n20", group)
            self.assertAlmostEqual(float(row["psnr_t"]), value, delta=0.05)
        # cap trades latency for quality on loss20 (PSNR closer to fifo)
        self.assertGreater(
            float(psnr_row(psnr, "dropcap_640_n20", "loss20_adaptive_cap50")["psnr_t"]),
            float(psnr_row(psnr, "dropcap_640_n20", "loss20_adaptive")["psnr_t"]) + 3.0,
        )

    def test_1080p_dropcap_reduces_collapse_but_ttl1000_most_stable(self):
        _, rows = read_csv("summary_dropcap_aspen2M_loss10_n20.csv")
        self.assertLess(metric_mean(rows, "loss10", "ttl1000", "p95_ms"),
                        metric_mean(rows, "loss10", "adaptive_cap50", "p95_ms"))
        self.assertLess(metric_mean(rows, "loss10", "adaptive_cap50", "p95_ms"),
                        metric_mean(rows, "loss10", "ttl2000", "p95_ms"))
        self.assertLess(metric_mean(rows, "loss10", "ttl1000", "p50_ms"),
                        metric_mean(rows, "loss10", "adaptive", "p50_ms"))
        _, psnr = read_csv("psnr_summary_extra.csv")
        expected = {
            "loss10_fifo": (93.98, 2.04),
            "loss10_ttl1000": (80.75, 14.21),
            "loss10_ttl2000": (67.37, 24.24),
            "loss10_adaptive": (73.22, 21.34),
            "loss10_adaptive_cap50": (77.42, 18.09),
        }
        for group, (mean_psnr, sd) in expected.items():
            row = psnr_row(psnr, "dropcap_aspen2M_loss10_n20", group)
            self.assertAlmostEqual(float(row["psnr_t"]), mean_psnr, delta=0.05)
            self.assertAlmostEqual(float(row["psnr_t_sd"]), sd, delta=0.05)
        # cap50 improves mean quality over adaptive/ttl2000 but ttl1000 stays most stable
        self.assertGreater(
            float(psnr_row(psnr, "dropcap_aspen2M_loss10_n20", "loss10_adaptive_cap50")["psnr_t"]),
            float(psnr_row(psnr, "dropcap_aspen2M_loss10_n20", "loss10_adaptive")["psnr_t"]),
        )
        self.assertLess(
            float(psnr_row(psnr, "dropcap_aspen2M_loss10_n20", "loss10_ttl1000")["psnr_t_sd"]),
            float(psnr_row(psnr, "dropcap_aspen2M_loss10_n20", "loss10_adaptive_cap50")["psnr_t_sd"]),
        )
        _, rows10 = read_csv("summary_dropcap_aspen2M_loss10_n10.csv")
        psnr10 = psnr_row(psnr, "dropcap_aspen2M_loss10_n10", "loss10_adaptive_cap50")
        self.assertAlmostEqual(float(psnr10["psnr_t"]), 85.24, delta=0.05)


class TestCongestionControlClaims(unittest.TestCase):
    def test_640_c4_keyframe_large_loss_win_and_bw1_neutral(self):
        _, rows = read_csv("summary_cc_640_n20.csv")
        for profile in ["loss10", "loss20"]:
            with self.subTest(profile=profile):
                for field in ["p50_ms", "p95_ms"]:
                    self.assertLess(
                        metric_mean(rows, profile, "keyframe_c4", field),
                        metric_mean(rows, profile, "keyframe_bbr", field),
                    )
                    self.assertLess(
                        metric_mean(rows, profile, "keyframe_c4", field),
                        metric_mean(rows, profile, "fifo_bbr", field),
                    )
                self.assertGreater(
                    metric_mean(rows, profile, "keyframe_c4", "objects"),
                    1.2 * metric_mean(rows, profile, "fifo_bbr", "objects"),
                )
        # C4 alone (fifo) does not deliver the scheduling win
        self.assertGreater(
            metric_mean(rows, "loss10", "fifo_c4", "p95_ms"),
            0.95 * metric_mean(rows, "loss10", "fifo_bbr", "p95_ms"),
        )
        # capacity-limited bw1: C4 is neutral vs BBR
        self.assertAlmostEqual(
            metric_mean(rows, "bw1", "keyframe_c4", "p95_ms"),
            metric_mean(rows, "bw1", "keyframe_bbr", "p95_ms"),
            delta=0.05 * metric_mean(rows, "bw1", "keyframe_bbr", "p95_ms"),
        )
        _, psnr = read_csv("psnr_summary_extra.csv")
        expected = {
            "loss10_keyframe_c4": 98.88,
            "loss10_fifo_bbr": 83.76,
            "loss10_keyframe_bbr": 78.09,
            "loss20_keyframe_c4": 66.65,
            "loss20_fifo_bbr": 37.57,
            "loss20_keyframe_bbr": 34.26,
        }
        for group, value in expected.items():
            row = psnr_row(psnr, "cc_640_n20", group)
            self.assertAlmostEqual(float(row["psnr_t"]), value, delta=0.05)

    def test_1080p_c4_n20_quality_and_latency(self):
        _, rows = read_csv("summary_cc_aspen2M_1080p_n20.csv")
        for mode in ["keyframe_c4_ttl1k", "keyframe_c4_ttl2k"]:
            with self.subTest(mode=mode):
                self.assertLess(
                    metric_mean(rows, "loss10", mode, "p50_ms"),
                    metric_mean(rows, "loss10", "keyframe_bbr", "p50_ms"),
                )
                self.assertLess(
                    metric_mean(rows, "loss10", mode, "p95_ms"),
                    metric_mean(rows, "loss10", "keyframe_bbr", "p95_ms"),
                )
                self.assertGreater(
                    metric_mean(rows, "loss10", mode, "objects"),
                    1.2 * metric_mean(rows, "loss10", "keyframe_bbr", "objects"),
                )
        _, psnr = read_csv("psnr_summary_extra.csv")
        expected = {
            "loss10_fifo_bbr": 94.02,
            "loss10_fifo_c4": 93.95,
            "loss10_keyframe_bbr": 79.72,
            "loss10_keyframe_c4_ttl1k": 97.73,
            "loss10_keyframe_c4_ttl2k": 98.86,
        }
        for group, value in expected.items():
            row = psnr_row(psnr, "cc_aspen2M_1080p_n20", group)
            self.assertAlmostEqual(float(row["psnr_t"]), value, delta=0.05)
        self.assertGreater(
            float(psnr_row(psnr, "cc_aspen2M_1080p_n20", "loss10_keyframe_c4_ttl2k")["psnr_t"]),
            float(psnr_row(psnr, "cc_aspen2M_1080p_n20", "loss10_keyframe_bbr")["psnr_t"]) + 10.0,
        )


class TestKernelNetemAndE2eClaims(unittest.TestCase):
    def test_moq_netem_direct_reductions(self):
        _, rows = read_csv("summary_moq_netem_direct_n10.csv")
        expected = {
            ("loss20", "p50_ms"): 0.498,
            ("loss20", "p95_ms"): 0.554,
            ("bw1", "p50_ms"): 0.586,
            ("bw1", "p95_ms"): 0.562,
        }
        for (profile, field), value in expected.items():
            with self.subTest(profile=profile, field=field):
                calc = reduction(
                    metric_mean(rows, profile, "direct_fifo", field),
                    metric_mean(rows, profile, "direct_keyframe", field),
                )
                self.assertAlmostEqual(calc, value, delta=0.01)

    def test_moq_netem_relay_reductions(self):
        _, rows = read_csv("summary_moq_netem_relay_n10.csv")
        expected = {
            ("loss20", "p50_ms"): 0.577,
            ("loss20", "p95_ms"): 0.559,
            ("bw1", "p50_ms"): 0.589,
            ("bw1", "p95_ms"): 0.560,
        }
        for (profile, field), value in expected.items():
            with self.subTest(profile=profile, field=field):
                calc = reduction(
                    metric_mean(rows, profile, "relay_fifo", field),
                    metric_mean(rows, profile, "relay_keyframe", field),
                )
                self.assertAlmostEqual(calc, value, delta=0.01)

    def test_moq_netem_loss10_has_lower_absolute_latency_and_smaller_gain(self):
        _, direct = read_csv("summary_moq_netem_direct_n10.csv")
        _, relay = read_csv("summary_moq_netem_relay_n10.csv")
        self.assertLess(
            metric_mean(direct, "loss10", "direct_fifo", "p95_ms"),
            metric_mean(direct, "loss20", "direct_fifo", "p95_ms"),
        )
        for rows, fifo, kf in [
            (direct, "direct_fifo", "direct_keyframe"),
            (relay, "relay_fifo", "relay_keyframe"),
        ]:
            loss10_gain = reduction(
                metric_mean(rows, "loss10", fifo, "p95_ms"),
                metric_mean(rows, "loss10", kf, "p95_ms"),
            )
            loss20_gain = reduction(
                metric_mean(rows, "loss20", fifo, "p95_ms"),
                metric_mean(rows, "loss20", kf, "p95_ms"),
            )
            self.assertLess(loss10_gain, loss20_gain)

    def test_moq_bw1_latency_and_e2e_baselines(self):
        _, e2e = read_csv("summary_e2e_netem_n10.csv")
        _, direct = read_csv("summary_moq_netem_direct_n10.csv")

        def baseline_mean(profile, scheme, field):
            return mean(
                float(r[field])
                for r in e2e
                if r["profile"] == profile and r["scheme"] == scheme
            )

        for profile in ["loss10", "loss20", "bw1"]:
            self.assertGreaterEqual(baseline_mean(profile, "hls", "p50_ms"), 6800.0)
            self.assertLessEqual(baseline_mean(profile, "hls", "p50_ms"), 14400.0)
        self.assertAlmostEqual(baseline_mean("loss10", "webrtc", "p50_ms"), 105.5, delta=1.0)
        self.assertAlmostEqual(baseline_mean("loss20", "webrtc", "p50_ms"), 161.0, delta=1.0)
        self.assertAlmostEqual(baseline_mean("bw1", "webrtc", "p50_ms"), 4095.0, delta=2.0)
        self.assertAlmostEqual(baseline_mean("bw1", "webrtc", "p95_ms"), 5844.0, delta=2.0)
        self.assertGreater(
            baseline_mean("bw1", "webrtc", "p50_ms"),
            baseline_mean("loss20", "webrtc", "p50_ms"),
        )

        moq_p50 = metric_mean(direct, "bw1", "direct_keyframe", "p50_ms")
        moq_p95 = metric_mean(direct, "bw1", "direct_keyframe", "p95_ms")
        self.assertAlmostEqual(moq_p50, 1007.0, delta=5.0)
        self.assertAlmostEqual(moq_p95, 2173.0, delta=5.0)
        self.assertLess(moq_p50, baseline_mean("bw1", "webrtc", "p50_ms"))
        self.assertLess(moq_p95, baseline_mean("bw1", "webrtc", "p95_ms"))
        self.assertLess(moq_p50, baseline_mean("bw1", "hls", "p50_ms"))
        self.assertLess(moq_p95, baseline_mean("bw1", "hls", "p95_ms"))

    def test_e2e_1080p_2m_and_4m_claims(self):
        def bm(rows, profile, scheme, field):
            return mean(
                float(r[field]) for r in rows
                if r["profile"] == profile and r["scheme"] == scheme
            )

        _, rows2 = read_csv("summary_e2e_1080p2M_n5.csv")
        self.assertAlmostEqual(bm(rows2, "loss10", "hls", "p50_ms"), 5415.8, delta=5.0)
        self.assertAlmostEqual(bm(rows2, "loss10", "webrtc", "p50_ms"), 123.2, delta=1.0)
        self.assertAlmostEqual(bm(rows2, "loss10", "webrtc", "p95_ms"), 163.5, delta=2.0)
        self.assertGreater(bm(rows2, "bw2", "webrtc", "p50_ms"), 1300.0)
        self.assertLess(bm(rows2, "bw2", "webrtc", "psnr_t"), 63.0)

        _, rows4 = read_csv("summary_e2e_1080p4M_n5.csv")
        self.assertAlmostEqual(bm(rows4, "loss10", "hls", "p50_ms"), 10281.6, delta=10.0)
        self.assertAlmostEqual(bm(rows4, "loss10", "webrtc", "p50_ms"), 127.4, delta=2.0)
        self.assertGreater(bm(rows4, "bw2", "webrtc", "p50_ms"), 3000.0)
        self.assertLess(bm(rows4, "bw2", "webrtc", "psnr_t"), 45.0)

    def test_e2e_1080p_multisub_claims(self):
        _, rows = read_csv("summary_e2e_1080p2M_multisub_n3.csv")

        def bm(profile, scheme, field):
            return mean(
                float(r[field]) for r in rows
                if r["profile"] == profile and r["scheme"] == scheme
            )

        self.assertAlmostEqual(bm("loss10", "webrtc", "p50_ms"), 123.1, delta=2.0)
        self.assertGreater(bm("bw1", "webrtc", "p50_ms"), 5000.0)
        self.assertGreaterEqual(bm("loss10", "hls", "p50_ms"), 7000.0)
        self.assertGreaterEqual(bm("loss10", "webrtc", "psnr_t"), 98.0)
