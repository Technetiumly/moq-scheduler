# Keyframe-Aware Scheduling Prototype (libquicr, C++)

C++20 prototype built on [`Quicr/libquicr`](https://github.com/Quicr/libquicr) (MoQ draft-18,
picoquic). It uses MoQ object fields (`subgroup_id`, `priority`, `ttl`, `track_mode`) to study
frame-aware object scheduling under lossy/rate-limited networks.

## Files

- `kf_common.h`: Annex-B parsing and SEI timestamp insertion/parsing
- `kf_publisher.cpp`: libquicr server-mode direct publisher (no relay), or client mode with `--relay`
- `kf_subscriber.cpp`: subscriber; writes frames in `(group_id, object_id)` order and per-object latency
- `run_cpp_test.sh`: single test (optional `moq-shaper` impairment)
- `compare_loss10.sh`: repeated `fifo` vs `keyframe` comparison
- `run_relay_test.sh` / `compare_relay.sh`: LAPS relay mode (publisher -> relay -> [shaper] -> subscriber)
- `server_matrix.py`: parallel direct-mode runner for multi-core hosts (private port pair and run dir per lane)
- `server_relay_matrix.py`: parallel relay-mode runner (private relay/shaper/peer ports per lane)
- `server_multisub_matrix.py`: parallel multi-subscriber runner (one publisher + K subscribers with independent shapers)
- `patches/`: libquicr/LAPS patches for object-priority/TTL propagation in relay mode
- `CMakeLists.txt`

## Policies

| Frame type | subgroup | priority | TTL | Notes |
| --- | --- | --- | --- | --- |
| I frame (IDR) | 0 | 0 | 5000 ms | `EndSubgroup` immediately after publish |
| P/B frames | 1 | 127 | 500 ms by default (tunable with `--pb-ttl`) | expired objects dropped |

`--mode fifo` uses priority 127 / TTL 5000 / subgroup 0 for all objects (baseline).

Note: in the current libquicr send path, transport scheduling uses the handler-level
priority rather than the per-object header priority; our ablation shows the overall latency
gain comes mainly from TTL-expiry dropping rather than priority or subgroup priority.

## Build

```bash
# 1) Build libquicr (C++20)
git clone --depth 1 https://github.com/Quicr/libquicr /root/libquicr
cd /root/libquicr
cmake -B build -DQUICR_BUILD_EXAMPLES=OFF -DQUICR_BUILD_TESTS=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build build -j8
cmake --install build --prefix /root/libquicr-install

# 2) Build the prototype
cp -r testbed/cpp /root/kf-moq
cd /root/kf-moq
cmake -B build -DCMAKE_PREFIX_PATH=/root/libquicr-install
cmake --build build -j8
```

## Run

```bash
MODE=fifo     PROFILE=loss10 DUR=15 bash run_cpp_test.sh
MODE=keyframe PROFILE=loss10 DUR=15 bash run_cpp_test.sh
REPS=8 PROFILE=loss10 DUR=15 bash compare_loss10.sh
```

`PROFILE`: `clean / loss10 / loss20 / bw1 / bw2`, injected by `moq-shaper` (loss profiles have
no rate limit to avoid stalling the handshake).

Impairment seeds: single-run shell scripts accept `SEED` (default 1); `compare_loss10.sh` and
`compare_relay.sh` derive it from `SEED_BASE + rep - 1`; the parallel runners accept
`--seed-base` (default 1) and use `seed_base + rep - 1` per repetition (multi-subscriber adds
`100 * subscriber_index`), so repeated runs do not share one fixed shaper seed. The seed is
recorded in the optional `seed` column of newly written summary CSVs; archived CSVs were
produced with the earlier fixed `--seed 1` and do not carry that column.

## Results

All results below use DUR=15 s unless noted. `PSNR_t` / `SSIM_t` are freeze-aware timeline
metrics; `kf` denotes subgroup-0 objects (I frames in keyframe modes).

### Main comparison (n=20, server-parallel)

