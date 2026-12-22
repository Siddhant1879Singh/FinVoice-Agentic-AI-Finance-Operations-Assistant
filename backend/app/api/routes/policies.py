"""Finance policy document ingestion, listing, and RAG search API routes."""

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import UserRole, get_current_user, require_roles
from app.database.models import PolicyDocument, User
from app.database.session import get_db
from app.rag.ingestor import ensure_default_policies_indexed, ingest_policy_document
from app.rag.retriever import search_policies

router = APIRouter(prefix="/api/policies", tags=["Finance Policies & RAG"])


@router.get("")
def list_policies(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    ensure_default_policies_indexed(db)
    docs = db.scalars(select(PolicyDocument).order_by(PolicyDocument.created_at.desc())).all()
    return [
        {
            "id": d.id,
            "title": d.title,
            "category": d.category,
            "filename": d.filename,
            "version": d.version,
            "status": d.status,
            "storage_key": d.storage_key,
            "chunk_count": len(d.chunks),
            "created_at": d.created_at,
        }
        for d in docs
    ]


@router.post("/upload")
async def upload_policy(
    file: UploadFile = File(...),
    title: str = Form(...),
    category: str = Form(default="financial_policy"),
    db: Session = Depends(get_db),
    _current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.FINANCE_MANAGER, UserRole.FINANCE_ANALYST)
    ),
):
    file_bytes = await file.read()
    res = ingest_policy_document(
        db,
        title=title.strip(),
        category=category.strip(),
        filename=file.filename or "policy.txt",
        file_bytes=file_bytes,
    )
    db.commit()
    return res


@router.get("/search")
def query_policies(
    q: str = Query(..., min_length=2),
    category: str | None = Query(default=None),
    top_k: int = Query(default=4, ge=1, le=10),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    passages = search_policies(db, query=q, category=category, top_k=top_k)
    return {"query": q, "found": len(passages) > 0, "passages": passages}
