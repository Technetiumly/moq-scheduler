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
| loss10 (10% loss) | fifo | 301.5 | 1027.9 | 4264.5 | n/a | 83.56 |
| loss10 | keyframe + pb-ttl=2000 | 302.4 | 649.1 | 1930.8 | 720.6 / 1349.5 | 78.28 |
| loss20 (20% loss) | fifo | 76.2 | 2590.6 | 5357.5 | n/a | 37.66 |
| loss20 | keyframe + pb-ttl=2000 | 69.5 | 1208.5 | 4492.3 | 3960.9 / 6381.4 | 32.98 |
| bw1 (1 Mbps) | fifo | 173.9 | 2717.7 | 5061.8 | n/a | 57.09 |
| bw1 | keyframe + pb-ttl=2000 | 169.4 | 1080.8 | 2241.3 | 1239.8 / 1900.9 | 53.98 |

Ablation shows the overall latency gain comes mainly from TTL-expiry dropping (splitting
Subgroups/priorities alone yields no overall p95 improvement). The real 640x360 clip is
Aspen downscaled from the NTIA/ITS HDTV set (2 Mbps CBR, GOP=30, no B-frames, AUD). A TTL
sweep on loss10 traces a latency-quality tradeoff: ttl1000 gives the lowest p95 (1031.5 ms,
-75.8%) at -9.89 dB PSNR_t, ttl2000/2500 give 5.9-6.7 dB loss, and ttl5000 is quality-first
(+1.34 dB but p95 only -3.6%); the interval is an empirical tradeoff rather than a strict
2 dB guarantee. We further integrated the LAPS relay and found that its relay-to-subscriber
hop does not inherit per-object TTL/priority by default, which largely cancels the relay-mode
benefit. The patches in `testbed/cpp/patches/` add experimental priority/TTL propagation
(`LAPS_RELAY_TTL_POLICY=1`); with them, relay mode recovers substantial gains at n=20
(loss10 p50 -42.0% / p95 -57.2%, loss20 p50 -56.6% / p95 -19.2%, PSNR_t -4.58/-3.47 dB); an
n=50 replication is consistent (loss10 p50 -38.8%, loss20 p50 -55.8%). The unpatched (stock)
relay at n=20 shows the propagation gap persists: p50 drops 23%/27% (loss10/loss20) but p95
gains stay under 4% (loss20 p95 is 20% worse than fifo), and keyframe p95 remains far below
the overall p95 because P/B objects still queue unmodified on the relay-to-subscriber hop.

Additional evaluations in `testbed/results/`:
- **Uniform-TTL baseline** (all objects TTL=2000 ms): reduces latency but drops keyframes
  (loss10 keyframe p95 1945.9 ms vs 1296.6 ms for keyframe-aware) and yields fewer objects
  under loss20 (64.3 vs 75.3).
- **Adaptive TTL** (`--adaptive-ttl`, QUIC RTT and in-transit/cwnd feedback): loss10 p50/p95
  558.4/1431.7 ms (PSNR_t 75.25), loss20 1094.0/3389.0 ms (PSNR_t 35.69).
- **GOP drop-ratio cap** (`--pb-drop-cap`, at most a fraction of each GOP's P/B objects carry
  the short TTL; the rest keep the keyframe TTL): on 640x360 n=20, plain adaptive is the
  lowest-latency policy (loss10 p50/p95 537.4/1407.9 ms, loss20 1070.9/4227.0 ms); cap50 trades
  latency for quality on loss20 (PSNR_t 33.52 -> 37.62 dB, p95 4227 -> 6368 ms). On 1080p Aspen
  2 Mbps loss10 n=20, cap50 lowers the adaptive mean PSNR collapse (73.22 -> 77.42 dB, sd
  21.34 -> 18.09) and beats ttl2000 (67.37 dB, sd 24.24), but ttl1000 remains the most stable
  (80.75 dB, sd 14.21) with the lowest p95 (1020.6 ms). Capping mitigates but does not
  eliminate bimodality.
