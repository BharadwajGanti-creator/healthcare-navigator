# HealthCare Navigator — Architecture

**Document status:** Ingestion, corpus/rules approval, retrieval, deterministic engine, LangGraph workflow, and FastAPI API implemented  
**Last updated:** 2026-12-17  

---

## 1. Repository audit (verified vs planned)

### 1.1 Verified implementation

| Item | Status |
|------|--------|
| `pyproject.toml` + editable install | **Present** |
| `app/contracts/` Pydantic v2 models | **Present** |
| `app/domain/` determinism (age track, completeness, gates) | **Present** |
| `app/llm/protocol.py` | **Present** (interface only) |
| Unit tests + GitHub Actions CI | **Present** |
| `examples/hello_world_graph.py` | **Present** (explicit `main`, no import side effects) |
| LangGraph production workflow (`app/graph/`) | **Implemented** (deterministic; citation stub, no LLM) |
| FastAPI API (`app/main.py`) | **Implemented** |
| HSE ingestion + FTS retrieval + rule approval + engine | **Implemented** (synthetic test fixtures only in repo) |
| Live LLM calls | **Not implemented** (explicit stub for citations) |

### 1.2 Production blockers

- No human-approved **live HSE** rule artifacts in-repo (`test_only` synthetic rules only).  
- Many fixture snapshots lack reliable `effective_from` → `unknown_effective_dates` / gate failures.  
- Citation layer is a **deterministic stub**, not an LLM narrative.  
- Production config (`HCNAV_ALLOW_TEST_FIXTURES=false`) rejects `test_only` rules even if approved.

### 1.3 Request workflow (compiled LangGraph)

```mermaid
flowchart TD
  START([START]) --> prepare[prepare_input]
  prepare -->|TO_CLARIFY| clarify[clarify_response]
  prepare -->|TO_REASON| retrieve[retrieve_evidence]
  clarify --> END1([END])
  retrieve --> load_rules[load_rules]
  load_rules -->|infrastructure_ok=false| fallback[fallback_response]
  load_rules -->|ok| reason[deterministic_reason]
  reason --> pre[evaluate_prerequisite_gates]
  pre -->|prerequisites failed| fallback
  pre -->|ok| bind[bind_citations]
  bind --> narr[evaluate_narrative_gates]
  narr -->|gates failed| fallback
  narr -->|ok| explain[generate_explanation]
  explain -->|verified| END2([END])
  explain -->|LLM/verify fail| fallback
  fallback --> END3([END])
```

Ingestion (`hcnav-ingest`) runs **outside** this graph on a schedule or via CLI.

### 1.4 LangGraph serde warning

Importing/compiling `StateGraph` loads LangGraph's `JsonPlusSerializer`, which emits a **pending deprecation** about default `allowed_objects` (observed under langgraph 0.4.x). There is no stable public compile-time override in this pin; `app/graph/builder.py` documents and filters the warning in-process. Upstream fix: pass explicit `allowed_objects` when LangGraph exposes it on `compile()`.

### 1.5 Runtime modes and LLM boundary

| Setting | Purpose |
|---------|---------|
| `HCNAV_RUNTIME_MODE=production` | Default; rejects `test_only` rules regardless of other flags |
| `HCNAV_RUNTIME_MODE=non_production_test` + `HCNAV_ALLOW_TEST_FIXTURES=true` | Isolated synthetic corpus/rules for tests/demo |
| `HCNAV_LLM_ENABLED=true` | Opt-in external explanation after all narrative gates pass |
| `HCNAV_LLM_INCLUDE_FINANCIAL_AMOUNTS=false` | Default; prompts omit net income/threshold values |

---

## 2. Architectural goals

- **Single logical service** (FastAPI + compiled LangGraph) suitable for a portfolio deployment.  
- **Scheduled document ingestion** builds a **trusted corpus**; **per-request graph** retrieves evidence and reasons.  
- **Deterministic** numeric means-test where rules and inputs are complete; **LLM** for normalization, mapping user narrative to fields, synthesis with citation binding, and ambiguity summarization.  
- **Safe fallback** terminal path for low confidence, stale corpus, errors, or contradictions.

---

## 3. System context

