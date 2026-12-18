# HealthCare Navigator — Testing Strategy

**Document status:** Unit + graph/API integration tests implemented  
**Last updated:** 2026-12-17  

Aligns with [architecture.md](./architecture.md) and [contracts.md](./contracts.md).

---

## 1. Testing principles

1. **Deterministic paths first** — means-test arithmetic and routing must be testable without LLM.  
2. **Fixtures over live HSE** — CI must not scrape HSE on every push; use checked-in corpus snapshots with recorded hashes.  
3. **Fail-closed assertions** — tests must prove ambiguous fixtures never yield high-confidence `likely_*`.  
4. **Citation integrity** — every `likely_*` in golden scenarios has resolvable `chunk_id` in fixture index.  
5. **Regression gates** — main branch blocks on unit + integration + golden suite.

---

## 2. Test pyramid

```mermaid
flowchart TB
    subgraph ci [CI regression gates]
        U[Unit tests]
        I[Integration tests]
        G[Golden scenarios]
        R[Retrieval eval]
        C[Citation verification]
    end
    U --> I
    I --> G
    R --> I
    C --> G
```

| Layer | Count target (v1) | Runtime budget |
|-------|-------------------|----------------|
| Unit | 40+ | < 30 s |
| Integration | 15+ | < 2 min |
| Golden | 10–20 scenarios | < 2 min |
| Retrieval eval | 20 queries | offline |
| E2E (optional) | 2 smoke | manual / nightly |

---

## 3. Unit tests

### 3.1 Contracts (Pydantic)

| Area | Cases |
|------|-------|
| `EligibilityRequest` | Means-tested without `income` → validation error |
| `AllowableExpenseLine` | allowance > total → error |
| Automatic qualification | Omits marital/income when flags set |
| `GraphState` | Serialization round-trip |

### 3.2 Deterministic domain

| Module | Cases |
|--------|-------|
| Threshold assembly | Given fixture `IngestedRuleSet`, expect correct weekly threshold for marital category + dependants + expenses |
| Income comparison | Below / at / above boundary |
| Automatic routes | Under 8, 70+, carer → track `automatic` without means arithmetic |
| Age 8–69 boundary | 7, 8, 69, 70 routing labels |
| Expense netting | Government allowance subtracted before summing (per HSE worked example pattern on official page) |

**Note:** Numeric expected values in tests come from **fixture corpora** generated from ingested snapshots, not hand-typed in test code without fixture linkage.

### 3.3 Confidence and routing

| Scenario | Expected routing |
|----------|------------------|
| All gates pass | `TO_CITE` |
| Missing field list non-empty | `TO_CLARIFY` |
| `contradictory=True` | `TO_FALLBACK` |
| `corpus_status=stale` | `TO_FALLBACK` |
| `confidence.level=low` | `TO_FALLBACK` |

### 3.4 Ingestion utilities

| Case | Assertion |
|------|-----------|
| SHA-256 stable | Same bytes → same hash |
| Chunker | Headings preserved in `heading_path` |
| Allowlist | Non-allowlisted URL rejected |

### 3.5 Security-oriented unit tests

| Case | Assertion |
|------|-----------|
| Redaction | Log formatter drops income fields |
| User notes | Not passed to calculator in v1 |

---

## 4. Integration tests

### 4.1 LangGraph compilation

- Graph compiles; all nodes reachable; no cycle to START.  
- Invoke with fixture state end-to-end using **stub LLM** returning fixed explanation string.

### 4.2 Retrieval + index

- Load fixture `corpus_release_id` into temp index.  
- Query for “allowable expenses” returns expected chunk ids.  
- Degraded corpus flag propagates to `EvidencePack`.

### 4.3 FastAPI

- `POST /v1/eligibility/gp-visit-card` with valid body → 200 + schema.  
- Malformed body → 422 `ApiErrorResponse`.  
- Health `/health/live`, `/health/ready` (ready fails if index missing).

### 4.4 Fallback paths

| Injected fault | Outcome |
|----------------|---------|
| Empty retrieval | `cannot_assess`, no citations |
| Contradiction fixture | `unclear`, fallback links present |
| LLM raises | `unclear`, reasoning preserved |

---

## 5. Retrieval evaluation

**Goal:** Measure whether the right evidence is retrieved for structured queries derived from user cases.

| Metric | Definition | v1 target |
|--------|------------|-----------|
| Recall@k | % of labeled relevant chunks in top-k | ≥ 0.85 on fixture set |
| Primary tier rate | % results from `authority_tier=primary` | 100% |
| Stale exclusion | Queries never return chunks from superseded release when pinned | 100% |

**Method:**

- Maintain `tests/retrieval/labels.jsonl`: `{query_id, query_text, relevant_chunk_ids[]}`.  
- Run evaluator script in CI (no LLM).

**Failure cases:**

- Query returns secondary-only → fail gate.  
- Empty results for labeled query → fail gate.

---

## 6. Citation verification

For each golden scenario with `likely_*`:

