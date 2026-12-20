# Moving masks and continuous action

[简体中文](zh-CN/windows.md) · [Setup](../README.md)

Turn off the effects. Follow the body's center of mass, hand contact and recovery. Fix any jump across the screen, return to midair after impact or descent reduced to a few frames. Once the motion reads, let the edges, props and background change in sequence.

- [Choose a window](#choose-a-window)
- [Window fields](#window-fields)
- [Repair the moving subject](#repair-the-moving-subject)
- [Finish the landing](#finish-the-landing)
- [Review](#review)

## Choose a window

Watch the same second three times. Follow the subject through onset, turn, contact and recovery. Then watch the outline of the aperture open, rotate and cover other elements. Finally follow the shot inside the opening through cuts, pushes and pans. Align these three observations with the [cue sheet](layers.md#score-the-layers). For each note, decide what should change and what must stay continuous. An undisturbed full frame gives the next small change room to register.

| Cue | Build | Preserve |
| --- | --- | --- |
| A shoulder turns with space on either side | Stagger two detached rectangles. For shared content, draw white islands on one matte. For different images, use separate layers. | The arm passes in front of the windows while a close-up moves inside each one. |
| A lateral swing becomes a vertical drop | Union a horizontal and vertical rectangle and rotate the cross around the point of force. For separate content in each arm, subtract the overlap from the lower one. | Follow the swing with the aperture. Keep the image inside upright. |
| A prop wipes across the frame | Open a diagonal window along the prop's path until it covers all four corners. Continue on the next frame of the same source at the same crop. | Let the prop cross the border before the plate changes. Keep the grip intact. |
| A clear emblem, hub or shield center | Draw the ring and inner shape on matching canvases with negative space intact. Fill them separately. To retain the whole emblem, share center, angle and uniform scale. | Swap the center on a small note as the ring keeps moving. Bring in the next subject before revealing its matching background. |
| A face fails to fit the outline | Check the original closing motion and light-up. Use facial apertures only when viewpoint and proportions naturally agree. Try a graphic window, eye close-up or full frame. | Keep face, helmet and eye spacing proportional. Avoid stretching the face, enlarging openings or warping eyes individually. |

**Time each panel.** Mark the first clear view, the action's result and the start of occlusion. Exclude entry, exit and time hidden behind the subject. If the panel gets covered before the result, open it earlier, delay the next one, change only the content or let the panel expand to full frame. If the last panel still feels rushed, remove the least informative one. Use split screens for genuinely simultaneous information, interspersed with local windows, borderless subjects and full frames. Judge duration by the action.

**Two climbing edits.** All ranges below are inclusive and relative to the first cinematic frame at `48000/1001` fps. They refer to the original edit timelines. Recalculate for new material.

- **Catch and turn.** Frames 354–548 keep the hammer's return, grip, turn and reaction continuous. Open left and right windows separately at 375 and 380, introduce a rotating cross at 417, pass to a diagonal at 438, switch two corners at 453 and restore the source through the shield's star at 486–519. Keep body, handle and fist on the same source frame and crop. The shield throw and return continue through 549–680. Center the expanding ring on the actual impact at 628. Remove a background change first if the throw is hard to follow.
- **Visor closure.** Preserve proportions through frames 131–182. From 183, use separate letter and ring mattes. Change comic frames inside the letter while mechanical reflections move in the ring. Bring the next subject in front from 209 and reveal its matching plate over 216–228. Use the same source frame and crop for both. Remove the redundant foreground after the handoff. Choose a shape you have permission to use.

## Window fields

Study the shield movement in the [climbing edits](https://github.com/hey-kloping/MatchCut/tree/main/examples/climbing). Supply your own wall photograph, grayscale ring, 96-frame RGBA climber sequence and at least 96 frames of base footage. Put the array below in `layers`. The wall's focus moves left, the aperture turns clockwise, and the climber draws last so the arm can pass in front.

```json
[
  {"file":"wall.png","at":24,"frames":42,"zoom":1.62,"focus":[0.67,0.5],
   "keys":[{"frame":41,"focus":[0.32,0.5]}],
   "mask":{"file":"ring.png","center":[0.5,0.6],"scale":1.38,"angle":-28,
           "keys":[{"frame":6,"center":[0.5,0.59],"scale":0.9,"angle":5},
                   {"frame":30,"scale":0.98,"angle":86},
                   {"frame":41,"center":[0.5,0.48],"scale":1.65,"angle":117}]}},
  {"sequence":"climber/rgba","at":0,"frames":96}
]
```

- `mask.file` takes an 8-bit grayscale PNG in Pillow mode `L` without a transparency key. Black hides, white reveals and gray gives partial coverage. For a changing contour, use `"mask":{"sequence":"shapes","first":12}`. Supply one consecutively numbered, same-size image per output frame from `shapes/000012.png`. Choose one of `file` and `sequence`. Resolve paths relative to the plan.
- `center` is normalized to the **whole output canvas**, default `[0.5,0.5]`. Either coordinate can run from −4 to 5. Fit the entire matte proportionally inside the canvas, then multiply by `scale` from 0 to 32, default 1. Zero closes the window. A ring on a square matte stays round in portrait. `angle` is clockwise in degrees from −3600 to 3600, default 0. To go clockwise from 350° to 10°, specify 370°. Rotate and scale in pixels, then position the center. Rotating normalized coordinates on unequal axes distorts the shape.
- Animate `center`, `scale` and `angle` with `mask.keys`. Animate the fill's `rect`, `focus`, `zoom`, `amount` and `opacity` with `layer.keys`. Both use the global frame minus the layer's `at`, with increasing keys starting at 1. Each property interpolates independently and holds the final value. Here global 30 becomes local 6. Leave `rect` at full frame to change only the aperture.
- Effective alpha is source alpha × window coverage × `reveal` coverage × `opacity`. Setting `invert` to `true` inside `mask` inverts the transformed window over the canvas. The layer still draws only within its own `rect`. Keep advancing the hidden source. For a silhouette that follows a person, bake the source-space matte into RGBA before moving the independent screen-space window.
- With Pillow's `ImageChops`, use `lighter(a,b)` for union, `multiply(a,b)` for intersection and `multiply(a,ImageOps.invert(b))` to subtract b from a. Draw onto equal-size grayscale canvases at high resolution and downsample for smooth edges. Check corners and negative space through the rotation. Split a layer when its fill changes and carry the aperture's pose across the boundary.

## Repair the moving subject

Keep matching source frames, base masks and local additions and erasures as described in [subject separation](layers.md#separate-the-subject). Test a front view, turn, full extension, occlusion and contact. Compare person, general foreground and cropped detection where available. Reflective armor, grips and soles often disappear. A fixed outline only works for a nearly static moment. Track or redraw shapes as they change.

| Symptom | Inspect | Repair |
| --- | --- | --- |
| Holes in a hand, foot or eye slit | Does the matching RGB frame have the right pixels? | Paint white locally in `--add`. Remove attached scenery with `--subtract`. Preserve the gap between a bent arm and torso. |
| Missing jet trail or hair | Does the bright edge extend outside the silhouette? | Multiply a soft region along the jet by luminance. Union it with the subject or make a separate glow. Exclude stage lights. |
| A flat cut across the crown remains black after adding white | Check the uncropped source for missing pixels. | Reframe or put the gap against the edge. Borrow a small adjacent patch only with matching material and perspective. If unreliable, change frame or shot. |
| Double edges or a second subject | Compare source time, orientation, crop, transform and people in the plate. | Align before grading. Track a clean plate or an empty area of the same shot. Apply directional blur only where the camera motion supports it. |
| The subject looks pasted on | Compare light, dark and actual backgrounds. | Match black level, spill, focus, light direction and contact shadow. Introduce cool stage lighting before entry and let real reflections and sparks take over at contact. |

**Align a small neighboring patch.** Suppose the helmet leaves the frame for three frames during a flip and the next frame shows the crown. Pad the source and matte identically with transparency. Mark both eyes on donor and target in the same pixel units. Let `p` and `q` be the eye midpoints, `u` and `v` the vectors between the eyes. Use the ratio of the vector lengths for scale and the difference of their angles for rotation. Map donor crown and alpha together with `q + scale × R(angle) × (x − p)`. Blend only the gap and narrow seam. Keep the original eyes and face. If the eyes are too close together, one disappears or perspective changes abruptly, use other reliable landmarks or abandon the patch. Composite replacement color externally. `mattes.py` edits alpha only.

## Finish the landing

1. **Work back from sound.** Mark impact H and exclusive ending E. Reserve H through E−1 for compression, rebound or afterglow. With sound off, identify entry, turn, extension and contact in the shortest readable landing. Look earlier in the source and trim repeated wide shots for time. Preserve [protected live action](phrasing.md#protect-real-time-motion).
2. **Try the original angle first.** A fast low-angle tilt can lose the subject in a portrait crop. Track chest or hips and compare travel, facing, support side, apparent size, ground level and camera speed. If the subject disappears, change angle or use a matching motion for the middle phase. A flash cannot restore a missing turn.
3. **Assign contact to one shot.** Let the first shot establish speed, a connecting shot show the change of posture and the final shot bear weight and settle. Remove any earlier landing background or duplicate impact sound. Match an extending arm, bending knee, fist or sole. If contact has already occurred, begin under load. [Check the join](editing.md#check-the-cut) and disclose any borrowed motion in delivery notes.
4. **Separate sampling and motion.** Combine foreground and alpha first. Retime, move and scale them together. Move trusses and ground upward at their own speed with modest directional blur. Clear graphics as the subject takes over, keep the contact point visible and return to the source impact and sparks.

In one edit, trimming repeated night flight expanded a five-frame close descent to about a second without changing the total length or sound. The first cinematic frame was M = 649. At 110 BPM over four groups of eight, H = M + 811 = 1460 and E = M + 837 = 1486.

| Local frames | Foreground | Other layers |
| --- | --- | --- |
| 680–733 | Follow the torso through a dive | Retract comic windows to the edges and preserve jet direction |
| 734–762 | Approach the venue from a distance along a line toward the roof | Follow the light trail and use the roof arc to introduce stage trusses |
| 763–764 | Establish room for the fall | Cut to clear truss footage with no second figure |
| 765–810 | Use a separate flip through inversion, tuck, recovery, reach and descent | Isolate the armor frame by frame. Move the background independently. Bring in reflections at 795 and tighten framing near contact |
| 811–836 | Hand off to the original landing under load and settle | One impact, sparks and sound tail through the last beat |

**Map the isolated movement.** This cinematic insert distributes 13 transparent source frames over 46 frames. The layer starts at 649 + 765 = 1414 and ends just before 1460. The cutouts already have the required framing. The map selects frames. Tracking, patches and lighting require separate work.

```json
{
  "sequence":"flip/rgba","at":1414,"frames":46,
  "frame_map":[0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,
               6,6,6,6,7,7,7,8,8,8,9,9,9,10,10,10,10,11,11,11,12,12,12]
}
```

Each `frame_map` entry is an absolute PNG number from 0 to 999999. Zero means `000000.png`. Supply exactly `frames` values in nondecreasing order, omitting `first`. Repeats hold a pose without creating new motion. Layer keys and independent mask sequences still use output time. For stepping fingers or feet, choose longer or higher-rate footage moving in the same direction, shorten the bridge or return to the original shot. Extract normal-speed footage at the output rate and play it in sequence.

## Review

- Solo the plate for stray figures, then the subject for effort and trajectory. Bring in each window and check the last panel has time to read. A hidden source should reappear at its current time.
- Step through the join and play it muted at normal speed. Inspect the first and last frames, fastest turn, eyes and soles. Look for missing poses and double impact through the rebound.
- Restore sound and check subdivisions, single impact and phrase boundary. For a local revision, compare unchanged sections, soundtrack and total frames against the approved version. Use packet hashes for stream copies and decoded frames and audio timing for re-encodes. Keep masks, corrections, frame map, edit plan and a clean comparison.
