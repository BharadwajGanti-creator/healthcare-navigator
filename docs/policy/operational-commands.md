# Operational commands (PowerShell)

Repository root assumed. **No auto-approval.**

## Fetch official evidence (not approval)

```powershell
python -m app.ingestion.cli --live-fetch --data-dir data_live --registry app/ingestion/sources.yaml
# Review:
notepad data_live\corpus\releases\<RELEASE_ID>\review_packet.md
```

## Corpus human review

```powershell
hcnav-corpus approve --data-dir data_live --release-id <RELEASE_ID> --reviewer-id <YOUR_ID> --confirm-approve
# Requires explicit flags; see hcnav-corpus --help
hcnav-corpus activate --data-dir data_live --release-id <RELEASE_ID> --confirm-activate
hcnav-retrieve --data-dir data_live --query "means test"
```

## Proposed rule artifact (pending)

```powershell
# Edit docs/policy/proposed/gp_visit_card_PROPOSED_TEMPLATE.json → copy to pending via hcnav-rules
hcnav-rules submit-pending --data-dir data_live --artifact-path <filled.json>
hcnav-rules approve --artifact-id <ID> --reviewer-id <YOUR_ID> --confirm-approve
# Production artifacts require production review flag per CLI
```

## Local validation

```powershell
.\scripts\validate-policy-readiness.ps1 -DataDir data_live
```

## Synthetic demo only (not HSE guidance)

```powershell
$env:HCNAV_RUNTIME_MODE = "non_production_test"
$env:HCNAV_ALLOW_TEST_FIXTURES = "true"
pytest -q tests/golden
```

## Container (when Docker daemon running)

```powershell
docker build -t healthcare-navigator:local .
docker run --rm -p 8000:8000 healthcare-navigator:local
curl http://127.0.0.1:8000/health/live
```