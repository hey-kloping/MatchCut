#!/usr/bin/env python3
"""Render a frame-based match-cut timeline from local SDR media. See references/render.md."""
import argparse
import json
import math
import os
import shutil
import subprocess as sp
import sys
import tempfile
from contextlib import ExitStack, closing
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageOps

RATE = 48000
FF = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-xerror"]
LOCAL = ["-protocol_whitelist", "file,pipe"]
STILL = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(obj, allowed):
    require(isinstance(obj, dict), "Expected an object")
    extra = obj.keys() - set(allowed.split())
    require(not extra, f"Unexpected fields: {sorted(extra)}")


def number(n, lo, hi=math.inf, integer=False):
    require(
        type(n) in (float, int)
        and math.isfinite(n)
        and lo <= n <= hi
        and (not integer or isinstance(n, int)),
        f"Invalid {'integer' if integer else 'number'} {n!r} in [{lo}, {hi}]",
    )
    return n


def pair(v, lo=0, hi=1):
    require(isinstance(v, list) and len(v) == 2, f"Expected a pair: {v}")
    return tuple(number(n, lo, hi) for n in v)


@lru_cache(None)
def streams(path):
    return json.loads(
        sp.check_output(
            ["ffprobe", "-v", "error", *LOCAL, "-show_streams", "-of", "json", str(path)]
        )
    )["streams"]


def source(item, base, kind):
    require(isinstance(item["file"], str), "file must be a local path")
    path = (base / item["file"]).resolve()
    require(path.is_file(), f"Missing input {path}")
    item["file"] = path
    item["start"] = number(item.get("start", 0), 0)
    candidates = [
        s
        for s in streams(path)
        if s["codec_type"] == kind and not s.get("disposition", {}).get("attached_pic")
    ]
    require(candidates, f"No {kind} stream in {path}")
    if kind == "video":
        s = candidates[0]
        require(
            s.get("color_transfer") not in ("smpte2084", "arib-std-b67"),
            f"Tone-map HDR to SDR first: {path}",
        )
        if path.suffix.lower() in STILL:
            require(item["start"] == 0, "Still images start at 0")


DEFAULTS = {"rect": [0, 0, 1, 1], "focus": [0.5, 0.5], "zoom": 1, "opacity": 1, "amount": 1}
MASK_DEFAULTS = {"center": [0.5, 0.5], "scale": 1, "angle": 0}


def layer_value(name, value):
    if name == "center":
        return pair(value, -4, 5)
    if name == "scale":
        return number(value, 0, 32)
    if name == "angle":
        return number(value, -3600, 3600)
    if name == "rect":
        require(isinstance(value, list) and len(value) == 4, "Expected [left,top,right,bottom]")
        a, b, c, d = [number(n, -4, 5) for n in value]
        require(a < c and b < d, "layer.rect must have positive area")
        return a, b, c, d
    if name == "focus":
        return pair(value)
    return number(value, 1, 16) if name == "zoom" else number(value, 0, 1)


def curves_for(item, defaults, n):
    curves = {p: [(0, layer_value(p, item.get(p, v)))] for p, v in defaults.items()}
    prev = 0
    require(isinstance(item.get("keys", []), list), "keys must be an array")
    for key in item.get("keys", []):
        fields(key, "frame " + " ".join(defaults))
        prev = number(key["frame"], prev + 1, n - 1, True)
        require(len(key) > 1, "Empty key")
        for p in key.keys() - {"frame"}:
            curves[p].append((prev, layer_value(p, key[p])))
    return curves


