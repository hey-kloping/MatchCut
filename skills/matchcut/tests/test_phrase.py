import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from phrase import schedule
from cues import schedule as place


class PhraseTest(unittest.TestCase):
    def test_fractional_rate_and_no_extra_beat(self):
        for origin in (455, 649, 785):
            m = schedule(110, "48000/1001", 8, 4, origin)
            self.assertEqual(m["beats"][28]["in_group"], 5)
            self.assertEqual(m["beats"][-1]["near"], 811)
            self.assertEqual(m["last_beat_frame"], origin + 811)
            self.assertEqual(m["end_exclusive"], origin + 837)
            self.assertEqual(m["end_sample_local_48000"], 837818)
            self.assertEqual(len(m["beats"]), 32)
            self.assertEqual(m["beats"][28]["subdivisions"][-1], 752)

    def test_pickup_is_counted_once(self):
        plan = schedule("120", "30", 4, 2, 100, "0.4", 2)
        self.assertEqual(plan["beats"][0]["frame"], 112)
        self.assertEqual(plan["end_exclusive"], 232)
        report = dict(has_audio=True, start_s=3, fps="30", duration_s=5,
                      candidates=[dict(frame=118, strength=1)])
        events = [dict(name="landing", layer="body", action="hit",
                       near=plan["beats"][-1]["near"], radius=0)]
        self.assertEqual(place(report, events, 100)["cues"]["landing"]["frame"], 217)

    def test_round_only_absolute_boundaries(self):
        grid = schedule("119.88", "30000/1001", 8, 92)
        self.assertEqual(grid["frames"], 11040)
        self.assertEqual(grid["beats"][400]["frame"], 6000)
        self.assertEqual(schedule(120, 25, 4)["beats"][1]["near"], 13)

    def test_invalid(self):
        for kwargs in [dict(groups=0), dict(at=-3), dict(divide=0),
                       dict(pickup=-.1), dict(groups=1.5), dict(group=0)]:
            with self.assertRaises(ValueError):
                schedule(150, 60, **kwargs)
        with self.assertRaises(ValueError):
            schedule(0, 30)


if __name__ == "__main__":
    unittest.main()
