#!/usr/bin/env python3
"""Summarize LL-HLS / WebRTC per-frame latency and freeze-aware PSNR."""
import argparse
import csv
import glob
import os
import statistics

import numpy as np

W = int(os.environ.get("PSNR_WIDTH", "640"))
H = int(os.environ.get("PSNR_HEIGHT", "360"))


def pct(vals, q):
    if not vals:
        return float("nan")
    s = sorted(vals)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def timeline_metrics(idxs, src):
    n_src = len(src)
    if not idxs:
        return None
    u = [int(idxs[0])]
    for j in idxs[1:]:
        prev = u[-1]
        d = (int(j) - (prev % n_src)) % n_src
        if d == 0:
            continue
        u.append(prev + d)
    timeline_len = u[-1] - u[0] + 1
    # map absolute timeline index -> received flag
    recv_set = set(u)
    held = u[0]
    ui = 0
    psnr_t = []
    freeze = 0
    for t in range(u[0], u[-1] + 1):
        while ui + 1 < len(u) and u[ui + 1] <= t:
            ui += 1
            held = u[ui]
        if t in recv_set:
            psnr_t.append(99.0)
        else:
            a = src[held % n_src].astype(np.float32)
            b = src[t % n_src].astype(np.float32)
            mse = float(((a - b) ** 2).mean())
            p = 99.0 if mse == 0 else float(10.0 * np.log10(255.0 ** 2 / mse))
            psnr_t.append(p)
            freeze += 1
    return {
        "n_unique": len(u),
        "timeline_len": timeline_len,
        "fit_fps": 30.0 * len(u) / timeline_len if timeline_len else 0.0,
        "freeze_fraction": freeze / timeline_len if timeline_len else 0.0,
        "psnr_t": float(np.mean(psnr_t)) if psnr_t else float("nan"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/root/hlsrtc/results_e2e")
    ap.add_argument("--src-raw", default="/root/hlsrtc/src.gray")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    raw = np.memmap(args.src_raw, dtype=np.uint8, mode="r")
    n_src = len(raw) // (W * H)
    src = raw[: n_src * W * H].reshape(n_src, H, W)

    runs = []
    for path in sorted(glob.glob(os.path.join(args.root, "**", "frames.csv"), recursive=True)):
        parts = path.split(os.sep)
        scheme = parts[-3]
        profile = parts[-4]
        rep = parts[-2]
        rows = list(csv.DictReader(open(path)))
        lat = []
        idxs = []
        recv = []
        for r in rows:
            try:
                v = float(r["latency_ms"])
                idx = int(r["idx"])
                t = int(r["recv_us"])
            except Exception:
                continue
            if v < 0:
                continue
            lat.append(v)
            idxs.append(idx)
            recv.append(t)
        if not lat:
            runs.append({"profile": profile, "scheme": scheme, "rep": rep, "n": 0})
            continue
        tm = timeline_metrics(idxs, src)
        span = (recv[-1] - recv[0]) / 1e6 if len(recv) > 1 else 0.0
        wall_fps = len(lat) / span if span > 0 else 0.0
        runs.append({
            "profile": profile,
            "scheme": scheme,
            "rep": rep,
            "n": len(lat),
            "p50_ms": pct(lat, 0.5),
            "p95_ms": pct(lat, 0.95),
            "p99_ms": pct(lat, 0.99),
            "mean_ms": statistics.mean(lat),
            "wall_fps": wall_fps,
            "fit_fps": tm["fit_fps"],
            "freeze": tm["freeze_fraction"],
            "psnr_t": tm["psnr_t"],
        })

    fields = ["profile", "scheme", "rep", "n", "p50_ms", "p95_ms", "p99_ms",
              "mean_ms", "wall_fps", "fit_fps", "freeze", "psnr_t"]
    out = args.out or os.path.join(args.root, "summary_e2e.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in runs:
            w.writerow({k: (round(r[k], 3) if isinstance(r.get(k), float) else r.get(k, ""))
                        for k in fields})

    groups = {}
    for r in runs:
        groups.setdefault((r["profile"], r["scheme"]), []).append(r)
    print(f"{'profile':8s} {'scheme':7s} {'n':>3s} {'p50':>8s} {'p95':>8s} {'wallfps':>8s} "
          f"{'fitfps':>7s} {'psnr_t':>7s} {'freeze':>7s}")
    for (profile, scheme), rs in sorted(groups.items()):
        def ms(k):
            v = [r[k] for r in rs if isinstance(r.get(k), (int, float)) and r.get(k) == r.get(k)]
            return f"{statistics.mean(v):.1f}±{statistics.stdev(v):.1f}" if len(v) > 1 else (
                f"{v[0]:.1f}" if v else "na")
        print(f"{profile:8s} {scheme:7s} {len(rs):3d} {ms('p50_ms'):>8s} {ms('p95_ms'):>8s} "
              f"{ms('wall_fps'):>8s} {ms('fit_fps'):>7s} {ms('psnr_t'):>7s} {ms('freeze'):>7s}")


if __name__ == "__main__":
    main()
