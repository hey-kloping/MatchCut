# One continuous subject across moving layers

[简体中文](zh-CN/layers.md) · [Setup](../README.md)

Choose a point the audience can track, such as the nape, a supporting hand or the center of a shield. Follow it all the way to the result with sound off. Then bring the music back to judge the density of the changes.

- [Read a reference](#read-a-reference)
- [Separate the subject](#separate-the-subject)
- [Score the layers](#score-the-layers)
- [Layer fields](#layer-fields)
- [Review the composite](#review-the-composite)

Study the [climbing edits](https://github.com/hey-kloping/MatchCut/tree/main/examples/climbing) and apply the process to your own source frames. Run the commands from the skill root with dependencies installed. Substitute project paths and use new output names for each pass.

## Read a reference

Use [inspect_frames.py](render.md#inspect-frames) on consecutive frames of one action. Look for a moving silhouette against a changed background, the next shot's prop covering a subject before the scene changes, or a new foreground gesture against the same scrolling image. Counting full-frame cuts misses all three.

For [moving windows](windows.md), mark the first opening, first readable frame and exit of each shape. Record what continues underneath. For each layer, note the source, in/out frames, internal motion, aperture and occlusion order. Start with the rows below and remove any you do not need.

| Back to front | Content | Independently animated change | Keep readable |
| --- | --- | --- | --- |
| Base | Live footage, moving shot or long comic page | Slow push, pan or change of scene on a secondary beat | Direction and eye line |
| Middle panels | Gear above, counter-movement below | Offset entrances, crops, scrolls and closures | The silhouette in front |
| Subject | Continuous transparent frames | Follow the center of mass with a brief push on an accent | Contact, phase and limbs |
| Props and close foreground | Separate hand, shield, hammer or next subject | Enter at the edge, cross another layer and hand off under cover | Correct depth order |
| Light | Sparks, glints or rim light | Peak near impact and decay | Face, soles and contact point |

Open a strip behind the climber's shoulder, then replace the live shoulder with the turning armor at the match frame. Let the shield cross panel boundaries on its own path while the body advances. Keep a hammer handle and fist together and trigger the highlight on impact. The same musical motif can carry all three gestures.

## Separate the subject

**Lock time and geometry.** Use a clean source. Set orientation, SDR mapping, output rate and source in-point. Leave room for the entire body and props. Work in short sections. Here we extract 24 frames.

```sh
python scripts/extract.py take.mov --start 8.4 --frames 24 --fps 48000/1001 --out work/rgb
```

The extractor uses the renderer's decoder and sampling grid. It writes upright, square-pixel frames beginning with `000000.png`. Low or variable rates can repeat displayed frames. Keep repeats. Use identical start, rate, crop and mirroring for subject and plate. Extract both from the same upright source and align the crop after segmentation.

**Try representative frames first.** Use [cross-platform person segmentation](segmentation.md), the Vision commands below on macOS 14+ with a Swift compiler, or existing tracked masks. Supply one same-size grayscale PNG per input with the identical filename. White keeps the subject, black removes it and gray preserves a partial edge. With existing masks in `work/people`, run only the last command.

```sh
swiftc -O scripts/vision_matte.swift -o work/vision-matte
work/vision-matte work/rgb work/people --person
python scripts/mattes.py --frames work/rgb --masks work/people --out work/key
```

- Vision's `--person` looks for people. Omit that flag to find general foreground objects. The default keeps every detected instance. Inspect the per-frame IDs before trying `--instance 1` on a group. IDs may change. Split the shot at occlusions and cuts. On a miss, try a crop, hand drawing or a tracked mask.
- For a small climber, selected wall or missing feet, try `work/vision-matte work/rgb work/region --crop 270 180 610 750` and point `--masks` at `work/region`. The rectangle uses left, top, width and height in upright source pixels. Adapt it to the whole trajectory with room to move. Combine with `--person` if useful. Detection is local but output stays full-size with black outside.
- In one climbing test the general model consistently selected the wall. Person mode excluded the wall but lost fingers and feet. A cropped foreground pass recovered both feet. We then erased a hold attached to the hand. Inspect similar colors, backlight, capes and held objects separately. To animate a prop independently, extract the prop and person separately, remove the duplicate from the person layer and repair any exposed plate.

**Inspect the outline.** Review the contrast backgrounds in `work/key/proof.jpg` and per-frame measurements in `work/key/qc.json`. Check edge contact, area and centroid. `large_mask` means coverage of at least 70%. `area_jump` means an area ratio greater than 1.5 in either direction. `centroid_jump` means movement greater than 15% of the image diagonal. These are review hints. Always play the action, especially the first and last frames and the frames on both sides of occlusions.

```sh
python scripts/mattes.py --frames work/rgb --masks work/people \
  --add work/add --subtract work/erase --choke 0 --feather 0.6 --out work/fixed
```

For each frame needing correction, save a matching grayscale PNG with white strokes on black. Omit unused correction options. The tool takes the lighter of the matte and added strokes, then multiplies by the inverse erase mask. Move corrections with the action, using neighboring frames for reference. Replace an empty or failed base matte before correction. Positive `--choke` shrinks an edge, negative expands it. `--feather` applies a Gaussian blur. Both default to zero in source pixels. Mend holes before feathering. Preserve thin handles and hair.

The `rgba/` output uses straight alpha. Overlay it on the identical source frame to verify alignment. Try light and dark backgrounds for edge contamination. Save base mattes and individual corrections so later revisions can use the original pixels.

## Score the layers

Listen through the whole phrase. Lock the main contact and ending accent first. Select drums, plucks, hats and rests. Generate [transient candidates](render.md#listen-and-compare) with a little time on either side. A band identifies a change in frequency content. The loudest event may be a cymbal.

```sh
python scripts/rhythm.py music.wav --start 6.53 --duration 3 --fps 48000/1001 --out work/hits.json
```

Write selected events into `work/score.json`. Each has a unique name, a target frame relative to the analysis start, a layer, an action and an optional snap radius. Replace these example frames after listening.

```json
[
  {"name":"turn","near":20,"layer":"body","action":"match the shoulder line","radius":0},
  {"name":"top","near":26,"layer":"upper","action":"slide in the upper panel"},
  {"name":"detail","near":33,"layer":"back","action":"cut to a mechanical detail behind the subject"},
  {"name":"open","near":40,"layer":"band","action":"open from center"},
  {"name":"push","near":53,"layer":"band","action":"open to sixty percent"},
  {"name":"impact","near":105,"layer":"prop","action":"impact","radius":0}
]
```

```sh
python scripts/cues.py work/hits.json work/score.json --at 120 --out work/cues.json
```

- `--at` is timeline frame M for the beginning of the **analyzed excerpt**. If analysis and music placement both start at source second 6.53, use the music track's `at`. If analysis includes preroll, adjust M by the difference. Use the same exact frame rate in the analysis and timeline.
- By default the nearest transient within one frame wins. Ties favor the stronger transient. Set `radius: 0` for an exact event. Without a match, the authored frame stays with `hit: null`. Merge or move events that conflict on the same layer and frame. Multiple layers may share an accent. Audition the resulting `hit`, change in frames `delta` and global `frame`.
- **Convert once.** Global frame `F = M + chosen candidate frame`. Layer frame `k = F − layer at`. For `M = 120` and a hit at 53, `F = 173`. A strip beginning at 160 needs its key at 13. For an action to peak on F, subtract the number of frames from onset to peak. Work from absolute boundaries to prevent rounding drift.
- `cues.json` is a timing worksheet. Transfer each `cues[name].frame` to the appropriate shot boundary, layer start or converted local keyframe. The renderer reads the finished edit plan. Update affected layers after changing a cue and recheck available source length.

### A shoulder turn in the climbing edit

These are selected ranges from an edit at `48000/1001` fps. Zero is the first cinematic frame. Negative numbers belong to the preceding live action. Add the global first cinematic frame before writing timeline values. Listen again if the track changes.

| Relative frames | Change | Continuity |
| --- | --- | --- |
| −13 to −2 | A narrow comic strip opens behind the climber, accelerating | Shoulder and hand continue untouched |
| 0–23 | The shoulder turn carries into the next shot. Leave some notes unused | The same shoulder line gives the eye time to recognize the figure |
| 24–39 | Panels show leg and palm. Swap the middle detail at 33 and introduce light from 36 | Each panel completes its own gesture |
| 40–65 | New subject in front. Crack the strip open at 45, reach roughly 60% at 53, enter the upper panel at 54 and open fully around 60 | One movement spans several changes of background and aperture |
| 79–104 | Body and enlarged palm shift in turn, then a beam crosses in front | The eye follows the palm toward the next hit |
| 523–535 | An insert's sound effect resolves before frame 536 | Keep the follow-through. Standalone edits can end here without returning to the wall |

At this rate each video frame spans exactly 1001 samples of 48 kHz audio. A 13-frame tail is about 0.27 seconds. For a full musical ending, [count the phrase](phrasing.md#count-the-phrase) and place the last events again. In a dense section, change the upper panel, reverse motion inside the lower one, hold the subject and swap the base on the next beat. Give the lower panel time to read before covering it. To create a pause, let existing motion continue without introducing new elements.

## Layer fields

Top-level `shots` define the base and total duration. `layers` draw back to front over shots and wipes. A layer can span any number of cuts. Merge the following field into a timeline of at least 186 frames. This assumes local cues at 40, 53 and 60 with M = 120. Supply media relative to the JSON file, including 24 transparent subject frames.

```json
{
  "layers": [
    {"file":"page.png","label":"pan the backdrop","at":160,"frames":26,
     "focus":[0.28,0.5],"zoom":1.4,"reveal":"band","amount":0.02,
     "keys":[{"frame":5,"amount":0.19},{"frame":13,"amount":0.62},
             {"frame":20,"amount":1},{"frame":25,"focus":[0.72,0.5]}]},
    {"file":"detail.mp4","label":"upper panel","at":174,"start":1.2,"frames":12,
     "rect":[-0.85,0,0.15,0.24],"focus":[0.44,0.42],
     "keys":[{"frame":3,"rect":[0,0,1,0.24]},{"frame":11,"focus":[0.62,0.47]}]},
    {"sequence":"work/fixed/rgba","label":"continuous foreground","at":160,"frames":24,
     "keys":[{"frame":10,"zoom":1.04},{"frame":19,"zoom":1.10},{"frame":23,"zoom":1.04}]},
    {"file":"spark.png","label":"impact glint","at":179,"frames":5,"blend":"screen",
     "opacity":0.2,"keys":[{"frame":1,"opacity":0.85},{"frame":4,"opacity":0}]}
  ]
}
```

| Field | Behavior |
| --- | --- |
| `at`, `frames` | Zero-based global start and duration. The end is exclusive and must fit within the base. |
| `file` or `sequence` | Choose one. Stills keep alpha. Videos supply silent RGB at 1× from `start` seconds. For moving transparency, provide a folder of consecutive equal-size RGBA PNGs. `first` selects the initial six-digit file number, default 0. |
| `frame_map` | Optional for RGBA sequences. Provide one nondecreasing PNG index per output frame in place of `first`. See [landing timing](windows.md#finish-the-landing). |
| `mask` | An independent grayscale PNG or sequence. Move, scale uniformly, rotate or invert it on the output canvas. See [window fields](windows.md#window-fields). |
| `rect` | Normalized `[left,top,right,bottom]` in output space, default full frame. May extend off screen. The source scales proportionally to cover the rectangle. Keep the rectangle's aspect ratio stable to avoid reframing the subject. |
| `focus`, `zoom` | Normalized source center, default `[0.5,0.5]`. Layer zoom is a single number from 1 to 16. A wider source or extra zoom provides room to pan. |
| `reveal`, `amount` | `band` opens vertically from a horizontal strip, `split` horizontally from a vertical slit, `sides` from both sides inward and `up` from below. 0 closes the window, 1 opens it fully, default 1. |
| `blend`, `opacity` | Default `normal`. Try `screen` for light on black. Opacity is 0–1, default 1, multiplied by source alpha and aperture coverage. |
| `keys` | Set frame 0 on the layer. Later `frame` values increase strictly from 1 through `frames−1`. Animate `rect`, `focus`, `zoom`, `amount` and `opacity` separately. Each property interpolates linearly and holds its last value. Use adjacent frames for a step change. |

For a new source or a depth reversal, split the layer into two non-overlapping intervals. Advance `first` or the source in-point appropriately and carry framing into the second interval's opening frame. A fully hidden layer keeps advancing. Change order only when the occlusion changes. Import hand-drawn shapes as grayscale masks. Prepare complex tracking, perspective changes or missing pixels externally and import the resulting transparent sequence.

## Review the composite

1. Render the densest section first. Copy the plan and retain successively longer prefixes of `layers` to see the plate alone, panels, subject and final lights. Inspect each seam and the frame before, on and after each accent.
2. For a second head or ghost, choose a clean plate or align the two layers at the same frame and crop. Move sparks behind a hidden foot. Shrink or move a prop that forms a halo. For flicker, check ID changes, edge corrections and source frames. Temporal averaging can leave trails.
3. Watch movement muted, listen against the accents, then hear the ending alone. Verify the whole action, sound tail, first and last frames and excluded elements. [Check, render and decode](render.md#verify-and-export). Keep `hits.json`, `score.json`, `cues.json`, the edit plan and matte corrections. Publish only material cleared for distribution.
