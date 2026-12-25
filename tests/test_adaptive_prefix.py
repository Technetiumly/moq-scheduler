import unittest

from tests.helpers import RESULTS, ROOT, metric_mean, read_csv


def psnr_row(rows, tag, group):
    for row in rows:
        if row["tag"] == tag and row["group"] == group:
            return row
    raise AssertionError(f"missing PSNR row {tag}/{group}")


class TestAdaptivePrefixCoverage(unittest.TestCase):
    def assert_cov(self, name, profiles, modes, reps):
        _, rows = read_csv(name)
        self.assertEqual({r["profile"] for r in rows}, set(profiles))
        self.assertEqual({r["mode"] for r in rows}, set(modes))
        for profile in profiles:
            for mode in modes:
                group = [r for r in rows if r["profile"] == profile and r["mode"] == mode]
                self.assertEqual(len(group), reps, f"{name} {profile}/{mode}")
                self.assertEqual(len({r["rep"] for r in group}), reps)

    def test_prefix_640_n10(self):
        self.assert_cov(
            "summary_prefix_640_n10.csv",
            ["loss20", "bw1"],
            ["fifo", "kf_ttl1k", "kf_ttl2k", "p8", "p12", "p16", "p20", "p24", "p12_ttl1k"],
            10,
        )

    def test_adaptive_budget_640_n20(self):
        self.assert_cov(
            "summary_abudget_final_640_n20.csv",
            ["loss10", "loss20", "bw1"],
            ["fifo", "kf_ttl2k", "kf_ttl1k", "kf_c4_ttl2k", "p10", "ad085_5k",
             "ad09_5k", "ad095_5k", "ad09_c4_2k", "ad09_1k"],
            20,
        )

    def test_adaptive_sweep_and_quantile_batches(self):
        self.assert_cov(
            "summary_abudget_sweep_bw1_n20.csv",
            ["bw1"],
            ["ad095_2k", "ad098_5k", "ad100_5k", "ad100_2k", "ad100_c4_2k"],
            20,
        )
        self.assert_cov(
            "summary_aquant_640_n20.csv",
            ["loss10", "loss20", "bw1"],
            ["aq75_09_5k", "aq75_085_5k", "aq50_09_5k", "aq75_09_c4_2k", "aq75_10_5k"],
            20,
        )
        self.assert_cov(
            "summary_aquant90_640_n20.csv",
            ["loss10", "loss20", "bw1"],
            ["aq90_09_c4_2k", "aq90_10_c4_2k", "ad100_c4_2k"],
            20,
        )

    def test_adaptive_budget_1080p_n20(self):
        self.assert_cov(
            "summary_abudget_aspen2M_1080p_n20.csv",
            ["loss10", "bw2"],
            ["fifo", "kf_bbr_ttl1k", "kf_c4_ttl1k", "kf_c4_ttl2k",
             "ad09_5k", "ad09_1k", "ad09_c4_2k"],
            20,
        )

    def test_prefix_stats_csv(self):
        with (RESULTS / "prefix_stats_adaptive.csv").open(newline="", encoding="utf-8") as fh:
            import csv
            rows = list(csv.DictReader(fh))
        key = {(r["tag"], r["profile"], r["mode"]): r for r in rows}
        r = key[("abudget_final_640_n20", "bw1", "ad09_5k")]
        self.assertAlmostEqual(float(r["prefix_mean"]), 10.22, delta=0.05)
        self.assertEqual(float(r["truncated_frac"]), 1.0)
        r = key[("aquant90_640_n20", "loss10", "aq90_09_c4_2k")]
        self.assertAlmostEqual(float(r["prefix_mean"]), 27.62, delta=0.05)
        self.assertLess(float(r["truncated_frac"]), 0.1)
        r = key[("aquant90_640_n20", "loss20", "aq90_09_c4_2k")]
        self.assertAlmostEqual(float(r["prefix_mean"]), 24.64, delta=0.05)
        self.assertAlmostEqual(float(r["rate_mbps"]), 2.53, delta=0.05)

    def test_prefix_by_gop_and_figure(self):
        import csv
        with (RESULTS / "prefix_by_gop.csv").open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        key = {(r["profile"], r["mode"], int(r["gop"])): r for r in rows}
        q = key[("loss10", "aq90_09_c4_2k", 5)]
        self.assertAlmostEqual(float(q["prefix_mean"]), 29.0, delta=0.05)
        q = key[("bw1", "aq90_09_c4_2k", 12)]
        self.assertAlmostEqual(float(q["prefix_mean"]), 9.3, delta=0.1)
        ew = key[("loss10", "ad100_c4_2k", 2)]
        self.assertAlmostEqual(float(ew["prefix_mean"]), 10.1, delta=0.1)
        for ext in ("pdf", "png", "svg"):
            path = ROOT / "paper" / "figures" / f"fig_prefix_gop.{ext}"
            self.assertTrue(path.is_file() and path.stat().st_size > 0, str(path))
        src = (ROOT / "testbed" / "analysis" / "make_figures.py").read_text(encoding="utf-8")
        self.assertIn("fig_prefix_gop", src)
        tex = (ROOT / "paper" / "latex" / "main.tex").read_text(encoding="utf-8")
        self.assertIn("fig_prefix_gop.pdf", tex)
        self.assertIn("fig:prefix", tex)

    @unittest.skipUnless((ROOT / "paper" / "MoQ-Scheduler.md").exists(),
                         "Chinese-version-only local file")
    def test_local_chinese_abstract_and_figure(self):
        lines = (ROOT / "paper" / "MoQ-Scheduler.md").read_text(encoding="utf-8").splitlines()
        abstract = next(l for l in lines if l.startswith("针对弱网下Media over QUIC"))
        self.assertEqual(len(abstract), 199)
        self.assertIn("C4", abstract)
        self.assertIn("前缀预算", abstract)
        md = "\n".join(lines)
        self.assertIn("figures/fig_prefix_gop.png", md)
        self.assertIn("图6", md)
        build = (ROOT / "paper" / "build_aroc_docx.py").read_text(encoding="utf-8")
        self.assertIn("网络较差时，Media over QUIC", build)
        self.assertIn("PSNR_t 提高 4.1dB", build)

    def test_publisher_exposes_prefix_flags(self):
        src = (RESULTS.parent / "cpp" / "kf_publisher.cpp").read_text(encoding="utf-8")
        for flag in ["--pb-prefix", "--adaptive-prefix", "--prefix-margin",
                     "--prefix-rate-quantile", "--prefix-trace", "--metrics-trace"]:
            self.assertIn(flag, src)