| Profile | Mode | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| loss10 | fifo | 301.5 | 1027.9 ms | 4264.5 ms | n/a | 24.33 | 0.189 | 83.56 | 0.8943 |
| loss10 | **keyframe(ttl2000)** | 302.4 | **649.1 ms** | **1930.8 ms** | 720.6 / 1349.5 ms | 22.12 | 0.263 | 78.28 | 0.8887 |
| loss20 | fifo | 76.2 | 2590.6 ms | 5357.5 ms | n/a | 7.04 | 0.765 | 37.66 | 0.6311 |
| loss20 | **keyframe(ttl2000)** | 69.5 | **1208.5 ms** | **4492.3 ms** | 3960.9 / 6381.4 ms | 5.74 | 0.817 | 32.98 | 0.5770 |
| bw1 | fifo | 173.9 | 2717.7 ms | 5061.8 ms | n/a | 14.34 | 0.522 | 57.09 | 0.7293 |
| bw1 | **keyframe(ttl2000)** | 169.4 | **1080.8 ms** | **2241.3 ms** | 1239.8 / 1900.9 ms | 12.83 | 0.572 | 53.98 | 0.7500 |

Mean latency drops: loss10 p50 -36.9% / p95 -54.7%, loss20 -53.3% / -16.1%, bw1 -60.2% / -55.7%; received object counts stay close to fifo (loss20 69.5 vs 76.2). Loss20 p95 gain is small because the real-video keyframe p95 reaches 6381.4 ms. Real 640x360 video quality cost is larger: PSNR_t changes are -5.28/-3.11/-4.68 dB (std 3.5-4.8 dB), SSIM_t 0.8887/0.7500/0.5770.

### TTL sweep (loss10, n=20)

| Mode | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fifo | 305.8 | 1041.3 ms | 4271.9 ms | n/a | 24.57 | 0.181 | 84.16 | 0.8972 |
| keyframe ttl=1000 | 288.4 | 479.9 ms | 1031.5 ms | 634.4 / 966.9 ms | 20.62 | 0.313 | 74.27 | 0.8641 |
| keyframe ttl=1500 | 300.7 | 545.4 ms | 1491.7 ms | 648.4 / 1176.1 ms | 21.91 | 0.270 | 77.72 | 0.8861 |
| keyframe ttl=2000 | 299.9 | 614.4 ms | 1921.7 ms | 700.1 / 1299.8 ms | 21.88 | 0.271 | 77.49 | 0.8767 |
| keyframe ttl=2500 | 297.7 | 682.0 ms | 2375.2 ms | 759.2 / 1453.5 ms | 22.17 | 0.261 | 78.30 | 0.8831 |
| keyframe ttl=3000 | 297.2 | 808.3 ms | 2825.2 ms | 851.3 / 1628.8 ms | 22.29 | 0.257 | 78.64 | 0.8861 |
| keyframe ttl=5000 | 311.9 | 752.4 ms | 4116.8 ms | 778.6 / 1578.1 ms | 24.99 | 0.167 | 85.50 | 0.9104 |

Shorter TTL trades quality for latency. Relative to fifo (84.16 dB), PSNR_t changes are -9.89, -6.44, -6.67, -5.86, -5.52, +1.34 dB for ttl 1000/1500/2000/2500/3000/5000. On real content, pb-ttl 2000-2500 ms reduces p95 by 44-49% with 5.9-6.7 dB loss; ttl1000 gives the lowest p95 (-76%) at a larger cost, while ttl5000 is quality-first (p95 only -3.6%).

### Ablation (loss10, n=20)

| Mode | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fifo | 309.1 | 832.9 ms | 4289.0 ms | n/a | 24.65 | 0.178 | 84.47 | 0.9050 |
| prio (priority + subgroup only) | 303.4 | 901.5 ms | 4298.4 ms | 863.0 / 1542.4 ms | 24.47 | 0.184 | 84.10 | 0.8996 |
| ttl (500 ms TTL only) | 274.9 | 396.3 ms | 622.2 ms | n/a | 19.06 | 0.365 | 69.54 | 0.8105 |
| keyframe (prio + 500 ms) | 289.4 | 326.3 ms | 618.0 ms | 495.9 / 797.4 ms | 20.28 | 0.325 | 73.04 | 0.8477 |
| keyframe + pb-ttl=2000 | 300.8 | 652.2 ms | 1951.5 ms | 708.3 / 1343.9 ms | 21.99 | 0.267 | 77.89 | 0.8840 |

