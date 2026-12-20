# Cut on motion

[简体中文](zh-CN/editing.md) · [Setup](../README.md)

Start with the last half second of the outgoing shot. Write down exactly what moves. “Low angle, back to camera, left shoulder advances, head turns right” gives you a shot to look for. A player screenshot only locates the general area. Inspect about a second on each side. The best cut may precede the screenshot. If the time is unknown, sample the whole clip at low frequency and narrow it down by clothes, setting, posture and adjacent actions.

## Choose the incoming shot

| Live-action cue | What happens next | Search terms | Reject a take when |
| --- | --- | --- | --- |
| Palm bears weight on landing | Same hand supports the body from a low angle, then the head lifts | three point landing low angle palm down | The body falls a second time or springs up before contact |
| Climber steadies at the top, back to camera | Neck and shoulders turn, revealing a distinctive detail | rear view turn shoulder reveal | A front view skips the turn |
| Fingers release and the body drops | Descent continues from the same angle, then an object covers the lens | falling through smoke foreground wipe | The first pose is stationary or motion reverses |
| A round hold or spinning shield fills the frame | A circle of the same size occupies the same point | spinning shield close up | The center jumps or the spin reverses |
| A stride, swing or head turn starts | The next step, strike or follow-through continues in the same direction | side tracking follow through | The next shot repeats the start |

Search by action first, then add scene, subject, shot size and viewpoint. Keep a source log with page, title, in/out times, intended use and permission or open questions. Distinguish reusable media from reference-only material, including trailers and recordings. Cross-check unidentified music against the supplied audio and track information. Rhythm alone cannot identify a track. Watch the entire follow-through before choosing a shot.

When several shots survive the first pass, [rank their landmarks](ranking.md) at equal time intervals. Compare phase before judging the shortlisted cuts in motion.

## Check the cut

1. **Phase.** Find the last physical event in A and the next event in B. If a hand has landed in A, start B under load or at the head lift. Try hard cuts at two or three adjacent in-points and watch each at normal speed with sound off.
2. **Geometry.** Choose the final crop. Lock one point of contact and two stable landmarks far apart. On a landing, try the heel of the palm, shoulder and crown. For a rear view, try the nape and both shoulders. [Fit the crop](render.md#fit-the-crop), then compare perspective and body proportions. If a portrait crop cuts away the action, try a panel, a closer angle or another take.
3. **Velocity.** Compare the center of mass and camera movement over 50–100 ms on each side. Even matching positions can conceal a sudden reversal. Adjust the crop path in the direction of motion. A landing decelerates. A rebound needs contact first. If arms or hair double, shorten the overlap or cut cleanly. Tune exposure, color temperature, motion blur and sound last.

Try changing the edges two or three frames before the subject, leaving the contact point visible until the handoff. A real occlusion can hide the edit by itself. Long dissolves often show two bodies. Track difficult contours in a compositor and inspect fingers, feet and props frame by frame. Check which side of the subject each panel should occupy.

## Keep dense cuts readable

Mark the start and end of the main action. On parallel tracks, log the base shot, upper panel, lower panel, subject, props and lighting. Count full-frame cuts, local changes and the uninterrupted time the subject stays readable separately. Listen for impacts, plucks, hi-hats and rests. At each potential cue choose a new action, a change in shot size, a local change or a hold. [Layer the edit](layers.md) so the audience can keep tracking the movement.

| Time in a three-second insert | What the viewer follows | What can change on subdivisions |
| --- | --- | --- |
| 0–0.50 s | The real movement | Contact sound or a small push-in |
| 0.50–1.05 s | A matching silhouette finishing the gesture | A change of background color or panels entering behind the subject |
| 1.05–1.85 s | A glance, signature detail or prop and its effect | Match a shape across live action, gameplay or comic art |
| 1.85–2.65 s | One action across the densest notes | Alternate background, magnified detail and border |
| 2.65–3 s | The result of the movement | A passing prop, return to the wall or a clean stop |

Adjust the times to the music. At about 48 fps, plucks might sit 3–4 frames apart while a gesture lasts 12–24 frames. Convert via seconds for other frame rates. A panel can change within one note under a continuous foreground. A new face, expression or caption needs more time. Favor changes in framing and detail over a succession of white flashes. Review the picture muted and the soundtrack alone.

### Decide how to leave

- **One transformation.** Keep enough real movement to explain the impulse. Give the incoming shot time to finish it before widening the view or changing texture. In a longer piece, allow roughly a second for the handoff, several seconds to establish identity and advance the action, a run of denser changes and a full ending.
- **Recurring interruptions.** Establish the pattern on the first insert. Change the trigger and footage on the second, shorten the explanation on the third, then let an event on location interrupt the montage. Reuse a musical motif with different entrances and exits. Captions can move from explanation to a joke to silent reaction. Preserve each new takeoff and landing.
- **Sound on the return.** Fade music near the occlusion and let location sound arrive a few frames early. Break dialogue at natural phrases. Keep captions clear of faces, hands and feet. Captions can carry the line alone. Use authorized voice recordings for any synthesis.

## Revise one problem at a time

| Feedback | First check |
| --- | --- |
| The landing comes out of nowhere | Work back from the impact through approach, rotation and extension. Borrow time from waiting or repeated shots. [Restore missing phases](windows.md#finish-the-landing). |
| The last panel barely appears | Count only unobstructed frames. Stagger windows, rotate an opening or let the last panel expand to full frame. |
| A helmet or face stretches | Remove uneven scaling, restore the closure and use a separate graphic window. Check the aspect ratio of the face and emblem. |
| The cut stutters | Look for double contact, a stationary first frame or a reversal. Slip the in-point of B by one or two frames. |
| Fast cuts feel weak | Save the strongest beats for complete actions. Give fast notes to details or background. Compare how long the subject stays readable. |
| The reference is hard to recognize | Bring forward a signature gesture or prop, then show a close-up and its result. |
| The join looks soft | Check the effective pixels after cropping. Use a sharper source or a smaller zoom. Repair a single shot before compositing if possible. For [4K delivery](super-resolution.md), check motion flicker, contours and texture and keep the original. |
| The climb drags | Trim waits. Preserve the action. Let the next insert arrive at an anticipated point in a new way. |
| The voice distracts | Listen without it. Try reducing the voice level, ducking competing music, trimming pauses or keeping room tone. Leave picture speed alone. |
