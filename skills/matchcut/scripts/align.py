#!/usr/bin/env python3
"""Fit a uniform crop from corresponding landmarks. All points are normalized."""
import argparse
import json

import numpy as np


def solve(size, source, pairs, flip):
    canvas, original = np.asarray(size, float), np.asarray(source, float)
    if np.min([canvas, original]) <= 0:
        raise ValueError("Dimensions must be positive")
    pts = np.asarray(pairs, float)
    if len(pts) < 2 or not np.all((0 <= pts) & (pts <= 1)):
        raise ValueError("Mark at least two pairs of normalized points in [0,1]")
    target, incoming = pts[:, :2] * canvas, pts[:, 2:].copy()
    if flip:
        incoming[:, 0] = 1 - incoming[:, 0]
    incoming *= original
    a, b = target.mean(axis=0), incoming.mean(axis=0)
    delta = incoming - b
    if np.sum(delta**2) < 1 or np.sum((target - a) ** 2) < 1:
        raise ValueError("Choose distinct landmarks on each image")
    # Translation and a single scale preserve shape. No rotation, no limb warping.
    fit = np.sum((target - a) * delta) / np.sum(delta**2)
    if fit <= 0:
        raise ValueError("Landmarks contradict one another. Recheck sides, pose or shot")
    cover = np.max(canvas / original)
    scale = np.clip(fit, cover, cover * 16)
    zoom = round(float(scale / cover), 7)
    offset = np.clip(a - scale * b, canvas - scale * original, 0)
    projected = incoming * scale + offset
    residual = np.linalg.norm(projected - target, axis=1)
    return {
        "shot_fields": {
            "zoom": [zoom, zoom],
            "anchor": (a / canvas).round(7).tolist(),
            "focus": (b / original).round(7).tolist(),
            "flip": flip,
        },
        "unconstrained_zoom": round(float(fit / cover), 4),
        "pixels_per_source_pixel": round(float(scale), 4),
        "edge_clamped": not np.allclose(offset, a - scale * b),
        "errors_px": residual.round(2).tolist(),
        "rms_px": round(float(np.sqrt(np.mean(residual**2))), 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--size",
        type=int,
        nargs=2,
        metavar=("W", "H"),
        required=True,
        help="Final frame size, e.g. 1080 1920",
    )
    parser.add_argument(
        "--source-size",
        type=int,
        nargs=2,
        metavar=("W", "H"),
        required=True,
        help="Incoming image dimensions after orientation",
    )
    parser.add_argument(
        "--pair",
        type=float,
        nargs=4,
        required=True,
        action="append",
        metavar=("OUTPUT_X", "OUTPUT_Y", "SOURCE_X", "SOURCE_Y"),
        help="Repeat for each corresponding landmark, before any flip",
    )
    parser.add_argument("--flip", action="store_true", help="Mirror incoming image before fitting")
    args = parser.parse_args()
    try:
        print(json.dumps(solve(args.size, args.source_size, args.pair, args.flip), indent=2))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
