"""
File storage behind one interface: local files (default) or S3 / MinIO.

Keys are relative, slash-separated paths such as ``studies/12/matrix.csv``;
a key cannot be absolute or climb out with ``..``.  ``STORAGE_BACKEND``
chooses the backend (config.Settings):

* ``local``: files under ``STORAGE_DIR``;
* ``s3``: objects in ``S3_BUCKET_NAME`` (``S3_ENDPOINT_URL`` for MinIO),
  with the optional ``s3`` extra (``pip install -e ".[s3]"``).
"""

from __future__ import annotations

import io
import shutil
from collections.abc import Iterator
from functools import cache
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Protocol

from config import Settings, get_settings

Data = bytes | BinaryIO


def check_key(key: str) -> str:
    """A safe relative key, or ValueError."""
    if not key or key.startswith("/") or "\\" in key:
        raise ValueError(f"invalid storage key: {key!r}")
    parts = PurePosixPath(key).parts
    if any(part in {"..", "."} for part in parts):
        raise ValueError(f"invalid storage key: {key!r}")
    return "/".join(parts)


class Storage(Protocol):
    def put(self, key: str, data: Data) -> None: ...
    def open(self, key: str) -> BinaryIO: ...
    def url(self, key: str, expires_in: int = 3600) -> str | None: ...
    def delete(self, key: str) -> None: ...
    def exists(self, key: str) -> bool: ...
    def size(self, key: str) -> int: ...
    def keys(self, prefix: str = "") -> Iterator[str]: ...


class LocalStorage:
    """Files under a directory (STORAGE_DIR)."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / check_key(key)).resolve()
        if self.root not in path.parents:
            raise ValueError(f"invalid storage key: {key!r}")
        return path

    def put(self, key: str, data: Data) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".partial")
        with open(tmp, "wb") as fh:
            if isinstance(data, bytes | bytearray):
                fh.write(data)
            else:
                shutil.copyfileobj(data, fh)
        tmp.replace(path)

    def open(self, key: str) -> BinaryIO:
        return open(self._path(key), "rb")  # FileNotFoundError when missing

    def url(self, key: str, expires_in: int = 3600) -> str | None:
        return None  # served by the API (GET /files/{id})

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def size(self, key: str) -> int:
        return self._path(key).stat().st_size

    def keys(self, prefix: str = "") -> Iterator[str]:
        if not self.root.exists():
            return
        for path in sorted(self.root.rglob("*")):
            if path.is_file() and not path.name.endswith(".partial"):
                key = path.relative_to(self.root).as_posix()
                if key.startswith(prefix):
                    yield key


class S3Storage:
    """Objects in an S3 bucket (AWS, MinIO or any S3-compatible service)."""

    def __init__(
        self,
        bucket: str,
        *,
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        region: str | None = None,
        prefix: str = "",
    ):
        try:
            import boto3
        except ImportError as exc:  # pragma: no cover - depends on the install
            raise RuntimeError('STORAGE_BACKEND=s3 needs boto3: pip install -e ".[s3]"') from exc
        self.bucket = bucket
        self.prefix = prefix.strip("/") + "/" if prefix.strip("/") else ""
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )

    def _key(self, key: str) -> str:
        return self.prefix + check_key(key)

    def _missing(self, exc: Exception) -> bool:
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
        return code in {"404", "NoSuchKey", "NotFound"}

    def put(self, key: str, data: Data) -> None:
        body = io.BytesIO(data) if isinstance(data, bytes | bytearray) else data
        self.client.upload_fileobj(body, self.bucket, self._key(key))

    def open(self, key: str) -> BinaryIO:
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=self._key(key))
        except Exception as exc:
            if self._missing(exc):
                raise FileNotFoundError(key) from exc
            raise
        return obj["Body"]

    def url(self, key: str, expires_in: int = 3600) -> str | None:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": self._key(key)},
            ExpiresIn=expires_in,
        )

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._key(key))

    def exists(self, key: str) -> bool:
        try:
            self.size(key)
        except FileNotFoundError:
            return False
        return True

    def size(self, key: str) -> int:
        try:
            head = self.client.head_object(Bucket=self.bucket, Key=self._key(key))
        except Exception as exc:
            if self._missing(exc):
                raise FileNotFoundError(key) from exc
            raise
        return int(head["ContentLength"])

    def keys(self, prefix: str = "") -> Iterator[str]:
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=self.prefix + prefix):
            for obj in page.get("Contents", []):
                yield obj["Key"][len(self.prefix) :]


def from_settings(settings: Settings) -> Storage:
    if settings.storage_backend == "s3":
        if not settings.s3_bucket_name:
            raise ValueError("STORAGE_BACKEND=s3 needs S3_BUCKET_NAME")
        return S3Storage(
            settings.s3_bucket_name,
            endpoint_url=settings.s3_endpoint_url,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
            region=settings.s3_region,
            prefix=settings.s3_prefix,
        )
    return LocalStorage(settings.storage_dir)


@cache
def get_storage() -> Storage:
    """The configured storage (cached; call get_storage.cache_clear() after a change)."""
    return from_settings(get_settings())
