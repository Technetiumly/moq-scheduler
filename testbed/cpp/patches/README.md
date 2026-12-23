# Relay Object-Priority/TTL Propagation Patches

These patches are used only for the relay-mode experiment. They make the
libquicr send path honor per-object `ObjectHeaders.priority` and allow the
LAPS relay to forward per-object TTL/priority instead of falling back to
handler-level defaults on every hop.

## Patches

| File | Target | Purpose |
| --- | --- | --- |
| `libquicr-sender-priority.patch` | libquicr (`publish_track_handler.cpp`) | Use per-object `priority` for the subgroup header and transport enqueue priority (needed by `kf_publisher`). |
| `libquicr-pinned-relay.patch` | LAPS-pinned libquicr (`publish_track_handler.{h,cpp}`) | Same priority propagation plus optional `ttl_ms`/`priority` arguments on `ForwardPublishedData` for pre-encoded continuation bytes. |
| `laps-relay-ttl-priority.patch` | LAPS (`src/subscribe_handler.cc`) | First objects (via `ObjectReceived`/`PublishObject`) and continuation objects (via `ForwardReceivedData`/`ForwardPublishedData`) carry a policy TTL derived from subgroup priority when `LAPS_RELAY_TTL_POLICY` is enabled: keyframes (`priority <= 10`) use 5000 ms, other objects use 2000 ms. |

## Usage

```bash
# inside libquicr checkout (sender)
patch -p1 < testbed/cpp/patches/libquicr-sender-priority.patch

# inside LAPS checkout (uses its dependencies/libquicr submodule)
patch -p1 -d dependencies/libquicr < testbed/cpp/patches/libquicr-pinned-relay.patch
patch -p1 < testbed/cpp/patches/laps-relay-ttl-priority.patch

# rebuild libquicr + kf_publisher, and LAPS relay
```

`run_relay_test.sh` sets `LAPS_RELAY_TTL_POLICY=1` automatically for non-fifo
modes and `0` for fifo, so the fifo baseline keeps the relay's default 5000 ms
TTL while keyframe mode applies the priority-derived TTL.

Note: this is an experimental relay-side mapping because MoQ draft-18 does not
carry a per-object TTL field on the wire. It demonstrates the benefit of
propagating object-level scheduling intent across a relay hop; a standards
track solution would carry/map TTL or priority explicitly.
