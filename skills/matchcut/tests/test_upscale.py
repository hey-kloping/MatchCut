"""Offline planning, cut isolation and opt-in local neural export tests."""

import argparse
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from fractions import Fraction
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import upscale as sr


class TestPlan(unittest.TestCase):
    def test_boundaries(self):
        plan = dict(film_at=12, cuts=[8], restored=True, roi=[[[12, 20, 20, 24], [22, 60, 40, 32]]])
        sr.validate(plan, 96, 64, 24)
        self.assertEqual(sr.parameters(plan, 7), (0.66, False, None))
        self.assertEqual(sr.parameters(plan, 8), (0.66, True, None))
        self.assertEqual(sr.parameters(plan, 12), (0.74, True, (20, 20, 24, 0.2)))
        self.assertEqual(sr.parameters(plan, 17), (0.74, False, (40, 30, 28, 1)))
        self.assertIsNone(sr.parameters(plan, 23)[2])
        self.assertEqual(sr.parameters({}, 1), (0.75, False, None))
        self.assertEqual(sr.parameters(dict(film_at=0), 1), (0.84, False, None))

    def test_invalid_plan(self):
        for data in (
            dict(cuts=[-1]),
            dict(restored="true"),
            dict(film_at=8),
            dict(roi=[[]]),
            dict(roi=[[[0, 0, 0, 2]], [[0, 0, 0, 2]]]),
            dict(samples=[[3, 0, 64]]),
            dict(roi=[[[0, 0, 0, float("nan")]]]),
            dict(cut=[2]),
        ):
            with self.subTest(plan=data), self.assertRaises(ValueError):
                sr.validate(data, 96, 64, 8)

    def test_movie_timescale_including_large_boxes(self):
        def box(kind, payload):
            return (8 + len(payload)).to_bytes(4, "big") + kind + payload

        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "test.mp4"
            for version, scale in [(0, 1000), (1, 48000)]:
                header = bytes([version]) + bytes(19 if version else 11) + scale.to_bytes(4, "big")
                payload = box(b"mvhd", header)
                file.write_bytes(
                    box(b"mdat", b"mvhd")
                    + b"\0\0\0\1moov"
                    + (16 + len(payload)).to_bytes(8, "big")
                    + payload
                )
                self.assertEqual(sr.movie_timescale(file), scale)
            file.write_bytes(box(b"moov", box(b"mvhd", b"\x01")))
            with self.assertRaisesRegex(ValueError, "truncated"):
                sr.movie_timescale(file)

    @patch.object(sr, "movie_timescale", return_value=1000)
    def test_preflight_rejects_vfr_hdr_and_missing_tags(self, _scale):
        v = dict(
            codec_type="video",
            width=1080,
            height=1920,
            pix_fmt="yuv420p",
            time_base="1/90000",
            avg_frame_rate="30",
        )
        with patch.object(sr, "probe", return_value={"streams": [v]}), patch.object(
            sr, "packets"
        ) as packets:
            packets.return_value = [(0, Fraction(1, 30), None)]
            with self.assertRaisesRegex(ValueError, "unknown"):
                sr.source_spec("s")
            self.assertEqual(sr.source_spec("s", assume=True)["fps"], "30")
            v["color_transfer"] = "smpte2084"
            with self.assertRaisesRegex(ValueError, "unsupported"):
                sr.source_spec("s", assume=True)
            v.update(color_transfer="bt709", color_space="bt709", color_range="tv")
            packets.return_value.append((Fraction(1, 15), Fraction(1, 30), None))
            with self.assertRaisesRegex(ValueError, "VFR"):
                sr.source_spec("s")

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "sample.mp4"
            dest = Path(d) / "sample-4K.mp4"
            source.write_bytes(b"input")
            dest.write_bytes(b"existing")
            args = argparse.Namespace(
                sources=[source],
                plan=None,
                denoise=0.16,
                out_dir=Path(d),
                allow_small=False,
                assume_bt709=False,
            )
            spec = dict(width=1080, height=1920, frames=1)
            with patch.object(sr, "source_spec", return_value=spec), self.assertRaises(
                FileExistsError
            ):
                sr.run(args)
            self.assertEqual(source.read_bytes(), b"input")
            self.assertEqual(dest.read_bytes(), b"existing")