```mermaid
flowchart TB
    subgraph external [External]
        User[User / Client]
        HSE[HSE official sites + PDFs]
        LLM[LLM provider API]
    end

    subgraph system [HealthCare Navigator]
        API[FastAPI API layer]
        Graph[LangGraph orchestrator]
        IngWorker[Ingestion worker / job]
        Corpus[(Corpus store)]
        Index[(Search index)]
    end

    User --> API
    API --> Graph
    Graph --> Index
    Graph --> LLM
    IngWorker --> HSE
    IngWorker --> Corpus
    IngWorker --> Index
    Graph --> Corpus
```

**Assumption:** Corpus + index may be filesystem + sqlite/sqlite-vec or embedded vector store for v1; avoid multi-service sprawl until traffic requires it.

---

## 4. Component taxonomy (v1)

Three **logical responsibilities** — not three autonomous loops.

| Kind | Component | Role |
|------|-----------|------|
| **Scheduled workflow** | Ingestion job (`IngestionJobRequest` → snapshots + rule artifacts) | Fetch, normalize, version; human approval gate |
| **Agent (LLM, future)** | Citation / explanation node | Grounded narrative via `LLMClient` when `evidence_gates.narrative_permitted` |
| **Agent (LLM, optional future)** | Messy table extraction assist | Only at ingestion; numbers require approved artifact |
| **Deterministic service** | `derive_rule_track`, `missing_fields_for_assessment`, `evaluate_evidence_gates` | Per request |
| **Deterministic service** | GP Visit Card calculator (future) | Means-test arithmetic from approved `IngestedRuleSet` |
| **Deterministic service** | Retrieval / FTS (future) | Allowlisted primary chunks only |
| **Graph orchestrator (future)** | LangGraph `GraphState` workflow | Routes clarify / cite / fallback — no back-edge to `START` |
| **Deterministic handler** | Fallback + clarification nodes | Templates and `missing_fields`; no definitive eligibility without gates |

**v1 approved defaults:** stateless requests; HSE primary authority; secondary corroboration only; human-approved rule artifacts; no `user_notes`; SQLite FTS5 first; provider-independent `LLMClient`; responses are **indicative** (`likely_*`), never definitive HSE decisions.

### 4.1 LLM vs deterministic matrix

| Operation | Deterministic | LLM | Rationale |
|-----------|---------------|-----|-----------|
| HTTP validation | ✓ (Pydantic) | | Fail fast, reproducible |
| Domain allowlist enforcement | ✓ | | Security boundary |
| HTML/PDF fetch & hash | ✓ | | Reproducibility |
| Table/rate extraction from HTML | ✓ preferred | Assist if layout messy | Numbers must trace to source hash |
| Chunking / heading detection | ✓ | Optional | Prefer rules-based for PDFs |
| User field validation (ranges, enums) | ✓ | | GDPR-minimal |
| Map free-text notes → structured fields | | ✓ | Optional v1; guard with schema |
| Retrieve relevant chunks | ✓ (BM25/vector) | | With metadata filters |
| Means-test arithmetic | ✓ | | Must match ingested rates |
| Rule track selection (auto vs means) | ✓ with retrieved flags | Edge cases | Age/carer flags largely discrete |
| Contradiction detection | ✓ (hash, version, key tuple compare) | Summarize conflict | |
| Evidence gates | ✓ (`EvidenceReasonCode` set) | | See §6 |
| Natural language explanation | | ✓ | Grounded on structured outcome only |
| Citation attachment | ✓ (id lookup) | | LLM must not invent URIs |

**Trade-off:** Using LLM for arithmetic is **explicitly rejected** for v1; LLM may only **narrate** deterministic results.

---

## 5. Document ingestion, provenance, freshness

### 5.1 Pipeline (scheduled)

```mermaid
flowchart LR
    S[Source registry] --> F[Fetcher]
    F --> P[Parser normaliser]
    P --> C[Chunker]
    P --> E[Rule extractor]
    C --> V[Version record]
    E --> V
    V --> I[Index writer]
    V --> D[(Corpus artifacts)]
```

**Source registry (config):** canonical URL, content type, priority, `authority_tier` (`primary` | `secondary`).

### 5.2 Provenance record (per snapshot)

