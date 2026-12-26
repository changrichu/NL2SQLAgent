"""Chinese-aware tokenization for keyword retrieval.

Uses jieba when installed; otherwise falls back to ASCII word splitting plus
Chinese character bigrams, which is enough for substring scoring against
field descriptions and metric names.
"""
from __future__ import annotations

import re
from typing import List, Set

try:  # optional dependency, listed in core deps but never hard-required
    import jieba

    jieba.setLogLevel(60)
    _HAS_JIEBA = True
except Exception:  # pragma: no cover
    jieba = None  # type: ignore
    _HAS_JIEBA = False

_CJK = re.compile(r"[一-鿿]+")
_ASCII_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9_]*")


def tokenize(text: str) -> List[str]:
    """Split text into scoring tokens (lowercased, deduplicated, order kept)."""
    if not text:
        return []
    tokens: List[str] = []
    seen: Set[str] = set()

    def _add(tok: str) -> None:
        tok = tok.strip().lower()
        if tok and tok not in seen:
            seen.add(tok)
            tokens.append(tok)

    for word in _ASCII_WORD.findall(text):
        _add(word)
        for part in word.split("_"):
            _add(part)

    for chunk in _CJK.findall(text):
        if _HAS_JIEBA:
            for tok in jieba.cut(chunk):
                _add(tok)
        # Bigrams always: they make substring scoring robust even when
        # jieba segments differently from the indexed description.
        for i in range(len(chunk) - 1):
            _add(chunk[i : i + 2])
        if len(chunk) == 1:
            _add(chunk)
    return tokens
