"""Write each snapshot once and verify the bytes on every check."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Protocol


class Store(Protocol):
    """create returns True for a new object and False for a verified repeat."""

    def read(self, key: str) -> bytes: ...
    def create(self, key: str, data: bytes) -> bool: ...
    def keys(self, prefix: str) -> list[str]: ...


def _verify(store: Store, key: str, data: bytes) -> None:
    if store.read(key) != data:
        raise ValueError(f"Stored bytes differ from the expected data for {key}")


class DirectoryStore:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        if Path(key).is_absolute() or key.startswith(".pending-"):
            raise ValueError("Expected a relative archive key")
        for part in key.split("/"):
            if part in ("", ".", ".."):
                raise ValueError("Expected a directory or file name in the key")
        path = self.root / key
        if path.resolve() != path:
            raise ValueError("Archive keys cannot follow symbolic links")
        return path

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def create(self, key: str, data: bytes) -> bool:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.root, prefix=".pending-") as staged:
            staged.write(data)
            staged.flush()
            # Linking publishes the complete file only if the destination is free.
            try:
                os.link(staged.name, path)
                created = True
            except FileExistsError:
                created = False

        _verify(self, key, data)
        return created

    def keys(self, prefix: str) -> list[str]:
        matches = []
        for path in self.root.rglob("*"):
            key = path.relative_to(self.root).as_posix()
            if key.startswith(".pending-") or path.is_symlink():
                continue
            if path.is_file() and key.startswith(prefix):
                matches.append(key)
        return sorted(matches)


class R2Store:
    def __init__(self, client, bucket: str):
        self.client = client
        self.bucket = bucket

    def read(self, key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        with response["Body"] as body:
            return body.read()

    def create(self, key: str, data: bytes) -> bool:
        try:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data, IfNoneMatch="*")
            created = True
        except self.client.exceptions.ClientError as error:
            # Only 412 means the conditional write found an existing object.
            if error.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                raise
            created = False

        _verify(self, key, data)
        return created

    def keys(self, prefix: str) -> list[str]:
        matches = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            for item in page.get("Contents", []):
                matches.append(item["Key"])
        return sorted(matches)
