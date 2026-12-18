import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps"))
from music_app.data import FEATURES
from music_app.genre import distribution_bins, tracks_in_band


class GenreDiscoveryTests(unittest.TestCase):
    def test_each_dot_finds_exactly_its_songs(self):
        for feature in FEATURES:
            with self.subTest(feature=feature):
                values = {"tempo": [114.99, 115, 120, 124.99, 125],
                          "duration_min": [2.24, 2.25, 2.5, 2.74, 2.75]}.get(
                              feature, [0, .05, .149, .15, 1])
                rows = pd.DataFrame({"track_genre": ["rock"] * 5 + ["jazz"],
                                     feature: values + [values[2]]})
                points, _ = distribution_bins(rows, feature, None)
                found = []
                for _, point in points.iterrows():
                    matches = tracks_in_band(rows, feature, point)
                    self.assertEqual(len(matches), point["count"])
                    self.assertTrue(matches.track_genre.eq(point.genre).all())
                    found.extend(matches.index)
                self.assertCountEqual(found, rows.index)
