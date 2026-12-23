#!/usr/bin/env python3
"""Add an opt-in adaptive frame-budget scheduler (E1 prototype) to moq-net.

Env:
  MOQNET_SCHED=budget      enable (default off => FIFO behavior)
  MOQNET_TRACK_BPS=<bps>  nominal track bitrate (default 2_000_000)
  MOQNET_GOP=<frames>     nominal GOP frames (default 30)

Trace gains: frames, rate_bps.
"""
import pathlib

ROOT = pathlib.Path("/root/moq-src")
NET = ROOT / "rs/moq-net/src"
TRACE = NET / "trace.rs"
LIB = NET / "lib.rs"
BOXED = NET / "transport/boxed.rs"
PUB = NET / "lite/publisher.rs"
SCHED = NET / "sched.rs"

SCHED_RS = r'''//! Experimental relay-side adaptive frame budget (E1 prototype).
//!
//! Enabled by `MOQNET_SCHED=budget`. The estimated send rate comes from the QUIC
//! congestion controller; a nominal track bitrate is configured via `MOQNET_TRACK_BPS`
//! (default 2 Mbps) and a GOP via `MOQNET_GOP` (default 30). Each group is truncated to
//! `max(1, round(gop * ewma_rate / track_bps))` frames, always keeping the first frame
//! (the keyframe of a hang group).

use std::sync::{Mutex, OnceLock};

use crate::bandwidth::Rate;

struct State {
	ewma: f64,
	init: bool,
}

static STATE: OnceLock<Option<Mutex<State>>> = OnceLock::new();

fn state() -> Option<&'static Mutex<State>> {
	STATE
		.get_or_init(|| {
			let mode = std::env::var("MOQNET_SCHED").ok()?;
			if mode != "budget" {
				return None;
			}
			Some(Mutex::new(State { ewma: 0.0, init: false }))
		})
		.as_ref()
}

fn env_u64(name: &str, default: u64) -> u64 {
	std::env::var(name).ok().and_then(|v| v.parse().ok()).unwrap_or(default)
}

/// Read the session's estimated send rate from the transport metrics.
pub(crate) fn est_send_rate(session: &crate::driver::Transport) -> Option<Rate> {
	use crate::transport::Metrics as _;
	session.metrics().estimated_send_rate()
}

/// The absolute frame index at which to stop the group, or `None` to serve it whole.
pub(crate) fn frame_limit(rate: Option<Rate>, frame_start: u64) -> Option<u64> {
	let state = state()?;
	let est = rate?.as_bps();
	if est == 0 {
		return None;
	}
	let track = env_u64("MOQNET_TRACK_BPS", 2_000_000).max(1);
	let gop = env_u64("MOQNET_GOP", 30).max(1);
	let raw = (est as f64 / track as f64).clamp(0.0, 1.0);
	let mut state = state.lock().ok()?;
	let frac = if state.init {
		state.ewma = 0.5 * raw + 0.5 * state.ewma;
		state.ewma
	} else {
		state.init = true;
		state.ewma = raw;
		raw
	};
	if frac >= 0.95 {
		return None;
	}
	let keep = ((gop as f64) * frac).round().max(1.0) as u64;
	Some(frame_start.saturating_add(keep))
}
'''


def patch_sched():
    if SCHED.exists():
        print("sched.rs: exists")
    else:
        SCHED.write_text(SCHED_RS)
        print("sched.rs: created")


def patch_lib():
    s = LIB.read_text()
    if "mod sched;" in s:
        print("lib.rs: already patched")
        return
    anchor = "mod trace;\n"
    assert s.count(anchor) == 1
    LIB.write_text(s.replace(anchor, anchor + "mod sched;\n"))
    print("lib.rs: patched")


def patch_boxed():
    s = BOXED.read_text()
    if "pub(crate) fn metrics(&self) -> Metrics" in s:
        print("boxed.rs: already patched")
        return
    anchor = "impl Session {\n\tpub(crate) fn new<S: poll::Boxable>"
    assert s.count(anchor) == 1, f"boxed anchor {s.count(anchor)}"
    ins = (
        "impl Session {\n"
        "\t/// A snapshot of the transport's metrics (RTT, estimated send rate, losses).\n"
        "\tpub(crate) fn metrics(&self) -> Metrics {\n"
        "\t\tself.inner.session.metrics()\n"
        "\t}\n\n"
        "\tpub(crate) fn new<S: poll::Boxable>"
    )
    BOXED.write_text(s.replace(anchor, ins))
    print("boxed.rs: patched")