The overall latency gain comes mainly from TTL-expiry dropping; `prio` alone does not improve
overall p95 (its mean is within batch standard deviation of fifo).

### Sensitivity (loss20, n=20)

| Mode | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fifo | 67.3 | 3034.3 ms | 5516.1 ms | n/a | 6.18 | 0.794 | 35.53 | 0.6233 |
| keyframe ttl=1000 | 63.3 | 866.3 ms | 3479.8 ms | 2899.7 / 4306.2 ms | 5.18 | 0.836 | 32.52 | 0.6136 |
| **keyframe ttl=2000** | 74.2 | **1192.8 ms** | **4389.1 ms** | 3935.3 / 6494.4 ms | 6.18 | 0.801 | 34.55 | 0.5903 |
| keyframe ttl=3000 | 73.8 | 1564.1 ms | 4829.7 ms | 4655.4 / 8110.6 ms | 6.02 | 0.810 | 33.37 | 0.5749 |
| keyframe prio=64, ttl=1000 | 65.8 | 837.9 ms | 3473.1 ms | 2929.6 / 4231.4 ms | 5.39 | 0.829 | 32.99 | 0.6122 |

Under loss20, real-video keyframe-tail latency narrows the p95 gain: ttl2000 gives p50 -60.7%, p95 -20.4%, PSNR_t -0.98 dB with objects close to fifo (74.2 vs 67.3); ttl1000 gives lower latency (p50 -71.5%, p95 -36.9%) but PSNR_t -3.01 dB.

### Earlier n=8 batches (DUR=15)

| Profile | Mode | n | Objects | p50 | p95 | Keyframe p95 |
| --- | --- | --- | --- | --- | --- | --- |
| loss10 | fifo | 7 | 212.1 | 827.9 ms | 3030.8 ms | n/a |
| loss10 | keyframe | 8 | 177.4 | 268.8 ms | 496.9 ms | 434.6 ms |
| loss20 | fifo | 6 | 72.0 | 1316.8 ms | 3947.2 ms | n/a |
| loss20 | keyframe | 8 | 55.5 | 566.2 ms | 845.5 ms | 1069.7 ms |
| bw1 | fifo | 8 | 154.9 | 1975.1 ms | 4647.8 ms | n/a |
| bw1 | keyframe | 8 | 121.8 | 442.3 ms | 655.9 ms | 528.2 ms |

Quality for these runs: loss10 fifo PSNR_t 84.83 / keyframe 86.20, loss20 fifo 56.75 /
keyframe 41.05 (P/B starvation), bw1 fifo 60.16 / keyframe 59.57. These older results motivated
the tuned `pb-ttl=2000` configuration used in the n=20 experiments.

## Adaptive TTL and uniform-TTL baseline (direct mode)

`kf_publisher --adaptive-ttl` samples QUIC connection metrics every 500 ms
(`srtt_us`, `tx_in_transit_bytes`/`tx_cwin_bytes`) through
`Session::Callbacks::MetricsSampled` and computes an EWMA pressure; P/B TTL is
`clamp(3200 - 2200*pressure - RTT penalties, 1000, 3000) ms` while keyframes stay 5000 ms.
A uniform-TTL baseline sets TTL=2000 ms for all objects (`ttl` mode with
`--i-ttl 2000 --pb-ttl 2000`).

| Profile | Mode | Objects | p50 (ms) | p95 (ms) | Keyframe p95 (ms) | PSNR_t |
| --- | --- | --- | --- | --- | --- | --- |
| loss10 | fifo | 303.6 | 1037.4 | 4262.1 | n/a | 83.74 |
| loss10 | keyframe(ttl2000) | 298.8 | 641.5 | 1938.7 | 1395.6 | 77.36 |
| loss10 | adaptive | 291.7 | 558.4 | 1431.7 | 1070.5 | 75.25 |
| loss20 | fifo | 71.2 | 2993.6 | 5379.4 | n/a | 36.50 |
| loss20 | keyframe(ttl2000) | 68.8 | 1256.2 | 4550.4 | 6740.1 | 32.63 |
| loss20 | adaptive | 77.5 | 1094.0 | 3389.0 | 4835.4 | 35.69 |

