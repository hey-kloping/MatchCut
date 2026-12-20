import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from rank import rank


class Ranking(unittest.TestCase):
    def setUp(self):
        self.a = [[.3, .1], [.7, .4], [.4, .8]]
        self.b = [[.4, .1], [.8, .4], [.5, .8]]
        self.c = [[.5, .1], [.9, .4], [.6, .8]]
        self.item = dict(name="turn", size=[100, 200], points=self.b,
                         following=self.c, phase="turn")
        self.spec = dict(size=[100, 200], previous=self.a, target=self.b,
                         candidates=[self.item], phase="turn")

    def test_motion_breaks_tie(self):
        self.spec["candidates"].insert(0, dict(self.item, name="away", following=self.a))
        first, other = rank(self.spec)["ranked"]
        self.assertEqual(first["cost"], 0)
        self.assertEqual(first["name"], "turn")
        self.assertEqual(other["motion_error_px"], 20)

    def test_rejects_wrong_phase_and_identical_points(self):
        self.spec["candidates"] += [dict(self.item, name="late", phase="impact"),
                                    dict(self.item, name="bad", points=[self.a[0]] * 3)]
        self.assertEqual(len(rank(self.spec)["rejected"]), 2)

    def test_flip_both_position_and_velocity(self):
        self.item.update(flip=True, points=[[1-x,y] for x,y in self.b],
                         following=[[1-x,y] for x,y in self.c])
        self.assertEqual(rank(self.spec)["ranked"][0]["cost"], 0)

    def test_invalid_measurement(self):
        self.item["following"] = [[1, 1]]
        with self.assertRaises(ValueError):
            rank(self.spec)
