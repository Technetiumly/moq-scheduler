# MoQ-Scheduler: Keyframe-Aware Object Scheduling for Media over QUIC

Prototype, experiments, and paper for frame-aware object scheduling on a Media over QUIC (MoQ)
relay/sender stack. The guiding observation is that under lossy or rate-limited links, keyframes
and P/B frames queued on the same reliable QUIC stream suffer from head-of-line blocking and
tail-latency spikes. We study an encoder-agnostic policy built only on MoQ object fields:
assigning a dedicated Subgroup to keyframes and a short object TTL to P/B frames so the sender
time queue drops stale P/B objects instead of letting them block keyframes.

## Key results (direct publisher-subscriber mode, n=20, 15 s runs)

| Profile | Mode | Objects | p50 (ms) | p95 (ms) | Keyframe p50/p95 (ms) | PSNR_t |
| --- | --- | --- | --- | --- | --- | --- |
| loss10 (10% loss) | fifo | 328.1 | 1018.9 | 3950.4 | n/a | 82.59 |
| loss10 | keyframe + pb-ttl=2000 | 320.5 | 627.5 | 1943.2 | 476.0 / 630.6 | 79.62 |
| loss20 (20% loss) | fifo | 97.1 | 2136.2 | 5275.3 | n/a | 40.75 |
| loss20 | keyframe + pb-ttl=2000 | 104.2 | 1067.7 | 2293.5 | 1440.4 / 2050.8 | 40.93 |
| bw1 (1 Mbps) | fifo | 199.5 | 2281.2 | 5039.6 | n/a | 60.01 |
| bw1 | keyframe + pb-ttl=2000 | 200.1 | 1044.3 | 2173.9 | 741.0 / 845.2 | 57.55 |

Ablation shows the overall latency gain comes mainly from TTL-expiry dropping (splitting
Subgroups/priorities alone yields no overall p95 improvement). A TTL sweep traces a
latency-quality tradeoff (`pb-ttl` around 2000-2500 ms); PSNR loss varies across batches
(about 1.0-3.0 dB on loss10), so the interval is an empirical tradeoff rather than a strict
2 dB guarantee. We further integrated the LAPS relay and found that its relay-to-subscriber
hop does not inherit per-object TTL/priority by default, which largely cancels the relay-mode
benefit. The patches in `testbed/cpp/patches/` add experimental priority/TTL propagation
(`LAPS_RELAY_TTL_POLICY=1`); with them, relay mode recovers direct-mode gains at n=20
(loss10 p50 -39% / p95 -53%, loss20 p50 -48% / p95 -57%, PSNR_t -1.14/-1.07 dB); an n=50
replication is consistent (loss10 p95 -52%, loss20 p95 -57%).

Additional evaluations in `testbed/results/`:
- **Uniform-TTL baseline** (all objects TTL=2000 ms): reduces latency but drops keyframes
  (loss10 keyframe p95 1977 ms vs 630 ms for keyframe-aware) and is worse in loss20 quality/objects.
- **Adaptive TTL** (`--adaptive-ttl`, QUIC RTT and in-transit/cwnd feedback): loss10 p50/p95
  562.9/1390.1 ms, loss20 987.7/2004.0 ms, PSNR_t 79.21/39.72.
- **1080p real-sequence multi-bitrate** (NTIA/ITS Aspen 2/4/8 Mbps and RedKayak 4 Mbps, n=10):
  with the stable `ttl1000` configuration, p50 drops 52-77% and p95 drops 33-77% across
  loss10/bw2; PSNR_t changes are -9.94 to -1.27 dB with small variance and no bimodal
  collapse (ttl2000 on Aspen 2 Mbps loss10 gives only 60.48 +- 26.99 dB at freeze 0.452).
  The TTL sweep confirms `ttl1000` is stable and lowest-latency (269.7/955.0 ms, 84.95 dB),
  `ttl5000` preserves quality (392.8/3427.3 ms, 91.16 dB), while intermediate TTLs/`adaptive`
  are bimodal due to congestion-collapse runs.
- **Multi-subscriber heterogeneous links** (loss10+bw1 and loss10+loss20, n=10): both receivers
  improve simultaneously with no starvation.
