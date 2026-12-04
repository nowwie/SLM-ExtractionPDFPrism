from collections import defaultdict
from typing import Sequence


def cluster_embeddings(
    embeddings: Sequence[Sequence[float]],
    *,
    eps: float = 0.18,
    min_samples: int = 2,
) -> list[int]:
    """Cluster vectors with cosine distance. Noise points receive cluster -1."""
    if not embeddings:
        return []
    if len(embeddings) == 1:
        return [-1]

    try:
        from sklearn.cluster import DBSCAN
    except ImportError as exc:
        raise RuntimeError(
            "scikit-learn belum terpasang. Jalankan: pip install scikit-learn"
        ) from exc

    model = DBSCAN(eps=eps, min_samples=min_samples, metric="cosine")
    return model.fit_predict(embeddings).tolist()


def group_by_cluster(items: list[dict], labels: Sequence[int]) -> list[dict]:
    groups: dict[int, list[dict]] = defaultdict(list)
    for item, label in zip(items, labels):
        groups[int(label)].append(item)
    return [
        {"cluster_id": cluster_id, "items": members, "total_items": len(members)}
        for cluster_id, members in sorted(groups.items(), key=lambda pair: pair[0])
    ]
