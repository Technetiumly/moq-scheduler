#!/usr/bin/env python3
"""Run LL-HLS / WebRTC latency experiments under Linux tc netem.

Each profile gets its own network namespace + veth pair + MediaMTX instance so
the three profiles can run in parallel.  The downlink (root -> client netns) is
shaped with tc netem; the client connects to the server's veth address.
"""
import argparse
import concurrent.futures
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
H264 = os.environ.get("E2E_H264", "/root/hlsrtc/test.h264")
PY_RTC = os.environ.get("E2E_PY", "/root/rtcenv/bin/python")
PUB = os.path.join(HERE, "sei_pub.py")
HLS_CLIENT = os.path.join(HERE, "hls_client.py")
WEBRTC_CLIENT = os.path.join(HERE, "webrtc_client.py")
WORK = os.environ.get("E2E_WORK", "/root/hlsrtc")
SRC_RAW = os.environ.get("E2E_SRC_RAW", "/root/hlsrtc/src.gray")
MEDIAMTX = os.environ.get("E2E_MEDIAMTX", "mediamtx")
# Unprivileged user-namespace mode (e.g. a server without root): the caller
# runs this script inside `unshare -Urmn`, and each client namespace is held by
# an `unshare -n sleep` process instead of `ip netns add`.
ROOTLESS = os.environ.get("E2E_ROOTLESS") == "1"
PUB_WAIT = float(os.environ.get("E2E_PUB_WAIT", "4.0"))

PROFILES = {
    "clean": None,
    "loss10": "delay 40ms 10ms loss 10% reorder 2% 50%",
    "loss20": "delay 60ms 15ms loss 20% reorder 3% 50%",
    "bw1": "rate 1mbit delay 50ms 10ms loss 1% reorder 1% 50%",
    "bw2": "rate 2mbit delay 50ms 10ms loss 1% reorder 1% 50%",
}


def sudo_run(cmd, check=True, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if check and r.returncode != 0:
        raise RuntimeError(f"cmd failed: {' '.join(cmd)}\n{r.stderr[-500:]}")
    return r


def setup_lane(idx, profile):
    ns = f"cl{idx}"
    vs = f"vs{idx}"
    vc = f"vc{idx}"
    srv = f"10.20.{idx}.1"
    cli = f"10.20.{idx}.2"
    sudo_run(["ip", "link", "del", vs], check=False)
    holder = None
    if ROOTLESS:
        holder = subprocess.Popen(["unshare", "-n", "sleep", "86400"],
                                  start_new_session=True)
        time.sleep(0.25)
        netns = str(holder.pid)
        sudo_run(["ip", "link", "add", vs, "type", "veth", "peer", "name", vc])
        sudo_run(["ip", "link", "set", vc, "netns", netns])
        sudo_run(["ip", "addr", "add", f"{srv}/24", "dev", vs])
        sudo_run(["ip", "link", "set", vs, "up"])
        sudo_run(["nsenter", "-t", netns, "-n", "ip", "link", "set", "lo", "up"])
        sudo_run(["nsenter", "-t", netns, "-n", "ip", "addr", "add", f"{cli}/24", "dev", vc])
        sudo_run(["nsenter", "-t", netns, "-n", "ip", "link", "set", vc, "up"])
    else:
        sudo_run(["ip", "netns", "del", ns], check=False)
        sudo_run(["ip", "netns", "add", ns])
        sudo_run(["ip", "link", "add", vs, "type", "veth", "peer", "name", vc])
        sudo_run(["ip", "link", "set", vc, "netns", ns])
        sudo_run(["ip", "addr", "add", f"{srv}/24", "dev", vs])
        sudo_run(["ip", "link", "set", vs, "up"])
        sudo_run(["ip", "netns", "exec", ns, "ip", "link", "set", "lo", "up"])
        sudo_run(["ip", "netns", "exec", ns, "ip", "addr", "add", f"{cli}/24", "dev", vc])
        sudo_run(["ip", "netns", "exec", ns, "ip", "link", "set", vc, "up"])
    q = PROFILES[profile]
    if q:
        sudo_run(["tc", "qdisc", "replace", "dev", vs, "root", "netem"] + q.split())
    else:
        sudo_run(["tc", "qdisc", "del", "dev", vs, "root"], check=False)
    return {"ns": ns, "holder": holder, "vs": vs, "srv": srv, "cli": cli}


def ns_exec(lane, cmd):
    if lane.get("holder") is not None:
        return ["nsenter", "-t", str(lane["holder"].pid), "-n"] + list(cmd)
    return ["ip", "netns", "exec", lane["ns"]] + list(cmd)


def teardown_lane(lane):
    vs = lane["vs"]
    if lane.get("holder") is not None:
        kill_group(lane["holder"])
    else:
        sudo_run(["ip", "netns", "del", lane["ns"]], check=False)
    sudo_run(["ip", "link", "del", vs], check=False)


def write_mtx_config(idx, profile):
    base = 12000 + idx * 100
    ports = {"rtmp": base, "hls": base + 1, "webrtc": base + 2, "ice": base + 3}
    cfg = os.path.join(WORK, f"lane{idx}.yml")
    with open(cfg, "w") as f:
        f.write(f"""logLevel: warn
rtsp: no
rtmp: yes
rtmpAddress: :{ports['rtmp']}
hls: yes
hlsAddress: :{ports['hls']}
hlsAllowOrigin: "*"
hlsVariant: lowLatency
hlsSegmentCount: 7
hlsSegmentDuration: 1s
hlsPartDuration: 200ms
hlsAlwaysRemux: no
webrtc: yes
webrtcAddress: :{ports['webrtc']}
webrtcAllowOrigin: "*"
webrtcLocalUDPAddress: :{ports['ice']}
webrtcIPsFromInterfaces: yes
srt: no
api: no
playback: no
paths:
  all_others:
""")
    return cfg, ports


def wait_http_ok(url, timeout=12):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.2)
    return False


