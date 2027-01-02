import csv
import io
import unittest

from ihk.table import build_table, verify_table
from ihk.validation import ValidationError


def read_table(observations):
    data = build_table(observations)
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


class TableTests(unittest.TestCase):
    def test_gap_does_not_compare_2024_to_2022(self):
        observations = {
            (2022, "North", "Baugewerbe"): 40,
            (2024, "North", "Baugewerbe"): 46,
        }

        rows = read_table(observations)

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["firms"], "46")
        self.assertEqual(rows[1]["absolute_change"], "")
        self.assertEqual(rows[1]["percentage_status"], "unavailable")

    def test_comparisons_stay_in_the_same_neighbourhood_and_measure(self):
        observations = {
            (2023, "North", "Firmen insgesamt"): 200,
            (2023, "South", "Baugewerbe"): 60,
            (2023, "North", "Baugewerbe"): 30,
            (2024, "North", "Baugewerbe"): 31,
        }

        rows = read_table(observations)

        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1]["measure_type"], "total")
        self.assertEqual(rows[-1]["measure_type"], "sector")
        self.assertEqual(rows[-1]["observation_date"], "2024-12-31")
        self.assertEqual(rows[-1]["absolute_change"], "1")
        self.assertEqual(rows[-1]["percentage_change"], "3.33")

    def test_missing_and_zero_are_distinct_even_after_export(self):
        rows = read_table({
            (2023, "Area", "Baugewerbe"): None,
            (2024, "Area", "Baugewerbe"): 0,
            (2025, "Area", "Baugewerbe"): 8,
        })
        self.assertEqual(rows[0]["firms"], "")
        self.assertEqual(rows[1]["firms"], "0")
        self.assertEqual(rows[1]["percentage_status"], "unavailable")
        self.assertEqual(rows[2]["percentage_status"], "undefined")
        self.assertEqual(rows[2]["absolute_change"], "8")
        self.assertEqual(rows[2]["percentage_change"], "")

    def test_correct_number_of_rows_cannot_hide_a_changed_count(self):
        observations = {(2023, "North", "Baugewerbe"): 40}
        damaged = build_table(observations).replace(b",40,", b",0,")

        with self.assertRaises(ValidationError):
            verify_table(damaged, observations)

    def test_no_export_rows_may_be_lost_or_duplicated(self):
        observations = {(2023, "North", "Baugewerbe"): 40}
        header, row = build_table(observations).splitlines(keepends=True)

        for damaged in [header, header + row + row, header + row.split(b",")[0]]:
            with self.assertRaises(ValidationError):
                verify_table(damaged, observations)
