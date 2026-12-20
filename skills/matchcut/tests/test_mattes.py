"""Offline CLI checks using only temporary, synthetic frames."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

CLI = Path(__file__).resolve().parents[1] / "scripts" / "mattes.py"
SIZE = (24, 16)


class TestMattes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "new cutouts"
        for folder in ("frames", "masks", "add", "subtract"):
            (self.root / folder).mkdir()
        for i, box in enumerate(((0, 0, 4, 4), (14, 6, 24, 16))):
            Image.new("RGB", SIZE, (220, 10, 30)).save(self.root / f"frames/{i:06d}.png")
            self.paint("masks", i, box)

    def paint(self, folder, index, box):
        image = Image.new("L", SIZE)
        image.paste(255, box)
        image.save(self.root / folder / f"{index:06d}.png")

    def invoke(self, *options, fail=False):
        result = subprocess.run(
            [
                sys.executable,
                str(CLI),
                "--frames",
                "frames",
                "--masks",
                "masks",
                "--out",
                str(self.out),
                *options,
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 2 if fail else 0, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_edits_alpha_and_qc(self):
        Image.new("RGBA", SIZE, (40, 60, 240, 128)).save(self.root / "frames/000000.png")
        self.paint("add", 0, (4, 0, 6, 4))
        self.paint("subtract", 0, (1, 1, 3, 3))
        self.invoke("--add", "add", "--subtract", "subtract")
        with Image.open(self.out / "rgba/000000.png") as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.getpixel((4, 0)), (40, 60, 240, 128))
            self.assertEqual(im.getpixel((1, 1))[3], 0)
        with Image.open(self.out / "proof.jpg") as proof:
            proof.verify()
        report = json.loads((self.out / "qc.json").read_text(encoding="utf-8"))
        first, last = report["frames"]
        self.assertEqual(first["bbox"], [0, 0, 6, 4])
        self.assertEqual(first["edges"], ["left", "top"])
        self.assertEqual(last["edges"], ["right", "bottom"])
        self.assertEqual(last["flags"], ["area_jump", "centroid_jump"])
        self.invoke(fail=True)
        self.assertTrue((self.out / "rgba/000001.png").is_file())

    def test_static_wall_is_flagged_even_without_motion(self):
        for i in range(2):
            self.paint("masks", i, (0, 1, 24, 14))
        self.invoke()
        report = json.loads((self.out / "qc.json").read_text(encoding="utf-8"))
        self.assertEqual([r["flags"] for r in report["frames"]], [["large_mask"]] * 2)

    def test_feather_and_choke(self):
        self.invoke("--choke", "1", "--feather", "0.6")
        with Image.open(self.out / "rgba/000001.png") as im:
            alpha = im.getchannel("A")
            self.assertTrue(0 < alpha.getpixel((14, 10)) < 128)
            self.assertEqual(alpha.getpixel((20, 10)), 255)

    def test_expansion_and_source_transparency(self):
        frame = Image.new("RGBA", SIZE, (40, 60, 240, 255))
        frame.putpixel((0, 0), (40, 60, 240, 0))
        frame.save(self.root / "frames/000000.png")
        self.invoke("--choke", "-4")
        with Image.open(self.out / "rgba/000000.png") as im:
            alpha = im.getchannel("A")
            self.assertEqual(alpha.getpixel((0, 0)), 0)
            self.assertEqual(alpha.getbbox(), (0, 0, 8, 8))

    def test_invalid_inputs_leave_no_output(self):
        second = self.root / "masks/000001.png"
        for image in (
            Image.new("L", SIZE),
            Image.new("L", (5, 5), 255),
            Image.new("RGB", SIZE, "red"),
        ):
            image.save(second)
            self.invoke(fail=True)
            self.assertFalse(self.out.exists())
        second.unlink()
        self.invoke(fail=True)
        (self.root / "frames/000001.png").rename(self.root / "frames/000002.png")
        self.paint("masks", 2, (1, 1, 4, 4))
        self.invoke(fail=True)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
