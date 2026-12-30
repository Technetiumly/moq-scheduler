#!/usr/bin/env python3
"""Generate paper figures from testbed/results summary CSVs and latency samples.

Usage:
  python3 make_figures.py --latency-dir <dir with final_n20/*_r*/objects.csv>
Outputs PDF (+PNG preview) to paper/figures/.
"""
import argparse
import csv
import glob
import os
import statistics as st
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RESULTS = os.path.join(REPO, "testbed", "results")
FIGDIR = os.path.join(REPO, "paper", "figures")

COL_FIFO = "#7f7f7f"
COL_KF = "#d62728"
COL_BLUE = "#1f77b4"
COL_ORANGE = "#ff7f0e"

plt.rcParams.update({
    "font.size": 9,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 150,
})


def load_csv(name):
    with open(os.path.join(RESULTS, name), newline="") as f:
        return list(csv.DictReader(f))


def save(fig, name):
    os.makedirs(FIGDIR, exist_ok=True)
    for ext in ("pdf", "png", "svg"):
        fig.savefig(os.path.join(FIGDIR, f"{name}.{ext}"), bbox_inches="tight")
    plt.close(fig)
    print("saved", name)


def mean_col(rows, key):
    v = [float(r[key]) for r in rows if r.get(key) not in ("", "None", None)]
    return st.mean(v) if v else float("nan")


def fig_latency_cdf(lat_dir):
    profiles = ["loss10", "loss20", "bw1"]
    titles = {"loss10": "loss10 (10% loss)", "loss20": "loss20 (20% loss)",
              "bw1": "bw1 (1 Mbps)"}
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.2), sharey=True)
    for ax, prof in zip(axes, profiles):
        for mode, col, lab in [("fifo", COL_FIFO, "fifo"), ("keyframe", COL_KF, "keyframe (pb-ttl=2000)")]:
            lats = []
            for d in sorted(glob.glob(os.path.join(lat_dir, f"{prof}_{mode}_r*"))):
                p = os.path.join(d, "objects.csv")
                if not os.path.exists(p):
                    continue
                with open(p) as f:
                    for r in csv.DictReader(f):
                        try:
                            v = float(r["latency_ms"])
                        except (ValueError, KeyError) as exc:
                            print(f"skipping row in {p}: {exc}", file=sys.stderr)
                            continue
                        if v >= 0:
                            lats.append(v)
            if not lats:
                continue
            x = np.sort(np.array(lats))
            y = np.arange(1, len(x) + 1) / len(x)
            ax.plot(x, y, color=col, lw=1.6, label=lab)
        ax.set_xscale("log")
        ax.set_xlim(20, 20000)
        ax.set_ylim(0, 1.02)
        ax.set_title(titles[prof])
        ax.set_xlabel("object latency (ms)")
        ax.axhline(0.95, color="k", ls=":", lw=0.8, alpha=0.6)
    axes[0].set_ylabel("CDF")
    axes[0].legend(loc="lower right", fontsize=8, frameon=False)
    fig.tight_layout()
    save(fig, "fig_latency_cdf")


def fig_ttl_pareto():
    rows = load_csv("summary_sweep_ttl_loss10.csv")
    psnr = load_csv("psnr_summary.csv")
    groups = ["loss10_fifo", "loss10_keyframe_ttl1000", "loss10_keyframe_ttl1500",
              "loss10_keyframe_ttl2000", "loss10_keyframe_ttl2500",
              "loss10_keyframe_ttl3000", "loss10_keyframe_ttl5000"]
    ps = {r["group"]: r for r in psnr if r["tag"] == "sweep_ttl_loss10"}
    pts = []
    for g in groups:
        mode = g.split("loss10_")[1]
        rr = [r for r in rows if r["mode"] == mode and int(r["objects"]) > 0]
        p95 = mean_col(rr, "p95_ms")
        p50 = mean_col(rr, "p50_ms")
        pts.append((g, p50, p95, float(ps[g]["psnr_t"]), float(ps[g]["psnr_t_sd"])))
    fig, ax = plt.subplots(figsize=(6.2, 4.0))
    fifo_psnr = pts[0][3]
    ax.axhline(fifo_psnr - 2.0, color="k", ls="--", lw=0.9, alpha=0.7)
    ax.text(0.99, fifo_psnr - 2.0 + 0.08, "2 dB budget vs fifo", ha="right",
            va="bottom", fontsize=8, transform=ax.get_yaxis_transform())
    for g, p50, p95, psnr_t, sd in pts:
        is_fifo = g.endswith("fifo")
        ttl = None if is_fifo else g.split("ttl")[1]
        color = COL_FIFO if is_fifo else COL_KF
        marker = "s" if is_fifo else "o"
        ax.errorbar(p95, psnr_t, yerr=sd, fmt=marker, color=color, capsize=2,
                    markersize=5, elinewidth=0.8)
        label = "fifo" if is_fifo else f"ttl={ttl}"
        ax.annotate(label, (p95, psnr_t), textcoords="offset points",
                    xytext=(4, 4), fontsize=8)
    ax.set_xlabel("p95 latency (ms)")
    ax.set_ylabel("timeline PSNR (dB)")
    ax.set_title("TTL sweep on loss10: latency-quality Pareto (n=20)")
    ax.set_xlim(800, 4600)
    fig.tight_layout()
    save(fig, "fig_ttl_pareto")


