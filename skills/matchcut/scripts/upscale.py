#!/usr/bin/env python3
"""Restore finished SDR edits at 2×. Preserve every frame and copy the AAC packets."""

import argparse
import json
import math
import os
import subprocess as sp
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np

from sr_audit import _packets as packets, audit, probe
from sr_models import Restorer, check_weights

FF = ["ffmpeg", "-nostdin", "-v", "error", "-xerror"]
COLOR = [
    "-color_range",
    "tv",
    "-colorspace",
    "bt709",
    "-color_trc",
    "bt709",
    "-color_primaries",
    "bt709",
    "-chroma_sample_location",
    "left",
]


def movie_timescale(path):
    """Read mvhd without loading mdat. Match MP4 edit-list rounding on AAC copy."""
    with Path(path).open("rb") as f:
        limit = os.fstat(f.fileno()).st_size
        for wanted in (b"moov", b"mvhd"):
            while True:
                start = f.tell()
                if start + 8 > limit:
                    raise ValueError("expected an MP4/MOV master with a movie timescale")
                header = f.read(8)
                size = int.from_bytes(header[:4], "big")
                if size == 1:
                    size = int.from_bytes(f.read(8), "big")
                elif size == 0:
                    size = limit - start
                end = start + size
                if end < f.tell() or end > limit:
                    raise ValueError("invalid MP4 box length")
                if header[4:] == wanted:
                    limit = end
                    break
                f.seek(end)
        version = f.read(1)
        # FullBox flags, then creation and modification time (32 or 64 bits each).
        if version not in (b"\x00", b"\x01"):
            raise ValueError("unknown movie header version")
        f.seek(3 + (16 if version[0] else 8), 1)
        if f.tell() + 4 > limit:
            raise ValueError("truncated movie header")
        scale = int.from_bytes(f.read(4), "big")
        if not 0 < scale <= 2**31 - 1:
            raise ValueError("unsupported MP4 movie timescale")
        return scale


def source_spec(path, allow_small=False, assume=False):
    streams = probe(path)["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if (
        len(video) != 1
        or len(audio) > 1
        or len(streams) != 1 + len(audio)
        or (audio and (audio[0]["codec_name"] != "aac" or audio[0].get("start_pts") != 0))
    ):
        raise ValueError(
            "use a finished video with at most one zero-start AAC track and no other streams"
        )
    v = video[0]
    w, h = v["width"], v["height"]
    if sorted((w, h)) != [1080, 1920] and not (
        allow_small and min(w, h) >= 32 and max(w, h) <= 1920 and w * h <= 1920 * 1080
    ):
        raise ValueError("expected 1080×1920 or 1920×1080, use --allow-small for smaller 2× tests")
    if (
        w % 2
        or h % 2
        or v["pix_fmt"] != "yuv420p"
        or v.get("sample_aspect_ratio", "1:1") != "1:1"
        or v.get("field_order", "progressive") not in ("progressive", "unknown")
        or v.get("chroma_location", "left") not in ("left", "unspecified")
        or any(d.get("rotation", 0) for d in v.get("side_data_list", []))
        or float(v.get("tags", {}).get("rotate", 0))
    ):
        raise ValueError("expected upright progressive square-pixel 8-bit left-sited YUV420p")
    for name in ("color_space", "color_range", "color_transfer", "color_primaries"):
        value = v.get(name)
        if value in (None, "unknown", "unspecified"):
            if name in ("color_space", "color_range") and not assume:
                raise ValueError(f"unknown {name}: verify source before --assume-bt709")
        elif value != ("tv" if name == "color_range" else "bt709"):
            raise ValueError(f"unsupported source {name}={value}, do not relabel HDR or full range")
    rate = Fraction(v["avg_frame_rate"])
    timeline = packets(path, v)
    if rate <= 0 or any(
        t * rate != i or duration * rate != 1 for i, (t, duration, _) in enumerate(timeline)
    ):
        raise ValueError(
            "need zero-start constant frame intervals, preserve VFR in a timestamp-aware workflow"
        )
    return dict(
        width=w,
        height=h,
        fps=str(rate),
        frames=len(timeline),
        audio=bool(audio),
        scale=Fraction(v["time_base"]).denominator,
        movie_scale=movie_timescale(path),
    )


