import io
import json
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sr_audit as sr


class AuditTest(unittest.TestCase):
    def test_display_order_and_timescale(self):
        a = dict(time_base="1/30", codec_type="video")
        b = dict(time_base="1/300", codec_type="video")
        left = dict(packets=[dict(pts=n, duration=1) for n in (0, 2, 1)])
        right = dict(packets=[dict(pts=n * 10, duration=10) for n in range(3)])
        with patch.object(sr, "_query", side_effect=[left, right]):
            self.assertEqual(sr._timing("a", "b", a, b), 3)
        right["packets"][1]["pts"] += 1
        with patch.object(sr, "_query", side_effect=[left, right]):
            with self.assertRaisesRegex(ValueError, "video frame 1"):
                sr._timing("a", "b", a, b)

    def test_audio_change(self):
        audio = dict(time_base="1/48000", codec_type="audio")
        data = [dict(packets=[dict(pts=-1024, duration=1024, data_hash=h)]) for h in ("one", "two")]
        with patch.object(sr, "_query", side_effect=data):
            with self.assertRaisesRegex(ValueError, "SHA-256.*audio packet 0"):
                sr._timing("a", "b", audio, audio)

    def test_only_one_chroma_row_changed(self):
        # A four-code-value shift in one row is easy to miss in a global average.
        base = bytes([128]) * (32 * 16 * 3 // 2)
        changed = bytearray(base)
        i = 32 * 16 + 16 * 2
        changed[i : i + 16] = bytes([132]) * 16
        inputs = [io.BytesIO(base + base), io.BytesIO(base + changed)]
        with patch.object(sr, "_decode", side_effect=inputs):
            with self.assertRaisesRegex(ValueError, "Frame 1, Cb: proxy row 2"):
                sr._compare("a", "b", 320, 160, 2, False)

    def test_global_cast_and_truncated_tail(self):
        original = bytes([128]) * 96
        for replacement, reason in (
            (bytes([130]) * 96, "absolute bias"),
            (original[:-1], "Truncated decode"),
        ):
            streams = [io.BytesIO(original), io.BytesIO(replacement)]
            with patch.object(sr, "_decode", side_effect=streams):
                with self.assertRaisesRegex(ValueError, reason):
                    sr._compare("a", "b", 80, 80, 1, False)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_end_to_end(self):
        encoders = sp.check_output(["ffmpeg", "-v", "error", "-encoders"], text=True)
        if "libx265" not in encoders or "libx264" not in encoders:
            self.skipTest("requires libx264 and libx265")
        formats = sp.check_output(["ffmpeg", "-v", "error", "-h", "encoder=libx265"], text=True)
        if "yuv420p10le" not in formats:
            self.skipTest("requires 10-bit x265")
        with tempfile.TemporaryDirectory() as folder:
            src, dst = (Path(folder) / name for name in ("source clip.mp4", "master.mp4"))
            ff = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
            for audio, size in ((True, "90x160"), (False, "160x90")):
                with self.subTest(audio=audio):
                    tone = ["-f", "lavfi", "-i", "sine=d=0.2:r=48000", "-c:a", "aac"] if audio else []
                    sp.run(
                        [
                            *ff,
                            "-f",
                            "lavfi",
                            "-i",
                            f"color=red:s={size}:r=30000/1001:d=0.2",
                            *tone,
                            "-c:v",
                            "libx264",
                            str(src),
                        ],
                        check=True,
                    )
                    filters = (
                        "scale=2*iw:2*ih,format=yuv420p10le,"
                        "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
                    )
                    sp.run(
                        [
                            *ff,
                            "-i",
                            str(src),
                            "-vf",
                            filters,
                            "-c:v",
                            "libx265",
                            "-x265-params",
                            "log-level=error:pools=1",
                            "-preset",
                            "ultrafast",
                            "-tag:v",
                            "hvc1",
                            "-color_range",
                            "tv",
                            "-colorspace",
                            "bt709",
                            "-color_primaries",
                            "bt709",
                            "-color_trc",
                            "bt709",
                            "-video_track_timescale",
                            "60000",
                            "-c:a",
                            "copy",
                            str(dst),
                        ],
                        check=True,
                    )
                    result = sr.audit(src, dst)
                    self.assertEqual(result["frame_count"], 6)
                    self.assertEqual(result["audio_packets"] > 0, audio)
                    self.assertTrue(result["verified_all_pts"])
                    json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
