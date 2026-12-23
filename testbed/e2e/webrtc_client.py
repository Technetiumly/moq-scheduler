#!/usr/bin/env python3
"""Receive a WHEP WebRTC stream and measure per-frame latency from SEI tags."""
import argparse
import asyncio
import csv
import time

import httpx
from aiortc import RTCPeerConnection, RTCSessionDescription, RTCRtpReceiver
from av.sidedata.sidedata import Type

UUID = b"MOQ-E2E-LATENCY!"


def parse_latency_sei(frame):
    try:
        buf = bytes(frame.side_data[Type.SEI_UNREGISTERED])
    except Exception:
        return None
    if len(buf) < 16 + 16 + 8 or buf[:16] != UUID:
        return None
    try:
        ts_us = int(buf[16:32].decode("ascii"), 16)
        idx = int(buf[32:40].decode("ascii"), 16)
    except Exception:
        return None
    return ts_us, idx


async def main_async(args):
    pc = RTCPeerConnection()
    state = {"track": None, "done": asyncio.Event()}
    t0 = None

    @pc.on("track")
    def on_track(track):
        if track.kind == "video":
            state["track"] = track

    transceiver = pc.addTransceiver("video", direction="recvonly")
    caps = RTCRtpReceiver.getCapabilities("video")
    h264 = [c for c in caps.codecs if c.mimeType.lower() == "video/h264"]
    if h264:
        transceiver.setCodecPreferences(h264)

    offer = await pc.createOffer()
    await pc.setLocalDescription(offer)
    for _ in range(60):
        if pc.iceGatheringState == "complete":
            break
        await asyncio.sleep(0.05)

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            args.url,
            content=pc.localDescription.sdp,
            headers={"Content-Type": "application/sdp"},
        )
        if resp.status_code not in (200, 201):
            print("WHEP error", resp.status_code, resp.text[:300])
            await pc.close()
            return
        answer = resp.text

    await pc.setRemoteDescription(RTCSessionDescription(sdp=answer, type="answer"))

    f = open(args.out, "w", newline="")
    w = csv.writer(f)
    w.writerow(["recv_us", "sei_us", "latency_ms", "idx", "pts", "psnr"])
    n = 0
    miss = 0
    start = None
    while start is None or time.monotonic() - start < args.duration:
        track = state["track"]
        if track is None:
            await asyncio.sleep(0.05)
            continue
        try:
            frame = await asyncio.wait_for(track.recv(), timeout=2.0)
        except asyncio.TimeoutError:
            continue
        except Exception:
            break
        recv_us = time.time_ns() // 1000
        info = parse_latency_sei(frame)
        if info is None:
            miss += 1
            continue
        ts_us, idx = info
        lat = (recv_us - ts_us) / 1000.0
        if start is None:
            start = time.monotonic()
        w.writerow([recv_us, ts_us, f"{lat:.3f}", idx, frame.pts, ""])
        f.flush()
        if args.probe and n < 10:
            print("frame", n, "idx", idx, "lat_ms", round(lat, 1), "pts", frame.pts)
        n += 1
    f.close()
    await pc.close()
    print(f"[webrtc] frames={n} missing_sei={miss}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8889/live/test/whep")
    ap.add_argument("--duration", type=float, default=15.0)
    ap.add_argument("--out", default="webrtc_frames.csv")
    ap.add_argument("--probe", action="store_true")
    args = ap.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
