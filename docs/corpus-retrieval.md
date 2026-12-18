# Corpus approval & FTS retrieval

## Approval architecture

| Layer | State | Purpose |
|-------|-------|---------|
| Release | `pending` → `approved` / `rejected` | Human confirms corpus fit for indexing |
| Snapshot | separate `ApprovalRecord` per source | Provenance per URL/hash |
| Rule candidates | stays `pending` on corpus approve | **Not** structured eligibility approval |
| Integrity | `integrity_seal.json` after approve | Detect tampering post-approval |
| Activation | `active_corpus.json` | Pointer for fail-closed retrieval |
| Index | `indexes/<release_id>.sqlite3` | FTS5 over **approved** primary chunks only |

Commands require explicit flags: `--confirm-approve`, `--confirm-reject`, `--confirm-activate`, `--confirm-rollback`.

## PowerShell

```powershell
# Ingest fixtures
python -m app.ingestion.cli --fixture-dir tests\fixtures\ingestion --registry tests\fixtures\ingestion\registry_test.yaml --data-dir data

# Review (read-only display)
python -m app.corpus.cli review --release-id <id> --data-dir data

# Approve synthetic/test corpus only with label
python -m app.corpus.cli approve --release-id <id> --reviewer-id you@example.com --confirm-approve --fixture-label SYNTHETIC-LOCAL-DEMO --data-dir data

python -m app.corpus.cli activate --release-id <id> --performed-by you@example.com --confirm-activate --data-dir data

python -m app.retrieval.cli index --release-id <id> --activate --data-dir data
python -m app.retrieval.cli query --query "means test" --data-dir data
```

## Retrieval

- Indexed text = **heading path + body** (`app/retrieval/fts_text.py`) so section headings participate in lexical match
- SQLite **FTS5** with `bm25(chunk_fts)` ranking
- Queries scoped to `corpus_release_id` + `authority_tier=primary`
- Returns `EvidencePack` with `retrieval_reason_codes` and `has_unknown_effective_dates`
- Fails closed without approved active release / index