#!/usr/bin/env python3
"""Summarize MoQ netem runs: latency percentiles + freeze-aware PSNR."""
import argparse
import csv
import glob
import json
import os
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PSNR = os.path.join(HERE, "psnr_align.py")
PY = "/root/rtcenv/bin/python"
SRC_RAW = "/root/hlsrtc/src.gray"


def pct(vals, q):
    if not vals:
        return float("nan")
    s = sorted(vals)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def ensure_psnr(run_dir):
    pj = os.path.join(run_dir, "psnr.json")
    recv = os.path.join(run_dir, "recv.h264")
    if os.path.exists(pj) or not os.path.exists(recv):
        if os.path.exists(pj):
            try:
                return json.load(open(pj))
            except Exception:
                pass
        return None
    env = os.environ.copy()
    env.update({"PSNR_LOCAL_FFMPEG": "1", "PSNR_WIDTH": "640", "PSNR_HEIGHT": "360"})
    os.makedirs("/tmp/psnrwork", exist_ok=True)
    r = subprocess.run(
        [PY, PSNR, "--recv", recv, "--out", pj, "--src-raw", SRC_RAW, "--work", "/tmp/psnrwork"],
        env=env, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        print("psnr failed", run_dir, r.stderr[-200:], file=sys.stderr)
        return None
    try:
        return json.load(open(pj))
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    rows = []
    for obj in sorted(glob.glob(os.path.join(args.root, "*", "*", "r*", "objects.csv"))):
        run_dir = os.path.dirname(obj)
        parts = obj.split(os.sep)
        mode_label = parts[-3]
        profile = parts[-4]
        rep = parts[-2]
        lats, kf_lats = [], []
        for r in csv.DictReader(open(obj)):
            try:
                v = float(r["latency_ms"])
            except Exception:
                continue
            if v < 0:
                continue
            lats.append(v)
            if r.get("subgroup_id") == "0":
                kf_lats.append(v)
        ps = ensure_psnr(run_dir) or {}
        rows.append({
            "profile": profile,
            "mode": mode_label,
            "rep": rep,
            "n": len(lats),
            "p50_ms": pct(lats, 0.5),
            "p95_ms": pct(lats, 0.95),
            "kf_p50_ms": pct(kf_lats, 0.5),
            "kf_p95_ms": pct(kf_lats, 0.95),
            "psnr_t": ps.get("psnr_timeline_mean"),
            "eff_fps": ps.get("eff_fps"),
            "freeze": ps.get("freeze_fraction"),
        })
    fields = ["profile", "mode", "rep", "n", "p50_ms", "p95_ms", "kf_p50_ms", "kf_p95_ms",
              "psnr_t", "eff_fps", "freeze"]
    out = args.out or os.path.join(args.root, "summary_moq_netem.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(r[k], 3) if isinstance(r.get(k), float) else r.get(k, ""))
                        for k in fields})
    groups = {}
    for r in rows:
        groups.setdefault((r["profile"], r["mode"]), []).append(r)
    print(f"{'profile':7s} {'mode':22s} {'n':>3s} {'p50':>14s} {'p95':>14s} {'psnr_t':>12s}")
    for (profile, mode), rs in sorted(groups.items()):
        def ms(k):
            v = [r[k] for r in rs if isinstance(r.get(k), (int, float))]
            if not v:
                return "na"
            return f"{statistics.mean(v):.1f}±{statistics.stdev(v):.1f}" if len(v) > 1 else f"{v[0]:.1f}"
        print(f"{profile:7s} {mode:22s} {len(rs):3d} {ms('p50_ms'):>14s} {ms('p95_ms'):>14s} {ms('psnr_t'):>12s}")


if __name__ == "__main__":
    main()
