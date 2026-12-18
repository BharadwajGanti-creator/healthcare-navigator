# Policy-readiness checks (local) — does not approve or activate policy.
param(
  [string]$DataDir = "data_live",
  [string]$ReleaseId = ""
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "=== Ruff ==="
ruff check app tests
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== Pytest (unit + integration + synthetic golden) ==="
$env:HCNAV_ALLOW_TEST_FIXTURES = "false"
pytest -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== Synthetic golden metrics ==="
python -c "from pathlib import Path; import tempfile, json; from tests.golden.runner import run_all; r,m=run_all(Path(tempfile.mkdtemp())); print(json.dumps(m.to_dict(), indent=2))"

if (-not $ReleaseId) {
  $latest = Get-Content "$DataDir\corpus\latest_release.json" -Raw | ConvertFrom-Json
  $ReleaseId = $latest.corpus_release_id
}
Write-Host "=== Corpus review packet (pending approval) ==="
$rp = "$DataDir\corpus\releases\$ReleaseId\review_packet.md"
if (Test-Path $rp) { Write-Host "Open for review: $rp" } else { Write-Warning "Review packet not found for $ReleaseId" }

Write-Host "=== Docker (optional) ==="
docker build -t healthcare-navigator:local .
if ($LASTEXITCODE -ne 0) { Write-Warning "Docker build failed or daemon unavailable — mark NOT TESTED in release checklist" }