Separate uniform-TTL batch (n=20): loss10 uniform p50/p95 739.1/1945.9 ms, PSNR_t 77.56 (fifo 81.48), keyframe p95 1945.9 ms vs keyframe-aware 631.3/1939.6 ms, PSNR_t 77.21, keyframe p95 1296.6 ms; loss20 uniform 1539.6/2468.4 ms, PSNR_t 33.62, 64.3 objects vs keyframe-aware 1250.5/4070.5 ms, PSNR_t 34.26, 75.3 objects.

### GOP drop-ratio cap (`--pb-drop-cap`)

`--pb-drop-cap <0..1>` limits the fraction of each GOP's P/B frames that may carry the short
TTL; the remaining P/B frames keep the keyframe TTL (5000 ms). With `--adaptive-ttl` the cap
applies to the dynamic TTL. n=20 results:
- 640x360: loss10 adaptive 537.4/1407.9 ms, PSNR_t 76.01; adaptive_cap50 582.2/1688.6 ms,
  PSNR_t 76.38 (no latency benefit); loss20 adaptive 1070.9/4227.0 ms, PSNR_t 33.52;
  adaptive_cap50 1823.2/6368.2 ms, PSNR_t 37.62 (+4.1 dB, but slower than fifo p95 5337 ms).
- 1080p Aspen 2 Mbps loss10 n=20: ttl1000 293.9/1020.6 ms, PSNR_t 80.75 +- 14.21 dB (2/20
  collapse runs); adaptive 349.7/1431.5 ms, 73.22 +- 21.34 dB (5/20); adaptive_cap50
  366.7/1496.4 ms, 77.42 +- 18.09 dB (3/20); ttl2000 392.3/1886.3 ms, 67.37 +- 24.24 dB (8/20).
  The cap reduces but does not eliminate adaptive bimodality; `ttl1000` remains the most stable
  real-1080p configuration.

### QUIC congestion control (`--cc`)

`--cc bbr|c4|cubic|newreno` selects the picoquic congestion controller (default BBR). On
loss-only profiles C4 interacts strongly with keyframe-aware scheduling: 640x360 n=20
`keyframe(ttl2000)+C4` gives loss10 p50/p95 273.6/838.5 ms, 441.8 objects, PSNR_t 98.88 dB
(BBR keyframe 666.6/1945.6 ms, 78.09 dB) and loss20 1075.9/2080.3 ms, 241.2 objects,
66.65 dB (BBR keyframe 1289.5/4170.3 ms, 34.26 dB). On bw1 C4 is neutral (1064.5/2204.9 ms
vs 1074.9/2223.5 ms). 1080p Aspen 2 Mbps loss10 n=20: `keyframe(ttl2000)+C4`
183.3/692.9 ms, 446.6 objects, 98.86 dB; `keyframe(ttl1000)+C4` 183.8/603.5 ms, 439.0
objects, 97.73 dB; BBR keyframe 281.2/964.6 ms, 340.6 objects, 79.72 dB. CUBIC is
intermediate; NewReno is worse. `fifo+C4` matches `fifo+BBR` (93.95 vs 94.02 dB), so the
win comes from the scheduling/priority interaction under loss, not C4 alone.

### Dependency-aware GOP-prefix budget (`--pb-prefix`, `--adaptive-prefix`)

`--pb-prefix N` publishes only the first N P/B objects of every GOP (a contiguous, decodable
prefix; `--pb-ttl` controls what happens to the surviving prefix). `--adaptive-prefix` instead
chooses the prefix at each GOP boundary: it scans the encoded GOP and keeps the longest
contiguous P/B prefix whose bytes fit in `margin * R_est * T_GOP` (`--prefix-margin`, default
0.9), where `R_est` comes from the picoquic pacing rate reported in
`ConnectionMetrics::quic.tx_rate_bps`. `--pb-prefix` is the first-GOP fallback.
`--prefix-rate-quantile q` estimates `R_est` as the q-quantile of the last 12 pacing samples
(default 0 = EWMA, which follows every loss-induced pacing dip). `--prefix-trace` records the
per-GOP decision; `testbed/analysis/prefix_stats.py` summarizes it.

