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

## Results

All results below use DUR=15 s unless noted. `PSNR_t` / `SSIM_t` are freeze-aware timeline
metrics; `kf` denotes subgroup-0 objects (I frames in keyframe modes).

### Main comparison (n=20, server-parallel)

| Profile | Mode | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| loss10 | fifo | 328.1 | 1018.9 ms | 3950.4 ms | n/a | 23.68 | 0.211 | 82.59 | 0.9767 |
| loss10 | **keyframe(ttl2000)** | 320.5 | **627.5 ms** | **1943.2 ms** | 476.0 / 630.6 ms | 22.58 | 0.247 | 79.62 | 0.9726 |
| loss20 | fifo | 97.1 | 2136.2 ms | 5275.3 ms | n/a | 7.86 | 0.738 | 40.75 | 0.9144 |
| loss20 | **keyframe(ttl2000)** | 104.2 | **1067.7 ms** | **2293.5 ms** | 1440.4 / 2050.8 ms | 7.90 | 0.737 | 40.93 | 0.9150 |
| bw1 | fifo | 199.5 | 2281.2 ms | 5039.6 ms | n/a | 15.15 | 0.495 | 60.01 | 0.9421 |
| bw1 | **keyframe(ttl2000)** | 200.1 | **1044.3 ms** | **2173.9 ms** | 741.0 / 845.2 ms | 14.18 | 0.527 | 57.55 | 0.9399 |

Mean latency drops: loss10 p50 -38% / p95 -51%, loss20 -50% / -57%, bw1 -54% / -57%; received
object counts stay close to fifo (batch-dependent direction). Quality is batch-dependent:
loss10 PSNR_t is -2.97 dB (std 3.9) in this batch and -1.32 dB in the sweep batch, bw1 -2.46 dB,
loss20 +0.18 dB here and -1.66 dB in the sensitivity batch.

### TTL sweep (loss10, n=20)

| Mode | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fifo | 326.4 | 1156.3 ms | 4078.7 ms | n/a | 23.40 | 0.220 | 81.84 | 0.9758 |
| keyframe ttl=1000 | 320.1 | 505.5 ms | 1041.6 ms | 376.1 / 516.2 ms | 22.30 | 0.257 | 78.87 | 0.9713 |
| keyframe ttl=1500 | 321.8 | 582.1 ms | 1492.5 ms | 417.7 / 586.2 ms | 22.53 | 0.249 | 79.50 | 0.9725 |
| keyframe ttl=2000 | 326.6 | 656.6 ms | 1945.9 ms | 463.5 / 631.0 ms | 22.92 | 0.236 | 80.52 | 0.9741 |
| keyframe ttl=2500 | 327.7 | 690.0 ms | 2348.6 ms | 489.9 / 657.6 ms | 23.04 | 0.232 | 80.84 | 0.9747 |
| keyframe ttl=3000 | 328.1 | 753.5 ms | 2727.1 ms | 516.0 / 706.0 ms | 23.09 | 0.230 | 80.99 | 0.9750 |
| keyframe ttl=5000 | 323.6 | 877.1 ms | 4082.0 ms | 540.6 / 868.3 ms | 23.57 | 0.214 | 82.26 | 0.9760 |

Shorter TTL trades quality for latency. In this batch `pb-ttl` 2000-2500 ms loses 1.0-1.3 dB
PSNR_t; a second n=20 batch with ttl2000 shows 3.0 dB loss, so the interval is an empirical
tradeoff rather than a strict 2 dB guarantee.

### Ablation (loss10, n=20)

| Mode | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fifo | 332.8 | 987.4 ms | 3769.2 ms | n/a | 23.76 | 0.208 | 82.78 | 0.9771 |
| prio (priority + subgroup only) | 325.9 | 880.4 ms | 3982.2 ms | 544.5 / 879.8 ms | 23.43 | 0.219 | 81.91 | 0.9757 |
| ttl (500 ms TTL only) | 308.9 | 377.6 ms | 598.0 ms | n/a | 21.39 | 0.287 | 76.48 | 0.9679 |
| keyframe (prio + 500 ms) | 313.6 | 342.0 ms | 599.3 ms | 337.9 / 484.8 ms | 21.70 | 0.277 | 77.27 | 0.9687 |
| keyframe + pb-ttl=2000 | 327.6 | 651.0 ms | 1957.2 ms | 459.1 / 608.7 ms | 23.00 | 0.233 | 80.74 | 0.9745 |

