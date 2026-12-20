"""Opt-in SDR conversion and high-bit-depth source decoding."""

import json
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import normalize as norm
import render
from sr_audit import probe

HD = dict(width=1920, height=1080, pix_fmt="yuv420p10le", color_space="bt709",
          color_transfer="bt709", color_primaries="bt709", color_range="tv")
TAGS = "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709"


class Guards(unittest.TestCase):
    def test_missing_tags_and_unsupported_sources(self):
        missing = dict(HD)
        del missing["color_range"]
        with self.assertRaisesRegex(ValueError, "assume-bt709"):
            norm.filters(missing, 30, False)
        self.assertIn("in_range=tv", norm.filters(missing, 30, True))
        for change in (dict(color_transfer="smpte2084"), dict(color_transfer="arib-std-b67"),
                       dict(color_space="bt2020nc"), dict(codec_tag_string="dvh1"),
                       dict(side_data_list=[{"side_data_type": "DOVI configuration record"}]),
                       dict(field_order="tt"), dict(pix_fmt="yuva420p")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                norm.filters({**HD, **change}, 30, True)

    def test_geometry(self):
        v = dict(width=720, height=576, sample_aspect_ratio="16:15")
        self.assertEqual(norm.layout(v), (1920, 1080, 1440, 1080))
        v["side_data_list"] = [{"rotation": -90}]
        self.assertEqual(norm.layout(v), (1080, 1920, 1080, 1440))
        with self.assertRaises(ValueError):
            norm.layout(dict(HD, tags={"rotate": "45"}))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class WorkingCopy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.source = self.dir / "source.mp4"
        self.out = self.dir / "normalized.mp4"

    def ff(self, *args):
        return sp.check_output([*norm.FF, *map(str, args)])

    def test_10bit_shot_and_layer(self):
        # FFV1 avoids a build-time dependency on a 10-bit AVC or HEVC encoder.
        source = self.dir / "input.mkv"
        self.ff("-f", "lavfi", "-i", "color=c=red:s=96x64:r=25:d=0.16", "-c:v", "ffv1",
                "-pix_fmt", "yuv420p10le", *norm.COLOR, source)
        self.assertEqual(probe(source)["streams"][0]["pix_fmt"], "yuv420p10le")
        plan = self.dir / "edit.json"
        shot = {"file": source.name, "frames": 3}
        plan.write_text(json.dumps(dict(size=[96, 64], fps=25, shots=[shot],
                                        layers=[dict(shot, at=0, opacity=.5)])), encoding="utf-8")
        render.render(render.plan(plan), self.out)
        rendered = probe(self.out)["streams"][0]
        for key in ("color_space", "color_transfer", "color_primaries", "color_range"):
            self.assertEqual(rendered[key], HD[key])
        frame = self.ff("-i", self.out, "-frames:v", 1, "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
        pixels = np.frombuffer(frame, np.uint8).reshape(64, 96, 3)
        self.assertGreater(pixels[:, :, 0].mean(), 220)
        self.assertLess(pixels[:, :, 1:].mean(), 45)

    def test_vfr_rotation_sound_and_metadata(self):
        raw = self.dir / "take.mp4"
        self.ff("-f", "lavfi", "-i", "color=c=white:s=160x120:r=30:d=0.4",
                "-f", "lavfi", "-i", "sine=d=0.2:r=44100", "-map", "0:v", "-map", "1:a",
                "-map", "1:a", "-vf", r"select=not(eq(n\,4))," + TAGS, "-fps_mode", "vfr",
                "-c:v", "libx264", *norm.COLOR, "-c:a", "aac", raw)
        output = ["-metadata", "comment=private", self.source]
        if b"display_rotation" in self.ff("-h", "full"):
            self.ff("-display_rotation:v:0", "90", "-i", raw, "-map", "0", "-c", "copy", *output)
        else:
            self.ff("-i", raw, "-map", "0", "-c", "copy", "-metadata:s:v:0", "rotate=90", *output)
        with self.assertRaisesRegex(ValueError, "audio-index"):
            norm.normalize(self.source, self.out, "30000/1001")
        with self.assertRaisesRegex(ValueError, "No audio track"):
            norm.normalize(self.source, self.out, "30000/1001", audio_index=2)
        spec = norm.normalize(self.source, self.out, "30000/1001", audio_index=1)
        self.assertEqual((spec["width"], spec["height"]), (1080, 1920))
        self.assertEqual(spec["frames"], 12)
        self.assertEqual(Fraction(spec["fps"]), Fraction(30000, 1001))
        self.assertTrue(spec["audio"])
        info = probe(self.out)
        self.assertNotIn("comment", info["format"]["tags"])
        self.assertEqual(info["streams"][1]["sample_rate"], "48000")
        self.assertEqual(info["streams"][1]["channels"], 2)
        raw = self.ff("-i", self.out, "-frames:v", 1, "-f", "rawvideo", "-pix_fmt", "gray", "-")
        pixels = np.frombuffer(raw, np.uint8).reshape(1920, 1080)
        self.assertLess(pixels[:230].mean(), 5)
        self.assertGreater(pixels[245:1675].mean(), 240)
        self.assertLess(pixels[1690:].mean(), 5)
        with self.assertRaises(FileExistsError):
            norm.normalize(self.source, self.out, "25", mute=True)
        with self.assertRaises(FileExistsError):
            norm.normalize(self.source, self.source, "25", mute=True)

    def test_full_range_conversion_and_mute(self):
        self.ff("-f", "lavfi", "-i", "color=black:s=160x90:r=24:d=0.125",
                "-f", "lavfi", "-i", "sine=d=0.125", "-vf", "scale=out_range=pc," + TAGS,
                "-c:v", "libx264", *norm.COLOR[2:], "-color_range", "pc", "-c:a", "aac",
                self.source)
        self.assertEqual(probe(self.source)["streams"][0]["color_range"], "pc")
        spec = norm.normalize(self.source, self.out, 24, mute=True)
        self.assertFalse(spec["audio"])
        pixels = self.ff("-i", self.out, "-frames:v", 1, "-f", "rawvideo", "-pix_fmt", "yuv420p", "-")
        self.assertAlmostEqual(np.frombuffer(pixels, np.uint8)[:1920*1080].mean(), 16, delta=1)

    def test_delayed_sound_keeps_its_offset(self):
        self.ff("-f", "lavfi", "-i", "color=white:s=160x90:r=25:d=0.6",
                "-itsoffset", "0.2", "-f", "lavfi", "-i", "sine=frequency=600:d=0.21:r=48000",
                "-c:v", "libx264", "-vf", TAGS, "-c:a", "aac", *norm.COLOR, self.source)
        norm.normalize(self.source, self.out, "25")
        raw = self.ff("-i", self.out, "-vn", "-ac", 1, "-ar", 48000, "-f", "f32le", "-")
        active = np.flatnonzero(np.abs(np.frombuffer(raw, dtype="<f4")) > .03)
        self.assertAlmostEqual(active[0] / 48000, .2, delta=.005)
        self.assertAlmostEqual(active[-1] / 48000, .41, delta=.005)
