# Live-policy golden evaluation (separate from synthetic)

**Not approved. Not run in CI by default.**

Purpose: after human-approved HSE rule artifacts exist, hold **source-backed** scenarios with expected outcomes traced to `evidence_chunk_id` and `content_sha256`.

## Status

| File | Purpose |
|------|---------|
| `scenarios_live_v0.yaml` | Template scenarios — expectations marked `PENDING_HUMAN_SIGNOFF` |

Do not copy synthetic thresholds from `tests/fixtures/rules/synthetic_gp_visit_v1.json`.

## When to enable

1. Corpus + rules approved (`test_only: false`)
2. Independent reviewer fills expected outcomes
3. Add opt-in pytest marker `@pytest.mark.live_policy` (not enabled until D8 in `docs/policy/human-review-decisions.md`)