def fig_ablation():
    rows = load_csv("summary_ablation_loss10.csv")
    psnr = load_csv("psnr_summary.csv")
    ps = {r["group"]: r for r in psnr if r["tag"] == "ablation_loss10"}
    order = ["fifo", "prio", "ttl", "keyframe500", "keyframe2000"]
    labels = ["fifo", "prio\n(prio+sub)", "ttl\n(500ms)", "keyframe\n(500ms)", "keyframe\n(2000ms)"]
    groups = [f"loss10_{m}" for m in order]
    p95, p50, psnr_t = [], [], []
    for m, g in zip(order, groups):
        rr = [r for r in rows if r["mode"] == m and int(r["objects"]) > 0]
        p50.append(mean_col(rr, "p50_ms"))
        p95.append(mean_col(rr, "p95_ms"))
        psnr_t.append(float(ps[g]["psnr_t"]))
    x = np.arange(len(order))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.2, 3.4))
    w = 0.36
    a1.bar(x - w / 2, p50, w, color="#bdbdbd", label="p50")
    a1.bar(x + w / 2, p95, w, color=COL_KF, label="p95")
    a1.set_xticks(x, labels, fontsize=8)
    a1.set_ylabel("latency (ms)")
    a1.set_title("(a) latency, loss10 (n=20)")
    a1.legend(frameon=False, fontsize=8)
    a2.bar(x, psnr_t, 0.55, color=COL_BLUE)
    a2.axhline(psnr_t[0] - 2.0, color="k", ls="--", lw=0.9, alpha=0.7)
    a2.set_xticks(x, labels, fontsize=8)
    a2.set_ylabel("timeline PSNR (dB)")
    a2.set_title("(b) quality, loss10 (n=20)")
    a2.set_ylim(65, 87)
    fig.tight_layout()
    save(fig, "fig_ablation")


def fig_relay():
    rows = load_csv("compare_final_stock_n20.csv")
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.3))
    for ax, prof in zip(axes, ["loss10", "loss20"]):
        p50, p95 = [], []
        for mode in ("fifo", "keyframe"):
            rr = [r for r in rows if r["profile"] == prof and r["mode"] == mode
                  and int(r["objects"]) > 0]
            p50.append(mean_col(rr, "p50_ms"))
            p95.append(mean_col(rr, "p95_ms"))
        x = np.arange(2)
        w = 0.36
        ax.bar(x - w / 2, p50, w, color="#bdbdbd", label="p50")
        ax.bar(x + w / 2, p95, w, color=COL_KF, label="p95")
        ax.set_xticks(x, ["fifo", "keyframe\n(ttl2000)"], fontsize=8)
        ax.set_title(f"stock LAPS relay, {prof} (n=20)")
        ax.set_ylabel("latency (ms)")
    axes[0].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    save(fig, "fig_relay")


