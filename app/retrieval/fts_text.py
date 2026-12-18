"""FTS indexing helpers — heading context included in lexical index text."""

from __future__ import annotations


def fts_index_text(*, heading_path: list[str], body_text: str) -> str:
    """
    Index heading breadcrumbs with body so queries like 'allowable expenses childcare'
    match chunks whose headings carry section semantics.
    """
    heading = " ".join(heading_path)
    if heading and body_text:
        return f"{heading}\n{body_text}"
    return heading or body_text


def build_fts_match_query(tokens: list[str]) -> str:
    """
    FTS5 MATCH string: prefer conjunctive terms; quote hyphenated pairs when present.
    """
    if not tokens:
        return ""
    if len(tokens) <= 2:
        return " ".join(tokens)
    # Relax AND for longer queries: require each token appears (FTS5 prefix OR groups)
    # Use AND with quoted bigrams when two consecutive tokens are both significant.
    return " AND ".join(tokens)
