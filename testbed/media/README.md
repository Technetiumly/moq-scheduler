# media/

Test video sources, mounted read-only at `/media` inside the container.

Suggested files:

- `source.h264`: raw H.264 bitstream (convenient for frame-level I/P/B parsing)
- `source.mp4`: optional container version

1080p at 30 fps is sufficient; 2-8 Mbps corresponds to the rate profiles in the impairment matrix.
