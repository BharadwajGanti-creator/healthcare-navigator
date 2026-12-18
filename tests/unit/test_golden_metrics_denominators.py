from tests.golden.runner import EvaluationMetrics


def test_citation_validity_rate_null_when_no_llm_claims_checked():
    m = EvaluationMetrics(
        total=10,
        passed=10,
        failed=0,
        scenario_pass_rate=1.0,
        fallback_correct=4,
        fallback_expected=4,
        citation_valid=0,
        citation_checked=0,
    )
    d = m.to_dict()
    assert d["citation_validity_rate"] is None
    assert d["llm_substantive_claims_evaluated"] == 0