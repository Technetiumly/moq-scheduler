#!/usr/bin/env python3
"""Run the MoQ scheduler (direct or LAPS relay) under Linux tc netem.

Same netns/veth topology as run_e2e_matrix.py: publisher/relay run in the root
namespace, the subscriber runs in a client netns behind a netem-shaped veth.
"""
import argparse
import concurrent.futures
import os
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_e2e_matrix import PROFILES, setup_lane, teardown_lane, kill_group, sudo_run  # noqa: E402

PUB = "/root/kf-moq/build/kf_publisher"
SUB = "/root/kf-moq/build/kf_subscriber"
RELAY = "/root/laps/build/src/lapsRelay"
RELAY_CERT = "/root/laps/build/src/server-cert.pem"
RELAY_KEY = "/root/laps/build/src/server-key.pem"
CERT = "/root/kf-test/cert.pem"
KEY = "/root/kf-test/key.pem"
H264 = "/root/hlsrtc/test.h264"


def wait_udp(port, timeout=8):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        r = subprocess.run(["ss", "-lun"], capture_output=True, text=True)
        if f":{port} " in r.stdout:
            return True
        time.sleep(0.1)
    return False


def run_one(lane, profile, mode, rep, duration, out_root, path):
    out_dir = os.path.join(out_root, profile, f"{path}_{mode}", f"r{rep}")
    os.makedirs(out_dir, exist_ok=True)
    sub_pipe = open(os.path.join(out_dir, "sub.log"), "w")
    pub_pipe = open(os.path.join(out_dir, "pub.log"), "w")
    relay_pipe = None
    relay = pub = None
    try:
        mode_args = ["--pb-ttl", "2000"] if mode == "keyframe" else []
        if path == "direct":
            port = 21000 + lane["idx"] * 10
            pub = subprocess.Popen(
                [PUB, "--h264", H264, "--cert", CERT, "--key", KEY,
                 "--port", str(port), "--mode", mode, "--ns", "test", "--name", "video",
                 "--trace", os.path.join(out_dir, "pub_trace.csv"),
                 "--duration", str(duration + 5)] + mode_args,
                cwd=out_dir, stdout=pub_pipe, stderr=subprocess.STDOUT,
                start_new_session=True)
            if not wait_udp(port):
                raise RuntimeError(f"publisher did not bind {port}")
            time.sleep(1.0)
            uri = f"moqt://{lane['srv']}:{port}"
        else:
            port = 21050 + lane["idx"] * 10
            peer = 22000 + lane["idx"] * 10
            env = os.environ.copy()
            env["LAPS_RELAY_TTL_POLICY"] = "0" if mode == "fifo" else "1"
            relay_pipe = open(os.path.join(out_dir, "relay.log"), "w")
            relay = subprocess.Popen(
                [RELAY, "--bind_ip", lane["srv"], "--port", str(port),
                 "--peer_port", str(peer), "--endpoint_id", f"relay-l{lane['idx']}",
                 "--cert", RELAY_CERT, "--key", RELAY_KEY],
                cwd=out_dir, stdout=relay_pipe, stderr=subprocess.STDOUT,
                env=env, start_new_session=True)
            if not wait_udp(port):
                raise RuntimeError(f"relay did not bind {port}")
            time.sleep(0.5)
            pub = subprocess.Popen(
                [PUB, "--h264", H264, "--relay", f"moqt://{lane['srv']}:{port}",
                 "--mode", mode, "--ns", "test", "--name", "video",
                 "--trace", os.path.join(out_dir, "pub_trace.csv"),
                 "--duration", str(duration + 5)] + mode_args,
                cwd=out_dir, stdout=pub_pipe, stderr=subprocess.STDOUT,
                start_new_session=True)
            time.sleep(1.0)
            uri = f"moqt://{lane['srv']}:{port}"

        ccmd = ["ip", "netns", "exec", lane["ns"], SUB, "--uri", uri,
                "--ns", "test", "--name", "video",
                "--out", os.path.join(out_dir, "recv.h264"),
                "--frames", os.path.join(out_dir, "frames.csv"),
                "--objects", os.path.join(out_dir, "objects.csv"),
                "--duration", str(duration)]
        try:
            subprocess.run(ccmd, cwd=out_dir, stdout=sub_pipe, stderr=subprocess.STDOUT,
                           timeout=duration + 20)
        except subprocess.TimeoutExpired:
            sub_pipe.write("\n[runner] subscriber timeout\n")
    finally:
        kill_group(pub)
        kill_group(relay)
        sub_pipe.close()
        pub_pipe.close()
        if relay_pipe:
            relay_pipe.close()
    n = 0
    obj = os.path.join(out_dir, "objects.csv")
    if os.path.exists(obj):
        with open(obj) as f:
            n = max(0, sum(1 for _ in f) - 1)
    print(f"[{profile}] {path} {mode} r{rep}: objects={n}", flush=True)
    return n


def run_lane(idx, profile, modes, reps, duration, out_root, path):
    lane = setup_lane(idx, profile)
    lane["idx"] = idx
    try:
        for mode in modes:
            for rep in range(1, reps + 1):
                run_one(lane, profile, mode, rep, duration, out_root, path)
                time.sleep(0.8)
    finally:
        teardown_lane(lane)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profiles", default="loss10,loss20,bw1")
    ap.add_argument("--modes", default="fifo,keyframe")
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--duration", type=float, default=12.0)
    ap.add_argument("--out", default="/root/hlsrtc/results_moq_netem")
    ap.add_argument("--path", default="direct", choices=["direct", "relay"])
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--lane-base", type=int, default=0)
    args = ap.parse_args()
    profiles = args.profiles.split(",")
    modes = args.modes.split(",")
    os.makedirs(args.out, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as ex:
        futs = [ex.submit(run_lane, args.lane_base + i, p, modes, args.reps,
                          args.duration, args.out, args.path)
                for i, p in enumerate(profiles)]
        for f in futs:
            f.result()


if __name__ == "__main__":
    main()
