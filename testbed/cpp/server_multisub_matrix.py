#!/usr/bin/env python3
"""Parallel multi-subscriber direct-mode matrix.

Each lane runs one kf_publisher server and K kf_subscribers, each subscriber
behind its own moq-shaper with a configured profile. Usage:
  python3 server_multisub_matrix.py --sub-profiles loss10,bw1 \
      --modes fifo,keyframe --reps 10 --dur 15 --lanes 8 \
      --extra "--pb-ttl 2000" --tag multisub_mix
"""
import argparse
import csv
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

PROFILES = {
    "clean": "",
    "loss10": "--delay 40ms --jitter 10ms --loss 0.10 --reorder 0.02",
    "loss20": "--delay 60ms --jitter 15ms --loss 0.20 --reorder 0.03",
    "bw1": "--rate 1000000 --delay 50ms --jitter 10ms --loss 0.01 --reorder 0.01",
    "bw2": "--rate 2000000 --delay 50ms --jitter 10ms --loss 0.01 --reorder 0.01",
    "bw5": "--rate 5000000 --delay 50ms --jitter 10ms --loss 0.01 --reorder 0.01",
}


def port_in_use(port):
    for path in ("/proc/net/udp", "/proc/net/udp6"):
        try:
            with open(path) as f:
                next(f, None)
                for line in f:
                    parts = line.split()
                    if len(parts) < 2:
                        continue
                    addr = parts[1]
                    if ":" in addr:
                        try:
                            if int(addr.rsplit(":", 1)[1], 16) == port:
                                return True
                        except ValueError:
                            pass
        except OSError:
            pass
    return False


def wait_port(port, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        if port_in_use(port):
            return True
        time.sleep(0.05)
    return False


def pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, int(round(q * (len(s) - 1))))
    return round(s[idx], 2)


def parse_run(sub_dir, sub_rc):
    lats, kf_lats = [], []
    objs, total_bytes = 0, 0
    try:
        with open(os.path.join(sub_dir, "objects.csv")) as f:
            for r in csv.DictReader(f):
                objs += 1
                try:
                    total_bytes += int(r.get("size") or 0)
                except ValueError:
                    pass
                try:
                    v = float(r["latency_ms"])
                except Exception:
                    continue
                if v >= 0:
                    lats.append(v)
                    if r.get("subgroup_id") == "0":
                        kf_lats.append(v)
    except Exception:
        pass
    return {
        "objects": objs, "bytes": total_bytes,
        "p50_ms": pct(lats, 0.5), "p95_ms": pct(lats, 0.95),
        "kf_p50_ms": pct(kf_lats, 0.5), "kf_p95_ms": pct(kf_lats, 0.95),
        "sub_rc": sub_rc,
    }


