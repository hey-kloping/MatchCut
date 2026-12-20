#!/usr/bin/env python3
"""Inspect a time window as a single contact sheet or synchronized A/B pairs."""

import argparse
import json
import math
import re
import subprocess
from collections import deque
from fractions import Fraction
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

try:
    from PIL import Image, ImageDraw
except ImportError:
    raise SystemExit("Install Pillow first: python -m pip install Pillow")


def number(value):
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError("expected seconds or a fraction such as 24000/1001")


def probe(path):
    if not path.is_file():
        raise ValueError(f"Input file not found: {path}")
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-select_streams",
            "V:0",
            "-show_entries",
            "stream=width,height,sample_aspect_ratio,duration,start_time:"
            "stream_side_data=rotation:stream_tags=rotate:format=start_time,duration",
            "-of",
            "json",
            str(path.resolve()),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"Could not probe {path}")
    info = json.loads(result.stdout)
    if not info.get("streams"):
        raise ValueError(f"No video stream in {path}")
    video = info["streams"][0]
    sar = video.get("sample_aspect_ratio", "1:1")
    ratio = video["width"] / video["height"]
    if sar not in ("N/A", "0:1", "0:0"):
        ratio *= float(Fraction(sar.replace(":", "/")))
    angle = float(video.get("tags", {}).get("rotate", 0))
    for item in video.get("side_data_list", []):
        angle = item.get("rotation", angle)
    if round(angle / 90) % 2:
        ratio = 1 / ratio
    end = None
    if "duration" in video:
        offset = float(video.get("start_time", 0)) - float(
            info.get("format", {}).get("start_time", 0)
        )
        end = round((float(video["duration"]) + offset) * 1_000_000)
    elif "duration" in info.get("format", {}):
        end = round(float(info["format"]["duration"]) * 1_000_000)
    return ratio, end


def decode(path, start, size):
    """Yield one resized RGB frame and its original presentation time in microseconds."""
    w, h = size
    # Seek to a preceding keyframe. A VFR frame may already be on screen at start.
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-loglevel",
        "info",
        "-copyts",
        "-start_at_zero",
        "-ss",
        f"{float(start):.6f}",
        "-noaccurate_seek",
        "-threads",
        "2",
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        str(path.resolve()),
        "-map",
        "0:V:0",
        "-vf",
        f"settb=AVTB,scale={w}:{h}:flags=area,setsar=1,format=rgb24,showinfo=checksum=0",
        "-fps_mode",
        "passthrough",
        "-threads:v",
        "1",
        "-f",
        "rawvideo",
        "-",
    ]
    stamps = Queue()
    tail = deque(maxlen=6)
    timing = re.compile(rb"\bn:\s*\d+\s+pts:\s*(-?\d+)")
    duration = re.compile(rb"\bduration:\s*(\d+)")

    def read_log(pipe):
        # Drain stderr concurrently to prevent a full pipe from blocking the decoder.
        try:
            for line in pipe:
                match = timing.search(line)
                if match:
                    length = duration.search(line)
                    stamps.put((int(match[1]), int(length[1]) if length else 0))
                elif b"showinfo" not in line:
                    tail.append(line.decode(errors="replace").strip())
        finally:
            stamps.put(None)

    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        reader = Thread(target=read_log, args=(proc.stderr,), daemon=True)
        reader.start()
        try:
            while True:
                data = proc.stdout.read(w * h * 3)
                if not data:
                    break
                try:
                    stamp = stamps.get(timeout=10)
                except Empty:
                    raise ValueError(f"Timed out waiting for frame timestamps in {path}") from None
                if stamp is None or len(data) != w * h * 3:
                    raise ValueError(f"Incomplete frame or missing timestamp in {path}")
                yield stamp[0], stamp[1], Image.frombytes("RGB", size, data)
            status = proc.wait()
            reader.join()
            if status:
                raise ValueError(f"FFmpeg failed for {path}: " + " ".join(tail))
        finally:
            if proc.poll() is None:
                proc.kill()
            reader.join()


