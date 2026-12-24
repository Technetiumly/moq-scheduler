#!/usr/bin/env python3
"""Run freeze-aware PSNR/SSIM for each <mode>_r<N>/recv.h264 under a directory."""
import glob
import json
import os
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

base = sys.argv[1] if len(sys.argv) > 1 else "/root/kf-test/compare_loss10"
script = os.environ.get("PSNR_ALIGN_SCRIPT", "/mnt/d/USB_Disk/MoQ/testbed/analysis/psnr_align.py")
jobs = max(1, int(os.environ.get("PSNR_JOBS", "1")))


def process(d):
    name = os.path.basename(d)
    recv = os.path.join(d, "recv.h264")
    if not os.path.exists(recv) or os.path.getsize(recv) == 0:
        return name, "EMPTY", None
    out = os.path.join(d, "psnr.json")
    if os.path.exists(out):
        os.remove(out)
    r = subprocess.run(["python3", script, "--recv", recv, "--out", out],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return name, "FAIL " + r.stderr.strip()[-200:], None
    try:
        obj = json.load(open(out))
    except Exception as e:
        return name, "BAD JSON " + str(e), None
    if obj.get("error"):
        return name, "FAIL " + str(obj["error"]), None
    return name, "OK", obj


dirs = sorted(glob.glob(os.path.join(base, "*_r*")))
results = []
if jobs > 1:
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        for res in ex.map(process, dirs):
            results.append(res)
else:
    for d in dirs:
        results.append(process(d))

groups = {}
for name, status, obj in results:
    if status != "OK":
        print(name, status)
        continue
    print(name, obj)
    mode = name.split("_r")[0]
    groups.setdefault(mode, []).append(obj)

print("\n== summary ==")
for mode, ds in groups.items():
    def mean(k):
        v = [float(x[k]) for x in ds if x.get(k) is not None]
        return statistics.mean(v) if v else float("nan")
    print(f"{mode}: n={len(ds)} n_recv={mean('n_recv'):.0f} eff_fps={mean('eff_fps'):.2f} "
          f"freeze={mean('freeze_fraction'):.3f} psnr_t={mean('psnr_timeline_mean'):.2f} "
          f"ssim_t={mean('ssim_timeline_mean'):.4f} psnr_freeze={mean('psnr_freeze_mean'):.2f}")