- **QUIC congestion control (`--cc`) + keyframe scheduling**: replacing BBR with picoquic C4
  improves loss-only profiles sharply when combined with keyframe-aware scheduling, while C4
  alone (fifo) and rate-limited bw1 do not. 640x360 n=20: `keyframe(ttl2000)+C4` gives loss10
  p50/p95 273.6/838.5 ms with 441.8 objects and PSNR_t 98.88 dB (BBR keyframe 666.6/1945.6 ms,
  78.09 dB); loss20 1075.9/2080.3 ms, 241.2 objects, 66.65 dB (BBR keyframe 1289.5/4170.3 ms,
  34.26 dB); bw1 matches BBR (1064.5/2204.9 ms). 1080p Aspen 2 Mbps loss10 n=20:
  `keyframe(ttl2000)+C4` gives 183.3/692.9 ms, 446.6 objects, 98.86 dB; `ttl1000` gives
  183.8/603.5 ms, 439.0 objects, 97.73 dB; BBR keyframe gives 281.2/964.6 ms, 340.6 objects,
  79.72 dB. `fifo+C4` remains close to `fifo+BBR` (93.95 vs 94.02 dB), so the gain requires
  the scheduling/priority interaction rather than the congestion controller alone.
- **Dependency-aware GOP-prefix budget** (`--pb-prefix N`, `--adaptive-prefix`): at each GOP
  boundary the publisher keeps the longest contiguous decodable P/B prefix whose encoded bytes
  fit in `margin * R_est * T_GOP`, using the picoquic pacing rate from QUIC connection
  metrics (prefix traces in `testbed/results/prefix_stats_adaptive.csv`). On 640x360 bw1 n=20,
  `adaptive(margin=1.0, ttl2000, C4)` gives 808.2/1838.3 ms and PSNR_t 53.11 dB vs
  `keyframe(ttl2000, C4)` 1066.2/2189.4 ms and 53.39 dB (-24%/-16% latency, -0.28 dB);
  `adaptive(margin=1.0, ttl5000, BBR)` gives 764.4/1766.6 ms, 53.04 dB. On loss20 n=20,
  `adaptive(q=0.9, margin=0.9, ttl2000, C4)` improves on keyframe+C4/ttl2000 with 1026.8 vs
  1074.9 ms p50, 2049.5 vs 2100.8 ms p95, 246.6 vs 226.6 objects and 67.40 vs 63.33 dB
  PSNR_t. On loss10, `keyframe(ttl2000, C4)` remains best (98.82 dB); EWMA budgets follow
  loss-induced pacing dips and over-truncate (95.41 dB with q=0.9, 89.31 dB with EWMA margin
  1.0). On 1080p Aspen 2 Mbps n=20, adaptive trades PSNR for latency on bw2 (86.29 dB /
  233.6 ms p50 vs BBR keyframe 94.46 dB / 292.7 ms) while `keyframe(ttl2000, C4)` remains
  quality-first (97.20 dB). Under bw1 the mean prefix is 9.6-11.8 of 29 with every GOP
  truncated; q=0.9 keeps 27.6/29 on loss10.
