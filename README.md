# commercial-vitality-lpz

## Annual change in Leipzig's registered firms

The [Leipzig Chamber of Industry and Commerce (IHK) data](https://opendata.leipzig.de/dataset/firmen-wz-2008-jahreszahlen-kleinraumig)
contains published counts on 31 December by year, area and industry. The pipeline
keeps every source record. Its combined table contains the neighbourhood rows.
Source credit — Stadt Leipzig, Leipzig-Informationssystem / IHK zu Leipzig,
[Data licence Germany, attribution 2.0](https://www.govdata.de/dl-de/by-2-0).

### Run locally

Use Python 3.10 or later from the repository root. The local path uses the
standard library and needs no credentials.

1. Run `python3 -m unittest discover -v` for the [offline tests](tests/README.md).
2. For a real comparison, reuse the existing `.ihk-local/leipzig.json`. On a fresh
   checkout, save the [annual source file](https://statistik.leipzig.de/opendata/api/kdvalues?kategorie_nr=8&rubrik_nr=1&periode=y&format=json)
   once at that path. The directory is ignored by Git.
3. Run `python3 -m ihk import-file` to validate it and create `.ihk-local/ihk.csv`.
   It records the file modification time as a local approximation of retrieval.
4. Run `python3 -m ihk recalculate` to rebuild from the last successful archive
   entry into `.ihk-local/recalculated.csv`. Use `--check-key` with a previous
   report key to replay a particular check. No download takes place.

The two outputs should be identical for the same source and calculation rules.
The [2009 pilot](scripts/ihk_2009.py) remains a separate comparison.

### Follow one observation

| Step | Where to read | What to check |
|---|---|---|
| Download | [retrieval](ihk/retrieval.py) and [source](ihk/source.py) | A check is due 14 days after the last successful retrieval. Failures can be retried. |
| Archive | [snapshots](ihk/snapshots.py) and [storage](ihk/storage.py) | Preserve fields, values and duplicates. Standardise record order, field order and spacing. Read back every object to verify it. |
| Check | [validation](ihk/validation.py) and [coverage](ihk/coverage.py) | Keep city and district data in the archive and report their counts. Check the 63 neighbourhoods, ten districts and city against each year's expected measures. |
| Compare | [history](ihk/history.py) | Compare separate checksums for every year to identify new and revised years on the same retrieval. |
| Calculate | [indicator](ihk/indicator.py) and [table](ihk/table.py) | Look up exactly the previous year for the same neighbourhood and measure. Keep published totals separate from sectors. |
| Save | [pipeline](ihk/pipeline.py) and [runner](ihk/runner.py) | Check table keys, counts and stored bytes before recording success. Replace the local preview in one file operation. |

### Read the result

Each row has one year, one neighbourhood and one measure. Select either
`measure_type=total` or `measure_type=sector` before aggregating. Adding both
would count firms twice. A blank numeric cell means the value is absent.
The `percentage_change` column already expresses relative change as a percentage.
A value of `15.00` means 15%. Avoid multiplying it by 100 again in Tableau.

| Condition | Absolute change | Percentage status |
|---|---|---|
| Either observation missing, including a gap | Blank | `unavailable` |
| Both known, previous at least 20 | Current minus previous | `available`, difference divided by previous, multiplied by 100 |
| Both known, previous 1 to 19 | Current minus previous | `withheld` |
| Both known, previous zero | Current minus previous | `undefined` |

**Exact duplicates** stay in the snapshot. Cleaning keeps one copy when all
source fields, values and types match, regardless of field order. Three identical
rows count as two removals. Each successful run prints the counts and saves them under
`counts` in the check or recalculation report. Compare `input_rows`,
`exact_duplicates_removed` and `cleaned_rows` before looking at `output_rows`,
which covers neighbourhoods only. Adding a copy changes the year's source
checksum even when the exported table stays the same.

**Warnings** preserve values. A dash, null or blank is missing. Gaps disable
comparisons across the gap. Sums are compared only when complete. Disagreements
between published values are reported and never reconciled automatically.

**Errors** prevent a new successful check. If two rows for the same year,
geographical level, place and measure differ in any field, validation stops
and identifies both input rows. Other errors include invalid fields or
counts, incomplete geographical or sector coverage,
loss of earlier records and an unknown neighbourhood measure needing review.
The first full retrieval must include the pilot year. Names are checked for
consistency across years, without independent verification against a boundary list.
Parseable records are archived before validation so an invalid update can be examined.

### Storage and publication

Under `.ihk-local/archive/ihk/`, `snapshots/` and `tables/` use content hashes.
Each successful retrieval creates its own `checks/` report even if the data
is unchanged. Reports separate observation dates, retrieval time, processing
time and publication date. Publication is unknown in the source. The raw
response checksum and standardised snapshot checksum are recorded separately.
The code version includes a digest of the Python files and, in GitHub Actions,
the commit. Rebuilding writes to `recalculations/` and leaves the retrieval clock alone.

The [manual workflow](.github/workflows/ihk.yml) uses Cloudflare R2 under
`ihk/` and runs the same tests before the storage step. There is no active
schedule. The 14-day check controls eligibility when invoked. Publishing to
Google Sheets and Tableau Public is separate and remains disabled.
