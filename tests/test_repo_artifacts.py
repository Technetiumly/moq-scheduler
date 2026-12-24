import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestRepositoryArtifacts(unittest.TestCase):
    def test_readme_declared_layout_exists(self):
        required = [
            "README.md",
            "LICENSE",
            "paper/latex/main.tex",
            "paper/latex/refs.bib",
            "paper/latex/main.pdf",
            "paper/figures",
            "testbed/experiment-spec.md",
            "testbed/results",
            "testbed/results/README.md",
            "testbed/analysis",
            "testbed/analysis/make_figures.py",
            "testbed/analysis/prefix_stats.py",
            "testbed/analysis/prefix_gop_summary.py",
            "testbed/analysis/psnr_json_summary.py",
            "testbed/cpp",
            "testbed/cpp/CMakeLists.txt",
            "testbed/cpp/kf_publisher.cpp",
            "testbed/cpp/kf_subscriber.cpp",
            "testbed/cpp/run_cpp_test.sh",
            "testbed/cpp/run_relay_test.sh",
            "testbed/cpp/compare_loss10.sh",
            "testbed/cpp/server_matrix.py",
            "testbed/cpp/patches",
            "testbed/e2e",
            "testbed/e2e/run_e2e_multisub.py",
            "testbed/scripts",
            "testbed/scripts/make_test_media.py",
        ]
        missing = [rel for rel in required if not (ROOT / rel).exists()]
        self.assertEqual(missing, [], f"missing README-declared paths: {missing}")

    def test_documented_result_files_exist(self):
        documented = [
            "summary_final_n20.csv",
            "summary_sweep_ttl_loss10.csv",
            "summary_ablation_loss10.csv",
            "summary_sensitivity_loss20.csv",
            "compare_bw1_ttl2000.csv",
            "compare_final_loss10.csv",
            "compare_final_loss20.csv",
            "compare_final_stock_n20.csv",
            "summary_relay_patched_n20.csv",
            "summary_relay_patched_n50.csv",
            "psnr_summary.csv",
            "psnr_summary_relay_patched.csv",
            "summary_uniform_baseline_n20.csv",
            "summary_adaptive_ttl_n20.csv",
            "summary_seq_aspen_2M.csv",
            "summary_seq_aspen_4M.csv",
            "summary_seq_aspen_8M.csv",
            "summary_seq_redkayak_4M.csv",
            "summary_seq_aspen_2M_ttl1k.csv",
            "summary_seq_aspen_4M_ttl1k.csv",
            "summary_seq_aspen_8M_ttl1k.csv",
            "summary_seq_redkayak_4M_ttl1k.csv",
            "summary_seq_aspen_2M_ttl1k_n20.csv",
            "summary_seq_aspen_4M_ttl1k_n20.csv",
            "summary_seq_aspen_8M_ttl1k_n20.csv",
            "summary_seq_redkayak_4M_ttl1k_n20.csv",
            "summary_dropcap_640_n20.csv",
            "summary_dropcap_aspen2M_loss10_n10.csv",
            "summary_dropcap_aspen2M_loss10_n20.csv",
            "summary_cc_640_n20.csv",
            "summary_cc_aspen2M_1080p_n10.csv",
            "summary_cc_aspen2M_1080p_n20.csv",
            "summary_multisub_loss10_bw1.csv",
            "summary_multisub_loss10_loss20.csv",
            "psnr_summary_extra.csv",
            "summary_e2e_netem_n10.csv",
            "summary_moq_netem_direct_n10.csv",
            "summary_moq_netem_relay_n10.csv",
            "summary_e2e_1080p2M_n5.csv",
            "summary_e2e_1080p4M_n5.csv",
            "summary_e2e_1080p2M_multisub_n3.csv",
            "summary_prefix_640_n10.csv",
            "summary_abudget_final_640_n20.csv",
            "summary_abudget_sweep_bw1_n20.csv",
            "summary_abudget_aspen2M_1080p_n20.csv",
            "summary_aquant_640_n20.csv",
            "summary_aquant90_640_n20.csv",
            "prefix_stats_adaptive.csv",
        ]
        results = ROOT / "testbed" / "results"
        missing = [name for name in documented if not (results / name).is_file()]
        self.assertEqual(missing, [], f"missing documented result CSVs: {missing}")

    def test_license_is_apache_2(self):
        text = (ROOT / "LICENSE").read_text(encoding="utf-8", errors="replace")
        self.assertIn("Apache License", text)
        self.assertIn("Version 2.0", text)
