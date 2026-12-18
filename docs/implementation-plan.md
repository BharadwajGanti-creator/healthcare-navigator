# HealthCare Navigator — Implementation Plan

**Document status:** Living backlog  
**Last updated:** 2026-12-16  

Dependency-ordered **Cursor coding batches**. Each batch merges independently with acceptance criteria and verification.

---

## Progress

| Batch | Status |
|-------|--------|
| B1 Project skeleton | **Done** |
| B2 Contracts + domain boundaries + unit tests + CI | **Done** |
| B3 Ingestion pipeline | **Done** |
| B4 FTS + corpus approval | **Done** |
| B5 Deterministic engine + rule approval | **Done** (synthetic rules only) |
| B6 LangGraph workflow | **Done** |
| B7 FastAPI API | **Done** |
| B8 Golden evaluation (synthetic) | **Done** |
| B9 Optional LLM citation layer | **Done** (stub default + HTTP opt-in) |
| B10 → deploy | Not started |

```mermaid
flowchart LR
    B1[B1 skeleton] --> B2[B2 contracts]
    B2 --> B3[B3 ingestion]
    B3 --> B4[B4 FTS retrieval]
    B4 --> B5[B5 calculator]
    B5 --> B6[B6 LangGraph]
    B6 --> B7[B7 FastAPI]
    B5 --> B8[B8 golden tests]
    B7 --> B9[B9 deploy metrics]
    B8 --> B10[B10 LLM cite]
```

---

## Batch 1 — Project skeleton and dependencies

**Goal:** Reproducible environment and package layout.

**Deliverables:**

- `pyproject.toml` (or `requirements.txt`) pinning Python 3.12, FastAPI, Pydantic v2, LangGraph, Uvicorn, httpx, pytest, ruff  
- `app/` package init, `README.md` with dev setup  
- `examples/hello_world_graph.py` moved from root (or re-export)

**Acceptance criteria:**

- Clean venv install from manifest only  
- `ruff check` passes on `app/` and `examples/`  

**Verification:**

```bash
pip install -e ".[dev]"
ruff check .
python examples/hello_world_graph.py
```

**Depends on:** none  

---

## Batch 2 — Contracts package

**Goal:** Implement [contracts.md](./contracts.md) as `app/contracts/`.

**Deliverables:**

- All models + enums  
- `model_validator` coverage for means-test vs automatic paths  
- Export OpenAPI-compatible schemas

**Acceptance criteria:**

- Unit tests for validation cases in [testing-strategy.md](./testing-strategy.md) §3.1 pass  

**Verification:**

```bash
pytest tests/unit/test_contracts.py -q
```

**Depends on:** Batch 1  

---

## Batch 3 — Ingestion pipeline (Agent A1)

**Goal:** Scheduled fetch, normalize, chunk, snapshot metadata, optional rule extraction.

**Deliverables:**

- `app/ingestion/sources.yaml` (primary HSE URLs)  
- `scripts/run_ingestion.py`  
- `IngestionJobResult` persistence to `data/corpus/<release_id>/`  
- Allowlist enforcement  

**Acceptance criteria:**

- Running ingestion creates snapshots with `content_sha256`  
- Re-run without `force_refresh` is idempotent (hash match skip)  
- PDF + HTML parsers covered by fixture files in `tests/fixtures/sources/`  

**Verification:**

```bash
python scripts/run_ingestion.py --dry-run
pytest tests/unit/test_ingestion.py -q
```

**Depends on:** Batch 2  

**Human gate:** Review extracted `IngestedRuleSet` JSON before promoting to `tests/fixtures/corpus_release_001/` (UD-04).

---

## Batch 4 — Retrieval index

**Goal:** Load corpus release; serve `EvidencePack` with freshness and contradiction flags.

**Deliverables:**

- `app/retrieval/index.py` — FTS + optional vector  
- Contradiction detector for duplicate logical keys in rate tables  

**Acceptance criteria:**

- Retrieval eval Recall@k ≥ target on label set ([testing-strategy.md](./testing-strategy.md) §5)  
- Non-allowlisted chunk injection test fails  

**Verification:**

```bash
pytest tests/integration/test_retrieval.py -q
python -m scripts.eval_retrieval --fixture tests/fixtures/corpus_release_001
```

**Depends on:** Batch 3  

---

## Batch 5 — Deterministic GP Visit Card engine (Agent A2 core)

