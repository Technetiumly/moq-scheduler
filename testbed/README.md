# MoQ Relay Scheduling Testbed (Drone Video Uplink Scenario)

A minimal runnable testbed for "adaptive object scheduling in a MoQ relay": on a **Linux host**,
Docker Compose runs Publisher / Relay / Subscriber, injects typical drone-uplink impairments
(bandwidth limit + burst loss + delay) with kernel `netem`, and collects object-level traces.

> We use Linux rather than Docker Desktop: `netem` works natively, needs no extra adaptation
> beyond `NET_ADMIN`, adds no VM network RTT/jitter, and UDP buffers are easier to tune.

## Implementations

| Role | Project | Notes |
| --- | --- | --- |
| Specification | [`moq-wg/moq-transport`](https://github.com/moq-wg/moq-transport) | IETF MOQT draft |
| Main implementation (IETF-oriented) | [`cloudflare/moq-rs`](https://github.com/cloudflare/moq-rs) | draft-18; `moq-relay-ietf`, `moq-pub`, `moq-sub` |
| Main implementation (full stack) | [`moq-dev/moq`](https://github.com/moq-dev/moq) | `moq-relay`, `moq-cli`, `hang`, `moq-shaper`, `kongest`, `moq-bench` |
| Media layer | `moq-dev/moq` `hang` | H.264/H.265/VP8/VP9/AV1; Broadcast/Track/Group/Frame |
| Impairment | `moq-dev/moq` `moq-shaper` | User-space UDP shaper; seeded and reproducible |
| Congestion control | `moq-dev/moq` `kongest` | `kbr` (default), `bbr`, `cubic`, `gcc`, `scream` |
| Load testing | `moq-dev/moq` `moq-bench` | Heterogeneous connections, `--fanout` 1:N |
| Other references | `facebookexperimental/moxygen` (C++), `moqtail/moqtail` (TS), `runner365/moqlivecast` (C++), `Eyevinn/moqlivemock` (Go) | Comparison / cross-validation |

> [`STAR-Tsinghua/draft-moq-for-deadline`](https://github.com/STAR-Tsinghua/draft-moq-for-deadline)
> is a deadline-aware relay draft closely related to drop/scheduling; it must be cited and
> differentiated in the paper.

## Linux / WSL Host Setup

### Generic Linux (Ubuntu/Debian)

```bash
./scripts/host_setup.sh        # installs docker.io + docker-compose-v2, tc, UDP buffers
```

### WSL2 (verified: Ubuntu-26.04 + Docker 29.1.3 + Compose 2.40.3)

```bash
# Run from Windows (-u root avoids passwords)
wsl -d Ubuntu-26.04 -u root -- bash /mnt/d/USB_Disk/MoQ/testbed/scripts/wsl_bootstrap.sh
# Configure a Docker mirror if needed
wsl -d Ubuntu-26.04 -u root -- bash /mnt/d/USB_Disk/MoQ/testbed/scripts/wsl_docker_mirror.sh
# Copy into WSL, build and start
wsl -d Ubuntu-26.04 -u root -- bash /mnt/d/USB_Disk/MoQ/testbed/scripts/wsl_build.sh
```

> A `localhost proxy` warning from WSL NAT mode does not affect container networking.
> Containers use `restart: unless-stopped` and recover after WSL restart.

## Topology

```mermaid
flowchart LR
  SRC["H.264 source<br/>/media/source.*"] --> PUB["pub<br/>FFmpeg + moq-cli"]
  PUB -- "netem @ pub:eth0<br/>rate / delay / gemodel loss<br/>(drone uplink)" --> RELAY["relay<br/>moq-relay<br/>172.28.0.20:4443"]
  RELAY --> S1["sub1<br/>172.28.0.31"]
  RELAY --> S2["sub2<br/>172.28.0.32"]
  RELAY -. "trace.jsonl<br/>arrive / forward / drop" .-> DATA[("/data")]
```

- **netem (default, Linux)**: `tc` on `pub:eth0` egress models the one-way limited uplink.
  Containers need `NET_ADMIN` (configured in compose).
- **moq-shaper (optional)**: user-space UDP relay with reproducible `--seed`; point the `pub`
  URL to `172.28.0.15:4444`.

## Directory Layout

```text
testbed/
|-- docker-compose.yml
|-- Dockerfile
|-- bin/                    # moq-cli / moq-relay / moq-shaper / moq-pub ...
|-- media/                  # source.h264 / source.mp4
|-- data/                   # run artifacts
|-- profiles/
|   |-- shaper_matrix.csv   # shaper parameter matrix (recommended)
|   `-- matrix.csv          # netem parameter matrix
|-- scripts/
|   |-- host_setup.sh       # Linux host preparation (Docker/tc/UDP buffers)
|   |-- wsl_bootstrap.sh    # install Docker Engine in WSL2
|   |-- wsl_docker_mirror.sh
|   |-- wsl_build.sh        # copy into WSL, build and start
|   |-- wsl_status.sh
|   |-- wsl_first_frame.sh
|   |-- smoke.sh            # impairment smoke test without MoQ binaries
|   |-- shaper_apply.sh     # start/stop moq-shaper
|   |-- shaper_scan.sh
|   |-- netem_apply.sh      # apply/clear netem inside containers
|   |-- netem_apply_ns.sh   # apply/clear netem via nsenter (scratch containers)
|   |-- netem_scan.sh
|   |-- pilot.sh
|   |-- run_matrix.sh
|   `-- trial.sh
`-- analysis/
    |-- psnr.sh             # PSNR / SSIM
    `-- aggregate.py        # mean / std / 95% CI
```

## Quick Start

```bash
cd testbed

# 1) Add binaries (moq-cli, moq-relay, moq-shaper, or moq-pub/moq-relay-ietf/moq-sub)
chmod +x bin/*

# 2) Add test source: media/source.h264

# 3) Start the stack
docker compose up -d --build

# 4) Start the relay (example: moq-dev/moq TOML config)
docker exec -d moq-relay /opt/moq/bin/moq-relay /opt/moq/relay.toml

# 5) Inject impairment (netem: rate delay jitter loss gem_p gem_r 1h 1k)
./scripts/netem_apply.sh apply moq-pub eth0 5mbit 100ms 20ms 0 10 30 70 0.1
#    or user-space shaper:
#    ./scripts/shaper_apply.sh apply 10000000 50ms 10ms 0.05 0.02 1

# 6) Single trial
export PUB_CMD='...'
export SUB_CMD='...'
./scripts/trial.sh data/runs/smoke 60

# 7) Matrix scan
DUR=300 REPEAT=5 ./scripts/netem_scan.sh
```

## Smoke Check (no MoQ binaries needed)

Verify the impaired link with `ping` and `iperf3` before adding MoQ binaries:

```bash
./scripts/smoke.sh
```

WSL result (`5mbit / 100ms +/- 20ms / gemodel 10% 30% 70% 0.1%`):

| Metric | Baseline | After netem |
| --- | --- | --- |
| ping RTT | 0.14 ms | ~103 ms |
| Packet loss | 0% | 25% |
| UDP throughput (20 Mbit offered) | n/a | 4.80 Mbit/s |
| `tc` dropped | n/a | 9509 pkt |

## First Frame (verified)

Environment: WSL2 Ubuntu-26.04 + Docker 29, image `docker.1panel.live/moqdev/moq:latest` (`moq-cli 0.22.4`).

```bash
wsl -d Ubuntu-26.04 -u root -- bash /mnt/d/USB_Disk/MoQ/testbed/scripts/wsl_first_frame.sh
```

Result: `data/recv.h264` decodes; **599 frames / 640x360 / H.264**.

Key parameters:

- Publisher: `--listen 0.0.0.0:4443 --listen-tls-generate localhost --auth-public ""`
- Subscriber: `--connect moqt://<ip>:4443 --connect-tls-insecure`; do not append `/anon` to the URL
- Broadcast path: `cam1.hang`
- Input must be fed in real time with `ffmpeg -re`

## Experiments and Data

Pilot (validates the measurement chain):

```bash
DUR=20 REPEAT=2 PROFILES="clean loss10 loss20" ./scripts/pilot.sh
```

Formal matrix:

```bash
./scripts/run_matrix.sh
# custom: PROFILES="clean loss10" DUR=60 REPEAT=3 ./scripts/run_matrix.sh
python3 analysis/aggregate.py data/pilot/summary.csv
```

Per-run artifacts:

```text
data/pilot/<profile>_r<N>/
|-- recv.h264     # received bitstream
|-- sub.log
|-- origin.log
|-- netem.log
`-- tc.txt        # tc statistics at the end
```

Available metrics: delivery rate, received frames, keyframes, bytes, first-frame latency, tc
drop/queue statistics. Metrics requiring instrumentation: p50/p95 E2E latency, stalls, frame-aligned
PSNR/SSIM, keyframe survival rate.

### Trace (`MOQNET_TRACE_FILE`)

Verified with source-built `moq` + `MOQNET_TRACE_FILE=/data/trace.jsonl`:

- Clean: 13 lines / 12 s, all `forward` (`catalog.json` + `0.avc3`, one group per second)
- loss10: 15-25 lines, `drop=0`
- Reducing subscriber `--max-delay` / `import --max-age 1s`: still `drop=0`

**Conclusion**: the default relay does not actively drop groups; it attempts to forward every
group and leaves loss to QUIC retransmission and receiver `max-delay`. Relay-side `drop`
(`stale`/`skip`/`drop`) appears only after implementing a scheduling policy.

### E1 Small Matrix (20 s x 2, FIFO vs budget adaptive truncation)

`MOQNET_SCHED=budget`, `MOQNET_TRACK_BPS=2000000`, `MOQNET_GOP=30`:

| Profile | Strategy | recv_frames | recv_keyframes | first_frame_ms | fwd_frames |
| --- | --- | --- | --- | --- | --- |
| clean | fifo | 598.5 | 20.5 | 562 | 620 |
| clean | budget | 606.0 | 21.0 | 475 | 620 |
| loss10 | fifo | 101.0 | 16.0 | 2588 | 589 |
| loss10 | budget | 84.0 | 19.0 | 1680 | 194.5 |
| loss20 | fifo | 8.5 | 5.5 | 13329 | 589 |
| loss20 | budget | 30.0 | 8.5 | 3765 | 124.0 |

Truncating P/B frames reduces forwarding volume to 1/3-1/5, while keyframe arrival and
first-frame latency improve. Loss20 variance remains high.

### E1 Medium (60 s x 3, freeze-aware PSNR/SSIM)

| Profile | Strategy | eff_fps | freeze_frac | PSNR_timeline | SSIM_timeline |
| --- | --- | --- | --- | --- | --- |
| clean | fifo | 30.00 | 0.000 | 99.00 | 1.0000 |
| clean | budget | 30.00 | 0.000 | 99.00 | 1.0000 |
| loss10 | fifo | 2.21 | 0.926 | 25.94 | 0.8944 |
| loss10 | budget | 2.05 | 0.932 | 25.55 | 0.8935 |
| loss20 | fifo | 0.88 | 0.971 | 22.35 | 0.8873 |
| loss20 | budget | 0.88 | 0.971 | 22.61 | 0.8880 |

Received frames are bit-exact (single-frame PSNR 99 dB); quality loss comes from missing-frame
freezing. The initial hypothesis ("weak network drops keyframes") does not hold under reliable
QUIC (keyframes remain ~59/60 reachable); the real cost is retransmission delay and missing
P/B frames. This motivated the C++ TTL-based prototype in `cpp/`.

### E1 Latency + Deadline (native server, 60 s x 3)

- SEI per-frame latency: clean p50 34.1 ms / p95 34.5 ms / 0 stalls; loss10 p50 789-850 ms /
  p95 ~1000 ms / 75-80 stalls >200 ms
- budget vs fifo shows no meaningful difference in latency, stalls, or received frames
- `MOQNET_SCHED=deadline` (1200 ms) never triggered: loss10 group `dwell_us` remains ~999 ms
  because the QUIC send buffer absorbs losses; the relay serve loop has no backpressure

### Baselines and Matrix (Rust testbed)

| Profile | Delivery rate (mean +/- 95% CI) | First frame | Keyframe count |
| --- | --- | --- | --- |
| clean | 100.2 +/- 0.2 | 528-557 ms | 61 |
| loss10 | 6.1 +/- 2.4 | 1476-3193 ms | 40-45 |
| loss20 | 2.2 +/- 5.7 | 2539-8521 ms | 7-20 |

Full profile matrix (120 s x 3):

| Profile | Delivery rate | Measured loss (ping) | First frame | Keyframe ratio |
| --- | --- | --- | --- | --- |
| clean | 100.3 +/- 0.7% | 0% | 369-561 ms | 3.3-3.4% |
| loss5 | 33.4 +/- 8.4% | 12.0% | 937-1207 ms | 8.9-10.6% |
| loss10 | 6.5 +/- 0.9% | 17.0% | 1653-2403 ms | 31.5-43.2% |
| loss20 | 1.7 +/- 1.7% | 26.5% | 2206-2717 ms | 39-61% |
| loss30 | 1.3 +/- 1.9% | 26.0% | 2870-3753 ms | 19.7-50% |
| bw2 | 4.7 +/- 3.3% | 21.5% | 2060-2814 ms | 38.4-52.8% |
| bw5 | 7.7 +/- 1.3% | 21.0% | 1517-1771 ms | 33.6-35.3% |

> Caveat: profile names are nominal gemodel parameters; ping-calibrated effective loss is much
> higher (loss5 -> 12%, loss10 -> 17%). Report measured loss or recalibrate gemodel.

## Command Examples

### A. moq-dev/moq (moq-cli + moq-relay)

```bash
MOQ_URL=moqt://moq-relay:4443

# Publish: RTMP gateway -> MoQ
docker exec -d moq-pub /opt/moq/bin/moq --connect "$MOQ_URL" \
    import --broadcast cam1.hang rtmp --listen 0.0.0.0:1935
ffmpeg -re -stream_loop -1 -i /media/source.mp4 \
    -c:v libx264 -preset ultrafast -tune zerolatency -g 30 -f flv \
    rtmp://127.0.0.1:1935/cam1

# Subscribe: export fMP4 to stdout
docker exec moq-sub1 /opt/moq/bin/moq --connect "$MOQ_URL" \
    export --broadcast cam1.hang fmp4 > /data/recv.mp4
```

`moq` URL schemes: `moqt://` uses IETF QUIC, `moql://` uses moq-lite, `https://` uses
WebTransport. Both netem and shaper act on UDP, so prefer `moqt://`.

### B. cloudflare/moq-rs (draft-18)

```bash
./dev/relay                      # listen on https://localhost:4443
moq-sub --name dev https://localhost:4443 | ffplay -
```

This implementation follows IETF Track/Group/Subgroup/Object semantics more closely, which maps
better to the paper's frame-to-Subgroup description than moq-dev's Broadcast/Track/Group/Frame.

## Metrics

- **Latency**: write capture timestamps into SEI or object metadata and compute at the subscriber;
  or run all three nodes on one machine with a shared clock.
- **Quality**: `analysis/psnr.sh ref got` (raw PSNR/SSIM; frame alignment in the analysis scripts).
- **Trace**: one JSONL line per object at the relay:
  `{ts_us, object_id, group_id, subgroup_id, priority, size, action, reason}`.
- **Keyframe survival**: fraction of I frames with `action==forward`.

## 2026-12-25 Extended Implementations

- `kf_publisher --datagram --max-datagram-payload 1100` fragments objects with the 34-byte `KFDG` header; `kf_subscriber --reassembly-timeout-ms 2000` reassembles by `(group_id, frame_object_id)` and reports `reassembled=`/`dropped=`.
- `kf_publisher --hybrid` sends keyframes over reliable stream and P/B over datagrams (requires per-object `track_mode` switching in libquicr; see `cpp/patches/libquicr-priority-hybrid-ttl.patch`).
- Object-level priority now reaches picoquic: stream creation uses `ObjectHeaders.priority` and `Enqueue` updates stream priority via `picoquic_set_stream_priority`.
- Per-object TTL is carried on the wire as object extension `0x7E01` (2-byte big-endian ms); `cpp/patches/laps-wire-ttl.patch` adds encode/decode plus LAPS propagation, with `LAPS_RELAY_TTL_POLICY` kept as fallback.
- New shaper profiles: `fluct` (2 Mbps -> 400 kbps at 5 s -> 2 Mbps at 10 s) and `bursty` (2 Mbps + 5-packet/20 ms batches, 600 kbps between 7-12 s).
- Runner additions: `server_matrix.py` accepts `bursty`/`fluct` profiles and records `reassembled`/`dropped`; `server_relay_matrix.py --wire-ttl` runs the relay without `LAPS_RELAY_TTL_POLICY` mapping.
- Results: `results/summary_{dgram_n20,objprio_n10,relay_wirettl_n20,relay_legacy_n20,scenario_n20,scenario_n30,scenario_1080p_n20,newbase_n20}.csv`, `results/psnr_summary_dgram_n20_usable.csv`, `results/psnr_summary_scenario_n30.csv`, `results/psnr_summary_scenario_1080p_n20.csv`, `results/stats_{groups,tests}.csv`, `results/pareto_frontier.csv`, `results/queue_bounds.csv`. The `scenario_n30` batch repeats fluct/bursty at n=30 and confirms the n=20 trend (fluct p50/p95 -49.5%/-57.0%, bursty -14.2%/-56.5%); the n=20 1080p replication is listed below.

## 2026-12-25 Multi-flow Competition and Correlated Loss

- `cpp/server_multiflow_matrix.py` runs two MoQ flows behind one shared rootless-netns veth shaped by `tc netem`; launch inside `unshare -Urmn`, e.g. `python3 server_multiflow_matrix.py --profiles bw25,bw15,loss10 --modes fifo,keyframe --reps 10 --dur 12 --lanes 6 --tag multiflow_n10`. It writes per-flow latency/objects and `results/multiflow_fairness.csv` (Jain index) plus PSNR summaries.
- `moq-shaper` now supports Gilbert-Elliott correlated loss via `--loss-burst B` (mean bad-state run length; stationary bad-state probability equals the mean loss rate). The source patch is `cpp/patches/moq-shaper-ge-loss.patch`; the rebuilt binary is installed at `~/moq_bundle/bin/moq-shaper`.
- Runner profiles: `loss10` (iid 10%), `ge4`, `ge8` (correlated 10% with B=4/8). Results: `results/summary_correl_n20.csv`, `results/summary_multiflow_n10.csv`, `results/multiflow_fairness.csv`, `results/psnr_summary_multiflow_n10.csv`, plus `stats_groups.csv`/`stats_tests.csv`. The multi-flow `n=20` replication (`summary_multiflow_n20.csv`, `multiflow_fairness_n20.csv`, `psnr_summary_multiflow_n20.csv`) confirms the trend (bw25 −50.2%/−55.3%, bw15 −57.6%/−52.1%, loss10 −57.4%/−51.7%; no starvation), and the `n=20` 1080p fluct/bursty replication (`summary_scenario_1080p_n20.csv`, `psnr_summary_scenario_1080p_n20.csv`) gives −73.4%/−78.8% and −19.1%/−76.9% with larger PSNR\_t cost.

## Native C++ Tests

`testbed/cpp/tests/` contains C++ unit/integration tests registered with CTest (`test_kf_common`, `test_kf_scheduling`, `test_kf_reassembly`, `test_wire_ttl`, `test_wire_ttl_serialization`, `laps_wire_ttl_integration`, `priority_integration`). On a configured build directory run:

```bash
KF_BUILD_DIR=~/moq_bundle/kf-moq/build ./testbed/cpp/run_cpp_tests.sh
# or: ctest --test-dir ~/moq_bundle/kf-moq/build --output-on-failure
```

The pure-header tests also compile standalone with `g++ -std=c++20 -I testbed/cpp testbed/cpp/tests/<test>.cpp`.

## Differentiation From Existing Work

`moq-dev/moq` already has track-level priority, fair link allocation, max-delay/live-edge
skipping, and drop reasons; `STAR-Tsinghua` has a deadline-aware relay draft; `moqtail` has
spatial/temporal priority and early `DELIVERY_TIMEOUT` drop. Our incremental contribution must
focus on: calibratable mapping from H.264/H.265 I/P/B frames to MoQ Subgroup/Object; drop policy
with keyframe hard constraints (decoder recovery); per-subscriber utility under multiple
heterogeneous receivers; reproducible evaluation under burst loss (Gilbert-Elliott).

## TODO

- [ ] Select the primary implementation for the paper's main experiments
- [ ] Relay startup configuration (TOML for moq-dev; `./dev/relay` for cloudflare)
- [ ] Multi-subscriber downlink impairments (add a second shaper instance)
- [ ] Frame-aligned PSNR; trace instrumentation and aggregation scripts
