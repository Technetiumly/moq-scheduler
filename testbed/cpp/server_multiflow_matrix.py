#!/usr/bin/env python3
"""Two competing MoQ flows behind one shared Linux tc netem bottleneck.

Must be launched inside a rootless user+net namespace, e.g.:
  unshare -Urmn bash -c 'source ~/miniconda3/etc/profile.d/conda.sh && \
      conda activate moqcpp && python3 server_multiflow_matrix.py ...'

Topology per lane:
  outer netns: two kf_publisher processes (flow 1 and flow 2) + veth host end `vs`
  client netns (held by `unshare -n sleep`): two kf_subscribers sharing `vc`
  tc netem is applied to `vs`, so both flows share the same rate/loss/delay path.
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
    "bw25": "rate 2500kbit delay 20ms 5ms loss 1% reorder 1% 50%",
    "bw15": "rate 1500kbit delay 20ms 5ms loss 1% reorder 1% 50%",
    "loss10": "delay 40ms 10ms loss 10% reorder 2% 50%",
}


def run(cmd, check=True, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if check and r.returncode != 0:
        raise RuntimeError("cmd failed: %s\n%s" % (" ".join(cmd), r.stderr[-400:]))
    return r


def wait_udp(port, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        r = subprocess.run(["ss", "-lun"], capture_output=True, text=True)
        if (":%d " % port) in r.stdout:
            return True
        time.sleep(0.05)
    return False


def pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(round(q * (len(s) - 1))))], 2)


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
    return {
        "objects": objs, "bytes": total_bytes,
        "p50_ms": pct(lats, 0.5), "p95_ms": pct(lats, 0.95),
        "kf_p50_ms": pct(kf_lats, 0.5), "kf_p95_ms": pct(kf_lats, 0.95),
        "sub_rc": sub_rc,
    }


def setup_lane(lane, profile):
    idx = lane
    vs, vc = "vs%d" % idx, "vc%d" % idx
    srv, cli = "10.20.%d.1" % idx, "10.20.%d.2" % idx
    run(["ip", "link", "del", vs], check=False)
    holder = subprocess.Popen(["unshare", "-n", "sleep", "86400"], start_new_session=True)
    time.sleep(0.25)
    pid = str(holder.pid)
    run(["ip", "link", "add", vs, "type", "veth", "peer", "name", vc])
    run(["ip", "link", "set", vc, "netns", pid])
    run(["ip", "addr", "add", "%s/24" % srv, "dev", vs])
    run(["ip", "link", "set", vs, "up"])
    run(["nsenter", "-t", pid, "-n", "ip", "link", "set", "lo", "up"])
    run(["nsenter", "-t", pid, "-n", "ip", "addr", "add", "%s/24" % cli, "dev", vc])
    run(["nsenter", "-t", pid, "-n", "ip", "link", "set", vc, "up"])
    q = PROFILES[profile]
    run(["tc", "qdisc", "replace", "dev", vs, "root", "netem"] + q.split())
    return {"idx": idx, "holder": holder, "pid": pid, "vs": vs, "srv": srv, "cli": cli}


def teardown_lane(lane):
    try:
        lane["holder"].kill()
    except Exception:
        pass
    run(["ip", "link", "del", lane["vs"]], check=False)


def run_one(cfg, lane, profile, mode, rep):
    outdir = cfg["outdir"]
    tag = cfg["tag"]
    lane_dir = os.path.join(outdir, tag, "%s_%s_r%d" % (profile, mode, rep))
    os.makedirs(lane_dir, exist_ok=True)
    dur = cfg["dur"]
    base_port = cfg["base_port"] + lane["idx"] * 10
    ports = [base_port, base_port + 2]
    mode_args = ["--pb-ttl", "2000"] if mode == "keyframe" else []
    pubs = []
    subs = []
    try:
        for f in range(2):
            flow_dir = os.path.join(lane_dir, "f%d" % (f + 1))
            os.makedirs(flow_dir, exist_ok=True)
            pub_log = open(os.path.join(flow_dir, "pub.log"), "w")
            pub = subprocess.Popen(
                [cfg["pub"], "--h264", cfg["media"],
                 "--cert", cfg["cert"], "--key", cfg["key"],
                 "--port", str(ports[f]), "--mode", mode,
                 "--ns", cfg["ns"], "--name", cfg["name"],
                 "--trace", os.path.join(flow_dir, "pub_trace.csv"),
                 "--duration", str(dur + 5)] + mode_args,
                cwd=flow_dir, stdout=pub_log, stderr=subprocess.STDOUT,
                start_new_session=True)
            pubs.append((pub, pub_log, flow_dir))
        for f in range(2):
            if not wait_udp(ports[f]):
                raise RuntimeError("publisher port %d not bound" % ports[f])
        time.sleep(1.0)
        for f in range(2):
            flow_dir = pubs[f][2]
            sub_log = open(os.path.join(flow_dir, "sub.log"), "w")
            uri = "moqt://%s:%d" % (lane["srv"], ports[f])
            sub = subprocess.Popen(
                ["nsenter", "-t", lane["pid"], "-n", cfg["sub"],
                 "--uri", uri, "--ns", cfg["ns"], "--name", cfg["name"],
                 "--out", os.path.join(flow_dir, "recv.h264"),
                 "--frames", os.path.join(flow_dir, "frames.csv"),
                 "--objects", os.path.join(flow_dir, "objects.csv"),
                 "--duration", str(dur)],
                cwd=flow_dir, stdout=sub_log, stderr=subprocess.STDOUT)
            subs.append((sub, sub_log, flow_dir))
        for sub, sub_log, flow_dir in subs:
            try:
                sub.wait(timeout=dur + 30)
            except subprocess.TimeoutExpired:
                sub.kill()
        rows = []
        for f in range(2):
            sub, sub_log, flow_dir = subs[f]
            res = parse_run(flow_dir, sub.returncode)
            res.update({"profile": profile, "mode": mode, "rep": rep,
                        "flow": "f%d" % (f + 1), "dir": flow_dir})
            rows.append(res)
        return rows
    finally:
        for p, log, _ in pubs:
            try:
                p.kill()
            except Exception:
                pass
        for p, log, _ in pubs:
            try:
                p.wait(timeout=5)
            except Exception:
                pass
            log.close()
        for sub, log, _ in subs:
            if sub.poll() is None:
                try:
                    sub.kill()
                except Exception:
                    pass
            log.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profiles", default="bw25,bw15,loss10")
    ap.add_argument("--modes", default="fifo,keyframe")
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--dur", type=int, default=12)
    ap.add_argument("--lanes", type=int, default=4)
    ap.add_argument("--outdir", default=os.path.expanduser("~/kf-exp"))
    ap.add_argument("--tag", default="multiflow_n10")
    ap.add_argument("--bin", default=os.path.expanduser("~/moq_bundle/kf-moq/build"))
    ap.add_argument("--media", default=os.path.expanduser("~/moq_bundle/media/test.h264"))
    ap.add_argument("--cert", default=os.path.expanduser("~/kf-exp/cert.pem"))
    ap.add_argument("--key", default=os.path.expanduser("~/kf-exp/key.pem"))
    ap.add_argument("--ns", default="test")
    ap.add_argument("--name", default="video")
    ap.add_argument("--base-port", type=int, default=34500)
    args = ap.parse_args()

    for p in (args.bin, args.media, args.cert, args.key):
        if not os.path.exists(p):
            sys.exit("missing path: " + p)
    if os.geteuid() != 0:
        sys.exit("run inside `unshare -Urmn` (needs CAP_NET_ADMIN in a private netns)")

    outdir = args.outdir
    os.makedirs(os.path.join(outdir, args.tag), exist_ok=True)
    cfg = {
        "tag": args.tag, "outdir": outdir, "dur": args.dur,
        "pub": os.path.join(args.bin, "kf_publisher"),
        "sub": os.path.join(args.bin, "kf_subscriber"),
        "media": args.media, "cert": args.cert, "key": args.key,
        "ns": args.ns, "name": args.name, "base_port": args.base_port,
    }
    csv_path = os.path.join(outdir, "summary_%s.csv" % args.tag)
    fields = ["profile", "mode", "rep", "flow", "objects", "bytes",
              "p50_ms", "p95_ms", "kf_p50_ms", "kf_p95_ms", "sub_rc", "dir"]
    with open(csv_path, "w", newline="") as f:
        csv.DictWriter(f, fieldnames=fields).writeheader()

    profiles = [p.strip() for p in args.profiles.split(",") if p.strip()]
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    for p in profiles:
        if p not in PROFILES:
            sys.exit("unknown profile: " + p)

    # Each lane owns one netns/veth and runs all (profile, mode, rep) jobs serially.
    jobs = [(p, m, r) for p in profiles for m in modes for r in range(1, args.reps + 1)]
    n_lanes = min(args.lanes, len(jobs))
    per_lane = [[] for _ in range(n_lanes)]
    for i, job in enumerate(jobs):
        per_lane[i % n_lanes].append(job)

    lock = threading.Lock()

    def lane_worker(lidx, lane_jobs):
        lane = setup_lane(lidx, lane_jobs[0][0])
        try:
            for profile, mode, rep in lane_jobs:
                # A lane can switch profiles between jobs, so always reinstall the qdisc.
                q = PROFILES[profile]
                run(["tc", "qdisc", "replace", "dev", lane["vs"], "root", "netem"] + q.split())
                rows = run_one(cfg, lane, profile, mode, rep)
                with lock:
                    with open(csv_path, "a", newline="") as f:
                        w = csv.DictWriter(f, fieldnames=fields)
                        for row in rows:
                            w.writerow({k: row.get(k) for k in fields})
                for row in rows:
                    print("%s %s r%d %s: objs=%s p50=%s p95=%s rc=%s" % (
                        profile, mode, rep, row["flow"], row["objects"],
                        row["p50_ms"], row["p95_ms"], row["sub_rc"]), flush=True)
                time.sleep(0.5)
        finally:
            teardown_lane(lane)

    t0 = time.time()
    print("running %d jobs on %d lanes, dur=%d" % (len(jobs), n_lanes, args.dur), flush=True)
    with ThreadPoolExecutor(max_workers=n_lanes) as ex:
        futs = [ex.submit(lane_worker, i, per_lane[i]) for i in range(n_lanes)]
        for fut in futs:
            fut.result()
    print("wall %.1fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
