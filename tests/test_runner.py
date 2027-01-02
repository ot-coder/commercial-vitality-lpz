import contextlib
import io
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ihk.__main__ import main
from ihk.runner import code_version, run_actions, run_local, write_preview
from ihk.storage import DirectoryStore
from ihk.validation import ValidationError
from tests.fixtures import year_records


class RunnerTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "leipzig.json"
        self.source.write_text(json.dumps(year_records(2009)))

    def test_local_recalculation_works_after_the_input_is_gone(self):
        first = run_local(self.root, "import-file")
        self.source.rename(self.root / "set-aside.json")
        replay = run_local(self.root, "recalculate")

        self.assertEqual(replay["source_check"], first["report_key"])
        self.assertEqual(replay["code_version"], code_version())
        self.assertEqual((self.root / "ihk.csv").read_bytes(),
                         (self.root / "recalculated.csv").read_bytes())

    def test_a_failed_update_leaves_the_previous_preview_in_place(self):
        run_local(self.root, "import-file")
        preview = self.root / "ihk.csv"
        before = preview.read_bytes()
        self.source.write_text('[{"jahr": "2009"}]')

        with self.assertRaises(ValidationError):
            run_local(self.root, "import-file")
        self.assertEqual(preview.read_bytes(), before)

    def test_failed_atomic_replacement_leaves_no_partial_file(self):
        destination = self.root / "ihk.csv"
        destination.write_bytes(b"last good table")
        with patch("os.replace", side_effect=OSError("disk unavailable")):
            with self.assertRaises(OSError):
                write_preview(destination, b"new data")
        self.assertEqual(destination.read_bytes(), b"last good table")
        self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_recalculation_cannot_promote_an_unverified_table(self):
        report = run_local(self.root, "import-file")
        saved = self.root / "archive" / report["table_key"]
        saved.write_bytes(b"incomplete")
        with self.assertRaises(ValueError):
            run_local(self.root, "recalculate")
        self.assertFalse((self.root / "recalculated.csv").exists())

    def test_r2_is_refused_outside_github_actions(self):
        from ihk.runner import actions_store
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}):
            with self.assertRaises(RuntimeError):
                actions_store()

    def test_summary_separates_archived_and_exported_counts(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(["import-file"], root=self.root)
        self.assertIn("Archived 1332 rows", output.getvalue())
        self.assertIn("Removed 0 exact duplicates", output.getvalue())
        self.assertIn("Exported 1134 rows", output.getvalue())

    def test_summary_shows_the_number_removed_and_remaining_before_export(self):
        records = year_records(2009)
        records.append(records[0].copy())
        self.source.write_text(json.dumps(records))

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(["import-file"], root=self.root)
        self.assertIn("Archived 1333 rows", output.getvalue())
        self.assertIn("Removed 1 exact duplicate.", output.getvalue())
        self.assertIn("Kept 1332 rows", output.getvalue())
        self.assertIn("Exported 1134 rows", output.getvalue())

    def test_actions_recalculation_reads_the_requested_snapshot(self):
        first = run_local(self.root, "import-file")
        simulated = DirectoryStore(self.root / "archive")
        with patch("ihk.runner.actions_store", return_value=simulated):
            replay = run_actions("recalculate", first["report_key"])
        self.assertEqual(replay["table_sha256"], first["table_sha256"])
