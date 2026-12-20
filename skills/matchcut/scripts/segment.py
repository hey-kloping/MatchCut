#!/usr/bin/env python3
"""Extract soft person masks with a local RVM MobileNetV3 ONNX model."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

import numpy as np
from PIL import Image

from mattes import names, read


MODEL = "rvm_mobilenetv3_fp32.onnx"
SHA256 = "88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828"


def load_model(path):
    # Use the same bytes for verification and inference. Never fetch a model.
    if not path.is_file() or path.stat().st_size != 14_975_696:
        raise ValueError(f"Expected the official RVM v1.0.0 {MODEL}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError(f"Wrong SHA-256 for {MODEL}")
    try:
        import onnxruntime as ort
    except ImportError as exc:
        raise ValueError("Install requirements-seg.txt in this Python environment") from exc
    return ort.InferenceSession(data, providers=["CPUExecutionProvider"])


def predict(model, image, memory):
    # Keep alpha soft and in source coordinates. Only the recurrent network
    # operates at reduced resolution. The model refines edges at full size.
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    rgb /= 255
    ratio = min(1.0, 512 / max(image.size))
    inputs = {
        "src": rgb.transpose(2, 0, 1)[None],
        "downsample_ratio": np.array([ratio], dtype=np.float32),
    }
    if memory is None:
        memory = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]
    inputs.update({f"r{i}i": x for i, x in enumerate(memory, 1)})
    alpha, *state = model.run(["pha", "r1o", "r2o", "r3o", "r4o"], inputs)
    if alpha.shape != (1, 1, image.height, image.width) or not np.isfinite(alpha).all():
        raise ValueError("Invalid alpha output from RVM")
    mask = np.rint(np.clip(alpha[0, 0], 0, 1) * 255).astype(np.uint8)
    return Image.fromarray(mask), state


def region(size, crop):
    w, h = size
    x, y, width, height = crop or (0, 0, w, h)
    if x < 0 or y < 0 or x + width > w or y + height > h:
        raise ValueError("--crop must be inside the input frame")
    if min(width, height) * min(1.0, 512 / max(width, height)) < 32:
        raise ValueError(
            "Use a larger or less elongated crop (at least 32 network pixels per side)"
        )
    return x, y, x + width, y + height


def export(args):
    if args.out.exists() or args.out.is_symlink():
        raise ValueError(f"Output already exists: {args.out}")
    files = sorted(names(args.frames))
    for i, name in enumerate(files):
        if name != f"{i:06d}.png":
            raise ValueError(f"Expected {i:06d}.png, found {name}")
    cuts = set(args.cuts)
    if any(i < 0 or i >= len(files) for i in cuts):
        raise ValueError("--cuts must name zero-based first frames of incoming shots")
    model = load_model(args.model)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    missing = []
    memory = size = None
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        stage = Path(temp)
        for i, name in enumerate(files):
            image = read(args.frames / name, size)
            size = image.size
            box = region(size, args.crop)
            if args.crop:
                image = image.crop(box)
            if i in cuts:
                memory = None
            mask, memory = predict(model, image, memory)
            # A weak response is an explicit gap. Do not freeze or invent a pose.
            if mask.getextrema()[1] < 128:
                missing.append(name)
                memory = None
                continue
            if args.crop:
                full = Image.new("L", size)
                full.paste(mask, box)
                mask = full
            mask.save(stage / name)
        status = dict(
            size=size,
            frame_count=len(files),
            cuts=sorted(cuts),
            crop=args.crop,
            missing=missing,
            model=MODEL,
        )
        (stage / "review.json").write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        args.out.mkdir()
        for file in stage.iterdir():
            file.rename(args.out / file.name)
    if missing:
        raise ValueError(
            f"Saved valid masks. Repair {len(missing)} missing masks "
            f"starting with {missing[0]}. See {args.out / 'review.json'}"
        )
    print(f"{len(files)} grayscale masks in {args.out}. Review the cutouts with mattes.py.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--frames", required=True, type=Path, help="RGB PNGs from extract.py")
    p.add_argument("--model", required=True, type=Path, help=f"Local {MODEL} from RVM v1.0.0")
    p.add_argument("--out", required=True, type=Path, help="New mask folder")
    p.add_argument(
        "--cuts", type=int, nargs="+", default=[], help="Reset history at these frame indices"
    )
    p.add_argument(
        "--crop",
        type=int,
        nargs=4,
        metavar=("X", "Y", "W", "H"),
        help="Restrict inference to a fixed rectangle in source pixels",
    )
    try:
        export(p.parse_args())
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
