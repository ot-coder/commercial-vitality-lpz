import unittest

from ihk.indicator import annual_change


class AnnualChangeTests(unittest.TestCase):
    def test_one_more_firm_from_19_withholds_only_the_percentage(self):
        result = annual_change(previous=19, current=20)

        self.assertEqual(result.absolute, 1)
        self.assertIsNone(result.percentage)
        self.assertEqual(result.status, "withheld")

    def test_one_more_firm_from_20_displays_five_percent(self):
        result = annual_change(previous=20, current=21)

        self.assertEqual(result.absolute, 1)
        self.assertEqual(result.percentage, 5)
        self.assertEqual(result.status, "available")

    def test_zero_base_keeps_the_absolute_change(self):
        result = annual_change(previous=0, current=4)

        self.assertEqual(result.absolute, 4)
        self.assertIsNone(result.percentage)
        self.assertEqual(result.status, "undefined")

    def test_missing_value_prevents_both_changes(self):
        for previous, current in [(None, 4), (0, None), (40, None), (None, None)]:
            with self.subTest(previous=previous, current=current):
                result = annual_change(previous, current)

                self.assertIsNone(result.absolute)
                self.assertIsNone(result.percentage)
                self.assertEqual(result.status, "unavailable")

    def test_a_fall_to_zero_is_a_real_change(self):
        result = annual_change(previous=80, current=0)

        self.assertEqual(result.absolute, -80)
        self.assertEqual(result.percentage, -100)

    def test_worked_example_uses_the_previous_count_as_denominator(self):
        result = annual_change(previous=40, current=46)

        self.assertEqual(result.absolute, 6)
        self.assertEqual(result.percentage, 15)