def validate(plan, width, height, frames):
    fields = {"restored", "film_at", "cuts", "roi", "samples"}
    if not isinstance(plan, dict) or set(plan) - fields:
        raise ValueError(f"expected fields from {sorted(fields)}")
    if type(plan.get("restored", False)) is not bool:
        raise ValueError("restored must be boolean")

    def frame(n):
        if type(n) is not int or not 0 <= n < frames:
            raise ValueError(f"frame index {n!r} outside 0..{frames-1}")

    def point(p, length):
        if not isinstance(p, list) or len(p) != length:
            raise ValueError("expected [frame,x,y] for samples or [frame,x,y,size] for ROI")
        frame(p[0])
        if (
            any(type(x) not in (int, float) or not math.isfinite(x) for x in p[1:])
            or not 0 <= p[1] < width
            or not 0 <= p[2] < height
            or (length == 4 and p[3] <= 0)
        ):
            raise ValueError(f"invalid source coordinates {p!r}")

    if "film_at" in plan:
        frame(plan["film_at"])
    for field in ("roi", "cuts", "samples"):
        if not isinstance(plan.get(field, []), list):
            raise ValueError(f"{field} must be a list")
    for n in plan.get("cuts", []):
        frame(n)
    for p in plan.get("samples", []):
        point(p, 3)
    end = -1
    for track in plan.get("roi", []):
        if not isinstance(track, list) or not track:
            raise ValueError("each ROI track needs at least one key")
        for key in track:
            point(key, 4)
            if key[0] <= end:
                raise ValueError("ROI frames must be strictly increasing across tracks")
            end = key[0]


def parameters(plan, n):
    switch = plan.get("film_at")
    film = int(switch is not None and n >= switch)
    strength = ((0.66, 0.74) if plan.get("restored") else (0.75, 0.84))[film]
    reset = n == 0 or n == switch or n in plan.get("cuts", [])
    roi = None
    for track in plan.get("roi", []):
        first, last = track[0][0], track[-1][0]
        if first <= n <= last:
            keys = np.asarray(track).T
            fade = min(1, (n - first + 1) / 5, (last - n + 2) / 5)
            roi = (*(float(np.interp(n, keys[0], a)) for a in keys[1:]), fade)
            break
    return strength, reset, roi


def writer(spec, encoder):
    if encoder == "hevc_videotoolbox":
        opts = ["-q:v", "72", "-spatial_aq", "1", "-bf", "2", "-pix_fmt", "p010le"]
    else:
        opts = [
            "-crf",
            "14",
            "-preset",
            "medium",
            "-x265-params",
            "log-level=error",
            "-pix_fmt",
            "yuv420p10le",
        ]
    return [
        "-vf",
        "setsar=1",
        "-c:v",
        encoder,
        "-profile:v",
        "main10",
        "-tag:v",
        "hvc1",
        *opts,
        "-g",
        str(max(1, round(2 * Fraction(spec["fps"])))),
        *COLOR,
        "-video_track_timescale",
        str(spec["scale"]),
        "-movie_timescale",
        str(spec["movie_scale"]),
        "-fps_mode",
        "passthrough",
        "-movflags",
        "+faststart",
    ]


