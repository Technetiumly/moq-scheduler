# Experiment Results Summary

Raw per-run artifacts (`recv.h264`, `objects.csv`, `psnr.json`, etc.) are large and kept outside
this repository. This directory keeps only summary CSVs for the paper and reproducibility checks.

## Files

| File | Description |
| --- | --- |
| `summary_final_n20.csv` | Direct mode, real 640x360 Aspen clip (2 Mbps CBR), 16-way parallel: loss10 / loss20 / bw1 x `fifo` / `keyframe(pb-ttl=2000)`, n=20 each, DUR=15 |
| `summary_sweep_ttl_loss10.csv` | Direct mode: loss10 `pb-ttl` in {1000,1500,2000,2500,3000,5000} plus fifo, n=20 |
| `summary_ablation_loss10.csv` | Direct mode: loss10 ablation `fifo / prio / ttl / keyframe500 / keyframe2000`, n=20 |
| `summary_sensitivity_loss20.csv` | Direct mode: loss20 sensitivity `fifo / ttl1000 / ttl2000 / ttl3000 / prio64+ttl1000`, n=20 |
| `compare_bw1_ttl2000.csv` | Direct mode: bw1 `fifo` vs `keyframe(ttl2000)`, n=8 each, DUR=15 |
| `compare_final_loss10.csv` / `compare_final_loss20.csv` | LAPS relay mode (stock, no propagation patches): `fifo` vs `keyframe(ttl2000)`, n=8 / n=5 (small-sample negative result) |
| `compare_final_stock_n20.csv` | LAPS relay mode (stock, no propagation patches): loss10 / loss20 x `fifo` / `keyframe(ttl2000)`, n=20 each, DUR=15 |
| `summary_relay_patched_n20.csv` | LAPS relay mode with object-priority/TTL propagation patches (`LAPS_RELAY_TTL_POLICY=1` for keyframe): loss10 / loss20 x `fifo` / `keyframe`, n=20 each, DUR=15 |
| `psnr_summary.csv` | Freeze-aware PSNR/SSIM group summary (mean and std) for the three server batches |
| `psnr_summary_relay_patched.csv` | Freeze-aware PSNR/SSIM group summary for the patched relay n=20 batch |
| `summary_relay_patched_n50.csv` | LAPS relay patched, n=50 replication: loss10 / loss20 x `fifo` / `keyframe`, DUR=15 |
| `summary_uniform_baseline_n20.csv` | Direct mode, n=20: loss10 / loss20 x `fifo` / `keyframe2000` / `uniform2000` (all-object TTL=2000 ms) |
| `summary_adaptive_ttl_n20.csv` | Direct mode, n=20: loss10 / loss20 x `fifo` / `keyframe2000` / `adaptive` (`--adaptive-ttl`) |
| `summary_seq_aspen_2M_ttl1k.csv` / `_4M_ttl1k.csv` / `_8M_ttl1k.csv` | 1080p real NTIA/ITS Aspen at 2/4/8 Mbps, loss10 / bw2 x `ttl1000` (main real-1080p config), n=10, DUR=15 |
| `summary_seq_redkayak_4M_ttl1k.csv` | 1080p real NTIA/ITS RedKayak 4 Mbps, loss10 x `ttl1000`, n=10, DUR=15 |
| `summary_seq_aspen_2M_ttl1k_n20.csv` / `_4M_ttl1k_n20.csv` / `_8M_ttl1k_n20.csv` | 1080p real Aspen at 2/4/8 Mbps, loss10 / bw2 x `fifo` / `ttl1000`, n=20 each, DUR=15 |
| `summary_seq_redkayak_4M_ttl1k_n20.csv` | 1080p real RedKayak 4 Mbps, loss10 x `fifo` / `ttl1000`, n=20, DUR=15 |
| `summary_dropcap_640_n20.csv` | Direct mode, 640x360, n=20: loss10 / loss20 x `fifo` / `keyframe2000` / `adaptive` / `adaptive_cap50` (GOP drop-ratio cap `--pb-drop-cap 0.5`) |
| `summary_dropcap_aspen2M_loss10_n10.csv` / `_n20.csv` | 1080p Aspen 2 Mbps loss10 drop-cap ablation: `fifo`, `ttl1000`, `ttl2000` (+ cap30/cap50 at n=10), `adaptive`, `adaptive_cap50`, n=10 / n=20 |
| `summary_cc_640_n20.csv` | 640x360 n=20 congestion-control comparison: loss10 / loss20 / bw1 x `fifo_bbr`, `keyframe_bbr`, `fifo_c4`, `keyframe_c4`, `keyframe_cubic` |
| `summary_cc_aspen2M_1080p_n10.csv` / `_n20.csv` | 1080p Aspen 2 Mbps congestion-control comparison: loss10 / bw2 x `fifo_bbr`, `keyframe_bbr`, `fifo_c4`, `keyframe_c4_ttl1k`, `keyframe_c4_ttl2k`, n=10 / n=20 |
| `summary_seq_aspen_2M.csv` / `_4M.csv` / `_8M.csv`, `summary_seq_redkayak_4M.csv` | Same real sequences with `keyframe(ttl2000)` comparison batch (bimodal on Aspen 2M loss10) |
| `summary_seq_aspen_2M_ttl.csv` | 1080p Aspen 2 Mbps loss10 TTL sweep: `fifo`, `ttl1000..5000`, `adaptive`, n=10, DUR=15 |
| `summary_multisub_loss10_bw1.csv` / `summary_multisub_loss10_loss20.csv` | Multi-subscriber mixed links (two subscribers per publisher), n=10, DUR=15 |
| `psnr_summary_extra.csv` | Freeze-aware PSNR/SSIM summaries for the extra batches above (including multi-subscriber) |
| `summary_e2e_netem_n10.csv` | Kernel tc netem (n=10, DUR=12 s): LL-HLS / WebRTC per-frame latency, effective fps, freeze fraction, PSNR_t |
| `summary_moq_netem_direct_n10.csv` | Kernel tc netem (n=10, DUR=12 s): direct MoQ fifo / keyframe(ttl2000) latency and PSNR_t |
| `summary_moq_netem_relay_n10.csv` | Kernel tc netem (n=10, DUR=12 s): patched LAPS relay fifo / keyframe(ttl2000) latency and PSNR_t |
| `summary_e2e_1080p2M_n5.csv` | Kernel tc netem 1080p Aspen 2 Mbps (n=5, DUR=12 s): LL-HLS / WebRTC loss10 and bw2 latency, fps, freeze, PSNR_t |
| `summary_e2e_1080p4M_n5.csv` | Kernel tc netem 1080p Aspen 4 Mbps (n=5, DUR=12 s): LL-HLS / WebRTC loss10 and bw2 |
| `summary_e2e_1080p2M_multisub_n3.csv` | Kernel tc netem 1080p Aspen 2 Mbps, two subscribers (loss10+bw1, n=3): LL-HLS / WebRTC per-subscriber metrics |
| `summary_prefix_640_n10.csv` | Direct mode 640x360 n=10 static GOP-prefix scan: loss20 / bw1 x fifo, keyframe ttl1k/2k, prefix 8/12/16/20/24, prefix12+ttl1k |
| `summary_abudget_final_640_n20.csv` | 640x360 n=20 adaptive GOP-prefix budget (EWMA pacing rate): loss10 / loss20 / bw1 x fifo, kf ttl1k/2k, kf+C4 ttl2k, static p10, adaptive margins 0.85/0.9/0.95, adaptive+C4, adaptive ttl1k |
| `summary_abudget_sweep_bw1_n20.csv` | 640x360 bw1 n=20 margin sweep: adaptive margins 0.95/0.98/1.0 with ttl2k/5k and C4 |
| `summary_abudget_aspen2M_1080p_n20.csv` | 1080p Aspen 2 Mbps n=20 adaptive prefix on loss10 / bw2: fifo, kf BBR/C4 ttl1k/2k, adaptive EWMA/C4 |
| `summary_aquant_640_n20.csv` | 640x360 n=20 quantile pacing-rate estimator (q=0.5/0.75) with adaptive prefix, loss10 / loss20 / bw1 |
| `summary_aquant90_640_n20.csv` | 640x360 n=20 q=0.9 C4/TTL2k and EWMA margin=1.0 C4/TTL2k adaptive prefix, loss10 / loss20 / bw1 |
| `prefix_stats_adaptive.csv` | Per-GOP adaptive prefix decision summary (mean/p10/p90 prefix, truncated fraction, rate, budget) |
| `prefix_by_gop.csv` | Per-GOP adaptive prefix mean/p10/p90 and pacing rate across runs (input for `fig_prefix_gop`) |
| `psnr_summary_dgram_n20_usable.csv` | Freeze-aware PSNR/SSIM summary for the runnable subset of the `dgram_n20` loss10/loss20 batches (raw datagram/hybrid runs yield few decodable frames) |
| `psnr_summary_multiflow_n10.csv` / `psnr_summary_multiflow_n20.csv` | Freeze-aware PSNR/SSIM summaries for the multi-flow batches |
| `psnr_summary_scenario_n30.csv` / `psnr_summary_scenario_1080p_n20.csv` | Freeze-aware PSNR/SSIM summaries for the extended fluct/bursty scenario batches |

