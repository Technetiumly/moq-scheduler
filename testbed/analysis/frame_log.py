#!/usr/bin/env python3
"""Record per-frame H.264 Annex-B arrival times and NAL types.

Usage:
    moq export ... h264 | python3 frame_log.py --out recv.h264 --log frames.csv --summary frames.json

Notes:
- Only VCL NAL units are counted (type 1 non-keyframe / type 5 IDR keyframe).
- Assumes one slice per frame; holds for single-slice x264 output.
- Timestamps use the host monotonic clock (time.time_ns), same source as subscriber start time.
"""
import argparse
import json
import os
import sys
import time

VCL_TYPES = {1, 5}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="Output path for received bitstream")
    ap.add_argument("--log", required=True, help="Per-frame CSV")
    ap.add_argument("--summary", help="Summary JSON")
    ap.add_argument("--start-ns", type=int, help="Subscriber start time (ns), used for first-frame latency")
    args = ap.parse_args()

    out = open(args.out, "wb")
    log = open(args.log, "w", buffering=1)
    log.write("ts_ns,nal_type,size\n")

    buf = b""
    base = 0              # Absolute offset of buf[0]
    nal_start = None      # Absolute start of the current NAL (after the start code)
    nal_type = None
    aud_ts = []
    vcl_ts = []
    keyframes = 0
    idr_count = 0
    has_aud = False
    pending_aud = False

    while True:
        chunk = os.read(0, 4096)
        if not chunk:
            break

        out.write(chunk)
        out.flush()

        # Keep the last 3 bytes to handle start codes spanning chunks
        if len(buf) > 3:
            drop = len(buf) - 3
            buf = buf[drop:]
            base += drop
        buf += chunk

        # Parse the NAL header left over from the previous chunk
        if nal_start is not None and nal_type is None:
            off = nal_start - base
            if 0 <= off < len(buf):
                nal_type = buf[off] & 0x1F

        pos = 0
        while True:
            idx = buf.find(b"\x00\x00\x01", pos)
            if idx < 0:
                break
            abs_idx = base + idx

            if nal_start is not None and nal_type is not None:
                size = abs_idx - nal_start
                if size > 0:
                    ts = time.time_ns()
                    log.write(f"{ts},{nal_type},{size}\n")
                    if nal_type == 9:          # AUD: start of a frame
                        has_aud = True
                        aud_ts.append(ts)
                        pending_aud = True
                    elif nal_type in VCL_TYPES:
                        vcl_ts.append(ts)
                        if nal_type == 5:
                            idr_count += 1
                        if pending_aud:
                            if nal_type == 5:
                                keyframes += 1
                            pending_aud = False

            nal_start = abs_idx + 3
            nal_type = None
            hdr = idx + 3
            if hdr < len(buf):
                nal_type = buf[hdr] & 0x1F
            pos = idx + 3

        # Try again to read the new NAL header
        if nal_start is not None and nal_type is None:
            off = nal_start - base
            if 0 <= off < len(buf):
                nal_type = buf[off] & 0x1F

    out.close()
    log.close()

    # Count frames by AUD when present; otherwise fall back to counting VCL NALs
    frame_ts = aud_ts if has_aud else vcl_ts
    keyframes_final = keyframes if has_aud else idr_count

    stalls = 0
    stall_ms = 0.0
    for a, b in zip(frame_ts, frame_ts[1:]):
        gap = (b - a) / 1e6
        if gap > 200.0:
            stalls += 1
            stall_ms += gap

    first_frame_ms = None
    if args.start_ns and frame_ts:
        first_frame_ms = round((frame_ts[0] - args.start_ns) / 1e6, 1)

    summary = {
        "frames": len(frame_ts),
        "keyframes": keyframes_final,
        "has_aud": has_aud,
        "stalls": stalls,
        "stall_ms": round(stall_ms, 1),
        "first_frame_ms": first_frame_ms,
        "first_ts_ns": frame_ts[0] if frame_ts else None,
        "last_ts_ns": frame_ts[-1] if frame_ts else None,
        "duration_ms": round((frame_ts[-1] - frame_ts[0]) / 1e6, 1) if len(frame_ts) > 1 else 0,
    }
    if args.summary:
        with open(args.summary, "w") as f:
            json.dump(summary, f)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
