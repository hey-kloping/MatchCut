#!/usr/bin/env python3
"""Place hand-picked layer events near audio transients. See references/layers.md."""

import argparse
import json
from fractions import Fraction
from pathlib import Path


def integer(n, name):
    if type(n) is not int:
        raise ValueError(f"{name} must be an integer frame number")
    return n


def schedule(report, score, at):
    fps = Fraction(report["fps"])
    if fps <= 0 or not report["has_audio"] or not isinstance(score, list) or not score:
        raise ValueError("Need an audio report and a nonempty list of events")
    candidates = report["candidates"]
    cues = {}
    for event in score:
        if not isinstance(event, dict) or event.keys() - {
            "name",
            "layer",
            "near",
            "radius",
            "action",
        }:
            raise ValueError(f"Invalid event: {event}")
        name = event["name"]
        if not all(
            isinstance(event[k], str) and event[k].strip() for k in ("name", "layer", "action")
        ):
            raise ValueError("name, layer, action must be nonempty strings")
        if name in cues:
            raise ValueError(f"Duplicate event name: {name}")
        near = integer(event["near"], "near")
        radius = integer(event.get("radius", 1), "radius")
        if near < 0 or near >= float(report["duration_s"]) * float(fps) or radius < 0:
            raise ValueError(f"{name}: event outside analysis or negative radius")
        # Distance first. A louder neighbouring beat must not steal an authored event.
        hit = min(
            (c for c in candidates if abs(c["frame"] - near) <= radius),
            key=lambda c: (abs(c["frame"] - near), -c["strength"]),
            default=None,
        )
        frame = at + (hit["frame"] if hit else near)
        if frame < 0:
            raise ValueError(f"{name}: before frame 0, check --at")
        for other in cues.values():
            if other["layer"] == event["layer"] and other["frame"] == frame:
                raise ValueError(
                    f"{name}: same layer and frame as {other['name']}, merge or lock events"
                )
        cues[name] = dict(event, frame=frame, delta=frame - at - near, hit=hit)
    return {"fps": str(fps), "at": at, "start_s": report["start_s"], "cues": cues}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("hits", type=Path, help="JSON from rhythm.py")
    p.add_argument("score", type=Path, help="JSON array of {name, near, layer, action, radius?}")
    p.add_argument("--at", type=int, default=0, help="Timeline frame of analyzed excerpt start")
    p.add_argument("--out", type=Path, required=True, help="New JSON file")
    args = p.parse_args()
    try:
        result = schedule(
            json.loads(args.hits.read_text(encoding="utf-8")),
            json.loads(args.score.read_text(encoding="utf-8")),
            args.at,
        )
        for cue in result["cues"].values():
            source = cue["hit"]["band"] if cue["hit"] else "manual"
            print(f"{cue['frame']:6} {source:6} {cue['layer']} / {cue['action']}")
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