The overall latency gain comes mainly from TTL-expiry dropping; `prio` alone does not improve
overall p95 (its mean is within batch standard deviation of fifo).

### Sensitivity (loss20, n=20)

| Mode | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fifo | 101.7 | 2154.2 ms | 5243.3 ms | n/a | 8.16 | 0.728 | 41.54 | 0.9154 |
| keyframe ttl=1000 | 93.0 | 816.7 ms | 1639.1 ms | 1020.3 / 1689.2 ms | 6.85 | 0.773 | 38.15 | 0.9114 |
| **keyframe ttl=2000** | 98.3 | **1127.1 ms** | **2322.3 ms** | 1512.3 / 2121.5 ms | 7.51 | 0.750 | 39.88 | 0.9133 |
| keyframe ttl=3000 | 97.5 | 1448.6 ms | 3342.1 ms | 2063.1 / 2765.3 ms | 7.87 | 0.738 | 40.76 | 0.9147 |
| keyframe prio=64, ttl=1000 | 93.5 | 820.1 ms | 1388.2 ms | 1047.0 / 1462.5 ms | 6.87 | 0.771 | 38.28 | 0.9116 |

Under loss20, `pb-ttl=2000` remains the most balanced: p50 -48%, p95 -56%, PSNR_t -1.66 dB.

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
| loss10 | fifo | 8 | 316.2 | 1085.0 ms | 4219.9 ms | n/a |
| loss10 | keyframe | 8 | 313.6 | 973.8 ms | 4065.6 ms | 546.2 / 950.6 ms |
| loss20 | fifo | 5 | 95.6 | 1916.4 ms | 5288.5 ms | n/a |
| loss20 | keyframe | 5 | 99.4 | 1712.6 ms | 5238.4 ms | 2828.8 / 3905.1 ms |

Setting LAPS `-t/--object_ttl 2000` triggers `TTL is greater than max duration` because
`time_queue_max_duration = object_ttl * 2` falls below the outgoing default TTL.

### Patched LAPS: object-priority/TTL propagation (n=20, server-parallel)

`patches/` extends the libquicr send path to honor per-object `priority` and lets LAPS carry a
policy TTL derived from subgroup priority (`priority <= 10`: 5000 ms; otherwise 2000 ms) when
`LAPS_RELAY_TTL_POLICY=1`. `run_relay_test.sh` enables it for non-fifo modes and leaves fifo at
the relay default (`LAPS_RELAY_TTL_POLICY=0`) for a fair baseline.

| Profile | Mode | n | Objects | p50 | p95 | Keyframe p50/p95 | eff_fps | Freeze | PSNR_t | SSIM_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| loss10 | fifo | 20 | 325.5 | 944.8 ms | 3819.6 ms | n/a | 23.32 | 0.223 | 81.63 | 0.9754 |
| loss10 | **keyframe(ttl2000)** | 20 | 326.5 | **576.7 ms** | **1804.3 ms** | 415.9 / 611.3 ms | 22.92 | 0.236 | 80.49 | 0.9738 |
| loss20 | fifo | 20 | 97.1 | 1975.1 ms | 4726.2 ms | n/a | 7.63 | 0.746 | 40.18 | 0.9136 |
| loss20 | **keyframe(ttl2000)** | 20 | 96.3 | **1023.0 ms** | **2010.8 ms** | 1222.5 / 1775.2 ms | 7.20 | 0.760 | 39.11 | 0.9125 |

With propagation, relay mode recovers direct-mode gains: loss10 p50 -39% / p95 -53%, loss20
p50 -48% / p95 -57%, with PSNR_t changes of -1.14 dB and -1.07 dB respectively and object
counts close to fifo.

Note: this mapping is experimental because MoQ draft-18 does not carry a per-object TTL field
on the wire; a standards-track solution would carry or explicitly map TTL/priority across hops.

Build note: LAPS pins libquicr `3665dbc`; local dependencies (picoquic/picotls/timeq/spdlog/
moq-fabric) can be reused via `-DCPM_..._SOURCE` CMake overrides.
