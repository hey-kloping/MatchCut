#!/usr/bin/env python3
"""Find transient and optional visual cut candidates on a selected edit timeline."""

import argparse
import json
import math
import subprocess
from fractions import Fraction
from pathlib import Path

try:
    import numpy as np
except ImportError:
    raise SystemExit("Install NumPy first: python -m pip install numpy")


RATE = 24000
WINDOW = 1024
HOP = 120  # 5 ms, independent of the target frame rate
BANDS = ("low", "mid", "high")


def run(command):
    result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True)
    if result.returncode:
        error = result.stderr.decode(errors="replace").strip()
        raise ValueError(error or f"{command[0]} failed")
    return result.stdout


def decode(args, stream, options):
    return run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            *(["-copyts", "-start_at_zero", "-noaccurate_seek"] if stream == "0:V:0" else []),
            "-ss",
            f"{args.start:.6f}",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            str(args.input.resolve()),
            "-t",
            str(args.duration),
            "-map",
            stream,
            *options,
            "pipe:1",
        ]
    )


def local_median(values, radius):
    padded = np.pad(values, ((radius, radius), (0, 0)), mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, 2 * radius + 1, axis=0)
    return np.median(windows, axis=-1)


def point(start, seconds, frame, strength):
    return {
        "time_s": round(float(seconds), 6),
        "source_s": round(float(start + seconds), 6),
        "frame": int(frame),
        "strength": round(float(strength), 4),
    }


def transients(samples, args):
    """Positive spectral flux, without a tempo grid that could erase syncopation."""
    # Only use full windows. Padding outside the selection can create false hits.
    if len(samples) < WINDOW + HOP or np.max(np.abs(samples)) < 1e-6:
        return []
    frames = np.lib.stride_tricks.sliding_window_view(samples, WINDOW)[::HOP]
    taper = np.hanning(WINDOW)
    hz = np.fft.rfftfreq(WINDOW, 1 / RATE)
    edges = np.searchsorted(hz, [30, 180, 2500, 10000])
    flux = np.empty((len(frames), len(BANDS)))
    previous = np.zeros((1, len(hz)))
    # Bound the temporary FFT arrays even on longer source selections.
    for offset in range(0, len(frames), 512):
        block = frames[offset : offset + 512]
        magnitude = np.abs(np.fft.rfft(block * taper))
        delta = np.maximum(0, np.diff(magnitude, axis=0, prepend=previous))
        previous = magnitude[-1:]
        for band, (lo, hi) in enumerate(zip(edges, edges[1:])):
            flux[offset : offset + len(block), band] = np.linalg.norm(delta[:, lo:hi], axis=1)

    flux[0] = 0  # No earlier window is available to establish a change.
    # Normalize each band separately, with a shared floor to avoid amplifying
    # tiny leakage in quiet bands. Keep short hi-hats alongside louder kicks.
    baseline = local_median(flux, 24)
    excess = np.maximum(0, flux - 1.6 * baseline)
    if excess.max() < np.max(np.abs(samples)) * 0.1:
        return []
    scale = np.maximum(np.percentile(excess, 99, axis=0), excess.max(axis=0) * 0.9)
    scaled = excess / np.maximum(scale, excess.max() * 0.1)
    envelope = scaled.max(axis=1)
    peaks = np.flatnonzero(
        (envelope > 0.085)
        & (envelope > np.r_[0, envelope[:-1]])
        & (envelope >= np.r_[envelope[1:], 0])
    )
    # Keep the strongest detection within 40 ms and at most one per edit frame.
    selected = {}
    blocked = np.zeros(len(frames), dtype=bool)
    frame_count = math.ceil(len(samples) * args.fps / RATE)
    for i in peaks[np.argsort(-envelope[peaks])]:
        seconds = (int(i) * HOP + WINDOW // 2) / RATE
        if blocked[i]:
            continue
        frame = min(frame_count - 1, math.floor(seconds * float(args.fps) + 0.5))
        if frame in selected:
            continue
        blocked[max(i - 7, 0) : i + 8] = True
        strength = min(1.0, envelope[i])
        level = "strong" if strength >= 0.75 else "medium" if strength >= 0.4 else "weak"
        selected[frame] = {
            **point(args.start, seconds, frame, strength),
            "level": level,
            "band": BANDS[scaled[i].argmax()],
        }
    return [selected[f] for f in sorted(selected)]


def visual_cuts(args, candidates):
    """Find abrupt RGB changes relative to the surrounding camera motion."""
    raw = decode(
        args,
        "0:V:0",
        [
            "-vf",
            f"settb=AVTB,setpts=PTS-{int(args.start*1e6+.5)+2},fps={args.fps}:start_time=0:round=up,scale=64:36:flags=area",
            "-fps_mode",
            "passthrough",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
        ],
    )
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 64 * 36 * 3)
    if not len(frames):
        raise ValueError("No video frames in the selection")
    changes = np.zeros(len(frames))
    for pos in range(1, len(frames), 512):
        batch = frames[pos - 1 : pos + 512].astype(np.int16)
        changes[pos : pos + 512] = np.abs(np.diff(batch, axis=0)).mean(axis=1) / 255
    radius = max(2, round(float(args.fps) * 0.16))
    background = local_median(changes[:, None], radius)[:, 0]
    indices = np.flatnonzero(changes > np.maximum(0.085, 2.2 * background + 0.025))
    cuts = []
    audio_frames = np.array([c["frame"] for c in candidates])
    for i in indices:
        seconds = float(int(i) / args.fps)
        cut = point(args.start, seconds, i, changes[i])
        if len(audio_frames):
            nearest = audio_frames[np.abs(audio_frames - i).argmin()]
            cut["cut_minus_onset_frames"] = int(i - nearest)
        cuts.append(cut)
    lengths = np.diff([0, *indices, len(frames)])
    return {
        "frame_count": len(frames),
        "cuts": cuts,
        "cuts_per_second": round(len(cuts) * float(args.fps) / len(frames), 4),
        "shot_lengths_frames": lengths.tolist(),
        "median_shot_frames": float(np.median(lengths)),
    }


