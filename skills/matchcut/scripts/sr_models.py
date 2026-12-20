"""Local Real-ESRGAN inference. Weight checks need only the standard library."""

import hashlib
import math
from pathlib import Path


WDN = "realesr-general-wdn-x4v3.pth"
GENERAL = "realesr-general-x4v3.pth"
PLUS = "RealESRGAN_x2plus.pth"
HASHES = {
    WDN: "1641f8c4464b9f097c9fdda5589273713f67cf59f3d909e0bd688f0cee269dca",
    GENERAL: "8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292",
    PLUS: "49fafd45f8fd7aa8d31ab2a22d14d91b536c34494a5cfe31eb5d89c2fa266abb",
}


def check_weights(weights, use_plus=False):
    """Verify only the files used by the selected models before deserialization."""
    paths = {}
    for name in ((WDN, GENERAL, PLUS) if use_plus else (WDN, GENERAL)):
        path = Path(weights) / name
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != HASHES[name]:
            raise ValueError(f"SHA-256 mismatch for {name}")
        paths[name] = path
    return paths


def _state(path):
    import torch

    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    return checkpoint["params_ema"] if "params_ema" in checkpoint else checkpoint["params"]


def _fold_head(tensor):
    # Output channels are indexed by (RGB, y_subpixel, x_subpixel). Integrate
    # adjacent 2x2 cells before clipping, avoiding a full 4x intermediate.
    tail = tensor.shape[1:]
    return tensor.reshape(3, 2, 2, 2, 2, *tail).mean((2, 4)).reshape(12, *tail)


def _general(paths, denoise):
    from torch import nn
    from torch.nn import functional as F

    class General(nn.Module):
        def __init__(self):
            super().__init__()
            layers = [nn.Conv2d(3, 64, 3, padding=1), nn.PReLU(64)]
            for _ in range(32):
                layers.extend([nn.Conv2d(64, 64, 3, padding=1), nn.PReLU(64)])
            layers.append(nn.Conv2d(64, 12, 3, padding=1))
            self.body = nn.Sequential(*layers)

        def forward(self, x):
            return F.pixel_shuffle(self.body(x), 2) + F.interpolate(x, scale_factor=2, mode="nearest")

    weak, strong = _state(paths[WDN]), _state(paths[GENERAL])
    for key, value in weak.items():
        value.lerp_(strong[key], denoise)
        if value.shape[0] == 48:
            weak[key] = _fold_head(value)
    model = General()
    model.load_state_dict(weak)
    return model


def _plus(path):
    import torch
    from torch import nn
    from torch.nn import functional as F

    def conv(inputs, outputs=64):
        return nn.Conv2d(inputs, outputs, 3, padding=1)

    def activate(x):
        return F.leaky_relu(x, 0.2, inplace=True)

    class Dense(nn.Module):
        def __init__(self):
            super().__init__()
            for i in range(4):
                setattr(self, f"conv{i + 1}", conv(64 + i * 32, 32))
            self.conv5 = conv(192)

        def forward(self, x):
            features = x
            for layer in (self.conv1, self.conv2, self.conv3, self.conv4):
                features = torch.cat((features, activate(layer(features))), dim=1)
            return x + 0.2 * self.conv5(features)

    class RRDB(nn.Module):
        def __init__(self):
            super().__init__()
            self.rdb1, self.rdb2, self.rdb3 = Dense(), Dense(), Dense()

        def forward(self, x):
            return x + 0.2 * self.rdb3(self.rdb2(self.rdb1(x)))

    class Plus(nn.Module):
        def __init__(self):
            super().__init__()
            self.conv_first = conv(12)
            self.body = nn.Sequential(*(RRDB() for _ in range(23)))
            self.conv_body = conv(64)
            self.conv_up1, self.conv_up2, self.conv_hr = conv(64), conv(64), conv(64)
            self.conv_last = conv(64, 3)

        def forward(self, x):
            features = self.conv_first(F.pixel_unshuffle(x, 2))
            features = features + self.conv_body(self.body(features))
            for layer in (self.conv_up1, self.conv_up2):
                features = activate(layer(F.interpolate(features, scale_factor=2, mode="nearest")))
            return self.conv_last(activate(self.conv_hr(features)))

    model = Plus()
    model.load_state_dict(_state(path))
    return model