- **1080p real-sequence multi-bitrate** (NTIA/ITS Aspen 2/4/8 Mbps and RedKayak 4 Mbps;
  `fifo` vs `ttl1000`, n=20): p50 drops 57-76% and p95 drops 37-78% across loss10/bw2, with
  objects at 90-100% of fifo. PSNR_t on n=20 `ttl1000` changes by -12.81 to -1.35 dB
  (Aspen 2 Mbps loss10: 93.77 -> 80.96 dB; Aspen 4 Mbps loss10/bw2: 55.40/61.60 ->
  49.74/55.09 dB; Aspen 8 Mbps loss10/bw2: 30.94/33.60 -> 28.84/32.17 dB; RedKayak 4 Mbps
  loss10: 46.74 -> 45.39 dB). The n=10 batch was -9.94 to -1.27 dB (ttl2000 on Aspen 2 Mbps
  loss10 gives only 60.48 +- 26.99 dB at freeze 0.452). The TTL sweep confirms `ttl1000` is
  stable and lowest-latency (269.7/955.0 ms, 84.95 dB), `ttl5000` preserves quality
  (392.8/3427.3 ms, 91.16 dB), while intermediate TTLs/`adaptive` are bimodal due to
  congestion-collapse runs.
  The 640x360 main table keeps pb-ttl=2000 while the real 1080p sequences use ttl1000; these
  are resolution/content-dependent TTL operating points (the downscaled 640x360 clip tolerates
  longer P/B TTL, while real 1080p needs the shorter stable point), not one universal value.
- **Multi-subscriber heterogeneous links** (loss10+bw1 and loss10+loss20, n=10): both receivers
  improve simultaneously with no starvation.
- **Kernel tc netem validation and HLS/WebRTC comparison** (`testbed/e2e/`, n=10, DUR=12 s):
  on a Linux veth/netns stack, keyframe scheduling reproduces the gains at loss20 (direct
  p50/p95 -49.8%/-55.4%, relay -57.6%/-55.9%) and bw1 (direct -58.6%/-56.2%, relay
  -58.9%/-56.0%); loss10 p95 is unstable under real-content random loss. Under the same netem,
  LL-HLS has 6.9-14.3 s p50 latency; WebRTC handles isolated loss well (105/161 ms p50) but
  degrades at 1 Mbps (4095/5844 ms p50/p95); keyframe-aware MoQ has the lowest bw1 latency
  (about 1000/2160 ms) while trading freeze/PSNR_t.
- **1080p and multi-subscriber LL-HLS/WebRTC** (`testbed/e2e/`, kernel netem, DUR=12 s):
  on 1080p Aspen 2/4 Mbps, LL-HLS keeps multi-second p50 (5.42/10.83 s at loss10) while
  WebRTC stays near-lossless under isolated loss10 (123/127 ms p50) but degrades once the
  link is rate-limited (bw2: 1.34-3.33 s p50, PSNR_t 62.1/41.9); two subscribers on
  independent links (loss10+bw1) preserve the same pattern (loss10 WebRTC 123/160 ms, bw1
  WebRTC 5168/7693 ms, HLS ~7.1-7.4 s p50). These runs use rootless `unshare -Urmn` netns on
  the shared server.

## Repository layout

```text
paper/
  latex/        IEEEtran English manuscript (main.tex, refs.bib, main.pdf)
  figures/      Generated PDF/PNG/SVG figures
testbed/
  cpp/          C++ prototype (kf_publisher / kf_subscriber), test scripts, server_matrix.py
  e2e/          Kernel tc netem lanes, LL-HLS / WebRTC baselines, SEI publisher and analysis
  analysis/     Freeze-aware PSNR/SSIM, figure generation, latency scripts
  scripts/      Legacy Rust testbed / shaper / netem scripts, make_test_media.py
  results/      Summary CSVs used by the paper
  README.md     Legacy Rust testbed documentation
  experiment-spec.md
  bin/, media/  Placeholders (binaries and media are not committed)
tests/          unittest checks of README/paper claims against testbed/results CSVs
```

Run the claim checks with `python -m unittest discover -s tests -t .`.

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
restrictions on the test host (cross-network UDP probes to 34567/50000 time out; TCP/SSH
works); under kernel netem the loss20/bw1 gains reproduce while loss10
narrows, and WebRTC's retransmissions are faster than the current QUIC stack under isolated 20%
loss; PSNR budget is not guaranteed across batches; GOP-level drop capping reduces but does
not eliminate 1080p adaptive-TTL collapse runs, so `ttl1000` remains the most stable real-1080p
operating point.

## License

Apache-2.0 (see LICENSE).
