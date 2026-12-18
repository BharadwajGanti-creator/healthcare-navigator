# Document ingestion

Scheduled workflow (not per-request). Downloads or reads **primary HSE** GP Visit Card sources, extracts text, chunks evidence, and publishes a **pending** corpus release for human review.

## Source registry

`app/ingestion/sources.yaml` — allowlisted hosts:

- `www2.hse.ie`
- `assets.hse.ie`
- `www2.healthservice.hse.ie`

Each entry has `url_verified_at` when confirmed reachable (last audit: **2026-12-17**).

## PowerShell

```powershell
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Registry validation only (no writes, no network)
python -m app.ingestion.cli --dry-run

# Fixture pipeline (CI-safe; no network)
python -m app.ingestion.cli --fixture-dir tests\fixtures\ingestion --data-dir data

# Live HSE fetch (allowlist + HTTPS only)
python -m app.ingestion.cli --live-fetch --data-dir data
```

Entry point: `hcnav-ingest` (same flags).

## Published layout

Under `data/corpus/` (gitignored):

```
corpus/
  latest_release.json
  releases/<corpus_release_id>/
    manifest.json          # release approval: pending
    snapshots.json
    chunks.jsonl           # StoredEvidenceChunkRecord lines
    review_packet.json     # human review bundle
    review_packet.md
    blobs/<source_id>.bin
```

**No `IngestedRuleSet` is written.** Proposed rule candidates are stubs (`ProposedRuleCandidate`) with `approval: pending` only.

## Operational limits

| Control | Default |
|---------|---------|
| Max download size | 10 MB |
| Timeout | 30 s |
| Max redirects | 3 |
| Scheme | HTTPS only |
| Redirect targets | Must stay on allowlisted hosts |
| DNS | Private/reserved IPs rejected |

Parse warnings/errors are recorded in `review_packet.json` — not silently dropped.

## Human approval

Operator reviews `review_packet.md`, verifies excerpts against HSE primary sources, then (future tooling) sets release approval to `approved`. Until then, reasoning gates fail `RULE_ARTIFACT_NOT_APPROVED`.

## Verification

```powershell
ruff check app tests examples
pytest -q
python -m app.ingestion.cli --dry-run
python -m app.ingestion.cli --fixture-dir tests\fixtures\ingestion --data-dir data
```