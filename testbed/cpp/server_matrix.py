#!/usr/bin/env python3
"""Parallel runner for kf_publisher/kf_subscriber direct-mode matrix on a multi-core host.

Each lane gets a private UDP port pair (publisher port + shaper port) and its own run dir.
Usage:
  python3 server_matrix.py --profiles loss10,loss20,bw1 --modes fifo,keyframe \
      --reps 20 --dur 15 --lanes 16 --extra "--pb-ttl 2000" --tag final_n20
"""
import argparse
import csv
import os
import queue
import re
import shutil
import signal
import socket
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
    "ge4": "--delay 40ms --jitter 10ms --loss 0.10 --loss-burst 4 --reorder 0.02",
    "ge8": "--delay 40ms --jitter 10ms --loss 0.10 --loss-burst 8 --reorder 0.02",
    "bursty": "--profile /home/lvhaoyin/kf-exp/profiles/bursty_dl.toml",
    "fluct": "--profile /home/lvhaoyin/kf-exp/profiles/fluct.toml",
    "cellstep": "--profile /home/lvhaoyin/moq_bundle/shaper-src/profiles/cellular-step.toml",
}


def port_in_use(port):
    """Check /proc/net/udp{,6} for a bound local port."""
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


def parse_run(run_dir, sub_rc):
    lats, kf_lats = [], []
    objs, total_bytes = 0, 0
    try:
        with open(os.path.join(run_dir, "objects.csv")) as f:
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
    pub_frames = 0
    try:
        m = re.search(r"done frames=(\d+)", open(os.path.join(run_dir, "pub.log")).read())
        if m:
            pub_frames = int(m.group(1))
    except Exception:
        pass
    reassembled = dropped = 0
    try:
        m = re.search(r"reassembled=(\d+) dropped=(\d+)",
                      open(os.path.join(run_dir, "sub.log")).read())
        if m:
            reassembled, dropped = int(m.group(1)), int(m.group(2))
    except Exception:
        pass
    return {
        "objects": objs,
        "bytes": total_bytes,
        "p50_ms": pct(lats, 0.5),
        "p95_ms": pct(lats, 0.95),
        "kf_p50_ms": pct(kf_lats, 0.5),
        "kf_p95_ms": pct(kf_lats, 0.95),
        "pub_frames": pub_frames,
        "reassembled": reassembled,
        "dropped": dropped,
        "sub_rc": sub_rc,
    }


def run_one(cfg, lane, variant, rep):
    profile, label, mode, extra = variant["profile"], variant["label"], variant["mode"], variant["extra"]
    tag, outdir = cfg["tag"], cfg["outdir"]
    run_dir = os.path.join(outdir, tag, "{}_{}_r{}".format(profile, label, rep))
    if os.path.isdir(run_dir):
        shutil.rmtree(run_dir)
    os.makedirs(run_dir, exist_ok=True)

    pub_port = cfg["base_port"] + lane * 2
    shaper_port = pub_port + 1
    dur = cfg["dur"]
    bin_dir = cfg["bin"]
    h264 = cfg["media"]
    shaper_args = PROFILES[profile]
    mode_args = extra.split() if extra else []
    seed = int(cfg.get("seed_base", 1)) + int(rep) - 1

    pub_log = open(os.path.join(run_dir, "pub.log"), "w")
    sub_log = open(os.path.join(run_dir, "sub.log"), "w")
    sh_log = open(os.path.join(run_dir, "shaper.log"), "w")
    pub = sub = shaper = None
    sub_rc = -1
    try:
        pub = subprocess.Popen(
            [os.path.join(bin_dir, "kf_publisher"),
             "--h264", h264,
             "--cert", cfg["cert"], "--key", cfg["key"],
             "--port", str(pub_port),
             "--mode", mode, "--ns", cfg["ns"], "--name", cfg["name"],
             "--trace", os.path.join(run_dir, "pub_trace.csv"),
             "--duration", str(dur + 5)] + mode_args,
            cwd=run_dir, stdout=pub_log, stderr=subprocess.STDOUT)
        if not wait_port(pub_port):
            raise RuntimeError("publisher port not bound")
        time.sleep(0.8)

        uri_port = pub_port
        if shaper_args:
            shaper = subprocess.Popen(
                [os.path.join(bin_dir, "moq-shaper"),
                 "--listen", "127.0.0.1:{}".format(shaper_port),
                 "--target", "127.0.0.1:{}".format(pub_port)] +
                shaper_args.split() + ["--seed", str(seed)],
                cwd=run_dir, stdout=sh_log, stderr=subprocess.STDOUT)
            if not wait_port(shaper_port):
                raise RuntimeError("shaper port not bound")
            time.sleep(0.2)
            uri_port = shaper_port

        sub = subprocess.run(
            [os.path.join(bin_dir, "kf_subscriber"),
             "--uri", "moqt://127.0.0.1:{}".format(uri_port),
             "--ns", cfg["ns"], "--name", cfg["name"],
             "--out", os.path.join(run_dir, "recv.h264"),
             "--frames", os.path.join(run_dir, "frames.csv"),
             "--objects", os.path.join(run_dir, "objects.csv"),
             "--duration", str(dur)],
            cwd=run_dir, stdout=sub_log, stderr=subprocess.STDOUT,
            timeout=dur + 30)
        sub_rc = sub.returncode
    except Exception as e:
        try:
            sub_log.write("RUNNER ERROR: {!r}\n".format(e))
        except Exception:
            pass
    finally:
        for p in (sub, pub, shaper):
            if p is not None:
                try:
                    p.kill()
                except Exception:
                    pass
        for p in (pub, shaper):
            if p is not None:
                try:
                    p.wait(timeout=5)
                except Exception:
                    pass
        pub_log.close()
        sub_log.close()
        sh_log.close()

    res = parse_run(run_dir, sub_rc)
    res.update({"profile": profile, "mode": label, "rep": rep, "seed": seed, "dir": run_dir})
    return res