def patch_trace():
    s = TRACE.read_text()
    changed = False
    if "rate_bps: u64," not in s:
        anchor = "\tdwell_us: u64,\n"
        assert s.count(anchor) == 1, s.count(anchor)
        s = s.replace(anchor, anchor + "\tframes: u64,\n\trate_bps: u64,\n")
        changed = True
    old = r'\"dwell_us\":{dwell_us},\"action\"'
    new = r'\"dwell_us\":{dwell_us},\"frames\":{frames},\"rate_bps\":{rate_bps},\"action\"'
    if old in s:
        s = s.replace(old, new)
        changed = True
    if changed:
        TRACE.write_text(s)
        print("trace.rs: patched")
    else:
        print("trace.rs: already patched")


def patch_publisher():
    s = PUB.read_text()
    changed = False

    if "session: Transport," not in s.split("struct GroupContext {", 1)[1].split("}", 1)[0]:
        anchor = "struct GroupContext {\n\tid: u64,\n\ttrack_name: Arc<str>,\n"
        assert s.count(anchor) == 1, s.count(anchor)
        s = s.replace(anchor, anchor + "\tsession: Transport,\n")
        changed = True

    if "session: self.session.clone()," not in s:
        anchor = "GroupContext {\n\t\t\tid: self.id,\n\t\t\ttrack_name: self.track_name.clone(),\n"
        assert s.count(anchor) == 1, s.count(anchor)
        s = s.replace(anchor, anchor + "\t\t\tsession: self.session.clone(),\n")
        changed = True

    if "frame_limit: Option<u64>," not in s:
        anchor = "\tstarted_us: u64,\n"
        assert s.count(anchor) == 1, s.count(anchor)
        s = s.replace(anchor, anchor + "\tframe_limit: Option<u64>,\n\test_bps: u64,\n")
        changed = True

    if "crate::sched::frame_limit" not in s:
        anchor = "\t\tlet policy = ctx.steer_seen.whole();\n\t\tSelf {\n"
        assert s.count(anchor) == 1, s.count(anchor)
        ins = (
            "\t\tlet policy = ctx.steer_seen.whole();\n"
            "\t\tlet rate = crate::sched::est_send_rate(&ctx.session);\n"
            "\t\tlet est_bps = rate.map(|r| r.as_bps()).unwrap_or(0);\n"
            "\t\tlet frame_limit = crate::sched::frame_limit(rate, frame_start);\n"
            "\t\tSelf {\n"
        )
        s = s.replace(anchor, ins)
        changed = True

    if "\t\t\tframe_limit,\n" not in s:
        anchor = "\t\t\tstarted_us: crate::trace::now_us(),\n"
        assert s.count(anchor) == 1, s.count(anchor)
        s = s.replace(anchor, anchor + "\t\t\tframe_limit,\n\t\t\test_bps,\n")
        changed = True

    if "if let Some(limit) = self.frame_limit" not in s:
        anchor = "\t\t\t\t\tlet outcome = 'serve: {\n"
        assert s.count(anchor) == 1, s.count(anchor)
        ins = (
            "\t\t\t\t\tlet outcome = 'serve: {\n"
            "\t\t\t\t\t\tif let Some(limit) = self.frame_limit\n"
            "\t\t\t\t\t\t\t&& self.group.index() >= limit\n"
            "\t\t\t\t\t\t{\n"
            "\t\t\t\t\t\t\tbreak 'serve Ok(());\n"
            "\t\t\t\t\t\t}\n"
        )
        s = s.replace(anchor, ins)
        changed = True

    old_fwd = 'crate::trace::group("forward", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, "", crate::trace::now_us().saturating_sub(self.started_us));'
    new_fwd = 'crate::trace::group("forward", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, "", crate::trace::now_us().saturating_sub(self.started_us), self.group.index(), self.est_bps);'
    if old_fwd in s:
        s = s.replace(old_fwd, new_fwd)
        changed = True

    old_drop = 'crate::trace::group("drop", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, trace_reason, crate::trace::now_us().saturating_sub(self.started_us));'
    new_drop = 'crate::trace::group("drop", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, trace_reason, crate::trace::now_us().saturating_sub(self.started_us), self.group.index(), self.est_bps);'
    if old_drop in s:
        s = s.replace(old_drop, new_drop)
        changed = True

    if changed:
        PUB.write_text(s)
        print("publisher.rs: patched")
    else:
        print("publisher.rs: already patched")


if __name__ == "__main__":
    patch_sched()
    patch_lib()
    patch_boxed()
    patch_trace()
    patch_publisher()
