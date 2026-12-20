# Local tools and edit plans

[简体中文](zh-CN/render.md) · [Setup](../README.md)

Use Python 3.10+, NumPy and Pillow from [requirements.txt](../requirements.txt) plus FFmpeg 5.1+ with libx264, AAC and ffprobe. Commands assume the skill root. In a project directory, point the script paths at the installed skill and keep all inputs, outputs and edit plans in your project. Give each revision a new name. Work on a few seconds to a few dozen seconds at a time.

## Inspect frames

```sh
python scripts/inspect_frames.py real.mov --start 7 --duration 2 --fps 6 --out overview.jpg
python scripts/inspect_frames.py real.mov --start 8.4 --duration 0.4 --fps 30 \
  --compare movie.mp4 --other-start 12.2 --out pairs.jpg
```

Each tile shows the requested sample time and, after the slash, the displayed source frame's time in seconds. Copy the second number to `start` with all six decimals. At 30 fps frame 13 starts at 0.433333 seconds. A value of 0.433 lands on the preceding frame. A/B mode pairs shots by relative time with A on the left. Variable frame rates may return the same frame twice. Sample coarsely to find the action, then recheck at the output rate. Measure landmarks on the upright original without player controls or thumbnail padding. Split large contact sheets into shorter windows.

## Fit the crop

For multiple candidates, [compare pose and motion](ranking.md) before refining the crop. Set the final framing of A. Find matching landmarks in B's upright source, such as an eye, planted hand and opposite shoulder. Normalize horizontal and vertical coordinates by the appropriate width and height. The top left is (0,0) and bottom right is (1,1). Supply at least two well-separated pairs. Each `--pair` takes A's output x and y followed by B's source x and y.

```sh
python scripts/align.py --size 1080 1920 --source-size 1920 1080 \
  --pair .5 .3 .5 .31 --pair .5 .6 .5 .56 --pair .34 .6 .4578125 .56
```

Merge `shot_fields` into B's shot. The fit uses translation and uniform scaling with full canvas coverage. Inspect `rms_px` and `errors_px` for the actual projected errors. Translation cannot solve parallax, perspective changes or a swinging limb. If `edge_clamped` is true, a frame edge constrained the crop. If `unconstrained_zoom` falls below 1, the ideal crop is wider than the available image. Try another source frame or adjust A. A `pixels_per_source_pixel` above 1 indicates enlargement. For `--flip` still provide the original landmarks. Check writing, handedness and key light before mirroring.

## Listen and compare

