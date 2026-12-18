# Release readiness checklist (evidence-based)

Last local validation: 2026-12-17 (this workspace).

| Item | Status | Evidence |
|------|--------|----------|
| LangGraph gate order | **PASS** | `tests/unit/test_audit_gates.py`, synthetic golden |
| Production rejects `test_only` | **PASS** | `tests/unit/test_production_isolation.py` |
| Runtime mode isolation | **PASS** | `AppSettings` + tests |
| Synthetic golden 10/10 | **PASS** | `pytest tests/golden` — not HSE accuracy |
| Live HSE corpus ingested | **PASS (fetch only)** | `data_live` release `20261217T200818.701174Z-5b8ceda3`, approval **pending** |
| Live HSE corpus **approved** | **BLOCKED** | Awaiting D1 |
| Live rule artifacts **approved** | **BLOCKED** | Template only; D4 |
| Engine covers full HSE policy | **FAIL** | `docs/policy/engine-capability-gaps.md` |
| Live golden evaluation | **BLOCKED** | `tests/golden_live/` empty + `status: blocked` |
| LLM adversarial tests (offline) | **PASS** | `tests/unit/test_llm_adversarial.py` |
| Golden LLM claim denominators | **PASS (audit)** | `citation_validity_rate` null when unchecked — `test_golden_metrics_denominators.py` |
| Ruff lint | **PASS** | `ruff check app tests` (local) |
| Pytest full suite | **PASS** | **104 passed**, 1 LangGraph `LangChainPendingDeprecationWarning` |
| GitHub Actions CI | **NOT TESTED** | `gh` CLI unavailable in validation environment |
| Docker build / container smoke | **NOT TESTED** | Daemon unavailable (`dockerDesktopLinuxEngine` pipe missing) |
| Public eligibility service | **FAIL** | Out of scope; production 503 without approved rules |
| Measured production SLOs | **NOT TESTED** | Targets only in `docs/operations.md` |

See `docs/policy/human-review-decisions.md` for activation gates.