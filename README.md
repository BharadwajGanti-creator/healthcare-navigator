# HealthCare Navigator

Ireland-focused **indicative** navigation for HSE schemes, starting with the GP Visit Card. This repository provides typed contracts, a compiled LangGraph workflow, FastAPI surface, ingestion/corpus/rules pipelines, and optional LLM explanations. It does **not** issue definitive HSE eligibility decisions and **does not** ship human-approved live HSE rate tables.

## Implemented capabilities

| Area | Status |
|------|--------|
| Ingestion + corpus approval + FTS retrieval | Implemented (synthetic fixtures in repo) |
| Rule approval + deterministic means-test engine | Implemented (`test_only` synthetic rules) |
| LangGraph assess workflow + gates | Implemented |
| FastAPI `/v1/eligibility/gp-visit-card` | Implemented |
| Golden evaluation suite (synthetic) | 10 scenarios — see below |
| LLM explanation adapter | Stub default; HTTP opt-in |
| Docker image + CI | Multi-stage, non-root |

```mermaid
flowchart LR
  API[FastAPI] --> Graph[LangGraph]
  Graph --> Retrieve[FTS retrieval]
  Graph --> Rules[Approved rules]
  Graph --> Gates[Evidence gates]
  Gates --> Explain[Stub or opt-in LLM]
  Ingest[hcnav-ingest CLI] -.-> Corpus[(Corpus)]
  Corpus --> Retrieve
```

**Last verified (local):** run `pytest -q` and `pytest -q tests/golden` — record counts in CI; not HSE accuracy metrics.

## Requirements

- Python **3.12** (Windows 11 / PowerShell supported)
- Git

## PowerShell setup

```powershell
cd healthcare-navigator
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Optional LangGraph example:

```powershell
pip install -e ".[examples]"
python examples\hello_world_graph.py
```

## Verify

```powershell
ruff check app tests examples
pytest -q
python examples\hello_world_graph.py
```

## API (local)

Production-style defaults (`HCNAV_ALLOW_TEST_FIXTURES=false`) require an active **non–test-only** approved corpus and rule set under `HCNAV_DATA_DIR` (default `data/`).

**Isolated synthetic demonstration** (tests/local demo only — not HSE policy):

```powershell
$env:HCNAV_RUNTIME_MODE = "non_production_test"
$env:HCNAV_ALLOW_TEST_FIXTURES = "true"
$env:HCNAV_DATA_DIR = "data_verify"   # after corpus + rules approved in that dir
# Optional real LLM (off by default; never required for tests):
# $env:HCNAV_LLM_ENABLED = "true"
# $env:HCNAV_LLM_PROVIDER = "http"
# $env:HCNAV_LLM_API_BASE = "https://api.openai.com/v1"
# $env:HCNAV_LLM_API_KEY = "<secret>"
hcnav-api
# or: uvicorn app.main:app --host 127.0.0.1 --port 8000
curl http://127.0.0.1:8000/health/live
curl http://127.0.0.1:8000/health/ready
```

`POST /v1/eligibility/gp-visit-card` accepts `EligibilityRequestEnvelope` (`data` + optional `client_version`). Structurally invalid JSON → **422**; valid but incomplete means-test fields → **200** with `cannot_assess`.

## Ingestion (batch B3)

```powershell
python -m app.ingestion.cli --dry-run
python -m app.ingestion.cli --fixture-dir tests\fixtures\ingestion --data-dir data
```

See [`docs/ingestion.md`](docs/ingestion.md).

## Documentation

Architecture and contracts live under [`docs/`](docs/):

- [`docs/architecture.md`](docs/architecture.md)
- [`docs/contracts.md`](docs/contracts.md)
- [`docs/requirements.md`](docs/requirements.md)
- [`docs/testing-strategy.md`](docs/testing-strategy.md)
- [`docs/implementation-plan.md`](docs/implementation-plan.md)
- [`docs/deployment-runbook.md`](docs/deployment-runbook.md)
- [`docs/release-readiness.md`](docs/release-readiness.md)
- [`docs/case-study.md`](docs/case-study.md)
- [`docs/operations.md`](docs/operations.md)
- [`docs/golden-evaluation.md`](docs/golden-evaluation.md)
- [`docs/policy/evidence-matrix.md`](docs/policy/evidence-matrix.md) (live fetch, pending approval)
- [`docs/policy/human-review-decisions.md`](docs/policy/human-review-decisions.md)
- [`docs/policy/operational-commands.md`](docs/policy/operational-commands.md)

## v1 defaults

- Stateless per-request processing (no persisted user payloads)
- HSE **primary** authority; secondary sources corroboration-only
- Human-approved rule artifacts before reasoning
- No `user_notes` / free-text claims in v1
- SQLite FTS5 retrieval (`INDEX_VERSION=2` heading-aware)
- `HCNAV_RUNTIME_MODE=non_production_test` **and** `HCNAV_ALLOW_TEST_FIXTURES=true` required for synthetic rules
- Production runtime **always** rejects `test_only` artifacts
- LLM explanations opt-in (`HCNAV_LLM_ENABLED`); financial amounts excluded from prompts by default
- Citation/explanation node is a **deterministic stub** (no live LLM)