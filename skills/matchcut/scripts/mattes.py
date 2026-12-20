#!/usr/bin/env python3
"""Combine numbered PNG frames and bright-subject masks into straight RGBA cutouts."""

import argparse
import json
import math
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps


def names(folder):
    files = {p.name for p in folder.iterdir() if p.suffix.lower() == ".png" and p.is_file()}
    if not files:
        raise ValueError(f"No PNG frames in {folder}")
    return files


def sequences(args):
    frames = names(args.frames)
    ordered = sorted(frames)
    for i, name in enumerate(ordered):
        if name != f"{i:06d}.png":
            raise ValueError(f"Expected {i:06d}.png in {args.frames}, found {name}")
    edits = {}
    for folder in (args.masks, args.add, args.subtract):
        if folder is None:
            continue
        files = names(folder)
        if files - frames:
            raise ValueError(f"No matching frame for {folder / min(files - frames)}")
        if folder == args.masks and frames - files:
            raise ValueError(f"Missing mask: {folder / min(frames - files)}")
        edits[folder] = files
    return ordered, edits


def multiply(a, b):
    # Round once, keeping partially transparent source pixels partially transparent.
    product = np.asarray(a, dtype=np.uint16) * np.asarray(b)
    return Image.fromarray(((product + 127) // 255).astype("uint8"))


def read(path, size, mask=False):
    with Image.open(path, formats=["PNG"]) as im:
        if im.is_animated:
            raise ValueError(f"Expected a single-frame PNG: {path}")
        if size and im.size != size:
            raise ValueError(f"Expected {size}, got {im.size} at {path}")
        if not mask:
            if im.mode not in ("RGB", "RGBA"):
                raise ValueError(f"Expected RGB or RGBA: {path}")
            return im.convert("RGBA")
        if im.mode in ("1", "L") and "transparency" not in im.info:
            return im.convert("L")
        if im.mode in ("I", "I;16"):
            return Image.fromarray(np.rint(np.asarray(im) / 257).astype("uint8"))
        # Some paint tools export grayscale strokes as RGB on a transparent layer.
        r, g, b, alpha = im.convert("RGBA").split()
        if ImageChops.difference(r, g).getbbox() or ImageChops.difference(g, b).getbbox():
            raise ValueError(f"Expected a grayscale mask: {path}")
        return multiply(r, alpha)


def choke(matte, pixels):
    """Square erosion or dilation, using two 1D passes and no large filter kernel."""
    values = np.array(matte)
    combine = np.minimum if pixels > 0 else np.maximum
    for rows in (values, values.T):
        reach = 0
        radius = min(abs(pixels), len(rows) - 1)
        while reach < radius:
            # Extend each covered interval by combining it with overlapping neighbors.
            step = min(reach + 1, radius - reach)
            old = rows.copy()
            combine(rows[step:], old[:-step], out=rows[step:])
            combine(rows[:-step], old[step:], out=rows[:-step])
            reach += step
    return Image.fromarray(values)


def cutout(args, edits, name, size):
    frame = read(args.frames / name, size)
    matte = read(args.masks / name, frame.size, mask=True)
    if not matte.getbbox():
        raise ValueError(f"Empty mask: {args.masks / name}")
    if args.add and name in edits[args.add]:
        matte = ImageChops.lighter(matte, read(args.add / name, frame.size, mask=True))
    if args.subtract and name in edits[args.subtract]:
        correction = read(args.subtract / name, frame.size, mask=True)
        matte = multiply(matte, ImageOps.invert(correction))
    if args.choke:
        matte = choke(matte, args.choke)
    if args.feather:
        matte = matte.filter(ImageFilter.GaussianBlur(args.feather))
    frame.putalpha(multiply(matte, frame.getchannel("A")))
    frame.info.clear()
    return frame


def measure(frame, index, previous):
    alpha = frame.getchannel("A")
    bbox = alpha.getbbox()
    if not bbox:
        raise ValueError(f"Empty cutout at {index:06d}.png after corrections and source alpha")
    w, h = frame.size
    sides = ("left", "top", "right", "bottom")
    edges = [side for side, x, edge in zip(sides, bbox, (0, 0, w, h)) if x == edge]
    # Axis sums avoid allocating full-resolution coordinate grids.
    a = np.asarray(alpha)
    total = float(a.sum())
    center = [float(np.arange(n) @ a.sum(axis=i) / total) for i, n in enumerate((w, h))]
    area = total / 255
    flags = []
    if area >= w * h * 0.70:
        flags.append("large_mask")
    if previous:
        ratio = area / previous["area_px"]
        if ratio > 1.5 or ratio < 1 / 1.5:
            flags.append("area_jump")
        if math.dist(center, previous["centroid"]) > 0.15 * math.hypot(w, h):
            flags.append("centroid_jump")
    return {
        "frame": index,
        "bbox": bbox,
        "edges": edges,
        "area_px": round(area, 5),
        "centroid": [round(v, 3) for v in center],
        "flags": flags,
    }


def export(args):
    if args.out.exists() or args.out.is_symlink():
        raise ValueError(f"Output already exists: {args.out}")
    if not math.isfinite(args.feather) or args.feather < 0:
        raise ValueError("--feather must be finite and nonnegative")
    files, edits = sequences(args)
    count = min(len(files), 20)
    picks = set(np.linspace(0, len(files) - 1, count, dtype=int))
    cols = min(count, 5)
    sheet = Image.new("RGB", (cols * 244, math.ceil(count / cols) * 224), "#171721")
    draw = ImageDraw.Draw(sheet)
    records = []
    size = None
    sample = 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    # A bad late frame must not leave an apparently usable partial sequence.
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        stage = Path(tmp)
        (stage / "rgba").mkdir()
        for i, name in enumerate(files):
            frame = cutout(args, edits, name, size)
            size = frame.size
            record = measure(frame, i, records[-1] if records else None)
            records.append(record)
            frame.save(stage / "rgba" / name)
            if i in picks:
                x, y = 4 + sample % cols * 244, 4 + sample // cols * 224
                frame.thumbnail((236, 192), Image.Resampling.LANCZOS)
                draw.rectangle((x, y, x + 235, y + 191), fill="#c9228d")
                pos = (x + (236 - frame.width) // 2, y + (192 - frame.height) // 2)
                sheet.paste(frame, pos, frame.getchannel("A"))
                label = f"{i:06d}  " + "  ".join(record["flags"])
                draw.text((x, y + 197), label, fill="#ffcc66" if record["flags"] else "white")
                sample += 1
        sheet.save(stage / "proof.jpg", quality=95, subsampling=0)
        report = {"size": size, "frame_count": len(records), "frames": records}
        (stage / "qc.json").write_text(json.dumps(report) + "\n", encoding="utf-8")
        args.out.mkdir()
        for item in stage.iterdir():
            item.rename(args.out / item.name)
    flagged = sum(bool(r["flags"]) for r in records)
    print(f"{args.out} ({len(files)} RGBA frames, {flagged} flagged for review)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=Path, required=True, help="RGB or RGBA from 000000.png")
    parser.add_argument("--masks", type=Path, required=True, help="Same-name grayscale PNGs")
    parser.add_argument("--out", type=Path, required=True, help="New directory")
    parser.add_argument("--add", type=Path, help="Optional partial sequence to restore details")
    parser.add_argument("--subtract", type=Path, help="Optional partial sequence to erase details")
    parser.add_argument("--choke", type=int, default=0, help="Shrink by pixels, negative to expand")
    parser.add_argument("--feather", type=float, default=0, help="Gaussian radius in pixels")
    try:
        export(parser.parse_args())
    except (OSError, ValueError, OverflowError, Image.DecompressionBombError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
