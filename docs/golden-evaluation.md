# Golden evaluation (synthetic fixtures only)

**Label:** `SYNTHETIC-TEST-GOLDEN-NOT-HSE-POLICY` — not HSE accuracy.

## Suite

- Versioned scenarios: `tests/golden/scenarios_v1.yaml` (10 cases)
- Runner: `tests/golden/runner.py`
- Pytest gate: `tests/golden/test_golden_evaluation.py`

## Metrics (measured in CI/local pytest)

Denominators are explicit in `EvaluationMetrics.to_dict()`:

| Metric | Definition |
|--------|------------|
| `scenario_pass_rate` | passed / total scenarios |
| `fallback_correctness_rate` | correct fallbacks / scenarios expecting fallback |
| `unsupported_claim_rate` | LLM verification failures / total (stub path = 0) |
| `citation_validity_rate` | valid citations / `citation_checked` — **null** when no LLM claims evaluated (synthetic path) |
| `llm_substantive_claims_evaluated` | count of claims checked in golden runner (0 today) |

## Failure analysis (last run)

| Scenario | Root cause | Status |
|----------|------------|--------|
| G01–G10 | — | Pass when `pytest tests/golden` green |

Re-run after changes; do not treat synthetic pass rates as real-world HSE accuracy.

## Metamorphic checks

`test_metamorphic_income_monotonicity` — synthetic €300 boundary: `299.99` eligible, `300.00` ineligible.