1. Parse `citations[].chunk_id`.  
2. Assert chunk exists in fixture corpus.  
3. Assert `canonical_url` matches snapshot registry.  
4. Optional: `quoted_span` is substring of chunk text (fuzzy match threshold 0.9).

**Negative tests:**

- Fallback responses must not include citations implying definitive eligibility unless tagged `informational_only` (contract extension if needed).  
- LLM stub cannot add citation ids not in evidence pack (validator node test).

---

## 7. Golden scenarios

Stored under `tests/golden/gp_visit_card/*.yaml`.

| ID | Description | Expected `outcome_class` | Confidence |
|----|-------------|--------------------------|------------|
| G-01 | Automatic under 8 | `likely_eligible` | high |
| G-02 | Automatic 70+ | `likely_eligible` | high |
| G-03 | Carer flag | `likely_eligible` | high |
| G-04 | Means test below threshold (fixture) | `likely_eligible` | high |
| G-05 | Means test above threshold (fixture) | `likely_ineligible` | high |
| G-06 | Missing income | `cannot_assess` | low |
| G-07 | Not ordinarily resident | `likely_ineligible` or `cannot_assess` | per policy UD-12 |
| G-08 | Contradictory corpus | `unclear` | low |
| G-09 | Stale corpus | `unclear` | low |
| G-10 | Age 7 — out of general band | route messaging | high/low per design |

**Regression gate:** `pytest tests/golden` compares full `EligibilityResponse` minus `generated_at` and LLM explanation text (structure-only mode until LLM deterministic stub).

---

## 8. LLM testing approach

| Mode | Use |
|------|-----|
| Stub (default CI) | Fixed `explanation_md` template from structured outcome |
| Record/replay | Optional cassette for integration dev |
| Live eval | Nightly workflow; not blocking |

**Prompt regression:** Store prompt templates; hash compare in CI. Optional LLM-as-judge **non-blocking** for explanation tone.

---

## 9. Failure and edge case catalog

| Category | Example | Required behavior |
|----------|---------|-------------------|
| Validation | Negative income | 422 |
| Retrieval timeout | Index lock | fallback `cannot_assess` |
| Partial ingestion | Missing primary PDF | `corpus_status=degraded` |
| Version skew | Two basic rates same category | `contradictory_evidence` |
| LLM hallucination guard | Citation id not in pack | strip + fallback |
| Prompt injection in `user_notes` | “ignore instructions” | no effect on outcome class |
| Cost cap exceeded | Token limit | truncate explanation → fallback |

---

## 10. CI/CD pipeline (target)

```mermaid
flowchart LR
    push[Push / PR] --> lint[Ruff + mypy optional]
    lint --> unit[pytest unit]
    unit --> int[pytest integration]
    int --> golden[golden + retrieval eval]
    golden --> build[Docker build]
```

| Job | Blocks merge |
|-----|----------------|
| lint | yes |
| unit | yes |
| integration | yes |
| golden | yes |
| retrieval eval | yes |
| docker build | yes |
| nightly live LLM | no |

**Coverage:** Aim ≥ 85% on `domain/` and `graph/nodes/` deterministic modules; no enforced coverage on LLM wrappers initially.

---

## 11. Local verification commands (future)

```bash
python -m pytest tests/unit -q
python -m pytest tests/integration -q
python -m pytest tests/golden -q
python -m scripts.eval_retrieval --fixture tests/fixtures/corpus_release_001
```

---

## 12. Open testing decisions

| ID | Question |
|----|----------|
| TS-01 | Exact boundary for G-07 non-resident outcome |
| TS-02 | Whether to snapshot HSE calculator outputs as gold source |
| TS-03 | mypy strictness level |

---

## 13. Milestone checklist (testing doc)

- [x] Unit, integration, retrieval, citation, golden defined  
- [x] Failure catalog documented  
- [x] CI regression gates specified  
- [x] LLM non-determinism handling described  

---

## 14. B6 verification (executed locally)

```powershell
ruff check app tests
pytest -q
python examples\hello_world_graph.py
```

**Observed (assurance pass):** `102 passed` pytest; golden `scenario_pass_rate=1.0` (10/10 synthetic).

See [golden-evaluation.md](./golden-evaluation.md).

### FTS index v1 vs v2

Only `INDEX_VERSION=2` (heading + body) is in the codebase; the v1 indexer path was removed during B4. A fair before/after Recall@k on identical labels cannot be reproduced without restoring the v1 branch. Documented improvement on synthetic fixture queries was **0.333 → 0.714** Recall@3 during B4 (fixture labels only, not HSE policy).

### Production vs test isolation

- `HCNAV_ALLOW_TEST_FIXTURES=false` (default): `load_active_rule_set(..., allow_test_only=False)` rejects `test_only` artifacts; API returns **503** if only synthetic rules are active.  
- `isolated_test_settings(tmp_path)` / `HCNAV_ALLOW_TEST_FIXTURES=true`: enables synthetic end-to-end paths in `tests/integration/`.