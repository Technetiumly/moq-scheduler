import csv
import json
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import RESULTS, metric_mean, psnr_row, read_csv, reduction

ROOT = Path(__file__).resolve().parents[1]

STAT_TAGS = [
    "dgram_n20", "objprio_n10", "relay_wirettl_n20", "relay_legacy_n20",
    "scenario_n20", "scenario_n30", "scenario_1080p_n20", "newbase_n20",
    "multiflow_n10", "multiflow_n20", "correl_n20",
]


class TestExtendedScenarioClaims(unittest.TestCase):
    def test_scenario_n20_matches_paper(self):
        _, rows = read_csv("summary_scenario_n20.csv")
        expected = {
            ("fluct", "fifo", "p50_ms"): 785.5,
            ("fluct", "fifo", "p95_ms"): 4797.8,
            ("fluct", "keyframe2k", "p50_ms"): 409.1,
            ("fluct", "keyframe2k", "p95_ms"): 2112.2,
            ("bursty", "fifo", "p50_ms"): 391.0,
            ("bursty", "fifo", "p95_ms"): 4512.5,
            ("bursty", "keyframe2k", "p50_ms"): 336.7,
            ("bursty", "keyframe2k", "p95_ms"): 1938.5,
        }
        for (profile, mode, field), value in expected.items():
            with self.subTest(profile=profile, mode=mode, field=field):
                self.assertAlmostEqual(metric_mean(rows, profile, mode, field), value, delta=0.15)
        for profile, p50_red, p95_red in [("fluct", 0.479, 0.560), ("bursty", 0.139, 0.570)]:
            with self.subTest(profile=profile):
                self.assertAlmostEqual(
                    reduction(metric_mean(rows, profile, "fifo", "p50_ms"),
                              metric_mean(rows, profile, "keyframe2k", "p50_ms")),
                    p50_red, delta=0.0015)
                self.assertAlmostEqual(
                    reduction(metric_mean(rows, profile, "fifo", "p95_ms"),
                              metric_mean(rows, profile, "keyframe2k", "p95_ms")),
                    p95_red, delta=0.0015)

    def test_scenario_n30_and_1080p_replications(self):
        _, rows = read_csv("summary_scenario_n30.csv")
        for profile, p50_red, p95_red in [("fluct", 0.495, 0.570), ("bursty", 0.142, 0.565)]:
            with self.subTest(batch="n30", profile=profile):
                self.assertAlmostEqual(
                    reduction(metric_mean(rows, profile, "fifo", "p50_ms"),
                              metric_mean(rows, profile, "keyframe2k", "p50_ms")),
                    p50_red, delta=0.0015)
                self.assertAlmostEqual(
                    reduction(metric_mean(rows, profile, "fifo", "p95_ms"),
                              metric_mean(rows, profile, "keyframe2k", "p95_ms")),
                    p95_red, delta=0.0015)
        _, rows = read_csv("summary_scenario_1080p_n20.csv")
        for profile, p50_red, p95_red in [("fluct", 0.734, 0.788), ("bursty", 0.191, 0.769)]:
            with self.subTest(batch="1080p", profile=profile):
                self.assertAlmostEqual(
                    reduction(metric_mean(rows, profile, "fifo", "p50_ms"),
                              metric_mean(rows, profile, "keyframe1k", "p50_ms")),
                    p50_red, delta=0.0015)
                self.assertAlmostEqual(
                    reduction(metric_mean(rows, profile, "fifo", "p95_ms"),
                              metric_mean(rows, profile, "keyframe1k", "p95_ms")),
                    p95_red, delta=0.0015)

    def test_multiflow_n20_and_fairness(self):
        _, rows = read_csv("summary_multiflow_n20.csv")
        expected = {
            ("bw25", "fifo"): (1998.6, 4816.5),
            ("bw25", "keyframe"): (994.6, 2152.6),
            ("bw15", "fifo"): (3044.3, 5177.5),
            ("bw15", "keyframe"): (1290.1, 2479.8),
            ("loss10", "fifo"): (2956.1, 5135.2),
            ("loss10", "keyframe"): (1259.4, 2479.4),
        }
        for (profile, mode), (p50, p95) in expected.items():
            with self.subTest(profile=profile, mode=mode):
                self.assertAlmostEqual(metric_mean(rows, profile, mode, "p50_ms"), p50, delta=0.6)
                self.assertAlmostEqual(metric_mean(rows, profile, mode, "p95_ms"), p95, delta=0.6)
        # each (profile, mode) has two flows per repetition, 20 reps -> 40 rows
        for profile in ["bw25", "bw15", "loss10"]:
            for mode in ["fifo", "keyframe"]:
                group = [r for r in rows if r["profile"] == profile and r["mode"] == mode]
                self.assertEqual(len(group), 40, f"{profile}/{mode}")

        _, fair = read_csv("multiflow_fairness_n20.csv")
        for profile, mode, jain in [
            ("bw25", "fifo", 0.983), ("bw25", "keyframe", 0.992),
            ("bw15", "fifo", 0.993), ("bw15", "keyframe", 0.991),
            ("loss10", "fifo", 0.990), ("loss10", "keyframe", 0.985),
        ]:
            with self.subTest(fairness=profile, mode=mode):
                vals = [float(r["jain_bytes"]) for r in fair
                        if r["profile"] == profile and r["mode"] == mode]
                self.assertEqual(len(vals), 20)
                self.assertAlmostEqual(statistics.mean(vals), jain, delta=0.0006)
        # no starvation: every repetition has both flows completing objects
        for r in fair:
            self.assertGreater(float(r["obj_f1"]), 0)
            self.assertGreater(float(r["obj_f2"]), 0)

    def test_correl_n20_matches_paper(self):
        _, rows = read_csv("summary_correl_n20.csv")
        expected = {
            ("loss10", "fifo", "objects"): 301.1,
            ("loss10", "fifo", "p50_ms"): 1021.9,
            ("loss10", "fifo", "p95_ms"): 4225.3,
            ("loss10", "keyframe2k", "objects"): 302.4,
            ("loss10", "keyframe2k", "p50_ms"): 598.6,
            ("loss10", "keyframe2k", "p95_ms"): 1943.4,
            ("ge4", "fifo", "objects"): 239.1,
            ("ge4", "keyframe2k", "objects"): 229.6,
            ("ge4", "keyframe2k", "p50_ms"): 756.4,
            ("ge4", "keyframe2k", "p95_ms"): 2000.8,
            ("ge8", "fifo", "objects"): 36.5,
            ("ge8", "keyframe2k", "objects"): 42.0,
        }
        for (profile, mode, field), value in expected.items():
            with self.subTest(profile=profile, mode=mode, field=field):
                self.assertAlmostEqual(metric_mean(rows, profile, mode, field), value, delta=0.15)
        # correlated loss collapses throughput relative to independent loss
        self.assertLess(metric_mean(rows, "ge8", "fifo", "objects"),
                        0.2 * metric_mean(rows, "loss10", "fifo", "objects"))

    def test_dgram_hybrid_n20_matches_manuscript_table(self):
        _, rows = read_csv("summary_dgram_n20.csv")
        expected = {
            ("stream_kf", "objects"): 300.8,
            ("stream_kf", "p50_ms"): 648.9,
            ("stream_kf", "p95_ms"): 1965.6,
            ("dgram", "objects"): 125.7,
            ("dgram", "p50_ms"): 1517.4,
            ("dgram", "p95_ms"): 4898.2,
            ("hybrid_kf", "objects"): 130.1,
            ("hybrid_kf", "p50_ms"): 1161.9,
            ("hybrid_kf", "p95_ms"): 2038.9,
        }
        for (mode, field), value in expected.items():
            with self.subTest(mode=mode, field=field):
                self.assertAlmostEqual(metric_mean(rows, "loss10", mode, field), value, delta=0.15)
        # clean mode delivers the full 451-object stream in every mode
        for mode in ["stream_fifo", "stream_kf", "dgram", "hybrid_kf"]:
            with self.subTest(clean=mode):
                self.assertAlmostEqual(metric_mean(rows, "clean", mode, "objects"), 450.9, delta=1.0)
        # bw1 hybrid completes about 65 objects, matching the paper text
        self.assertAlmostEqual(metric_mean(rows, "bw1", "hybrid_kf", "objects"), 65.1, delta=0.15)


