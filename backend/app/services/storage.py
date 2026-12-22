"""Durable object storage abstraction supporting Local FS (dev/test) and Cloudflare R2 (production)."""

from __future__ import annotations

import abc
from functools import lru_cache
from pathlib import Path
import re
from typing import Any
import uuid

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from a user-supplied filename."""
    base = Path(filename or "document.bin").name
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned[:120] or "document.bin"


def validate_object_key(key: str) -> str:
    """Validate an object storage key to prevent path traversal and malformed paths."""
    if not key or "\x00" in key or "\\" in key:
        raise ValueError(f"Invalid storage object key: '{key}'")
    normalized = key.lstrip("/")
    parts = [p for p in normalized.split("/") if p]
    if not parts or any(p in {".", ".."} for p in parts):
        raise ValueError(f"Path traversal detected in storage key: '{key}'")
    return "/".join(parts)


def build_object_key(prefix: str, filename: str) -> str:
    """Generate a unique, sanitized object key under a logical prefix."""
    clean_prefix = validate_object_key(prefix)
    safe_name = sanitize_filename(filename)
    return f"{clean_prefix}/{uuid.uuid4().hex}_{safe_name}"


class StorageProvider(abc.ABC):
    """Abstract durable file storage interface."""

    provider_name: str = "abstract"

    @abc.abstractmethod
    def save(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Persist bytes under `key` and return the canonical storage key."""

    @abc.abstractmethod
    def read(self, key: str) -> bytes:
        """Read bytes for `key`. Raises FileNotFoundError if missing."""

    @abc.abstractmethod
    def delete(self, key: str) -> bool:
        """Delete `key`. Returns True if deleted, False if it did not exist."""

    @abc.abstractmethod
    def exists(self, key: str) -> bool:
        """Return True if `key` exists in storage."""

    @abc.abstractmethod
    def list_keys(self, prefix: str = "") -> list[str]:
        """List object keys matching `prefix`."""

    def generate_presigned_url(self, key: str, expires_in: int = 300) -> str | None:
        """Return a short-lived signed download URL if supported, else None."""
        return None

    @abc.abstractmethod
    def health_check(self) -> dict[str, Any]:
        """Return storage readiness status."""


class LocalStorageProvider(StorageProvider):
    """Local filesystem storage provider for development and isolated tests."""

    provider_name = "local"

    def __init__(self, base_dir: str | Path = "./storage"):
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        clean_key = validate_object_key(key)
        target = (self.base_dir / clean_key).resolve()
        if self.base_dir not in target.parents and target != self.base_dir:
            raise ValueError(f"Storage path escapes base directory: '{key}'")
        return target

    def save(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        clean_key = validate_object_key(key)
        target = self._resolve(clean_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return clean_key

    def read(self, key: str) -> bytes:
        target = self._resolve(key)
        if not target.is_file():
            raise FileNotFoundError(f"Object not found in local storage: '{key}'")
        return target.read_bytes()

    def delete(self, key: str) -> bool:
        target = self._resolve(key)
        if target.is_file():
            target.unlink()
            return True
        return False

    def exists(self, key: str) -> bool:
        return self._resolve(key).is_file()

    def list_keys(self, prefix: str = "") -> list[str]:
        clean_prefix = validate_object_key(prefix) if prefix else ""
        root = self._resolve(clean_prefix) if clean_prefix else self.base_dir
        if not root.exists():
            return []
        if root.is_file():
            return [clean_prefix]
        keys: list[str] = []
        for p in root.rglob("*"):
            if p.is_file():
                keys.append(p.relative_to(self.base_dir).as_posix())
        return sorted(keys)

    def health_check(self) -> dict[str, Any]:
        ok = self.base_dir.exists() and self.base_dir.is_dir()
        return {"provider": "local", "status": "ok" if ok else "unavailable", "base_dir": str(self.base_dir)}


class R2StorageProvider(StorageProvider):
    """Cloudflare R2 S3-compatible private object storage provider (no AWS account required)."""

    provider_name = "r2"

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket_name: str,
        access_key_id: str,
        secret_access_key: str,
        client: Any = None,
    ):
        self.endpoint_url = endpoint_url.rstrip("/")
        self.bucket_name = bucket_name
        if client is not None:
            self._client = client
        else:
            import boto3  # type: ignore
            from botocore.config import Config  # type: ignore

            self._client = boto3.client(
                "s3",
                endpoint_url=self.endpoint_url,
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
                region_name="auto",
                config=Config(signature_version="s3v4"),
            )

    def save(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        clean_key = validate_object_key(key)
        self._client.put_object(
            Bucket=self.bucket_name,
            Key=clean_key,
            Body=data,
            ContentType=content_type,
        )
        return clean_key

    def read(self, key: str) -> bytes:
        clean_key = validate_object_key(key)
        try:
            resp = self._client.get_object(Bucket=self.bucket_name, Key=clean_key)
            return resp["Body"].read()
        except Exception as exc:
            err_code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            if err_code in {"NoSuchKey", "404"}:
                raise FileNotFoundError(f"Object not found in R2 bucket: '{clean_key}'") from exc
            raise

    def delete(self, key: str) -> bool:
        clean_key = validate_object_key(key)
        existed = self.exists(clean_key)
        self._client.delete_object(Bucket=self.bucket_name, Key=clean_key)
        return existed

    def exists(self, key: str) -> bool:
        clean_key = validate_object_key(key)
        try:
            self._client.head_object(Bucket=self.bucket_name, Key=clean_key)
            return True
        except Exception:
            return False

    def list_keys(self, prefix: str = "") -> list[str]:
        clean_prefix = validate_object_key(prefix) if prefix else ""
        resp = self._client.list_objects_v2(Bucket=self.bucket_name, Prefix=clean_prefix)
        return [item["Key"] for item in resp.get("Contents", [])]

    def generate_presigned_url(self, key: str, expires_in: int = 300) -> str | None:
        clean_key = validate_object_key(key)
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": clean_key},
            ExpiresIn=expires_in,
        )

    def health_check(self) -> dict[str, Any]:
        try:
            self._client.head_bucket(Bucket=self.bucket_name)
            return {"provider": "r2", "status": "ok", "bucket": self.bucket_name}
        except Exception as exc:
            logger.warning("R2 storage health check failed: %s", exc)
            return {"provider": "r2", "status": "unavailable", "bucket": self.bucket_name}


@lru_cache
def get_storage_provider() -> StorageProvider:
    settings = get_settings()
    if settings.storage_provider == "r2":
        if not all([
            settings.r2_endpoint_url,
            settings.r2_bucket_name,
            settings.r2_access_key_id,
            settings.r2_secret_access_key,
        ]):
            raise RuntimeError("STORAGE_PROVIDER=r2 requires R2_ENDPOINT_URL, R2_BUCKET_NAME, R2_ACCESS_KEY_ID, and R2_SECRET_ACCESS_KEY.")
        return R2StorageProvider(
            endpoint_url=settings.r2_endpoint_url,  # type: ignore[arg-type]
            bucket_name=settings.r2_bucket_name,  # type: ignore[arg-type]
            access_key_id=settings.r2_access_key_id,  # type: ignore[arg-type]
            secret_access_key=settings.r2_secret_access_key,  # type: ignore[arg-type]
        )
    return LocalStorageProvider(base_dir="./storage")
