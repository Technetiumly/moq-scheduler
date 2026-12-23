#!/usr/bin/env python3
"""Parse SEI timestamps from a received H.264 stream and compute per-frame latency.

The pacer inserts a SEI user_data_unregistered NAL (UUID "MOQTEST-LATENCY!") right
after each AUD with the send time in µs. frames.csv (from frame_log.py) records the
arrival timestamp of each AUD. Matching them in order gives receive - send per frame.

Usage:
    python3 latency_parse.py --recv recv.h264 --frames frames.csv --out latency.json
"""
import argparse
import csv
import json
import os
import sys

UUID = b"MOQTEST-LATENCY!"


def parse_sei_ts(rbsp):
    # remove emulation prevention bytes
    out = bytearray()
    zeros = 0
    for b in rbsp:
        if zeros >= 2 and b == 3:
            zeros = 0
            continue
        out.append(b)
        zeros = zeros + 1 if b == 0 else 0
    if len(out) < 2 or out[0] != 5:
        return None
    size = out[1]
    payload = bytes(out[2:2 + size])
    if len(payload) < 24 or payload[:16] != UUID:
        return None
    return int.from_bytes(payload[16:24], "big")


def parse_recv(path):
    data = open(path, "rb").read()
    n = len(data)
    positions = []
    i = 0
    while i < n - 3:
        if data[i] == 0 and data[i + 1] == 0 and data[i + 2] == 1:
            positions.append(i)
            i += 3
        else:
            i += 1
    frames = []  # sei timestamp (or None) per frame
    pending_sei = None  # SEI seen before the first AUD (parameter-set-only frame)
    for idx, p in enumerate(positions):
        if p + 3 >= n:
            continue
        typ = data[p + 3] & 0x1F
        end = positions[idx + 1] if idx + 1 < len(positions) else n
        if typ == 9:
            if not frames and pending_sei is not None:
                frames.append(pending_sei)
                pending_sei = None
            frames.append(None)
        elif typ == 6:
            rbsp = data[p + 4:end]
            ts = parse_sei_ts(rbsp)
            if ts is not None:
                if frames:
                    frames[-1] = ts
                else:
                    pending_sei = ts
    if not frames and pending_sei is not None:
        frames.append(pending_sei)
    return frames


def aud_arrivals(csv_path):
    arr = []
    with open(csv_path, newline="") as f:
        for row in csv.DictReader(f):
            if row.get("nal_type") == "9":
                arr.append(int(row["ts_ns"]))
    return arr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recv", required=True)
    ap.add_argument("--frames", required=True)
    ap.add_argument("--out")
    args = ap.parse_args()

    sei = parse_recv(args.recv)
    arr = aud_arrivals(args.frames)
    n = min(len(sei), len(arr))
    lat = []
    for i in range(n):
        if sei[i] is None:
            continue
        lat.append(arr[i] / 1e6 - sei[i] / 1e3)

    # Drop impossible negatives (SEI/AUD misalignment when very few frames arrive).
    n_negative = sum(1 for x in lat if x < -100.0)
    lat = [x for x in lat if x >= -100.0]

    gaps = []
    for a, b in zip(arr, arr[1:]):
        gaps.append((b - a) / 1e6)

    def pct(vals, q):
        if not vals:
            return None
        s = sorted(vals)
        idx = min(len(s) - 1, int(round(q * (len(s) - 1))))
        return round(s[idx], 2)

    out = {
        "n_aud": len(arr),
        "n_sei": sum(1 for x in sei if x is not None),
        "n_latency": len(lat),
        "n_negative": int(n_negative),
        "latency_mean_ms": round(sum(lat) / len(lat), 2) if lat else None,
        "latency_p50_ms": pct(lat, 0.50),
        "latency_p95_ms": pct(lat, 0.95),
        "latency_max_ms": round(max(lat), 2) if lat else None,
        "stalls_gt_200ms": sum(1 for g in gaps if g > 200.0),
        "stall_ms_total": round(sum(g for g in gaps if g > 200.0), 1),
    }
    if args.out:
        with open(args.out, "w") as f:
            json.dump(out, f)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