640x360 n=20 (`summary_abudget_final_640_n20.csv`, `summary_abudget_sweep_bw1_n20.csv`,
`summary_aquant_640_n20.csv`, `summary_aquant90_640_n20.csv`, PSNR in `psnr_summary_extra.csv`):
- **bw1**: adaptive is a latency-quality knob. `adaptive(margin=1.0, ttl2000, C4)` gives
  808.2/1838.3 ms, 172.9 objects, PSNR_t 53.11 dB vs `keyframe(ttl2000, C4)` 1066.2/2189.4 ms,
  167.7 objects, 53.39 dB (p50 -24%, p95 -16%, -0.28 dB). With BBR and long TTL,
  `adaptive(margin=1.0, ttl5000)` gives 764.4/1766.6 ms, PSNR_t 53.04 dB vs keyframe ttl2000
  1064.6/2222.5 ms, 53.92 dB. Static `p10` is 602.9/1221.0 ms, 50.76 dB. Prefix stats: bw1
  mean prefix 9.6-11.8 of 29, 100% of GOPs truncated.
- **loss20**: `adaptive(q=0.75, margin=0.9, ttl2000, C4)` gives 985.5/2001.2 ms, 227.1
  objects, 63.68 dB and `adaptive(q=0.9, margin=0.9, ttl2000, C4)` gives 1026.8/2049.5 ms,
  246.6 objects, 67.40 dB, both improving on `keyframe(ttl2000, C4)` 1074.9/2100.8 ms, 226.6
  objects, 63.33 dB (q=0.9: p50 -4.5%, p95 -2.4%, +4.1 dB). The q-quantile ignores transient
  loss-induced pacing dips and raises the mean prefix from 17.7 (EWMA) to 24.6.
- **loss10**: EWMA budget treats random loss as capacity loss (mean pacing 2.04 Mbps, prefix
  22.4, PSNR_t 78.48 dB for `adaptive(margin=0.9, ttl5000)`); `q=0.9, margin=0.9, ttl2000, C4`
  keeps mean prefix 27.6 (8.7% GOPs truncated) and 95.41 dB at 240.8/782.3 ms. The baseline
  `keyframe(ttl2000, C4)` remains best here (234.1/672.3 ms, 98.82 dB).

1080p Aspen 2 Mbps n=20 (`summary_abudget_aspen2M_1080p_n20.csv`): adaptive prefix lowers
latency but does not dominate `keyframe+C4+TTL`. On bw2, `adaptive(margin=0.9, ttl1000, BBR)`
gives 233.6/765.3 ms, PSNR_t 86.29 dB vs `keyframe(ttl1000, BBR)` 292.7/979.0 ms, 94.46 dB;
`keyframe(ttl2000, C4)` stays 419.7/1846.8 ms, 97.20 dB. On loss10, `keyframe(ttl2000, C4)`
is 195.8/798.6 ms, 98.84 dB vs `adaptive(margin=0.9, ttl2000, C4)` 184.9/769.1 ms, 91.18 dB.
The pacing-based budget is therefore complementary in the capacity-limited regime, while
loss-only profiles need a loss-robust rate quantile and short TTL/C4 to avoid over-truncation.

## 1080p real-sequence multi-bitrate (n=10, DUR=15 s)

Real 1080p sequences from the NTIA/ITS HDTV set (Aspen and RedKayak; 1920x1080, 30 fps,
570 frames/19 s; raw 4:2:2 YUV converted to yuv420p and encoded with libx264 CBR at GOP=30,
no B-frames, `aud=1`; see `testbed/media/DERF_NTIA_HDTV_Readme.txt` for the research-use
terms). Values below are fifo -> keyframe(ttl1000), the stable real-1080p configuration:

