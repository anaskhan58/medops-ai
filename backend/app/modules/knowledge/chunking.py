"""Structure-aware chunking for markdown policy documents.

Strategy (deliberately simple and explainable):
1. Split on `## ` section headings - sections are self-contained topics in these
   documents, so they are natural retrieval units and need no overlap.
2. A section longer than `max_words` is split greedily at paragraph boundaries,
   and a single over-long paragraph at sentence boundaries.
3. Each chunk keeps its "Document title — Section" heading, which is prepended to
   the text that gets embedded (a contextual header helps short chunks retrieve).

Bump CHUNKER_VERSION whenever this logic changes: it is part of each document's
content hash, so changed chunking forces a re-index.
"""

import re
from dataclasses import dataclass

CHUNKER_VERSION = "1"
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    index: int
    heading: str
    text: str

    def embedding_text(self) -> str:
        return f"{self.heading}\n{self.text}"


def extract_title(markdown: str, fallback: str) -> str:
    for line in markdown.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def _word_count(text: str) -> int:
    return len(text.split())


def _split_long(paragraph: str, max_words: int) -> list[str]:
    """Split one paragraph into pieces of <= max_words at sentence boundaries."""
    pieces, current = [], ""
    for sentence in _SENTENCE.split(paragraph):
        candidate = f"{current} {sentence}".strip()
        if current and _word_count(candidate) > max_words:
            pieces.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def _pack(paragraphs: list[str], max_words: int) -> list[str]:
    """Greedily pack paragraphs into chunks of <= max_words."""
    units = [
        p
        for para in paragraphs
        for p in (_split_long(para, max_words) if _word_count(para) > max_words else [para])
    ]
    chunks, current = [], ""
    for unit in units:
        candidate = f"{current}\n\n{unit}".strip()
        if current and _word_count(candidate) > max_words:
            chunks.append(current)
            current = unit
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def chunk_markdown(markdown: str, title: str, max_words: int = 120) -> list[Chunk]:
    sections: list[tuple[str, list[str]]] = []
    heading, paragraphs, buffer = "Overview", [], []

    def flush_paragraph() -> None:
        if buffer:
            paragraphs.append(" ".join(buffer).strip())
            buffer.clear()

    for raw in markdown.splitlines():
        line = raw.strip()
        if line.startswith("# "):  # document title, not content
            continue
        if line.startswith(">"):  # disclaimer / notes: keep out of retrievable text
            continue
        if line.startswith("## "):
            flush_paragraph()
            if paragraphs:
                sections.append((heading, paragraphs))
            heading, paragraphs = line[3:].strip(), []
            continue
        if not line:
            flush_paragraph()
            continue
        buffer.append(line)
    flush_paragraph()
    if paragraphs:
        sections.append((heading, paragraphs))

    chunks: list[Chunk] = []
    for section_heading, section_paragraphs in sections:
        for text in _pack(section_paragraphs, max_words):
            chunks.append(
                Chunk(index=len(chunks), heading=f"{title} — {section_heading}", text=text)
            )
    return chunks
