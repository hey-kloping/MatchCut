"""Keep musical time, global time and per-layer time separate."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "montage_cues", Path(__file__).resolve().parents[1] / "scripts" / "cues.py"
)
cues = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cues)


def event(name, near, layer="body", **kwargs):
    return dict(name=name, near=near, layer=layer, action="move", **kwargs)


class TestCues(unittest.TestCase):
    report = dict(
        fps="48000/1001",
        has_audio=True,
        start_s=6.53,
        duration_s=3,
        candidates=[
            dict(frame=51, strength=0.3, band="high"),
            dict(frame=53, strength=0.65, band="mid"),
            dict(frame=56, strength=0.9, band="low"),
        ],
    )

    def test_nearest_then_strength_and_global_offset(self):
        score = [event("open", 52), event("top", 54, "upper", radius=3)]
        data = cues.schedule(self.report, score, 120)
        self.assertEqual(data["fps"], "48000/1001")
        self.assertEqual(data["start_s"], 6.53)
        self.assertEqual(data["cues"]["open"]["frame"], 173)
        self.assertEqual(data["cues"]["top"]["frame"], 173)
        self.assertEqual(data["cues"]["top"]["delta"], -1)
        self.assertEqual(data["cues"]["open"]["hit"]["band"], "mid")

    def test_locked_and_unmatched_events_keep_their_times(self):
        score = [event("locked", 52, radius=0), event("quiet", 75)]
        data = cues.schedule(self.report, score, -15)
        self.assertEqual([c["frame"] for c in data["cues"].values()], [37, 60])
        self.assertTrue(all(c["hit"] is None for c in data["cues"].values()))

    def test_reject_collisions_bad_types_and_ranges(self):
        for events in (
            [event("a", 52), event("b", 54)],
            [event("a", 52), event("a", 71)],
            [event("a", -1)],
            [event("a", 144)],
            [event("a", 4, radius=-1)],
            [event("a", 51.0)],
            [],
        ):
            with self.subTest(events=events), self.assertRaises(ValueError):
                cues.schedule(self.report, events, 0)
        with self.assertRaises(ValueError):
            cues.schedule(self.report, [event("early", 2)], -5)


if __name__ == "__main__":
    unittest.main()
