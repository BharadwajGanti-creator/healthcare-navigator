# Deterministic reasoning & rule artifacts

## Three layers (do not conflate)

| Layer | Purpose | Approval |
|-------|---------|----------|
| **Corpus / evidence** | Chunk text for retrieval | `hcnav-corpus approve` — snapshots only |
| **Rule artifacts** | Numeric/policy semantics for engine | `hcnav-rules approve` — separate, explicit |
| **Reasoning engine** | Applies approved artifacts to validated inputs | No LLM; fails closed |

Corpus approval **does not** approve `ProposedRuleCandidate` financial content.

## Rule artifacts

- Model: `ApprovedRuleArtifact` / `ApprovedRuleSet` (`app/contracts/rule_artifacts.py`)
- Storage: `data/corpus/rules/{pending,approved,rejected}/`
- Integrity: `.seal.json` sidecar per approved artifact
- **TEST_ONLY** artifacts (`tests/fixtures/rules/synthetic_gp_visit_v1.json`) — not HSE policy
- Production loader rejects `test_only` unless explicitly allowed in tests

## Engine (`app/domain/gp_visit_card/engine.py`)

- Age tracks derived from `age_years` + carer claim
- Means test: `Decimal` EUR weekly, threshold = basic + dependants + allowable expenses (netted)
- Boundary (artifact): `at_or_above_threshold_likely_ineligible` — income **equal** to threshold counts as ineligible
- No live eligibility decisions without human-approved **non-test** HSE-derived artifacts

## Live eligibility disabled because

No approved HSE rate artifacts exist in this repository; only synthetic TEST fixtures are wired for automated tests.