def run_one(cfg, lane, job):
    mode, rep = job
    tag, outdir = cfg["tag"], cfg["outdir"]
    base_run = os.path.join(outdir, tag, "{}_r{}".format(mode, rep))
    if os.path.isdir(base_run):
        shutil.rmtree(base_run)
    os.makedirs(base_run, exist_ok=True)

    pub_port = cfg["base_port"] + lane * 8
    seed_base = int(cfg.get("seed_base", 1)) + int(rep) - 1
    seeds = [seed_base + 100 * si for si in range(len(cfg["sub_profiles"]))]
    mode_args = []
    if mode != "fifo" and cfg["extra"]:
        mode_args = cfg["extra"].split()

    pub_log = open(os.path.join(base_run, "pub.log"), "w")
    pub = None
    shapers = []
    subs = []
    sub_files = []
    try:
        pub = subprocess.Popen(
            [os.path.join(cfg["bin"], "kf_publisher"),
             "--h264", cfg["media"],
             "--cert", cfg["cert"], "--key", cfg["key"],
             "--port", str(pub_port),
             "--mode", mode, "--ns", cfg["ns"], "--name", cfg["name"],
             "--trace", os.path.join(base_run, "pub_trace.csv"),
             "--duration", str(cfg["dur"] + 5)] + mode_args,
            cwd=base_run, stdout=pub_log, stderr=subprocess.STDOUT)
        if not wait_port(pub_port):
            raise RuntimeError("publisher port not bound")
        time.sleep(0.8)

        uri_ports = []
        for si, sp in enumerate(cfg["sub_profiles"]):
            sh_args = PROFILES[sp]
            sh_port = pub_port + 1 + si
            if sh_args:
                sh_log = open(os.path.join(base_run, "shaper_s{}.log".format(si)), "w")
                sub_files.append(sh_log)
                sh = subprocess.Popen(
                    [os.path.join(cfg["bin"], "moq-shaper"),
                     "--listen", "127.0.0.1:{}".format(sh_port),
                     "--target", "127.0.0.1:{}".format(pub_port)] +
                    sh_args.split() + ["--seed", str(seeds[si])],
                    cwd=base_run, stdout=sh_log, stderr=subprocess.STDOUT)
                if not wait_port(sh_port):
                    raise RuntimeError("shaper port not bound")
                shapers.append(sh)
                uri_ports.append(sh_port)
            else:
                uri_ports.append(pub_port)

        for si, sp in enumerate(cfg["sub_profiles"]):
            sdir = os.path.join(base_run, "s{}_{}".format(si, sp))
            os.makedirs(sdir, exist_ok=True)
            sub_log = open(os.path.join(sdir, "sub.log"), "w")
            sub_files.append(sub_log)
            sv = subprocess.Popen(
                [os.path.join(cfg["bin"], "kf_subscriber"),
                 "--uri", "moqt://127.0.0.1:{}".format(uri_ports[si]),
                 "--ns", cfg["ns"], "--name", cfg["name"],
                 "--out", os.path.join(sdir, "recv.h264"),
                 "--frames", os.path.join(sdir, "frames.csv"),
                 "--objects", os.path.join(sdir, "objects.csv"),
                 "--duration", str(cfg["dur"])],
                cwd=sdir, stdout=sub_log, stderr=subprocess.STDOUT)
            subs.append((sp, sdir, sv))
        time.sleep(0.3)
        results = []
        for si, (sp, sdir, sv) in enumerate(subs):
            try:
                rc = sv.wait(timeout=cfg["dur"] + 30)
            except subprocess.TimeoutExpired:
                sv.kill()
                rc = -1
            res = parse_run(sdir, rc)
            res.update({"profile": sp, "mode": mode, "rep": rep,
                        "seed": seeds[si], "dir": sdir})
            results.append(res)
    except Exception as e:
        for f in sub_files:
            try:
                f.write("RUNNER ERROR: {!r}\n".format(e))
            except Exception:
                pass
        results = []
    finally:
        for p in [sv for _, _, sv in subs] + [pub] + shapers:
            if p is not None:
                try:
                    p.kill()
                except Exception:
                    pass
        for p in [pub] + shapers:
            if p is not None:
                try:
                    p.wait(timeout=5)
                except Exception:
                    pass
        pub_log.close()
        for f in sub_files:
            try:
                f.close()
            except Exception:
                pass
    return results


