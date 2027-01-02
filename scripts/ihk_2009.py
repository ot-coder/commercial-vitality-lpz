"""One-year pilot. Keep the 2009 source values and show totals by Ortsteil."""
import csv
import hashlib
import json
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

URL = ("https://statistik.leipzig.de/opendata/api/kdvalues"
       "?kategorie_nr=8&rubrik_nr=1&periode=y&format=json")
SOURCE = "https://opendata.leipzig.de/dataset/firmen-wz-2008-jahreszahlen-kleinraumig"
CREDIT = "Stadt Leipzig, Leipzig-Informationssystem / IHK zu Leipzig, dl-de/by-2-0"
PREFIX = "pilot/ihk/2009"


def extract_2009(records):
    if not isinstance(records, list) or not records:
        raise ValueError("Expected a non-empty list from Leipzig")

    records_2009 = []
    for record in records:
        if not isinstance(record, dict) or "jahr" not in record:
            raise ValueError("Cannot identify the year of every record")

        if str(record["jahr"]) == "2009":
            records_2009.append(record)

    if not records_2009:
        raise ValueError("No 2009 data returned")

    required_fields = {"name", "wert", "ortsteil", "stadtbezirk", "periode"}
    for record in records_2009:
        if not required_fields.issubset(record) or record["periode"] != "y":
            raise ValueError("Unexpected fields or frequency in the 2009 data")

    # Keep every field and duplicate. Ignore formatting and row order when comparing.
    lines = []
    for record in records_2009:
        line = json.dumps(record, ensure_ascii=False, sort_keys=True)
        lines.append(line)
    lines.sort()
    extract = "[\n" + ",\n".join(lines) + "\n]\n"
    return extract.encode()


def neighbourhood_totals(rows):
    totals = {}

    for record in rows:
        neighbourhood = record["ortsteil"]
        if not neighbourhood:
            continue

        measure = record["name"]
        if measure != "Firmen insgesamt":
            continue

        if neighbourhood in totals:
            raise ValueError("Duplicate neighbourhood total. Review the saved extract.")

        value = str(record["wert"]).strip()
        if value.isascii() and value.isdigit():
            totals[neighbourhood] = int(value)
        else:
            totals[neighbourhood] = None

    if len(totals) != 63:
        raise ValueError(f"Expected 63 neighbourhood totals, got {len(totals)}")

    sorted_totals = sorted(totals.items())
    return dict(sorted_totals)


def store_once(client, key, data, content_type):
    """Never replace a file. Verify the stored bytes even on a repeat run."""
    from botocore.exceptions import ClientError
    location = dict(Bucket=os.environ["R2_BUCKET_NAME"], Key=key)
    try:
        client.put_object(**location, Body=data, ContentType=content_type, IfNoneMatch="*")
        status = "saved"
    except ClientError as error:
        if error.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
            raise
        status = "reused"
    stored = client.get_object(**location)["Body"].read()
    if stored != data:
        raise ValueError("R2 verification failed")
    return stored, status


def main():
    import boto3
    endpoint = os.environ["R2_ENDPOINT_URL"].strip()
    if not re.fullmatch(r"https://[a-f0-9]{32}(\.eu)?\.r2\.cloudflarestorage\.com/?", endpoint):
        raise ValueError("Check R2_ENDPOINT_URL")
    client = boto3.client("s3", endpoint_url=endpoint, region_name="auto")
    with urlopen(URL, timeout=45) as response:
        if response.status != 200:
            raise ValueError(f"Unexpected response: HTTP {response.status}")
        all_records = json.load(response)
        extract = extract_2009(all_records)

    checked = datetime.now(timezone.utc).isoformat()
    digest = hashlib.sha256(extract).hexdigest()
    key = f"{PREFIX}/extracts/{digest}.json"
    stored, status = store_once(client, key, extract, "application/json")
    print(f"Verified {status} extract: {key}")
    records_2009 = json.loads(stored)
    totals = neighbourhood_totals(records_2009)

    measures = Counter()
    for record in records_2009:
        measures[record["name"]] += 1

    missing = 0
    for count in totals.values():
        if count is None:
            missing += 1

    report = {
        "source": URL, "credit": CREDIT, "observed": "2009-12-31",
        "checked_at": checked, "commit": os.environ["GITHUB_SHA"],
        "extract": key, "sha256": digest, "status": status,
        "records": len(records_2009), "records_per_measure": dict(measures),
        "neighbourhoods": len(totals), "unavailable_totals": missing,
    }
    run = os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
    store_once(client, f"{PREFIX}/checks/{run}.json",
               json.dumps(report, indent=2, ensure_ascii=False).encode(), "application/json")
    print(f"2009: {len(records_2009)} records, {len(measures)} measures, {len(totals)} neighbourhoods, {missing} unavailable totals")

    with open("ihk-2009.csv", "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["Ortsteil", "Year", "IHK firms"])
        for place, count in totals.items():
            writer.writerow([place, 2009, count])

    summary = [
        "## Leipzig · IHK firms on 31 December 2009",
        f"**{len(totals)} neighbourhoods** · {missing} unavailable totals · R2 extract {status} and verified.",
        f"\n[{CREDIT}]({SOURCE}) · [Licence](https://www.govdata.de/dl-de/by-2-0)",
        "\nThe extract includes all sectors and geographical levels. The table shows only published neighbourhood totals.",
        "\n| Ortsteil | Registered firms |", "|---|---:|",
    ]
    for place, count in totals.items():
        line = f"| {place} | {count if count is not None else 'Unavailable'} |"
        print(line)
        summary.append(line)
    Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text("\n".join(summary) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
