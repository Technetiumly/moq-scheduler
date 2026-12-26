#!/usr/bin/env python3
"""Summary statistics and significance tests for the new experiment matrices.

Reads the per-run summary CSVs produced by server_matrix.py / server_relay_matrix.py
plus PSNR aggregates in psnr_summary_extra.csv, and writes:
  - stats_groups.csv : mean, std, 95% CI per (tag, profile, mode)
  - stats_tests.csv  : pairwise Welch t and Mann-Whitney U tests

Only the Python standard library is used so the script also runs on the local host.
"""
import csv
import math
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")

TAGS = [
    "dgram_n20",
    "objprio_n10",
    "relay_wirettl_n20",
    "relay_legacy_n20",
    "scenario_n20",
    "scenario_n30",
    "scenario_1080p_n20",
    "newbase_n20",
    "multiflow_n10",
    "multiflow_n20",
    "correl_n20",
]

CROSS_PAIRS = {
    "correl_n20": [
        ("ge4", "keyframe2k", "loss10", "keyframe2k"),
        ("ge8", "keyframe2k", "loss10", "keyframe2k"),
        ("ge4", "fifo", "loss10", "fifo"),
        ("ge8", "fifo", "loss10", "fifo"),
    ],
}

PAIRS = {
    "scenario_n20": [("keyframe2k", "fifo")],
    "scenario_n30": [("keyframe2k", "fifo")],
    "scenario_1080p_n20": [("keyframe1k", "fifo")],
    "relay_wirettl_n20": [("keyframe", "fifo")],
    "dgram_n20": [("stream_kf", "stream_fifo"), ("hybrid_kf", "stream_fifo"), ("dgram", "stream_kf")],
    "objprio_n10": [("prio", "fifo"), ("ttl2k", "fifo"), ("keyframe2k", "fifo"), ("keyframe2k", "prio")],
    "newbase_n20": [("kf_cubic", "kf_bbr"), ("kf_newreno", "kf_bbr")],
    "multiflow_n10": [("keyframe", "fifo")],
    "multiflow_n20": [("keyframe", "fifo")],
    "correl_n20": [("keyframe2k", "fifo")],
}


def t_crit_95(df):
    # Two-sided 95% Student-t critical values.
    table = {
        1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
        8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160,
        14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093,
        20: 2.086, 21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060,
        26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042,
    }
    if df in table:
        return table[df]
    if df > 30:
        return 1.96 + 2.4 / df
    return 1.96


def mean_sd_ci(vals):
    vals = [float(v) for v in vals if v is not None and not math.isnan(float(v))]
    n = len(vals)
    if n == 0:
        return 0, float("nan"), float("nan"), float("nan"), float("nan")
    m = statistics.mean(vals)
    sd = statistics.stdev(vals) if n > 1 else 0.0
    half = t_crit_95(n - 1) * sd / math.sqrt(n) if n > 1 else 0.0
    return n, m, sd, half, m - half


def _betacf(a, b, x):
    MAXIT = 200
    EPS = 3e-12
    FPMIN = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < EPS:
            break
    return h


def _betai(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) +
                  a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def welch_p(a, b):
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return float("nan")
    m1, m2 = statistics.mean(a), statistics.mean(b)
    v1, v2 = statistics.variance(a), statistics.variance(b)
    se2 = v1 / n1 + v2 / n2
    if se2 <= 0:
        return float("nan")
    t = abs(m1 - m2) / math.sqrt(se2)
    df = se2 ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    x = df / (df + t * t)
    return _betai(df / 2.0, 0.5, x)


def rankdata(vals):
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def mwu_p(a, b):
    """Two-sided Mann-Whitney U p value, normal approximation with tie correction."""
    n1, n2 = len(a), len(b)
    if n1 == 0 or n2 == 0:
        return float("nan"), float("nan")
    combined = list(a) + list(b)
    ranks = rankdata(combined)
    r1 = sum(ranks[:n1])
    u1 = r1 - n1 * (n1 + 1) / 2.0
    u2 = n1 * n2 - u1
    u = min(u1, u2)
    # tie correction
    counts = {}
    for v in combined:
        counts[v] = counts.get(v, 0) + 1
    tie_term = sum(c ** 3 - c for c in counts.values() if c > 1)
    N = n1 + n2
    var = n1 * n2 / 12.0 * ((N + 1) - (tie_term / (N * (N - 1)) if N > 1 else 0))
    if var <= 0:
        return u, 1.0
    z = (abs(u1 - n1 * n2 / 2.0) - 0.5) / math.sqrt(var)
    if z < 0:
        z = 0.0
    p = math.erfc(z / math.sqrt(2.0))
    return u, p


def load_results():
    lat = {}
    for tag in TAGS:
        path = os.path.join(RES, "summary_%s.csv" % tag)
        if not os.path.exists(path):
            continue
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                key = (tag, r["profile"], r["mode"])
                rec = lat.setdefault(key, {"p50": [], "p95": [], "objects": []})
                if r.get("objects") in (None, ""):
                    continue
                if int(float(r["objects"])) <= 0:
                    continue
                for src, dst in (("p50_ms", "p50"), ("p95_ms", "p95"), ("objects", "objects")):
                    try:
                        v = float(r[src])
                    except (TypeError, ValueError):
                        continue
                    if not math.isnan(v):
                        rec[dst].append(v)
    psnr = {}
    path = os.path.join(RES, "psnr_summary_extra.csv")
    if os.path.exists(path):
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                key = (r["tag"], r["group"])
                rec = psnr.setdefault(key, {})
                for k in ("eff_fps", "freeze", "psnr_t", "ssim_t", "psnr_freeze"):
                    try:
                        rec[k] = float(r[k])
                    except (KeyError, TypeError, ValueError):
                        rec[k] = float("nan")
    mp = os.path.join(RES, "psnr_summary_multiflow_n10.csv")
    if os.path.exists(mp):
        with open(mp, newline="") as f:
            for r in csv.DictReader(f):
                rec = {"eff_fps": float(r["eff_fps"]), "freeze": float(r["freeze"]),
                       "psnr_t": float(r["psnr_t"]), "ssim_t": float(r["ssim_t"])}
                psnr[(r["tag"], r["group"])] = rec
    return lat, psnr


