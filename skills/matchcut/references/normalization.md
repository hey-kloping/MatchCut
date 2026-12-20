# Prepare an SDR working copy

Use the cleanest approved master. When [the restoration preflight](super-resolution.md)
already passes, go straight to restoration. For another edit, the renderer and frame
extractor read 10-bit SDR directly. They convert to 8-bit RGB for compositing.
Reopen the original timeline if you need to retain greater precision.

## Choose a target rate

Inspect the picture and sound first. Run commands from the skill directory. Use
Python 3.10+, the base requirements, FFmpeg with libx264 and AAC, and ffprobe.

```sh
ffprobe -v error -show_streams -show_format -of json input.mov
python scripts/normalize.py input.mov --fps 30000/1001 --out work/ready.mp4
python scripts/upscale.py work/ready.mp4 --out-dir work/4K --check
```

Choose the intended playback rate explicitly. For a constant-rate master, keep
its exact fraction. The climbing edits use `48000/1001`. For a variable-rate
source, pick the delivery rate after checking fast movement. The conversion can
drop or repeat frames to preserve elapsed time. Re-mark cut and mask indices
on the working copy. If the original timestamps must be identical, stay in a
timestamp-aware editor.

## What changes

- Use one progressive YUV video angle. FFmpeg applies quarter-turn rotation.
  Display aspect ratio includes pixel shape. The picture fits inside 1080×1920
  for portrait or 1920×1080 for landscape and square. Black padding fills the
  rest. Check the padding and any baked-in titles before restoration.
- The working copy is 8-bit limited-range BT.709 H.264. Full-range BT.709 is
  rescaled. When tags are missing, confirm the source is BT.709 and any
  unknown range is limited before adding `--assume-bt709`. The flag cannot
  override conflicting tags. For HDR, Dolby Vision, wide gamut or a different
  color space, first make a color-managed BT.709 SDR export. Review tone
  mapping, especially skin, bright skies and flash frames. Never relabel HDR.
- A single soundtrack becomes 48 kHz stereo AAC. With several tracks, choose
  `--audio-index 0` for the first, `--audio-index 1` for the second, or
  `--mute` for a silent output. Sound follows the first picture's timestamp.
  Leading silence, trimming and end padding align the audio with the new cut.
  Listen for sync at the first and last impacts.
- Source metadata and chapter copying are disabled. Inspect visible details
  and run ffprobe again before sharing. The tool stages files beside the
  destination, checks frame timing with the restoration preflight, decodes
  the result and publishes via an exclusive hard link. Use a fresh output
  path on a filesystem that supports hard links.

## Restore the approved copy

After installing the optional dependencies and checking the weights as described
in [Super-resolution](super-resolution.md), generate and verify the separate master.

```sh
python scripts/upscale.py work/ready.mp4 --out-dir work/4K --weights weights
python scripts/sr_audit.py work/ready.mp4 work/4K/ready-4K.mp4
```

The audit compares the restored file with the normalized working copy.
Review the working copy against the original yourself before committing to 4K.
