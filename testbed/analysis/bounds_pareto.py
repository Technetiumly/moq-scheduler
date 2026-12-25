#!/usr/bin/env python3
"""Queue-bound and Pareto-frontier analysis for the MoQ scheduling experiments.

Outputs:
  - queue_bounds.csv : per-TTL queued-bytes / queued-object bounds and GOP prefix budgets
  - pareto_frontier.csv : 3-objective (p50, p95, PSNR_t) non-dominated points on the
    adaptive-budget matrix (abudget_final_640_n20)
"""
import csv
import os
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")

T_GOP_S = 1.0
MARGIN = 0.9


def mean_frame_bytes():
    total_b = total_o = 0
    path = os.path.join(RES, "summary_abudget_final_640_n20.csv")
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["profile"] != "loss10" or r["mode"] != "fifo":
                continue
            try:
                total_b += float(r["bytes"])
                total_o += float(r["objects"])
            except (TypeError, ValueError):
                pass
    return total_b / total_o if total_o else 9500.0


def write_queue_bounds():
    frame_b = mean_frame_bytes()
    rows = []
    for rate_mbps in (0.5, 1, 2, 4):
        for ttl_ms in (500, 1000, 2000, 5000):
            queued_bytes = rate_mbps * 1e6 * ttl_ms / 1000.0 / 8.0
            queued_objs = queued_bytes / frame_b
            prefix_budget = MARGIN * rate_mbps * 1e6 * T_GOP_S / 8.0
            rows.append({
                "rate_mbps": rate_mbps,
                "ttl_ms": ttl_ms,
                "max_queued_bytes": int(round(queued_bytes)),
                "max_queued_objects": round(queued_objs, 1),
                "queue_delay_bound_ms": ttl_ms,
                "gop_prefix_budget_bytes": int(round(prefix_budget)),
                "gop_prefix_budget_frames": round(prefix_budget / frame_b, 1),
            })
    with open(os.path.join(RES, "queue_bounds.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("mean frame bytes = %.0f" % frame_b)


def write_pareto():
    tag = "abudget_final_640_n20"
    lat = {}
    path = os.path.join(RES, "summary_%s.csv" % tag)
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if not r.get("objects") or r["objects"] == "" or int(float(r["objects"])) <= 0:
                continue
            key = (r["profile"], r["mode"])
            rec = lat.setdefault(key, {"p50": [], "p95": []})
            try:
                rec["p50"].append(float(r["p50_ms"]))
                rec["p95"].append(float(r["p95_ms"]))
            except (TypeError, ValueError):
                pass
    psnr = {}
    path = os.path.join(RES, "psnr_summary_extra.csv")
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["tag"] != tag:
                continue
            try:
                psnr[r["group"]] = float(r["psnr_t"])
            except (TypeError, ValueError):
                pass
    out = []
    for profile in ("loss10", "loss20", "bw1"):
        points = []
        for (prof, mode), rec in lat.items():
            if prof != profile or not rec["p50"]:
                continue
            pt = psnr.get(profile + "_" + mode)
            if pt is None:
                continue
            points.append({
                "tag": tag, "profile": profile, "mode": mode,
                "p50_ms": statistics.mean(rec["p50"]),
                "p95_ms": statistics.mean(rec["p95"]),
                "psnr_t": pt,
            })
        for p in points:
            dominated = False
            for q in points:
                if q is p:
                    continue
                if (q["p50_ms"] <= p["p50_ms"] and q["p95_ms"] <= p["p95_ms"] and
                        q["psnr_t"] >= p["psnr_t"] and
                        (q["p50_ms"] < p["p50_ms"] or q["p95_ms"] < p["p95_ms"] or
                         q["psnr_t"] > p["psnr_t"])):
                    dominated = True
                    break
            p["on_frontier"] = 0 if dominated else 1
            p["p50_ms"] = round(p["p50_ms"], 2)
            p["p95_ms"] = round(p["p95_ms"], 2)
            p["psnr_t"] = round(p["psnr_t"], 2)
            out.append(p)
    out.sort(key=lambda x: (x["profile"], -x["on_frontier"], x["p50_ms"]))
    with open(os.path.join(RES, "pareto_frontier.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["tag", "profile", "mode", "p50_ms", "p95_ms",
                                          "psnr_t", "on_frontier"])
        w.writeheader()
        w.writerows(out)
    print("pareto points = %d" % len(out))


if __name__ == "__main__":
    write_queue_bounds()
    write_pareto()
