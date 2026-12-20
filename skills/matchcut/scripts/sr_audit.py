#!/usr/bin/env python3
"""Verify a 2× SDR master against its source, including packets and decoded color."""
import argparse
import json
import subprocess as sp
from contextlib import contextmanager
from fractions import Fraction
from itertools import zip_longest
from pathlib import Path

import numpy as np


def _query(path, *options):
    try:
        data = sp.run(
            ["ffprobe", "-v", "error", "-of", "json", *options, str(Path(path).resolve())],
            capture_output=True,
            check=True,
        )
    except sp.CalledProcessError as exc:
        raise ValueError(f"ffprobe failed: {exc.stderr.decode(errors='replace').strip()}") from exc
    return json.loads(data.stdout)


def probe(path):
    """Return the usual ffprobe streams and format dictionaries."""
    return _query(path, "-show_streams", "-show_format")


def _streams(path):
    streams = probe(path)["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(video) != 1 or len(audio) > 1 or (audio and audio[0]["codec_name"] != "aac"):
        raise ValueError("Expected one video track and at most one AAC track")
    return video[0], audio[0] if audio else None


def _packets(path, track):
    audio = track["codec_type"] == "audio"
    args = [
        "-select_streams",
        "a:0" if audio else "v:0",
        "-show_entries",
        "packet=pts,duration,data_hash" if audio else "packet=pts,duration",
    ]
    if audio:
        args.extend(["-show_data_hash", "sha256"])
    packets = _query(path, *args).get("packets", [])
    tick = Fraction(track["time_base"])
    result = []
    for i, p in enumerate(packets):
        if "pts" not in p or "duration" not in p or (audio and not p.get("data_hash")):
            raise ValueError(f"Missing packet metadata for {track['codec_type']} packet {i}")
        result.append((p["pts"] * tick, p["duration"] * tick, p.get("data_hash")))
    if not result:
        raise ValueError(f"No {track['codec_type']} packets")
    # Compare video in presentation order, even when B-frame encoding order changed.
    return result if audio else sorted(result)


def _timing(source, output, left, right):
    kind = "video frame" if left["codec_type"] == "video" else "audio packet"
    a, b = _packets(source, left), _packets(output, right)
    for n, (before, after) in enumerate(zip_longest(a, b)):
        if before is None or after is None:
            raise ValueError(f"Missing or extra {kind} {n}")
        if before[:2] != after[:2]:
            raise ValueError(f"PTS or duration changed at {kind} {n}")
        if before[2] != after[2]:
            raise ValueError(f"SHA-256 changed at {kind} {n}")
    for field in ("start_pts", "duration_ts"):
        if field in left and field in right:
            if left[field] * Fraction(left["time_base"]) != right[field] * Fraction(
                right["time_base"]
            ):
                raise ValueError(f"{left['codec_type']} track {field} changed")
    return len(a)


@contextmanager
def _decode(path, width, height, audio):
    # FFmpeg streams one YUV proxy per picture and also fully decodes any sound.
    filters = (
        f"scale={width}:{height}:in_range=tv:out_range=tv:in_color_matrix=bt709:"
        "out_color_matrix=bt709:flags=area+accurate_rnd,format=yuv420p"
    )
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "4",
        "-noautorotate",
        "-i",
        str(Path(path).resolve()),
        "-map",
        "0:v:0",
        "-fps_mode",
        "passthrough",
        "-vf",
        filters,
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    if audio:
        cmd.extend(["-map", "0:a:0", "-f", "null", "-"])
    with sp.Popen(cmd, stdout=sp.PIPE) as proc:
        try:
            yield proc.stdout
            if proc.wait() != 0:
                raise ValueError(f"FFmpeg decode failed for {Path(path).name}")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()  # Reap before closing the pipe on a failed frame check.


def _compare(source, output, width, height, frames, audio):
    # 1080×1920 → 108×192 Y, 54×96 Cb/Cr. Keep the same sampling for both files.
    scale = min(0.1, 192 / max(width, height))
    w, h = (max(2, 2 * round(x * scale / 2)) for x in (width, height))
    area = w * h
    length = area * 3 // 2
    stats = {
        name: dict(
            mean_absolute_error=0.0,
            peak_mean_absolute_error=0.0,
            worst_frame=0,
            peak_mean_bias=0.0,
            peak_scanline_error=0.0,
            max_row_frame=0,
            large_scanlines=[],
        )
        for name in ("Y", "Cb", "Cr")
    }
    with _decode(source, w, h, audio) as a, _decode(output, w, h, audio) as b:
        for n in range(frames):
            original, master = a.read(length), b.read(length)
            if min(len(original), len(master)) != length:
                raise ValueError(f"Truncated decode at frame {n}")
            delta = np.frombuffer(master, np.uint8).astype(np.float32) - np.frombuffer(
                original, np.uint8
            )
            for name, plane in zip(stats, np.split(delta, [area, area * 5 // 4])):
                lines = plane.reshape(-1, w if name == "Y" else w // 2).mean(axis=1)
                row = int(np.abs(lines).argmax())
                peak = abs(float(lines[row]))
                mae, bias = float(np.abs(plane).mean()), abs(float(plane.mean()))
                if mae >= 1.9 or bias >= 1.5:
                    raise ValueError(f"Frame {n}, {name}: MAE {mae:.3f}, absolute bias {bias:.3f}")
                if peak > (2.5 if name == "Y" else 2.0):
                    raise ValueError(f"Frame {n}, {name}: proxy row {row} bias {peak:.3f}")
                s = stats[name]
                s["mean_absolute_error"] += mae / frames
                s["peak_mean_bias"] = max(bias, s["peak_mean_bias"])
                if mae > s["peak_mean_absolute_error"]:
                    s.update(peak_mean_absolute_error=mae, worst_frame=n)
                if peak > s["peak_scanline_error"]:
                    s.update(peak_scanline_error=peak, max_row_frame=n)
        if a.read(1) or b.read(1):
            raise ValueError(f"Unexpected decoded frame {frames}")
    return stats


def audit(source: Path, output: Path) -> dict:
    """Raise ValueError on a mismatch, or return a JSON-compatible report."""
    v, a = _streams(source)
    restored, sound = _streams(output)
    if (a is None) != (sound is None):
        raise ValueError("Audio track added or removed")
    if a and any(a[k] != sound[k] for k in ("sample_rate", "channels")):
        raise ValueError("Audio sample rate or channel count changed")
    for field in ("color_space", "color_primaries", "color_transfer", "color_range"):
        if v.get(field) not in (None, "unknown", "tv" if field == "color_range" else "bt709"):
            raise ValueError(f"Source {field} unsupported for limited-range BT.709 audit")
    expected = dict(
        width=2 * v["width"],
        height=2 * v["height"],
        codec_name="hevc",
        codec_tag_string="hvc1",
        profile="Main 10",
        pix_fmt="yuv420p10le",
        color_range="tv",
        color_space="bt709",
        color_transfer="bt709",
        color_primaries="bt709",
    )
    for key, value in expected.items():
        if restored.get(key) != value:
            raise ValueError(f"Expected output {key}={value}, got {restored.get(key)}")
    frames = _timing(source, output, v, restored)
    packets = _timing(source, output, a, sound) if a else 0
    metrics = _compare(source, output, v["width"], v["height"], frames, bool(a))
    return dict(
        frame_count=frames,
        duration=restored.get("duration"),
        size=Path(output).stat().st_size,
        codec=restored["codec_name"],
        pix_fmt=restored["pix_fmt"],
        width=restored["width"],
        height=restored["height"],
        audio_packets=packets,
        audio_packet_times_and_hashes_identical=True if a else None,
        verified_all_pts=True,
        frame_comparison=metrics,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.source, args.output), indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