def worker(cfg, lanes_q, job, out_lock, rows, csv_path):
    variant, rep = job
    lane = lanes_q.get()
    try:
        res = run_one(cfg, lane, variant, rep)
        if res["objects"] == 0 and cfg["retries"] > 0:
            res = run_one(cfg, lane, variant, rep)
    finally:
        lanes_q.put(lane)
    with out_lock:
        rows.append(res)
        with open(csv_path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["profile", "mode", "rep", "seed", "objects", "bytes",
                                              "p50_ms", "p95_ms", "kf_p50_ms", "kf_p95_ms",
                                              "pub_frames", "reassembled", "dropped",
                                              "sub_rc", "dir"])
            w.writerow({k: res.get(k) for k in w.fieldnames})
        print("{profile} {mode} r{rep}: objs={objects} p50={p50_ms} p95={p95_ms} "
              "kf50={kf_p50_ms} kf95={kf_p95_ms} rc={sub_rc}".format(**res), flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profiles", default="loss10,loss20,bw1")
    ap.add_argument("--modes", default="fifo,keyframe")
    ap.add_argument("--variants", default="",
                    help="label|mode|extra args;... (overrides --modes/--extra)")
    ap.add_argument("--reps", type=int, default=20)
    ap.add_argument("--dur", type=int, default=15)
    ap.add_argument("--lanes", type=int, default=16)
    ap.add_argument("--extra", default="--pb-ttl 2000")
    ap.add_argument("--tag", default="final_srv")
    ap.add_argument("--outdir", default=os.path.expanduser("~/kf-exp"))
    ap.add_argument("--bin", default=os.path.expanduser("~/moq_bundle/kf-moq/build"))
    ap.add_argument("--media", default=os.path.expanduser("~/moq_bundle/media/test.h264"))
    ap.add_argument("--ns", default="test")
    ap.add_argument("--name", default="video")
    ap.add_argument("--base-port", type=int, default=35000)
    ap.add_argument("--seed-base", type=int, default=1,
                    help="moq-shaper seed for rep 1; rep r uses seed-base + r - 1")
    ap.add_argument("--retries", type=int, default=1)
    args = ap.parse_args()

    shaper = os.path.join(os.path.dirname(args.bin.rstrip("/")), "..", "bin", "moq-shaper")
    shaper = os.path.normpath(shaper)
    if not os.path.exists(shaper):
        # fall back to explicit path next to bundle
        cand = os.path.expanduser("~/moq_bundle/bin/moq-shaper")
        if os.path.exists(cand):
            shaper = cand
    for p in (args.bin, args.media, shaper):
        if not os.path.exists(p):
            sys.exit("missing path: " + p)

    os.makedirs(os.path.join(args.outdir, args.tag), exist_ok=True)
    cert = os.path.join(args.outdir, "cert.pem")
    key = os.path.join(args.outdir, "key.pem")
    if not (os.path.exists(cert) and os.path.exists(key)):
        openssl = shutil.which("openssl") or os.path.expanduser(
            "~/miniconda3/envs/moqcpp/bin/openssl")
        subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-keyout", key, "-out", cert, "-days", "60",
                        "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    cfg = {
        "tag": args.tag, "outdir": args.outdir, "bin": args.bin, "media": args.media,
        "cert": cert, "key": key, "ns": args.ns, "name": args.name,
        "dur": args.dur, "extra": args.extra, "base_port": args.base_port,
        "seed_base": args.seed_base, "retries": args.retries,
    }
    # shaper binary must be reachable as bin_dir/moq-shaper inside run_one
    shaper_dir = os.path.join(args.bin)
    shaper_dst = os.path.join(shaper_dir, "moq-shaper")
    if not os.path.exists(shaper_dst):
        shutil.copy2(shaper, shaper_dst)

    csv_path = os.path.join(args.outdir, "summary_{}.csv".format(args.tag))
    with open(csv_path, "w", newline="") as f:
        csv.DictWriter(f, fieldnames=["profile", "mode", "rep", "seed", "objects", "bytes",
                                      "p50_ms", "p95_ms", "kf_p50_ms", "kf_p95_ms",
                                      "pub_frames", "reassembled", "dropped",
                                      "sub_rc", "dir"]).writeheader()

    jobs = []
    profiles = [p.strip() for p in args.profiles.split(",") if p.strip()]
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    if args.variants:
        variants = []
        for spec in args.variants.split(";"):
            if not spec.strip():
                continue
            parts = spec.split("|")
            label = parts[0].strip()
            mode = parts[1].strip() if len(parts) > 1 and parts[1].strip() else label
            extra = parts[2].strip() if len(parts) > 2 else ""
            variants.append({"label": label, "mode": mode, "extra": extra})
    else:
        variants = [{"label": m, "mode": m, "extra": args.extra if m != "fifo" else ""}
                    for m in modes]
    for profile in profiles:
        if profile not in PROFILES:
            sys.exit("unknown profile " + profile)
        for rep in range(1, args.reps + 1):
            for v in variants:
                jobs.append((dict(profile=profile, **v), rep))

    lanes_q = queue.Queue()
    for i in range(args.lanes):
        lanes_q.put(i)
    out_lock = threading.Lock()
    rows = []
    t0 = time.time()
    print("running {} jobs, lanes={}, dur={}".format(len(jobs), args.lanes, args.dur), flush=True)
    with ThreadPoolExecutor(max_workers=args.lanes) as ex:
        futs = [ex.submit(worker, cfg, lanes_q, job, out_lock, rows, csv_path) for job in jobs]
        for fut in futs:
            try:
                fut.result()
            except Exception as e:
                print("job failed:", repr(e), flush=True)
    print("wall {:.1f}s".format(time.time() - t0))

    # summaries (skip empty runs)
    print("== summary ==")
    for variant in variants:
        for profile in profiles:
            mode = variant["label"]
            rs = [r for r in rows if r["profile"] == profile and r["mode"] == mode
                  and r["objects"] > 0]
            if not rs:
                print("{} {}: no valid runs".format(profile, mode))
                continue

            def mean(k):
                v = [float(r[k]) for r in rs if r.get(k) is not None]
                return sum(v) / len(v) if v else float("nan")
            print("{} {}: n={} objects={:.1f} pub={:.1f} reassembled={:.1f} dropped={:.1f} "
                  "p50={:.1f}ms p95={:.1f}ms kf_p50={:.1f}ms kf_p95={:.1f}ms".format(
                      profile, mode, len(rs), mean("objects"), mean("pub_frames"),
                      mean("reassembled"), mean("dropped"),
                      mean("p50_ms"), mean("p95_ms"), mean("kf_p50_ms"), mean("kf_p95_ms")))


if __name__ == "__main__":
    main()