## Notes on data provenance and coverage

- Raw per-run artifacts (`objects.csv`, `frames.csv`, `psnr.json`, `recv.h264`, `pub_trace.csv`) are kept on the experiment server under `~/kf-exp/` (the `dir` column of each summary row records the run directory); they are not committed to this repository. Independent re-verification therefore requires access to that archive or a rerun with the scripts in `testbed/`.
- The archived batches (2026-12-22 to 2026-12-26) were produced while the runners passed a fixed `--seed 1` to `moq-shaper`. The runners now vary the shaper seed by repetition (`--seed-base`, rep `r` uses `seed_base + r - 1`; multi-subscriber adds `100 * subscriber_index`) and record it in the new optional `seed` column. Re-run an archived batch if strictly independent impairment seeds are required; the stored inferential p-values in `stats_tests.csv` treat repetitions as independent and predate this change.
- PSNR aggregation (`testbed/analysis/psnr_json_summary.py`) excludes runs with a recorded JSON error or `timeline_len > 1200`; the reduced `n` column reflects this. Use `--excluded-out excluded.csv` to list every excluded run and reason. Batches without a `psnr_summary*` file (for example `summary_dgram_n10.csv`, `summary_prefix_640_n10.csv`, `summary_abudget_sweep_bw1_n20.csv`, and the kernel-netem `summary_moq_netem_*.csv` files) have no committed PSNR aggregate.

