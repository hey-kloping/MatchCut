#!/usr/bin/env python3
"""Opt in to an upright 1080p BT.709 SDR working copy before 2× restoration."""

import argparse
import json
import os
import subprocess as sp
import tempfile
from fractions import Fraction
from pathlib import Path

from sr_audit import probe
from upscale import COLOR, FF, source_spec

LOCAL = ["-protocol_whitelist", "file"]
STRIP = ["-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1"]


def tracks(source, audio_index, mute):
    info = sp.check_output([
        "ffprobe", "-v", "error", *LOCAL, "-show_streams", "-of", "json", str(source)
    ])
    streams = json.loads(info)["streams"]
    video = [
        s for s in streams if s["codec_type"] == "video"
        and not s.get("disposition", {}).get("attached_pic")
    ]
    if len(video) != 1:
        raise ValueError("Supply a single video angle")
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if mute or (not audio and audio_index is None):
        return video[0], None
    if len(audio) > 1 and audio_index is None:
        raise ValueError("Choose a zero-based --audio-index or use --mute")
    index = 0 if audio_index is None else audio_index
    if not 0 <= index < len(audio):
        raise ValueError(f"No audio track {index}")
    if "start_pts" not in video[0] or "start_pts" not in audio[index]:
        raise ValueError("Unknown stream timing. Align audio first or use --mute")
    return video[0], audio[index]["index"]


def layout(v):
    """Fit the display aspect ratio after FFmpeg's default autorotation."""
    sar = v.get("sample_aspect_ratio", "1:1")
    aspect = Fraction(v["width"], v["height"]) * Fraction(sar.replace(":", "/"))
    rotation = float(v.get("tags", {}).get("rotate", 0))
    for side in v.get("side_data_list", []):
        if "rotation" in side:
            rotation = float(side["rotation"])
    if rotation % 90 or aspect <= 0:
        raise ValueError("Correct unusual rotation or pixel aspect ratio first")
    if rotation % 180:
        aspect = 1 / aspect
    w, h = (1080, 1920) if aspect < 1 else (1920, 1080)
    scaled_w = min(w, 2 * round(h * aspect / 2))
    scaled_h = min(h, 2 * round(w / aspect / 2))
    if min(scaled_w, scaled_h) < 2:
        raise ValueError("Unsupported aspect ratio")
    return w, h, scaled_w, scaled_h


def filters(v, fps, assume):
    if v.get("field_order", "unknown") not in ("progressive", "unknown"):
        raise ValueError("Deinterlace the source first")
    if not v["pix_fmt"].startswith(("yuv4", "yuvj", "nv12", "p010")):
        raise ValueError("Supply a YUV SDR export without transparency")
    side = str(v.get("side_data_list", [])).lower()
    if (any(x in side for x in ("dovi", "dolby vision", "mastering display", "content light", "hdr"))
            or v.get("codec_tag_string") in ("dvh1", "dvhe")):
        raise ValueError("Tone-map HDR to a reviewed BT.709 SDR master first")
    for key in ("color_transfer", "color_primaries", "color_space", "color_range"):
        value = v.get(key)
        if value in (None, "unknown", "unspecified"):
            if not assume:
                raise ValueError(f"Missing {key}. Verify BT.709 limited SDR before --assume-bt709")
        elif value not in (("tv", "pc") if key == "color_range" else ("bt709",)):
            raise ValueError(f"Unsupported {key}={value}. Convert to BT.709 SDR and tone-map HDR first")
    source_range = "pc" if v.get("color_range") == "pc" else "tv"
    w, h, sw, sh = layout(v)
    return (
        f"setpts=PTS-STARTPTS,fps={fps}:start_time=0:round=near,"
        f"scale={sw}:{sh}:flags=lanczos+accurate_rnd:in_range={source_range}:out_range=tv:"
        "in_color_matrix=bt709:out_color_matrix=bt709:out_h_chr_pos=0:out_v_chr_pos=128,"
        f"format=yuv420p,setsar=1,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,"
        "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"
    )


def normalize(source, output, fps, audio_index=None, mute=False, assume=False):
    source, output = Path(source).resolve(strict=True), Path(output).absolute()
    if not source.is_file() or output.suffix.lower() != ".mp4":
        raise ValueError("Use a local input and an .mp4 output")
    if os.path.lexists(output):
        raise FileExistsError(f"Choose a new output path: {output}")
    rate = Fraction(str(fps))
    if not 1 <= rate <= 240 or rate.numerator > 1_000_000:
        raise ValueError("Choose 1–240 fps using an exact rate such as 30000/1001")
    video, audio = tracks(source, audio_index, mute)
    vf = filters(video, rate, assume)
    w, h, sw, sh = layout(video)
    print(f"Picture {sw}×{sh} on {w}×{h} at {rate} fps, "
          + ("no audio" if audio is None else f"stereo AAC from stream {audio}"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as d:
        clean = Path(d) / "picture.mp4"
        mp4 = ["-movie_timescale", "48000", "-movflags", "+faststart"]
        sp.run([
            *FF, *LOCAL, "-i", str(source), "-map", f"0:{video['index']}", *STRIP,
            "-vf", vf, "-fps_mode", "passthrough", "-c:v", "libx264", "-crf", "13",
            "-preset", "fast", "-threads", "4", *COLOR, *mp4, str(clean),
        ], check=True)
        picture = source_spec(clean)
        if (picture["width"], picture["height"], picture["fps"]) != (w, h, str(rate)):
            raise ValueError("Unexpected normalized geometry or frame rate")
        final, result = clean, picture
        if audio is not None:
            # Anchor sound to the first picture on the source timeline. Do the mux
            # after counting frames so even a short audio stream keeps the full cut.
            start = video["start_pts"] * Fraction(video["time_base"])
            duration = picture["frames"] / rate
            samples = round(duration * 48000)
            af = (
                f"asetpts=PTS-({start})/TB,aresample=48000:async=1:first_pts=0,"
                f"apad=whole_len={samples},atrim=end_sample={samples}"
            )
            final = Path(d) / "mux.mp4"
            sp.run([
                *FF, "-copyts", "-i", str(clean), *LOCAL, "-i", str(source),
                "-map", "0:v:0", "-map", f"1:{audio}", *STRIP, "-c:v", "copy",
                "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "256k",
                *mp4, str(final),
            ], check=True)
            result = source_spec(final)
            if not result["audio"] or any(
                result[k] != picture[k] for k in ("frames", "fps", "width", "height")
            ):
                raise ValueError("Unexpected tracks or frame timing after audio mux")
            sound = next(s for s in probe(final)["streams"] if s["codec_type"] == "audio")
            if abs(Fraction(sound["duration"]) - duration) > Fraction(1, 500):
                raise ValueError("Audio duration differs from the picture by over 2 ms")
        sp.run([*FF, "-i", str(final), "-f", "null", "-"], check=True)
        os.link(final, output)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, required=True, help="New MP4 on a filesystem with hard links")
    p.add_argument("--fps", required=True, help="Target constant rate, e.g. 48000/1001")
    p.add_argument("--assume-bt709", action="store_true", help="Confirmed missing BT.709 limited tags")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--audio-index", type=int, help="Zero-based audio track to keep")
    group.add_argument("--mute", action="store_true", help="Drop all audio")
    args = p.parse_args()
    try:
        result = normalize(args.source, args.out, args.fps, args.audio_index,
                           args.mute, args.assume_bt709)
        print(f"Verified {result['frames']} frames → {args.out}")
    except (OSError, ArithmeticError, ValueError, KeyError, sp.CalledProcessError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