def worker(cfg, lanes_q, job, out_lock, rows, csv_path):
    lane = lanes_q.get()
    try:
        results = run_one(cfg, lane, job)
        if results and all(r["objects"] == 0 for r in results) and cfg["retries"] > 0:
            results = run_one(cfg, lane, job)
    finally:
        lanes_q.put(lane)
    with out_lock:
        for res in results:
            rows.append(res)
            with open(csv_path, "a", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["profile", "mode", "rep", "seed", "objects", "bytes",
                                                  "p50_ms", "p95_ms", "kf_p50_ms", "kf_p95_ms",
                                                  "sub_rc", "dir"])
                w.writerow({k: res.get(k) for k in w.fieldnames})
            print("{profile} {mode} r{rep}: objs={objects} p50={p50_ms} p95={p95_ms} "
                  "kf50={kf_p50_ms} kf95={kf_p95_ms} rc={sub_rc}".format(**res), flush=True)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sub-profiles", default="loss10,bw1")
    ap.add_argument("--modes", default="fifo,keyframe")
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--dur", type=int, default=15)
    ap.add_argument("--lanes", type=int, default=8)
    ap.add_argument("--extra", default="--pb-ttl 2000")
    ap.add_argument("--tag", default="multisub")
    ap.add_argument("--outdir", default=os.path.expanduser("~/kf-exp"))
    ap.add_argument("--bin", default=os.path.expanduser("~/moq_bundle/kf-moq/build"))
    ap.add_argument("--media", default=os.path.expanduser("~/moq_bundle/media/test.h264"))
    ap.add_argument("--cert", default=os.path.expanduser("~/kf-exp/cert.pem"))
    ap.add_argument("--key", default=os.path.expanduser("~/kf-exp/key.pem"))
    ap.add_argument("--ns", default="test")
    ap.add_argument("--name", default="video")
    ap.add_argument("--base-port", type=int, default=38000)
    ap.add_argument("--seed-base", type=int, default=1,
                    help="moq-shaper seed for rep 1; rep r uses seed-base + r - 1 + 100*subscriber_index")
    ap.add_argument("--retries", type=int, default=1)
    args = ap.parse_args()

    sub_profiles = [p.strip() for p in args.sub_profiles.split(",") if p.strip()]
    for sp in sub_profiles:
        if sp not in PROFILES:
            sys.exit("unknown sub-profile " + sp)
    for p in (args.bin, args.media, args.cert, args.key):
        if not os.path.exists(p):
            sys.exit("missing path: " + p)
    shaper = os.path.join(args.bin, "moq-shaper")
    if not os.path.exists(shaper):
        cand = os.path.expanduser("~/moq_bundle/bin/moq-shaper")
        if os.path.exists(cand):
            shutil.copy2(cand, shaper)
        else:
            sys.exit("missing path: " + shaper)

    os.makedirs(os.path.join(args.outdir, args.tag), exist_ok=True)
    cfg = {
        "tag": args.tag, "outdir": args.outdir, "bin": args.bin, "media": args.media,
        "cert": args.cert, "key": args.key, "ns": args.ns, "name": args.name,
        "dur": args.dur, "extra": args.extra, "base_port": args.base_port,
        "seed_base": args.seed_base,
        "retries": args.retries, "sub_profiles": sub_profiles,
    }
    csv_path = os.path.join(args.outdir, "summary_{}.csv".format(args.tag))
    with open(csv_path, "w", newline="") as f:
        csv.DictWriter(f, fieldnames=["profile", "mode", "rep", "seed", "objects", "bytes",
                                      "p50_ms", "p95_ms", "kf_p50_ms", "kf_p95_ms",
                                      "sub_rc", "dir"]).writeheader()

    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    jobs = [(mode, rep) for rep in range(1, args.reps + 1) for mode in modes]

    lanes_q = queue.Queue()
    for i in range(args.lanes):
        lanes_q.put(i)
    out_lock = threading.Lock()
    rows = []
    t0 = time.time()
    print("running {} jobs, lanes={}, subs={}".format(len(jobs), args.lanes, sub_profiles), flush=True)
    with ThreadPoolExecutor(max_workers=args.lanes) as ex:
        futs = [ex.submit(worker, cfg, lanes_q, job, out_lock, rows, csv_path) for job in jobs]
        for fut in futs:
            try:
                fut.result()
            except Exception as e:
                print("job failed:", repr(e), flush=True)
    print("wall {:.1f}s".format(time.time() - t0))
    print("== summary ==")
    for sp in sub_profiles:
        for mode in modes:
            rs = [r for r in rows if r["profile"] == sp and r["mode"] == mode and r["objects"] > 0]
            if not rs:
                print("{} {}: no valid runs".format(sp, mode))
                continue

            def mean(k):
                v = [float(r[k]) for r in rs if r.get(k) is not None]
                return sum(v) / len(v) if v else float("nan")
            print("{} {}: n={} objects={:.1f} p50={:.1f}ms p95={:.1f}ms "
                  "kf_p50={:.1f}ms kf_p95={:.1f}ms".format(
                      sp, mode, len(rs), mean("objects"), mean("p50_ms"), mean("p95_ms"),
                      mean("kf_p50_ms"), mean("kf_p95_ms")))


if __name__ == "__main__":
    main()