def encode(source, tmp, spec, plan, model, encoder):
    from sr_frame import Reconstruct

    w, h, count = spec["width"], spec["height"], spec["frames"]
    post = Reconstruct(w, h)
    read = FF + [
        "-noautorotate",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-pix_fmt",
        "yuv420p",
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    write = FF + [
        "-f",
        "rawvideo",
        "-pixel_format",
        "p010le",
        "-video_size",
        f"{2*w}x{2*h}",
        "-framerate",
        spec["fps"],
        *COLOR,
        "-i",
        "pipe:0",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0?",
        "-c:a",
        "copy",
        "-map_metadata",
        "-1",
        "-map_metadata:s",
        "-1",
        "-map_chapters",
        "-1",
        *writer(spec, encoder),
        str(tmp),
    ]
    # Retain the decoded buffer through all CPU/GPU operations. Even held
    # frames get their own output tick, regardless of codec residual noise.
    with sp.Popen(read, stdout=sp.PIPE) as dec, sp.Popen(write, stdin=sp.PIPE) as enc:
        try:
            for n in range(count):
                raw = dec.stdout.read(w * h * 3 // 2)
                if len(raw) != w * h * 3 // 2:
                    raise ValueError(f"source ended at frame {n}")
                strength, reset, roi = parameters(plan, n)
                image = post.apply(model, raw, n, strength, roi, reset)
                if enc.stdin.write(image) != image.nbytes:
                    raise OSError(f"short write at frame {n}")
                if n == 0 or (n + 1) % 48 == 0 or n + 1 == count:
                    print(f"{source.name} {n+1}/{count}", file=sys.stderr, flush=True)
            if dec.stdout.read(1):
                raise ValueError("decoded extra frames")
            enc.stdin.close()
            if dec.wait() or enc.wait():
                raise ValueError("decode or encode failed")
        finally:
            for p in (dec, enc):
                if p.poll() is None:
                    p.kill()
    return post.retries


def comparison(source, result, samples, spec, target):
    from PIL import Image

    # Address by presentation time. A single accurate-seek request at an
    # open GOP boundary can still start several pictures too late.
    w, h = min(360, spec["width"]), min(188, spec["height"])
    rows = []
    for n, x, y in samples:
        left = int(np.clip(x - w / 2, 0, spec["width"] - w)) // 2 * 2
        top = int(np.clip(y - h / 2, 0, spec["height"] - h)) // 2 * 2
        pair = []
        for factor, path in enumerate((source, result), 1):
            pts = int(n * spec["scale"] / Fraction(spec["fps"]))
            seek = float(max(0, n - 12) / Fraction(spec["fps"]))
            filters = (
                f"select=eq(pts\\,{pts}),crop={factor*w}:{factor*h}:{factor*left}:{factor*top},"
                f"scale={2*w}:{2*h}:in_range=tv:out_range=full:in_color_matrix=bt709:"
                "flags=lanczos+accurate_rnd+full_chroma_int,format=rgb24"
            )
            data = sp.check_output(
                FF
                + [
                    "-ss",
                    str(seek),
                    "-copyts",
                    "-i",
                    str(path),
                    "-frames:v",
                    "1",
                    "-vf",
                    filters,
                    "-f",
                    "rawvideo",
                    "-",
                ]
            )
            pair.append(np.frombuffer(data, np.uint8).reshape(2 * h, 2 * w, 3))
        rows.append(np.hstack(pair))
    Image.fromarray(np.vstack(rows)).save(target)


def run(args):
    plans = json.loads(args.plan.read_text(encoding="utf-8")) if args.plan else {}
    names = [file.name for file in args.sources]
    if not isinstance(plans, dict) or set(plans) - set(names):
        raise ValueError("plan keys must match input file names including extensions")
    if len({file.stem.casefold() for file in args.sources}) != len(names):
        raise ValueError("duplicate output stems, give inputs distinct names")
    if not 0 <= args.denoise <= 1:
        raise ValueError("denoise must be in [0,1]")
    jobs = []
    for path in args.sources:
        source = path.resolve(strict=True)
        spec = source_spec(source, args.allow_small, args.assume_bt709)
        plan = plans.get(path.name, {})
        validate(plan, spec["width"], spec["height"], spec["frames"])
        suffix = "-4K" if sorted((spec["width"], spec["height"])) == [1080, 1920] else "-2x"
        dest = args.out_dir / (path.stem + suffix + ".mp4")
        report = dest.parent / "qc" / (dest.stem + ".json")
        proof = report.with_suffix(".png") if plan.get("samples") else None
        for item in (dest, report, proof):
            if item and os.path.lexists(item):
                raise FileExistsError(f"refusing to replace {item}")
        jobs.append((source, spec, plan, dest, report, proof))
        print(
            json.dumps(
                dict(input=path.name, **spec, output=dest.name, tracks=len(plan.get("roi", []))),
                ensure_ascii=False,
            ),
            flush=True,
        )
    plus = any(job[2].get("roi") for job in jobs)
    if args.check:
        if args.weights:
            check_weights(args.weights, plus)
        return
    if not args.weights:
        raise ValueError("provide --weights DIR or set MATCH_CUT_SR_WEIGHTS")
    import cv2
    import torch

    cv2.setNumThreads(4)
    torch.set_num_threads(min(torch.get_num_threads(), 8))
    model = Restorer(args.weights, args.device, args.denoise, plus)
    print(f"Inference: {model.device}, encoder: {args.encoder}", file=sys.stderr)
    for source, spec, plan, dest, report, proof in jobs:
        report.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".sr-") as work:
            tmp = Path(work) / dest.name
            retries = encode(source, tmp, spec, plan, model, args.encoder)
            details = audit(source, tmp)
            details.update(
                source=source.name,
                output=dest.name,
                plan=plan,
                device=model.device,
                encoder=args.encoder,
                denoise=args.denoise,
                model_retries=retries,
            )
            if proof:
                comparison(source, tmp, plan["samples"], spec, Path(work) / "compare.png")
            info = Path(work) / "audit.json"
            info.write_text(
                json.dumps(details, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
            )
            # Same filesystem, no replacement even in a race with another job.
            os.link(tmp, dest)
            os.link(info, report)
            if proof:
                os.link(Path(work) / "compare.png", proof)
            print(f"Verified {dest}", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources", type=Path, nargs="+")
    local = Path(__file__).resolve().parents[1] / "weights"
    p.add_argument(
        "--weights",
        type=Path,
        default=os.getenv("MATCH_CUT_SR_WEIGHTS") or (local if local.is_dir() else None),
    )
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--plan", type=Path, help="JSON keyed by input filename")
    p.add_argument(
        "--check", action="store_true", help="validate sources, plan, names and supplied weights only"
    )
    p.add_argument("--device", choices=("cpu", "mps", "cuda", "auto"), default="auto")
    p.add_argument("--encoder", choices=("hevc_videotoolbox", "libx265"), default="libx265")
    p.add_argument("--denoise", type=float, default=0.16)
    p.add_argument(
        "--allow-small", action="store_true", help="also accept smaller 2x tests, never label them 4K"
    )
    p.add_argument(
        "--assume-bt709", action="store_true", help="confirmed BT.709 limited-range with missing tags"
    )
    try:
        run(p.parse_args())
    except (
        ValueError,
        ImportError,
        OSError,
        RuntimeError,
        sp.CalledProcessError,
        ZeroDivisionError,
    ) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
