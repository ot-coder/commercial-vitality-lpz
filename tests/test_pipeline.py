import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ihk.pipeline import process, recalculate
from ihk.storage import DirectoryStore
from ihk.table import build_table
from ihk.validation import ValidationError
from tests.fixtures import year_records


FIRST_CHECK = datetime(2032, 1, 1, tzinfo=timezone.utc)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = DirectoryStore(Path(directory.name))
        self.rows = year_records(2009) + year_records(2030)

    def check(self, rows, days=0):
        return process(
            self.store, json.dumps(rows).encode(),
            retrieved_at=FIRST_CHECK + timedelta(days=days),
            code_version="test-v1",
        )

    def test_identical_data_creates_two_checks_and_one_snapshot(self):
        first = self.check(self.rows)
        second = self.check(list(reversed(self.rows)), days=14)

        self.assertEqual(len(self.store.keys("ihk/checks/")), 2)
        self.assertEqual(len(self.store.keys("ihk/snapshots/")), 1)
        self.assertEqual(first["table_key"], second["table_key"])
        self.assertEqual(second["snapshot_status"], "reused")
        self.assertEqual(second["revised_years"], [])
        self.assertEqual(second["new_years"], [])
        self.assertEqual(first["observation_dates"], ["2009-12-31", "2030-12-31"])
        self.assertIsNone(first["publication_date"])
        self.assertEqual(first["retrieved_at"], FIRST_CHECK.isoformat())
        self.assertEqual(first["code_version"], "test-v1")

    def test_a_revision_with_no_new_year_is_detected(self):
        first = self.check(self.rows)
        old_table = self.store.read(first["table_key"])
        self.rows[0]["wert"] = "311"

        second = self.check(self.rows, days=14)

        self.assertEqual(second["revised_years"], ["2009"])
        self.assertEqual(second["new_years"], [])
        self.assertNotEqual(second["table_key"], first["table_key"])
        self.assertEqual(self.store.read(first["table_key"]), old_table)
        self.assertEqual(len(self.store.keys("ihk/snapshots/")), 2)

    def test_next_publication_and_historical_revision_in_one_check(self):
        self.check(self.rows)
        self.rows[1]["wert"] = "19"
        self.rows.extend(year_records(2031))

        report = self.check(self.rows, days=14)

        self.assertEqual(report["revised_years"], ["2009"])
        self.assertEqual(report["new_years"], ["2031"])
        self.assertEqual(report["counts"]["input_rows"], 3996)
        self.assertEqual(report["counts"]["output_rows"], 3402)

    def test_lost_history_cannot_replace_the_last_success(self):
        first = self.check(self.rows)
        with self.assertRaises(ValidationError):
            self.check(year_records(2009), days=14)
        self.assertEqual(self.store.keys("ihk/checks/"), [first["report_key"]])
        self.assertEqual(self.store.keys("ihk/tables/"), [first["table_key"]])

    def test_an_older_or_conflicting_download_cannot_be_promoted(self):
        first = self.check(self.rows)
        self.rows[0]["wert"] = "311"
        for days in [-1, 0]:
            with self.subTest(days=days):
                with self.assertRaises(ValidationError):
                    self.check(self.rows, days=days)
        self.assertEqual(self.store.keys("ihk/checks/"), [first["report_key"]])

    def test_empty_and_null_district_are_the_same_location_but_a_source_revision(self):
        self.check(self.rows)
        self.rows[0]["stadtbezirk"] = ""
        report = self.check(self.rows, days=14)
        self.assertEqual(report["revised_years"], ["2009"])

    def test_new_unknown_measure_is_archived_for_review_before_classification(self):
        self.rows.append(dict(self.rows[0], name="New subtotal"))
        with self.assertRaises(ValidationError):
            self.check(self.rows)
        self.assertEqual(len(self.store.keys("ihk/snapshots/")), 1)
        self.assertEqual(self.store.keys("ihk/checks/"), [])

    def test_a_partial_export_cannot_advance_the_successful_check(self):
        first = self.check(self.rows)
        with patch("ihk.pipeline.build_table", return_value=b"header\r\n"):
            with self.assertRaises(ValidationError):
                self.check(self.rows, days=14)
        self.assertEqual(self.store.keys("ihk/checks/"), [first["report_key"]])

    def test_exact_copies_change_the_snapshot_but_leave_the_table_unchanged(self):
        first = self.check(self.rows)
        original = self.rows[0]
        self.rows.extend([original.copy(), original.copy()])

        second = self.check(self.rows, days=14)
        snapshot = json.loads(self.store.read(second["snapshot_key"]))
        saved = json.loads(self.store.read(second["report_key"]))

        self.assertEqual(len(snapshot), 2666)
        self.assertEqual(snapshot.count(original), 3)
        self.assertEqual(second["revised_years"], ["2009"])
        self.assertEqual(saved["counts"]["input_rows"], 2666)
        self.assertEqual(saved["counts"]["exact_duplicates_removed"], 2)
        self.assertEqual(saved["counts"]["cleaned_rows"], 2664)
        self.assertEqual(saved["counts"]["output_rows"], 2268)
        self.assertEqual(second["table_key"], first["table_key"])
        self.assertEqual(second["warnings"], first["warnings"])

        replay = recalculate(self.store, second["report_key"], code_version="test-v2")
        self.assertEqual(replay["counts"], saved["counts"])
        self.assertEqual(replay["table_key"], first["table_key"])

    def test_conflicting_duplicate_is_archived_but_cannot_replace_table(self):
        first = self.check(self.rows)
        self.rows.append(dict(self.rows[0], wert="311"))
        with self.assertRaises(ValidationError):
            self.check(self.rows, days=14)

        keys = self.store.keys("ihk/snapshots/")
        sizes = sorted(len(json.loads(self.store.read(key))) for key in keys)
        self.assertEqual(sizes, [2664, 2665])
        self.assertEqual(self.store.keys("ihk/checks/"), [first["report_key"]])
        self.assertEqual(self.store.keys("ihk/tables/"), [first["table_key"]])

    def test_recalculation_uses_existing_snapshot_without_a_new_check(self):
        first = self.check(self.rows)
        replay = recalculate(self.store, first["report_key"], code_version="test-v2")

        self.assertEqual(replay["code_version"], "test-v2")
        self.assertEqual(replay["source_check"], first["report_key"])
        self.assertEqual(replay["retrieved_at"], first["retrieved_at"])
        self.assertEqual(replay["table_key"], first["table_key"])
        self.assertEqual(self.store.keys("ihk/checks/"), [first["report_key"]])
        self.assertEqual(self.store.keys("ihk/recalculations/"), [replay["report_key"]])

    def test_recalculation_rejects_tampered_snapshot(self):
        first = self.check(self.rows)
        (self.store.root / first["snapshot_key"]).write_bytes(b"[]")
        with self.assertRaises(ValueError):
            recalculate(self.store, first["report_key"], code_version="test-v2")
        self.assertEqual(self.store.keys("ihk/recalculations/"), [])

    def test_a_revised_exporter_can_rebuild_without_replacing_the_old_table(self):
        def earlier_exporter(observations):
            return build_table(observations).replace(b"\r\n", b"\n")

        with patch("ihk.pipeline.build_table", earlier_exporter):
            first = self.check(self.rows)
        old_bytes = self.store.read(first["table_key"])

        replay = recalculate(self.store, first["report_key"], code_version="test-v2")

        self.assertNotEqual(first["table_key"], replay["table_key"])
        self.assertEqual(self.store.read(first["table_key"]), old_bytes)
        self.assertEqual(replay["snapshot_key"], first["snapshot_key"])
        self.assertEqual(len(self.store.keys("ihk/snapshots/")), 1)
