# Finish and verify a 4K master

[简体中文](zh-CN/super-resolution.md) · [Setup](../README.md)

When the cut is approved, start with the selected master and create a separate output for each input. Inspect any existing 4K master before applying more processing. For one soft crop, first try recovering pixels from the uncropped source.

## Choose strength on a short test

1. Log dimensions, rotation, sample aspect ratio, exact frame rate, time base, frame count, color, sound and previous restoration for each file. Verify prior work from records. Mark the actual frame where the live action enters the montage.
2. Test consecutive frames in each kind of shot. At the same coordinates and times compare plain enlargement, full-frame reconstruction and local detail enhancement. Look at gripping hands and wall texture, airborne movement, motion blur, speed labels, scan lines, hard mask edges, eyes and shadows. Check crops at 100% and then play at normal speed for flicker. Reduce denoising or remove local enhancement if texture looks excessive.
3. For mixed live action and rapid cuts, use Real-ESRGAN General with weak-denoise weights over the frame. Add x2plus only for a trackable local detail. Isolate adjacent shots and preserve framing, speed and audio. Leave frame interpolation and face reconstruction off. Test in a temporary directory. Use the approved master for the full render once the test passes.

## Check inputs and install

The 2× exporter takes finished MP4 or MOV files at **1080×1920 or 1920×1080**. Use upright, square-pixel, progressive, 8-bit YUV420p with left chroma siting and limited-range BT.709 SDR. Supply one constant-rate video stream starting at time zero, with at most one AAC stream also starting at zero. Output is 2160×3840 or 3840×2160 in the same orientation. Preserve the frame rate fraction. Keep `48000/1001` exact.

- If only the matrix or range tag is missing, confirm the source before adding `--assume-bt709`. Relabeling cannot convert HDR or full range. For rotation, non-square pixels, variable frame rates or multiple audio tracks, review [working-copy normalization](normalization.md). It resamples and encodes a separate file. Recheck the cut and use a timestamp-aware workflow if exact original timestamps must survive. Doubling 720p only reaches 1440p.
- Run commands from the skill root with project paths for media. Preflight and audit require the base environment plus FFmpeg and ffprobe. For inference, prefer an existing `.venv-sr/bin/python` in the skill directory or a Python with PyTorch, NumPy, Pillow and OpenCV. An isolated environment keeps the basic editor lightweight.

```sh
python3 -m venv .venv-sr
. .venv-sr/bin/activate
python -m pip install -r requirements-sr.txt
```