class TestExtendedProtocolClaims(unittest.TestCase):
    def test_relay_wire_ttl_and_legacy_batches(self):
        _, rows = read_csv("summary_relay_wirettl_n20.csv")
        expected = {
            ("loss10", "fifo", "p50_ms"): 1074.8,
            ("loss10", "fifo", "p95_ms"): 4219.5,
            ("loss10", "keyframe", "p50_ms"): 625.8,
            ("loss10", "keyframe", "p95_ms"): 1818.9,
            ("loss20", "fifo", "p50_ms"): 2550.6,
            ("loss20", "fifo", "p95_ms"): 5062.7,
            ("loss20", "keyframe", "p50_ms"): 1140.7,
            ("loss20", "keyframe", "p95_ms"): 4102.1,
        }
        for (profile, mode, field), value in expected.items():
            with self.subTest(profile=profile, mode=mode, field=field):
                self.assertAlmostEqual(metric_mean(rows, profile, mode, field), value, delta=0.15)
        self.assertAlmostEqual(
            reduction(metric_mean(rows, "loss10", "fifo", "p50_ms"),
                      metric_mean(rows, "loss10", "keyframe", "p50_ms")), 0.418, delta=0.0015)
        self.assertAlmostEqual(
            reduction(metric_mean(rows, "loss10", "fifo", "p95_ms"),
                      metric_mean(rows, "loss10", "keyframe", "p95_ms")), 0.569, delta=0.0015)
        self.assertAlmostEqual(
            reduction(metric_mean(rows, "loss20", "fifo", "p50_ms"),
                      metric_mean(rows, "loss20", "keyframe", "p50_ms")), 0.553, delta=0.0015)
        self.assertAlmostEqual(
            reduction(metric_mean(rows, "loss20", "fifo", "p95_ms"),
                      metric_mean(rows, "loss20", "keyframe", "p95_ms")), 0.190, delta=0.0015)

        _, leg = read_csv("summary_relay_legacy_n20.csv")
        self.assertAlmostEqual(metric_mean(leg, "loss10", "keyframe", "p50_ms"), 563.7, delta=0.15)
        self.assertAlmostEqual(metric_mean(leg, "loss10", "keyframe", "p95_ms"), 1759.9, delta=0.15)
        self.assertAlmostEqual(metric_mean(leg, "loss20", "keyframe", "p50_ms"), 1110.4, delta=0.15)
        self.assertAlmostEqual(metric_mean(leg, "loss20", "keyframe", "p95_ms"), 4089.6, delta=0.15)

    def test_object_priority_ablation_n10(self):
        _, rows = read_csv("summary_objprio_n10.csv")
        expected = {
            ("loss10", "fifo", "p50_ms"): 972.1,
            ("loss10", "fifo", "p95_ms"): 4395.8,
            ("loss10", "prio", "p50_ms"): 1042.4,
            ("loss10", "prio", "p95_ms"): 4444.1,
            ("loss20", "fifo", "objects"): 70.0,
            ("loss20", "prio", "objects"): 89.8,
            ("loss20", "fifo", "p50_ms"): 2923.0,
            ("loss20", "prio", "p50_ms"): 1766.9,
            ("loss20", "fifo", "p95_ms"): 5356.7,
            ("loss20", "prio", "p95_ms"): 6084.1,
            ("bw1", "fifo", "p50_ms"): 2719.3,
            ("bw1", "prio", "p50_ms"): 2045.4,
        }
        for (profile, mode, field), value in expected.items():
            with self.subTest(profile=profile, mode=mode, field=field):
                self.assertAlmostEqual(metric_mean(rows, profile, mode, field), value, delta=0.15)

    def test_congestion_control_baselines_n20(self):
        _, rows = read_csv("summary_newbase_n20.csv")
        expected = {
            ("loss10", "kf_cubic", "p50_ms"): 441.3,
            ("loss10", "kf_cubic", "p95_ms"): 1870.1,
            ("loss10", "kf_cubic", "objects"): 280.4,
            ("loss10", "kf_bbr", "p50_ms"): 604.1,
            ("loss10", "kf_bbr", "p95_ms"): 1920.1,
            ("loss10", "kf_bbr", "objects"): 298.4,
            ("loss10", "kf_newreno", "p50_ms"): 1204.4,
            ("loss10", "kf_newreno", "objects"): 100.2,
            ("loss20", "kf_cubic", "p50_ms"): 703.1,
            ("loss20", "kf_cubic", "p95_ms"): 2966.4,
            ("loss20", "kf_cubic", "objects"): 139.9,
            ("loss20", "kf_bbr", "p50_ms"): 1176.5,
            ("loss20", "kf_bbr", "objects"): 75.2,
            ("loss20", "kf_newreno", "p50_ms"): 1656.9,
            ("loss20", "kf_newreno", "objects"): 28.1,
        }
        for (profile, mode, field), value in expected.items():
            with self.subTest(profile=profile, mode=mode, field=field):
                self.assertAlmostEqual(metric_mean(rows, profile, mode, field), value, delta=0.15)
        for mode in ["kf_bbr", "kf_cubic", "kf_newreno"]:
            p50 = metric_mean(rows, "bw1", mode, "p50_ms")
            p95 = metric_mean(rows, "bw1", mode, "p95_ms")
            self.assertTrue(1029 <= p50 <= 1125, f"bw1 {mode} p50={p50}")
            self.assertTrue(2204 <= p95 <= 2232, f"bw1 {mode} p95={p95}")

    def test_extended_psnr_rows_match_manuscript(self):
        _, rows = read_csv("psnr_summary_extra.csv")
        expected = {
            ("scenario_n20", "fluct_fifo"): 75.37,
            ("scenario_n20", "fluct_keyframe2k"): 71.43,
            ("scenario_n20", "bursty_fifo"): 75.87,
            ("scenario_n20", "bursty_keyframe2k"): 71.69,
            ("scenario_n30", "fluct_fifo"): 75.41,
            ("scenario_n30", "fluct_keyframe2k"): 71.65,
            ("scenario_n30", "bursty_fifo"): 75.71,
            ("scenario_n30", "bursty_keyframe2k"): 71.45,
        }
        for (tag, group), value in expected.items():
            with self.subTest(tag=tag, group=group):
                self.assertAlmostEqual(float(psnr_row(rows, tag, group)["psnr_t"]), value, delta=0.01)

        _, usable = read_csv("psnr_summary_dgram_n20_usable.csv")
        usable_by_group = {r["group"]: r for r in usable}
        self.assertAlmostEqual(float(usable_by_group["loss10_stream_kf"]["usable_psnr_t"]), 78.00, delta=0.01)
        self.assertAlmostEqual(float(usable_by_group["loss10_hybrid_kf"]["usable_psnr_t"]), 28.98, delta=0.01)
        self.assertAlmostEqual(float(usable_by_group["loss10_hybrid_kf"]["n_recv_mean"]), 106.5, delta=0.05)

        _, rows = read_csv("psnr_summary_multiflow_n20.csv")
        self.assertAlmostEqual(float(psnr_row(rows, "multiflow_n20", "bw25_fifo")["psnr_t"]), 66.52, delta=0.01)
        self.assertAlmostEqual(float(psnr_row(rows, "multiflow_n20", "bw25_keyframe")["psnr_t"]), 64.14, delta=0.01)