- `source_id`, `canonical_url`, `fetched_at`, `content_sha256`  
- `parser_version`, `effective_from` (if parseable from doc)  
- `authority_tier`  
- Optional: `etag`, `last_modified` from HTTP  

### 5.3 Versioning model

- **Snapshot:** immutable blob addressed by hash.  
- **Corpus release:** labeled `release_id` (e.g. `2025-12-16T03:00:00Z`) grouping snapshots.  
- Per-request graph pins `corpus_release_id` in state for reproducible audits.

### 5.4 Retrieval

- Query = structured user case + rule track keywords (deterministic template).  
- Filters: `authority_tier=primary`, `scheme=gp_visit_card`, active `release_id`.  
- Returns `EvidenceChunk` list with stable `chunk_id`.

### 5.5 Freshness and effectiveness

| Signal | Action |
|--------|--------|
| Latest primary snapshot age > `MAX_AGE_DAYS` (default **14**) | `corpus_status=stale`; `CORPUS_STALE` gate fails |
| `assessment_date` before `effective_from` (rules or primary source) | `SOURCE_NOT_EFFECTIVE_FOR_ASSESSMENT` |
| Unapproved rule artifact | `RULE_ARTIFACT_NOT_APPROVED` |
| Fetch failed for primary source | `degraded`; narrative gates fail |
| Secondary contradicts primary on same key | `CONTRADICTORY_EVIDENCE` |

### 5.6 Ambiguity handling

- **Incomplete user inputs:** do not call LLM for “guess”; return missing field list.  
- **Incomplete rule extraction:** reasoning agent sets confidence low → fallback.  
- **Ambiguous source wording:** confidence low → fallback; citation agent may still cite the ambiguous passage with careful wording.  
- **Never** merge Citizens Information numbers into primary rule tables without primary confirmation.

---

## 6. Per-request LangGraph workflow

### 6.1 State overview

See [contracts.md](./contracts.md) for `GraphState` fields. Key signals:

- `evidence_gates: EvidenceGateResult`  
- `routing_decision: RoutingDecision`  
- `errors: list[WorkflowError]`

### 6.2 Evidence gate model

Gates measure whether **indicative narrative with citations** is permitted — not “how eligible” the user is. Implemented in `app/domain/gates.py` with `EvidenceReasonCode`.

`evidence_gates.narrative_permitted` is true only when all codes in `NARRATIVE_REQUIRED_GATES` are in `passed_codes` (see `app/contracts/common.py`).

**HTTP boundary:** Pydantic structural failures return **422** at the API layer (never enter the graph). Valid-but-incomplete inputs route to **clarification** with `missing_fields` (200).

### 6.3 Graph diagram

```mermaid
flowchart TD
    START([START]) --> validate[validate_input]
    validate -->|structural invalid| api422[[HTTP 422 outside graph]]
    validate -->|ok| retrieve[retrieve_evidence]
    retrieve -->|retrieval_fail| fallback
    retrieve -->|ok| freshness{corpus fresh?}
    freshness -->|no| fallback
    freshness -->|yes| reason[eligibility_reasoning]
    reason -->|contradiction| fallback
    reason -->|missing_fields| clarify[request_clarification]
    clarify --> END1([END])
    reason --> route{narrative_permitted?}
    route -->|no| fallback
    route -->|yes| cite[citation_explanation]
    cite -->|llm_fail| fallback
    cite --> END2([END])
    fallback --> END3([END])
```

**Clarification node:** returns structured `missing_fields` without running citation LLM (deterministic messages).

**Fallback node:** deterministic templates; includes HSE eligibility calculator URL (from source registry links, not hallucinated).

### 6.4 Conditional routing table

| Condition | Next node | Terminal outcome |
|-----------|-----------|------------------|
| Pydantic validation error | **HTTP 422** (API middleware) | `ApiErrorResponse` |
| Retrieval empty / error | `fallback_response` | `cannot_assess` |
| `corpus_status != fresh` | `fallback_response` | `unclear` + stale notice |
| `contradictory_evidence` | `fallback_response` | `unclear` |
| `missing_required_fields` | `request_clarification` | `cannot_assess` + prompts |
| `not evidence_gates.narrative_permitted` | `fallback_response` | `unclear` |
| `narrative_permitted` | `citation_explanation` | `likely_*` + citations |
| Citation/LLM error after gates passed | `fallback_response` | `unclear` (structured outcome preserved, narrative degraded) |