@unittest.skipUnless(find_spec("cv2"), "OpenCV is optional")
class TestPixels(unittest.TestCase):
    def test_histories(self):
        from sr_frame import Reconstruct

        f = Reconstruct(64, 96)
        y = np.full((96, 64), 112, np.uint8)
        net = np.full((192, 128, 3), 112, np.float32)
        net[:, ::2] += 3
        f.detail(y, net, True)
        static = f.detail(y, net - 3, False)[1]
        fresh = f.detail(y, net - 3, True)[1]
        self.assertGreater(abs(static - fresh).max(), 0.01)
        scene = f.detail(y + 30, net, False)[1]
        np.testing.assert_array_equal(scene, f.detail(y + 30, net, True)[1])

    def test_reject_stripes_and_retry_nonfinite(self):
        from sr_frame import stable_prediction

        rgb = np.full((96, 64, 3), 120, np.uint8)
        bad = np.full((192, 128, 3), 120, np.float32)
        bad[60:90, :, 0] = 200
        with self.assertRaisesRegex(ValueError, "frame 4"):
            stable_prediction(unittest.mock.Mock(**{"predict.return_value": bad}), rgb, None, 4)
        bad[:] = float("nan")
        model = unittest.mock.Mock(**{"predict.side_effect": [bad, np.full_like(bad, 120)]})
        out, retries = stable_prediction(model, rgb, None, 5)
        self.assertTrue(np.isfinite(out).all())
        self.assertEqual(retries, 1)

    @unittest.skipUnless(
        find_spec("torch") and os.getenv("MATCH_CUT_SR_WEIGHTS"), "Local weights required"
    )
    def test_optional_model_export_with_aac(self):
        if not shutil.which("ffmpeg") or "yuv420p10le" not in sp.check_output(
            ["ffmpeg", "-v", "error", "-h", "encoder=libx265"], text=True
        ):
            self.skipTest("requires FFmpeg and 10-bit x265")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / "input.mp4"
            sp.run(
                [
                    *sr.FF,
                    "-f",
                    "lavfi",
                    "-i",
                    "color=gray:s=108x192:r=48000/1001:d=0.09",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=r=48000:d=0.09",
                    "-af",
                    "atrim=end_sample=4291",
                    "-movie_timescale",
                    "48000",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    *sr.COLOR,
                    "-c:a",
                    "aac",
                    "-metadata", "title=private-source",
                    "-metadata", "comment=test-annotation",
                    str(src),
                ],
                check=True,
            )
            plan = root / "plan.json"
            plan.write_text(
                json.dumps(
                    {
                        src.name: dict(
                            film_at=1, roi=[[[1, 52, 96, 42], [3, 54, 96, 42]]], samples=[[2, 52, 96]]
                        )
                    }
                ),
                encoding="utf-8",
            )
            cmd = [
                sys.executable,
                str(ROOT / "scripts/upscale.py"),
                str(src),
                "--plan",
                str(plan),
                "--allow-small",
                "--device",
                "cpu",
                "--out-dir",
                str(root / "test"),
            ]
            sp.run([*cmd, "--check"], capture_output=True, check=True, timeout=30)
            self.assertFalse((root / "test").exists())
            res = sp.run(cmd, text=True, capture_output=True, timeout=90)
            self.assertEqual(res.returncode, 0, res.stderr)
            tags = sp.check_output(["ffprobe", "-v", "error", "-show_entries",
                "format_tags:stream_tags", "-of", "json", str(root / "test/input-2x.mp4")])
            self.assertNotIn(b"private-source", tags)
            self.assertNotIn(b"test-annotation", tags)
            qc = root / "test/qc"
            report = json.loads((qc / "input-2x.json").read_text(encoding="utf-8"))
            self.assertTrue(report["verified_all_pts"])
            self.assertTrue(report["audio_packet_times_and_hashes_identical"])
            self.assertEqual(report["frame_count"], 5)
            with Image.open(qc / "input-2x.png") as im:
                self.assertEqual(im.size, (432, 376))


if __name__ == "__main__":
    unittest.main()