class TestStatsDerivation(unittest.TestCase):
    def test_stats_groups_recomputed_from_summary_csvs(self):
        _, stats_rows = read_csv("stats_groups.csv")
        stats = {(r["tag"], r["profile"], r["mode"]): r for r in stats_rows}
        checked = 0
        for tag in STAT_TAGS:
            _, rows = read_csv(f"summary_{tag}.csv")
            groups = {}
            for r in rows:
                if r.get("objects") in (None, "") or int(float(r["objects"])) <= 0:
                    continue
                groups.setdefault((r["profile"], r["mode"]), []).append(r)
            for (profile, mode), rs in groups.items():
                key = (tag, profile, mode)
                with self.subTest(key=key):
                    self.assertIn(key, stats)
                    row = stats[key]
                    for field, mean_col, sd_col in [
                        ("p50_ms", "p50_mean", "p50_sd"),
                        ("p95_ms", "p95_mean", "p95_sd"),
                        ("objects", "objects_mean", "objects_sd"),
                    ]:
                        vals = [float(r[field]) for r in rs]
                        self.assertEqual(int(float(row["n_lat"])), len(vals))
                        self.assertAlmostEqual(float(row[mean_col]), statistics.mean(vals), delta=0.02)
                        sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
                        self.assertAlmostEqual(float(row[sd_col]), sd, delta=0.02)
                    checked += 1
        self.assertEqual(checked, len(stats))

    def test_stats_tests_cover_extended_tags(self):
        _, tests = read_csv("stats_tests.csv")
        tags = {r["tag"] for r in tests}
        for tag in STAT_TAGS:
            if tag == "relay_legacy_n20":
                # single-mode comparison batch: no within-batch pair to test
                continue
            with self.subTest(tag=tag):
                self.assertIn(tag, tags)
        # key pairwise tests required by the manuscript
        for tag in ["scenario_n20", "scenario_n30", "relay_wirettl_n20",
                    "multiflow_n20", "correl_n20"]:
            rows = [r for r in tests if r["tag"] == tag and r["metric"] in ("p50", "p95")]
            self.assertTrue(rows, tag)
            for r in rows:
                self.assertNotEqual(r["p_mwu"], "", f"{tag} missing p_mwu")


