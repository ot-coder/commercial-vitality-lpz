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
    if any(not isinstance(row, dict) or "jahr" not in row for row in records):
        raise ValueError("Cannot identify the year of every record")
    rows = [row for row in records if str(row["jahr"]) == "2009"]
    if not rows:
        raise ValueError("No 2009 data returned")
    required = {"name", "wert", "ortsteil", "stadtbezirk", "periode"}
    if any(not required.issubset(row) or row["periode"] != "y" for row in rows):
        raise ValueError("Unexpected fields or frequency in the 2009 data")
    # Keep every field and duplicate. Ignore formatting and row order when comparing.
    lines = sorted(json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows)
    return ("[\n" + ",\n".join(lines) + "\n]\n").encode()


def neighbourhood_totals(rows):
    totals = {}
    for row in rows:
        place = row["ortsteil"]
        if not place or row["name"] != "Firmen insgesamt":
            continue
        if place in totals:
            raise ValueError("Duplicate neighbourhood total. Review the saved extract.")
        count = str(row["wert"]).strip()
        totals[place] = int(count) if re.fullmatch(r"[0-9]+", count) else None
    if len(totals) != 63:
        raise ValueError(f"Expected 63 neighbourhood totals, got {len(totals)}")
    return dict(sorted(totals.items()))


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
        extract = extract_2009(json.load(response))

    checked = datetime.now(timezone.utc).isoformat()
    digest = hashlib.sha256(extract).hexdigest()
    key = f"{PREFIX}/extracts/{digest}.json"
    stored, status = store_once(client, key, extract, "application/json")
    print(f"Verified {status} extract: {key}")
    rows = json.loads(stored)
    totals = neighbourhood_totals(rows)
    measures = Counter(row["name"] for row in rows)
    missing = sum(value is None for value in totals.values())
    report = {
        "source": URL, "credit": CREDIT, "observed": "2009-12-31",
        "checked_at": checked, "commit": os.environ["GITHUB_SHA"],
        "extract": key, "sha256": digest, "status": status,
        "records": len(rows), "records_per_measure": dict(measures),
        "neighbourhoods": len(totals), "unavailable_totals": missing,
    }
    run = os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
    store_once(client, f"{PREFIX}/checks/{run}.json",
               json.dumps(report, indent=2, ensure_ascii=False).encode(), "application/json")
    print(f"2009: {len(rows)} records, {len(measures)} measures, {len(totals)} neighbourhoods, {missing} unavailable totals")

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
