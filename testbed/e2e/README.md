# Kernel Netem and End-to-End Baseline Experiments

This directory contains the Linux kernel `tc netem` validation and the low-latency HLS /
WebRTC end-to-end comparison. The testbed uses a veth pair plus a network namespace per
profile, shapes the server-to-subscriber downlink with `tc netem`, and runs the subscriber
inside the client namespace. Publisher and relay/server processes run in the root namespace.

## Netem profiles

| Profile | Downlink tc netem parameters |
| --- | --- |
| loss10 | `delay 40ms 10ms loss 10% reorder 2% 50%` |
| loss20 | `delay 60ms 15ms loss 20% reorder 3% 50%` |
| bw1 | `rate 1mbit delay 50ms 10ms loss 1% reorder 1% 50%` |

All runs use the real 640x360 H.264 clip (NTIA/ITS Aspen downscaled, 2 Mbps CBR) at 30 fps, DUR=12 s, n=10 per setting.

## Files

| File | Description |
| --- | --- |
| `run_e2e_matrix.py` | Three parallel nets/lanes for LL-HLS and WebRTC; starts MediaMTX v1.11.3 per lane (RTMP ingest, LL-HLS 1 s segments / 200 ms parts, WebRTC WHEP) and a client. Supports `E2E_ROOTLESS=1` under `unshare -Urmn` and media path overrides via `E2E_H264`/`E2E_WORK`/`E2E_PY`/`E2E_MEDIAMTX`/`E2E_PUB_WAIT`. |
| `run_e2e_multisub.py` | Two subscribers on independent netem links (e.g. loss10+bw1) sharing one MediaMTX/publisher; reuses the same env overrides. |
| `run_moq_netem.py` | Same lanes for MoQ direct or patched LAPS relay mode (`fifo` / `keyframe --pb-ttl 2000`). |
| `sei_pub.py` | Reads an Annex-B H.264 file, inserts a per-frame wallclock SEI (`UUID "MOQ-E2E-LATENCY!"`, 16 hex timestamp digits, 8 hex frame index digits), and pipes the bitstream to ffmpeg `-c copy` over RTMP. |
| `hls_client.py` | Pulls LL-HLS with PyAV, extracts the SEI send timestamp from decoded frame side data, and writes per-frame latency. |
| `webrtc_client.py` | WHEP receive client using aiortc; extracts the same SEI side data from decoded frames. |
| `analyze_e2e.py` | Latency percentiles, effective fps, freeze fraction and freeze-aware PSNR\_t from the per-frame CSVs. |
| `analyze_moq_netem.py` | MoQ netem summary: latency percentiles plus freeze-aware PSNR collected with `testbed/analysis/psnr_align.py`. |

## Environment used

- WSL2 Ubuntu (root) with `iproute2` (`ip netns`, `tc`), ffmpeg 8.x
- Python 3.14 venv with `av`, `aiortc`, `httpx`, `numpy`
- MediaMTX v1.11.3
- MoQ binaries: `/root/kf-moq/build/kf_publisher`, `kf_subscriber`; `/root/laps/build/src/lapsRelay`
- `src.gray`: `ffmpeg -i test.h264 -f rawvideo -pix_fmt gray src.gray`

Because the cloud server blocks inbound UDP, a public-network QUIC path was unreachable
(cross-network UDP probes to 34567 and 50000 timed out; TCP/SSH works); this testbed
validates the real Linux kernel protocol stack and kernel drop/queue path instead of a WAN
deployment.

The 1080p/multi-subscriber batches were run on the shared server without root using
`unshare -Urmn` (each lane's client namespace is held by an `unshare -n sleep` process and
entered with `nsenter`; bring `lo` up inside the outer namespace). Example:

```bash
unshare -Urmn bash -c '
  ip link set lo up
  export E2E_ROOTLESS=1 E2E_H264=$HOME/hlsrtc/aspen_1080p_2M.h264     E2E_WORK=$HOME/hlsrtc E2E_PY=$HOME/envs/cxr/bin/python     E2E_MEDIAMTX=$HOME/mediamtx/mediamtx E2E_PUB_WAIT=8
  $HOME/envs/cxr/bin/python run_e2e_matrix.py --profiles loss10,bw2     --schemes hls,webrtc --reps 5 --duration 12     --out $HOME/hlsrtc/results_e2e_1080p2M --parallel 2'
```

## Reproduction

```bash
cd testbed/e2e
python3 run_e2e_matrix.py --profiles loss10,loss20,bw1 --schemes hls,webrtc \
  --reps 10 --duration 12 --out /root/hlsrtc/results_e2e --parallel 3
python3 run_moq_netem.py --profiles loss10,loss20,bw1 --modes fifo,keyframe \
  --reps 10 --duration 12 --path direct --lane-base 10 \
  --out /root/hlsrtc/results_moq_direct --parallel 3
python3 run_moq_netem.py --profiles loss10,loss20,bw1 --modes fifo,keyframe \
  --reps 10 --duration 12 --path relay --lane-base 20 \
  --out /root/hlsrtc/results_moq_relay --parallel 3
/root/rtcenv/bin/python analyze_e2e.py --root /root/hlsrtc/results_e2e
/root/rtcenv/bin/python analyze_moq_netem.py --root /root/hlsrtc/results_moq_direct
/root/rtcenv/bin/python analyze_moq_netem.py --root /root/hlsrtc/results_moq_relay
```

## Results (n=10, DUR=12 s)

MoQ scheduling (p50/p95 ms; PSNR\_t dB):

