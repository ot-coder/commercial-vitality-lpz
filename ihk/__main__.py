import argparse
from pathlib import Path

from .runner import run_actions, run_local


def main(argv=None, *, root=Path(".ihk-local")):
    parser = argparse.ArgumentParser(description="Leipzig annual registered firms")
    parser.add_argument("operation", choices=["import-file", "check", "recalculate"])
    parser.add_argument("--check-key", help="Replay this successful check instead of the latest")
    parser.add_argument("--r2", action="store_true", help="GitHub Actions only")
    args = parser.parse_args(argv)
    if args.check_key and args.operation != "recalculate":
        parser.error("--check-key is for recalculation only")

    if args.r2:
        report = run_actions(args.operation, args.check_key)
    else:
        report = run_local(root, args.operation, args.check_key)
    if report is None:
        print("Skipped retrieval. Fewer than 14 days since the last successful check.")
        return

    counts = report["counts"]
    removed = counts["exact_duplicates_removed"]
    noun = "duplicate" if removed == 1 else "duplicates"
    print(f"Archived {counts['input_rows']} rows. Removed {removed} exact {noun}.")
    print(f"Kept {counts['cleaned_rows']} rows after cleaning. City {counts['city_rows']}, "
          f"districts {counts['district_rows']}, neighbourhoods {counts['neighbourhood_rows']}.")
    print(f"Exported {counts['output_rows']} rows. Published totals "
          f"{counts['neighbourhood_totals']}, sectors {counts['neighbourhood_sector_rows']}.")
    print(f"Missing counts {counts['missing_values']}. Warnings {len(report['warnings'])}.")
    if "new_years" in report:
        print(f"New years {report['new_years']}. Revised years {report['revised_years']}.")
    print(f"Table   {report['table_key']}")
    print(f"Report  {report['report_key']}")


if __name__ == "__main__":
    main()
