#!/usr/bin/env python3
"""Add MOQNET_SCHED=deadline: cut a group's serve time at a wall-clock deadline."""
import pathlib

ROOT = pathlib.Path("/root/moq-src")
NET = ROOT / "rs/moq-net/src"
SCHED = NET / "sched.rs"
PUB = NET / "lite/publisher.rs"


def patch_sched():
    s = SCHED.read_text()
    if "deadline_ms" in s:
        print("sched.rs: already patched")
        return
    ins = r'''
/// The serving deadline in ms when `MOQNET_SCHED=deadline`, or `None`.
pub(crate) fn deadline_ms() -> Option<u64> {
	let mode = std::env::var("MOQNET_SCHED").ok()?;
	if mode != "deadline" {
		return None;
	}
	Some(env_u64("MOQNET_DEADLINE_MS", 1200))
}
'''
    s = s.rstrip() + "\n" + ins
    SCHED.write_text(s)
    print("sched.rs: patched")


def patch_publisher():
    s = PUB.read_text()
    changed = False

    if "deadline_us: Option<u64>," not in s:
        anchor = "\tframe_limit: Option<u64>,\n"
        assert s.count(anchor) == 1, s.count(anchor)
        s = s.replace(anchor, anchor + "\tdeadline_us: Option<u64>,\n\tdeadline_hit: bool,\n")
        changed = True

    if "crate::sched::deadline_ms" not in s:
        anchor = "\t\tlet frame_limit = crate::sched::frame_limit(rate, frame_start);\n"
        assert s.count(anchor) == 1, s.count(anchor)
        ins = (
            "\t\tlet frame_limit = crate::sched::frame_limit(rate, frame_start);\n"
            "\t\tlet deadline_us = crate::sched::deadline_ms()\n"
            "\t\t\t.map(|ms| crate::trace::now_us().saturating_add(ms.saturating_mul(1000)));\n"
        )
        s = s.replace(anchor, ins)
        changed = True

    if "\t\t\tdeadline_us,\n" not in s:
        anchor = "\t\t\tframe_limit,\n"
        assert s.count(anchor) == 1, s.count(anchor)
        s = s.replace(anchor, anchor + "\t\t\tdeadline_us,\n\t\t\tdeadline_hit: false,\n")
        changed = True

    if "self.deadline_hit = true" not in s:
        anchor = "\t\t\t\t\t\tif let Some(limit) = self.frame_limit\n\t\t\t\t\t\t\t&& self.group.index() >= limit\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\tbreak 'serve Ok(());\n\t\t\t\t\t\t}\n"
        assert s.count(anchor) == 1, s.count(anchor)
        ins = anchor + (
            "\t\t\t\t\t\tif let Some(deadline) = self.deadline_us\n"
            "\t\t\t\t\t\t\t&& !self.deadline_hit\n"
            "\t\t\t\t\t\t\t&& crate::trace::now_us() >= deadline\n"
            "\t\t\t\t\t\t{\n"
            "\t\t\t\t\t\t\tself.deadline_hit = true;\n"
            "\t\t\t\t\t\t\tbreak 'serve Ok(());\n"
            "\t\t\t\t\t\t}\n"
        )
        s = s.replace(anchor, ins)
        changed = True

    old_fwd = 'crate::trace::group("forward", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, "",'
    new_fwd = 'crate::trace::group("forward", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, if self.deadline_hit { "deadline" } else { "" },'
    if old_fwd in s:
        s = s.replace(old_fwd, new_fwd)
        changed = True

    if changed:
        PUB.write_text(s)
        print("publisher.rs: patched")
    else:
        print("publisher.rs: already patched")


if __name__ == "__main__":
    patch_sched()
    patch_publisher()
