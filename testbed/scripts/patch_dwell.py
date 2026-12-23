#!/usr/bin/env python3
"""Add dwell_us to the trace: time from GroupServe::new to forward/drop."""
import pathlib

ROOT = pathlib.Path("/root/moq-src")
NET = ROOT / "rs/moq-net/src"
TRACE = NET / "trace.rs"
PUB = NET / "lite/publisher.rs"


def patch_trace():
    s = TRACE.read_text()
    changed = False

    if "pub(crate) fn now_us" not in s:
        anchor = "pub(crate) fn group("
        i = s.index(anchor)
        ins = (
            "pub(crate) fn now_us() -> u64 {\n"
            "\tSystemTime::now()\n"
            "\t\t.duration_since(UNIX_EPOCH)\n"
            "\t\t.map(|d| d.as_micros() as u64)\n"
            "\t\t.unwrap_or(0)\n"
            "}\n\n"
        )
        s = s[:i] + ins + s[i:]
        changed = True

    if "pub(crate) fn group(action: &str, track: &str, key: u64, priority: i8, sub: u64, reason: &str) {" in s:
        s = s.replace(
            "pub(crate) fn group(action: &str, track: &str, key: u64, priority: i8, sub: u64, reason: &str) {",
            "pub(crate) fn group(\n\taction: &str,\n\ttrack: &str,\n\tkey: u64,\n\tpriority: i8,\n\tsub: u64,\n\treason: &str,\n\tdwell_us: u64,\n) {",
        )
        changed = True

    if '"dwell_us"' not in s:
        old = r'"{{' + r'\"ts_us\":{ts_us},\"action\":\"{action}\",'
        new = r'"{{' + r'\"ts_us\":{ts_us},\"dwell_us\":{dwell_us},\"action\":\"{action}\",'
        assert old in s, "trace format anchor missing"
        s = s.replace(old, new)
        changed = True

    if changed:
        TRACE.write_text(s)
        print("trace.rs patched")
    else:
        print("trace.rs already patched")


def patch_publisher():
    s = PUB.read_text()
    changed = False

    if "started_us: u64," not in s:
        anchor = "struct GroupServe {\n"
        assert s.count(anchor) == 1, s.count(anchor)
        s = s.replace(anchor, anchor + "\tstarted_us: u64,\n")
        changed = True

    if "started_us: crate::trace::now_us()," not in s:
        anchor = "\t\tSelf {\n\t\t\tctx,\n"
        assert s.count(anchor) == 1, s.count(anchor)
        s = s.replace(anchor, anchor + "\t\t\tstarted_us: crate::trace::now_us(),\n")
        changed = True

    old_fwd = 'crate::trace::group("forward", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, "");'
    new_fwd = 'crate::trace::group("forward", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, "", crate::trace::now_us().saturating_sub(self.started_us));'
    if old_fwd in s:
        s = s.replace(old_fwd, new_fwd)
        changed = True

    old_drop = 'crate::trace::group("drop", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, trace_reason);'
    new_drop = 'crate::trace::group("drop", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, trace_reason, crate::trace::now_us().saturating_sub(self.started_us));'
    if old_drop in s:
        s = s.replace(old_drop, new_drop)
        changed = True

    if changed:
        PUB.write_text(s)
        print("publisher.rs patched")
    else:
        print("publisher.rs already patched")


if __name__ == "__main__":
    patch_trace()
    patch_publisher()
