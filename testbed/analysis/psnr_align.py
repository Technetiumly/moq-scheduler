#!/usr/bin/env python3
"""Frame-aligned PSNR / SSIM of a received H.264 stream against the source video.

Usage:
    python3 psnr_align.py --recv /root/moq-testbed/data/e1/fifo_loss10_r1/recv.h264 \
        --out /root/moq-testbed/data/e1/fifo_loss10_r1/psnr.json

Decoding uses the `moq-testbed` Docker image (ffmpeg). Frame matching downsamples to
160x90 grayscale and picks the closest source frame (source loops every 20 s, so
matches are by content, not index). PSNR/SSIM are computed on full 640x360 luma.
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np

W = int(os.environ.get("PSNR_WIDTH", "640"))
H = int(os.environ.get("PSNR_HEIGHT", "360"))
IMG = "moq-testbed:latest"
LOCAL = os.environ.get("PSNR_LOCAL_FFMPEG") == "1"


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-2000:])
        raise SystemExit(f"command failed: {' '.join(cmd)}")


def decode(mount, in_path, out_host, work_host, max_frames=None):
    limit = ["-frames:v", str(max_frames)] if max_frames else []
    if LOCAL:
        host_dir = mount.split(":")[0]
        inp = in_path
        if inp.startswith("/media"):
            inp = host_dir + inp[len("/media"):]
        run(["ffmpeg", "-v", "error", "-y", "-i", inp, *limit,
             "-f", "rawvideo", "-pix_fmt", "gray", out_host])
        return
    run([
        "docker", "run", "--rm", "-v", mount, "-v", f"{work_host}:/work", IMG,
        "ffmpeg", "-v", "error", "-y", "-i", in_path, *limit,
        "-f", "rawvideo", "-pix_fmt", "gray", "/work/__decode_tmp.gray",
    ])
    os.replace(os.path.join(work_host, "__decode_tmp.gray"), out_host)


def unwrap_timeline(match, n_src):
    """Unwrap content-match indices using the nearest signed wrap.

    A small backward match wobble (e.g. 42 -> 41) must not be treated as a
    full forward wrap (+n_src), which otherwise inflates the timeline by a
    whole clip per noisy frame.
    """
    u = [int(match[0])]
    half = n_src / 2.0
    for m in match[1:]:
        j = int(m)
        prev = u[-1]
        diff = j - (prev % n_src)
        if diff < -half:
            diff += n_src
        elif diff > half:
            diff -= n_src
        u.append(prev + diff)
    return u


def box_mean(x, win=8):
    pad = win // 2
    xp = np.pad(x, pad, mode="edge")
    ii = np.cumsum(np.cumsum(xp, axis=0), axis=1)
    ii = np.pad(ii, ((1, 0), (1, 0)), mode="constant")
    h, w = x.shape
    s = ii[win:win + h, win:win + w] - ii[:h, win:win + w] - ii[win:win + h, :w] + ii[:h, :w]
    return s / (win * win)


def ssim(a, b, win=8):
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    mu_a = box_mean(a, win)
    mu_b = box_mean(b, win)
    va = box_mean(a * a, win) - mu_a ** 2
    vb = box_mean(b * b, win) - mu_b ** 2
    cov = box_mean(a * b, win) - mu_a * mu_b
    s = ((2 * mu_a * mu_b + c1) * (2 * cov + c2)) / (
        (mu_a ** 2 + mu_b ** 2 + c1) * (va + vb + c2)
    )
    return float(s.mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default=os.environ.get("PSNR_WORK", "/root/moq-testbed/data"))
    ap.add_argument("--src-raw", default=os.environ.get("PSNR_SRC_RAW", "/root/moq-testbed/data/src.gray"))
    ap.add_argument("--src-mount", default=os.environ.get("PSNR_SRC_MOUNT", "/root/moq-testbed/media:/media:ro"))
    ap.add_argument("--src-in", default=os.environ.get("PSNR_SRC_IN", "/media/test.mp4"))
    args = ap.parse_args()

    work = args.work
    if not os.path.exists(args.src_raw):
        decode(args.src_mount, args.src_in, args.src_raw, work)

    src = np.fromfile(args.src_raw, dtype=np.uint8)
    n_src = len(src) // (W * H)
    src = src[: n_src * W * H].reshape(n_src, H, W)

    recv_host = args.recv
    recv_dir = os.path.dirname(recv_host)
    recv_name = os.path.basename(recv_host)
    tmp_name = f"__recv_tmp_{os.getpid()}.gray"
    tmp_host = os.path.join(work, tmp_name)
    max_frames = 2 * n_src
    if LOCAL:
        run(["ffmpeg", "-v", "error", "-y", "-i", recv_host,
             "-frames:v", str(max_frames + 1),
             "-f", "rawvideo", "-pix_fmt", "gray", tmp_host])
    else:
        run([
            "docker", "run", "--rm", "-v", f"{recv_dir}:/data:ro", "-v", f"{work}:/work", IMG,
            "ffmpeg", "-v", "error", "-y", "-i", f"/data/{recv_name}",
            "-frames:v", str(max_frames + 1),
            "-f", "rawvideo", "-pix_fmt", "gray", f"/work/{tmp_name}",
        ])
    n_recv = os.path.getsize(tmp_host) // (W * H)
    if n_recv > max_frames:
        os.remove(tmp_host)
        err = (f"decode anomaly: n_recv>{max_frames} (2*n_src); "
               f"corrupt H.264 stream?")
        sys.stderr.write(err + "\n")
        with open(args.out, "w") as f:
            json.dump({"n_recv": n_recv, "n_src": n_src, "error": "decode_anomaly"}, f)
        raise SystemExit(2)
    recv = np.fromfile(tmp_host, dtype=np.uint8)
    os.remove(tmp_host)
    n_recv = len(recv) // (W * H)
    recv = recv[: n_recv * W * H].reshape(n_recv, H, W)
    if n_recv == 0:
        print(json.dumps({"n_recv": 0, "n_src": n_src}))
        return

    # ~160x90 grayscale for matching (adaptive downsample so 1080p is not 9x slower)
    step = max(1, H // 90)
    S = src[:, ::step, ::step].reshape(n_src, -1).astype(np.float32)
    R = recv[:, ::step, ::step].reshape(n_recv, -1).astype(np.float32)
    s2 = (S * S).sum(axis=1)[None, :]
    r2 = (R * R).sum(axis=1)[:, None]
    dist = r2 + s2 - 2.0 * (R @ S.T)
    match = dist.argmin(axis=1)

    # Timeline (freeze-aware): missing source slots hold the last received frame.
    u = unwrap_timeline(match, n_src)
    timeline_len = u[-1] - u[0] + 1
    if timeline_len > max(2 * n_src, 3 * n_recv):
        err = (f"timeline drift: len={timeline_len} (n_recv={n_recv}, "
               f"n_src={n_src}); corrupt H.264 stream?")
        sys.stderr.write(err + "\n")
        with open(args.out, "w") as f:
            json.dump({"n_recv": n_recv, "n_src": n_src, "timeline_len": timeline_len,
                       "error": "timeline_drift"}, f)
        raise SystemExit(2)

    ssim_step = max(1, H // 360)
    psnrs = []
    ssims = []
    for i, j in enumerate(match):
        a = recv[i].astype(np.float32)
        b = src[j].astype(np.float32)
        mse = float(((a - b) ** 2).mean())
        psnrs.append(99.0 if mse == 0 else float(10.0 * np.log10(255.0 ** 2 / mse)))
        ssims.append(ssim(a[::ssim_step, ::ssim_step], b[::ssim_step, ::ssim_step]))

    cache = {}

    def pair_metrics(held, cur):
        key = (held, cur)
        if key not in cache:
            a = src[held].astype(np.float32)
            b = src[cur].astype(np.float32)
            mse = float(((a - b) ** 2).mean())
            p = 99.0 if mse == 0 else float(10.0 * np.log10(255.0 ** 2 / mse))
            cache[key] = (p, ssim(a[::ssim_step, ::ssim_step], b[::ssim_step, ::ssim_step]))
        return cache[key]

    timeline_psnr = []
    timeline_ssim = []
    freeze_psnr = []
    freeze_ssim = []
    recv_cur = 0
    for t in range(u[0], u[-1] + 1):
        while recv_cur + 1 < len(u) and u[recv_cur + 1] <= t:
            recv_cur += 1
        cur_src = t % n_src
        held_src = u[recv_cur] % n_src
        if u[recv_cur] == t:
            timeline_psnr.append(99.0)
            timeline_ssim.append(1.0)
        else:
            p, s = pair_metrics(held_src, cur_src)
            timeline_psnr.append(p)
            timeline_ssim.append(s)
            freeze_psnr.append(p)
            freeze_ssim.append(s)
    timeline_len = len(timeline_psnr)
    freeze_slots = len(freeze_psnr)

    out = {
        "n_recv": int(n_recv),
        "n_src": int(n_src),
        "psnr_mean": round(float(np.mean(psnrs)), 2),
        "psnr_median": round(float(np.median(psnrs)), 2),
        "psnr_min": round(float(np.min(psnrs)), 2),
        "ssim_mean": round(float(np.mean(ssims)), 4),
        "timeline_len": int(timeline_len),
        "freeze_slots": int(freeze_slots),
        "freeze_fraction": round(freeze_slots / timeline_len, 4) if timeline_len else 0.0,
        "eff_fps": round(30.0 * n_recv / timeline_len, 2) if timeline_len else 0.0,
        "psnr_timeline_mean": round(float(np.mean(timeline_psnr)), 2),
        "ssim_timeline_mean": round(float(np.mean(timeline_ssim)), 4),
        "psnr_freeze_mean": round(float(np.mean(freeze_psnr)), 2) if freeze_psnr else None,
        "ssim_freeze_mean": round(float(np.mean(freeze_ssim)), 4) if freeze_ssim else None,
        "match_first": int(match[0]),
        "match_last": int(match[-1]),
    }
    with open(args.out, "w") as f:
        json.dump(out, f)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