**Goal:** Pure functions: rule track selection, threshold computation, comparison, confidence signals.

**Deliverables:**

- `app/domain/gp_visit_card/calculator.py`  
- `app/domain/gp_visit_card/tracks.py`  
- No LLM imports  

**Acceptance criteria:**

- Golden G-01–G-05 pass with fixture rules  
- No numeric literals in calculator except zero/constants — rates read from `IngestedRuleSet`  

**Verification:**

```bash
pytest tests/unit/test_gp_visit_card_calculator.py tests/golden -q
```

**Depends on:** Batch 4  

---

## Batch 6 — LangGraph workflow

**Goal:** Wire nodes per [architecture.md](./architecture.md) §6.

**Deliverables:**

- `app/graph/builder.py` + nodes: validate, retrieve, reason, clarify, cite (stub), fallback  
- Conditional edges table implemented  
- Remove import-time invoke from hello-world example  

**Acceptance criteria:**

- Integration test: high-confidence path reaches cite stub  
- Low-confidence never invokes cite  
- No graph cycle  

**Verification:**

```bash
pytest tests/integration/test_graph_workflow.py -q
```

**Depends on:** Batch 5  

---

## Batch 7 — FastAPI surface

**Goal:** HTTP API for eligibility assessment.

**Deliverables:**

- `POST /v1/eligibility/gp-visit-card`  
- `/health/live`, `/health/ready`  
- Map `GraphState` → `EligibilityResponse`  
- Request ID middleware  

**Acceptance criteria:**

- OpenAPI docs render  
- Contract response validates against Pydantic  

**Verification:**

```bash
uvicorn app.main:app --port 8000 &
pytest tests/integration/test_api.py -q
```

**Depends on:** Batch 6  

---

## Batch 8 — Test harness and golden suite

**Goal:** Full pyramid except live LLM.

**Deliverables:**

- `tests/golden/*.yaml` per [testing-strategy.md](./testing-strategy.md)  
- Stub LLM client  
- Corpus fixtures committed  

**Acceptance criteria:**

- All golden scenarios pass in CI mode  
- Failure injection tests §4.4 pass  

**Verification:**

```bash
pytest tests/ -q --ignore=tests/nightly
```

**Depends on:** Batch 5 (parallel with 6–7 after 5 completes)  

---

## Batch 9 — CI, observability, deployment

**Goal:** Portfolio-ready ops.

**Deliverables:**

- `.github/workflows/ci.yml`  
- Structured logging with redaction  
- `Dockerfile` (single stage slim)  
- Optional `docker-compose` with volume for `data/corpus`  
- Metrics endpoint or log-based metrics doc  

**Acceptance criteria:**

- CI green on fresh clone  
- Container runs API + serves readiness based on index mount  

**Verification:**

- Push PR; confirm GitHub Actions  
- `docker build && docker run` smoke `curl /health/live`  

**Depends on:** Batch 7  

---

## Batch 10 — LLM citation layer (Agent A3)

**Goal:** Replace cite stub with grounded LLM explanation.

**Deliverables:**

- `app/llm/client.py` abstract base  
- Prompt templates with injection guards  
- Citation verifier node post-LLM  
- Token budget + timeout handling  

**Acceptance criteria:**

- Citation verification tests pass  
- On LLM failure → fallback per routing table  
- Nightly job optional for live quality  

**Verification:**

```bash
pytest tests/integration/test_citation_llm.py -q
```

**Depends on:** Batch 8  

---

## Post-v1 backlog (not ordered)

| Item | Notes |
|------|-------|
| Medical card scheme | Reuse ingestion |
| HSE calculator parity suite | TS-02 decision |
| Welsh/other locales | — |
| Request persistence encryption | UD-03 |
| Admin UI for corpus approval | UD-04 |

---

## Repository audit summary (for reviewers)

| Verified | Planned |
|----------|---------|
| 2-commit git history | 10 implementation batches |
| LangGraph hello-world spike | FastAPI, Pydantic, agents, tests, CI |
| `.gitignore` | Dependency manifest, README |

---

## Unresolved engineering decisions

See [architecture.md](./architecture.md) §10 and [testing-strategy.md](./testing-strategy.md) §12.

---

## Milestone completion checklist (implementation plan)

- [x] Batches ordered by dependency  
- [x] Acceptance criteria per batch  
- [x] Independent verification commands  
- [x] Human approval gate identified (Batch 3)  
- [x] Preserves existing hello-world until Batch 1/2  