# MatchCut field guide

[Install](../README.md#install-matchcut) · [Four climbing cuts](../examples/climbing) · [中文工作流](../skills/matchcut/references/workflow.zh-CN.md)

## Start with the contact

The first climbing cut has one rule. A hand can hit the floor only once. Find the end of the fall and watch the palm at quarter speed. If shot B starts in midair after A has landed, trim B through the approach. If B arrives already resting while A is still high above the mat, give the approach more room.

Annotate the palm, a shoulder and the head. Measure motion over equal time intervals. [Rank candidates](../skills/matchcut/references/ranking.md) to find the most promising crop, then audition it in silence. Try an entry two frames earlier and two later. Keep the most readable follow-through.

## Keep the shoulder in view

In [the second excerpt](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/02-turn.mp4), the scene begins changing before the climber does. The back is visible across several changes. For your own shot, extract upright frames with room for the whole gesture. Create a [person matte](../skills/matchcut/references/segmentation.md) or import a grayscale sequence. Place the person over a contrasting color and look for any part of the wall that travels with the hand.

Give the foreground one continuous interval. Cut the background within that interval. Animate the aperture in screen space and change the footage inside it independently. During a reveal to full screen, the last frame visible inside the window should lead into the next source frame outside it. See [window fields](../skills/matchcut/references/windows.md#window-fields).

## Score the cut

Start with a short list of commitments. The last handhold stays readable. The jump plays at 1×. The incoming character finishes the gesture. Now choose accents for the smaller layers. In the [sound experiment](../examples/climbing#move-the-sound-by-two-frames), the shift is only 42 ms. Listen with headphones and watch the shoulder.

Count through the last beat. A final hit can land before the picture ends. For a fixed tempo, [phrase.py](../skills/matchcut/scripts/phrase.py) computes the exclusive end frame and the [pacing guide](../skills/matchcut/references/phrasing.md) explains pickup notes and changing tempos.

## Finish from the approved edit

Preserve the source files and editable [JSON plan](../skills/matchcut/references/render.md#build-the-timeline). Watch once for motion, once for edges and once for sound. Revisit the first and last frames. If the output is already 4K, inspect the actual detail before running another enhancement pass.

For a locked 1080p SDR master, run the [restoration preflight](../skills/matchcut/references/super-resolution.md). If needed, prepare a separate [SDR working copy](../skills/matchcut/references/normalization.md). Test a handhold, a fast transition and a close-up. Review the decoded output and copied audio packets. Keep a small viewing copy separate from the master.