## Columns (`summary_*.csv`)

`profile,mode,rep,objects,bytes,p50_ms,p95_ms,kf_p50_ms,kf_p95_ms,pub_frames,sub_rc,dir`

Newly generated runs also include an optional `seed` column recording the `moq-shaper` seed used for that repetition; archived CSVs predate it.

- `objects`: objects received by the subscriber; `p50_ms` / `p95_ms`: end-to-end latency percentiles over all objects (SEI timestamps)
- `kf_p50_ms` / `kf_p95_ms`: latency percentiles over `subgroup_id == 0` objects (I frames in keyframe modes)
- `sub_rc`: subscriber exit code; 0 means normal

## Reproduction

- Direct mode: `testbed/cpp/run_cpp_test.sh`, `compare_loss10.sh`
- Parallel direct mode: `testbed/cpp/server_matrix.py`
- LAPS relay: `testbed/cpp/run_relay_test.sh`, `compare_relay.sh`; parallel server runner: `testbed/cpp/server_relay_matrix.py`
- Multi-subscriber: `testbed/cpp/server_multisub_matrix.py`
- PSNR/SSIM: `testbed/analysis/psnr_align.py` / `psnr_dirs.py` (for 1080p set `PSNR_WIDTH=1920 PSNR_HEIGHT=1080` and the sequence `PSNR_SRC_RAW`; SSIM is evaluated on a ~360p strided scale). Per-tag aggregates: `python3 testbed/analysis/psnr_json_summary.py <root> <tag> [--excluded-out excluded.csv]` (excluded runs are logged to stderr and the optional CSV)
- Per-GOP prefix summary: `testbed/analysis/prefix_gop_summary.py` (writes `prefix_by_gop.csv` from `--prefix-trace` files; figure 6 in `make_figures.py`)
- Test media: `testbed/scripts/make_test_media.py` (NTIA/ITS Y4M -> 640x360 and 1080p H.264 plus decoded `.gray` references)
- Kernel netem and HLS/WebRTC baselines: `testbed/e2e/run_e2e_matrix.py`, `run_moq_netem.py`, `sei_pub.py`, `hls_client.py`, `webrtc_client.py`, `analyze_e2e.py`, `analyze_moq_netem.py`; see `testbed/e2e/README.md`
