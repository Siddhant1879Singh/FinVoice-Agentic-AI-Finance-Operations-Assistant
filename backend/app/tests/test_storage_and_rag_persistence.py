"""Tests for durable storage providers (Local + Cloudflare R2), path safety, and invoice document downloads."""

import io
from pathlib import Path

import pytest

from app.database.models import Invoice
from app.services.storage import (
    LocalStorageProvider,
    R2StorageProvider,
    build_object_key,
    sanitize_filename,
    validate_object_key,
)
from app.tests.conftest import auth_headers_for_role


class _FakeS3Body:
    def __init__(self, data: bytes):
        self._data = data

    def read(self) -> bytes:
        return self._data


class _FakeS3Client:
    def __init__(self):
        self.objects: dict[tuple[str, str], bytes] = {}

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str = "application/octet-stream"):
        self.objects[(Bucket, Key)] = Body

    def get_object(self, Bucket: str, Key: str):
        if (Bucket, Key) not in self.objects:
            err = Exception("NoSuchKey")
            err.response = {"Error": {"Code": "NoSuchKey"}}  # type: ignore[attr-defined]
            raise err
        return {"Body": _FakeS3Body(self.objects[(Bucket, Key)])}

    def delete_object(self, Bucket: str, Key: str):
        self.objects.pop((Bucket, Key), None)

    def head_object(self, Bucket: str, Key: str):
        if (Bucket, Key) not in self.objects:
            raise Exception("404")

    def head_bucket(self, Bucket: str):
        return {}

    def list_objects_v2(self, Bucket: str, Prefix: str = ""):
        return {
            "Contents": [
                {"Key": k}
                for (b, k) in sorted(self.objects.keys())
                if b == Bucket and k.startswith(Prefix)
            ]
        }

    def generate_presigned_url(self, _op: str, Params: dict, ExpiresIn: int = 300):
        return f"https://r2.example.com/{Params['Bucket']}/{Params['Key']}?expires={ExpiresIn}"


def test_filename_sanitization_and_path_traversal_blocked():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("my invoice (final)!.pdf") == "my_invoice_final_.pdf"

    with pytest.raises(ValueError, match="Path traversal"):
        validate_object_key("../secret.pdf")
    with pytest.raises(ValueError, match="Invalid storage object key"):
        validate_object_key("uploads\\evil.pdf")

    key = build_object_key("uploads", "../invoice.pdf")
    assert key.startswith("uploads/")
    assert key.endswith("_invoice.pdf")


def test_local_storage_provider_crud(tmp_path: Path):
    storage = LocalStorageProvider(base_dir=tmp_path)
    key = storage.save("uploads/test_doc.txt", b"hello finvoice")
    assert storage.exists(key)
    assert storage.read(key) == b"hello finvoice"
    assert "uploads/test_doc.txt" in storage.list_keys("uploads")
    assert storage.health_check()["status"] == "ok"

    assert storage.delete(key) is True
    assert not storage.exists(key)
    with pytest.raises(FileNotFoundError):
        storage.read(key)


def test_r2_storage_provider_crud_and_signed_url():
    client = _FakeS3Client()
    r2 = R2StorageProvider(
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        bucket_name="finvoice-docs",
        access_key_id="key",
        secret_access_key="secret",
        client=client,
    )
    key = r2.save("policies/p1.pdf", b"%PDF-1.4", content_type="application/pdf")
    assert r2.exists(key)
    assert r2.read(key) == b"%PDF-1.4"
    assert "policies/p1.pdf" in r2.list_keys("policies")
    signed = r2.generate_presigned_url(key, expires_in=120)
    assert signed and "expires=120" in signed
    assert r2.health_check()["status"] == "ok"

    assert r2.delete(key) is True
    with pytest.raises(FileNotFoundError):
        r2.read(key)


def test_invoice_document_download_auth_and_retrieval(client, db_session, tmp_path: Path):
    viewer_headers = auth_headers_for_role(db_session, "viewer@finvoice.ai")
    inv = db_session.query(Invoice).first()
    assert inv is not None

    # Unauthenticated blocked
    r_unauth = client.get(f"/api/invoices/{inv.id}/document")
    assert r_unauth.status_code == 401

    # Missing document returns 404
    original_path = inv.document_path
    inv.document_path = None
    db_session.flush()
    r_missing = client.get(f"/api/invoices/{inv.id}/document", headers=viewer_headers)
    assert r_missing.status_code == 404

    # Attach a real file and verify authorized download
    doc_file = tmp_path / "sample_inv.pdf"
    doc_file.write_bytes(b"%PDF-1.4 test")
    inv.document_path = str(doc_file)
    db_session.flush()
    r_ok = client.get(f"/api/invoices/{inv.id}/document", headers=viewer_headers)
    assert r_ok.status_code == 200
    assert r_ok.content == b"%PDF-1.4 test"

    inv.document_path = original_path
    db_session.flush()
