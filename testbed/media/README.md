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

## Reproducing the clips

`testbed/scripts/make_test_media.py` regenerates the H.264 clips and their raw
gray references (decoded from the encoded H.264) from the DERF 4:2:2 Y4M originals:

```bash
# aspen: aspen_640x360_2M.h264/.gray + aspen_1080p_{2,4,8}M.h264/.gray
python3 testbed/scripts/make_test_media.py --seq aspen --out media_new --download
# redkayak: redkayak_640x360_2M.h264/.gray + redkayak_1080p_{2,4,8}M.h264/.gray
python3 testbed/scripts/make_test_media.py --seq redkayak --out media_new --download
```

The 640x360 clip is used as `test.h264` with reference `src.gray`; 1080p runs use
`<seq>_1080p_<rate>M.h264` with the matching `.gray` reference (set
`PSNR_WIDTH=1920 PSNR_HEIGHT=1080` and the sequence `PSNR_SRC_RAW`).
