import io
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ihk.pipeline import recalculate
from ihk.retrieval import check_if_due
from ihk.source import download
from ihk.storage import DirectoryStore, R2Store
from tests.fixtures import year_records
from tests.test_storage import SimulatedR2Client


START = datetime(2031, 1, 1, 12, 0, tzinfo=timezone.utc)


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = DirectoryStore(Path(directory.name))
        self.payload = json.dumps(year_records(2009)).encode()
        self.downloads = 0

    def fetch(self):
        self.downloads += 1
        return self.payload

    def check(self, now):
        return check_if_due(self.store, "v1", fetch=self.fetch, now=now)

    def test_not_even_a_download_one_second_early(self):
        self.check(START)
        result = self.check(START + timedelta(days=14) - timedelta(seconds=1))

        self.assertIsNone(result)
        self.assertEqual(self.downloads, 1)
        self.assertEqual(len(self.store.keys("ihk/checks/")), 1)

    def test_truncated_first_download_cannot_pass_as_the_full_history(self):
        self.payload = json.dumps(year_records(2030)).encode()

        with self.assertRaises(ValueError):
            self.check(START)
        self.assertEqual(self.store.keys("ihk/checks/"), [])

    def test_recalculation_does_not_delay_the_next_retrieval(self):
        first = self.check(START)
        recalculate(self.store, first["report_key"], code_version="v2")

        second = self.check(START + timedelta(days=14))

        self.assertEqual(self.downloads, 2)
        self.assertEqual(second["snapshot_status"], "reused")
        self.assertEqual(len(self.store.keys("ihk/checks/")), 2)

    def test_failed_attempt_does_not_restart_the_clock(self):
        first = self.check(START)
        due = START + timedelta(days=14)
        good_data = self.payload
        self.payload = b"[]"
        with self.assertRaises(ValueError):
            self.check(due)
        self.assertEqual(self.store.keys("ihk/checks/"), [first["report_key"]])

        self.payload = good_data
        self.check(due + timedelta(minutes=5))
        self.assertEqual(self.downloads, 3)
        self.assertEqual(len(self.store.keys("ihk/checks/")), 2)

    def test_same_process_runs_against_simulated_r2(self):
        self.store = R2Store(SimulatedR2Client(), "fake")
        first = self.check(START)
        self.assertIsNone(self.check(START + timedelta(days=1)))
        second = self.check(START + timedelta(days=14))
        self.assertEqual(self.store.read(first["table_key"]), self.store.read(second["table_key"]))
        self.assertEqual(len(self.store.keys("ihk/checks/")), 2)

    def test_an_unsuccessful_response_never_reaches_validation(self):
        for status in (200, 206, 500):
            with self.subTest(status=status):
                response = io.BytesIO(self.payload)
                response.status = status
                with patch("ihk.source.urlopen", return_value=response):
                    if status == 200:
                        self.assertEqual(download(), self.payload)
                    else:
                        with self.assertRaises(ValueError):
                            download()
