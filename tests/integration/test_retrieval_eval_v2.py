from pathlib import Path

import yaml
from app.corpus.releases import load_chunks
from app.retrieval.eval_metrics import QueryLabel, evaluate
from tests.corpus_helpers import approve_and_index_synthetic, ingest_synthetic_release

LABELS_V2 = Path(__file__).resolve().parents[1] / "fixtures" / "retrieval" / "labels_eval_v2.yaml"


def resolve_labels_v2(data_dir, release_id) -> list[QueryLabel]:
    chunks = load_chunks(data_dir, release_id)
    raw = yaml.safe_load(LABELS_V2.read_text(encoding="utf-8"))
    labels: list[QueryLabel] = []
    for item in raw["queries"]:
        if item.get("negative"):
            labels.append(QueryLabel(query=item["query"], relevant_chunk_ids=[], negative=True))
            continue
        phrase = item["text_phrase"]
        relevant = [c.chunk_id for c in chunks if phrase.lower() in c.text.lower()]
        labels.append(QueryLabel(query=item["query"], relevant_chunk_ids=relevant, negative=False))
    return labels


def test_eval_v2_metrics(tmp_path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    labels = resolve_labels_v2(tmp_path, release_id)
    resolved = tmp_path / "labels_v2_resolved.yaml"
    resolved.write_text(
        yaml.safe_dump({"queries": [label.__dict__ for label in labels]}),
        encoding="utf-8",
    )
    result = evaluate(tmp_path, resolved, release_id=release_id, k=3)
    assert result.query_count == 7
    assert result.recall_at_k >= 0.5
