from collections import defaultdict


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]],
    *,
    k: int = 60,
    top_k: int = 5,
) -> list[tuple[str, float]]:

    if k <= 0 or top_k <= 0:
        raise ValueError("k and top_k must be positive")

    scores: dict[str, float] = defaultdict(float)

    for ranked_list in ranked_lists:

        seen = set()

        for rank, chunk_id in enumerate(
            ranked_list, start=1
        ):
            if chunk_id in seen:
                continue

            seen.add(chunk_id)

            scores[chunk_id] += 1 / (k + rank)

    return sorted(
        scores.items(),
        key=lambda item: (-item[1], item[0]),
    )[:top_k]