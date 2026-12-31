import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

from app.contracts.evidence import AuthorityTier
from app.corpus.approval import require_approved_release
from app.corpus.releases import load_chunks
from app.retrieval.fts_text import fts_index_text

CACHE_VERSION = 1


def fingerprint(value):
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def validate_vectors(rows, expected_count):
    vectors = [
        [float(value) for value in row]
        for row in rows
    ]

    if len(vectors) != expected_count or not vectors:
        raise ValueError("Invalid embedding count")

    dimensions = len(vectors[0])

    if dimensions == 0:
        raise ValueError("Empty embedding")

    for vector in vectors:
        if len(vector) != dimensions:
            raise ValueError("Inconsistent dimensions")

        if not all(math.isfinite(v) for v in vector):
            raise ValueError("Non-finite embedding")

        norm = math.sqrt(sum(v * v for v in vector))

        if not math.isclose(
            norm, 1.0, rel_tol=1e-4, abs_tol=1e-4
        ):
            raise ValueError("Embedding is not normalized")

    return vectors


def read_cache(path, expected_count):
    try:
        envelope = json.loads(
            path.read_text(encoding="utf-8")
        )

        vectors = envelope["vectors"]

        if fingerprint(vectors) != envelope["checksum"]:
            return None

        return validate_vectors(
            vectors, expected_count
        )

    except (OSError, ValueError, TypeError, KeyError):
        return None


def write_cache(path, vectors):
    path.parent.mkdir(parents=True, exist_ok=True)

    envelope = {
        "vectors": vectors,
        "checksum": fingerprint(vectors),
    }

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(envelope, file, allow_nan=False)

        os.replace(temporary_path, path)

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def rank_semantic_cached(
    data_dir: Path,
    release_id: str,
    query: str,
    *,
    model,
    model_revision: str,
    cache_dir: Path,
    top_k: int = 5,
):
    if not query.strip() or top_k <= 0:
        return []

    if not model_revision.strip():
        raise ValueError("Model revision is required")

    require_approved_release(data_dir, release_id)

    chunks = [
        chunk
        for chunk in load_chunks(data_dir, release_id)
        if chunk.authority_tier == AuthorityTier.PRIMARY
    ]

    if not chunks:
        return []

    texts = [
        fts_index_text(
            heading_path=chunk.heading_path,
            body_text=chunk.text,
        )
        for chunk in chunks
    ]

    identity = {
        "version": CACHE_VERSION,
        "release_id": release_id,
        "model_revision": model_revision,
        "normalized": True,
        "documents": [
            [chunk.chunk_id, text]
            for chunk, text in zip(
                chunks, texts, strict=True
            )
        ],
    }

    cache_path = (
        cache_dir / f"{fingerprint(identity)}.json"
    )

    vectors = read_cache(cache_path, len(chunks))

    if vectors is None:
        vectors = validate_vectors(
            model.encode(
                texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
            ),
            len(chunks),
        )

        write_cache(cache_path, vectors)

    query_vector = validate_vectors(
        model.encode(
            [query],
            normalize_embeddings=True,
            convert_to_numpy=True,
        ),
        1,
    )[0]

    if len(query_vector) != len(vectors[0]):
        raise ValueError(
            "Query and document dimensions differ"
        )

    results = [
        (
            chunk,
            sum(
                q * d
                for q, d in zip(
                    query_vector,
                    vector,
                    strict=True,
                )
            ),
        )
        for chunk, vector in zip(
            chunks, vectors, strict=True
        )
    ]

    return sorted(
        results,
        key=lambda item: item[1],
        reverse=True,
    )[:top_k]