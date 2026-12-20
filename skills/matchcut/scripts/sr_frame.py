"""2x SDR reconstruction. Work in 8-bit code values until the P010 packing step."""

import cv2 as cv
import numpy as np


def expand(plane):
    return cv.resize(plane, None, fx=2, fy=2, interpolation=cv.INTER_NEAREST)


def soft(delta, knee):
    return delta / (1 + knee * np.abs(delta))


def pack(code, high):
    # P010 stores the 10 meaningful bits in the upper bits of each word.
    return np.clip(4 * code + 0.5, 64, 4 * high).astype(np.uint16) << 6


def stable_prediction(model, rgb, roi, frame):
    """Retry an unstable prediction without advancing the temporal state."""
    h, w = rgb.shape[:2]
    # 135x240 for a 1080x1920 source. Keep integer blocks also for other sizes.
    shape = (max(1, round(w / 40)) * 5, max(1, round(h / 32)) * 4)
    ref = cv.resize(rgb.astype("f"), shape, interpolation=cv.INTER_AREA)
    previous = None
    for attempt in range(4):
        net = model.predict(rgb, roi)
        if net.shape != (2 * h, 2 * w, 3) or net.dtype != np.float32:
            raise ValueError("expected a float32 RGB prediction at exactly 2x")
        if not np.isfinite(net).all():
            continue
        diff = cv.resize(net, shape, interpolation=cv.INTER_AREA) - ref
        row = np.abs(diff.mean(1)).max()
        tile = np.abs(diff.reshape(shape[1] // 4, 4, shape[0] // 5, 5, 3).mean((1, 3))).max()
        if row <= 9 and tile <= 19:
            return net, attempt
        # Fine intentional scan lines can trigger a repeatable, moderate deviation.
        if previous is not None and row < 17 and tile < 35 and np.allclose(diff, previous, atol=0.15):
            return net, attempt
        previous = diff
    raise ValueError(f"unstable prediction at frame {frame}, inspect input and device buffers")


class Reconstruct:
    """Keep the original luma as a base. Filter only the novel high-frequency residual."""

    def __init__(self, width, height):
        self.w, self.h = width, height
        self.prev_y = self.prev_detail = None
        self.retries = 0
        # Input 4:2:0 has left-sited chroma. RGB samples and the new 4:2:0
        # lattice have different horizontal phases after doubling the frame.
        y, x = np.mgrid[:height, :width].astype("f")
        self.maps = [cv.convertMaps(x * 0.5 + dx, y * 0.5 - 0.25, cv.CV_16SC2) for dx in (0.0, -0.125)]

    def unpack(self, data):
        w, h = self.w, self.h
        raw = np.frombuffer(data, np.uint8)
        y = raw[: w * h].reshape(h, w)
        uv = raw[w * h :].reshape(2, h // 2, w // 2).astype("f")

        def up(index):
            return [
                cv.remap(c, *self.maps[index], cv.INTER_CUBIC, borderMode=cv.BORDER_REPLICATE)
                for c in uv
            ]

        u, v = up(0)
        b = u - 128
        r = v - 128
        luma = (y.astype("f") - 16) * (255 / 219)
        rgb = np.stack(
            [luma + 1.792741 * r, luma - 0.213249 * b - 0.532909 * r, luma + 2.112402 * b], -1
        )
        return np.clip(rgb + 0.5, 0, 255).astype("u1"), y, *up(1)

    def detail(self, y, net, reset):
        base = cv.resize(y.astype("f"), (2 * self.w, 2 * self.h), interpolation=cv.INTER_CUBIC)
        predicted = cv.transform(net, np.array([[0.2126, 0.7152, 0.0722]], "f"))
        delta = predicted * (219 / 255) + 16 - base
        avg = cv.resize(delta, (self.w, self.h), interpolation=cv.INTER_AREA)
        d = delta - 0.86 * expand(cv.GaussianBlur(avg, (11, 11), 2.3))
        if not reset and self.prev_y is not None:
            err = cv.absdiff(y, self.prev_y)
            if cv.mean(err)[0] <= 9:
                m = cv.boxFilter(err, cv.CV_32F, (5, 5)) + 0.48 * err.astype("f")
                e = d - self.prev_detail
                d -= 0.365 * e / (1 + 0.054 * expand(m * m) + 0.023 * e * e)
        self.prev_y, self.prev_detail = y, d
        return base, d

    def apply(self, model, data, n, strength, roi=None, reset=False):
        rgb, y, u, v = self.unpack(data)
        net, retries = stable_prediction(model, rgb, roi, n)
        self.retries += retries
        base, detail = self.detail(y, net, reset)
        h, w = y.shape
        dst = np.empty((3 * h, 2 * w), dtype="<u2")
        dst[: 2 * h] = pack(base + strength * soft(detail, 0.014), 235)
        # Average two rows, then center [1,2,1]/4 on the left sample.
        vertical = (net[::2] + net[1::2]) * 0.5
        small = cv.filter2D(
            vertical, -1, np.array([[0.25, 0.5, 0.25]], "f"), borderType=cv.BORDER_REPLICATE
        )[:, ::2]
        r, g, b = cv.split(small)
        luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
        for j, (ref, residual) in enumerate(((u, 0.473428 * (b - luma)), (v, 0.557805 * (r - luma)))):
            new = pack(ref + 0.45 * strength * soft(128 + residual - ref, 0.034), 240)
            # Guard against a corrupt activation or a prematurely recycled buffer.
            size = (max(1, w // 20), max(1, h // 20))
            diff = cv.resize(new, size, interpolation=cv.INTER_AREA).astype("f") / 256 - cv.resize(
                ref, size, interpolation=cv.INTER_AREA
            )
            if np.abs(diff.mean(1)).max() > 1.5:
                raise ValueError(
                    f"chroma stripe at frame {n}, plane {j+1}. Inspect this frame before export."
                )
            dst[2 * h :, j::2] = new
        return dst