def split_psnr_key(tag, group):
    # group is <profile>_<mode>; profile names contain no underscore.
    parts = group.split("_", 1)
    if len(parts) != 2:
        return None
    return (tag, parts[0], parts[1])


def main():
    lat, psnr = load_results()
    out_groups = []
    for key in sorted(lat):
        tag, profile, mode = key
        rec = lat[key]
        n50, m50, s50, ci50, _ = mean_sd_ci(rec["p50"])
        n95, m95, s95, ci95, _ = mean_sd_ci(rec["p95"])
        no, mo, so, cio, _ = mean_sd_ci(rec["objects"])
        p = psnr.get((tag, profile + "_" + mode), {})
        out_groups.append({
            "tag": tag, "profile": profile, "mode": mode,
            "n_lat": n50,
            "p50_mean": round(m50, 2) if n50 else "", "p50_sd": round(s50, 2) if n50 else "",
            "p50_ci95": round(ci50, 2) if n50 else "",
            "p95_mean": round(m95, 2) if n95 else "", "p95_sd": round(s95, 2) if n95 else "",
            "p95_ci95": round(ci95, 2) if n95 else "",
            "objects_mean": round(mo, 2) if no else "", "objects_sd": round(so, 2) if no else "",
            "objects_ci95": round(cio, 2) if no else "",
            "psnr_t": round(p.get("psnr_t", float("nan")), 2) if p else "",
            "ssim_t": round(p.get("ssim_t", float("nan")), 4) if p else "",
            "freeze": round(p.get("freeze", float("nan")), 4) if p else "",
            "eff_fps": round(p.get("eff_fps", float("nan")), 2) if p else "",
        })
    with open(os.path.join(RES, "stats_groups.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_groups[0].keys()))
        w.writeheader()
        w.writerows(out_groups)

    tests = []
    for tag, pairs in PAIRS.items():
        profiles = sorted({k[1] for k in lat if k[0] == tag})
        modes = sorted({k[2] for k in lat if k[0] == tag})
        for profile in profiles:
            for a, b in pairs:
                if a not in modes or b not in modes:
                    continue
                for metric in ("p50", "p95", "objects"):
                    va = lat.get((tag, profile, a), {}).get(metric, [])
                    vb = lat.get((tag, profile, b), {}).get(metric, [])
                    if len(va) < 2 or len(vb) < 2:
                        continue
                    u, pm = mwu_p(va, vb)
                    pw = welch_p(va, vb)
                    tests.append({
                        "tag": tag, "profile": profile, "metric": metric,
                        "mode_a": a, "mode_b": b, "n_a": len(va), "n_b": len(vb),
                        "mean_a": round(statistics.mean(va), 2),
                        "mean_b": round(statistics.mean(vb), 2),
                        "diff": round(statistics.mean(va) - statistics.mean(vb), 2),
                        "mwu_u": round(u, 1), "p_mwu": "%.3g" % pm,
                        "p_welch": "%.3g" % pw,
                    })
                # PSNR comparison uses the aggregate; report mean difference and the
                # per-run latency sample sizes are not available, so only flag direction.
                pa = psnr.get((tag, profile + "_" + a), {}).get("psnr_t", float("nan"))
                pb = psnr.get((tag, profile + "_" + b), {}).get("psnr_t", float("nan"))
                if not (math.isnan(pa) or math.isnan(pb)):
                    tests.append({
                        "tag": tag, "profile": profile, "metric": "psnr_t",
                        "mode_a": a, "mode_b": b, "n_a": "", "n_b": "",
                        "mean_a": round(pa, 2), "mean_b": round(pb, 2),
                        "diff": round(pa - pb, 2), "mwu_u": "", "p_mwu": "", "p_welch": "",
                    })
    for tag, specs in CROSS_PAIRS.items():
        for prof_a, mode_a, prof_b, mode_b in specs:
            for metric in ("p50", "p95", "objects"):
                va = lat.get((tag, prof_a, mode_a), {}).get(metric, [])
                vb = lat.get((tag, prof_b, mode_b), {}).get(metric, [])
                if len(va) < 2 or len(vb) < 2:
                    continue
                u, pm = mwu_p(va, vb)
                pw = welch_p(va, vb)
                tests.append({
                    "tag": tag, "profile": prof_a + "vs" + prof_b, "metric": metric,
                    "mode_a": mode_a, "mode_b": mode_b, "n_a": len(va), "n_b": len(vb),
                    "mean_a": round(statistics.mean(va), 2),
                    "mean_b": round(statistics.mean(vb), 2),
                    "diff": round(statistics.mean(va) - statistics.mean(vb), 2),
                    "mwu_u": round(u, 1), "p_mwu": "%.3g" % pm,
                    "p_welch": "%.3g" % pw,
                })

    with open(os.path.join(RES, "stats_tests.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["tag", "profile", "metric", "mode_a", "mode_b",
                                          "n_a", "n_b", "mean_a", "mean_b", "diff",
                                          "mwu_u", "p_mwu", "p_welch"])
        w.writeheader()
        w.writerows(tests)
    print("wrote stats_groups.csv (%d rows), stats_tests.csv (%d rows)" % (len(out_groups), len(tests)))


if __name__ == "__main__":
    main()