def png_plan(item, base, n, mode):
    """A source map belongs to the cutout, never to the independently timed window."""
    if "file" in item:
        require("first" not in item, "first is a sequence index")
        require(isinstance(item["file"], str), "mask.file must be a PNG path")
        item["file"] = (base / item["file"]).resolve()
        paths = (item["file"],)
    else:
        require(isinstance(item["sequence"], str), "sequence must be a folder")
        folder = (base / item["sequence"]).resolve()
        item["sequence"] = folder
        if "frame_map" in item:
            require("first" not in item, "frame_map uses absolute PNG indices")
            indices = item["frame_map"]
            require(isinstance(indices, list) and len(indices) == n, "One index per output frame")
            prev = 0
            for index in indices:
                prev = number(index, prev, 999999, True)
        else:
            first = number(item.get("first", 0), 0, 999999 - n + 1, True)
            item["first"] = first
            indices = range(first, first + n)
        paths = (folder / f"{i:06d}.png" for i in indices)
    shape = None
    last = None
    for path in paths:
        if path == last:
            continue
        last = path
        with Image.open(path, formats=["PNG"]) as im:
            shape = shape or im.size
            require(
                im.mode == mode and not im.is_animated and im.size == shape
                and (mode != "L" or "transparency" not in im.info),
                f"Expected single {mode} PNG frame of size {shape}: {path}",
            )


def layer_plan(layer, base, total):
    fields(
        layer,
        "file start sequence first frame_map at frames label reveal blend keys mask "
        + " ".join(DEFAULTS),
    )
    at = number(layer["at"], 0, total - 1, True)
    n = number(layer["frames"], 1, total - at, True)
    require(("file" in layer) != ("sequence" in layer), "Choose file or sequence")
    if "file" in layer:
        require("first" not in layer and "frame_map" not in layer, "Indices require a sequence")
        source(layer, base, "video")
        name = layer["file"].name
    else:
        require("start" not in layer, "Use first instead of start for sequences")
        png_plan(layer, base, n, "RGBA")
        name = layer["sequence"].name
    if "mask" in layer:
        mask = layer["mask"]
        fields(mask, "file sequence first invert keys " + " ".join(MASK_DEFAULTS))
        require(("file" in mask) != ("sequence" in mask), "Choose mask.file or mask.sequence")
        require(isinstance(mask.get("invert", False), bool), "mask.invert must be boolean")
        png_plan(mask, base, n, "L")
        mask["curves"] = curves_for(mask, MASK_DEFAULTS, n)
    require(layer.get("reveal", "band") in ("band", "split", "up", "sides"), "Unknown reveal")
    require(layer.get("blend", "normal") in ("normal", "screen"), "Unknown blend")
    layer["curves"] = curves_for(layer, DEFAULTS, n)
    print(f"  + {at:6d}..{at+n-1:<6d} {layer.get('label', name)}")


def plan(file):
    data = json.loads(file.read_text(encoding="utf-8"))
    fields(data, "size fps shots audio layers")
    fps = Fraction(str(data["fps"]))
    require(1 <= fps <= 240, "fps outside 1..240")
    size = tuple(data["size"])
    require(
        len(size) == 2 and all(number(x, 2, 8192, True) % 2 == 0 for x in size),
        "size must be two even pixel counts",
    )
    shots = data["shots"]
    require(isinstance(shots, list) and shots, "No shots")
    total = 0
    for i, s in enumerate(shots):
        fields(
            s,
            "file start frames label focus end_focus anchor zoom flip wipe panel speed fast_forward",
        )
        source(s, file.parent, "video")
        n = number(s["frames"], 1, integer=True)
        s["speed"] = number(s.get("speed", 1), 1, 16)
        require(s["speed"] == 1 or s["file"].suffix.lower() not in STILL, "Speed requires video")
        require(isinstance(s.get("fast_forward", False), bool), "fast_forward must be boolean")
        require(not s.get("fast_forward") or s["speed"] > 1, "fast_forward needs speed > 1")
        s["focus"] = pair(s.get("focus", [0.5, 0.5]))
        s["end_focus"] = pair(s.get("end_focus", list(s["focus"])))
        s["anchor"] = pair(s.get("anchor", [0.5, 0.5]))
        s["zoom"] = pair(s.get("zoom", [1, 1]), 1, 16)
        require(isinstance(s.get("flip", False), bool), "flip must be boolean")
        if "wipe" in s:
            w = s["wipe"]
            fields(w, "kind frames center")
            require(
                i > 0 and w["kind"] in ("diagonal", "outside-in"),
                "A wipe needs a previous shot and a supported kind",
            )
            number(w["frames"], 1, min(n, 12), True)
            w["center"] = pair(w.get("center", [0.5, 0.5]))
        if "panel" in s:
            p = s["panel"]
            fields(p, "file rect")
            source(p, file.parent, "video")
            require(p["file"].suffix.lower() in STILL, "Use a still for panel")
            x, y, u, v = [number(a, 0, 1) for a in p["rect"]]
            p["rect"] = tuple(round(a * b) for a, b in zip((x, y, u, v), size * 2))
            left, top, right, bottom = p["rect"]
            require(left < right and top < bottom, "panel.rect must have positive area")
        print(
            f"{total:6d}..{total+n-1:<6d} {float(total/fps):8.3f}s  {s.get('label', s['file'].name)}"
        )
        total += n
    layers = data.get("layers", [])
    require(isinstance(layers, list), "layers must be an array")
    for layer in layers:
        layer_plan(layer, file.parent, total)
    tracks = data.get("audio", [])
    require(isinstance(tracks, list), "audio must be an array")
    for t in tracks:
        fields(t, "file start at frames gain_db fade_in fade_out")
        source(t, file.parent, "audio")
        at = number(t["at"], 0, total - 1, True)
        n = number(t["frames"], 1, total - at, True)
        t["gain_db"] = number(t.get("gain_db", 0), -120, 24)
        for key in ("fade_in", "fade_out"):
            t[key] = number(t.get(key, 0), 0)
        require(
            t["fade_in"] + t["fade_out"] <= float(n / fps) + 1e-9, "Fades exceed audio interval"
        )
    print(f"{total} frames at {fps} fps, {float(total/fps):.6f} s, {len(tracks)} audio layers")
    return size, fps, shots, tracks, total, layers


