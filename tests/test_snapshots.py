import json
import unittest

from ihk import snapshots


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.first = {"jahr": "2009", "wert": "007", "extra": None}
        self.second = {"jahr": "2010", "wert": "-"}

    def test_snapshot_preserves_every_field_and_duplicate(self):
        rows = [self.first, self.second, self.first]
        data = snapshots.encode_records(rows)

        self.assertCountEqual(json.loads(data), rows)

    def test_order_does_not_change_the_checksum_but_a_new_value_does(self):
        rows = [self.first, self.second]
        reordered = [self.second, {"extra": None, "wert": "007", "jahr": "2009"}]
        changed = [dict(self.first, wert="008"), self.second]

        hashes = snapshots.year_checksums(rows)

        self.assertEqual(hashes, snapshots.year_checksums(reordered))
        self.assertNotEqual(hashes["2009"], snapshots.year_checksums(changed)["2009"])
        self.assertEqual(hashes["2010"], snapshots.year_checksums(changed)["2010"])

    def test_repeated_dictionary_keys_cannot_silently_discard_a_value(self):
        with self.assertRaises(ValueError):
            snapshots.parse_records(b'[{"wert":"5","wert":"6"}]')

    def test_an_incomplete_response_cannot_be_a_valid_snapshot(self):
        for body in [b"{}", b"[]", b"[null]", b"[", b'[{"wert":NaN}]']:
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    snapshots.parse_records(body)