For a constant tempo, first confirm BPM and beat one by ear. Use [phrase.py](../scripts/phrase.py) to compute beat starts, subdivisions and the end of each group. Read [how to count a phrase](phrasing.md#count-the-phrase), then measure audio transients.

```sh
python scripts/rhythm.py track.wav --start 6.53 --duration 3 --fps 48000/1001 --out hits.json
python scripts/rhythm.py reference.mp4 --duration 9 --fps 30 --reference --out style.json
```

Each entry in `candidates` reports `time_s` and `frame` relative to the excerpt and `source_s` relative to the file. `band` identifies the low, middle or high range. `level` and `strength` are relative to this excerpt. For music starting at timeline frame M, add M to `frame`. Choose accents by ear and use differences between successive boundaries for shot lengths. A transient may be a syncopation. Peaks within about 40 ms can merge. Leave padding at both ends as the first and last 25 ms can miss peaks.

`--reference` adds `reference.cuts`, cuts per second, shot lengths in frames and their median. Positive `cut_minus_onset_frames` means the picture changes after the nearest candidate sound. Flashes, whip pans and moving comic panels can cause false positives. Similar backgrounds can conceal cuts. Verify on a contact sheet. Silent references still support visual analysis.

## Build the timeline

Save the UTF-8 JSON below as `edit.json`. Supply your own media and adjust the file paths and in-points. This short insert follows the climber's turn into the next shot and returns on the next live-action frame. Use a `real.mov` with location audio. For a standalone ending in the montage, remove the last live-action shot and its audio entry.

```json
{
  "size": [1080, 1920],
  "fps": "30",
  "shots": [
    {"file":"real.mov", "start":8.0, "frames":18, "label":"approach"},
    {"file":"movie.mp4", "start":12.4, "frames":15, "focus":[0.46,0.5], "zoom":[1.05,1.12]},
    {"file":"detail.jpg", "frames":4, "zoom":[1,1.08]},
    {"file":"movie.mp4", "start":16.5, "frames":17, "panel":{"file":"ink.png","rect":[0,0,1,0.24]}},
    {"file":"real.mov", "start":8.6, "frames":18, "wipe":{"kind":"diagonal","frames":2}}
  ],
  "audio": [
    {"file":"real.mov", "start":8, "at":0, "frames":18, "fade_out":0.025},
    {"file":"track.wav", "start":6.53, "at":18, "frames":36, "gain_db":-6, "fade_out":0.08},
    {"file":"real.mov", "start":8.5, "at":51, "frames":21, "fade_in":0.08}
  ]
}
```

### Timing and media

- `size` holds an even width and height. `fps` accepts an exact fraction. Frame numbering starts at zero. `start` is in source seconds and defaults to 0. `frames` is a positive count of output frames. Intervals include the start and exclude the end. Relative paths resolve from the JSON file. Check the provenance and paths of inputs.
- `shots` play in order. Videos default to real time. PNG, JPEG, WebP and BMP are stills. Too little footage causes an error. The compositor converts 10-bit SDR to 8-bit RGB. Tone-map HDR to SDR before editing. The tools use the first corresponding video or audio stream. For multiple cameras or embedded cover art, extract the desired stream first.
- For video shots, `speed` ranges from 1 to 16 and defaults to 1. Local output frame `i` samples source second `start + i × speed / fps`. `fast_forward: true` adds rolling scan bands and a numeric speed label. It requires `speed > 1` and defaults to off. The effect applies after the base shot, static panel and wipe, before independent layers. Audio and layers retain their own timing. See [protected footage and speed labels](phrasing.md#protect-real-time-motion).

### Framing and transitions

- `focus` and optional `end_focus` set normalized start and end points on the source. The point moves linearly. `anchor` sets its desired position on the output. Center is the default. Use coordinates after any `flip`. Shot `zoom` is a pair of start and end values from 1 to 16. At 1 the source just covers the canvas at its native proportions. Edges constrain the crop.
- Cuts are hard by default. Put `wipe` on the **incoming** shot. Use `diagonal` or `outside-in`. The latter accepts a normalized `center`. Choose 1–12 frames within the incoming shot length. Reserve `wipe.frames × outgoing speed / fps` extra source seconds in the previous shot. Both shots move during the overlap and the total duration stays fixed.
- `panel` center-crops a still into a normalized output rectangle `[left,top,right,bottom]`. Transparency is preserved. The panel lasts for this shot only.
- Optional top-level `layers` draw over the base and wipes in array order. Each has its own `at`, `frames` and local `keys` and may span multiple shots. See [layer fields](layers.md#layer-fields), [animated masks](windows.md#window-fields) and [frame maps](windows.md#finish-the-landing) for RGBA timing.

### Sound

The visual timeline is silent by default. Include each desired sound in `audio`, including any original track. `at` is the timeline start frame, `gain_db` the relative gain and `fade_in` and `fade_out` durations in seconds. Audio entries require `at` and `frames`. Gain and fades default to zero. Overlapping music, effects and location sound must fit inside the video. The mixer rounds absolute frame boundaries to stereo 48 kHz samples. A peak above 0.89 reduces the entire mix proportionally. Listen for loudness balance and check peaks after encoding.

## Verify and export

```sh
python scripts/render.py edit.json --check
python scripts/render.py edit.json --out cut-v1.mp4
python scripts/inspect_frames.py cut-v1.mp4 --start 0.48 --duration 0.4 --fps 30 --out join.jpg
```

`--check` validates fields, files, stream types, sequence numbers, layer intervals and keyframes. The printed end frames are inclusive. Rendering verifies actual decodable length, frame rate, total frames and audio duration, then fully decodes the result before saving an 8-bit SDR H.264 MP4. Use an existing destination directory. Preview at a smaller size with the same aspect ratio and render the final from the original sources. Use your existing tools for advanced grading, tracking, subtitles and narration. For [4K finishing](super-resolution.md), use each approved master as a separate input.
