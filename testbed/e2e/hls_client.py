#!/usr/bin/env python3
"""Measure per-frame latency of an HLS stream using the publisher's SEI tags."""
import argparse
import csv
import time

import av
from av.sidedata.sidedata import Type

UUID = b"MOQ-E2E-LATENCY!"


def parse_latency_sei(frame):
    try:
        buf = bytes(frame.side_data[Type.SEI_UNREGISTERED])
    except Exception:
        return None
    if len(buf) < 16 + 16 + 8 or buf[:16] != UUID:
        return None
    try:
        ts_us = int(buf[16:32].decode("ascii"), 16)
        idx = int(buf[32:40].decode("ascii"), 16)
    except Exception:
        return None
    return ts_us, idx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8888/live/test/index.m3u8")
    ap.add_argument("--duration", type=float, default=15.0)
    ap.add_argument("--out", default="hls_frames.csv")
    ap.add_argument("--probe", action="store_true")
    args = ap.parse_args()

    opts = {"fflags": "nobuffer", "flags": "low_delay"}
    container = av.open(args.url, options=opts)
    stream = container.streams.video[0]
    t0 = None
    f = open(args.out, "w", newline="")
    w = csv.writer(f)
    w.writerow(["recv_us", "sei_us", "latency_ms", "idx", "pts", "psnr"])
    n = 0
    miss = 0
    while t0 is None or time.monotonic() - t0 < args.duration:
        try:
            frame = next(container.decode(stream))
        except StopIteration:
            break
        except Exception as e:
            print("decode error", e)
            break
        recv_us = time.time_ns() // 1000
        info = parse_latency_sei(frame)
        if info is None:
            miss += 1
            continue
        ts_us, idx = info
        lat = (recv_us - ts_us) / 1000.0
        if t0 is None:
            t0 = time.monotonic()
        w.writerow([recv_us, ts_us, f"{lat:.3f}", idx, frame.pts, ""])
        f.flush()
        if args.probe and n < 10:
            print("frame", n, "idx", idx, "lat_ms", round(lat, 1), "pts", frame.pts)
        n += 1
    f.close()
    container.close()
    print(f"[hls] frames={n} missing_sei={miss}")


if __name__ == "__main__":
    main()