| Profile | Path | fifo | keyframe(ttl2000) |
| --- | --- | --- | --- |
| loss10 | direct | 133.8 / 414.3 (99.0) | 126.3 / 609.5 (99.0) |
| loss10 | relay | 138.9 / 579.3 (99.0) | 113.7 / 454.6 (99.0) |
| loss20 | direct | 1560.0 / 4565.2 (60.5) | 783.8 / 2034.3 (60.1) |
| loss20 | relay | 1622.0 / 4592.1 (59.5) | 686.9 / 2024.5 (60.4) |
| bw1 | direct | 2434.9 / 4963.4 (54.6) | 1007.4 / 2172.9 (53.0) |
| bw1 | relay | 2426.3 / 4872.2 (54.3) | 998.3 / 2144.3 (52.7) |

End-to-end comparison (p50/p95 ms, effective fps, freeze fraction, PSNR\_t dB):

| Profile | Scheme | p50 / p95 | eff fps | freeze | PSNR\_t |
| --- | --- | --- | --- | --- | --- |
| loss10 | LL-HLS | 6920.2 / 8112.6 | 27.6 | 0.081 | 92.6 |
| loss10 | WebRTC | 105.5 / 146.1 | 30.0 | 0.000 | 99.0 |
| loss10 | MoQ keyframe direct | 126.3 / 609.5 | 30.0 | 0.000 | 99.0 |
| loss10 | MoQ keyframe relay | 113.7 / 454.6 | 30.0 | 0.000 | 99.0 |
| loss20 | LL-HLS | 14298.3 / 18748.5 | 15.3 | 0.491 | 56.4 |
| loss20 | WebRTC | 161.0 / 208.4 | 30.0 | 0.000 | 99.0 |
| loss20 | MoQ keyframe direct | 783.8 / 2034.3 | 15.4 | 0.486 | 60.1 |
| loss20 | MoQ keyframe relay | 686.9 / 2024.5 | 15.6 | 0.481 | 60.4 |
| bw1 | LL-HLS | 8059.8 / 10283.3 | 20.6 | 0.312 | 72.7 |
| bw1 | WebRTC | 4094.6 / 5843.7 | 9.8 | 0.672 | 41.6 |
| bw1 | MoQ keyframe direct | 1007.4 / 2172.9 | 12.6 | 0.581 | 53.0 |
| bw1 | MoQ keyframe relay | 998.3 / 2144.3 | 12.5 | 0.582 | 52.7 |

Under kernel netem, the loss20/bw1 gains are reproduced on both direct and relay paths
(loss20 direct/relay p50 -49.8%/-57.6%, p95 -55.4%/-55.9%; bw1 direct/relay p50
-58.6%/-58.9%, p95 -56.2%/-56.0%), while loss10 p95 is unstable under real-content random
loss. LL-HLS pays high TCP/segment latency under every weak profile; WebRTC performs best
under isolated random loss but degrades severely under the 1 Mbit/s limit; keyframe-aware MoQ
has the lowest latency under the bandwidth bottleneck while trading freeze fraction and
PSNR\_t.

### 1080p and multi-subscriber end-to-end (kernel netem, DUR=12 s)

1080p Aspen 2 Mbps (`summary_e2e_1080p2M_n5.csv`, n=5) and 4 Mbps (`summary_e2e_1080p4M_n5.csv`,
n=5), and two subscribers on 1080p 2 Mbps (`summary_e2e_1080p2M_multisub_n3.csv`, loss10+bw1,
n=3):

| Media | Profile | Scheme | p50 / p95 (ms) | eff fps | freeze | PSNR\_t |
| --- | --- | --- | --- | --- | --- | --- |
| 1080p 2M | loss10 | LL-HLS | 5415.8 / 6618.0 | 29.2 | 0.0 | 96.9 |
| 1080p 2M | loss10 | WebRTC | 123.2 / 163.5 | 30.0 | 0.0 | 99.0 |
| 1080p 2M | bw2 | LL-HLS | 3930.2 / 5045.8 | 30.0 | 0.0 | 99.0 |
| 1080p 2M | bw2 | WebRTC | 1338.1 / 1741.1 | 15.8 | 0.5 | 62.1 |
| 1080p 4M | loss10 | LL-HLS | 10281.6 / 13705.0 | 16.1 | 0.5 | 59.4 |
| 1080p 4M | loss10 | WebRTC | 127.4 / 172.0 | 24.1 | 0.2 | 84.5 |
| 1080p 4M | bw2 | LL-HLS | 7143.8 / 9685.4 | 25.0 | 0.2 | 85.9 |
| 1080p 4M | bw2 | WebRTC | 3333.2 / 4662.0 | 8.8 | 0.7 | 41.9 |
| 1080p 2M, sub A | loss10 | LL-HLS | 7109.5 / 8078.0 | 28.0 | 0.1 | 93.7 |
| 1080p 2M, sub A | loss10 | WebRTC | 123.1 / 159.9 | 30.0 | 0.0 | 99.0 |
| 1080p 2M, sub B | bw1 | LL-HLS | 7395.0 / 9495.2 | 26.4 | 0.1 | 89.5 |
| 1080p 2M, sub B | bw1 | WebRTC | 5167.8 / 7693.2 | 16.7 | 0.4 | 63.5 |

At 1080p, LL-HLS keeps multi-second latency across loss-only and rate-limited profiles;
WebRTC is near-lossless under isolated loss10 but degrades once the link is capped (bw2: p50
1.3-3.3 s, PSNR 41.9-62.1). Two subscribers on independent links (loss10+bw1) keep the same
pattern, confirming the 640x360 conclusions extend to 1080p and multi-subscriber topologies.
