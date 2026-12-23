#!/usr/bin/env python3
"""Publish an Annex-B H.264 file over RTMP with a per-frame wallclock SEI.

Frames are paced at --fps (default 30) and each frame gets a SEI
user_data_unregistered message containing the UUID "MOQ-E2E-LATENCY!",
the send time as 16 ASCII hex digits (microseconds) and the source frame
index as 8 ASCII hex digits.  The bitstream is piped to ffmpeg with
-c copy, so the SEI survives HLS segmentation and WebRTC packetization.
"""
import argparse
import subprocess
import sys
import time

UUID = b"MOQ-E2E-LATENCY!"


def split_frames(data):
    n = len(data)
    positions = []
    i = 0
    while i + 3 < n:
        if data[i] == 0 and data[i + 1] == 0 and data[i + 2] == 1:
            positions.append(i)
            i += 3
        else:
            i += 1
    bounds = [0]
    for p in positions:
        if p > 0 and p + 3 < n and (data[p + 3] & 0x1F) == 9:
            if p != bounds[-1]:
                bounds.append(p)
    bounds.append(n)
    return [data[bounds[k]:bounds[k + 1]] for k in range(len(bounds) - 1)]


def nal_starts(fr):
    out = []
    i = 0
    while i + 3 < len(fr):
        if fr[i] == 0 and fr[i + 1] == 0 and fr[i + 2] == 1:
            out.append(i)
            i += 3
        else:
            i += 1
    return out


def make_sei(ts_us, idx):
    payload = UUID + f"{ts_us:016x}".encode() + f"{idx:08x}".encode()
    return b"\x00\x00\x00\x01\x06" + bytes([5, len(payload)]) + payload + b"\x80"


def add_sei(fr, ts_us, idx):
    ls = nal_starts(fr)
    pos = 0
    if ls and (fr[ls[0] + 3] & 0x1F) == 9:
        pos = ls[1] if len(ls) > 1 else len(fr)
    return fr[:pos] + make_sei(ts_us, idx) + fr[pos:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--h264", default="/root/hlsrtc/test.h264")
    ap.add_argument("--rtmp", default="rtmp://127.0.0.1:1935/live/test")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--warmup", type=float, default=0.0)
    ap.add_argument("--log", default="")
    args = ap.parse_args()

    frames = split_frames(open(args.h264, "rb").read())
    print(f"[pub] loaded {len(frames)} frames", file=sys.stderr, flush=True)

    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-fflags", "nobuffer",
        "-flags", "low_delay", "-f", "h264", "-framerate", str(args.fps),
        "-i", "pipe:0", "-c", "copy", "-flvflags", "no_duration_filesize",
        "-f", "flv", args.rtmp,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    log = open(args.log, "w") if args.log else None
    if log:
        log.write("pub_idx,seq,send_us\n")
    time.sleep(args.warmup)
    start = time.monotonic()
    n = int(args.duration * args.fps)
    for i in range(n):
        target = start + i / args.fps
        while True:
            now = time.monotonic()
            if now >= target:
                break
            time.sleep(min(0.002, target - now))
        ts_us = time.time_ns() // 1000
        seq = i % len(frames)
        data = add_sei(frames[seq], ts_us, seq)
        try:
            proc.stdin.write(data)
            proc.stdin.flush()
        except BrokenPipeError:
            break
        if log:
            log.write(f"{i},{seq},{ts_us}\n")
    try:
        proc.stdin.close()
    except Exception:
        pass
    err = proc.stderr.read().decode(errors="replace")
    proc.wait()
    if log:
        log.close()
    if err.strip():
        print(err[-2000:], file=sys.stderr, flush=True)
    print(f"[pub] done frames={n} rc={proc.returncode}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