| Sequence | Profile | p50 (ms) | p95 (ms) | PSNR_t (dB) |
| --- | --- | --- | --- | --- |
| Aspen 2M | loss10 | 614.0 -> 292.5 | 3892.1 -> 972.1 | 93.71 -> 83.77 |
| Aspen 2M | bw2 | 761.1 -> 272.2 | 2205.7 -> 1013.9 | 97.19 -> 94.42 |
| Aspen 4M | loss10 | 2132.5 -> 564.9 | 4941.3 -> 1255.0 | 54.70 -> 49.20 |
| Aspen 4M | bw2 | 2368.0 -> 634.0 | 5044.6 -> 1190.6 | 62.33 -> 55.77 |
| Aspen 8M | loss10 | 3768.2 -> 1019.8 | 5784.4 -> 3885.3 | 29.88 -> 28.61 |
| Aspen 8M | bw2 | 3622.9 -> 846.2 | 5671.1 -> 2359.4 | 33.59 -> 31.89 |
| RedKayak 4M | loss10 | 2733.7 -> 660.0 | 5117.4 -> 1161.9 | 46.23 -> 44.19 |

Keyframe(ttl1000) reduces p50 by 52-77% and p95 by 33-77%; PSNR_t changes range from
-9.94 dB (Aspen 2M loss10) to -1.27 dB (other pairs -1.27 to -6.56 dB), with small variance
(PSNR_t sd 0.42-3.62 dB) and no bimodal collapse. Ttl2000 is less stable on real 1080p:
Aspen 2M loss10 gives only 60.48 +- 26.99 dB at freeze 0.452 +- 0.306. The ttl2000 real
batch remains in `summary_seq_{aspen,redkayak}_*.csv` for comparison.

The full fifo vs ttl1000 comparison was extended to n=20 (`summary_seq_*_ttl1k_n20.csv`):
p50 drops 57-76% and p95 drops 37-78%; PSNR_t becomes 93.77->80.96 (Aspen2M loss10),
97.38->93.73 (Aspen2M bw2), 55.40->49.74 / 61.60->55.09 (Aspen4M loss10/bw2),
30.94->28.84 / 33.60->32.17 (Aspen8M loss10/bw2), 46.74->45.39 (RedKayak4M loss10).

A TTL sweep on Aspen 2M loss10 (`summary_seq_aspen_2M_ttl.csv`, n=10) shows `ttl1000` is
stable and lowest-latency (269.7/955.0 ms, PSNR_t 84.95 +- 3.90 dB, freeze 0.177 +- 0.050),
`ttl5000` preserves quality (392.8/3427.3 ms, 91.16 +- 3.57 dB, freeze 0.103 +- 0.046),
while `ttl1500`--`ttl3000` and `adaptive` are bimodal (some runs 82--90 dB, others 25--44 dB
with freeze 0.64--0.85). Deployment should pick TTL by bitrate/content and add
drop-fraction caps or more stable queue feedback.

## Multi-subscriber heterogeneous links (n=10, DUR=15 s)

`server_multisub_matrix.py` runs one publisher and two subscribers with independent shapers
and private ports per lane. With loss10+bw1, keyframe scheduling reduces loss10 1130.4/4314.8 -> 551.2/1914.5 ms and bw1 2665.2/5080.1 -> 1054.9/2193.0 ms (PSNR_t -5.49/-3.10 dB). With loss10+loss20, reductions are 1282.4/4524.0 -> 674.6/1956.5 ms and 2760.2/5562.2 -> 1103.0/3911.2 ms (PSNR_t -5.65/-0.86 dB). Both subscribers benefit simultaneously.

## LAPS relay mode

`kf_publisher --relay moqt://127.0.0.1:33435` connects to a `Quicr/laps` relay; the shaper is
placed on the relay-to-subscriber side (33436 -> 33435). Scripts: `run_relay_test.sh`,
`compare_relay.sh`; parallel server runner: `server_relay_matrix.py`.

### Stock LAPS (no propagation patches, small-sample negative result)

Stock LAPS creates an outgoing publish handler per subscriber with a fixed default TTL
(`kDefaultObjectTtl=5000 ms`) and does not inherit the publisher's per-object `pb-ttl`/priority.
The TTL lever is therefore lost in relay mode:

