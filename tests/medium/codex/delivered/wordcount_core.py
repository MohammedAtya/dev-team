"""Count words using whitespace as the delimiter."""


def count_words(text: str) -> dict[str, int]:
    """Return the counts of lowercased tokens in text."""
    counts = {}
    for token in text.split():
        word = token.lower()
        counts[word] = counts.get(word, 0) + 1
    return counts
