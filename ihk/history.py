"""Link successful checks to immutable data and detect changes to earlier years."""

import json
from datetime import datetime
from uuid import uuid4

from .snapshots import parse_records, sha256
from .storage import Store
from .validation import ValidationError


def latest_check(store: Store) -> dict | None:
    keys = store.keys("ihk/checks/")
    if not keys:
        return None
    return json.loads(store.read(keys[-1]))


def save_report(store: Store, report: dict, kind: str, timestamp: datetime) -> None:
    # Times are in UTC. The suffix distinguishes separate attempts at the same time.
    stamp = timestamp.strftime("%Y%m%dT%H%M%S%fZ")
    key = f"ihk/{kind}/{stamp}-{uuid4().hex}.json"
    report["report_key"] = key
    data = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True).encode()
    store.create(key, data)


def read_snapshot(store: Store, report: dict) -> list[dict]:
    data = store.read(report["snapshot_key"])
    if sha256(data) != report["snapshot_sha256"]:
        raise ValueError("Snapshot checksum mismatch")
    return parse_records(data)


def _identities(records):
    keys = set()
    for row in records:
        key = (str(row["jahr"]), row["ortsteil"] or None, row["stadtbezirk"] or None, row["name"])
        keys.add(key)
    return keys


def compare_history(store, previous, records, current_hashes):
    if previous is None:
        if "2009" not in current_hashes:
            raise ValidationError("The first download is missing the known 2009 pilot year")
        return sorted(current_hashes), []

    old_hashes = previous["year_sha256"]
    lost_years = old_hashes.keys() - current_hashes.keys()
    if lost_years:
        raise ValidationError(f"Previously recorded years missing: {sorted(lost_years)}")

    new_years = []
    revisions = []
    for year, digest in sorted(current_hashes.items()):
        if year not in old_hashes:
            new_years.append(year)
        elif old_hashes[year] != digest:
            revisions.append(year)

    if revisions:
        old_rows = read_snapshot(store, previous)
        lost = _identities(old_rows) - _identities(records)
        if lost:
            raise ValidationError(f"{len(lost)} historical observations disappeared. Review the source.")
    return new_years, revisions
