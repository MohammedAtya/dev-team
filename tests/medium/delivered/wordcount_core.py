"""Pure word-counting core."""


def count_words(text: str) -> dict[str, int]:
    """Count whitespace-separated tokens, lowercased, in first-occurrence order."""
    counts: dict[str, int] = {}
    for token in text.split():
        key = token.lower()
        counts[key] = counts.get(key, 0) + 1
    return counts
