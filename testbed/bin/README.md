# bin/

Place compiled MoQ binaries here; the container mounts this directory read-only at
`/opt/moq/bin`:

- `moq-pub`: publisher (FFmpeg wrapper / H.264 streaming)
- `moq-relay`: relay
- `moq-sub`: subscriber
- `moq-shaper`: user-space UDP network shaper (from moq-dev/moq)
- `moq-cli`: publish/subscribe CLI (from moq-dev/moq, optional)

Build them from the selected implementation (e.g. moq-rs) and copy them here before running
`docker compose up`.
