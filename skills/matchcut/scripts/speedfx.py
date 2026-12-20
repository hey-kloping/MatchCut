"""Output-time tape distortion and an undistorted playback rate badge."""

from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont


@lru_cache(maxsize=16)
def badge(speed, short_side):
    # Draw at a fixed high resolution. No platform fonts or external artwork.
    text = str(speed).removesuffix(".0")
    try:
        font = ImageFont.load_default(size=192)
    except (TypeError, OSError):  # Pillow 10.0, or a build without FreeType
        font = ImageFont.load_default()
    x0, y0, x1, y1 = font.getbbox(text)
    digits = Image.new("L", (x1 - x0, y1 - y0))
    ImageDraw.Draw(digits).text((-x0, -y0), text, 255, font=font)
    digits = digits.resize(
        (round(digits.width * 170 / digits.height), 170), Image.Resampling.LANCZOS
    )
    w, h = 454 + digits.width, 320
    plate = Image.new("RGBA", (w, h))
    draw = ImageDraw.Draw(plate)
    draw.rounded_rectangle((0, 0, w - 1, h - 1), 78, (7, 11, 18, 200), (255, 255, 255, 63), 4)
    for x in (69, 148):
        draw.polygon(
            [(x, 88), (x + 43, 88), (x + 92, 160), (x + 43, 232), (x, 232), (x + 49, 160)],
            (255, 206, 66),
        )
    plate.paste((255, 255, 247, 255), (282, 75), digits)
    for direction in (-1, 1):
        draw.line(
            (w - 137, 160 - direction * 43, w - 51, 160 + direction * 43), (255, 255, 247), 26
        )
    scale = min(0.082 * short_side / h, 0.83 * short_side / w)
    return plate.resize(
        (max(1, round(w * scale)), max(1, round(h * scale))), Image.Resampling.LANCZOS
    )


def fast_forward(image, speed, frame, fps):
    """Roll two narrow bands at different strengths, using reflected edges."""
    w, h = image.size
    y = np.arange(h, dtype=np.float32)
    phase = float(frame / fps) * (1.22 + 0.054 * speed) + 0.085
    shift = np.zeros_like(y)
    edge = np.zeros_like(y)
    gain = np.ones_like(y)
    for gap, width, power in [(0, 0.027, 0.032), (0.47, 0.015, -0.019)]:
        q = ((y / h + phase + gap + 0.5) % 1 - 0.5) / width
        wave = np.exp(-0.5 * q**2)
        curl = np.exp(-2 * (q + 1.0) ** 2)
        line = np.exp(-32 * (q + 0.56) ** 2)
        shift += power * (wave - 0.74 * curl)
        edge += 0.4 * wave + line
        gain += 0.12 * (wave - curl) + 0.26 * line
    rng = np.random.default_rng(frame)
    shift += rng.normal(0, 0.003, h) * edge
    src = np.asarray(image)
    out = src.copy()
    rows = np.flatnonzero((edge > 0.006) | (abs(shift) > 0.0006))
    x = np.arange(w, dtype=np.int32)
    # Limit scratch space on high-resolution frames. Leave all other rows untouched.
    for start in range(0, len(rows), 64):
        r = rows[start : start + 64, None]
        level = gain[r] + 0.034 * np.cos(np.pi * y[r] / 2)
        noise = rng.normal(0, 18, (len(r), w)).astype("f") * edge[r]
        for c, offset in enumerate((0.009, 0, -0.009)):
            u = x + np.rint(w * (shift[r] + offset * edge[r])).astype(np.int32)
            u = np.abs((u + w - 1) % (2 * w - 2) - (w - 1))
            out[r, x, c] = np.clip(src[r, u, c] * level + noise, 0, 255)
    result = Image.fromarray(out)
    label = badge(speed, min(w, h))
    inset = (round(min(w, h) * 0.06), round(h * 0.069))
    result.paste(label, inset, label)
    return result
