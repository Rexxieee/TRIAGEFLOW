"""Markdown and plain-text chunking with paragraph preservation and word overlap."""

from __future__ import annotations

import re
from dataclasses import dataclass

_PARAGRAPH_SPLIT_RE = re.compile(r"\n[ \t]*\n+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True, slots=True)
class _Segment:
    """Atomic text segment used internally during chunk assembly."""

    text: str
    word_count: int
    new_paragraph: bool


def _word_count(text: str) -> int:
    return len(text.split())


def _split_long_text(text: str, max_words: int, starts_paragraph: bool) -> list[_Segment]:
    """Split a paragraph exceeding `max_words` along lines, sentences, or words."""
    if _word_count(text) <= max_words:
        return [_Segment(text=text, word_count=_word_count(text), new_paragraph=starts_paragraph)]

    # First try splitting by single line breaks (useful for Markdown lists/headings).
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    units: list[str] = []
    for line in lines:
        if _word_count(line) <= max_words:
            units.append(line)
        else:
            # Split long lines by sentence boundaries.
            sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(line) if s.strip()]
            for sentence in sentences:
                words = sentence.split()
                if len(words) <= max_words:
                    units.append(sentence)
                else:
                    # Fallback for unbroken word sequences without sentence punctuation.
                    for start in range(0, len(words), max_words):
                        units.append(" ".join(words[start : start + max_words]))

    segments: list[_Segment] = []
    for idx, unit in enumerate(units):
        segments.append(
            _Segment(
                text=unit,
                word_count=_word_count(unit),
                new_paragraph=starts_paragraph if idx == 0 else False,
            )
        )
    return segments


def _join_segments(segments: list[_Segment]) -> str:
    """Join segments using double newlines for paragraph breaks and spaces otherwise."""
    if not segments:
        return ""
    parts = [segments[0].text]
    for seg in segments[1:]:
        separator = "\n\n" if seg.new_paragraph else " "
        parts.append(separator + seg.text)
    return "".join(parts)


def _build_overlap_segments(segments: list[_Segment], overlap_words: int) -> list[_Segment]:
    """Extract the trailing `overlap_words` from `segments`, preserving paragraph breaks."""
    if overlap_words <= 0 or not segments:
        return []

    collected: list[_Segment] = []
    total_words = 0

    for seg in reversed(segments):
        if total_words >= overlap_words:
            break
        remaining = overlap_words - total_words
        if seg.word_count <= remaining:
            collected.append(seg)
            total_words += seg.word_count
        else:
            tail_words = seg.text.split()[-remaining:]
            collected.append(
                _Segment(
                    text=" ".join(tail_words),
                    word_count=len(tail_words),
                    new_paragraph=True,
                )
            )
            total_words += len(tail_words)

    collected.reverse()
    if collected:
        first = collected[0]
        collected[0] = _Segment(
            text=first.text,
            word_count=first.word_count,
            new_paragraph=True,
        )
    return collected


def chunk_text(
    text: str,
    chunk_size: int = 500,
    chunk_overlap: int = 80,
) -> list[str]:
    """Split Markdown or plain text into word-bounded overlapping chunks.

    Preserves paragraph boundaries whenever possible while enforcing a target maximum
    of `chunk_size` words per chunk and `chunk_overlap` trailing words carried into
    each subsequent chunk.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and strictly less than chunk_size.")
    if not text or not text.strip():
        raise ValueError("Input text cannot be empty.")

    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    paragraphs = [p.strip() for p in _PARAGRAPH_SPLIT_RE.split(normalized) if p.strip()]
    if not paragraphs:
        raise ValueError("Input text cannot be empty.")

    # Short documents fit cleanly into a single chunk without modification.
    if sum(_word_count(p) for p in paragraphs) <= chunk_size:
        return ["\n\n".join(paragraphs)]

    # Cap individual segment size at `chunk_size - chunk_overlap` so every segment can
    # always fit alongside a full overlap prefix without deadlocking or losing overlap.
    max_segment_words = chunk_size - chunk_overlap
    segments: list[_Segment] = []
    for paragraph in paragraphs:
        segments.extend(_split_long_text(paragraph, max_words=max_segment_words, starts_paragraph=True))

    chunks: list[str] = []
    current_segments: list[_Segment] = []
    current_words = 0
    has_new_content = False

    for seg in segments:
        if current_segments and current_words + seg.word_count > chunk_size:
            chunks.append(_join_segments(current_segments))
            overlap_segments = _build_overlap_segments(current_segments, chunk_overlap)
            current_segments = list(overlap_segments)
            current_words = sum(item.word_count for item in current_segments)
            has_new_content = False

            # Defensive guard: ensure `seg` always fits after overlap.
            while current_segments and current_words + seg.word_count > chunk_size:
                removed = current_segments.pop(0)
                current_words -= removed.word_count

        current_segments.append(seg)
        current_words += seg.word_count
        has_new_content = True

    if current_segments and has_new_content:
        chunks.append(_join_segments(current_segments))

    return chunks


class DocumentChunker:
    """Configurable chunker service wrapping `chunk_text`."""

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 80) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be greater than 0.")
        if chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and strictly less than chunk_size.")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk(self, text: str) -> list[str]:
        """Split input text into overlapping chunks."""
        return chunk_text(
            text,
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
        )
