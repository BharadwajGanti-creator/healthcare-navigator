from app.retrieval.fts_text import build_fts_match_query, fts_index_text


def test_fts_index_includes_heading():
    text = fts_index_text(
        heading_path=["GP visit card", "Allowable expenses"], body_text="Childcare costs"
    )
    assert "Allowable expenses" in text
    assert "Childcare" in text


def test_long_query_uses_and_join():
    q = build_fts_match_query(["allowable", "expenses", "childcare"])
    assert "AND" in q
