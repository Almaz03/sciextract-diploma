"""Module 2: Text chunking for LLM processing."""

from dataclasses import dataclass

from .config import Config


@dataclass
class Chunk:
    text: str
    section: str
    index: int
    total: int


def chunk_text(text: str, section: str, config: Config) -> list[Chunk]:
    """Split text into chunks respecting paragraph boundaries.

    Args:
        text: Input text to chunk.
        section: Name of the source section.
        config: Pipeline configuration.

    Returns:
        List of Chunk objects.
    """
    if not text.strip():
        return []

    # Approximate token count (1 token ≈ 4 chars for English)
    approx_tokens = len(text) / 4
    if approx_tokens <= config.chunk_size:
        return [Chunk(text=text, section=section, index=0, total=1)]

    paragraphs = text.split("\n\n")
    chunks = []
    current_chunk = []
    current_length = 0
    overlap_chars = config.chunk_overlap * 4  # approx chars for overlap

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        para_length = len(para) / 4  # approx tokens

        if current_length + para_length > config.chunk_size and current_chunk:
            # Finalize current chunk
            chunk_text_str = "\n\n".join(current_chunk)
            chunks.append(chunk_text_str)

            # Start new chunk with overlap from previous
            overlap_text = chunk_text_str[-overlap_chars:] if overlap_chars > 0 else ""
            current_chunk = [overlap_text, para] if overlap_text else [para]
            current_length = len(overlap_text) / 4 + para_length
        else:
            current_chunk.append(para)
            current_length += para_length

    # Don't forget the last chunk
    if current_chunk:
        chunks.append("\n\n".join(current_chunk))

    total = len(chunks)
    return [
        Chunk(text=c, section=section, index=i, total=total)
        for i, c in enumerate(chunks)
    ]


def chunk_document_sections(
    sections: list, config: Config
) -> list[Chunk]:
    """Chunk all sections of a document, respecting priority order.

    Args:
        sections: List of Section objects from pdf_parser.
        config: Pipeline configuration.

    Returns:
        List of Chunk objects ordered by section priority.
    """
    # Sort sections by priority (highest first)
    priorities = config.section_priorities
    sorted_sections = sorted(
        sections,
        key=lambda s: priorities.get(s.name.lower(), 0),
        reverse=True,
    )

    all_chunks = []
    for section in sorted_sections:
        section_chunks = chunk_text(section.text, section.name, config)
        all_chunks.extend(section_chunks)

    return all_chunks
