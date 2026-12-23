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

All runs use the 640x360 H.264 clip at 30 fps, DUR=12 s, n=10 per setting.

## Files

| File | Description |
| --- | --- |
| `run_e2e_matrix.py` | Three parallel nets/lanes for LL-HLS and WebRTC; starts MediaMTX v1.11.3 per lane (RTMP ingest, LL-HLS 1 s segments / 200 ms parts, WebRTC WHEP) and a client. |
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
(cross-network UDP probes timed out); this testbed validates the real Linux kernel protocol
stack and kernel drop/queue path instead of a WAN deployment.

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
| loss10 | direct | 99.4 / 192.2 (99.0) | 85.4 / 153.7 (99.0) |
| loss10 | relay | 87.9 / 161.1 (99.0) | 82.1 / 160.0 (99.0) |
| loss20 | direct | 1476.8 / 4648.2 (63.2) | 669.7 / 1975.2 (65.2) |
| loss20 | relay | 1219.9 / 4515.6 (64.2) | 730.9 / 1959.0 (62.4) |
| bw1 | direct | 2031.5 / 4909.7 (59.4) | 906.7 / 2129.1 (57.0) |
| bw1 | relay | 2012.1 / 4847.3 (59.0) | 909.5 / 2109.1 (56.9) |

End-to-end comparison (p50/p95 ms, effective fps, freeze fraction, PSNR\_t dB):

| Profile | Scheme | p50 / p95 | eff fps | freeze | PSNR\_t |
| --- | --- | --- | --- | --- | --- |
| loss10 | LL-HLS | 5804.9 / 7777.2 | 27.3 | 0.089 | 92.0 |
| loss10 | WebRTC | 109.0 / 145.1 | 30.0 | 0.000 | 99.0 |
| loss10 | MoQ keyframe direct | 85.4 / 153.7 | 30.0 | 0.000 | 99.0 |
| loss10 | MoQ keyframe relay | 82.1 / 160.0 | 30.0 | 0.000 | 99.0 |
| loss20 | LL-HLS | 12433.4 / 15501.6 | 10.6 | 0.648 | 47.7 |
| loss20 | WebRTC | 162.9 / 203.4 | 30.0 | 0.000 | 99.0 |
| loss20 | MoQ keyframe direct | 669.7 / 1975.2 | 17.2 | 0.428 | 65.2 |
| loss20 | MoQ keyframe relay | 730.9 / 1959.0 | 16.1 | 0.463 | 62.4 |
| bw1 | LL-HLS | 7049.0 / 9895.1 | 24.2 | 0.193 | 83.9 |
| bw1 | WebRTC | 4016.9 / 6922.8 | 12.7 | 0.577 | 53.3 |
| bw1 | MoQ keyframe direct | 906.7 / 2129.1 | 14.0 | 0.533 | 57.0 |
| bw1 | MoQ keyframe relay | 909.5 / 2109.1 | 14.0 | 0.533 | 56.9 |

Under kernel netem, the loss20/bw1 gains are reproduced on both direct and relay paths;
loss10 absolute latency is much lower than with the user-space shaper and the keyframe gain
narrows. LL-HLS pays high TCP/segment latency under every weak profile; WebRTC performs best
under isolated random loss but degrades severely under the 1 Mbit/s limit; keyframe-aware MoQ
has the lowest latency under the bandwidth bottleneck while trading freeze fraction and
PSNR\_t.
