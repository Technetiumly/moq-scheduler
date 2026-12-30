#!/usr/bin/env python3
"""Summarize adaptive GOP-prefix decisions from <root>/<profile>_<mode>_rN/prefix.csv."""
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
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    tag = sys.argv[2] if len(sys.argv) > 2 else ""
    csv_out = os.environ.get("PREFIX_CSV") == "1"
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
        rows = [r for r in rows if r.get("prefix") not in (None, "")]
        if not rows:
            continue
        groups.setdefault((profile, mode), []).append(rows)

    if csv_out:
        print("tag,profile,mode,runs,groups,prefix_mean,prefix_p10,prefix_p90,"
              "truncated_frac,prefix0_frac,rate_mbps,budget_kb")
    else:
        print("| profile | mode | runs | groups | prefix mean | prefix p10 | prefix p90 | "
              "truncated | prefix=0 | rate Mbps | budget KB |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for (profile, mode), runs in sorted(groups.items()):
        rows = [r for run in runs for r in run]
        prefix = [int(r["prefix"]) for r in rows if int(r["prefix"]) >= 0]
        gopf = [int(r["gop_frames"]) for r in rows]
        rate = [float(r["rate_mbps"]) for r in rows]
        budget = [float(r["budget_bytes"]) for r in rows]
        trunc = sum(1 for r in rows if int(r["prefix"]) < int(r["gop_frames"]) - 1)
        zero = sum(1 for r in rows if int(r["prefix"]) == 0)
        vals = (statistics.mean(prefix) if prefix else float("nan"),
                pct(prefix, 0.1), pct(prefix, 0.9), trunc / len(rows),
                zero / len(rows), statistics.mean(rate), statistics.mean(budget) / 1024.0)
        if csv_out:
            print("{},{},{},{},{},{:.2f},{:g},{:g},{:.4f},{:.4f},{:.2f},{:.1f}".format(
                tag, profile, mode, len(runs), len(rows), *vals))
        else:
            print("| {} | {} | {} | {} | {:.2f} | {} | {} | {:.1%} | {:.1%} | {:.2f} | {:.1f} |".format(
                profile, mode, len(runs), len(rows), *vals))


if __name__ == "__main__":
    main()
