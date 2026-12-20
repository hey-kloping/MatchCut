"""No downloads. Set MATCH_CUT_SR_WEIGHTS to also exercise both pretrained networks."""

import hashlib
import io
import os
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sr_models as sr


class ModelTests(unittest.TestCase):
    def test_required_weights_and_digest(self):
        digest = hashlib.sha256(b"known").hexdigest()
        hashes = {name: digest for name in sr.HASHES}
        with patch.dict(sr.HASHES, hashes):
            with patch.object(Path, "open", side_effect=lambda *a: io.BytesIO(b"known")):
                self.assertEqual(set(sr.check_weights(".")), {sr.WDN, sr.GENERAL})
                self.assertEqual(set(sr.check_weights(".", True)), set(hashes))
            with patch.object(Path, "open", return_value=io.BytesIO(b"changed")):
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    sr.check_weights(".")

    def test_roi_even_origin_and_feather(self):
        rgb = np.zeros((480, 704, 3), dtype="u1")
        rgb[:, :, 0] = np.arange(704) % 2
        rgb[:, :, 1] = np.arange(480)[:, None] % 2
        result = np.zeros((960, 1408, 3), dtype="f")

        def predict(crop):
            self.assertEqual(crop.shape, (448, 640, 3))
            np.testing.assert_array_equal(crop[0, 0], [0, 0, 0])
            return np.full((896, 1280, 3), 100, dtype="f")

        sr._refine(rgb, result, (353, 241, 160, 0.5), predict)
        self.assertAlmostEqual(result[482, 706, 0], 38.5)
        self.assertTrue(0 < result[482, 906, 0] < 38.5)
        self.assertEqual(result[482, 1006, 0], 0)
        self.assertEqual(np.count_nonzero(result[:10]), 0)

    def test_validate_before_inference(self):
        model = sr.Restorer.__new__(sr.Restorer)
        model.plus = None
        with self.assertRaisesRegex(ValueError, "even"):
            model.predict(np.zeros((32, 45, 3), dtype="u1"))
        rgb = np.zeros((32, 44, 3), dtype="u1")
        with self.assertRaisesRegex(ValueError, "use_plus"):
            model.predict(rgb, (14, 8, 9, 1))
        model.plus = object()
        for roi in ((14, 8, 9, 1.1), (14, 8, 0, 1), (44, 8, 9, 1), (0, -1, 9, 1)):
            with self.subTest(roi=roi), self.assertRaisesRegex(ValueError, "ROI"):
                model.predict(rgb, roi)

    @unittest.skipUnless(find_spec("torch"), "PyTorch is optional")
    def test_folded_head_matches_4x_area_before_clipping(self):
        import torch
        from torch.nn import functional as F

        generator = torch.Generator().manual_seed(17)
        x = torch.randn(1, 4, 7, 11, generator=generator)
        w = torch.randn(48, 4, 3, 3, generator=generator)
        b = torch.randn(48, generator=generator)
        expected = F.avg_pool2d(F.pixel_shuffle(F.conv2d(x, w, b), 4), 2)
        actual = F.pixel_shuffle(F.conv2d(x, sr._fold_head(w), sr._fold_head(b)), 2)
        torch.testing.assert_close(actual, expected)

    @unittest.skipUnless(find_spec("torch") and os.getenv("MATCH_CUT_SR_WEIGHTS"), "Local weights required")
    def test_real_networks(self):
        model = sr.Restorer(Path(os.environ["MATCH_CUT_SR_WEIGHTS"]), device="cpu", use_plus=True)
        rgb = np.random.default_rng(2).integers(0, 256, (40, 56, 3), dtype="u1")
        base = model.predict(rgb)
        refined = model.predict(rgb, roi=(28, 20, 18, 0.8))
        self.assertEqual(refined.shape, (80, 112, 3))
        self.assertEqual(refined.dtype, np.float32)
        self.assertTrue(refined.flags.c_contiguous)
        self.assertTrue(0 <= refined.min() <= refined.max() <= 255)
        self.assertGreater(np.abs(base - refined).max(), 1)
        np.testing.assert_array_equal(base[:8], refined[:8])


if __name__ == "__main__":
    unittest.main()
