"""Compare areas, measures and published totals without amending the source."""

from .source import TOTAL


EXPECTED_AREAS = {"city": 1, "district": 10, "neighbourhood": 63}

# Published measure names in the 2009 source, independent of the latest year.
SECTORS = (
    "Baugewerbe",
    "Energieversorgung",
    "Erbringung von Finanz- und Versicherungsdienstleistungen",
    "Erbringung von freiberuflichen, wissenschaftlichen und technischen Dienstleistungen",
    "Erbringung von sonstigen wirtschaftlichen Dienstleistungen",
    "Erbringung von sonstigen öffentlichen und privaten Dienstleistungen",
    "Erziehung und Unterricht",
    "Gastgewerbe",
    "Gesundheits- und Sozialwesen",
    "Grundstücks- und Wohnungswesen",
    "Handel, Instandhaltung und Reparatur von Kraftfahrzeugen",
    "Information und Kommunikation",
    "Kunst, Unterhaltung und Erholung",
    "Land- und Forstwirtschaft, Fischerei",
    "Verarbeitendes Gewerbe",
    "Verkehr und Lagerei",
    "Wasserversorgung, Abwasser- und Abfallentsorgung",
)


class ValidationError(ValueError):
    """The source cannot safely replace the current dashboard table."""


def _check_areas(year, areas, first_year):
    expected = {TOTAL, *SECTORS}
    extra = set()
    for level, size in EXPECTED_AREAS.items():
        places = areas[level]
        if len(places) != size:
            raise ValidationError(f"{year} {level} areas: expected {size}, got {len(places)}")
        if places.keys() != first_year[level].keys():
            raise ValidationError(f"{year} {level} names differ from the first year")
        for measures in places.values():
            missing = expected.difference(measures)
            if missing:
                raise ValidationError(f"{year} {level} missing measures: {sorted(missing)}")
            extra.update(measures.keys() - expected)
    return extra


def _compare_totals(year, areas):
    warnings = []
    sums = {}
    for level, places in areas.items():
        published = []
        mismatches = 0
        for measures in places.values():
            published.append(measures[TOTAL])
            if None in measures.values() or len(measures) != len(SECTORS) + 1:
                continue
            sector_counts = [measures[name] for name in SECTORS]
            if sum(sector_counts) != measures[TOTAL]:
                mismatches += 1
        if mismatches:
            warnings.append(f"{year} {level} totals differing from sector sums: {mismatches}")
        if None not in published:
            sums[level] = sum(published)

    if len(set(sums.values())) > 1:
        warnings.append(f"{year} published totals differ by geographical level: {sums}")
    return warnings


def check_coverage(years):
    """Each year groups records by geographical level, place and measure."""
    warnings = []
    first = min(years)
    for year in range(first, max(years) + 1):
        if year not in years:
            warnings.append(f"{year} is missing, so changes across this gap are unavailable")
            continue
        extra = _check_areas(year, years[year], years[first])
        if extra:
            warnings.append(f"{year} additional measures retained for review: {sorted(extra)}")
        warnings.extend(_compare_totals(year, years[year]))
    return warnings
