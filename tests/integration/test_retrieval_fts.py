from pathlib import Path

from app.contracts.corpus_approval import RetrievalReasonCode
from app.contracts.evidence import AuthorityTier
from app.corpus.releases import load_chunks
from app.retrieval.eval_metrics import QueryLabel, evaluate
from app.retrieval.fts_index import build_index
from app.retrieval.service import retrieve_lexical
from tests.corpus_helpers import approve_and_index_synthetic, ingest_synthetic_release

LABELS_PATH = (
    Path(__file__).resolve().parents[1] / "fixtures" / "retrieval" / "labels_synthetic.yaml"
)


def _resolve_labels(data_dir: Path, release_id: str) -> list[QueryLabel]:
    import yaml

    chunks = load_chunks(data_dir, release_id)
    raw = yaml.safe_load(LABELS_PATH.read_text(encoding="utf-8"))
    labels: list[QueryLabel] = []
    for item in raw["queries"]:
        heading = item["heading_contains"]
        relevant = [c.chunk_id for c in chunks if any(heading in h for h in c.heading_path)]
        labels.append(QueryLabel(query=item["query"], relevant_chunk_ids=relevant))
    return labels


def test_pending_not_retrievable(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    pack = retrieve_lexical(tmp_path, query="means test", corpus_release_id=release_id)
    assert RetrievalReasonCode.RELEASE_NOT_APPROVED.value in pack.retrieval_reason_codes
    assert pack.chunks == []


def test_approved_fixture_index_and_query(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    pack = retrieve_lexical(tmp_path, query="childcare allowable", corpus_release_id=release_id)
    assert RetrievalReasonCode.OK.value in pack.retrieval_reason_codes
    assert pack.chunks
    assert all(c.authority_tier == AuthorityTier.PRIMARY for c in pack.chunks)
    assert pack.has_unknown_effective_dates


def test_empty_query_fails_closed(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    pack = retrieve_lexical(tmp_path, query="   ", corpus_release_id=release_id)
    assert RetrievalReasonCode.EMPTY_QUERY.value in pack.retrieval_reason_codes


def test_no_matches(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    pack = retrieve_lexical(tmp_path, query="zzzznonexistenttoken", corpus_release_id=release_id)
    assert RetrievalReasonCode.NO_MATCHES.value in pack.retrieval_reason_codes


def test_index_idempotent(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    path1 = build_index(tmp_path, release_id)
    path2 = build_index(tmp_path, release_id)
    assert path1 == path2


def test_provenance_fields_survive(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    pack = retrieve_lexical(tmp_path, query="GP visit", corpus_release_id=release_id, top_k=1)
    assert pack.source_content_hashes.get("test_html")
    chunk = pack.chunks[0]
    assert chunk.chunk_id
    assert chunk.source_id == "test_html"


def test_results_do_not_cross_releases(tmp_path: Path):
    release_a = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_a)
    release_b = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_b)
    pack = retrieve_lexical(tmp_path, query="childcare", corpus_release_id=release_a, top_k=5)
    assert pack.corpus_release_id == release_a
    assert all(c.corpus_release_id == release_a for c in pack.chunks)


def test_eval_metrics_reported(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    labels = _resolve_labels(tmp_path, release_id)
    assert all(label.relevant_chunk_ids for label in labels)
    import yaml

    resolved_path = tmp_path / "labels_resolved.yaml"
    resolved_path.write_text(
        yaml.safe_dump({"queries": [label.__dict__ for label in labels]}),
        encoding="utf-8",
    )
    result = evaluate(tmp_path, resolved_path, release_id=release_id, k=3)
    assert result.query_count == 3
    assert 0.0 <= result.recall_at_k <= 1.0
    assert 0.0 <= result.mrr <= 1.0
