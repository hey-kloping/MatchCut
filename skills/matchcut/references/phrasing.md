# Real-time motion, highlights and musical phrases

[简体中文](zh-CN/phrasing.md) · [Setup](../README.md)

Mark three things independently. The body's effort and recovery set the protected live-action interval. The outcome of a cinematic action sets the length of the highlight. The musical phrase sets the accents and end boundary. A series can share a track and visual style. Measure the movement and match point for each clip separately.

## Protect real-time motion

Use presentation times in the **original recording**. Lock any intervals the user gives you, then step through the frames on both sides. Extend the protected interval if the approach is underway, knees are still extending or feet are swinging after the catch. Keep two grips together if the climber is still pulling between them. If the recording opens mid-run, start at 1×.

| Action | Edit | Check |
| --- | --- | --- |
| Testing a foothold, searching, adjusting or waiting | Remove repeated waits or finish fast-forward before loading up | The next reach still makes sense and the speed label has time to register |
| Approach, launch, catch, swing back and foothold | Use 1× from just before exertion until the center of mass settles. Match the location audio in-point | Watch the trajectory muted, then listen for synchronized hand and foot contacts |
| Someone crosses in front | Find similar hand and foot positions under similar load on either side | Keep the key grip. If it is hidden, keep the occlusion or choose another angle |
| Topping out and dropping | Trim pauses on top or on the way down. Return to 1× before release | An ordinary downclimb should remain distinct from a fall |

**Derive the label from the actual speed.** At output rate `f`, source in-point `s` seconds and constant speed `v`, local frame `i` samples `s + i × v / f` seconds. After `n` output frames, start the next section at `s + n × v / f`. Lock the real-time section first and work backward for the preceding fast-forward. Sample variable-rate material by presentation time. Account for negative preroll, phone rotation and repeated displayed frames. At or above the source frame rate, check continuity of source frames inside the protected interval. At a lower rate, check elapsed time and contact events. Counting duplicates alone is unreliable.

At 30 fps this climb starts two seconds into `take.mov`. Four seconds of preparation play in 15 frames at 8×. Source seconds 6–12 take 180 frames at 1×. The next six seconds take 30 frames at 6×. Only the protected section uses location audio.

```json
{
  "size": [1080, 1920],
  "fps": "30",
  "shots": [
    {"file":"take.mov","start":2,"frames":15,"speed":8,"fast_forward":true},
    {"file":"take.mov","start":6,"frames":180,"label":"takeoff through secure grip"},
    {"file":"take.mov","start":12,"frames":30,"speed":6,"fast_forward":true}
  ],
  "audio": [
    {"file":"take.mov","start":6,"at":15,"frames":180,"fade_in":0.015,"fade_out":0.03}
  ]
}
```