def crop(im, s, i, size):
    """Map a point on the source to an output anchor, clamping to valid pixels."""
    t = min(1, i / max(1, s["frames"] - 1))

    def interpolate(a, b):
        return a + (b - a) * t

    z = interpolate(*s["zoom"])
    scale = min(im.width / size[0], im.height / size[1]) / z
    w, h = (d * scale for d in size)
    x, y = (
        min(max(interpolate(a, b) * length - u * span, 0), length - span)
        for a, b, u, length, span in zip(s["focus"], s["end_focus"], s["anchor"], im.size, (w, h))
    )
    return im.resize(size, Image.Resampling.LANCZOS, box=(x, y, x + w, y + h))


def frames(s, size, fps, count, raw=False):
    path = s["file"]
    still = path.suffix.lower() in STILL
    # Match the frame visible at the requested instant, including held VFR frames.
    # Two microseconds absorb rounding of both PTS and fractional output ticks.
    start_us = int(s["start"] * 1_000_000 + 0.5)
    timing = f"settb=AVTB,setpts=PTS-{start_us + 2}"
    if s.get("speed", 1) != 1:
        # Scale source timestamps before sampling. Keep the keyframe pre-roll so a
        # held VFR frame at start survives. A finer time base avoids early rounding.
        timing = f"settb=1/100000000,setpts=(PTS-{(start_us + 2) * 100})/{s['speed']}"
    cmd = [
        *FF,
        *LOCAL,
        "-threads",
        "3",
        "-copyts",
        "-start_at_zero",
        "-ss",
        f"{start_us/1e6:.6f}",
        "-noaccurate_seek",
        "-i",
        str(path),
        "-map",
        "0:V:0",
        "-an",
        "-sn",
        "-vf",
        # PPM otherwise negotiates 16-bit RGB for 10-bit SDR footage.
        f"{timing},fps={fps}:start_time=0:round=up,scale=round(iw*sar):ih,setsar=1,format=rgb24",
        "-fps_mode",
        "passthrough",
        "-frames:v",
        str(count),
        "-f",
        "image2pipe",
        "-c:v",
        "ppm",
        "-",
    ]
    panel = None
    if "panel" in s:
        left, top, right, bottom = s["panel"]["rect"]
        with Image.open(s["panel"]["file"]) as im:
            panel = ImageOps.fit(
                ImageOps.exif_transpose(im).convert("RGBA"), (right - left, bottom - top)
            )
    if still:
        with Image.open(path) as im:
            image = ImageOps.exif_transpose(im).convert("RGBA" if raw else "RGB")
    proc = None if still else sp.Popen(cmd, stdout=sp.PIPE)
    try:
        for i in range(count):
            if proc:
                # PPM carries actual dimensions after FFmpeg applies the phone rotation.
                stream = proc.stdout
                require(
                    stream.readline() == b"P6\n",
                    f"{path.name} ended at frame {i}/{count}. Check start, duration and wipe handles.",
                )
                width, height = map(int, stream.readline().split())
                require(stream.readline().strip() == b"255", "Unsupported PPM depth")
                image = Image.frombytes("RGB", (width, height), stream.read(width * height * 3))
            if raw:
                yield image
                continue
            result = crop(ImageOps.mirror(image) if s.get("flip") else image, s, i, size)
            if panel is not None:
                result.paste(panel, (left, top), panel)
            yield result
        if proc:
            require(proc.wait() == 0, f"Decode failed: {path}")
    finally:
        if proc:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()


