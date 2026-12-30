#!/usr/bin/env python3
"""Per-GOP adaptive prefix statistics across repetitions for figure plotting.

Usage:
  prefix_gop_summary.py <root> <tag> > prefix_by_gop.csv
Reads <root>/<profile>_<mode>_rN/prefix.csv written by kf_publisher --prefix-trace.
"""
import csv
import glob
import os
import re
import statistics
import sys


def pct(vals, q):
    if not vals:
        return float("nan")
    s = sorted(vals)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def main():
    root = sys.argv[1]
    tag = sys.argv[2] if len(sys.argv) > 2 else ""
    groups = {}
    for p in glob.glob(os.path.join(root, "*", "prefix.csv")):
        run = os.path.basename(os.path.dirname(p))
        m = re.match(r"([^_]+)_(.+)_r(\d+)$", run)
        if not m:
            continue
        profile, mode, _ = m.groups()
        try:
            with open(p, newline="") as f:
                rows = list(csv.DictReader(f))
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            print(f"skipping {p}: {exc}", file=sys.stderr)
            continue
        for r in rows:
            if r.get("prefix") in (None, ""):
                continue
            gop = int(r["group_id"])
            groups.setdefault((profile, mode, gop), []).append(r)

    print("tag,profile,mode,gop,prefix_mean,prefix_p10,prefix_p90,"
          "rate_mean,max_gop_frames,runs")
    for (profile, mode, gop) in sorted(groups):
        rs = groups[(profile, mode, gop)]
        prefix = [int(r["prefix"]) for r in rs]
        rate = [float(r["rate_mbps"]) for r in rs]
        gopf = [int(r["gop_frames"]) for r in rs]
        print("{},{},{},{},{:.2f},{:g},{:g},{:.2f},{},{}".format(
            tag, profile, mode, gop,
            statistics.mean(prefix), pct(prefix, 0.1), pct(prefix, 0.9),
            statistics.mean(rate), max(gopf), len(rs)))


if __name__ == "__main__":
    main()