class TestPsnrExclusionReporting(unittest.TestCase):
    def test_excluded_runs_are_reported_and_written(self):
        script = ROOT / "testbed" / "analysis" / "psnr_json_summary.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good = {"eff_fps": 20.0, "freeze_fraction": 0.2, "psnr_timeline_mean": 80.0,
                    "ssim_timeline_mean": 0.9, "psnr_freeze_mean": 20.0, "timeline_len": 450}
            long_tl = dict(good, timeline_len=5000)
            errored = dict(good, error="decode failed")
            for name, payload in [("loss10_stream_kf_r1", good),
                                  ("loss10_stream_kf_r2", long_tl),
                                  ("loss10_stream_kf_r3", errored)]:
                d = root / name
                d.mkdir()
                (d / "psnr.json").write_text(json.dumps(payload), encoding="utf-8")
            excluded_csv = root / "excluded.csv"
            proc = subprocess.run(
                [sys.executable, str(script), str(root), "demo_tag",
                 "--excluded-out", str(excluded_csv)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = proc.stdout.strip().splitlines()
            self.assertIn("demo_tag,loss10_stream_kf,1,", lines[1])
            self.assertEqual(len(lines), 2)  # header + one aggregated group
            self.assertIn("skipped 2 run(s)", proc.stderr)
            self.assertIn("loss10_stream_kf_r2", proc.stderr)
            self.assertIn("loss10_stream_kf_r3", proc.stderr)
            with excluded_csv.open(newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual({r["run"] for r in rows},
                             {"loss10_stream_kf_r2", "loss10_stream_kf_r3"})
            reasons = {r["run"]: r["reason"] for r in rows}
            self.assertIn("timeline_too_long", reasons["loss10_stream_kf_r2"])
            self.assertIn("error", reasons["loss10_stream_kf_r3"])


if __name__ == "__main__":
    unittest.main()