def reveal(wipe, size):
    """Narrow moving edge. Only the edge blends two exposures."""
    w, h = size
    y, x = np.ogrid[:h, :w]
    x, y = x.astype("f") / w, y.astype("f") / h
    if wipe["kind"] == "diagonal":
        order = 0.76 * x + 0.24 * y
    else:
        cx, cy = wipe["center"]
        radius = np.hypot((x - cx) * w / h, y - cy)
        order = 1 - radius / radius.max()
    for i in range(wipe["frames"]):
        coverage = ((i + 1) / (wipe["frames"] + 1) - order) * 16 + 0.5
        yield Image.fromarray((np.clip(coverage, 0, 1) * 255).astype("uint8"))


def compose(shots, size, fps):
    tail = []
    for j, s in enumerate(shots):
        if s.get("fast_forward"):
            if __package__:
                from .speedfx import fast_forward
            else:
                from speedfx import fast_forward
        extra = shots[j + 1].get("wipe", {}).get("frames", 0) if j + 1 < len(shots) else 0
        if tail:
            masks = reveal(s["wipe"], size)
        following = []
        for i, frame in enumerate(frames(s, size, fps, s["frames"] + extra)):
            if i >= s["frames"]:
                following.append(frame)
                continue
            if i < len(tail):
                frame = Image.composite(frame, tail[i], next(masks))
            # The outgoing handle keeps its source speed, but its badge and roll
            # must disappear as soon as the incoming shot takes the timeline.
            if s.get("fast_forward"):
                frame = fast_forward(frame, s["speed"], i, fps)
            yield frame
        tail = following


def key_value(curve, i):
    # A key affects only its named properties. Unrelated keys never stop a pan.
    for (a, left), (b, right) in zip(curve, curve[1:]):
        if i <= b:
            t = (i - a) / (b - a)
            if isinstance(left, tuple):
                return tuple(x + (y - x) * t for x, y in zip(left, right))
            return left + (right - left) * t
    return curve[-1][1]


def window(mask, i, canvas, bounds):
    """Inverse-map only the visible tile. One pixel-space scale keeps emblems undistorted."""
    left, top, right, bottom = bounds
    size = right - left, bottom - top
    w, h = canvas
    values = {p: key_value(c, i) for p, c in mask["curves"].items()}
    cx, cy = values["center"]
    dx, dy = left - w * cx, top - h * cy
    theta = math.radians(values["angle"])
    if values["scale"] * max(canvas) < 1e-6:
        result = Image.new("L", size, 0)
    else:
        if "file" in mask:
            path = mask["file"]
        else:
            path = mask["sequence"] / f"{mask['first'] + i:06d}.png"
        with Image.open(path, formats=["PNG"]) as source_mask:
            scale = min(w / source_mask.width, h / source_mask.height) * values["scale"]
            # Prefilter when shrinking, then rotate with a black border for edge coverage.
            factor = max(1, int(0.75 / scale))
            factor = min(factor, min(source_mask.size))
            img = source_mask.reduce(factor) if factor > 1 else source_mask
            # Exact quarter turns avoid an off-by-one matte at fully opaque edges.
            a = round(math.cos(theta), 14) / (scale * factor)
            b = round(math.sin(theta), 14) / (scale * factor)
            mx = source_mask.width / (2 * factor) + 1
            my = source_mask.height / (2 * factor) + 1
            inverse = (a, b, mx + a * dx + b * dy, -b, a, my - b * dx + a * dy)
            result = ImageOps.expand(img, border=1).transform(
                size, Image.Transform.AFFINE, inverse, Image.Resampling.BILINEAR, fillcolor=0
            )
    return ImageOps.invert(result) if mask.get("invert") else result


