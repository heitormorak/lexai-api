"""Split legal documents into overlapping chunks for RAG indexing."""
from __future__ import annotations
import re
from dataclasses import dataclass


@dataclass
class Chunk:
    content: str
    title: str
    law: str
    section: str
    source_url: str


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def chunk_document(
    content: str,
    title: str,
    law: str,
    section: str,
    source_url: str,
    chunk_size: int = 512,
    overlap: int = 64,
) -> list[Chunk]:
    """
    Splits content into overlapping token-approximate chunks.
    Uses word-level splitting so chunks stay semantically coherent.
    """
    content = _clean(content)
    words = content.split()

    if len(words) <= chunk_size:
        return [Chunk(content=content, title=title, law=law, section=section, source_url=source_url)]

    chunks: list[Chunk] = []
    start = 0
    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunk_text = " ".join(words[start:end])
        chunks.append(Chunk(content=chunk_text, title=title, law=law, section=section, source_url=source_url))
        if end == len(words):
            break
        start += chunk_size - overlap

    return chunks
