#!/usr/bin/env python3
"""Print psnr_summary_extra.csv-style rows from <root>/<profile>_<mode>_rN/psnr.json.

Runs with an implausibly long decoder timeline (inflated by corrupted streams)
are skipped. Usage: psnr_json_summary.py <root> <tag>
"""
import glob
import json
import os
import re
import statistics
import sys


def mean_sd(vals):
    if not vals:
        return float("nan"), float("nan")
    m = statistics.mean(vals)
    sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
    return m, sd


def main():
    root, tag = sys.argv[1], sys.argv[2]
    groups = {}
    for p in glob.glob(os.path.join(root, "*", "psnr.json")):
        run = os.path.basename(os.path.dirname(p))
        m = re.match(r"([^_]+)_(.+)_r(\d+)$", run)
        if not m:
            continue
        profile, mode, _ = m.groups()
        try:
            d = json.load(open(p))
        except Exception:
            continue
        if d.get("error") or d.get("timeline_len", 0) > 1200:
            continue
        groups.setdefault(profile + "_" + mode, []).append(d)

    print("tag,group,n,eff_fps,eff_fps_sd,freeze,freeze_sd,psnr_t,psnr_t_sd,ssim_t,ssim_t_sd,psnr_freeze")
    for group in sorted(groups):
        ds = groups[group]
        def col(k):
            return [float(d[k]) for d in ds if d.get(k) is not None]
        ef, efs = mean_sd(col("eff_fps"))
        fr, frs = mean_sd(col("freeze_fraction"))
        pt, pts = mean_sd(col("psnr_timeline_mean"))
        st, sts = mean_sd(col("ssim_timeline_mean"))
        pf, _ = mean_sd(col("psnr_freeze_mean"))
        print("{},{},{},{:.2f},{:.2f},{:.4f},{:.4f},{:.2f},{:.2f},{:.4f},{:.4f},{:.2f}".format(
            tag, group, len(ds), ef, efs, fr, frs, pt, pts, st, sts, pf))


if __name__ == "__main__":
    main()