| Profile | Mode | n | Objects | p50 | p95 | Keyframe p50/p95 |
| --- | --- | --- | --- | --- | --- | --- |
| loss10 | fifo | 8 | 294.0 | 809.7 ms | 4206.1 ms | n/a |
| loss10 | keyframe | 8 | 294.0 | 735.6 ms | 4102.9 ms | 830.8 / 1782.5 ms |
| loss20 | fifo | 5 | 76.2 | 2680.2 ms | 4982.2 ms | n/a |
| loss20 | keyframe | 5 | 82.8 | 1579.6 ms | 5466.7 ms | 3935.4 / 8720.2 ms |

Setting LAPS `-t/--object_ttl 2000` triggers `TTL is greater than max duration` because
`time_queue_max_duration = object_ttl * 2` falls below the outgoing default TTL.

### Patched LAPS: object-priority/TTL propagation (n=20, server-parallel)

`patches/` extends the libquicr send path to honor per-object `priority` and lets LAPS carry a
policy TTL derived from subgroup priority (`priority <= 10`: 5000 ms; otherwise 2000 ms) when
`LAPS_RELAY_TTL_POLICY=1`. `run_relay_test.sh` enables it for non-fifo modes and leaves fifo at
the relay default (`LAPS_RELAY_TTL_POLICY=0`) for a fair baseline.

| Profile | Mode | n | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| loss10 | fifo | 20 | 304.2 | 1019.3 ms | 4285.8 ms | n/a | 23.88 | 0.204 | 82.37 | 0.8914 |
| loss10 | **keyframe(ttl2000)** | 20 | 302.3 | **591.4 ms** | **1833.5 ms** | 665.3 / 1219.6 ms | 22.02 | 0.266 | 77.79 | 0.8757 |
| loss20 | fifo | 20 | 75.4 | 2521.4 ms | 4921.8 ms | n/a | 7.00 | 0.767 | 37.46 | 0.6221 |
| loss20 | **keyframe(ttl2000)** | 20 | 68.8 | **1094.3 ms** | **3978.8 ms** | 3451.4 / 5634.3 ms | 5.82 | 0.811 | 33.99 | 0.6002 |

With propagation, relay mode recovers substantial gains: loss10 p50 -42.0% / p95 -57.2% (PSNR_t 82.37 -> 77.79, -4.58 dB), loss20 p50 -56.6% / p95 -19.2% (PSNR_t 37.46 -> 33.99, -3.47 dB); object counts stay close to fifo and the loss20 p95 gain is limited by the real-video keyframe tail. An n=50 replication (`summary_relay_patched_n50.csv`, PSNR in `psnr_summary_extra.csv`) gives loss10 960.6/4160.0 -> 588.3/1833.3 ms (PSNR_t 82.03 -> 77.03) and loss20 2506.7/5004.6 -> 1107.9/4152.7 ms (PSNR_t 37.68 -> 33.77).

Note: this mapping is experimental because MoQ draft-18 does not carry a per-object TTL field
on the wire; a standards-track solution would carry or explicitly map TTL/priority across hops.

Build note: LAPS pins libquicr `3665dbc`; local dependencies (picoquic/picotls/timeq/spdlog/
moq-fabric) can be reused via `-DCPM_..._SOURCE` CMake overrides.

## Kernel tc netem validation and HLS/WebRTC baselines

`testbed/e2e/` contains the Linux veth/network-namespace runner with `tc netem` downlink
shaping, the `/root/kf-moq` direct/relay runs (`run_moq_netem.py`), and the MediaMTX LL-HLS /
WebRTC end-to-end runners (`run_e2e_matrix.py`). Under kernel netem, loss20 and bw1 reproduce the keyframe gains on both direct and relay paths (loss20 direct/relay p50 -49.8%/-57.6%, p95 -55.4%/-55.9%; bw1 direct/relay p50 -58.6%/-58.9%, p95 -56.2%/-56.0%); loss10 p95 is unstable under real-content random loss.
See `testbed/e2e/README.md` for the exact profiles, script usage and results.
