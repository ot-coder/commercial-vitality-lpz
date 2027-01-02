"""One row per published neighbourhood, year and measure."""

import csv
import io

from .coverage import SECTORS, ValidationError
from .indicator import annual_change
from .source import TOTAL

COLUMNS = [
    "year", "observation_date", "neighbourhood", "measure_type", "measure",
    "firms", "previous_firms", "absolute_change", "percentage_change", "percentage_status",
]


def build_table(observations: dict[tuple[int, str, str], int | None]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(COLUMNS)

    for year, neighbourhood, measure in sorted(observations):
        current = observations[year, neighbourhood, measure]
        previous = observations.get((year - 1, neighbourhood, measure))
        change = annual_change(previous, current)

        percentage = ""
        if change.percentage is not None:
            percentage = format(change.percentage, ".2f")

        if measure == TOTAL:
            measure_type = "total"
        elif measure in SECTORS:
            measure_type = "sector"
        else:
            raise ValidationError("New measure archived. Review its classification before export.")

        writer.writerow([
            year, f"{year}-12-31", neighbourhood, measure_type, measure,
            current, previous, change.absolute, percentage, change.status,
        ])

    return output.getvalue().encode("utf-8-sig")


def verify_table(table: bytes, observations: dict) -> int:
    reader = csv.DictReader(io.StringIO(table.decode("utf-8-sig")))
    if reader.fieldnames != COLUMNS:
        raise ValidationError("Missing or incorrect table header")
    seen = set()
    for row in reader:
        if None in row or None in row.values():
            raise ValidationError("Incomplete output row")
        key = (int(row["year"]), row["neighbourhood"], row["measure"])
        if key in seen or key not in observations:
            raise ValidationError("Duplicate or unknown observation in table")
        count = observations[key]
        expected = "" if count is None else str(count)
        if row["firms"] != expected:
            raise ValidationError("Table count differs from the original observation")
        seen.add(key)
    if len(seen) != len(observations):
        raise ValidationError("Some neighbourhood observations are missing from the table")
    return len(seen)