class TestAdaptivePrefixClaims(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.psnr = read_csv("psnr_summary_extra.csv")

    def test_bw1_adaptive_reduces_latency_at_similar_quality(self):
        _, rows = read_csv("summary_aquant90_640_n20.csv")
        base_p50 = metric_mean(rows, "bw1", "ad100_c4_2k", "p50_ms")
        kf_row = read_csv("summary_abudget_final_640_n20.csv")[1]
        kf_p50 = metric_mean(kf_row, "bw1", "kf_c4_ttl2k", "p50_ms")
        kf_p95 = metric_mean(kf_row, "bw1", "kf_c4_ttl2k", "p95_ms")
        ad_p50 = metric_mean(rows, "bw1", "ad100_c4_2k", "p50_ms")
        ad_p95 = metric_mean(rows, "bw1", "ad100_c4_2k", "p95_ms")
        self.assertLess(ad_p50, 0.85 * kf_p50)
        self.assertLess(ad_p95, 0.9 * kf_p95)
        self.assertAlmostEqual(base_p50, 808.2, delta=0.5)
        p_ad = float(psnr_row(self.psnr, "aquant90_640_n20", "bw1_ad100_c4_2k")["psnr_t"])
        p_kf = float(psnr_row(self.psnr, "abudget_final_640_n20", "bw1_kf_c4_ttl2k")["psnr_t"])
        self.assertAlmostEqual(p_ad, 53.11, delta=0.05)
        self.assertAlmostEqual(p_kf, 53.39, delta=0.05)
        self.assertLess(p_ad, p_kf)
        self.assertGreater(p_ad - p_kf, -0.5)

    def test_loss20_q90_c4_improves_baseline(self):
        _, rows = read_csv("summary_aquant90_640_n20.csv")
        _, base_rows = read_csv("summary_abudget_final_640_n20.csv")
        for field in ["p50_ms", "p95_ms"]:
            self.assertLess(
                metric_mean(rows, "loss20", "aq90_09_c4_2k", field),
                metric_mean(base_rows, "loss20", "kf_c4_ttl2k", field),
            )
        self.assertGreater(
            metric_mean(rows, "loss20", "aq90_09_c4_2k", "objects"),
            metric_mean(base_rows, "loss20", "kf_c4_ttl2k", "objects"),
        )
        p_new = float(psnr_row(self.psnr, "aquant90_640_n20", "loss20_aq90_09_c4_2k")["psnr_t"])
        p_base = float(psnr_row(self.psnr, "abudget_final_640_n20", "loss20_kf_c4_ttl2k")["psnr_t"])
        self.assertAlmostEqual(p_new, 67.40, delta=0.05)
        self.assertAlmostEqual(p_base, 63.33, delta=0.05)
        self.assertGreater(p_new, p_base + 3.0)

    def test_loss10_baseline_and_ewma_over_truncation(self):
        _, rows = read_csv("summary_aquant90_640_n20.csv")
        _, base_rows = read_csv("summary_abudget_final_640_n20.csv")
        p_kf = float(psnr_row(self.psnr, "abudget_final_640_n20", "loss10_kf_c4_ttl2k")["psnr_t"])
        p_ewma = float(psnr_row(self.psnr, "aquant90_640_n20", "loss10_ad100_c4_2k")["psnr_t"])
        p_q90 = float(psnr_row(self.psnr, "aquant90_640_n20", "loss10_aq90_09_c4_2k")["psnr_t"])
        self.assertAlmostEqual(p_kf, 98.82, delta=0.05)
        self.assertAlmostEqual(p_q90, 95.41, delta=0.05)
        self.assertAlmostEqual(p_ewma, 89.31, delta=0.05)
        self.assertGreater(p_kf, p_q90)
        self.assertGreater(p_q90, p_ewma)

    def test_1080p_adaptive_is_latency_quality_tradeoff(self):
        _, base_rows = read_csv("summary_abudget_aspen2M_1080p_n20.csv")
        _, cc_rows = read_csv("summary_cc_aspen2M_1080p_n20.csv")
        self.assertLess(
            metric_mean(base_rows, "bw2", "ad09_1k", "p50_ms"),
            metric_mean(base_rows, "bw2", "kf_bbr_ttl1k", "p50_ms"),
        )
        p_ad = float(psnr_row(self.psnr, "abudget_aspen2M_1080p_n20", "bw2_ad09_1k")["psnr_t"])
        p_kf = float(psnr_row(self.psnr, "abudget_aspen2M_1080p_n20", "bw2_kf_bbr_ttl1k")["psnr_t"])
        p_c4 = float(psnr_row(self.psnr, "abudget_aspen2M_1080p_n20", "loss10_kf_c4_ttl2k")["psnr_t"])
        self.assertAlmostEqual(p_ad, 86.29, delta=0.05)
        self.assertAlmostEqual(p_kf, 94.46, delta=0.05)
        self.assertAlmostEqual(p_c4, 98.84, delta=0.05)
        self.assertGreater(p_kf, p_ad)
        self.assertLess(
            metric_mean(base_rows, "loss10", "ad09_c4_2k", "p50_ms"),
            metric_mean(base_rows, "loss10", "kf_c4_ttl2k", "p50_ms"),
        )


if __name__ == "__main__":
    unittest.main()
