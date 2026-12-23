#!/usr/bin/env python3
"""Aggregate summary.csv from pilot/run_matrix: mean, standard deviation, 95% CI.

Usage:
    python3 analysis/aggregate.py data/pilot/summary.csv
"""
import csv
import math
import os
import statistics
import sys

# Two-sided 95% critical values for the small-sample t distribution
T95 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571,
       7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262}

ORDER = ["clean", "loss5", "loss10", "loss20", "loss30", "bw2", "bw5"]


def describe(vals):
    n = len(vals)
    if n == 0:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    mean = statistics.mean(vals)
    sd = statistics.stdev(vals) if n > 1 else 0.0
    t = T95.get(n, 1.96)
    ci = t * sd / math.sqrt(n) if n > 1 else 0.0
    return mean, sd, ci, min(vals), max(vals)


def main(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise SystemExit(f"empty: {path}")

    groups = {}
    for r in rows:
        groups.setdefault(r["profile"], []).append(r)

    agg = []
    for profile, rs in groups.items():
        delivery = [float(r["delivery_pct"]) for r in rs]
        frames = [float(r["frames"]) for r in rs]
        nbytes = [float(r["bytes"]) for r in rs]
        m, sd, ci, lo, hi = describe(delivery)
        agg.append({
            "profile": profile,
            "n": len(delivery),
            "delivery_mean": m,
            "delivery_sd": sd,
            "delivery_ci95": ci,
            "delivery_min": lo,
            "delivery_max": hi,
            "frames_mean": statistics.mean(frames),
            "bytes_mean": statistics.mean(nbytes),
        })

    agg.sort(key=lambda a: ORDER.index(a["profile"]) if a["profile"] in ORDER else 99)

    out = os.path.join(os.path.dirname(path), "aggregate.csv")
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(agg[0].keys()))
        writer.writeheader()
        writer.writerows(agg)

    print("| profile | n | delivery % (mean ± 95%CI) | min | max | frames mean | bytes mean |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for a in agg:
        print(
            f"| {a['profile']} | {a['n']} | "
            f"{a['delivery_mean']:.1f} ± {a['delivery_ci95']:.1f} | "
            f"{a['delivery_min']:.1f} | {a['delivery_max']:.1f} | "
            f"{a['frames_mean']:.0f} | {a['bytes_mean']:.0f} |"
        )
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/pilot/summary.csv")
