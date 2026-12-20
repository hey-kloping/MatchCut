"""Rank annotated match cuts by framing and motion. No pose model or network."""
import argparse
import json
from pathlib import Path

import numpy as np

from align import solve


def matrix(data, shape, name, limit=1):
    arr = np.asarray(data, dtype=float)
    if (arr.shape != shape or not np.all(np.isfinite(arr)) or
            np.any(arr < 0) or np.any(arr > limit)):
        raise ValueError(f"Invalid {name}, expected shape {shape} in [0,{limit}]")
    return arr


def dimensions(data):
    size = matrix(data, (2,), "size", 65536)
    if np.min(size) < 1 or (size != size.astype(int)).any():
        raise ValueError("Positive whole pixel dimensions required")
    return size


def rank(spec):
    """Pairs use the same landmark order and time interval on each side."""
    canvas = dimensions(spec["size"])
    target = spec["target"]
    shape = (len(target), 2)
    target = matrix(target, shape, "target")
    previous = matrix(spec["previous"], shape, "previous")
    motion = (target - previous) * canvas
    diagonal = np.linalg.norm(canvas)
    results, rejected = [], []
    if not isinstance(spec["candidates"], list) or not spec["candidates"]:
        raise ValueError("Provide a nonempty candidates array")
    names = set()
    for item in spec["candidates"]:
        name = item["name"]
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("Give every candidate a unique name")
        names.add(name)
        if "phase" in spec and item.get("phase") != spec["phase"]:
            rejected.append(dict(name=name, reason="different or missing action phase"))
            continue
        size = dimensions(item["size"])
        start = matrix(item["points"], shape, "points")
        follow = matrix(item["following"], shape, "following")
        flip = item.get("flip", False)
        if type(flip) is not bool:
            raise ValueError("flip must be a boolean")
        try:
            fit = solve(canvas, size, np.column_stack([target, start]), flip)
        except ValueError as error:
            rejected.append(dict(name=name, reason=str(error)))
            continue
        scale = fit["shot_fields"]["zoom"][0] * np.max(canvas / size)
        incoming = (follow - start) * size * scale * ([-1, 1] if flip else [1, 1])
        mismatch = float(np.sqrt(np.mean(np.sum((incoming - motion)**2, axis=1))))
        # Measured distances, in percent of the output diagonal. Lower is closer.
        cost = (fit["rms_px"] + mismatch) * 100 / diagonal
        results.append(dict(name=name, cost=round(float(cost), 5),
                            motion_error_px=round(mismatch, 2), **fit))
    return {"ranked": sorted(results, key=lambda x: x["cost"]), "rejected": rejected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        result = rank(json.loads(args.annotations.read_text(encoding="utf-8")))
        text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
        if args.out:
            with args.out.open("x", encoding="utf-8") as f:
                f.write(text + "\n")
        else:
            print(text)
        if not result["ranked"]:
            parser.exit(1, "No usable candidates. Review the rejected list.\n")
    except (ArithmeticError, ValueError, OSError, KeyError, TypeError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
