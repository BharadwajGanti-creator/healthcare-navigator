# HealthCare Navigator — Pydantic Contracts

**Document status:** Implemented in `app/contracts/` (foundation batch)  
**Target stack:** Python 3.12, Pydantic v2  
**Last updated:** 2026-12-16  

Live HSE numeric rates are **not** embedded here. They arrive via human-approved `IngestedRuleSet` artifacts versioned by `corpus_release_id`.

Implementation reference: import from `app.contracts` or submodules.

---

## 1. Monetary semantics

- **Unit:** EUR (`MONEY_UNIT` in `app/contracts/money.py`)
- **Cadence:** weekly (`MONEY_CADENCE`)
- **Type:** `Decimal` only — no `float` on money fields (`MoneyEURWeekly`)
- **Rounding:** `quantize_weekly_eur` uses **ROUND_HALF_UP** to 2 decimal places before comparison
- **Comparison:** `compare_weekly_eur(left, right)` quantizes both operands then compares
- **Allowable expenses:** `net_allowable_expense_weekly(amount, government_allowance)` — applicant-paid portion only

---

## 2. Structural HTTP 422 vs domain clarification

| Layer | Mechanism | HTTP |
|-------|-----------|------|
| Structural | Pydantic `EligibilityRequest` — types, ranges, duplicate categories, allowance ≤ amount | **422** + `ApiErrorResponse` |
| Domain completeness | `missing_fields_for_assessment()` in `app/domain/completeness.py` | **200** (future API) with `outcome_class=cannot_assess`, `missing_fields` |

Means-test fields (`marital_living`, `income`) are **optional** on the request model so incomplete but structurally valid payloads do not raise 422.

---

## 3. Age tracks (derived)

No `age_under_8` / `age_70_or_over` boolean flags. Use `derive_rule_track(age_years, receives_carers_benefit_or_allowance=...)` (`app/domain/age_track.py`).

| Condition | `RuleTrack` |
|-----------|-------------|
| `receives_carers_benefit_or_allowance` | `automatic_carer` (takes precedence) |
| `age_years < 8` | `automatic_age_under_8` |
| `age_years >= 70` | `automatic_age_70_or_over` |
| `8 <= age_years <= 69` | `means_test_8_to_69` |

v1: **no `user_notes`** field.

---

## 4. Evidence gates (replaces confidence scores)

`EvidenceGateResult` (`passed_codes`, `failed_codes`) with `EvidenceReasonCode` enum — **no numeric confidence**.

`narrative_permitted` requires all codes in `NARRATIVE_REQUIRED_GATES`, plus either `source_effective_dates_verified` (and no `source_not_effective_for_assessment` failure) or an isolated `synthetic_isolated_effective_date_waiver` when synthetic fixtures explicitly permit unknown corpus effective dates (see `app/contracts/common.py`).

Evaluation helper: `evaluate_evidence_gates()` in `app/domain/gates.py`.

---

## 5. Provenance and approval

`SourceSnapshot` and `IngestedRuleSet` carry:

- `effective_from` (date)
- `approval: ApprovalRecord` (`pending` | `approved` | `rejected`)
- `fetched_at` / content hash (snapshots)

Primary snapshots may be `pending` at ingestion time; gates fail `rule_artifact_not_approved` until human approval.

`EvidencePack` includes `assessment_date`, `corpus_status` (`fresh` | `stale` | `degraded`), and `oldest_primary_effective_from`.

Secondary sources: `AuthorityTier.SECONDARY`, `secondary_corroboration_source_ids` on snapshots — **corroboration only**, not authority for rates.

---

## 6. Core models (summary)

| Model | Module |
|-------|--------|
| `EligibilityRequest`, `EligibilityRequestEnvelope` | `request.py` |
| `EvidencePack`, `SourceSnapshot`, `IngestedRuleSet` | `evidence.py` |
| `ReasoningOutcome`, `Citation` | `reasoning.py` |
| `EligibilityResponse`, `FallbackResponse`, `ApiErrorResponse` | `response.py` |
| `GraphState`, `RoutingDecision` | `graph.py` |
| `IngestionJobRequest`, `IngestionJobResult` | `ingestion.py` |
| `WorkflowError`, `OutcomeClass`, `EvidenceGateResult` | `common.py` |

### `EligibilityResponse` (HTTP 200 body)

- `evidence_gates: EvidenceGateResult` (not a legacy `confidence` float)
- `outcome_class`, `missing_fields`, `citations`, `disclaimers`
- `schema_version: "1.0.0"`

### `ApiErrorResponse` (HTTP 422)

Structural validation failures only.

---

## 7. Graph routing (planned)

Routing uses `evidence_gates.narrative_permitted` and `RoutingDecision` — see [architecture.md](./architecture.md). Production graph **not implemented** in foundation batch.

---

## 8. LLM boundary

`app/llm/protocol.py` — `ExplanationLLMClient` + `LLMExplanationOutput` (structured claims). Default stub offline; HTTP provider opt-in via `HCNAV_LLM_ENABLED`.

---

## 9. Evolution

Increment `schema_version` on breaking API changes. Golden tests will pin `corpus_release_id` fixtures (future batch).