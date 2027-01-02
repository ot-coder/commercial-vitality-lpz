"""Compare annual extracts independently of ordering and white space."""

import hashlib
import json


def _unique_fields(pairs):
    record = {}
    for name, value in pairs:
        if name in record:
            raise ValueError(f"Repeated source field: {name}")
        record[name] = value
    return record


def _invalid_number(value):
    raise ValueError(f"Invalid source number: {value}")


def parse_records(payload: bytes) -> list[dict]:
    records = json.loads(payload, object_pairs_hook=_unique_fields, parse_constant=_invalid_number)
    if not isinstance(records, list) or not records:
        raise ValueError("Expected a non-empty list of records from Leipzig")
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Expected a dictionary for each source record")
    return records


def record_text(record: dict) -> str:
    """Keep source value types distinct and ignore the order of fields."""
    return json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False)


def encode_records(records: list[dict]) -> bytes:
    # Match the pilot's byte format so its annual checksum remains comparable.
    lines = []
    for record in records:
        lines.append(record_text(record))
    lines.sort()
    return ("[\n" + ",\n".join(lines) + "\n]\n").encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def year_checksums(records: list[dict]) -> dict[str, str]:
    grouped = {}
    for record in records:
        year = str(record["jahr"])
        if year not in grouped:
            grouped[year] = []
        grouped[year].append(record)

    checksums = {}
    for year, rows in grouped.items():
        checksums[year] = sha256(encode_records(rows))
    return checksums
