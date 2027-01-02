import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ihk.storage import DirectoryStore, R2Store


class DirectoryStoreTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "archive"
        self.store = DirectoryStore(self.root)

    def test_identical_snapshot_is_reused_after_reopening_the_archive(self):
        self.assertTrue(self.store.create("snapshots/a.json", b"[]"))

        reopened = DirectoryStore(self.root)
        self.assertFalse(reopened.create("snapshots/a.json", b"[]"))
        self.assertEqual(reopened.read("snapshots/a.json"), b"[]")

    def test_conflicting_write_preserves_the_original(self):
        self.store.create("checks/first", b"original")
        with self.assertRaises(ValueError):
            self.store.create("checks/first", b"replacement")
        self.assertEqual(self.store.read("checks/first"), b"original")

    def test_listing_uses_only_the_requested_prefix_in_order(self):
        self.store.create("checks/02", b"second")
        self.store.create("snapshot", b"data")
        self.store.create("checks/01", b"first")
        self.assertEqual(self.store.keys("checks/"), ["checks/01", "checks/02"])

    def test_keys_cannot_escape_the_archive(self):
        self.root.mkdir(exist_ok=True)
        (self.root / "link").symlink_to(self.root.parent)
        for key in ["../outside", str(self.root.parent / "outside"), "link/outside"]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.store.create(key, b"wrong place")
                with self.assertRaises(ValueError):
                    self.store.read(key)

    def test_local_keys_cannot_alias_other_names_or_staging_files(self):
        for key in ["a//b", "a/./b", ".pending-abc", ""]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.store.create(key, b"data")


class SimulatedR2Client:
    """Only the conditional upload, read and paged listing used by R2Store."""

    class exceptions:
        class ClientError(Exception):
            def __init__(self, status):
                self.response = {"ResponseMetadata": {"HTTPStatusCode": status}}

    def __init__(self):
        self.objects = {}
        self.refuse_writes = False
        self.truncate_reads = False

    def put_object(self, *, Bucket, Key, Body, IfNoneMatch=None):
        if self.refuse_writes:
            raise self.exceptions.ClientError(403)
        if IfNoneMatch == "*" and (Bucket, Key) in self.objects:
            raise self.exceptions.ClientError(412)
        self.objects[Bucket, Key] = Body

    def get_object(self, *, Bucket, Key):
        data = self.objects[Bucket, Key]
        if self.truncate_reads:
            data = data[:-1]
        return {"Body": io.BytesIO(data)}

    def get_paginator(self, operation):
        if operation != "list_objects_v2":
            raise ValueError(operation)
        return self

    def paginate(self, *, Bucket, Prefix):
        for bucket, key in self.objects:
            if bucket == Bucket and key.startswith(Prefix):
                yield {"Contents": [{"Key": key}]}
        yield {"KeyCount": 0}


class R2StoreTests(unittest.TestCase):
    def setUp(self):
        self.client = SimulatedR2Client()
        self.store = R2Store(self.client, "test-archive")

    def test_existing_object_is_never_overwritten(self):
        self.assertTrue(self.store.create("key", b"first"))
        self.assertFalse(self.store.create("key", b"first"))
        with self.assertRaises(ValueError):
            self.store.create("key", b"second")
        self.assertEqual(self.store.read("key"), b"first")

    def test_truncated_read_fails_on_both_first_upload_and_repeat(self):
        self.client.truncate_reads = True
        for attempt in range(2):
            with self.subTest(attempt=attempt):
                with self.assertRaises(ValueError):
                    self.store.create("key", b"abc")

    def test_rejected_upload_cannot_be_mistaken_for_a_repeat(self):
        self.store.create("key", b"same")
        self.client.refuse_writes = True
        with self.assertRaises(self.client.exceptions.ClientError):
            self.store.create("key", b"same")

    def test_listing_collects_every_page_including_an_empty_one(self):
        self.store.create("checks/2", b"later")
        self.store.create("snapshots/1", b"source")
        self.store.create("checks/1", b"earlier")
        self.assertEqual(self.store.keys("checks/"), ["checks/1", "checks/2"])
