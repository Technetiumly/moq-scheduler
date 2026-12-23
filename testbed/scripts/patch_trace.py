#!/usr/bin/env python3
"""Patch moq-net to emit optional per-group JSONL trace.

Run inside WSL: python3 /mnt/d/.../scripts/patch_trace.py
Idempotent: re-running does not duplicate edits.
"""
import pathlib

ROOT = pathlib.Path("/root/moq-src")
NET = ROOT / "rs/moq-net/src"

TRACE_RS = r'''//! Optional per-group trace for scheduling experiments.
//!
//! Enable with `MOQ_TRACE_FILE=/path/to/trace.jsonl`. Each finished or dropped group
//! appends one JSON line: timestamp, action, track, group id, priority, subscription id,
//! and a drop reason. Disabled when the variable is unset.

use std::fs::OpenOptions;
use std::io::Write;
use std::sync::{Mutex, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

static FILE: OnceLock<Option<Mutex<std::fs::File>>> = OnceLock::new();

fn file() -> Option<&'static Mutex<std::fs::File>> {
	FILE.get_or_init(|| {
		let path = std::env::var_os("MOQ_TRACE_FILE")?;
		let file = OpenOptions::new().create(true).append(true).open(path).ok()?;
		Some(Mutex::new(file))
	})
	.as_ref()
}

fn escape(value: &str) -> String {
	value.replace('\\', "\\\\").replace('"', "\\\"")
}

pub(crate) fn group(action: &str, track: &str, key: u64, priority: i8, sub: u64, reason: &str) {
	let Some(file) = file() else {
		return;
	};
	let ts_us = SystemTime::now()
		.duration_since(UNIX_EPOCH)
		.map(|d| d.as_micros())
		.unwrap_or(0);
	let track = escape(track);
	let reason = escape(reason);
	let line = format!(
		"{{\"ts_us\":{ts_us},\"action\":\"{action}\",\"track\":\"{track}\",\"group_id\":{key},\"priority\":{priority},\"sub\":{sub},\"reason\":\"{reason}\"}}\n"
	);
	if let Ok(mut file) = file.lock() {
		let _ = file.write_all(line.as_bytes());
		let _ = file.flush();
	}
}
'''


def patch_lib():
    lib = NET / "lib.rs"
    s = lib.read_text()
    if "mod trace;" in s:
        print("lib.rs: already patched")
        return
    anchor = "mod tail;\n"
    assert s.count(anchor) == 1, f"anchor count {s.count(anchor)}"
    lib.write_text(s.replace(anchor, anchor + "mod trace;\n"))
    print("lib.rs: patched")


def patch_publisher():
    pub = NET / "lite/publisher.rs"
    s = pub.read_text()
    changed = False

    if "track_name: Arc<str>," not in s:
        anchor = "struct GroupContext {\n\tid: u64,\n"
        assert s.count(anchor) == 1, f"GroupContext anchor {s.count(anchor)}"
        s = s.replace(anchor, anchor + "\ttrack_name: Arc<str>,\n")
        changed = True

    if "track_name: self.track_name.clone()," not in s:
        anchor = "GroupContext {\n\t\t\tid: self.id,\n"
        assert s.count(anchor) == 1, f"group_context anchor {s.count(anchor)}"
        s = s.replace(anchor, anchor + "\t\t\ttrack_name: self.track_name.clone(),\n")
        changed = True

    if 'crate::trace::group("drop"' not in s:
        anchor = "\t\tself.ctx.outcomes.dropped.lock().unwrap().push((span, failed));\n"
        assert s.count(anchor) == 1, f"drop anchor {s.count(anchor)}"
        ins = (
            "\t\tlet trace_reason = match &failed {\n"
            "\t\t\tGroupDrop::Verdict(Hole::Skip) => \"skip\",\n"
            "\t\t\tGroupDrop::Verdict(Hole::Drop) => \"drop\",\n"
            "\t\t\tGroupDrop::Verdict(Hole::Old { max_age: Some(_), .. }) => \"stale\",\n"
            "\t\t\tGroupDrop::Verdict(Hole::Old { max_age: None, .. }) => \"superseded\",\n"
            "\t\t\tGroupDrop::Unjudged(_) => \"stale_unjudged\",\n"
            "\t\t};\n"
            "\t\tcrate::trace::group(\"drop\", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, trace_reason);\n"
        )
        s = s.replace(anchor, ins + anchor)
        changed = True

    if 'crate::trace::group("forward"' not in s:
        needle = "// The buffer drained before the final frame resolved, so the\n"
        assert s.count(needle) == 1, f"forward anchor {s.count(needle)}"
        idx = s.index(needle)
        line_start = s.rfind("\n", 0, idx) + 1
        indent = s[line_start:idx]
        ins = (
            indent
            + 'crate::trace::group("forward", &self.ctx.track_name, self.key, self.policy.priority, self.ctx.id, "");\n'
        )
        s = s[:line_start] + ins + s[line_start:]
        changed = True

    if changed:
        pub.write_text(s)
        print("publisher.rs: patched")
    else:
        print("publisher.rs: already patched")


def main():
    trace = NET / "trace.rs"
    if trace.exists():
        print("trace.rs: exists")
    else:
        trace.write_text(TRACE_RS)
        print("trace.rs: created")
    patch_lib()
    patch_publisher()


if __name__ == "__main__":
    main()