- **Kernel tc netem validation and HLS/WebRTC comparison** (`testbed/e2e/`, n=10, DUR=12 s):
  on a Linux veth/netns stack, keyframe scheduling reproduces the gains at loss20 (direct
  p50/p95 -55%/-58%, relay -40%/-57%) and bw1 (-55%/-57%, relay -55%/-56%); loss10 has lower
  absolute latency and a smaller gain. Under the same netem, LL-HLS has 5.8-12.4 s p50 latency;
  WebRTC handles isolated loss well (109/163 ms p50) but degrades at 1 Mbps (4017/6923 ms p50/p95);
  keyframe-aware MoQ has the lowest bw1 latency (about 907/2129 ms) while trading freeze/PSNR_t.

## Repository layout

```text
paper/
  latex/        IEEEtran English manuscript (main.tex, refs.bib, main.pdf)
  figures/      Generated PDF/PNG figures
testbed/
  cpp/          C++ prototype (kf_publisher / kf_subscriber), test scripts, server_matrix.py
  e2e/          Kernel tc netem lanes, LL-HLS / WebRTC baselines, SEI publisher and analysis
  analysis/     Freeze-aware PSNR/SSIM, figure generation, latency scripts
  scripts/      Legacy Rust testbed / shaper / netem scripts
  results/      Summary CSVs used by the paper
  README.md     Legacy Rust testbed documentation
  experiment-spec.md
  bin/, media/  Placeholders (binaries and media are not committed)
```

## Building the C++ prototype

Requires a C++20 compiler, CMake >= 3.16, and Quicr/libquicr (MoQ draft-18, picoquic):

```bash
# 1) Build and install libquicr first (separate checkout)
#    git clone https://github.com/Quicr/libquicr
#    cmake -S libquicr -B libquicr/build -DCMAKE_BUILD_TYPE=Release \
#      -DQUICR_BUILD_EXAMPLES=OFF -DQUICR_BUILD_TESTS=OFF
#    cmake --build libquicr/build -j && cmake --install libquicr/build --prefix ./libquicr-install

# 2) Build the prototype
cd testbed/cpp
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=/path/to/libquicr-install
cmake --build build -j
```

## Running experiments

Direct-mode test with a user-space UDP shaper (`moq-shaper`):

```bash
# scripts expect /root/kf-moq, /root/kf-test and /root/moq-testbed paths; adjust as needed
MODE=fifo     PROFILE=loss10 DUR=15 bash testbed/cpp/run_cpp_test.sh
MODE=keyframe PROFILE=loss10 DUR=15 EXTRA_ARGS="--pb-ttl 2000" bash testbed/cpp/run_cpp_test.sh
PROFILE=loss10 MODES="fifo keyframe" REPS=20 DUR=15 EXTRA_ARGS="--pb-ttl 2000" \
  bash testbed/cpp/compare_loss10.sh
```

Parallel n=20 runs on a multi-core host:

```bash
python3 testbed/cpp/server_matrix.py --profiles loss10,loss20,bw1 \
  --modes fifo,keyframe --reps 20 --dur 15 --lanes 16 \
  --extra "--pb-ttl 2000" --tag final_n20
```

LAPS relay mode:

```bash
MODE=keyframe PROFILE=loss10 DUR=15 bash testbed/cpp/run_relay_test.sh
```

## Reproduction data

Summary CSVs for the main comparison, TTL sweep, ablation, sensitivity, and PSNR/SSIM are in
`testbed/results/`; the figures in `paper/figures/` are generated by
`testbed/analysis/make_figures.py`. Raw run artifacts (`recv.h264`, per-object CSVs) are not
committed.

## Status and limitations

This repository validates a sender-side mechanism (and, with the experimental patches, an
object-priority/TTL propagation scheme across a LAPS relay), not a complete adaptive relay-node
scheduler. Known limitations: stock libquicr uses handler-level priority instead of per-object
priority in its send path and stock LAPS does not propagate per-object TTL/priority; the relay
TTL mapping is an experimental priority-based policy because MoQ draft-18 carries no per-object
TTL on the wire; evaluation includes user-space UDP shaping, Linux kernel tc netem validation,
and LL-HLS/WebRTC baselines, but public-network QUIC deployment is blocked by inbound UDP
restrictions on the test host; under kernel netem the loss20/bw1 gains reproduce while loss10
narrows, and WebRTC's retransmissions are faster than the current QUIC stack under isolated 20%
loss; PSNR budget is not guaranteed across batches.

## License

Apache-2.0 (see LICENSE).
