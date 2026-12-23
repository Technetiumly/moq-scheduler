# media/

Test video sources, mounted read-only at `/media` inside the container.

Suggested files:

- `source.h264`: raw H.264 bitstream (convenient for frame-level I/P/B parsing)
- `source.mp4`: optional container version

1080p at 30 fps is sufficient; 2-8 Mbps corresponds to the rate profiles in the impairment matrix.

## Real 1080p test sequences

The real-sequence 1080p experiments use the NTIA/ITS HDTV sequences **Aspen** and
**RedKayak** (1920x1080, 30 fps, 570 frames/19 s), available from the Xiph.org DERF
collection at `https://media.xiph.org/video/derf/`. They are research-use sequences:
keep `DERF_NTIA_HDTV_Readme.txt` with any copied or derived work and acknowledge
NTIA/ITS ownership. The study converts the 4:2:2 YUV originals to yuv420p and encodes
them with libx264 CBR at 2/4/8 Mbps (GOP=30, no B-frames, `aud=1`).

## 640x360 main clip

The main 640x360 experiment clip is a real sequence: NTIA/ITS HDTV **Aspen**
downscaled to 640x360 (30 fps, 570 frames/19 s, yuv420p, libx264 CBR 2 Mbps,
GOP=30, no B-frames, `aud=1`). The same research-use terms apply; see
`DERF_NTIA_HDTV_Readme.txt`.
