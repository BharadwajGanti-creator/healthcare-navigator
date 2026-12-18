# Golden / LLM metrics — denominator audit

## Synthetic golden (`tests/golden/runner.py`)

| Metric | Numerator | Denominator | Observed behaviour |
|--------|-----------|-------------|-------------------|
| `scenario_pass_rate` | passed scenarios | total scenarios | **Valid** — exercised on every run |
| `fallback_correctness_rate` | correct fallbacks | scenarios with `expect.fallback: true` | **Valid** when fallback expected |
| `unsupported_claim_rate` | `unsupported_claim_failures` | total scenarios | **Misleading today** — numerator always **0** (LLM not invoked in graph golden path) |
| `citation_validity_rate` | `citation_valid` | `citation_checked` | **Not evaluated** in synthetic golden — denominator **0** → reports `null` (fixed; previously defaulted to 1.0) |
| `llm_substantive_claims_evaluated` | — | `citation_checked` | **0** in synthetic suite |

## LLM verification (unit tests only)

Adversarial tests in `tests/unit/test_llm_adversarial.py` evaluate `verify_explanation` claim grounding offline. Counts:

- **Supported / unsupported claims:** per `VerificationResult.claims_supported` / `claims_unsupported` (not aggregated in golden runner).

## Limitation statement

Synthetic golden pass rate **does not** measure HSE policy accuracy. Live golden (`tests/golden_live/`) is **blocked** until human sign-off (D8).