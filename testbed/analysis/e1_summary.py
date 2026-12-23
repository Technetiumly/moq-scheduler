#!/usr/bin/env python3
"""Summarize E1 summary.csv: profile x strategy means."""
import csv
import statistics
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "/root/moq-testbed/data/e1/summary.csv"
rows = list(csv.DictReader(open(path)))
groups = {}
for r in rows:
    groups.setdefault((r["profile"], r["strategy"]), []).append(r)

order = ["clean", "loss5", "loss10", "loss20", "loss30", "bw2", "bw5"]
print("| profile | strategy | n | recv_frames | recv_keyframes | first_frame_ms | fwd_frames | drops |")
print("| --- | --- | --- | --- | --- | --- | --- | --- |")
for (prof, strat), rs in sorted(groups.items(), key=lambda kv: (order.index(kv[0][0]) if kv[0][0] in order else 99, kv[0][1])):
    def mean(key):
        vals = [float(r[key]) for r in rs if r.get(key) not in ("", None)]
        return statistics.mean(vals) if vals else float("nan")
    print(f"| {prof} | {strat} | {len(rs)} | {mean('recv_frames'):.1f} | {mean('recv_keyframes'):.1f} | "
          f"{mean('first_frame_ms'):.0f} | {mean('fwd_frames'):.1f} | {mean('drops'):.1f} |")

print()
print("== raw ==")
for r in rows:
    print(r)
