from typing import Any

from bank_data_oe.infrastructure.embedding_model import get_embedding_model


def search_similar_items(
    query: str,
    items: list[dict[str, Any]],
    *,
    top_k: int = 10,
    threshold: float = 0.0,
) -> list[dict[str, Any]]:
    if not query or not query.strip():
        raise ValueError("Query pencarian tidak boleh kosong.")
    if not items:
        return []

    descriptions = [
        str(item.get("normalized_description") or item.get("description")
            or item.get("uraian") or item.get("nama_item") or "")
        for item in items
    ]
    model = get_embedding_model()
    vectors = model.encode(
        [query, *descriptions],
        normalize_embeddings=True,
        convert_to_numpy=True,
    )
    query_vector = vectors[0]
    scores = vectors[1:] @ query_vector

    ranked = sorted(
        zip(items, scores.tolist()),
        key=lambda pair: pair[1],
        reverse=True,
    )
    results = []
    for item, score in ranked[:max(1, top_k)]:
        if score < threshold:
            continue
        results.append({
            "similarity": round(float(score), 4),
            "item": item,
        })
    return results