### 6.5 Safe termination

- Every path reaches `END`; no back-edges to `START`.  
- Graph **compile** with `interrupt_before` none for v1; optional human-in-loop later.  
- Idempotent API: `request_id` deduplication optional v2.

---

## 7. Component structure (target layout)

```
healthcare-navigator/
  app/
    main.py                 # FastAPI factory
    api/routes/eligibility.py
    graph/
      builder.py
      nodes/
        validate.py
        retrieve.py
        reason.py
        cite.py
        fallback.py
        clarify.py
    ingestion/
      pipeline.py
      sources.yaml
    domain/
      gp_visit_card/        # deterministic calculator interfaces
    retrieval/
      index.py
    contracts/              # Pydantic models (shared)
  tests/
  docs/
  scripts/run_ingestion.py
```

**Example:** `examples/hello_world_graph.py` (optional `[examples]` extra).

---

## 8. Privacy and security architecture

See [requirements.md](./requirements.md) NFR-2xx; summary:

| Topic | Control |
|-------|---------|
| Sensitive data | Income, household, health-related flags — treat as **special category risk**; minimize fields in v1 |
| Secrets | LLM API keys via env; never logged |
| Prompt injection | System prompt isolation; user narrative in delimited block; **no tool** that fetches arbitrary URLs |
| Retrieval trust | Allowlist domains; `authority_tier` in index; reject user-supplied URLs in retrieval |
| Logging | Structured logs with redaction filter; no full payload at INFO |
| Retention | Configurable TTL for request store; default deny persistence of PPS |
| Transport | TLS termination at reverse proxy |

---

## 9. Observability and operations (portfolio scale)

| Concern | Approach |
|---------|----------|
| Metrics | Request count, latency histogram, outcome class, gate failure codes, fallback rate, ingestion success |
| Tracing | OpenTelemetry optional; minimum: `request_id` across nodes |
| Timeouts | Per-node budgets (validate 1s, retrieve 3s, reason 2s, LLM cite 10s) |
| Retries | Fetch ingestion: exponential backoff; LLM: 1 retry on 429/5xx then fallback |
| Cost | Token usage per request logged; daily cap alert |
| CI/CD | GitHub Actions: lint, unit tests, contract tests, optional offline golden |
| Deploy | Single container (API + shared volume for index); ingestion as scheduled workflow |

---

## 10. Unresolved engineering decisions

| # | Decision | Options | Recommendation |
|---|----------|---------|----------------|
| UD-01 | LLM provider & model | OpenAI / Azure / local | Defer; abstract `LLMClient` interface |
| UD-02 | Vector index beyond FTS5 | sqlite-vec, etc. | **SQLite FTS5 first** (approved v1) |
| UD-03 | Persist request bodies | None / encrypted sqlite | **None** (approved v1) |
| UD-04 | Rule table extraction | Manual approval vs auto | **Human-approved** artifacts (approved v1) |
| UD-05 | Parity test source | HSE calculator vs fixtures | Deferred to golden batch |
| UD-06 | Free-text user input | — | **Excluded** in v1 |
| UD-07 | Corpus `MAX_AGE_DAYS` | 7 / 14 / 30 | **14** (default in gates) |
| UD-08 | Citizens Information | — | **Secondary corroboration only** |
| UD-10 | Dependency installer on Windows | uv vs pip | `pip install -e ".[dev]"` documented in README |

---

## 11. Milestone completion checklist

- [x] Repository audit documented (§1)  
- [x] Context diagram and ingestion pipeline (§3, §5)  
- [x] Three-agent responsibilities and LLM/deterministic split (§4)  
- [x] Workflow routing and confidence model (§6)  
- [x] Security and ops summary (§8–9)  
- [x] Unresolved decisions logged (§10)  
- [x] Cross-links to requirements, contracts, testing, implementation plan  

---

## 12. Related documents

- [requirements.md](./requirements.md)  
- [contracts.md](./contracts.md)  
- [testing-strategy.md](./testing-strategy.md)  
- [implementation-plan.md](./implementation-plan.md)  