"""Exercise temporal segmentation offline, without downloading a model."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mattes
import segment


class FakeSession:
    def __init__(self, levels):
        self.levels = iter(levels)
        self.history = []

    def run(self, names, feed):
        assert names == ["pha", "r1o", "r2o", "r3o", "r4o"]
        self.history.append([float(feed[f"r{i}i"].flat[0]) for i in range(1, 5)])
        rgb = feed["src"]
        assert rgb.dtype == np.float32 and rgb.shape[:2] == (1, 3)
        assert feed["downsample_ratio"].shape == (1,)
        alpha = np.full((1, 1, *rgb.shape[2:]), next(self.levels), np.float32)
        return [alpha, *(np.full((1, 1, 1, 1), i, np.float32) for i in range(1, 5))]


class TestSegment(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.args = argparse.Namespace(
            frames=root / "frames",
            out=root / "masks",
            model=root / "weights.onnx",
            crop=None,
            cuts=[],
        )
        self.args.frames.mkdir()
        for i in range(3):
            Image.new("RGB", (64, 48), (90, 50, 0)).save(self.args.frames / f"{i:06d}.png")

    def test_soft_crop_cut_and_matte_compatibility(self):
        self.args.crop = (3, 4, 48, 36)
        self.args.cuts = [2]
        session = FakeSession([0.7, 1.0, 0.5])
        with patch.object(segment, "load_model", return_value=session):
            segment.export(self.args)
            with self.assertRaisesRegex(ValueError, "already exists"):
                segment.export(self.args)
        self.assertEqual(session.history, [[0] * 4, [1, 2, 3, 4], [0] * 4])
        with Image.open(self.args.out / "000002.png") as mask:
            self.assertEqual((mask.size, mask.mode), ((64, 48), "L"))
            self.assertEqual(mask.getbbox(), (3, 4, 51, 40))
            self.assertEqual(mask.getpixel((3, 4)), 128)
        opts = argparse.Namespace(
            frames=self.args.frames,
            masks=self.args.out,
            add=None,
            subtract=None,
            choke=0,
            feather=0,
            out=self.args.out.parent / "key",
        )
        mattes.export(opts)
        self.assertTrue((opts.out / "rgba/000002.png").is_file())

    def test_one_miss_keeps_neighbors_and_resets_memory(self):
        session = FakeSession([0.7, 0.01, 1.0])
        with patch.object(segment, "load_model", return_value=session):
            with self.assertRaisesRegex(ValueError, "000001.png"):
                segment.export(self.args)
        self.assertEqual(session.history[2], [0] * 4)
        self.assertEqual(mattes.names(self.args.out), {"000000.png", "000002.png"})
        log = json.loads((self.args.out / "review.json").read_text())
        self.assertEqual(log["missing"], ["000001.png"])

    def test_bad_inputs_and_invalid_inference_do_not_publish(self):
        with patch.object(segment, "load_model", return_value=FakeSession([1.0, np.nan])):
            self.args.cuts = [3]
            with self.assertRaisesRegex(ValueError, "--cuts"):
                segment.export(self.args)
            self.args.cuts = []
            self.args.crop = (0, 8, 64, 48)
            with self.assertRaisesRegex(ValueError, "--crop"):
                segment.export(self.args)
            self.args.crop = None
            with self.assertRaisesRegex(ValueError, "Invalid alpha"):
                segment.export(self.args)
        self.assertFalse(self.args.out.exists())

    def test_corrupt_model_rejected_before_runtime_load(self):
        with self.args.model.open("wb") as file:
            file.truncate(14_975_696)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            segment.load_model(self.args.model)


if __name__ == "__main__":
    unittest.main()