Choose less acceleration if the route needs more time to read. The [renderer](render.md#build-the-timeline) can draw two moving bands with horizontal line displacement, a small reverse shift at the edges, chromatic separation, scan lines and noise. It draws the speed label last, clear of distortion. Keep later layers clear of it. Label and bands disappear on the first normal-speed frame. If another editor uses a speed ramp, update the label from the current sample rate. A fixed label belongs on a constant-speed segment.

Place location audio separately using the same source time for the protected section. Preserve the actual effort and impact. Tape noise and room tone can cover fast-forward without accelerating voices. Duck unrelated impacts or shouts locally. See [audio fields and mixing](render.md#build-the-timeline).

## Hold the highlight

Choose a continuous moment that makes sense on its own. Mark the lead-in, recognition, result and follow-through. Disable panels and follow the foreground from start to finish. A turn, flight or line of dialogue might take 2–4 seconds. Follow the footage. For dialogue, preserve the approach, onset, stressed syllable, tail and lip sync. Duck music through the line and bring it back afterward. Handle added narration and original dialogue separately.

1. **Keep one clock for the subject.** Extract body and necessary props from the same continuous frames. Match sampling, mirroring, source crop and transforms between matte and plate. Add the origin of any local crop back before scaling the full frame. Overlay the subject on the original and inspect hair, cape, grip and feet.
2. **Give different notes to different layers.** Open a slit behind the subject, replace the upper panel on the next note and let the lower panel keep sliding. Bring a prop over the border, then use sparks or a highlight to restore full frame. A small push or shake can emphasize an accent. Leave important expressions and contact points clear. See [layer compositing](layers.md).
3. **Connect every pair of shots.** Write down the last action out and the first compatible action in. Compare position, size, direction and load frame by frame. Show each contact once. Use a real rebound, turn or occlusion to justify a reversal. A direct cut works when the action reads clearly.
4. **Listen to the action.** Time the latch to the closing armor. Let a shield pass before it strikes. Bring in the low hit as the hammer meets the hand. Even when effects and instruments coincide, preserve the order of events. Give each subject a distinctive sound.

| Handoff | Continuous action | Smaller changes on the beat |
| --- | --- | --- |
| Climber's back at the top to an armored shoulder turn | Complete the turn to camera or a drop into powered flight | Match a circular chest light to the palm. Watch the visor close and eyes light up before an emblem opens the next shot |
| Release and outstretched arm to raised shield | Follow the sweep, throw and return | Align the shield center with the next shot. Run a diagonal panel along the rim and close on impact |
| Hammer close-up to handle meeting palm | Catch, turn and look up in one move | Hold handle and fist together across several local background changes |
| Jump to dive, landing to shock wave | Show descent through contact and leave time for the light to spread | Alternate eyes and weapon at the edges, then restore full frame for the landing |

When one shot shows only the approach and another shows only the impact, place them on a single trajectory around the contact frame. Use [the landing frame map](windows.md#finish-the-landing) to plan a missing flip or knee bend. Move an in-point or borrow time elsewhere to protect real-time exertion.

## Count the phrase

Listen to an extra bar on either side of the excerpt. Use recurring bass notes, harmony and drums to establish beat one. Count several groups. Leave a pickup before beat one and allow syncopation between beats. Listen one beat beyond the proposed ending. If the melody is still answering the previous line, choose another boundary. Follow the actual grouping of the track.

For a fixed tempo, the following command starts the excerpt at timeline frame 455. Beat one is at its start. Count four groups of eight at 110 BPM. Frames start at zero, beats at one.

```sh
python scripts/phrase.py --bpm 110 --fps 48000/1001 --at 455 --pickup 0 --group 8 --groups 4 --divide 4 --out phrase.json
```

- `--at` is the timeline frame where the excerpt starts. `--pickup` is the number of seconds from there to beat one. Use the same excerpt start for analysis and audio placement. For two groups of four, use `--group 4 --groups 2`.
- With `P = 60 / BPM` seconds per beat and pickup `d`, beat `n` starts at `d + (n−1) × P`. The boundary after `n` beats is `d + n × P`. Multiply each time independently by the exact frame rate, round once and add the global start. Accumulating rounded beat lengths causes drift.
- `near` and `subdivisions` are relative to the excerpt. Pass either value as `near` to [cues.py](layers.md#score-the-layers) with the same `--at`. Set `radius: 0` to lock the final hit. `frame`, `last_beat_frame` and `end_exclusive` already include the timeline offset. Compare equal subdivisions against the actual transients and syncopation.
- Beat 29 is the fifth beat in group four. Even a loud hit here leaves a response to play. Beat 32 lands near local frame 811, global frame 1266. The phrase occupies 837 frames. Keep through 1291 and stop before 1292. An earlier impact can leave space for bounce, afterglow or a natural sound tail.
- `end_sample_local_48000` gives the 48 kHz sample boundary from the excerpt start. Trim music there before the next drum enters. Pad any subframe gap with silence or let the previous sound decay. Check the encoded ending. If tempo varies, measure each section and recheck phase at each boundary.

With `excerpt.wav` starting on beat one, the 32 beats end at sample boundary 837818. The 837 video frames need 837837 samples. Add 19 silent samples. Recompute after changing the rate or pickup. When a timeline start falls between samples, round absolute in and out positions separately and subtract to find track length.

```sh
ffmpeg -nostdin -n -i excerpt.wav -af "aresample=48000,atrim=end_sample=837818,apad=whole_len=837837" -c:a pcm_s16le phrase.wav
```

## Review three ways

**Muted.** Verify the boundaries and full effort at normal speed. Check that labels only appear during fast-forward. Step across each cut for doubled contact, double edges or direction changes.

**Audio alone.** Count the last two groups. Listen for the full phrase and any leak from the next downbeat. Check the landing, dialogue, metal hits and tails.

**Together.** Decode the entire output and compare audio and video duration, first frame and last frame. Recalculate global frame positions for each standalone piece from its own live-action length. Preserve approved material and remove retired labels and narration. Keep distributed materials limited to content you can share.
