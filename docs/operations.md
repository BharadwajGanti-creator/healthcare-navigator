# Operations targets (portfolio — not yet measured in production)

| Target | Value | Status |
|--------|-------|--------|
| P95 assess latency (synthetic local) | < 2 s | **NOT MEASURED** |
| Availability (single-instance) | 99.5% monthly | **TARGET** |
| Safe-fallback rate on gate failure | 100% | Verified in golden suite |
| Error rate (5xx) | < 1% excl. dependency outage | **TARGET** |

## Logging

- JSON lines on logger `hcnav.workflow` and `hcnav.api`
- Fields: `request_id`, `correlation_id`, `node`, `duration_ms`, `gate_failures`, `outcome_class`
- Never logged: income, prompts, API keys

## Diagnostics

Use `workflow_trace` + `timing_events` in graph state (returned only in server logs for API assessments).