def _refine(rgb, result, roi, predict_patch):
    """Blend an x2plus prediction from the original pixels into the full 2x frame."""
    import numpy as np

    x, y, size, gain = roi
    h, w = rgb.shape[:2]
    width, height = min(640, w), min(448, h)
    # Even offsets keep the unshuffle phase fixed as the subject moves.
    left = 2 * int(np.clip(x - width / 2, 0, w - width) / 2)
    top = 2 * int(np.clip(y - height * 0.46, 0, h - height) / 2)
    detail = predict_patch(rgb[top:top + height, left:left + width])
    yy, xx = np.ogrid[:2 * height, :2 * width]
    distance = ((xx / 2 + left - x) / min(320, size * 0.68)) ** 2
    distance = distance + ((yy / 2 + top - y) / min(232, size * 0.48)) ** 2
    edge = np.minimum(np.minimum(xx, 2 * width - 1 - xx), np.minimum(yy, 2 * height - 1 - yy))
    fade = np.clip(1.4 - distance, 0, 1) * np.clip(edge / min(105, width, height), 0, 1)
    mask = (0.77 * gain * fade**2 * (3 - 2 * fade)).astype(np.float32)
    patch = result[2 * top:2 * (top + height), 2 * left:2 * (left + width)]
    patch += (detail - patch) * mask[:, :, None]


class Restorer:
    """Run the lightweight model on each frame, optionally tracking a detail region."""

    def __init__(self, weights: Path, device="auto", denoise=0.16, use_plus=False):
        if not 0 <= denoise <= 1:
            raise ValueError("denoise must be in [0, 1]")
        paths = check_weights(weights, use_plus)
        import torch

        available = {
            "cuda": torch.cuda.is_available(),
            "mps": torch.backends.mps.is_available(),
            "cpu": True,
        }
        if device == "auto":
            device = next(key for key, enabled in available.items() if enabled)
        if not available.get(device):
            raise ValueError(f"Unavailable torch device: {device}")
        self.device = device
        self.dtype = torch.float32 if device == "cpu" else torch.float16

        def prepare(model):
            return model.eval().to(device=device, dtype=self.dtype, memory_format=torch.channels_last)

        self.general = prepare(_general(paths, denoise))
        self.plus = prepare(_plus(paths[PLUS])) if use_plus else None

    def _predict(self, model, rgb, pad):
        import numpy as np
        import torch

        # Keep the host array live through device completion. Reflect around the
        # crop so the network sees context at all four sides.
        host = np.pad(rgb, ((pad, pad), (pad, pad), (0, 0)), mode="reflect")
        with torch.inference_mode():
            data = torch.from_numpy(host).to(device=self.device, dtype=self.dtype)
            pred = model(data.permute(2, 0, 1)[None] / 255)
            border = 2 * pad
            view = pred[0, :, border:-border, border:-border].permute(1, 2, 0)
            result = (view * 255).clamp(0, 255).to("cpu", dtype=torch.float32)
            if self.device == "mps":
                torch.mps.synchronize()
            elif self.device == "cuda":
                torch.cuda.synchronize()
            return result.contiguous().numpy()

    def predict(self, rgb, roi=None):
        """Even HWC RGB uint8 in, float32 2x RGB out. ROI = source x, y, size, gain."""
        import numpy as np

        if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
            raise ValueError("Expected HWC RGB uint8")
        h, w = rgb.shape[:2]
        if min(h, w) < 2 or h % 2 or w % 2:
            raise ValueError("Source dimensions must be positive and even")
        if roi is not None:
            if self.plus is None:
                raise ValueError("A detail region requires use_plus=True")
            x, y, size, gain = roi
            if not (0 <= x < w and 0 <= y < h and math.isfinite(size) and size > 0 and 0 <= gain <= 1):
                raise ValueError("Invalid ROI (x, y, size, gain)")
        result = self._predict(self.general, rgb, 16)
        if roi is not None and gain > 0:
            _refine(rgb, result, roi, lambda patch: self._predict(self.plus, patch, 20))
        return result
