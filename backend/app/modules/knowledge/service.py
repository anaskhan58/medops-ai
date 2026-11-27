"""Knowledge-base ingestion (idempotent) and vector retrieval."""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, ServiceUnavailableError
from app.core.events import DomainEvent, event_bus
from app.core.vector import cosine_similarity, to_vector_literal
from app.llm.base import LLMProvider, LLMProviderError
from app.modules.identity.models import User
from app.modules.knowledge.chunking import CHUNKER_VERSION, chunk_markdown, extract_title
from app.modules.knowledge.models import EMBEDDING_DIM, KnowledgeChunk, KnowledgeDocument


@dataclass
class IngestReport:
    embedding_model: str
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    chunks_embedded: int = 0


def _content_hash(markdown: str) -> str:
    normalised = markdown.replace("\r\n", "\n")
    return hashlib.sha256(f"chunker:{CHUNKER_VERSION}\n{normalised}".encode()).hexdigest()


def ingest_directory(
    db: Session, directory: Path, llm: LLMProvider, actor: User | None = None
) -> IngestReport:
    """Sync the knowledge base with the markdown files in `directory`.

    Idempotent: a document is re-chunked and re-embedded only if its text, the
    chunker version or the embedding model changed. Files that disappeared are
    removed. Everything commits in one transaction.
    """
    if not directory.is_dir():
        raise BusinessRuleError(f"knowledge directory not found: {directory}")

    model_id = llm.embedding_model_id
    report = IngestReport(embedding_model=model_id)
    existing = {d.slug: d for d in db.scalars(select(KnowledgeDocument))}
    seen: set[str] = set()

    for path in sorted(directory.glob("*.md")):
        slug = path.stem
        seen.add(slug)
        markdown = path.read_text(encoding="utf-8")
        digest = _content_hash(markdown)
        doc = existing.get(slug)
        if doc and doc.content_hash == digest and doc.embedding_model == model_id:
            report.unchanged.append(slug)
            continue

        title = extract_title(markdown, fallback=slug)
        chunks = chunk_markdown(markdown, title)
        try:
            vectors = llm.embed([c.embedding_text() for c in chunks]) if chunks else []
        except LLMProviderError as exc:
            raise ServiceUnavailableError(f"embedding service unavailable: {exc}") from exc
        for vector in vectors:
            if len(vector) != EMBEDDING_DIM:
                raise BusinessRuleError(
                    f"embedding model {model_id} returns {len(vector)} dimensions; "
                    f"the database column is vector({EMBEDDING_DIM})"
                )

        if doc is None:
            doc = KnowledgeDocument(slug=slug)
            db.add(doc)
            report.added.append(slug)
        else:
            db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id))
            report.updated.append(slug)
        doc.title = title
        doc.content_hash = digest
        doc.embedding_model = model_id
        doc.chunk_count = len(chunks)
        db.flush()
        db.add_all(
            KnowledgeChunk(
                document_id=doc.id,
                chunk_index=c.index,
                heading=c.heading,
                content=c.text,
                embedding_model=model_id,
                embedding=v,
            )
            for c, v in zip(chunks, vectors, strict=True)
        )
        report.chunks_embedded += len(chunks)

    for slug, doc in existing.items():
        if slug not in seen:
            db.delete(doc)  # chunks go with it (ON DELETE CASCADE)
            report.removed.append(slug)

    db.flush()
    event_bus.publish(
        db,
        DomainEvent(
            "knowledge.reindexed",
            "knowledge_base",
            "all",
            str(actor.id) if actor else None,
            payload={
                "embedding_model": model_id,
                "added": len(report.added),
                "updated": len(report.updated),
                "removed": len(report.removed),
                "chunks_embedded": report.chunks_embedded,
            },
        ),
    )
    db.commit()
    return report


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    document_slug: str
    document_title: str
    heading: str
    content: str
    score: float  # cosine similarity, higher = more similar


def search(db: Session, query_vector: list[float], model_id: str, k: int) -> list[RetrievedChunk]:
    """Top-k chunks by cosine similarity, restricted to one embedding space.

    PostgreSQL: pgvector `<=>` (cosine distance) with ORDER BY ... LIMIT, which the
    HNSW index can serve. SQLite: exact scan in Python (fine for tests and a few
    hundred chunks; O(n·d)).
    """
    if db.get_bind().dialect.name == "postgresql":
        rows = db.execute(
            text(
                """
                SELECT c.id, d.slug, d.title, c.heading, c.content,
                       1 - (c.embedding <=> CAST(:q AS vector)) AS score
                FROM knowledge_chunks c JOIN knowledge_documents d ON d.id = c.document_id
                WHERE c.embedding_model = :model
                ORDER BY c.embedding <=> CAST(:q AS vector)
                LIMIT :k
                """
            ),
            {"q": to_vector_literal(query_vector), "model": model_id, "k": k},
        ).all()
        return [RetrievedChunk(str(r[0]), r[1], r[2], r[3], r[4], float(r[5])) for r in rows]

    rows = db.execute(
        select(KnowledgeChunk, KnowledgeDocument.slug, KnowledgeDocument.title)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(KnowledgeChunk.embedding_model == model_id)
    ).all()
    scored = [
        RetrievedChunk(
            str(chunk.id),
            slug,
            title,
            chunk.heading,
            chunk.content,
            cosine_similarity(query_vector, chunk.embedding),
        )
        for chunk, slug, title in rows
    ]
    scored.sort(key=lambda r: r.score, reverse=True)
    return scored[:k]


def list_documents(db: Session) -> list[KnowledgeDocument]:
    return list(db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.title)))