def fig_quality():
    psnr = load_csv("psnr_summary.csv")
    groups = [("loss10", "final_n20"), ("loss20", "final_n20"), ("bw1", "final_n20")]
    labels, ef_f, ef_k, pt_f, pt_k = [], [], [], [], []
    for prof, tag in groups:
        f = next(r for r in psnr if r["tag"] == tag and r["group"] == f"{prof}_fifo")
        k = next(r for r in psnr if r["tag"] == tag and r["group"] == f"{prof}_keyframe")
        labels.append(prof)
        ef_f.append(float(f["eff_fps"])); ef_k.append(float(k["eff_fps"]))
        pt_f.append(float(f["psnr_t"])); pt_k.append(float(k["psnr_t"]))
    x = np.arange(len(labels))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(8.4, 3.3))
    w = 0.36
    a1.bar(x - w / 2, ef_f, w, color=COL_FIFO, label="fifo")
    a1.bar(x + w / 2, ef_k, w, color=COL_KF, label="keyframe(ttl2000)")
    a1.set_xticks(x, labels)
    a1.set_ylabel("effective fps")
    a1.set_title("(a) effective fps")
    a1.legend(frameon=False, fontsize=8)
    a2.bar(x - w / 2, pt_f, w, color=COL_FIFO, label="fifo")
    a2.bar(x + w / 2, pt_k, w, color=COL_KF, label="keyframe(ttl2000)")
    a2.set_xticks(x, labels)
    a2.set_ylabel("timeline PSNR (dB)")
    a2.set_title("(b) freeze-aware PSNR")
    fig.tight_layout()
    save(fig, "fig_quality")


def fig_prefix_gop():
    rows = load_csv("prefix_by_gop.csv")
    tag = "aquant90_640_n20"
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.2, 3.4), sharey=True)
    styles = {"loss10": (COL_BLUE, "o", "loss10"), "loss20": (COL_ORANGE, "^", "loss20"),
              "bw1": (COL_KF, "s", "bw1")}
    for prof, (col, marker, label) in styles.items():
        rr = sorted(
            (r for r in rows if r["tag"] == tag and r["profile"] == prof
             and r["mode"] == "aq90_09_c4_2k"),
            key=lambda r: int(r["gop"]),
        )
        x = [int(r["gop"]) for r in rr]
        y = [float(r["prefix_mean"]) for r in rr]
        lo = [float(r["prefix_p10"]) for r in rr]
        hi = [float(r["prefix_p90"]) for r in rr]
        a1.plot(x, y, color=col, marker=marker, markersize=3.5, lw=1.4, label=label)
        a1.fill_between(x, lo, hi, color=col, alpha=0.13, lw=0)
    a1.axhline(29, color="k", ls=":", lw=0.9, alpha=0.7)
    a1.text(1.2, 30.0, "full GOP (29 P/B)", ha="left", va="bottom", fontsize=7.5)
    a1.set_xlabel("GOP index")
    a1.set_ylabel("published P/B prefix (of 29)")
    a1.set_title("(a) q=0.9 C4+TTL2k, mean (p10-p90 band)")
    a1.set_xlim(1, 15.3)
    a1.set_ylim(0, 31.5)
    a1.legend(frameon=False, fontsize=8, loc="lower right")

    for mode, col, ls, label in [
        ("aq90_09_c4_2k", COL_BLUE, "-", "q=0.9"),
        ("ad100_c4_2k", COL_FIFO, "--", "EWMA (margin=1.0)"),
    ]:
        rr = sorted(
            (r for r in rows if r["tag"] == tag and r["profile"] == "loss10"
             and r["mode"] == mode),
            key=lambda r: int(r["gop"]),
        )
        x = [int(r["gop"]) for r in rr]
        y = [float(r["prefix_mean"]) for r in rr]
        lo = [float(r["prefix_p10"]) for r in rr]
        hi = [float(r["prefix_p90"]) for r in rr]
        a2.plot(x, y, color=col, ls=ls, marker="o", markersize=3.2, lw=1.4, label=label)
        a2.fill_between(x, lo, hi, color=col, alpha=0.13, lw=0)
    a2.axhline(29, color="k", ls=":", lw=0.9, alpha=0.7)
    a2.set_xlabel("GOP index")
    a2.set_title("(b) loss10: quantile vs EWMA rate estimate")
    a2.set_xlim(1, 15.3)
    a2.legend(frameon=False, fontsize=8, loc="lower right")
    fig.tight_layout()
    save(fig, "fig_prefix_gop")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--latency-dir", default="D:/tmp/final_n20_objects")
    args = ap.parse_args()
    fig_latency_cdf(args.latency_dir)
    fig_ttl_pareto()
    fig_ablation()
    fig_relay()
    fig_quality()
    fig_prefix_gop()


if __name__ == "__main__":
    main()
