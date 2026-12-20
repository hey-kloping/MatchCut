# Rank shot candidates

[简体中文](zh-CN/ranking.md) · [Turn annotations](https://github.com/hey-kloping/MatchCut/blob/main/examples/climbing/turn.json)

Use the same landmarks in the same order, such as the back of the head, left shoulder and right shoulder. Mark at least two. Coordinates use fractions of upright width and height from the upper left. Take the same elapsed time on each side, for example six frames at 48000/1001 fps. Estimate the movement before any artificial zoom.

- `size` is the final canvas. `previous` and `target` are outgoing landmarks in that crop, earlier and later. Set `phase` to the required incoming action phase to reject mismatches.
- Each candidate has a unique `name`, its source `size`, the same `phase` when required, `points` at the proposed in-point and `following` one interval later. For an optional horizontal mirror use `flip: true` with unmirrored coordinates.
- Run `python scripts/rank.py turn.json --out picks.json` from the skill folder with the linked annotations saved locally. Run without `--out` for stdout. Candidates in `rejected` are excluded from ranking.

The [crop solver](../scripts/align.py) fits translation and uniform scale while covering the canvas. `cost` is 100 times the sum of landmark RMS error and displacement RMS error, divided by canvas diagonal. Lower values indicate a closer fit. Review `edge_clamped`, `unconstrained_zoom` and individual errors. A winner can still be a poor cut. Try an intermediate crop or change the shot. Transfer the selected `shot_fields` into the [edit plan](render.md) and verify at normal speed. This tool scores your measurements. It cannot infer anatomical correspondence or identify a character.
