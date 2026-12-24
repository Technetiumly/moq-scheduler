#!/usr/bin/env python3
"""Run LL-HLS / WebRTC with two subscribers on independent netem links.

One MediaMTX instance and one publisher run in the server namespace; each
subscriber gets its own netns + netem-shaped veth pair (profiles can differ,
e.g. loss10+bw1).  Output layout matches analyze_e2e.py:
  <out>/subA/<profileA>/<scheme>/r<N>/frames.csv
  <out>/subB/<profileB>/<scheme>/r<N>/frames.csv
"""
import argparse
import concurrent.futures
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_e2e_matrix import (  # noqa: E402
    H264, MEDIAMTX, PROFILES, PUB, PY_RTC, WEBRTC_CLIENT, HLS_CLIENT, WORK,
    kill_group, ns_exec, setup_lane, teardown_lane, wait_http_ok, wait_port,
    write_mtx_config,
)


def run_pair(prof_a, prof_b, schemes, reps, duration, out_root):
    lane_a = setup_lane(0, prof_a)
    lane_b = setup_lane(1, prof_b)
    cfg, ports = write_mtx_config(0, "clean")
    mtx_log = open(os.path.join(WORK, "mtx_multisub.log"), "w")
    mtx = subprocess.Popen([MEDIAMTX, cfg], stdout=mtx_log, stderr=subprocess.STDOUT,
                           start_new_session=True)
    if not wait_port(ports["hls"]):
        mtx_log.close()
        raise RuntimeError("mediamtx did not start")
    try:
        for scheme in schemes:
            for rep in range(1, reps + 1):
                tag = f"t{scheme}_{rep}"
                path = f"live/{tag}"
                out_a = os.path.join(out_root, "subA", prof_a, scheme, f"r{rep}")
                out_b = os.path.join(out_root, "subB", prof_b, scheme, f"r{rep}")
                os.makedirs(out_a, exist_ok=True)
                os.makedirs(out_b, exist_ok=True)
                pub_log = open(os.path.join(out_a, "pub.log"), "w")
                pub = subprocess.Popen(
                    [sys.executable, PUB, "--h264", H264,
                     "--rtmp", f"rtmp://127.0.0.1:{ports['rtmp']}/{path}",
                     "--duration", str(duration + 25)],
                    stdout=pub_log, stderr=subprocess.STDOUT, start_new_session=True)
                time.sleep(4.0)
                if scheme == "hls":
                    url_a = f"http://{lane_a['srv']}:{ports['hls']}/{path}/index.m3u8"
                    url_b = f"http://{lane_b['srv']}:{ports['hls']}/{path}/index.m3u8"
                    wait_http_ok(url_a, timeout=10)
                    cli_a = HLS_CLIENT
                    cli_b = HLS_CLIENT
                else:
                    url_a = f"http://{lane_a['srv']}:{ports['webrtc']}/{path}/whep"
                    url_b = f"http://{lane_b['srv']}:{ports['webrtc']}/{path}/whep"
                    cli_a = WEBRTC_CLIENT
                    cli_b = WEBRTC_CLIENT
                procs = []
                for lane, cli, url, out_dir in [
                    (lane_a, cli_a, url_a, out_a),
                    (lane_b, cli_b, url_b, out_b),
                ]:
                    log = open(os.path.join(out_dir, "client.log"), "w")
                    cmd = ns_exec(lane, [PY_RTC, cli, "--url", url,
                                         "--duration", str(duration),
                                         "--out", os.path.join(out_dir, "frames.csv")])
                    procs.append((subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT),
                                  log))
                for proc, log in procs:
                    try:
                        proc.wait(timeout=duration + 30)
                    except subprocess.TimeoutExpired:
                        log.write("\n[runner] client timeout\n")
                        kill_group(proc)
                    log.close()
                kill_group(pub)
                pub_log.close()
                time.sleep(1.0)
                na = nb = 0
                for out_dir, key in [(out_a, "a"), (out_b, "b")]:
                    p = os.path.join(out_dir, "frames.csv")
                    n = max(0, sum(1 for _ in open(p)) - 1) if os.path.exists(p) else 0
                    if key == "a":
                        na = n
                    else:
                        nb = n
                print(f"[{prof_a}+{prof_b}] {scheme} r{rep}: frames={na}/{nb}", flush=True)
    finally:
        kill_group(mtx)
        mtx_log.close()
        teardown_lane(lane_a)
        teardown_lane(lane_b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile-a", default="loss10")
    ap.add_argument("--profile-b", default="bw1")
    ap.add_argument("--schemes", default="hls,webrtc")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--duration", type=float, default=12.0)
    ap.add_argument("--out", default="/root/hlsrtc/results_e2e_multisub")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    run_pair(args.profile_a, args.profile_b, args.schemes.split(","),
             args.reps, args.duration, args.out)


if __name__ == "__main__":
    main()
