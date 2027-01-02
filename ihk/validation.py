"""Check Leipzig's annual response before calculating neighbourhood changes."""

from dataclasses import dataclass
from datetime import date

from .coverage import SECTORS, ValidationError, check_coverage
from .snapshots import record_text
from .source import TOTAL


REQUIRED_FIELDS = {"jahr", "periode", "name", "wert", "ortsteil", "stadtbezirk"}


@dataclass
class Validation:
    counts: dict[str, int]
    warnings: list[str]
    observations: dict[tuple[int, str, str], int | None]


def _firm_count(value, row_number):
    if value is None:
        return None
    text = str(value).strip()
    if text in ("", "-"):
        return None
    if not text.isascii() or not text.isdigit():
        raise ValidationError(f"Row {row_number} has an invalid firm count")
    return int(text)


def _read_row(row, row_number, as_of):
    if not isinstance(row, dict):
        raise ValidationError(f"Row {row_number} must be a dictionary")
    missing = REQUIRED_FIELDS.difference(row)
    if missing:
        raise ValidationError(f"Row {row_number} lacks required fields: {sorted(missing)}")

    text = str(row["jahr"])
    if len(text) != 4 or not text.isascii() or not text.isdigit() or text[0] == "0":
        raise ValidationError(f"Row {row_number} needs a four-digit year")
    year = int(text)
    if row["periode"] != "y" or date(year, 12, 31) > as_of:
        raise ValidationError(f"Row {row_number} is not a completed annual observation")

    for field in ("name", "ortsteil", "stadtbezirk"):
        value = row[field]
        if field != "name" and value in (None, ""):
            continue
        if not isinstance(value, str) or not value or value != value.strip():
            raise ValidationError(f"Row {row_number} has an invalid {field}")

    if row["ortsteil"] and row["stadtbezirk"]:
        raise ValidationError(f"Row {row_number} has two geographical levels")
    if row["ortsteil"]:
        level, place = "neighbourhood", row["ortsteil"]
    elif row["stadtbezirk"]:
        level, place = "district", row["stadtbezirk"]
    else:
        level, place = "city", "Leipzig"
    return year, level, place, row["name"], _firm_count(row["wert"], row_number)


def validate(records: list[dict], *, as_of: date) -> Validation:
    if not isinstance(records, list) or not records:
        raise ValidationError("Expected a non-empty list of annual records")
    counts = {
        "input_rows": len(records),
        "city_rows": 0,
        "district_rows": 0,
        "neighbourhood_rows": 0,
        "neighbourhood_totals": 0,
        "neighbourhood_sector_rows": 0,
        "missing_values": 0,
        "missing_neighbourhood_values": 0,
        "missing_neighbourhood_totals": 0,
    }
    years = {}
    observations = {}
    first_row_numbers = {}
    for row_number, row in enumerate(records, start=1):
        year, level, place, measure, count = _read_row(row, row_number, as_of)
        key = (year, level, place, measure)
        if key in first_row_numbers:
            first_number = first_row_numbers[key]
            first_row = records[first_number - 1]
            if record_text(first_row) != record_text(row):
                raise ValidationError(
                    f"Duplicate {year} {level} observation has conflicting fields "
                    f"at rows {first_number} and {row_number}"
                )
            continue
        first_row_numbers[key] = row_number

        if year not in years:
            years[year] = {"city": {}, "district": {}, "neighbourhood": {}}
        places = years[year][level]
        if place not in places:
            places[place] = {}
        places[place][measure] = count
        counts[level + "_rows"] += 1
        if count is None:
            counts["missing_values"] += 1
        if level != "neighbourhood":
            continue

        observations[year, place, measure] = count
        if measure == TOTAL:
            counts["neighbourhood_totals"] += 1
        else:
            counts["neighbourhood_sector_rows"] += 1
        if count is None:
            counts["missing_neighbourhood_values"] += 1
            if measure == TOTAL:
                counts["missing_neighbourhood_totals"] += 1

    counts["cleaned_rows"] = len(first_row_numbers)
    counts["exact_duplicates_removed"] = counts["input_rows"] - counts["cleaned_rows"]
    warnings = check_coverage(years)
    if counts["missing_values"]:
        warnings.append(f"{counts['missing_values']} missing firm counts across all levels")
    return Validation(counts, warnings, observations)