def overlay(base, image, layer, i):
    values = {p: key_value(c, i) for p, c in layer["curves"].items()}
    amount, opacity = values["amount"], values["opacity"]
    a, b, c, d = [round(v * s) for v, s in zip(values["rect"], base.size * 2)]
    # Clip the destination, retaining the original sampling window even offscreen.
    l, t, r, u = max(0, a), max(0, b), min(base.width, c), min(base.height, d)
    if not amount or not opacity or l >= r or t >= u:
        return
    w, h = c - a, d - b
    scale = min(image.width / w, image.height / h) / values["zoom"]
    x0, y0 = (
        max(0, min(f * length - span / 2, length - span))
        for f, length, span in zip(values["focus"], image.size, (w * scale, h * scale))
    )
    box = (
        x0 + (l - a) * scale,
        y0 + (t - b) * scale,
        min(image.width, x0 + (r - a) * scale),
        min(image.height, y0 + (u - b) * scale),
    )
    # Pillow resamples RGBA in premultiplied space, then returns straight alpha.
    tile = image.resize((r - l, u - t), Image.Resampling.LANCZOS, box=box)
    alpha = tile.getchannel("A") if tile.mode == "RGBA" else Image.new("L", tile.size, 255)
    if amount < 1:
        x = (np.arange(l - a, r - a, dtype="f") + 0.5) / w
        y = (np.arange(t - b, u - b, dtype="f")[:, None] + 0.5) / h
        mode = layer.get("reveal", "band")
        if mode == "up":
            order, span = 1 - y, h
        elif mode == "band":
            order, span = abs(y - 0.5) * 2, h / 2
        else:
            order, span = abs(x - 0.5) * 2, w / 2
            if mode == "sides":
                order = 1 - order
        coverage = np.clip((amount - order) * span + 0.5, 0, 1)
        alpha = Image.fromarray(np.rint(np.asarray(alpha) * coverage).astype("uint8"))
    if "mask" in layer:
        matte = window(layer["mask"], i, base.size, (l, t, r, u))
        alpha = ImageChops.multiply(alpha, matte)
    if opacity < 1:
        alpha = alpha.point(lambda v: v * opacity)
    if layer.get("blend") == "screen":
        tile = ImageChops.screen(base.crop((l, t, r, u)), tile.convert("RGB"))
    base.paste(tile, (l, t), alpha)


def layer_input(layer, fps):
    if "file" in layer:
        yield from frames(layer, None, fps, layer["frames"], raw=True)
    else:
        for i in range(layer["frames"]):
            j = layer["frame_map"][i] if "frame_map" in layer else layer["first"] + i
            with Image.open(layer["sequence"] / f"{j:06d}.png") as frame:
                yield frame


def composite(background, layers, fps):
    # Keep one decoder per active layer, independent of base shot boundaries.
    active = {}
    with ExitStack() as stack:
        stack.enter_context(closing(background))
        for f, base in enumerate(background):
            for z, layer in enumerate(layers):
                i = f - layer["at"]
                if 0 <= i < layer["frames"]:
                    if i == 0:
                        active[z] = stack.enter_context(closing(layer_input(layer, fps)))
                    overlay(base, next(active[z]), layer, i)
                    if i + 1 == layer["frames"]:
                        # Resume past the last yield to verify FFmpeg's exit code.
                        next(active.pop(z), None)
            yield base