def wait_port(port, timeout=8):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def kill_group(proc):
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


def run_lane(idx, profile, schemes, reps, duration, out_root):
    lane = setup_lane(idx, profile)
    cfg, ports = write_mtx_config(idx, profile)
    mtx_log = open(os.path.join(WORK, f"mtx_lane{idx}.log"), "w")
    mtx = subprocess.Popen([MEDIAMTX, cfg], stdout=mtx_log, stderr=subprocess.STDOUT,
                           start_new_session=True)
    if not wait_port(ports["hls"]):
        mtx_log.close()
        raise RuntimeError(f"mediamtx did not start on lane {idx}")
    res = []
    try:
        for scheme in schemes:
            for rep in range(1, reps + 1):
                tag = f"t{scheme}_{rep}"
                out_dir = os.path.join(out_root, profile, scheme, f"r{rep}")
                os.makedirs(out_dir, exist_ok=True)
                path = f"live/{tag}"
                pub_log = open(os.path.join(out_dir, "pub.log"), "w")
                pub = subprocess.Popen(
                    [sys.executable, PUB, "--h264", H264,
                     "--rtmp", f"rtmp://127.0.0.1:{ports['rtmp']}/{path}",
                     "--duration", str(duration + 25)],
                    stdout=pub_log, stderr=subprocess.STDOUT, start_new_session=True)
                time.sleep(PUB_WAIT)
                frames_csv = os.path.join(out_dir, "frames.csv")
                if scheme == "hls":
                    url = f"http://{lane['srv']}:{ports['hls']}/{path}/index.m3u8"
                    wait_http_ok(url, timeout=10)
                    ccmd = ns_exec(lane, [PY_RTC, HLS_CLIENT,
                                          "--url", url, "--duration", str(duration), "--out", frames_csv])
                else:
                    url = f"http://{lane['srv']}:{ports['webrtc']}/{path}/whep"
                    ccmd = ns_exec(lane, [PY_RTC, WEBRTC_CLIENT,
                                          "--url", url, "--duration", str(duration), "--out", frames_csv])
                cli_log_path = os.path.join(out_dir, "client.log")
                with open(cli_log_path, "w") as cl:
                    try:
                        subprocess.run(ccmd, stdout=cl, stderr=subprocess.STDOUT,
                                       timeout=duration + 30)
                    except subprocess.TimeoutExpired:
                        cl.write("\n[runner] client timeout\n")
                kill_group(pub)
                pub_log.close()
                time.sleep(1.0)
                n = 0
                if os.path.exists(frames_csv):
                    with open(frames_csv) as f:
                        n = max(0, sum(1 for _ in f) - 1)
                res.append((profile, scheme, rep, n))
                print(f"[{profile}] {scheme} r{rep}: frames={n}", flush=True)
    finally:
        kill_group(mtx)
        mtx_log.close()
        teardown_lane(lane)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profiles", default="loss10,loss20,bw1")
    ap.add_argument("--schemes", default="hls,webrtc")
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--duration", type=float, default=12.0)
    ap.add_argument("--out", default="/root/hlsrtc/results_e2e")
    ap.add_argument("--parallel", type=int, default=3)
    args = ap.parse_args()
    profiles = args.profiles.split(",")
    schemes = args.schemes.split(",")
    os.makedirs(args.out, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as ex:
        futs = [ex.submit(run_lane, i, p, schemes, args.reps, args.duration, args.out)
                for i, p in enumerate(profiles)]
        for f in futs:
            f.result()


if __name__ == "__main__":
    main()
