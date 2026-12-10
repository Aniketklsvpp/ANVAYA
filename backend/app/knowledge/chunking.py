"""Semantic paragraph- and heading-aware chunking for hospital knowledge documents."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from uuid import UUID, uuid5

_ANVAYA_CHUNK_NAMESPACE = UUID("8b7d4e1f-9a24-4e3f-8b91-42c3e6759a01")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_PAGE_MARKER_RE = re.compile(r"^(?:---\s*Page\s+(\d+)\s*---|\[Page\s+(\d+)\])$", re.IGNORECASE)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।॥])\s+")


@dataclass(frozen=True)
class ChunkCandidate:
    """Single deterministic chunk produced from an ingested document."""

    chunk_id: UUID
    chunk_index: int
    content: str
    content_sha256: str
    section_heading: str | None
    page_number: int | None
    token_count: int
    document_version: int


def stable_chunk_id(document_id: UUID, version: int, chunk_index: int, content_sha256: str) -> UUID:
    """Compute a deterministic UUIDv5 bound to document ID, version, index, and content hash."""
    return uuid5(_ANVAYA_CHUNK_NAMESPACE, f"{document_id}:v{version}:c{chunk_index}:{content_sha256}")


def compute_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_document_text(text: str) -> str:
    """Normalize line endings and whitespace without discarding paragraph or heading breaks."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in cleaned.split("\n")]
    normalized = "\n".join(lines).strip()
    return re.sub(r"\n{3,}", "\n\n", normalized)


def _split_oversized_paragraph(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(paragraph) if s.strip()]
    pieces: list[str] = []
    buf: list[str] = []
    buf_len = 0
    for sentence in sentences:
        if len(sentence) > max_chars:
            if buf:
                pieces.append(" ".join(buf))
                buf = []
                buf_len = 0
            words = sentence.split()
            word_buf: list[str] = []
            w_len = 0
            for word in words:
                added = len(word) + (1 if word_buf else 0)
                if word_buf and w_len + added > max_chars:
                    pieces.append(" ".join(word_buf))
                    word_buf = [word]
                    w_len = len(word)
                else:
                    word_buf.append(word)
                    w_len += added
            if word_buf:
                pieces.append(" ".join(word_buf))
            continue

        added = len(sentence) + (1 if buf else 0)
        if buf and buf_len + added > max_chars:
            pieces.append(" ".join(buf))
            buf = [sentence]
            buf_len = len(sentence)
        else:
            buf.append(sentence)
            buf_len += added
    if buf:
        pieces.append(" ".join(buf))
    return pieces


def _overlap_tail(text: str, overlap_chars: int) -> str:
    if overlap_chars <= 0 or not text:
        return ""
    if len(text) <= overlap_chars:
        return text
    snippet = text[-overlap_chars:]
    first_space = snippet.find(" ")
    if 0 < first_space < len(snippet) - 1:
        snippet = snippet[first_space + 1 :]
    return snippet.strip()


def chunk_document_text(
    *,
    document_id: UUID,
    version: int,
    title: str,
    text: str,
    chunk_size_chars: int = 700,
    chunk_overlap_chars: int = 120,
) -> list[ChunkCandidate]:
    """Split normalized document text into semantic heading- and paragraph-bounded chunks."""
    if chunk_size_chars < 80:
        raise ValueError("chunk_size_chars must be at least 80 characters.")
    if chunk_overlap_chars < 0 or chunk_overlap_chars >= chunk_size_chars:
        raise ValueError("chunk_overlap_chars must be non-negative and smaller than chunk_size_chars.")

    normalized = normalize_document_text(text)
    if not normalized:
        return []

    pages = normalized.split("\f")
    segments: list[tuple[str | None, int | None, str]] = []
    current_heading: str | None = title.strip() or None

    for page_idx, page_body in enumerate(pages, start=1):
        detected_page: int | None = page_idx if len(pages) > 1 else None
        raw_blocks = [b.strip() for b in page_body.split("\n\n") if b.strip()]
        for block in raw_blocks:
            block_lines = block.splitlines()
            page_match = _PAGE_MARKER_RE.match(block_lines[0].strip()) if len(block_lines) == 1 else None
            if page_match:
                num = page_match.group(1) or page_match.group(2)
                if num:
                    detected_page = int(num)
                continue

            heading_match = _HEADING_RE.match(block_lines[0].strip())
            if heading_match:
                current_heading = heading_match.group(2).strip()[:255]
                rest = "\n".join(block_lines[1:]).strip()
                if not rest:
                    continue
                for piece in _split_oversized_paragraph(rest, chunk_size_chars):
                    segments.append((current_heading, detected_page, piece))
            else:
                for piece in _split_oversized_paragraph(block, chunk_size_chars):
                    segments.append((current_heading, detected_page, piece))

    if not segments:
        segments = [(current_heading, None, normalized[:chunk_size_chars])]

    chunks: list[ChunkCandidate] = []
    seen_hashes: set[str] = set()
    buf: list[str] = []
    buf_heading: str | None = segments[0][0]
    buf_page: int | None = segments[0][1]
    buf_len = 0

    def _flush() -> None:
        nonlocal buf, buf_len
        if not buf:
            return
        body = "\n\n".join(buf).strip()
        if not body:
            buf = []
            buf_len = 0
            return
        digest = compute_sha256(f"{buf_heading or ''}\n{body}")
        if digest not in seen_hashes:
            seen_hashes.add(digest)
            idx = len(chunks)
            chunks.append(
                ChunkCandidate(
                    chunk_id=stable_chunk_id(document_id, version, idx, digest),
                    chunk_index=idx,
                    content=body,
                    content_sha256=digest,
                    section_heading=buf_heading,
                    page_number=buf_page,
                    token_count=len(body.split()),
                    document_version=version,
                )
            )
        tail = _overlap_tail(body, chunk_overlap_chars)
        buf = [tail] if tail else []
        buf_len = len(tail)

    for seg_heading, seg_page, seg_text in segments:
        heading_changed = buf and seg_heading != buf_heading
        if heading_changed or (buf and buf_len + len(seg_text) + 2 > chunk_size_chars):
            _flush()
            if heading_changed:
                # Never carry overlap across distinct semantic headings
                buf = []
                buf_len = 0
        buf_heading = seg_heading
        buf_page = seg_page
        buf.append(seg_text)
        buf_len += len(seg_text) + (2 if len(buf) > 1 else 0)

    _flush()
    return chunks
