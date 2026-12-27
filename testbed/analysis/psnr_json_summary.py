#!/usr/bin/env python3
"""Print psnr_summary_extra.csv-style rows from <root>/<profile>_<mode>_rN/psnr.json.

Runs with an implausibly long decoder timeline (inflated by corrupted streams) or a
recorded JSON error are skipped from the aggregate; every skipped run is reported on
stderr and can be written to a CSV with --excluded-out for auditability.

Usage: psnr_json_summary.py <root> <tag> [--excluded-out excluded.csv]
"""
import argparse
import csv
import glob
import json
import os
import re
import statistics
import sys

EXCLUDED_FIELDS = ["run", "profile", "mode", "rep", "reason", "timeline_len"]


def mean_sd(vals):
    if not vals:
        return float("nan"), float("nan")
    m = statistics.mean(vals)
    sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
    return m, sd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("tag")
    ap.add_argument("--excluded-out", default="",
                    help="optional path to write skipped runs (run,profile,mode,rep,reason,timeline_len)")
    args = ap.parse_args()

    groups = {}
    excluded = []
    for p in sorted(glob.glob(os.path.join(args.root, "*", "psnr.json"))):
        run = os.path.basename(os.path.dirname(p))
        m = re.match(r"([^_]+)_(.+)_r(\d+)$", run)
        if not m:
            continue
        profile, mode, rep = m.groups()
        try:
            d = json.load(open(p))
        except Exception as e:
            excluded.append({"run": run, "profile": profile, "mode": mode, "rep": rep,
                             "reason": "parse_error: {}".format(e), "timeline_len": ""})
            continue
        if d.get("error"):
            excluded.append({"run": run, "profile": profile, "mode": mode, "rep": rep,
                             "reason": "error: {}".format(d.get("error")),
                             "timeline_len": d.get("timeline_len", "")})
            continue
        timeline_len = d.get("timeline_len", 0)
        if timeline_len > 1200:
            excluded.append({"run": run, "profile": profile, "mode": mode, "rep": rep,
                             "reason": "timeline_too_long", "timeline_len": timeline_len})
            continue
        groups.setdefault(profile + "_" + mode, []).append(d)

    if excluded:
        print("skipped {} run(s) from PSNR aggregate (see --excluded-out for details)"
              .format(len(excluded)), file=sys.stderr)
        for row in excluded:
            print("  {run} ({profile}/{mode}/r{rep}): {reason} timeline_len={timeline_len}"
                  .format(**row), file=sys.stderr)
    if args.excluded_out:
        with open(args.excluded_out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=EXCLUDED_FIELDS)
            w.writeheader()
            w.writerows(excluded)
        print("wrote {} excluded run(s) to {}".format(len(excluded), args.excluded_out),
              file=sys.stderr)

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
            args.tag, group, len(ds), ef, efs, fr, frs, pt, pts, st, sts, pf))


if __name__ == "__main__":
    main()
