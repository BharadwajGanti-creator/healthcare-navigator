# HealthCare Navigator — Requirements

**Document status:** Architecture planning (Milestone 1)  
**Scope:** GP Visit Card navigation use case (Ireland)  
**Last updated:** 2026-12-16  

This document defines functional and non-functional requirements. **Eligibility numeric thresholds and exhaustive rule lists are not duplicated here**; they must be loaded from versioned, authoritative HSE sources at ingestion time (see [architecture.md](./architecture.md)).

---

## 1. Problem statement

Residents of Ireland need to understand whether they may qualify for HSE scheme support—starting with the **GP Visit Card**—without misreading means-test mechanics, automatic qualification routes, or allowable expenses. Official guidance is spread across HSE web pages, assessment guidelines, and application materials. Users may omit fields, round figures, or describe circumstances that do not map cleanly to published rules.

The system shall provide **indicative navigation** (not a binding HSE decision) with **citations to official sources** and a **safe fallback** when evidence is insufficient or ambiguous.

---

## 2. Stakeholders and actors

| Actor | Role |
|-------|------|
| End user | Person exploring GP Visit Card eligibility for themselves or household |
| Operator / developer | Maintains ingestion, monitors quality, rotates secrets |
| HSE (external) | Publishes authoritative rules; operates formal application and decision |

---

## 3. Functional requirements (GP Visit Card)

### 3.1 User-facing capabilities

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-001 | Accept structured user circumstances needed for GP Visit Card means-test navigation (age band, residency intent, household composition, income components, selected allowable expenses, automatic-qualification flags where applicable). | Must |
| FR-002 | Determine applicable **rule track**: automatic qualification routes vs general means-tested route (age 8–69) vs out-of-scope age bands, using retrieved official text—not hard-coded assumptions in application code without source linkage. | Must |
| FR-003 | For means-tested routes, compute or reason over **net weekly income vs personal qualifying threshold** only when ingested rules and user inputs are complete enough for deterministic calculation; otherwise request missing fields or fallback. | Must |
| FR-004 | Return an **outcome class**: `likely_eligible`, `likely_ineligible`, `unclear`, or `cannot_assess`, with human-readable explanation. | Must |
| FR-005 | Attach **citations** (source URI, document version, section/chunk id, retrieved-at timestamp) for every material claim in the explanation. | Must |
| FR-006 | When confidence in rule application is low (ambiguous sources, contradictory chunks, stale corpus), route to **fallback** response: no definitive eligibility claim; links to official calculator/application; list of what is missing or conflicting. | Must |
| FR-007 | Disclose disclaimers: indicative only; not legal/medical advice; user must apply via HSE for formal decision. | Must |
| FR-008 | Support optional “explain this outcome” follow-up within same session (cite same evidence pack). | Should |
| FR-009 | List **missing information** with field-level prompts when assessment cannot proceed. | Must |
| FR-010 | Detect **contradictory evidence** across sources (e.g. guideline vs web page revision lag) and surface both with dates/versions. | Must |

### 3.2 Ingestion and knowledge (scheduled, not per-request)

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-101 | On a schedule (and on manual trigger), fetch defined **authoritative sources** only (see §5). | Must |
| FR-102 | Normalize HTML/PDF into chunked text with structural metadata (headings, effective dates where present). | Must |
| FR-103 | Record **provenance**: URL, fetch time, content hash, parser version, optional HSE “effective from” metadata. | Must |
| FR-104 | Detect **corpus freshness** against configurable max age; flag `stale` for downstream routing. | Must |
| FR-105 | Do not serve retrieved chunks from non-allowlisted domains in production retrieval. | Must |

### 3.3 API (planned)

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-201 | Expose HTTP API (FastAPI) for eligibility assessment request/response using typed contracts ([contracts.md](./contracts.md)). | Must |
| FR-202 | Health and readiness endpoints (dependency on corpus index availability). | Must |
| FR-203 | Request correlation id for tracing. | Should |

---

## 4. Non-functional requirements

### 4.1 Safety and correctness

| ID | Requirement | Target / note |
|----|-------------|----------------|
| NFR-001 | **No silent invention** of income thresholds, rates, or policy rules in LLM prompts or undifferentiated code paths. Deterministic calculation uses **ingested, versioned** rule tables extracted from official sources. | Must |
| NFR-002 | **Fail closed** on ambiguity: prefer `unclear` / fallback over confident wrong answers. | Must |
| NFR-003 | **Citation coverage:** every eligibility assertion in `likely_*` outcomes must map to ≥1 citation id in state. | Must |
| NFR-004 | **Prompt injection resistance:** user free text (if any) must not override system instructions or retrieval allowlists. | Must |

### 4.2 Performance and availability (portfolio scale)

