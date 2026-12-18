from pathlib import Path
from uuid import uuid4

from app.contracts.evidence import ApprovalStatus
from app.contracts.ingestion import IngestionJobRequest
from app.contracts.ingestion_artifacts import CorpusReleaseManifest, HumanReviewPacket
from app.ingestion.pipeline import IngestionOptions, run_ingestion
from app.ingestion.storage import latest_pointer, release_dir

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ingestion"
REGISTRY = FIXTURES / "registry_test.yaml"


def _run(tmp_path: Path, **kwargs):
    job = IngestionJobRequest(job_id=uuid4(), force_refresh=kwargs.pop("force_refresh", False))
    options = IngestionOptions(
        data_dir=tmp_path,
        registry_path=REGISTRY,
        fixture_dir=FIXTURES,
        live_fetch=False,
        dry_run=kwargs.pop("dry_run", False),
    )
    return run_ingestion(job, options)


def test_dry_run_does_not_write_corpus(tmp_path: Path):
    result = _run(tmp_path, dry_run=True)
    assert result.success
    assert result.corpus_release_id == "dry-run"
    assert not latest_pointer(tmp_path).exists()


def test_fixture_pipeline_publishes_pending_release(tmp_path: Path):
    result = _run(tmp_path)
    assert result.success
    release = release_dir(tmp_path, result.corpus_release_id)
    manifest = CorpusReleaseManifest.model_validate_json((release / "manifest.json").read_text())
    assert manifest.approval.status == ApprovalStatus.PENDING
    review = (release / "review_packet.json").read_text(encoding="utf-8")
    assert "pending" in review.lower()
    assert (release / "chunks.jsonl").exists()
    assert (release / "review_packet.md").exists()


def test_idempotent_rerun_notes_unchanged_hashes(tmp_path: Path):
    first = _run(tmp_path)
    second = _run(tmp_path)
    assert first.success and second.success
    assert first.corpus_release_id != second.corpus_release_id
    review_text = (
        release_dir(tmp_path, second.corpus_release_id) / "review_packet.json"
    ).read_text()
    assert "unchanged content" in review_text


def test_no_fixture_without_live_fetch_fails_per_source(tmp_path: Path):
    job = IngestionJobRequest(job_id=uuid4())
    options = IngestionOptions(
        data_dir=tmp_path,
        registry_path=REGISTRY,
        fixture_dir=None,
        live_fetch=False,
    )
    result = run_ingestion(job, options)
    assert not result.success
    assert result.errors


def test_manifest_never_auto_approves(tmp_path: Path):
    result = _run(tmp_path)
    release = release_dir(tmp_path, result.corpus_release_id)
    packet = HumanReviewPacket.model_validate_json((release / "review_packet.json").read_text())
    assert packet.approval.status == ApprovalStatus.PENDING
    assert all(c.approval.status == ApprovalStatus.PENDING for c in packet.proposed_rule_candidates)
