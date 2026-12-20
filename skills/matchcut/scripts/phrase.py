#!/usr/bin/env python3
"""Plan complete beat groups from a verified pulse and first beat. No beat detection."""
import argparse
import json
from fractions import Fraction
from pathlib import Path


def nearest(q):
    return int(q + Fraction(1, 2))


def schedule(bpm, fps, group=8, groups=1, at=0, pickup=0, divide=4):
    tempo, rate, delay = (Fraction(str(x)) for x in (bpm, fps, pickup))
    if tempo <= 0 or not 1 <= rate <= 240 or delay < 0:
        raise ValueError("Use positive BPM, 1–240 fps and non-negative pickup seconds")
    if not all(type(v) is int for v in (group, groups, at, divide)):
        raise ValueError("Use integer group, groups, at and divide")
    if at < 0 or min(group, groups, divide) < 1 or group * groups * divide > 100000:
        raise ValueError("Use non-negative at, positive counts and at most 100000 subdivisions")
    period = 60 / tempo
    if rate * period < 1:
        raise ValueError("At least one video frame is needed per beat")
    count = groups * group
    beats = []
    for i in range(count):
        instant = delay + i * period
        frame = nearest(instant * rate)
        beats.append({
            "beat": i + 1, "group": 1 + i // group, "in_group": 1 + i % group,
            "seconds": round(float(instant), 9), "near": frame, "frame": at + frame,
            "subdivisions": [nearest((instant + period * d / divide) * rate)
                             for d in range(1, divide)]
        })
    edge = delay + count * period
    length = nearest(edge * rate)
    return {
        "fps": str(rate), "bpm": str(tempo), "at": at, "pickup": float(delay),
        "group": group, "groups": groups, "divide": divide, "beats": beats,
        "last_beat_frame": beats[-1]["frame"], "frames": length,
        "end_exclusive": at + length, "end_seconds_local": round(float(edge), 9),
        "end_sample_local_48000": nearest(edge * 48000),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bpm", required=True, help="Measured constant tempo, e.g. 110")
    p.add_argument("--fps", required=True, help="Timeline rate, e.g. 48000/1001")
    p.add_argument("--at", type=int, default=0, help="Global frame of the excerpt start")
    p.add_argument("--pickup", default="0", help="Seconds from excerpt start to beat 1")
    p.add_argument("--group", type=int, default=8, help="Beats per group")
    p.add_argument("--groups", type=int, default=1, help="Number of complete groups")
    p.add_argument("--divide", type=int, default=4, help="Equal parts per beat")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        plan = schedule(a.bpm, a.fps, a.group, a.groups, a.at, a.pickup, a.divide)
        with a.out.open("x", encoding="utf-8") as f:
            json.dump(plan, f, indent=2, allow_nan=False)
            f.write("\n")
        print(f"Last beat at frame {plan['last_beat_frame']}, "
              f"stop before frame {plan['end_exclusive']} ({plan['frames']} frames)")
    except (OSError, ValueError, ArithmeticError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
