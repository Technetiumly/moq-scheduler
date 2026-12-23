# Experiment Results Summary

Raw per-run artifacts (`recv.h264`, `objects.csv`, `psnr.json`, etc.) are large and kept outside
this repository. This directory keeps only summary CSVs for the paper and reproducibility checks.

## Files

| File | Description |
| --- | --- |
| `summary_final_n20.csv` | Direct mode, 16-way parallel: loss10 / loss20 / bw1 x `fifo` / `keyframe(pb-ttl=2000)`, n=20 each, DUR=15 |
| `summary_sweep_ttl_loss10.csv` | Direct mode: loss10 `pb-ttl` in {1000,1500,2000,2500,3000,5000} plus fifo, n=20 |
| `summary_ablation_loss10.csv` | Direct mode: loss10 ablation `fifo / prio / ttl / keyframe500 / keyframe2000`, n=20 |
| `summary_sensitivity_loss20.csv` | Direct mode: loss20 sensitivity `fifo / ttl1000 / ttl2000 / ttl3000 / prio64+ttl1000`, n=20 |
| `compare_bw1_ttl2000.csv` | Direct mode: bw1 `fifo` vs `keyframe(ttl2000)`, n=8 each, DUR=15 |
| `compare_final_loss10.csv` / `compare_final_loss20.csv` | LAPS relay mode (stock, no propagation patches): `fifo` vs `keyframe(ttl2000)`, n=8 / n=5 (small-sample negative result) |
| `summary_relay_patched_n20.csv` | LAPS relay mode with object-priority/TTL propagation patches (`LAPS_RELAY_TTL_POLICY=1` for keyframe): loss10 / loss20 x `fifo` / `keyframe`, n=20 each, DUR=15 |
| `psnr_summary.csv` | Freeze-aware PSNR/SSIM group summary (mean and std) for the three server batches |
| `psnr_summary_relay_patched.csv` | Freeze-aware PSNR/SSIM group summary for the patched relay n=20 batch |

## Columns (`summary_*.csv`)

`profile,mode,rep,objects,bytes,p50_ms,p95_ms,kf_p50_ms,kf_p95_ms,pub_frames,sub_rc,dir`

- `objects`: objects received by the subscriber; `p50_ms` / `p95_ms`: end-to-end latency percentiles over all objects (SEI timestamps)
- `kf_p50_ms` / `kf_p95_ms`: latency percentiles over `subgroup_id == 0` objects (I frames in keyframe modes)
- `sub_rc`: subscriber exit code; 0 means normal

## Reproduction

- Direct mode: `testbed/cpp/run_cpp_test.sh`, `compare_loss10.sh`
- Parallel direct mode: `testbed/cpp/server_matrix.py`
- LAPS relay: `testbed/cpp/run_relay_test.sh`, `compare_relay.sh`; parallel server runner: `testbed/cpp/server_relay_matrix.py`
