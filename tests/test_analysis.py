"""Hand-checkable collection fixtures; no database or real DATA files needed."""

import math
import unittest
from unittest.mock import patch

from app_model.analysis import EarthquakeAnalysis
from earthquake import Earthquake


class EarthquakeAnalysisChecks(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(time="2023-02-06 10:00:00", place=place, mag=mag, mag_type="mw",
                 depth_km=depth, significance=100, tsunami=0)
            for place, mag, depth in [
                ("A", -1.0, 20.0), ("B", 4.2, 2.0),
                ("C", 4.3, 8.0), ("D", 6.0, 40.0),
            ]
        ]
        self.quakes = [Earthquake(**row) for row in self.rows]
        self.analysis = EarthquakeAnalysis(self.quakes)

    def test_constructor_owns_its_list_but_preserves_event_identity(self):
        self.assertIsNot(self.analysis.earthquakes, self.quakes)
        for stored, supplied in zip(self.analysis.earthquakes, self.quakes):
            self.assertIs(stored, supplied)
        self.quakes.pop()
        self.assertEqual(self.analysis.to_records(), self.rows)
        self.analysis.earthquakes.pop(0)
        self.assertEqual([quake.place for quake in self.quakes], ["A", "B", "C"])

    def test_constructor_materializes_an_iterator_for_repeated_use(self):
        analysis = EarthquakeAnalysis(iter(self.quakes))
        self.assertEqual(analysis.to_records(), self.rows)
        self.assertEqual(analysis.to_records(), self.rows)

    def test_magnitude_threshold_is_inclusive_without_rounding(self):
        cases = [(4.2, self.rows[1:]),
                 (math.nextafter(4.2, -math.inf), self.rows[1:]),
                 (math.nextafter(4.2, math.inf), self.rows[2:])]
        for minimum, expected in cases:
            with self.subTest(minimum=minimum):
                filtered = self.analysis.filter_magnitude(minimum)
                self.assertEqual(filtered.to_records(), expected)

    def test_filter_uses_the_events_magnitude_method(self):
        boundary = self.quakes[1]
        with patch.object(boundary, "meets_magnitude", wraps=boundary.meets_magnitude) as meets:
            filtered = self.analysis.filter_magnitude(4.2)
            meets.assert_called_once_with(4.2)
        self.assertIs(filtered.earthquakes[0], boundary)

    def test_filter_returns_independent_collections_and_keeps_original_order(self):
        filtered = self.analysis.filter_magnitude(4.2)
        stricter = filtered.filter_magnitude(6.0)
        self.assertIsInstance(filtered, EarthquakeAnalysis)
        self.assertIsNot(filtered, self.analysis)
        self.assertIsNot(filtered.earthquakes, self.analysis.earthquakes)
        self.assertEqual(filtered.to_records(), self.rows[1:])
        self.assertEqual(stricter.to_records(), self.rows[3:])
        filtered.earthquakes.clear()
        self.assertEqual(self.analysis.to_records(), self.rows)
        self.assertEqual(stricter.to_records(), self.rows[3:])
        self.assertEqual([quake.to_dict() for quake in self.quakes], self.rows)

    def test_exports_delegate_to_events_and_keep_seven_fields_independent(self):
        quake = self.quakes[0]
        quake.row_id = 99
        with patch.object(quake, "to_dict", wraps=quake.to_dict) as export:
            records = self.analysis.to_records()
            export.assert_called_once_with()
        self.assertEqual(records, self.rows)
        self.assertEqual(list(records[0]), list(self.rows[0]))
        records[0]["mag"] = 99.0
        records.pop()
        self.assertEqual(self.analysis.to_records(), self.rows)

    def test_even_statistics_average_middle_depths_without_reordering_events(self):
        # Sorted depths are 2, 8, 20, 40, so the median is (8 + 20) / 2 = 14.
        self.assertEqual(self.analysis.statistics(), {
            "count": 4, "max_magnitude": 6.0, "median_depth_km": 14.0,
        })
        self.assertEqual(self.analysis.to_records(), self.rows)

    def test_odd_statistics_use_only_filtered_events(self):
        # The three remaining depths are 2, 8, 40, giving median 8.
        self.assertEqual(self.analysis.filter_magnitude(4.2).statistics(), {
            "count": 3, "max_magnitude": 6.0, "median_depth_km": 8.0,
        })

    def test_single_event_and_zero_values_are_not_missing_statistics(self):
        for mag, depth in [(-1.0, 20.0), (0.0, 0.0)]:
            with self.subTest(magnitude=mag, depth=depth):
                quake = Earthquake(**dict(self.rows[0], mag=mag, depth_km=depth))
                self.assertEqual(EarthquakeAnalysis([quake]).statistics(), {
                    "count": 1, "max_magnitude": mag, "median_depth_km": depth,
                })

    def test_empty_input_and_no_matches_have_absent_statistics(self):
        for analysis in [EarthquakeAnalysis([]), self.analysis.filter_magnitude(7.0)]:
            with self.subTest(analysis=analysis):
                self.assertEqual(analysis.statistics(), {
                    "count": 0, "max_magnitude": None, "median_depth_km": None,
                })
                self.assertEqual(analysis.to_records(), [])
                self.assertEqual(analysis.filter_magnitude(-100.0).to_records(), [])
        self.assertEqual(self.analysis.to_records(), self.rows)

    def test_equal_events_remain_separate_observations(self):
        analysis = EarthquakeAnalysis([
            Earthquake(**self.rows[2]), Earthquake(**self.rows[2]), self.quakes[3],
        ])
        filtered = analysis.filter_magnitude(4.3)
        self.assertEqual(filtered.to_records(), [self.rows[2], self.rows[2], self.rows[3]])
        self.assertEqual(filtered.statistics(), {
            "count": 3, "max_magnitude": 6.0, "median_depth_km": 8.0,
        })
