#!/usr/bin/env python3
"""Extract full-resolution upright RGB frames on the renderer's exact time grid."""
import argparse
import os
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

from render import frames, number, require, source


def extract(args):
    fps = Fraction(args.fps)
    require(1 <= fps <= 240, "fps outside 1..240")
    require(not os.path.lexists(args.out), f"Output already exists: {args.out}")
    item = dict(file=args.input, start=args.start)
    source(item, Path.cwd(), "video")
    number(args.frames, 1, 1000000, True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as folder:
        stage = Path(folder)
        size = None
        for i, frame in enumerate(frames(item, None, fps, args.frames, raw=True)):
            size = size or frame.size
            require(size == frame.size, f"Dimensions changed at frame {i}")
            frame.save(stage / f"{i:06d}.png")
        args.out.mkdir()
        for path in stage.iterdir():
            path.rename(args.out / path.name)
    print(f"{args.frames} frames at {fps} fps, {size[0]}x{size[1]} -> {args.out}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input")
    p.add_argument("--start", type=float, default=0.0, help="Source seconds")
    p.add_argument("--fps", required=True, help="Output rate, e.g. 48000/1001")
    p.add_argument("--frames", type=int, required=True)
    p.add_argument("--out", type=Path, required=True, help="New directory")
    try:
        extract(p.parse_args())
    except (ValueError, OSError, ArithmeticError, subprocess.CalledProcessError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
