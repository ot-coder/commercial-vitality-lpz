"""Run against the local archive or inside an authorised GitHub Actions job."""

import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from .history import latest_check
from .pipeline import process, recalculate
from .retrieval import check_if_due
from .snapshots import sha256
from .storage import DirectoryStore, R2Store


def code_version() -> str:
    # A Git commit alone cannot identify uncommitted local code.
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(path.name.encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return os.environ.get("GITHUB_SHA", "local") + ":" + digest.hexdigest()


def actions_store() -> R2Store:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Cloud storage is restricted to authorised GitHub Actions runs")

    import boto3

    endpoint = os.environ["R2_ENDPOINT_URL"].strip()
    if not re.fullmatch(r"https://[a-f0-9]{32}(\.eu)?\.r2\.cloudflarestorage\.com/?", endpoint):
        raise ValueError("Check R2_ENDPOINT_URL")
    client = boto3.client("s3", endpoint_url=endpoint, region_name="auto")
    return R2Store(client, os.environ["R2_BUCKET_NAME"])


def write_preview(destination: Path, data: bytes) -> None:
    with NamedTemporaryFile(dir=destination.parent, delete=False) as staged:
        temporary = Path(staged.name)
    try:
        temporary.write_bytes(data)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _replay(store, check_key):
    if not check_key:
        previous = latest_check(store)
        if previous is None:
            raise ValueError("No previous successful retrieval to recalculate")
        check_key = previous["report_key"]
    return recalculate(store, check_key, code_version=code_version())


def run_local(root: Path, operation: str, check_key=None) -> dict:
    store = DirectoryStore(root / "archive")
    if operation == "import-file":
        source = root / "leipzig.json"
        retrieved_at = datetime.fromtimestamp(source.stat().st_mtime, timezone.utc)
        report = process(store, source.read_bytes(), retrieved_at=retrieved_at,
                         code_version=code_version(), retrieval_basis="local_file_mtime")
        destination = root / "ihk.csv"
    elif operation == "recalculate":
        report = _replay(store, check_key)
        destination = root / "recalculated.csv"
    else:
        raise ValueError("Local runs require import-file or recalculate")

    table = store.read(report["table_key"])
    if sha256(table) != report["table_sha256"]:
        raise ValueError("Table checksum mismatch")
    write_preview(destination, table)
    return report


def run_actions(operation: str, check_key=None):
    store = actions_store()
    if operation == "check":
        return check_if_due(store, code_version())
    if operation == "recalculate":
        return _replay(store, check_key)
    raise ValueError("GitHub Actions runs require check or recalculate")