| ID | Requirement | Target |
|----|-------------|--------|
| NFR-101 | P95 latency per assessment request (excluding cold start) | < 15 s (initial target; tune after baseline) |
| NFR-102 | Scheduled ingestion | Daily off-peak; manual re-run supported |
| NFR-103 | Concurrent users | Single small VM / container; queue depth monitoring |

### 4.3 Privacy and compliance orientation

| ID | Requirement | Note |
|----|-------------|------|
| NFR-201 | Minimize collection; no PPS number storage in v1 unless explicitly required later with DPIA | Assumption |
| NFR-202 | Encrypt secrets at rest (env/secret manager); TLS in transit | Must |
| NFR-203 | Configurable log redaction for income and household details | Must |
| NFR-204 | Data retention default for request payloads | 30 days or less (decision required) |

### 4.4 Maintainability

| ID | Requirement |
|----|-------------|
| NFR-301 | Single deployable Python service + optional worker for ingestion |
| NFR-302 | Pinned dependencies in repo (`pyproject.toml` or `requirements.txt`) |
| NFR-303 | LangGraph workflow testable without live LLM where deterministic nodes suffice |

### 4.5 Cost

| ID | Requirement |
|----|-------------|
| NFR-401 | Per-request token budget cap with graceful degradation to template fallback |
| NFR-402 | Ingestion LLM usage optional; prefer deterministic parsing for numeric tables where feasible |

---

## 5. Authoritative sources (GP Visit Card)

Rules **content** must originate from these classes of source (URLs may change; ingestion config holds canonical list):

| Source | Purpose |
|--------|---------|
| [HSE GP visit cards hub](https://www2.hse.ie/services/schemes-allowances/gp-visit-cards/gp-visit-cards/) | Scheme overview, age bands |
| [HSE GP visit card age 8–69](https://www2.hse.ie/services/schemes-allowances/gp-visit-cards/gp-visit-card-8-to-69/) | Means test description, published basic rates and dependant rates (as stated on page) |
| [HSE National Assessment Guidelines (PDF)](https://www2.healthservice.hse.ie/files/690/) | Assessment methodology, discretionary routes, definitions |
| [HSE Medical Card / GP Visit Card application form (PDF)](https://assets.hse.ie/media/documents/Medical_Card_and_GP_Visit_Card_Application_Form.pdf) | Field definitions, allowable expense categories |
| Citizens Information | **Secondary** — cross-check only; never sole authority for numeric thresholds |

**Assumption:** HSE may update web content without synchronized PDF revision. The system must surface **version skew** (FR-010) rather than merge silently.

Citizens Information explicitly notes rate changes on specific dates; ingestion should capture **page/metadata dates** where available.

---

## 6. GP Visit Card use case — user journeys

### 6.1 Happy path (means-tested, complete inputs)

```mermaid
sequenceDiagram
    participant U as User
    participant API as FastAPI
    participant G as LangGraph
    participant R as Retrieval
  participant D as Deterministic calculator

    U->>API: Submit household + income + expenses
    API->>G: EligibilityRequest
    G->>R: Fetch evidence for means test + expenses
    R-->>G: EvidencePack (versioned)
    G->>D: Apply ingested rules + user numbers
    D-->>G: ReasoningOutcome (high confidence)
    G->>G: Citation agent — bind claims
    G-->>API: FinalResponse + citations
    API-->>U: Indicative outcome + HSE links
```

### 6.2 Incomplete inputs

User submits partial data → graph returns `cannot_assess` or `unclear` with **missing_fields** list; no `likely_eligible` / `likely_ineligible`.

### 6.3 Ambiguous or stale rules

Retrieval returns conflicting chunks or corpus `stale` → **fallback node** → official calculator and application URLs; explanation describes ambiguity.

---

## 7. Out of scope (v1)

- Formal HSE application submission or OAuth to MyGovID  
- Medical Card full parity (may share ingestion pipeline later)  
- Multi-language UI (English first)  
- Guaranteed parity with HSE online eligibility calculator (goal: align; verify via golden tests against published examples when available)

---

## 8. Acceptance criteria (product-level)

1. Given complete synthetic fixtures aligned to ingested HSE rates, deterministic path returns outcome consistent with calculator logic defined in sources.  
2. Given intentionally conflicting corpus fixtures, system never returns high-confidence `likely_*` without citations.  
3. Given empty retrieval or tool failure, user receives fallback with no fabricated thresholds.  
4. All API payloads validate against [contracts.md](./contracts.md).

---

## 9. Requirements traceability

| Area | Detailed design |
|------|-----------------|
| Agents & workflow | [architecture.md](./architecture.md) |
| Types & validation | [contracts.md](./contracts.md) |
| Tests | [testing-strategy.md](./testing-strategy.md) |
| Delivery order | [implementation-plan.md](./implementation-plan.md) |