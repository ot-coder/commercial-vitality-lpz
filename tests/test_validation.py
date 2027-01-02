from datetime import date
import unittest

from ihk.validation import TOTAL, ValidationError, validate
from tests.fixtures import year_records


AS_OF = date(2030, 12, 31)


class ValidationTests(unittest.TestCase):
    def test_only_neighbourhood_rows_reach_the_indicator(self):
        result = validate(year_records(2030), as_of=AS_OF)

        self.assertEqual(result.counts["input_rows"], 1332)
        self.assertEqual(result.counts["city_rows"], 18)
        self.assertEqual(result.counts["district_rows"], 180)
        self.assertEqual(result.counts["neighbourhood_rows"], 1134)
        self.assertEqual(result.counts["neighbourhood_totals"], 63)
        self.assertEqual(result.counts["neighbourhood_sector_rows"], 1071)
        self.assertEqual(len(result.observations), 1134)
        self.assertEqual(result.observations[2030, "Area 0", TOTAL], 289)
        self.assertEqual(result.observations[2030, "Area 0", "Baugewerbe"], 17)
        self.assertEqual(result.warnings, [])

    def test_bad_shape_or_missing_field_stops_validation(self):
        incomplete = year_records(2025)
        del incomplete[0]["wert"]
        for records in ([], {}, [None], incomplete):
            with self.subTest(size=len(records)):
                with self.assertRaises(ValidationError):
                    validate(records, as_of=AS_OF)

    def test_every_record_must_identify_a_completed_annual_observation(self):
        records = year_records(2030)
        for change in ({"jahr": "30"}, {"jahr": "202x"}, {"jahr": 2031},
                       {"periode": "m"}, {"name": ""}, {"ortsteil": " "},
                       {"stadtbezirk": "District 0"}, {"wert": "3.5"},
                       {"wert": -3}, {"wert": True}, {"wert": "unknown"}):
            with self.subTest(change=change):
                bad_row = {**records[0], **change}
                with self.assertRaises(ValidationError):
                    validate([bad_row, *records[1:]], as_of=AS_OF)

        with self.assertRaises(ValidationError):
            validate(records, as_of=date(2030, 12, 30))

    def test_duplicate_at_any_geographical_level_would_lose_a_source_value(self):
        records = year_records(2025)
        for index in (0, 1, 1134, -1):
            with self.subTest(index=index):
                duplicate = dict(records[index], wert="100")
                with self.assertRaisesRegex(ValidationError, "Duplicate"):
                    validate(records + [duplicate], as_of=AS_OF)

    def test_missing_counts_stay_unavailable_and_zero_remains_zero(self):
        records = year_records(2025)
        for index, value in enumerate(["-", None, "  ", "0"]):
            records[index]["wert"] = value
        result = validate(records, as_of=AS_OF)

        self.assertEqual(result.counts["missing_values"], 3)
        self.assertEqual(result.counts["missing_neighbourhood_values"], 3)
        self.assertEqual(result.counts["missing_neighbourhood_totals"], 1)
        self.assertIn("missing", " ".join(result.warnings).lower())
        self.assertEqual(records[0]["wert"], "-")
        for row in records[:3]:
            self.assertIsNone(result.observations[2025, "Area 0", row["name"]])
        self.assertEqual(result.observations[2025, "Area 0", records[3]["name"]], 0)

    def test_missing_geography_or_measure_stops_the_update(self):
        records = year_records(2025)
        for missing in (slice(0, 18), slice(1134, 1152), slice(-18, None),
                        slice(0, 1), slice(1, 2)):
            with self.subTest(missing=missing):
                incomplete = records.copy()
                del incomplete[missing]
                with self.assertRaises(ValidationError):
                    validate(incomplete, as_of=AS_OF)

    def test_same_number_of_places_does_not_hide_a_name_change(self):
        revised = year_records(2026)
        for row in revised:
            if row["ortsteil"] == "Area 0":
                row["ortsteil"] = "Area 100"

        with self.assertRaises(ValidationError):
            validate(year_records(2025) + revised, as_of=AS_OF)

    def test_year_gap_and_new_measure_warn_without_discarding_records(self):
        records = year_records(2025) + year_records(2027)
        records.append(dict(records[0], name="New measure", wert="21"))
        result = validate(records, as_of=AS_OF)
        warnings = " ".join(result.warnings)

        self.assertIn("2026", warnings)
        self.assertIn("New measure", warnings)
        self.assertEqual(result.observations[2025, "Area 0", "New measure"], 21)
        self.assertEqual(len(result.observations), 2269)

    def test_disagreeing_published_totals_are_reported_and_left_intact(self):
        records = year_records(2025)
        records[0]["wert"] = "291"
        result = validate(records, as_of=AS_OF)
        warnings = " ".join(result.warnings)

        self.assertIn("2025", warnings)
        self.assertIn("18207", warnings)  # 63 areas of 289 before the revision
        self.assertIn("18209", warnings)  # neighbourhood sum after a change of 2
        self.assertIn("sector", warnings)
        self.assertEqual(result.observations[2025, "Area 0", TOTAL], 291)

    def test_missing_sector_value_is_not_summed_as_zero(self):
        records = year_records(2025)
        records[1]["wert"] = "-"
        result = validate(records, as_of=AS_OF)

        self.assertEqual(len(result.warnings), 1)
        self.assertEqual(result.counts["missing_values"], 1)
