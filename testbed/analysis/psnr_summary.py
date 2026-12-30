#!/usr/bin/env python3
"""Summarize psnr.json files under <root>/<strategy>_<profile>_r<N>/."""
import glob
import json
import os
import re
import statistics
import sys

root = sys.argv[1]
groups = {}
for p in glob.glob(os.path.join(root, "*", "psnr.json")):
    name = os.path.basename(os.path.dirname(p))
    m = re.match(r"(fifo|budget)_(.+)_r(\d+)$", name)
    if not m:
        continue
    strat, prof, rep = m.groups()
    try:
        with open(p) as f:
            d = json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        print(f"skipping {p}: {exc}", file=sys.stderr)
        continue
    groups.setdefault((prof, strat), []).append(d)

order = ["clean", "loss5", "loss10", "loss20", "loss30", "bw2", "bw5"]
print("| profile | strategy | n | n_recv | eff_fps | freeze_frac | PSNR_timeline | SSIM_timeline | PSNR_freeze |")
print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
for (prof, strat), ds in sorted(groups.items(), key=lambda kv: (order.index(kv[0][0]) if kv[0][0] in order else 99, kv[0][1])):
    def mean(k):
        vals = [float(d[k]) for d in ds if d.get(k) is not None]
        return statistics.mean(vals) if vals else float("nan")
    print(f"| {prof} | {strat} | {len(ds)} | {mean('n_recv'):.0f} | {mean('eff_fps'):.2f} | "
          f"{mean('freeze_fraction'):.3f} | {mean('psnr_timeline_mean'):.2f} | "
          f"{mean('ssim_timeline_mean'):.4f} | {mean('psnr_freeze_mean'):.2f} |")

print()
print("== raw ==")
for p in sorted(glob.glob(os.path.join(root, "*", "psnr.json"))):
    print(os.path.basename(os.path.dirname(p)), open(p).read().strip())