def analyze(args):
    metadata = json.loads(
        run(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-show_entries",
                "stream=codec_type:format=duration",
                "-of",
                "json",
                str(args.input.resolve()),
            ]
        )
    )
    available = metadata.get("format", {}).get("duration")
    if available is not None and available != "N/A":
        args.duration = min(args.duration, float(available) - args.start)
        if args.duration <= 0:
            raise ValueError("Selection starts beyond the end of the input")
    streams = {s["codec_type"] for s in metadata.get("streams", [])}
    if args.reference and "video" not in streams:
        raise ValueError("--reference requires a video stream")
    if "audio" not in streams and not args.reference:
        raise ValueError("No audio stream. Use --reference for video-only analysis")
    candidates = []
    if "audio" in streams:
        raw = decode(
            args,
            "0:a:0",
            [
                "-af",
                f"aresample={RATE}:first_pts=0",
                "-ac",
                "1",
                "-f",
                "f32le",
            ],
        )
        samples = np.frombuffer(raw, dtype="<f4")
        if not len(samples) and not args.reference:
            raise ValueError("No audio samples in the selection")
        candidates = transients(samples, args)
    report = {
        "start_s": args.start,
        "duration_s": round(args.duration, 6),
        "fps": str(args.fps),
        "has_audio": "audio" in streams,
        "candidates": candidates,
    }
    if args.reference:
        report["reference"] = visual_cuts(args, candidates)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--start", type=float, default=0.0, help="Start in source seconds")
    parser.add_argument("--duration", type=float, default=3.0, help="Selection length in seconds")
    parser.add_argument("--fps", default="30", help="Edit frame rate, e.g. 30 or 48000/1001")
    parser.add_argument("--out", type=Path, required=True, help="New JSON file")
    parser.add_argument("--reference", action="store_true", help="Also estimate visual cuts")
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error(f"Input file not found: {args.input}")
    if args.out.exists():
        parser.error(f"Refusing to overwrite {args.out}")
    if not math.isfinite(args.start) or args.start < 0:
        parser.error("--start must be finite and nonnegative")
    if not math.isfinite(args.duration) or args.duration <= 0:
        parser.error("--duration must be finite and positive")
    try:
        args.fps = Fraction(args.fps)
        if args.fps <= 0:
            raise ValueError
    except (ValueError, ZeroDivisionError):
        parser.error("--fps must be a positive number or fraction")
    try:
        report = analyze(args)
        with args.out.open("x", encoding="utf-8") as output:
            json.dump(report, output, indent=2, allow_nan=False)
            output.write("\n")
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
