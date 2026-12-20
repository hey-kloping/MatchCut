"""Exercise the layer timeline on in-memory pixels before lossy video encoding."""

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "render.py"
spec = importlib.util.spec_from_file_location("montage_render", SCRIPT)
render = importlib.util.module_from_spec(spec)
spec.loader.exec_module(render)

SIZE = (16, 8)
DARK = (24, 64, 112)
LIGHT = (201, 208, 220)


class TestLayers(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.seq = self.root / "foreground"
        self.seq.mkdir()
        Image.new("RGB", SIZE, DARK).save(self.root / "a.png")
        Image.new("RGB", SIZE, LIGHT).save(self.root / "b.png")
        self.shots = [{"file": "a.png", "frames": 3}, {"file": "b.png", "frames": 3}]

    def plan(self, *layers):
        data = {"size": SIZE, "fps": "24000/1001", "shots": self.shots, "layers": layers}
        path = self.root / "timeline.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        # Only the external probe is stubbed. Pillow reads the actual temporary PNGs.
        with patch.object(render, "streams", return_value=[{"codec_type": "video"}]):
            with redirect_stdout(io.StringIO()):
                return render.plan(path)

    def images(self, *layers):
        size, fps, shots, _, _, planned = self.plan(*layers)
        return list(render.composite(render.compose(shots, size, fps), planned, fps))

    def test_sequence_keeps_time_across_cut_and_wipe(self):
        for i in range(4):
            im = Image.new("RGBA", SIZE, (250, 0, 120, 0))
            im.putpixel((6, 4), (40 * i, 90, 20, 255))
            im.save(self.seq / f"{7 + i:06d}.png")
        layer = {"sequence": "foreground", "first": 7, "at": 1, "frames": 4}
        for wipe in (False, True):
            with self.subTest(wipe=wipe):
                if wipe:
                    self.shots[1]["wipe"] = {"kind": "diagonal", "frames": 1}
                images = self.images(layer)
                self.assertEqual(len(images), 6)
                self.assertEqual(images[0].getpixel((6, 4)), DARK)
                self.assertEqual(images[5].getpixel((6, 4)), LIGHT)
                for i, im in enumerate(images[1:5]):
                    self.assertEqual(im.getpixel((6, 4)), (40 * i, 90, 20))
                    self.assertEqual(im.getpixel((0, 0)), DARK if i < 2 else LIGHT)

    def test_sparse_keys_interpolate_properties_independently_then_hold(self):
        layer = {
            "file": "a.png",
            "at": 1,
            "frames": 5,
            "rect": [-1, 0, 0, 1],
            "opacity": 0,
            "amount": 0,
            "keys": [
                {"frame": 1, "opacity": 1},
                {"frame": 2, "zoom": 3},
                {"frame": 3, "focus": [0.2, 0.8]},
                {"frame": 4, "rect": [0, 0, 1, 1], "amount": 1, "opacity": 0.25},
            ],
        }
        curves = self.plan(layer)[-1][0]["curves"]
        for name, expected in {
            "rect": [[-1 + i / 4, 0, i / 4, 1] for i in range(5)],
            "opacity": [0, 1, 0.75, 0.5, 0.25],
            "amount": [0, 0.25, 0.5, 0.75, 1],
            "zoom": [1, 2, 3, 3, 3],
            "focus": [[0.5, 0.5], [0.4, 0.6], [0.3, 0.7], [0.2, 0.8], [0.2, 0.8]],
        }.items():
            with self.subTest(property=name):
                actual = [render.key_value(curves[name], i) for i in range(5)]
                np.testing.assert_allclose(actual, expected)

    def test_entry_from_negative_coordinates_clips_without_rescaling(self):
        im = Image.new("RGBA", (8, 8), "red")
        im.paste("lime", (4, 4, 8, 8))
        im.save(self.root / "tile.png")
        layer = {
            "file": "tile.png",
            "at": 1,
            "frames": 3,
            "rect": [-0.5, -1, 0, 0],
            "keys": [{"frame": 2, "rect": [0, 0, 0.5, 1]}],
        }
        frames = self.images(layer)
        self.assertEqual(frames[1].getpixel((0, 0)), DARK)
        self.assertEqual(frames[2].getpixel((0, 0)), (0, 255, 0))
        self.assertEqual(frames[2].getpixel((3, 3)), (0, 255, 0))
        self.assertEqual(frames[2].getpixel((4, 4)), DARK)
        self.assertEqual(frames[3].getpixel((0, 0)), (255, 0, 0))
        self.assertEqual(frames[3].getpixel((7, 7)), (0, 255, 0))
        self.assertEqual(frames[3].getpixel((8, 7)), LIGHT)

    def test_hidden_frame_still_advances_the_source(self):
        for i, color in enumerate(("blue", "green", "red")):
            Image.new("RGBA", SIZE, color).save(self.seq / f"{i:06d}.png")
        layer = {
            "sequence": "foreground",
            "at": 2,
            "frames": 3,
            "amount": 0,
            "keys": [{"frame": 1, "amount": 1}],
        }
        frames = self.images(layer)
        self.assertEqual(frames[2].getpixel((0, 0)), DARK)
        self.assertEqual(frames[3].getpixel((0, 0)), (0, 128, 0))
        self.assertEqual(frames[4].getpixel((0, 0)), (255, 0, 0))

    def test_zoomed_pan_continues_through_an_unrelated_opacity_key(self):
        im = Image.new("RGBA", (32, 16), "red")
        im.paste("blue", (16, 0, 32, 16))
        im.save(self.root / "pan.png")
        layer = {
            "file": "pan.png",
            "at": 0,
            "frames": 3,
            "focus": [0, 0.5],
            "zoom": 2,
            "keys": [{"frame": 1, "opacity": 0.5}, {"frame": 2, "focus": [1, 0.5]}],
        }
        first, mid, last = self.images(layer)[:3]
        self.assertEqual(first.getpixel((15, 4)), (255, 0, 0))
        self.assertEqual(mid.getpixel((7, 4)), (140, 32, 56))
        self.assertEqual(mid.getpixel((8, 4)), (12, 32, 184))
        self.assertEqual(last.getpixel((0, 4)), (12, 32, 184))

    def test_reveals_multiply_source_alpha_and_opacity_in_both_blend_modes(self):
        im = Image.new("RGBA", SIZE, (255, 0, 0, 128))
        im.putpixel((5, 4), (255, 0, 0, 0))
        im.save(self.root / "tile.png")
        y, x = np.indices(SIZE[::-1])
        masks = {
            "band": (y >= 2) & (y < 6),
            "up": y >= 4,
            "split": (x >= 4) & (x < 12),
            "sides": (x < 4) | (x >= 12),
        }
        for mode, mask in masks.items():
            # Half opacity on alpha 128 gives coverage 64/255.
            for blend, color in (("normal", (82, 48, 84)), ("screen", (82, 64, 112))):
                with self.subTest(reveal=mode, blend=blend):
                    layer = {
                        "file": "tile.png",
                        "at": 0,
                        "frames": 1,
                        "reveal": mode,
                        "blend": blend,
                        "amount": 0.5,
                        "opacity": 0.5,
                    }
                    expected = np.where(mask[:, :, None], color, DARK)
                    expected[4, 5] = DARK
                    np.testing.assert_array_equal(self.images(layer)[0], expected)

    def test_last_layer_is_on_top_and_transparent_holes_show_lower_layer(self):
        im = Image.new("RGBA", SIZE, "red")
        im.putpixel((2, 3), (0, 0, 0, 0))
        im.save(self.root / "top.png")
        frames = self.images(
            {"file": "b.png", "at": 0, "frames": 3},
            {"file": "top.png", "at": 1, "frames": 1},
        )
        self.assertEqual(frames[1].getpixel((3, 3)), (255, 0, 0))
        self.assertEqual(frames[1].getpixel((2, 3)), LIGHT)
        self.assertEqual(frames[2].getpixel((3, 3)), LIGHT)

    def test_window_rotation_preserves_geometry_and_upright_fill(self):
        # A square matte must stay square on a 2:1 canvas. Only the aperture rotates.
        mask = Image.new("L", (8, 8))
        mask.paste(255, (0, 0, 4, 8))
        mask.save(self.root / "mask.png")
        fill = Image.new("RGB", SIZE, "red")
        fill.paste("blue", (8, 0, 16, 8))
        fill.save(self.root / "fill.png")
        layer = {
            "file": "fill.png", "at": 0, "frames": 3,
            "mask": {"file": "mask.png", "keys": [{"frame": 2, "angle": 180}]},
        }
        start, mid, end = self.images(layer)[:3]
        for frame in (start, mid, end):
            self.assertEqual(np.any(np.asarray(frame) != DARK, axis=2).sum(), 32)
        self.assertEqual(start.getpixel((4, 7)), (255, 0, 0))
        self.assertEqual(start.getpixel((8, 1)), DARK)
        self.assertEqual(mid.getpixel((4, 0)), (255, 0, 0))
        self.assertEqual(mid.getpixel((11, 3)), (0, 0, 255))
        self.assertEqual(mid.getpixel((11, 4)), DARK)
        self.assertEqual(end.getpixel((8, 7)), (0, 0, 255))

    def test_mask_stays_in_output_space_when_layer_moves_off_screen(self):
        Image.new("L", (8, 8), 255).save(self.root / "mask.png")
        layer = {
            "file": "b.png", "at": 0, "frames": 3,
            "rect": [-0.5, 0, 0.5, 1], "keys": [{"frame": 2, "rect": [0.5, 0, 1.5, 1]}],
            "mask": {"file": "mask.png", "scale": 0.5},
        }
        for frame, (l, r) in zip(self.images(layer), [(6, 8), (6, 10), (8, 10)]):
            expected = Image.new("RGB", SIZE, DARK)
            expected.paste(LIGHT, (l, 2, r, 6))
            np.testing.assert_array_equal(frame, expected)

    def test_sequence_mask_has_its_own_clock_even_on_retimed_and_hidden_frames(self):
        windows = self.root / "windows"
        windows.mkdir()
        for index in (7, 8, 10):
            Image.new("RGBA", SIZE, (index * 20, 90, 20, 255)).save(self.seq / f"{index:06d}.png")
        for i in range(4):
            mask = Image.new("L", SIZE)
            mask.paste(255, (i, 0, i + 1, 8))
            mask.save(windows / f"{i + 3:06d}.png")
        layer = {
            "sequence": "foreground", "frame_map": [7, 7, 8, 10], "at": 1, "frames": 4,
            "mask": {"sequence": "windows", "first": 3, "scale": 0,
                     "keys": [{"frame": 1, "scale": 1}]},
        }
        frames = self.images(layer)
        self.assertEqual(frames[1].getpixel((0, 1)), DARK)
        for i, expected in enumerate((140, 160, 200), 1):
            self.assertEqual(frames[i + 1].getpixel((i, 1)), (expected, 90, 20))
            self.assertEqual(frames[i + 1].getpixel((i - 1, 1)), DARK if i == 1 else LIGHT)

    def test_matte_inversion_holes_alpha_reveal_and_opacity(self):
        mask = Image.new("L", (8, 8), 255)
        mask.putpixel((0, 4), 127)
        mask.putpixel((1, 4), 0)
        mask.save(self.root / "mask.png")
        Image.new("RGBA", SIZE, (255, 0, 0, 128)).save(self.root / "fill.png")
        layer = {
            "file": "fill.png", "at": 0, "frames": 1, "mask": {"file": "mask.png", "invert": True},
            "reveal": "up", "amount": 0.5, "opacity": 0.5,
        }
        frame = self.images(layer)[0]
        self.assertEqual(frame.getpixel((0, 3)), DARK)
        self.assertEqual(frame.getpixel((4, 4)), (53, 56, 98))
        self.assertEqual(frame.getpixel((5, 4)), (82, 48, 84))
        self.assertEqual(frame.getpixel((6, 4)), DARK)
        self.assertEqual(frame.getpixel((0, 4)), (82, 48, 84))

    def test_layer_map_and_mask_validation(self):
        Image.new("L", (8, 8), 255).save(self.root / "mask.png")
        opts = {"file": "mask.png"}
        layer = {"file": "b.png", "at": 0, "frames": 2}
        for mask in (
            {}, {"file": "a.png"}, opts | {"sequence": "foreground"}, opts | {"first": 1},
            opts | {"keys": [{"frame": 2, "angle": 80}]}, opts | {"scale": [1, 2]},
            opts | {"center": [0.5]}, opts | {"invert": "yes"}, opts | {"scale": -1},
        ):
            with self.subTest(mask=mask), self.assertRaises(ValueError):
                self.plan(layer | {"mask": mask})
        for indices in ([1, 0], [0], [0, 0.1], [0, -1], [0, 1000000]):
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                self.plan({"at": 0, "frames": 2, "sequence": "foreground", "frame_map": indices})
        with self.assertRaises(ValueError):
            self.plan(layer | {"frame_map": [0, 1]})
        with self.assertRaises(ValueError):
            self.plan({"at": 0, "frames": 2, "sequence": "foreground", "first": 1, "frame_map": [0, 1]})

    def test_rejects_invalid_keys_and_global_intervals(self):
        layer = {"file": "a.png", "at": 2, "frames": 4}
        for order in ([2, 1], [1, 1], [0], [-1], [4], [1.5]):
            with self.subTest(order=order), self.assertRaises(ValueError):
                self.plan(dict(layer, keys=[{"frame": f, "opacity": 1} for f in order]))
        for changes in (
            {"at": -1},
            {"frames": 5},
            {"frames": 0},
            {"keys": [{"frame": 1}]},
            {"keys": [{"frame": 1, "zoom": 0}]},
            {"rect": [1, 0, 0, 1]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.plan(layer | changes)

    def test_rejects_gaps_rgb_and_size_changes_in_sequences(self):
        layer = {"sequence": "foreground", "at": 0, "frames": 3}
        for index in (0, 2):
            Image.new("RGBA", SIZE, "blue").save(self.seq / f"{index:06d}.png")
        with self.assertRaises(FileNotFoundError):
            self.plan(layer)
        for mode, size in (("RGB", SIZE), ("RGBA", (8, 8))):
            Image.new(mode, size, "blue").save(self.seq / "000001.png")
            with self.subTest(mode=mode, size=size), self.assertRaises(ValueError):
                self.plan(layer)


if __name__ == "__main__":
    unittest.main()
