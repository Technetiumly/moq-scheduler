#!/usr/bin/env python3
"""Real-time H.264 Annex-B pacer with per-frame SEI timestamp.

Splits an Annex-B file into frames at AUD NAL units (type 9), inserts a SEI
user_data_unregistered NAL right after the AUD carrying the send time (µs, big-endian,
UUID "MOQTEST-LATENCY!"), and writes one frame per 1/fps seconds to stdout forever.

Usage:
    python3 pace_h264.py --input test.h264 --fps 30 | moq ... import ... h264
"""
import argparse
import sys
import time

UUID = b"MOQTEST-LATENCY!"  # 16 bytes


def add_epb(rbsp):
    out = bytearray()
    zeros = 0
    for b in rbsp:
        if zeros >= 2 and b <= 3:
            out.append(3)
            zeros = 0
        out.append(b)
        zeros = zeros + 1 if b == 0 else 0
    return bytes(out)


def make_sei(ts_us):
    payload = UUID + int(ts_us).to_bytes(8, "big")
    rbsp = bytes([5, len(payload)]) + payload + b"\x80"
    return b"\x00\x00\x00\x01\x06" + add_epb(rbsp)


def build_frames(data):
    n = len(data)
    positions = []
    i = 0
    while i < n - 3:
        if data[i] == 0 and data[i + 1] == 0 and data[i + 2] == 1:
            positions.append(i)
            i += 3
        else:
            i += 1

    boundaries = [0]
    for p in positions:
        if p > 0 and p + 3 < n and (data[p + 3] & 0x1F) == 9:
            if p != boundaries[-1]:
                boundaries.append(p)
    boundaries.append(n)

    frames = []
    for a, b in zip(boundaries, boundaries[1:]):
        chunk = data[a:b]
        ins = 0
        lpos = []
        j = 0
        m = len(chunk)
        while j < m - 3:
            if chunk[j] == 0 and chunk[j + 1] == 0 and chunk[j + 2] == 1:
                lpos.append(j)
                j += 3
            else:
                j += 1
        for k, lp in enumerate(lpos):
            if lp + 3 < m and (chunk[lp + 3] & 0x1F) == 9:
                ins = lpos[k + 1] if k + 1 < len(lpos) else m
                break
        frames.append((chunk, ins))
    if not frames:
        frames = [(data, 0)]
    return frames


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--duration", type=float, default=0.0, help="0 = loop until killed")
    ap.add_argument("--no-sei", action="store_true")
    args = ap.parse_args()

    with open(args.input, "rb") as f:
        data = f.read()
    frames = build_frames(data)
    sys.stderr.write(f"pacer: {len(frames)} frames, {len(data)} bytes, sei={not args.no_sei}\n")
    sys.stderr.flush()

    period = 1.0 / args.fps
    out = sys.stdout.buffer
    start = time.monotonic()
    idx = 0
    try:
        while True:
            if args.duration > 0 and idx / args.fps >= args.duration:
                break
            chunk, ins = frames[idx % len(frames)]
            if args.no_sei:
                out.write(chunk)
            else:
                ts_us = time.time_ns() // 1000
                out.write(chunk[:ins])
                out.write(make_sei(ts_us))
                out.write(chunk[ins:])
            out.flush()
            idx += 1
            target = start + idx * period
            now = time.monotonic()
            if target > now:
                time.sleep(target - now)
            elif now - target > period * 2:
                start = now - idx * period
    except BrokenPipeError:
        pass


if __name__ == "__main__":
    main()
