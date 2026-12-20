---
name: matchcut
description: Edit video by matching a live action to a film, game, comic or second camera shot. Use for shot selection from a screenshot, seamless landing or turn transitions, beat-synced montages, person mattes, independently moving masks, speed ramps, complete musical endings, and batch 1080p-to-4K video restoration. 适用于动作匹配剪辑、实拍接影视、人物分割、复杂蒙版、分层卡点、原速爆发动作、完整乐句收尾和成片超分。
license: MIT
---

# MatchCut

Carry an action across a cut. Let the viewer follow the hand, shoulder or prop through the change of scene. Work to the requested scope. For a shot recommendation, give the candidates. For an edit, deliver playable media and preserve the edit plan.

[中文工作流](references/workflow.zh-CN.md) · [Local setup](README.md) · [Chinese setup](README.zh-CN.md)

## Choose the entry point

- **Approved edit, quality only.** Go directly to [restoration](references/super-resolution.md). Preserve the chosen master, timing and audio. If a single crop is soft and source footage is available, check that crop at source resolution first.
- **An existing cut needs refinement.** Identify the approved version and freeze unrelated timing, pictures and sound. For a voice-only change, reuse the picture stream when possible. Keep the clean mix.
- **A new cut.** Identify the source clips, reference, screenshot time, candidate shots and soundtrack. A screenshot locates a moment. The camera master supplies the pixels. Confirm orientation, frame rate as a fraction, color and delivery aspect ratio. Record sources, in/out points and permissions. If material is missing, inspect what is available and identify the gap.

Keep edits and outputs in the project. Resolve scripts from this skill directory and media paths from the edit plan. Use a suitable existing Python environment or the project's renderer. Choose fresh filenames for revisions.

## Make the first cut work in silence

1. Follow [shot selection](references/editing.md). Inspect coarse frames, then step through the load, launch, flight, contact, recovery and reaction that are present. Record the direction, supporting limb, viewpoint, subject size and screen position. Protect the entire burst at normal speed. Shorten waiting first. Use the [pacing guide](references/phrasing.md) for real speed labels, uninterrupted highlights and groups of edits.
2. Find a continuation of the movement. Compare the final frames of A with the first frames of B in the same crop. If a hand has already landed, enter B under load. If the impact looks abrupt, move the in-point earlier and recover the approach. Reclaim time from repeated flight or empty frames. Count exactly one contact.
3. Try adjacent hard cuts. Mark two or three stable, separated landmarks. Use [candidate ranking](references/ranking.md) for multiple picks or [alignment](references/render.md) for a single pair. Check perspective and speed by eye. If the motion fails, change the shot or the in-point. Use passing objects, a brief edge reveal or directional blur to hide remaining background differences.
4. For an uncertain join, review two or three seconds with the real lead-in and follow-through. If the user requested a full edit, continue after checking the short passage. If they requested a sample only, stop there.

## Keep the foreground readable

- Let the incoming shot finish the gesture. Keep a longer highlight intact across the busiest passage. Carry a glance, prop or movement into the next shot. Leave the actor's voice audible when it matters. Add titles and narration only when they fit the brief.
- Study a reference three times. Follow the actor, the window shape and the picture inside each window in separate passes. Record each change by frame. See [layer timing and compositing](references/layers.md).
- Extract upright frames with handles. Use [ONNX person matting](references/segmentation.md), macOS Vision or a supplied grayscale sequence. Separate props as needed. Check hands, feet, grip, motion blur and identity across occlusion. Repair misses against a contrasting background and play the whole motion. Recover pixels lost to framing from a wider source or another view. Disclose any unseparated foreground.
- Give the background, panels, person, passing props and light their own intervals. Set independent keys for the mask and its contents. Use [moving windows](references/windows.md) to hand a panel back to a full-frame shot on the next source frame. Preserve face and helmet proportions. If a contour distorts them, use a prop or a geometric window. Allow the last panel enough unobstructed time for the action to finish.

## Score the picture

1. Listen for the first beat, phrase length and any pickup. Use the [local tools](references/render.md) to measure transients and reference cuts. Listen again to distinguish strong beats from syncopation. Lock the physical impact to its sound.
2. Keep an editable event list with global frame, layer, action and what stays continuous. Change the main action on strong beats and smaller details on subdivisions. Let some accents pass. Check layer-local frames against global frames.
3. Separate location audio, score, effects and voice. For a return to reality, decide if real time paused or continued. Let a sound lead the return or cut behind a passing obstruction. For a standalone ending, remove commentary and return shots when requested. Finish the entire last beat of the four- or eight-beat group and stop before the next downbeat.

## Verify and deliver

Watch at normal speed, mute the seam and step through it. Toggle layers to find duplicate bodies, clipped limbs and matte chatter. Listen for impact sync and the last sound tail. Check first and last frames, rate, count, audio duration, full decode and any requested exclusions. State which checks were unavailable.

For 4K, lock picture first. Inspect each master separately. Use [normalization](references/normalization.md) only when needed and account for any frame changes. Test live action, a fast cut and a close-up. Reset temporal detail at cuts. Check crops, banding, packet timing and copied audio with the [restoration audit](references/super-resolution.md). Treat reconstructed texture as an estimate.

Deliver the requested files, necessary preview, editable plan, key cut times and any material limitations. Keep sources intact.
