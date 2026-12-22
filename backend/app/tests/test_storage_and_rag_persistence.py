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


def test_default_vector_store_syncs_and_hydrates_r2(tmp_path: Path, monkeypatch):
    """Regression: get_vector_store() with default dir MUST sync to & hydrate from R2."""
    from app.core.config import get_settings
    from app.rag import vector_store as vs_mod

    fake_client = _FakeS3Client()
    r2 = R2StorageProvider(
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        bucket_name="finvoice-docs",
        access_key_id="key",
        secret_access_key="secret",
        client=fake_client,
    )
    settings = get_settings()
    orig_dir = settings.vector_index_dir
    orig_provider = settings.storage_provider
    local_dir = tmp_path / "faiss_default"
    settings.vector_index_dir = str(local_dir)
    settings.storage_provider = "r2"
    monkeypatch.setattr(vs_mod, "get_storage_provider", lambda: r2)
    vs_mod.reset_vector_store_cache()

    try:
        store = vs_mod.get_vector_store()
        assert store._sync_remote is True
        added = store.add_chunks([{
            "chunk_id": "chk-r2-1",
            "document_id": "doc-r2-1",
            "document_title": "R2 Policy",
            "category": "approval_policy",
            "version": 1,
            "section_title": "Limits",
            "content": "All wire transfers require manager approval.",
        }])
        assert added == 1
        assert r2.exists(vs_mod.FAISS_INDEX_KEY)
        assert r2.exists(vs_mod.FAISS_META_KEY)

        # Simulate container restart: wipe local index files & cache, re-hydrate from R2
        store.index_path.unlink()
        store.meta_path.unlink()
        vs_mod.reset_vector_store_cache()

        rehydrated = vs_mod.get_vector_store()
        assert rehydrated.index.ntotal == 1
        assert rehydrated.metadata[0]["chunk_id"] == "chk-r2-1"

        # Verify R2 save failure is NOT silently swallowed in r2/production mode
        def _boom(*_a, **_kw):
            raise RuntimeError("R2 write outage")

        monkeypatch.setattr(r2, "save", _boom)
        with pytest.raises(RuntimeError, match="R2 write outage"):
            rehydrated.add_chunks([{
                "chunk_id": "chk-r2-2",
                "document_id": "doc-r2-1",
                "document_title": "R2 Policy",
                "category": "approval_policy",
                "version": 1,
                "section_title": "Limits",
                "content": "Second rule.",
            }])
    finally:
        settings.vector_index_dir = orig_dir
        settings.storage_provider = orig_provider
        vs_mod.reset_vector_store_cache()


def test_invoice_upload_via_storage_provider_and_download(client, db_session, tmp_path: Path, monkeypatch):
    """Regression: process_uploaded_invoice with default storage provider returns storage_ref without NameError."""
    from app.ocr import processor as proc_mod

    analyst_headers = auth_headers_for_role(db_session, "analyst@finvoice.ai")
    storage = LocalStorageProvider(base_dir=tmp_path)
    monkeypatch.setattr(proc_mod, "get_storage_provider", lambda: storage)
    import app.api.routes.invoices as inv_routes
    monkeypatch.setattr(inv_routes, "get_storage_provider", lambda: storage)

    sample_invoice = (
        b"Vendor: Acme Technologies Pvt Ltd\n"
        b"Invoice Number: INV-99401\n"
        b"Invoice Date: 2025-05-01\n"
        b"Due Date: 2025-05-31\n"
        b"Total Amount: INR 12500.00\n"
        b"Currency: INR\n"
    )
    res = client.post(
        "/api/invoices/upload",
        files={"file": ("acme_99401.txt", sample_invoice, "text/plain")},
        headers=analyst_headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "processed"
    assert body["saved_path"].startswith("uploads/")
    assert storage.exists(body["saved_path"])

    dl = client.get(f"/api/invoices/{body['invoice_id']}/document", headers=analyst_headers)
    assert dl.status_code == 200
    assert dl.content == sample_invoice


def test_policy_document_persists_to_storage_and_db(db_session, tmp_path: Path, monkeypatch):
    """Regression: ingest_policy_document persists original file to storage and records storage_key on PolicyDocument."""
    from app.database.models import PolicyDocument
    from app.rag import ingestor as ing_mod

    fake_client = _FakeS3Client()
    r2 = R2StorageProvider(
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        bucket_name="finvoice-docs",
        access_key_id="key",
        secret_access_key="secret",
        client=fake_client,
    )
    monkeypatch.setattr(ing_mod, "get_storage_provider", lambda: r2)

    content = b"# Travel Policy\nAll flights must be booked 14 days in advance."
    res = ing_mod.ingest_policy_document(
        db_session,
        title="Travel Expense Policy",
        category="travel",
        filename="travel_policy.txt",
        file_bytes=content,
        index_dir=str(tmp_path / "idx"),
    )
    assert res["storage_key"] is not None
    assert res["storage_key"].startswith("policies/")
    assert r2.read(res["storage_key"]) == content

    doc = db_session.get(PolicyDocument, res["document_id"])
    assert doc is not None
    assert doc.storage_key == res["storage_key"]
    assert doc.file_size == len(content)
    assert doc.content_type == "text/plain"
