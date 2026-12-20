"""Offline timing and effect tests using a numbered lossless video."""

import io
import json
import subprocess as sp
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import render
from speedfx import badge, fast_forward


class TestSpeed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        Image.new("RGB", (80, 40), "white").save(cls.root / "still.png")
        # Each frame has its source index in every channel. The second file
        # intentionally holds frame 5 for seven ticks instead of one.
        frames = np.broadcast_to(np.arange(120, dtype="u1")[:, None, None, None], (120, 40, 80, 3))
        for name, filt in [("ids", "null"), ("held", "select='not(between(n,6,11))'")]:
            sp.run(
                [
                    *render.FF,
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    "80x40",
                    "-r",
                    "30",
                    "-i",
                    "-",
                    "-vf",
                    filt,
                    "-fps_mode",
                    "passthrough",
                    "-c:v",
                    "libx264rgb",
                    "-preset",
                    "ultrafast",
                    "-crf",
                    "0",
                    "-g",
                    "30",
                    str(cls.root / (name + ".mp4")),
                ],
                input=frames.tobytes(),
                check=True,
                timeout=30,
            )

    def plan(self, shots, fps=30, size=(80, 40)):
        path = self.root / "edit.json"
        path.write_text(json.dumps(dict(size=size, shots=shots, fps=fps)), encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            return render.plan(path)

    def images(self, shots, **kwargs):
        size, fps, planned, _, _, _ = self.plan(shots, **kwargs)
        return list(render.compose(planned, size, fps))

    def test_held_vfr_frame_and_nonzero_source_start(self):
        for file, start, expected in [
            ("ids.mp4", 0.433, [12, 18, 24, 30]),
            ("ids.mp4", 0.433333, [13, 19, 25, 31]),
            ("held.mp4", 0.2, [5, 12, 18, 24]),
        ]:
            with self.subTest(file=file, start=start):
                frames = self.images([dict(file=file, frames=4, speed=6, start=start)])
                self.assertEqual([im.getpixel((0, 0))[0] for im in frames], expected)

    def test_fractional_speed_and_frame_rate(self):
        shots = [dict(file="ids.mp4", frames=25, speed=3.5, start=0.25)]
        frames = self.images(shots, fps="24000/1001")
        expected = [int((0.25 + 3.5 * j * 1001 / 24000) * 30) for j in range(25)]
        self.assertEqual([im.getpixel((0, 0))[0] for im in frames], expected)

    def test_wipe_reads_the_moving_handle_at_outgoing_rate(self):
        shots = [
            dict(file="ids.mp4", frames=3, speed=8),
            dict(file="ids.mp4", frames=3, start=2, wipe=dict(kind="diagonal", frames=2)),
        ]
        frames = self.images(shots)
        self.assertEqual([im.getpixel((0, 0))[0] for im in frames], [0, 8, 16, 60, 61, 62])
        self.assertEqual([im.getpixel((79, 39))[0] for im in frames], [0, 8, 16, 24, 32, 62])
        # Only one post-roll frame exists. A duplicate cannot replace the missing second one.
        shots[0]["frames"] = 14
        with self.assertRaisesRegex(ValueError, "ended at frame"):
            self.images(shots)

    def test_roll_is_local_and_badge_lasts_exactly_the_shot(self):
        source = Image.fromarray(np.indices((336, 240))[1].astype("u1")).convert("RGB")
        a, b = [np.asarray(fast_forward(source, 6, i, 30)) for i in (0, 4)]
        changed = (a[66:] != b[66:]).any(axis=(1, 2))
        self.assertTrue(changed.any() and not changed.all())
        self.assertFalse(np.array_equal(np.asarray(badge(6, 240)), np.asarray(badge(8, 240))))
        shots = [
            dict(file="ids.mp4", frames=2, speed=8, fast_forward=True),
            dict(file="ids.mp4", frames=3, start=2, wipe=dict(kind="diagonal", frames=2)),
        ]
        marked = self.images(shots, size=(240, 336))
        shots[0]["fast_forward"] = False
        plain = self.images(shots, size=(240, 336))
        for i in range(2):
            self.assertTrue((np.asarray(marked[i])[23:43, 14:53, 0] > 180).any())
        for i in range(2, 5):
            np.testing.assert_array_equal(marked[i], plain[i])

    def test_rejects_invalid_fields(self):
        for options in [
            dict(speed=True),
            dict(speed=0.8),
            dict(speed=17),
            dict(speed="8"),
            dict(speed=6, fast_forward=1),
            dict(fast_forward=True),
            dict(speed=1, fast_forward=True),
            dict(file="still.png", speed=8),
        ]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.plan([dict(file="ids.mp4", frames=1) | options])

    def test_render_mixed_speeds_with_hard_cuts(self):
        data = self.plan(
            [
                dict(file="ids.mp4", frames=2, speed=8, fast_forward=True),
                dict(file="ids.mp4", start=16 / 30, frames=7),
                dict(file="ids.mp4", start=23 / 30, frames=4, speed=6, fast_forward=True),
            ],
            size=(180, 320),
        )
        dest = self.root / "mixed.mp4"
        with redirect_stdout(io.StringIO()):
            render.render(data, dest)
        self.assertEqual(int(render.streams(dest)[0]["nb_frames"]), 13)


if __name__ == "__main__":
    unittest.main()
