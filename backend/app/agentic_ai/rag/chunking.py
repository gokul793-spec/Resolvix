"""Text chunking helpers for policy documents."""

import re


def split_text(text: str, max_chars: int = 1000, overlap: int = 160) -> list[str]:
    """Split text near sentence or paragraph boundaries with character overlap."""
    if max_chars <= 0 or overlap < 0 or overlap >= max_chars:
        raise ValueError("Require max_chars > overlap >= 0.")

    text = re.sub(r"[ \t]+", " ", text.strip())
    if not text:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            lower_bound = start + max_chars // 2
            boundaries = (
                text.rfind("\n\n", lower_bound, end),
                text.rfind(". ", lower_bound, end),
                text.rfind("? ", lower_bound, end),
                text.rfind("! ", lower_bound, end),
                text.rfind(" ", lower_bound, end),
            )
            boundary = max(boundaries)
            if boundary > start:
                end = boundary + (2 if text[boundary : boundary + 2] in {". ", "? ", "! "} else 0)

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break

        next_start = max(start + 1, end - overlap)
        whitespace = text.find(" ", next_start, end)
        start = whitespace + 1 if whitespace >= 0 else next_start

    return chunks
