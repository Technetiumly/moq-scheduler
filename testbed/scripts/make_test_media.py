#!/usr/bin/env python3
"""Generate the paper's test H.264 clips and gray references from NTIA/ITS Y4M.

The 640x360 main clip and the 1080p multi-bitrate clips share one encoder
configuration (libx264 veryfast, CBR, GOP=30, no B-frames, AUD, scenecut=0,
keyint_min=16).  The 640x360 clip is downscaled from the 1080p 4:2:2 Y4M and
uses Constrained Baseline; 1080p uses High.  The `.gray` reference is decoded
from the encoded H.264 (raw 8-bit gray frames), matching the evaluation
pipeline in testbed/analysis/psnr_align.py.

Examples (run with an ffmpeg/ffprobe on PATH, e.g. the conda `moqcpp` env):
  python3 make_test_media.py --seq aspen --out ~/kf-exp/media_new --download
  python3 make_test_media.py --seq redkayak --out ~/kf-exp/media_new --download
  python3 make_test_media.py --source aspen_1080p.y4m --seq aspen --out media_new
"""
import argparse
import os
import shutil
import subprocess
import sys

DERF_Y4M = "https://media.xiph.org/video/derf/y4m/"
SOURCES = {
    "aspen": "aspen_1080p.y4m",
    "redkayak": "red_kayak_1080p.y4m",
}
FRAMES = 570
WIDTH, HEIGHT = 1920, 1080


def run(cmd):
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)


def get_source(seq, source, cache_dir, download):
    if source:
        if not os.path.exists(source):
            raise SystemExit(f"source not found: {source}")
        return source
    name = SOURCES[seq]
    path = os.path.join(cache_dir, name)
    if os.path.exists(path):
        return path
    if not download:
        raise SystemExit(f"missing {path}; pass --source or --download")
    os.makedirs(cache_dir, exist_ok=True)
    url = DERF_Y4M + name
    tmp = path + ".part"
    run(["curl", "-L", "--fail", "--retry", "3", "-o", tmp, url])
    os.replace(tmp, path)
    return path


def encode(src, out, rate_kbps, scale=None, profile="high"):
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src,
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-profile:v", profile,
        "-pix_fmt", "yuv420p",
    ]
    if scale:
        cmd += ["-vf", f"scale={scale[0]}:{scale[1]}:flags=bicubic"]
    cmd += [
        "-b:v", f"{rate_kbps}k", "-minrate", f"{rate_kbps}k",
        "-maxrate", f"{rate_kbps}k", "-bufsize", f"{rate_kbps * 2}k",
        "-g", "30", "-bf", "0",
        "-x264-params", "aud=1:scenecut=0:keyint_min=16",
        "-f", "h264", out,
    ]
    run(cmd)
    if os.path.getsize(out) == 0:
        raise SystemExit(f"empty output: {out}")


def make_gray(h264, gray, width, height):
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", h264,
         "-pix_fmt", "gray", "-f", "rawvideo", gray])
    expected = FRAMES * width * height
    actual = os.path.getsize(gray)
    if actual != expected:
        raise SystemExit(f"{gray}: expected {expected} bytes, got {actual}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seq", choices=sorted(SOURCES), default="aspen")
    ap.add_argument("--source", help="local NTIA Y4M (4:2:2 1080p); default: download")
    ap.add_argument("--cache-dir", default=".")
    ap.add_argument("--download", action="store_true",
                    help="download the DERF Y4M into --cache-dir")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--rates", default="2,4,8",
                    help="comma-separated 1080p CBR rates in Mbps")
    ap.add_argument("--skip-640", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise SystemExit(f"{tool} not found on PATH")

    src = get_source(args.seq, args.source, args.cache_dir, args.download)
    os.makedirs(args.out, exist_ok=True)

    rates = [int(r) for r in args.rates.split(",")]
    jobs = []
    if not args.skip_640:
        jobs.append((f"{args.seq}_640x360_2M.h264", 2000, "baseline", (640, 360), 640, 360))
    for r in rates:
        jobs.append((f"{args.seq}_1080p_{r}M.h264", r * 1000, "high", None, WIDTH, HEIGHT))

    for name, rate, profile, scale, w, h in jobs:
        h264 = os.path.join(args.out, name)
        gray = os.path.splitext(h264)[0] + ".gray"
        if args.force or not os.path.exists(h264):
            encode(src, h264, rate, scale=scale, profile=profile)
        if args.force or not os.path.exists(gray):
            make_gray(h264, gray, w, h)
        print(f"ok: {h264} ({os.path.getsize(h264)} bytes), {gray} ({os.path.getsize(gray)} bytes)")


if __name__ == "__main__":
    sys.exit(main())