Get the weights from the [Real-ESRGAN model list](https://github.com/xinntao/Real-ESRGAN/blob/master/docs/model_zoo.md) and follow upstream terms. Keep the original names in one folder. Priority is `--weights DIR`, then `MATCH_CUT_SR_WEIGHTS`, then `weights/` in the skill root. [The loader](../scripts/sr_models.py) checks SHA-256 before loading only the weights. Inference works offline.

- Full frame requires [realesr-general-wdn-x4v3.pth](https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-wdn-x4v3.pth) and [realesr-general-x4v3.pth](https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth).
- Local tracks also require [RealESRGAN_x2plus.pth](https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth). Keep weights, private footage, local paths and machine-specific libraries out of releases.

## Batch export

For `input/route.mp4` and `input/repaired.mp4`, save this optional plan as `plan.json`. Keys are basenames. Use zero-based frame numbers and input master pixel coordinates. The numbers illustrate the climbing workflow. Measure them again for your cut.

```json
{
  "route.mp4": {
    "film_at": 455,
    "cuts": [563, 755, 969],
    "roi": [
      [[851, 550, 438, 604], [863, 567, 490, 600], [875, 605, 795, 502], [887, 509, 484, 622]]
    ],
    "samples": [[245, 636, 871], [878, 548, 763]]
  },
  "repaired.mp4": {
    "restored": true,
    "film_at": 432,
    "samples": [[277, 492, 830], [815, 720, 316]]
  }
}
```

| Field | Meaning |
| --- | --- |
| `film_at` | First montage frame. Switch detail strength and clear temporal history. Omit for live-action strength throughout. Set 0 for an all-montage input. |
| `restored` | Mark an already restored master true to lower live-action and montage gains from 0.75 and 0.84 to 0.66 and 0.74. |
| `cuts` | First frame of each additional hard cut. Include similar-brightness cuts to prevent history crossing the edit. |
| `roi` | Each track contains `[frame, center x, center y, scale]` keys. Estimate scale from subject width. Interpolation is linear with endpoints included. Keep all frames increasing and use only one region at a time. Split at occlusions, major viewpoint changes and cuts. Omit for general reconstruction only. |
| `samples` | Each `[frame, center x, center y]` requests a same-frame crop. Left shows Lanczos 2× on the input. Right shows the encoded master at native size. |

```sh
python scripts/upscale.py input/*.mp4 --out-dir output/4K --plan plan.json --check
python scripts/upscale.py input/*.mp4 --out-dir output/4K --plan plan.json --weights weights
```

The first command checks presentation times, streams, duplicate destinations, the plan and any supplied weights without writing files. It leaves GPU and hardware encoder availability untested. The second command renders. Omit `--plan plan.json` for defaults without marked sections or crop comparisons. Unlisted inputs use defaults.

- Device order is CUDA, MPS, then CPU. On Apple silicon try `--device mps --encoder hevc_videotoolbox`. The default `libx265` build needs 10-bit support. CPU uses FP32. Time a short test first. If a full frame exceeds memory, use a larger device or implement overlapping tiles with feathered edges separately and inspect the seams.
- `--allow-small` permits smaller development inputs with a `-2x` suffix. Full 1080p inputs get `-4K`. Every file is verified separately before saving the MP4, report and optional crops under the output directory and `qc/`. Use a filesystem supporting hard links. Existing names stop the run. For retries, select the unfinished inputs and trim the plan accordingly or use another output directory.

## How restoration works

- [Model inference](../scripts/sr_models.py) blends parameters from 84% weak-denoise and 16% general weights. `--denoise` controls the latter. Group the 4× network's final layer by RGB and subpixel phase. Average adjacent 2×2 groups of weights and biases before a 2× pixel shuffle. This gives the linear area average before clamping without allocating a full 8K intermediate frame.
- The local pass samples the same input at up to 640×448 pixels. Align the top-left corner to even coordinates to preserve subpixel phase while tracking. Reflect-pad the full frame by 16 pixels and the local patch by 20. Blend x2plus through an ellipse, window-edge feather and about five frames at each end, peaking at 0.77. Shorten the track, add keys or disable it if faces drift or boundaries distort.
- [Detail stabilization](../scripts/sr_frame.py) subtracts bicubic source luma from network luma and suppresses 86% of the low-frequency difference using an 11×11 Gaussian with σ = 2.3. Smooth only the residual detail. Reset history on first frame, explicit cuts and mean absolute source luma changes above 9. Reduce history elsewhere with local motion and detail disagreement. Soft-limit high-contrast edges and keep chroma close to the source. Blending whole subject frames can produce ghosts.
- [Export](../scripts/upscale.py) retains CPU input buffers until device synchronization. Check each frame for non-finite values, row errors and local deviations, allowing up to four inference attempts. Check chroma rows before encoding. Set limited-range BT.709 on both sides. Encode 10-bit HEVC Main 10 tagged `hvc1` at hardware quality 72 or software CRF 14. Reuse the movie timescale (`mvhd`) and video track timescale to avoid rerounding the last copied AAC packet. Preserve all repeated presentation frames. A 10-bit container helps retain computed detail. It cannot recover lost camera information.

## Verify and troubleshoot

```sh
python scripts/sr_audit.py input/route.mp4 output/4K/route-4K.mp4
```

[The audit](../scripts/sr_audit.py) also runs after export. It compares video packet presentation times and durations in display order, plus SHA-256 hashes for audio packets. It fully decodes both files and compares matching Y, Cb and Cr proxy planes on every frame. It stops if any channel's mean absolute error reaches 1.9, absolute mean bias reaches 1.5 or absolute row bias exceeds 2.5 for luma or 2.0 for chroma. These thresholds in 8-bit code values flag deviations. They cannot verify the authenticity of reconstructed texture.

- For a darker image or shifted skin tones, check the matrix, range and chroma location, especially on raw frames entering the encoder.
- Local bands can occupy just a few rows. A test render showed a color fault on frame 36 that a full-frame average missed. Compare the flagged row with nearby frames and intentional scan bands. Check buffer lifetime, recompute from the source and verify again.
- For motion checks, play continuously. Decode side-by-side comparisons from before the target and select by exact PTS to avoid jumping ahead in an open GOP. Inspect text, hair, mask edges and both sides of landings.
- Keep each revision separate. Compare whole-file hashes after copying across directories. The exporter disables automatic copying of input metadata, track tags and chapters. Before sharing, inspect container and track metadata and remove personal information from public copies.
