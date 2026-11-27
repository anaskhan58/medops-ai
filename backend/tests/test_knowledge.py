"""Chunking, ingestion (idempotency, updates, removals, model changes) and vector search."""

import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.errors import BusinessRuleError
from app.llm.mock import MockLLMProvider
from app.modules.knowledge.chunking import chunk_markdown, extract_title
from app.modules.knowledge.models import KnowledgeChunk, KnowledgeDocument
from app.modules.knowledge.service import ingest_directory, search

KB = Path(get_settings().knowledge_dir)

SAMPLE = """# Sample Policy

> Synthetic disclaimer that must not be indexed.

## Hours
We open at nine.

## Parking
Park in the blue zone.
Validation at the desk.

Second paragraph about parking.
"""


# ------------------------------------------------------------------ chunking
def test_sections_become_chunks_with_context_headings():
    chunks = chunk_markdown(SAMPLE, extract_title(SAMPLE, "x"))
    assert [c.heading for c in chunks] == ["Sample Policy — Hours", "Sample Policy — Parking"]
    assert (
        chunks[1].text
        == "Park in the blue zone. Validation at the desk.\n\nSecond paragraph about parking."
    )
    assert all("disclaimer" not in c.text for c in chunks)
    assert chunks[0].embedding_text().startswith("Sample Policy — Hours\n")


def test_long_sections_split_at_sentence_boundaries():
    long_section = "# T\n\n## Big\n" + " ".join(f"Sentence number {i} is here." for i in range(60))
    chunks = chunk_markdown(long_section, "T", max_words=50)
    assert len(chunks) > 1
    assert all(len(c.text.split()) <= 50 for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert all(c.text.endswith(".") for c in chunks)  # never cut mid-sentence


def test_real_knowledge_base_chunks_are_bounded_and_deterministic():
    for path in KB.glob("*.md"):
        text = path.read_text(encoding="utf-8")
        first = chunk_markdown(text, extract_title(text, path.stem))
        assert first == chunk_markdown(text, extract_title(text, path.stem))
        assert len(first) >= 4
        assert all(len(c.text.split()) <= 120 for c in first)


# ----------------------------------------------------------------- ingestion
def test_ingest_is_idempotent(db, knowledge):
    assert len(knowledge.added) == 8
    assert knowledge.chunks_embedded == db.scalar(select(func.count(KnowledgeChunk.id)))
    again = ingest_directory(db, KB, MockLLMProvider())
    assert sorted(again.unchanged) == sorted(knowledge.added)
    assert again.chunks_embedded == 0 and not again.added and not again.updated


def test_changed_and_removed_files_are_synced(db, tmp_path):
    for path in list(KB.glob("*.md"))[:3]:
        shutil.copy(path, tmp_path / path.name)
    first = ingest_directory(db, tmp_path, MockLLMProvider())
    assert len(first.added) == 3

    edited, removed, _kept = sorted(tmp_path.glob("*.md"))
    edited.write_text(
        edited.read_text(encoding="utf-8") + "\n## New section\nBrand new rule.\n", encoding="utf-8"
    )
    removed.unlink()
    second = ingest_directory(db, tmp_path, MockLLMProvider())

    assert second.updated == [edited.stem]
    assert second.removed == [removed.stem]
    assert len(second.unchanged) == 1
    assert db.scalar(select(func.count(KnowledgeDocument.id))) == 2
    # chunks of the removed document were cascaded away
    assert (
        db.scalar(
            select(func.count(KnowledgeChunk.id))
            .join(KnowledgeDocument)
            .where(KnowledgeDocument.slug == removed.stem)
        )
        == 0
    )


def test_new_embedding_model_reembeds_everything(db, knowledge):
    class OtherSpace(MockLLMProvider):
        @property
        def embedding_model_id(self) -> str:
            return "other-model-768"

    report = ingest_directory(db, KB, OtherSpace())
    assert len(report.updated) == 8
    models = set(db.scalars(select(KnowledgeChunk.embedding_model)))
    assert models == {"other-model-768"}  # no mixed embedding spaces left behind


def test_wrong_embedding_dimension_is_rejected(db):
    with pytest.raises(BusinessRuleError, match="dimensions"):
        ingest_directory(db, KB, MockLLMProvider(dimensions=16))


def test_missing_directory_is_a_clear_error(db, tmp_path):
    with pytest.raises(BusinessRuleError, match="not found"):
        ingest_directory(db, tmp_path / "nope", MockLLMProvider())


# ------------------------------------------------------------------- search
@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Which payment methods do you accept?", "billing-and-insurance"),
        ("When are the walk-in vaccination sessions?", "vaccination-clinic-logistics"),
        ("Is parking free?", "facilities-and-contact"),
    ],
)
def test_search_ranks_the_right_document_first(db, knowledge, question, expected):
    llm = MockLLMProvider()
    hits = search(db, llm.embed([question])[0], llm.embedding_model_id, k=4)
    assert hits[0].document_slug == expected
    assert hits == sorted(hits, key=lambda h: h.score, reverse=True)
    assert all(-1.0 <= h.score <= 1.0 for h in hits)


def test_search_only_uses_the_current_embedding_space(db, knowledge):
    llm = MockLLMProvider()
    assert search(db, llm.embed(["parking"])[0], "some-other-model", k=4) == []


# ---------------------------------------------------------------------- API
def test_documents_endpoint_and_admin_only_reindex(
    client, db, knowledge, staff_headers, admin_headers
):
    docs = client.get("/api/v1/knowledge/documents", headers=staff_headers).json()
    assert len(docs) == 8 and all(d["chunk_count"] > 0 for d in docs)
    assert client.post("/api/v1/knowledge/reindex", headers=staff_headers).status_code == 403
    resp = client.post("/api/v1/knowledge/reindex", headers=admin_headers)
    assert resp.status_code == 200
    assert len(resp.json()["unchanged"]) == 8
