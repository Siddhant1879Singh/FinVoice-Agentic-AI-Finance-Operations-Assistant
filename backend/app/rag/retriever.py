"""Hybrid BM25 + FAISS vector retrieval with Reciprocal Rank Fusion and reranking."""

import re
from typing import Any

from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database.models import PolicyChunk, PolicyDocument
from app.rag.embeddings import get_embedding_service
from app.rag.ingestor import ensure_default_policies_indexed
from app.rag.vector_store import get_vector_store

MIN_RELEVANCE_SCORE = 0.18


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9₹$]+", text.lower())


def search_policies(
    db: Session,
    *,
    query: str,
    category: str | None = None,
    top_k: int = 4,
    max_context_tokens: int = 900,
    index_dir: str | None = None,
) -> list[dict[str, Any]]:
    """Run hybrid BM25 + FAISS RRF retrieval followed by cross-encoder/lexical reranking."""
    ensure_default_policies_indexed(db, index_dir=index_dir)

    stmt = select(PolicyChunk).join(PolicyDocument).options(joinedload(PolicyChunk.document))
    if category:
        stmt = stmt.where(PolicyDocument.category == category)
    all_chunks = db.execute(stmt).scalars().all()
    if not all_chunks:
        return []

    chunk_by_id: dict[str, dict[str, Any]] = {}
    corpus_tokens: list[list[str]] = []
    chunk_ids_ordered: list[str] = []

    for ch in all_chunks:
        doc = ch.document
        chunk_ids_ordered.append(ch.id)
        corpus_tokens.append(_tokenize(f"{doc.title} {ch.section_title or ''} {ch.content}"))
        chunk_by_id[ch.id] = {
            "chunk_id": ch.id,
            "document_id": doc.id,
            "document_title": doc.title,
            "category": doc.category,
            "version": doc.version,
            "section_title": ch.section_title,
            "content": ch.content,
            "token_count": ch.token_count,
        }

    # 1. BM25 lexical ranking
    bm25 = BM25Okapi(corpus_tokens)
    q_tokens = _tokenize(query)
    bm25_scores = bm25.get_scores(q_tokens) if q_tokens else [0.0] * len(chunk_ids_ordered)
    bm25_ranked = sorted(
        zip(chunk_ids_ordered, bm25_scores),
        key=lambda x: x[1],
        reverse=True,
    )

    # 2. FAISS dense semantic search
    store = get_vector_store(index_dir=index_dir)
    vec_ranked = store.search(query, top_k=max(top_k * 3, 12), category=category)

    # 3. Reciprocal Rank Fusion (RRF, k=60)
    rrf_scores: dict[str, float] = {}
    for rank, (cid, raw_score) in enumerate(bm25_ranked[:15], start=1):
        if raw_score > 0:
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (60 + rank)
    for rank, (meta, raw_score) in enumerate(vec_ranked, start=1):
        cid = meta["chunk_id"]
        if cid in chunk_by_id and raw_score > 0.05:
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (60 + rank)

    if not rrf_scores:
        return []

    candidate_ids = [cid for cid, _ in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)[:10]]
    candidate_texts = [chunk_by_id[cid]["content"] for cid in candidate_ids]

    # 4. Cross-Encoder / lexical reranking
    rerank_scores = get_embedding_service().rerank(query, candidate_texts)
    combined = []
    for cid, rr_score in zip(candidate_ids, rerank_scores):
        item = dict(chunk_by_id[cid])
        blended = round(0.65 * rr_score + 0.35 * min(1.0, rrf_scores[cid] * 25.0), 4)
        item["score"] = blended
        if blended >= MIN_RELEVANCE_SCORE:
            combined.append(item)

    combined.sort(key=lambda x: x["score"], reverse=True)

    # 5. Context-window token budgeting
    selected: list[dict[str, Any]] = []
    used_tokens = 0
    for item in combined:
        t_cnt = int(item.get("token_count") or len(item["content"].split()))
        if selected and used_tokens + t_cnt > max_context_tokens:
            continue
        # Filter chunks whose content was injection-sanitized
        if "[FILTERED_DIRECTIVE]" in item["content"]:
            continue
        selected.append(
            {
                "document_id": item["document_id"],
                "document_title": item["document_title"],
                "section_title": item["section_title"],
                "content": item["content"],
                "score": item["score"],
                "version": item["version"],
            }
        )
        used_tokens += t_cnt
        if len(selected) >= top_k:
            break

    return selected
