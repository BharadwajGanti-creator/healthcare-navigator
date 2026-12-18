# Deployment runbook

## Runtime modes

| Mode | Env | Behaviour |
|------|-----|-----------|
| Production | `HCNAV_RUNTIME_MODE=production` | No synthetic rules; readiness fails without approved non-test policy |
| Demo/test | `non_production_test` + `HCNAV_ALLOW_TEST_FIXTURES=true` | Synthetic fixtures only — **not HSE guidance** |

## PowerShell — local (synthetic demo)

```powershell
$env:HCNAV_RUNTIME_MODE = "non_production_test"
$env:HCNAV_ALLOW_TEST_FIXTURES = "true"
$env:HCNAV_DATA_DIR = "data_verify"
hcnav-api
curl http://127.0.0.1:8000/health/live
curl http://127.0.0.1:8000/health/ready
```

## Docker

```powershell
docker build -t healthcare-navigator:local .
docker run --rm -p 8000:8000 -e HCNAV_DATA_DIR=/data healthcare-navigator:local
```

## Secrets

- `HCNAV_LLM_API_KEY` — only if `HCNAV_LLM_ENABLED=true` (optional)
- Never commit keys; mount `data/` volume with approved corpus/rules in real deployments

## Health

- `/health/live` — process up
- `/health/ready` — **503** when corpus/rules not ready (expected in empty production)

## Rollback

- Revert container image tag / redeploy previous git SHA
- Roll back active corpus pointer via `hcnav-corpus` (see corpus docs)

## Troubleshooting

| Symptom | Check |
|---------|-------|
| 503 on assess | `/health/ready`, active corpus + non-test rules |
| Safe fallback always | Gate failures in workflow JSON logs |
| LLM never used | `HCNAV_LLM_ENABLED` default false |