def mix(tracks, fps, total, dest):
    # Round absolute endpoints, never per-shot sample counts.
    def offset(frame):
        return round(frame * RATE / fps)

    bed = np.zeros((offset(total), 2), dtype="<f4")
    for t in tracks:
        a, b = offset(t["at"]), offset(t["at"] + t["frames"])
        cmd = [
            *FF,
            *LOCAL,
            "-ss",
            str(t["start"]),
            "-i",
            str(t["file"]),
            "-map",
            "0:a:0",
            "-t",
            str((b - a) / RATE),
            "-af",
            f"aresample={RATE}:first_pts=0",
            "-ar",
            str(RATE),
            "-ac",
            "2",
            "-f",
            "f32le",
            "-",
        ]
        x = np.frombuffer(sp.check_output(cmd), dtype="<f4").reshape(-1, 2)[: b - a].copy()
        require(
            len(x) >= max(1, b - a - 48),
            f"Short audio in {t['file'].name}, need {b-a}, got {len(x)} samples",
        )
        for key, view in [("fade_in", x), ("fade_out", x[::-1])]:
            n = min(len(x), round(t[key] * RATE))
            if n:
                view[:n] *= np.linspace(0, 1, n, dtype="f")[:, None]
        bed[a : a + len(x)] += x * 10 ** (t["gain_db"] / 20)
    peak = float(np.max(np.abs(bed)))
    require(math.isfinite(peak), "Non-finite audio")
    if peak > 0.89:
        bed *= 0.89 / peak
        print(f"Attenuated the whole mix by {20*math.log10(peak/.89):.2f} dB for headroom")
    bed.tofile(dest)


def render(plan_data, output):
    size, fps, shots, tracks, total, layers = plan_data
    require(output.suffix.lower() == ".mp4", "Use an .mp4 output")
    require(not os.path.lexists(output), f"Output already exists: {output}")
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        temp = Path(folder) / "render.mp4"
        audio = Path(folder) / "mix.f32"
        cmd = [
            *FF,
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "%dx%d" % size,
            "-r",
            str(fps),
            "-i",
            "-",
        ]
        if tracks:
            mix(tracks, fps, total, audio)
            cmd += [
                "-f",
                "f32le",
                "-ar",
                str(RATE),
                "-ac",
                "2",
                "-i",
                str(audio),
                "-c:a",
                "aac",
                "-b:a",
                "256k",
            ]
        cmd += [
            "-vf",
            "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,setsar=1,"
            "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-crf",
            "16",
            "-preset",
            "fast",
            "-colorspace",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_range",
            "tv",
            "-map_metadata",
            "-1",
            "-movflags",
            "+faststart",
            str(temp),
        ]
        with sp.Popen(cmd, stdin=sp.PIPE) as proc:
            with closing(composite(compose(shots, size, fps), layers, fps)) as images:
                for image in images:
                    proc.stdin.write(image.tobytes())
            proc.stdin.close()
            require(proc.wait() == 0, "Encoder failed")
        info = streams(temp)
        require(
            int(info[0]["nb_frames"]) == total and Fraction(info[0]["avg_frame_rate"]) == fps,
            "Output frame count or rate mismatch",
        )
        if tracks:
            require(
                abs(float(info[1]["duration"]) - float(total / fps)) < 0.002,
                "Audio duration mismatch",
            )
        sp.run([*FF, "-i", str(temp), "-f", "null", "-"], check=True)
        # Publish only after full decode. Exclusive creation protects existing cuts.
        try:
            os.link(temp, output)
        except FileExistsError:
            raise
        except OSError:
            # External drives can lack hard links. Preserve exclusive creation.
            with temp.open("rb") as src, output.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    print(f"Verified {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edit", type=Path, help="UTF-8 JSON edit plan")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--check", action="store_true", help="Check fields and streams, print the frame map"
    )
    mode.add_argument("--out", type=Path, help="New local MP4 file")
    args = parser.parse_args()
    try:
        data = plan(args.edit.resolve())
        if args.out:
            render(data, args.out)
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        ArithmeticError,
        sp.CalledProcessError,
    ) as err:
        sys.exit(f"render: {err}")


if __name__ == "__main__":
    main()