def sample(path, start, size, end, ticks):
    """Use the last displayed frame at each tick, including repeated or held frames."""
    stream = decode(path, start, size)
    last = None
    try:
        upcoming = next(stream, None)
        for tick in ticks:
            # Match render.py when a rounded source PTS is used as the next start.
            while upcoming and upcoming[0] <= tick + 2:
                last = upcoming
                upcoming = next(stream, None)
            if upcoming is None and last and last[1]:
                end = last[0] + last[1]
            yield last if last and (end is None or tick < end) else None
    finally:
        stream.close()


def build(args):
    if args.out.exists() or args.out.is_symlink():
        raise ValueError(f"Output already exists: {args.out}")
    if args.out.suffix.lower() not in (".jpg", ".jpeg", ".png"):
        raise ValueError("Choose a .jpg or .png output")
    if args.fps <= 0 or args.duration <= 0 or args.start < 0:
        raise ValueError("Use a nonnegative start and positive duration and fps")
    if args.other_start is not None and (not args.compare or args.other_start < 0):
        raise ValueError("--other-start requires --compare and must be nonnegative")
    sources = [(args.input, args.start)]
    if args.compare:
        sources.append((args.compare, args.start if args.other_start is None else args.other_start))
    videos = [(p, t, *probe(p)) for p, t in sources]
    # Equal display boxes keep portrait and landscape comparisons undistorted.
    w, h = (180, 320) if all(v[2] < 0.85 for v in videos) else (272, 204)
    count = math.ceil(args.fps * args.duration)
    cols = min(count, (6 if w == 180 else 4) // len(videos))
    rows = (count + cols - 1) // cols
    step = (w + 2) * len(videos) + 6
    width, height = step * cols + 8, (h + 32) * rows + 32
    if width * height > 24_000_000 or height > 16000:
        raise ValueError("Sheet too large. Reduce --duration or --fps, or split the window")
    sheet = Image.new("RGB", (width, height), "#10131a")
    draw = ImageDraw.Draw(sheet)
    title = "A/B pairs    " if args.compare else ""
    draw.text((8, 7), title + "Sample time  /  Source PTS  (s)", fill="#eff4fa")
    for j, (path, start, ratio, end) in enumerate(videos):
        size = (max(1, min(w, round(h * ratio))), max(1, min(h, round(w / ratio))))
        # Match FFmpeg's half-up PTS rounding, e.g. 62562.5 us at 48000/1001 fps.
        ticks = [int(1_000_000 * (start + i / args.fps) + Fraction(1, 2)) for i in range(count)]
        seen = 0
        for i, frame in enumerate(sample(path, start, size, end, ticks)):
            x = 8 + (i % cols) * step + j * (w + 2)
            y = 28 + (i // cols) * (h + 32)
            label = ("AB"[j] + "  " if args.compare else "") + f"{ticks[i] / 1e6:.6f}"
            if frame:
                pts, _, image = frame
                sheet.paste(image, (x + (w - size[0]) // 2, y + (h - size[1]) // 2))
                label += f"  /  {pts / 1e6:.6f}"
                seen += 1
            else:
                label += "  /  no frame"
            if draw.textlength(label) > w - 4:
                label = label.replace("  /  ", "\n")
            draw.text((x + 2, y + h + 4), label, fill=("#86e4fa", "#ffc677")[j])
        if not seen:
            raise ValueError(f"No video frames in the requested interval for {path}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as output:
        sheet.save(
            output, format="PNG" if args.out.suffix.lower() == ".png" else "JPEG", quality=94
        )
    print(f"{args.out} ({count} samples per video, {width} x {height})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--start", type=number, default=Fraction(0), help="Start in seconds")
    parser.add_argument(
        "--duration", type=number, default=Fraction(2), help="Window length in seconds"
    )
    parser.add_argument(
        "--fps", type=number, default=Fraction(12), help="Sample rate, e.g. 24000/1001"
    )
    parser.add_argument(
        "--compare", type=Path, help="Show a second video on the right of each sample"
    )
    parser.add_argument(
        "--other-start", type=number, help="Second start in seconds (default: --start)"
    )
    parser.add_argument("--out", type=Path, required=True, help="New JPEG or PNG path")
    try:
        build(parser.parse_args())
    except (OSError, ValueError, ZeroDivisionError, OverflowError) as error:
        parser.error(str(error))
