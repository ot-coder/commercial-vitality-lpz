"""Synthetic annual observations. The tests never need a public download."""

from ihk.validation import SECTORS, TOTAL


def year_records(year: int) -> list[dict]:
    records = []

    def add_place(neighbourhood, district, area_count):
        for measure in (TOTAL, *SECTORS):
            firms = 17 * area_count
            if measure == TOTAL:
                firms = 289 * area_count
            records.append({
                "jahr": str(year),
                "periode": "y",
                "ortsteil": neighbourhood,
                "stadtbezirk": district,
                "name": measure,
                "wert": str(firms),
            })

    for number in range(63):
        add_place(f"Area {number}", None, 1)

    # Nine districts of six areas, one of nine, and the whole city.
    for number in range(9):
        add_place(None, f"District {number}", 6)
    add_place(None, "District 9", 9)
    add_place(None, None, 63)
    return records
