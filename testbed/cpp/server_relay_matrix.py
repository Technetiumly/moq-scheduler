#!/usr/bin/env python3
"""Parallel runner for relay-mode matrix on a multi-core host.

Each lane runs its own lapsRelay + kf_publisher + moq-shaper + kf_subscriber
with a private UDP port pair (relay port, shaper port) and run directory.
Usage:
  python3 server_relay_matrix.py --profiles loss10,loss20 --modes fifo,keyframe \
      --reps 20 --dur 15 --lanes 16 --extra "--pb-ttl 2000" --tag relay_final_n20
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
    return {
        "objects": objs,
        "bytes": total_bytes,
        "p50_ms": pct(lats, 0.5),
        "p95_ms": pct(lats, 0.95),
        "kf_p50_ms": pct(kf_lats, 0.5),
        "kf_p95_ms": pct(kf_lats, 0.95),
        "pub_frames": pub_frames,
        "sub_rc": sub_rc,
    }


def run_one(cfg, lane, job):
    profile, mode, rep = job
    tag, outdir = cfg["tag"], cfg["outdir"]
    label = "keyframe" if mode == "keyframe" else mode
    run_dir = os.path.join(outdir, tag, "{}_{}_r{}".format(profile, label, rep))
    if os.path.isdir(run_dir):
        shutil.rmtree(run_dir)
    os.makedirs(run_dir, exist_ok=True)

    relay_port = cfg["base_port"] + lane * 2
    shaper_port = relay_port + 1
    peer_port = cfg.get("base_peer_port", 37000) + lane * 2
    dur = cfg["dur"]
    bin_dir = cfg["bin"]
    shaper_args = PROFILES[profile]
    seed = int(cfg.get("seed_base", 1)) + int(rep) - 1
    mode_args = []
    if mode != "fifo" and cfg["extra"]:
        mode_args = cfg["extra"].split()

    pub_log = open(os.path.join(run_dir, "pub.log"), "w")
    sub_log = open(os.path.join(run_dir, "sub.log"), "w")
    sh_log = open(os.path.join(run_dir, "shaper.log"), "w")
    relay_log = open(os.path.join(run_dir, "relay.log"), "w")
    relay = pub = sub = shaper = None
    sub_rc = -1
    try:
        env = os.environ.copy()
        if cfg.get("wire_ttl"):
            env["LAPS_RELAY_TTL_POLICY"] = "0"
        else:
            env["LAPS_RELAY_TTL_POLICY"] = "0" if (mode == "fifo" or cfg.get("stock")) else "1"
        relay = subprocess.Popen(
            [cfg["relay"],
             "--bind_ip", "127.0.0.1", "--port", str(relay_port),
             "--peer_port", str(peer_port), "--endpoint_id", "relay-{}".format(lane),
             "--cert", cfg["relay_cert"], "--key", cfg["relay_key"]],
            cwd=run_dir, stdout=relay_log, stderr=subprocess.STDOUT, env=env)
        if not wait_port(relay_port):
            raise RuntimeError("relay port not bound")
        time.sleep(0.5)

        pub = subprocess.Popen(
            [os.path.join(bin_dir, "kf_publisher"),
             "--h264", cfg["media"],
             "--relay", "moqt://127.0.0.1:{}".format(relay_port),
             "--mode", mode, "--ns", cfg["ns"], "--name", cfg["name"],
             "--trace", os.path.join(run_dir, "pub_trace.csv"),
             "--duration", str(dur + 5)] + mode_args,
            cwd=run_dir, stdout=pub_log, stderr=subprocess.STDOUT)
        time.sleep(0.8)

        if shaper_args:
            shaper = subprocess.Popen(
                [os.path.join(bin_dir, "moq-shaper"),
                 "--listen", "127.0.0.1:{}".format(shaper_port),
                 "--target", "127.0.0.1:{}".format(relay_port)] +
                shaper_args.split() + ["--seed", str(seed)],
                cwd=run_dir, stdout=sh_log, stderr=subprocess.STDOUT)
            if not wait_port(shaper_port):
                raise RuntimeError("shaper port not bound")
            time.sleep(0.2)
        sub_port = shaper_port if shaper_args else relay_port

        sub = subprocess.run(
            [os.path.join(bin_dir, "kf_subscriber"),
             "--uri", "moqt://127.0.0.1:{}".format(sub_port),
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
        for p in (sub, pub, shaper, relay):
            if p is not None:
                try:
                    p.kill()
                except Exception:
                    pass
        for p in (pub, shaper, relay):
            if p is not None:
                try:
                    p.wait(timeout=5)
                except Exception:
                    pass
        for f in (pub_log, sub_log, sh_log, relay_log):
            f.close()

    res = parse_run(run_dir, sub_rc)
    res.update({"profile": profile, "mode": mode, "rep": rep, "seed": seed, "dir": run_dir})
    return res


def worker(cfg, lanes_q, job, out_lock, rows, csv_path):
    lane = lanes_q.get()
    try:
        res = run_one(cfg, lane, job)
        if res["objects"] == 0 and cfg["retries"] > 0:
            res = run_one(cfg, lane, job)
    finally:
        lanes_q.put(lane)
    with out_lock:
        rows.append(res)
        with open(csv_path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["profile", "mode", "rep", "seed", "objects", "bytes",
                                              "p50_ms", "p95_ms", "kf_p50_ms", "kf_p95_ms",
                                              "pub_frames", "sub_rc", "dir"])
            w.writerow({k: res.get(k) for k in w.fieldnames})
        print("{profile} {mode} r{rep}: objs={objects} p50={p50_ms} p95={p95_ms} "
              "kf50={kf_p50_ms} kf95={kf_p95_ms} rc={sub_rc}".format(**res), flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profiles", default="loss10,loss20")
    ap.add_argument("--modes", default="fifo,keyframe")
    ap.add_argument("--reps", type=int, default=20)
    ap.add_argument("--dur", type=int, default=15)
    ap.add_argument("--lanes", type=int, default=16)
    ap.add_argument("--extra", default="--pb-ttl 2000")
    ap.add_argument("--tag", default="relay_final_n20")
    ap.add_argument("--outdir", default=os.path.expanduser("~/kf-exp"))
    ap.add_argument("--bin", default=os.path.expanduser("~/moq_bundle/kf-moq/build"))
    ap.add_argument("--media", default=os.path.expanduser("~/moq_bundle/media/test.h264"))
    ap.add_argument("--relay", default=os.path.expanduser("~/laps_bundle/laps/build/src/lapsRelay"))
    ap.add_argument("--relay-cert", default=os.path.expanduser("~/kf-exp/laps-cert.pem"))
    ap.add_argument("--relay-key", default=os.path.expanduser("~/kf-exp/laps-key.pem"))
    ap.add_argument("--ns", default="test")
    ap.add_argument("--name", default="video")
    ap.add_argument("--base-port", type=int, default=36000)
    ap.add_argument("--seed-base", type=int, default=1,
                    help="moq-shaper seed for rep 1; rep r uses seed-base + r - 1")
    ap.add_argument("--retries", type=int, default=1)
    ap.add_argument("--stock", action="store_true")
    ap.add_argument("--wire-ttl", action="store_true",
                    help="Relay uses per-object TTL from wire extension (no LAPS_RELAY_TTL_POLICY mapping)")
    ap.add_argument("--base-peer-port", type=int, default=37000)
    args = ap.parse_args()

    shaper = os.path.expanduser("~/moq_bundle/bin/moq-shaper")
    if not os.path.exists(shaper):
        cand = os.path.normpath(os.path.join(os.path.dirname(args.bin.rstrip("/")), "..", "bin", "moq-shaper"))
        if os.path.exists(cand):
            shaper = cand
    for p in (args.bin, args.media, args.relay, args.relay_cert, args.relay_key, shaper):
        if not os.path.exists(p):
            sys.exit("missing path: " + p)
    shaper_dst = os.path.join(args.bin, "moq-shaper")
    if not os.path.exists(shaper_dst):
        shutil.copy2(shaper, shaper_dst)

    os.makedirs(os.path.join(args.outdir, args.tag), exist_ok=True)
    cfg = {
        "tag": args.tag, "outdir": args.outdir, "bin": args.bin, "media": args.media,
        "relay": args.relay, "relay_cert": args.relay_cert, "relay_key": args.relay_key,
        "ns": args.ns, "name": args.name, "dur": args.dur, "extra": args.extra,
        "base_port": args.base_port, "base_peer_port": args.base_peer_port,
        "seed_base": args.seed_base,
        "retries": args.retries, "stock": args.stock, "wire_ttl": args.wire_ttl,
    }
    csv_path = os.path.join(args.outdir, "summary_{}.csv".format(args.tag))
    with open(csv_path, "w", newline="") as f:
        csv.DictWriter(f, fieldnames=["profile", "mode", "rep", "seed", "objects", "bytes",
                                      "p50_ms", "p95_ms", "kf_p50_ms", "kf_p95_ms",
                                      "pub_frames", "sub_rc", "dir"]).writeheader()

    jobs = []
    profiles = [p.strip() for p in args.profiles.split(",") if p.strip()]
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    for profile in profiles:
        if profile not in PROFILES:
            sys.exit("unknown profile " + profile)
        for rep in range(1, args.reps + 1):
            for mode in modes:
                jobs.append((profile, mode, rep))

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
    print("== summary ==")
    for profile in profiles:
        for mode in modes:
            rs = [r for r in rows if r["profile"] == profile and r["mode"] == mode
                  and r["objects"] > 0]
            if not rs:
                print("{} {}: no valid runs".format(profile, mode))
                continue

            def mean(k):
                v = [float(r[k]) for r in rs if r.get(k) is not None]
                return sum(v) / len(v) if v else float("nan")
            print("{} {}: n={} objects={:.1f} pub={:.1f} p50={:.1f}ms p95={:.1f}ms "
                  "kf_p50={:.1f}ms kf_p95={:.1f}ms".format(
                      profile, mode, len(rs), mean("objects"), mean("pub_frames"),
                      mean("p50_ms"), mean("p95_ms"), mean("kf_p50_ms"), mean("kf_p95_ms")))


if __name__ == "__main__":
    main()
