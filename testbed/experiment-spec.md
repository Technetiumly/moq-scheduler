# Experiment Specification v0.1

> Goal: make "does priority scheduling work?" falsifiable, reproducible, and comparable.
> The measurement definitions in this file are frozen; any change bumps the version.

## 1. Research Question

Under a weak-network distribution representative of drone video links, can frame-level semantic
importance embedded in the MoQ object hierarchy, together with subscriber-level feedback for
threshold-based drop at the relay, reduce p95 end-to-end latency by >=30% and stall rate by
>=40% while keeping PSNR loss <=2 dB?

## 2. Variables

| Type | Variable | Values |
| --- | --- | --- |
| Independent | Network profile | clean / loss5 / loss10 / loss20 / loss30 / bw2 / bw5 |
| Independent | Scheduling policy | FIFO / priority / priority+bandwidth-adaptive / multi-subscriber |
| Dependent | p50/p95 E2E latency | ms |
| Dependent | Stall count, total stall duration | count, ms |
| Dependent | PSNR / SSIM | dB / 0-1 |
| Dependent | Keyframe survival rate | % |
| Dependent | Bandwidth utilization, object drop rate | % |

Control variables: video source, encoding settings (H.264 1080p30 or 640x360 pilot), GOP=30,
run duration, container resources, netem parameters.

## 3. Network Matrix (netem on relay egress / drone uplink)

| Profile | rate | delay | jitter | gemodel p r 1-h 1-k |
| --- | --- | --- | --- | --- |
| clean | 10mbit | 20ms | 2ms | n/a |
| loss5 | 10mbit | 50ms | 10ms | 5% 25% 70% 0.1% |
| loss10 | 10mbit | 80ms | 20ms | 10% 30% 70% 0.1% |
| loss20 | 5mbit | 120ms | 30ms | 20% 40% 60% 0.1% |
| loss30 | 2mbit | 200ms | 50ms | 30% 50% 50% 0.1% |
| bw2 | 2mbit | 100ms | 20ms | 10% 30% 70% 0.1% |
| bw5 | 5mbit | 80ms | 15ms | 10% 30% 70% 0.1% |

> **Measured calibration (`ping -c 200`)**: loss5=12%, loss10=17%, loss20=26.5%, loss30=26%,
> bw2=21.5%, bw5=21%, clean=0%. Nominal gemodel parameters differ from effective loss rates;
> recalibrate gemodel before formal experiments, or report measured values in the paper.
> Note: netem is applied on relay egress only (one direction), so ping RTT is approximately the
> one-way delay, not 2x.

## 4. Run Protocol

- Warmup: discard the first **5 s** after the stream starts
- Run duration: **300 s** (30 s allowed for pilots)
- Repetitions: **5** (2 for pilots); report mean and 95% CI
- Order: randomize across profiles to avoid thermal drift
- Failure: subscription not established or output has 0 frames -> discard and record

## 5. Metric Definitions (frozen)

- **E2E latency**: publisher writes its timestamp into SEI or object metadata; subscriber
  reads it on decode and computes `t_sub - t_pub`. Pilots use delivery rate as a proxy only,
  not as a paper conclusion.
- **Stall**: an inter-frame arrival gap > 200 ms counts once; total stall duration is the sum
  of excess over the threshold. v0.1 note: `moq export` stdout is block-buffered, so frame
  timestamps cluster (measured median 0 ms, max 398 ms); enable only after relay trace or
  subscriber-side capture provides reliable arrival times.
- **PSNR/SSIM**: frame-aligned per-frame computation (missing frames shift indices).
- **Keyframe survival rate**: forwarded I-frame count / total I-frame count in the trace.
- **Delivery rate**: received frames / (fps x effective subscription duration).

## 6. Trace Schema (relay instrumentation, JSONL)

Enabled by `MOQNET_TRACE_FILE`; one line per forwarded or dropped group:

```json
{"ts_us":0,"dwell_us":0,"action":"forward","track":"0.avc3","group_id":0,"priority":0,"sub":0,"reason":""}
```

Fields:

- `ts_us`: Unix timestamp in microseconds
- `dwell_us`: time from entering `GroupServe` to forwarding or dropping the group (us)
- `action` in {forward, drop}
- `track`: track name (e.g. `0.avc3`)
- `group_id`: MoQ group index (in hang, one group is an independently decodable GOP)
- `priority`: subscribe/publish priority (`i8`)
- `sub`: subscription id
- `reason` (drop only): `skip` / `drop` / `stale` / `superseded` / `stale_unjudged`

Instrumentation points (`moq-net/src/lite/publisher.rs`):

- `forward`: `GroupServe` completes successfully (before `writer.finish()`)
- `drop`: `GroupServe::settle` records `GroupDrop`

> Observation: under netem impairment the default relay still forwards all groups (`drop=0`);
> packet loss is handled by QUIC retransmission and receiver `--max-delay`. Relay-side `drop`
> only appears after we implement a scheduling policy.

## 7. Baseline Table Template

| Profile | Policy | p95 latency | Stalls | PSNR | Keyframe survival | Delivery rate |
| --- | --- | --- | --- | --- | --- | --- |
| clean | FIFO | | | | | |
| loss10 | FIFO | | | | | |
| loss20 | FIFO | | | | | |

## 8. Validity Threats

- WSL/container scheduling jitter: fix CPU quota, disable background jobs, repeat 5 times.
- netem nondeterminism: fix gemodel parameters, record actual loss; cross-check with seeded `moq-shaper` if needed.
- Encoding differences: same source and x264 parameters.
- Clocks: same-host nodes share a monotonic clock; cross-host needs chrony/PTP.

## 9. Decision Gate

End of week 4: if single-subscriber "priority vs FIFO" improves by <10%, pause module work and
re-scope the contribution (group-level atomic drop / multi-subscriber fairness / calibratable
frame-level mapping).
