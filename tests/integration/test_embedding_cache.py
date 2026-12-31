import os
from statistics import median
from time import perf_counter

import pytest
from app.corpus.approval import ApprovalTransitionError
from app.retrieval.embedding_cache import (
    rank_semantic_cached,
    validate_vectors,
)
from app.retrieval.semantic import rank_semantic
from tests.corpus_helpers import (
    approve_and_index_synthetic,
    ingest_synthetic_release,
)


class RecordingEncoder:

    def __init__(self):
        self.calls = []

    def encode(self, texts, **kwargs):
        self.calls.append(list(texts))

        return [
            [1.0, 0.0]
            if "childcare" in text.lower()
            else [0.0, 1.0]
            for text in texts
        ]


@pytest.fixture
def setup_cache(tmp_path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)

    model = RecordingEncoder()

    options = {
        "model": model,
        "model_revision": "synthetic-v1",
        "cache_dir": tmp_path / "embedding-cache",
    }

    return tmp_path, release_id, model, options


def test_warm_cache_reuses_document_embeddings(
    setup_cache,
):
    data_dir, release_id, model, options = setup_cache

    first = rank_semantic_cached(
        data_dir, release_id, "childcare", **options
    )

    assert len(model.calls) == 2

    second = rank_semantic_cached(
        data_dir, release_id, "childcare", **options
    )

    assert len(model.calls) == 3
    assert model.calls[-1] == ["childcare"]

    assert first == second


def test_model_revision_invalidates_cache(setup_cache):
    data_dir, release_id, model, options = setup_cache

    rank_semantic_cached(
        data_dir, release_id, "childcare", **options
    )

    options["model_revision"] = "synthetic-v2"

    rank_semantic_cached(
        data_dir, release_id, "childcare", **options
    )

    assert len(model.calls) == 4

    assert len(list(
        options["cache_dir"].glob("*.json")
    )) == 2


def test_corrupt_cache_is_rebuilt(setup_cache):
    data_dir, release_id, model, options = setup_cache

    rank_semantic_cached(
        data_dir, release_id, "childcare", **options
    )

    cache_file = next(
        options["cache_dir"].glob("*.json")
    )

    cache_file.write_text(
        "corrupted cache",
        encoding="utf-8",
    )

    rank_semantic_cached(
        data_dir, release_id, "childcare", **options
    )

    assert len(model.calls) == 4


def test_unapproved_release_cannot_be_cached(tmp_path):
    release_id = ingest_synthetic_release(tmp_path)
    model = RecordingEncoder()

    with pytest.raises(ApprovalTransitionError):
        rank_semantic_cached(
            tmp_path,
            release_id,
            "childcare",
            model=model,
            model_revision="synthetic-v1",
            cache_dir=tmp_path / "embedding-cache",
        )

    assert not model.calls

def test_corpus_revision_invalidates_cache(setup_cache):
    data_dir, release_id, model, options = setup_cache

    rank_semantic_cached(
        data_dir, release_id, "childcare", **options
    )

    new_release_id = ingest_synthetic_release(data_dir)

    assert new_release_id != release_id

    approve_and_index_synthetic(data_dir, new_release_id)

    rank_semantic_cached(
        data_dir, new_release_id, "childcare", **options
    )

    assert len(model.calls) == 4

    assert len(list(
        options["cache_dir"].glob("*.json")
    )) == 2

@pytest.mark.parametrize(
    "vectors,count",
    [
        ([], 1),
        ([[1.0, 0.0]], 2),
        ([[float("nan"), 0.0]], 1),
        ([[float("inf"), 0.0]], 1),
        ([[2.0, 0.0]], 1),
        ([[1.0, 0.0], [1.0]], 2),
    ],
)
def test_invalid_vectors_are_rejected(vectors, count):
    with pytest.raises(ValueError):
        validate_vectors(vectors, count)

@pytest.mark.skipif(
    os.getenv("RUN_EMBEDDING_BENCHMARK") != "1",
    reason="Optional local model benchmark",
)
def test_minilm_cache_benchmark(tmp_path):

    st = pytest.importorskip("sentence_transformers")

    model = st.SentenceTransformer(
        "sentence-transformers/all-MiniLM-L6-v2",
        device="cpu",
        trust_remote_code=False,
        local_files_only=True,
    )

    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)

    query = "childcare"

    # Warm up model inference before measurement.
    model.encode([query])

    baseline_times = []
    cold_times = []
    warm_times = []

    for i in range(5):

        start = perf_counter()

        baseline = rank_semantic(
            tmp_path,
            release_id,
            query,
            model=model,
            top_k=6,
        )

        baseline_times.append(
            (perf_counter() - start) * 1000
        )

        options = {
            "model": model,
            "model_revision": "minilm-local-benchmark",
            "cache_dir": tmp_path / f"cache-{i}",
            "top_k": 6,
        }

        start = perf_counter()

        cold = rank_semantic_cached(
            tmp_path, release_id, query, **options
        )

        cold_times.append(
            (perf_counter() - start) * 1000
        )

        start = perf_counter()

        warm = rank_semantic_cached(
            tmp_path, release_id, query, **options
        )

        warm_times.append(
            (perf_counter() - start) * 1000
        )

        assert [
            c.chunk_id for c, _ in baseline
        ] == [
            c.chunk_id for c, _ in cold
        ] == [
            c.chunk_id for c, _ in warm
        ]

        assert [s for _, s in baseline] == pytest.approx(
            [s for _, s in warm], abs=1e-5
        )

    print(f"\nBaseline: {median(baseline_times):.2f} ms")
    print(f"Cold cache: {median(cold_times):.2f} ms")
    print(f"Warm cache: {median(warm_times):.2f} ms")