"""Orchestrate one retrieval or replay a previously checked snapshot."""

import json
from datetime import datetime, timezone

from .history import compare_history, latest_check, read_snapshot, save_report
from .snapshots import encode_records, parse_records, sha256, year_checksums
from .source import CREDIT, URL
from .storage import Store
from .table import build_table, verify_table
from .validation import ValidationError, validate


def _calculate(store, records, report, code_version, *, previous=None):
    retrieved_at = datetime.fromisoformat(report["retrieved_at"])
    result = validate(records, as_of=retrieved_at.date())
    hashes = year_checksums(records)
    if "source_check" not in report:
        added, revised = compare_history(store, previous, records, hashes)
        report["new_years"] = added
        report["revised_years"] = revised

    table = build_table(result.observations)
    result.counts["output_rows"] = verify_table(table, result.observations)
    table_digest = sha256(table)
    table_key = f"ihk/tables/{table_digest}.csv"
    store.create(table_key, table)

    report.update({
        "code_version": code_version,
        "processed_at": datetime.now(timezone.utc).isoformat(),
        "observation_dates": [f"{year}-12-31" for year in sorted(hashes)],
        "year_sha256": hashes,
        "counts": result.counts,
        "warnings": result.warnings,
        "table_key": table_key,
        "table_sha256": table_digest,
    })


def process(store: Store, payload: bytes, *, retrieved_at: datetime, code_version: str,
            retrieval_basis: str = "download") -> dict:
    if retrieved_at.utcoffset() is None:
        raise ValueError("Retrieval time must have a time zone")
    retrieved_at = retrieved_at.astimezone(timezone.utc)
    previous = latest_check(store)
    records = parse_records(payload)
    snapshot = encode_records(records)
    digest = sha256(snapshot)
    key = f"ihk/snapshots/{digest}.json"
    created = store.create(key, snapshot)
    if previous:
        last_time = datetime.fromisoformat(previous["retrieved_at"])
        if retrieved_at < last_time:
            raise ValidationError("Older input cannot replace a newer check")
        if retrieved_at == last_time and digest != previous["snapshot_sha256"]:
            raise ValidationError("Conflicting inputs at the same retrieval time")
    report = {
        "source": URL,
        "credit": CREDIT,
        "publication_date": None,  # The source supplies observation years only.
        "retrieved_at": retrieved_at.isoformat(),
        "retrieval_basis": retrieval_basis,
        "response_sha256": sha256(payload),
        "snapshot_key": key,
        "snapshot_sha256": digest,
        "snapshot_status": "saved" if created else "reused",
    }

    _calculate(store, records, report, code_version, previous=previous)
    # Only a verified table and completed check can become the latest result.
    save_report(store, report, "checks", retrieved_at)
    return report


def recalculate(store: Store, check_key: str, *, code_version: str) -> dict:
    if not check_key.startswith("ihk/checks/"):
        raise ValueError("Choose a successful retrieval check")
    original = json.loads(store.read(check_key))
    records = read_snapshot(store, original)
    report = {"source_check": check_key}
    for field in ("source", "credit", "retrieved_at", "retrieval_basis", "publication_date",
                  "response_sha256", "snapshot_key", "snapshot_sha256"):
        report[field] = original[field]

    _calculate(store, records, report, code_version)
    save_report(store, report, "recalculations", datetime.now(timezone.utc))
    return report
