"""Use one input for both implementations. These tests never download data."""

import csv
import hashlib
import io
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from ihk.pipeline import process
from ihk.storage import DirectoryStore
from scripts.ihk_2009 import extract_2009, neighbourhood_totals
from tests.fixtures import year_records


LOCAL_INPUT = Path(__file__).resolve().parents[1] / ".ihk-local" / "leipzig.json"
# https://github.com/ot-coder/commercial-vitality-lpz/actions/runs/52119308313/job/161160256275
ORIGINAL_2009_SHA256 = "06b1640b015abee29de2ef2a0aa3282e521b079242e8f8cba21cfd257de55c4a"


class PilotComparisonTests(unittest.TestCase):
    def compare_with_pilot(self, payload):
        pilot_extract = extract_2009(json.loads(payload))
        pilot_totals = neighbourhood_totals(json.loads(pilot_extract))
        pilot_checksum = hashlib.sha256(pilot_extract).hexdigest()

        with TemporaryDirectory() as folder:
            store = DirectoryStore(Path(folder))
            report = process(
                store, payload,
                retrieved_at=datetime.now(timezone.utc),
                code_version="pilot-comparison",
            )
            table = store.read(report["table_key"]).decode("utf-8-sig")

        totals = {}
        for row in csv.DictReader(io.StringIO(table)):
            if row["year"] == "2009" and row["measure_type"] == "total":
                name = row["neighbourhood"]
                self.assertFalse(name in totals, "Repeated 2009 total in the table")
                totals[name] = int(row["firms"]) if row["firms"] else None

        self.assertEqual(len(totals), 63)
        for name, expected in pilot_totals.items():
            with self.subTest(neighbourhood=name):
                self.assertTrue(name in totals, "Missing 2009 total in the table")
                self.assertEqual(totals[name], expected)

        full_checksum = report["year_sha256"]["2009"]
        self.assertEqual(full_checksum, pilot_checksum, "Different extracts from the same input")
        return pilot_checksum, full_checksum

    def test_published_totals_match_even_when_sector_sums_differ(self):
        records = year_records(2009)
        records[0]["wert"] = "300"
        records.extend(year_records(2010))
        self.compare_with_pilot(json.dumps(records).encode())

    @unittest.skipUnless(LOCAL_INPUT.is_file(), "Local Leipzig download absent")
    def test_local_download_matches_the_original_github_actions_run(self):
        pilot_checksum, full_checksum = self.compare_with_pilot(LOCAL_INPUT.read_bytes())

        self.assertEqual(pilot_checksum, ORIGINAL_2009_SHA256,
                         "The pilot now differs from the original run. Check for source revisions.")
        self.assertEqual(full_checksum, ORIGINAL_2009_SHA256)
