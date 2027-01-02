"""Check the source only when the previous successful retrieval is old enough."""

from datetime import datetime, timedelta, timezone

from .history import latest_check
from .pipeline import process
from .source import download
from .storage import Store


CHECK_INTERVAL = timedelta(days=14)


def check_if_due(store: Store, code_version: str, *, fetch=download, now=None):
    previous = latest_check(store)
    if previous is not None:
        last_retrieval = datetime.fromisoformat(previous["retrieved_at"])
        check_time = now or datetime.now(timezone.utc)
        if check_time < last_retrieval + CHECK_INTERVAL:
            return None

    payload = fetch()
    retrieved_at = now or datetime.now(timezone.utc)
    return process(store, payload, retrieved_at=retrieved_at, code_version=code_version)
