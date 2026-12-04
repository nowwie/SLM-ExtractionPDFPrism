from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from bank_data_oe.application.pipeline import process_historical_oe
from bank_data_oe.application.semantic_search import search_similar_items
from bank_data_oe.domain.clustering import cluster_embeddings, group_by_cluster
from bank_data_oe.infrastructure.embedding_model import get_embedding_model

router = APIRouter(prefix="/api/bank-data-oe", tags=["AI Bank Data OE"])


class OEItem(BaseModel):
    """Canonical input fields plus extra fields from the backend are accepted."""
    id: str | int | None = None
    description: str | None = None
    uraian: str | None = None
    nama_item: str | None = None
    unit: str | None = None
    satuan: str | None = None

    class Config:
        extra = "allow"


class ProcessRequest(BaseModel):
    items: list[OEItem] = Field(..., min_length=1)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    items: list[OEItem] = Field(..., min_length=1)
    top_k: int = Field(10, ge=1, le=100)
    threshold: float = Field(0.0, ge=-1.0, le=1.0)


class ClusterRequest(BaseModel):
    items: list[OEItem] = Field(..., min_length=2)
    eps: float = Field(0.18, gt=0.0, le=1.0)
    min_samples: int = Field(2, ge=2)


def _to_dicts(items: list[OEItem]) -> list[dict[str, Any]]:
    return [item.dict(exclude_none=True) for item in items]


@router.post("/process")
def process_items(request: ProcessRequest):
    """Normalize descriptions/units and produce data-quality assessments."""
    return process_historical_oe(_to_dicts(request.items))


@router.post("/search")
def search_items(request: SearchRequest):
    """Find historical OE descriptions with similar meaning."""
    try:
        items = process_historical_oe(_to_dicts(request.items))["items"]
        results = search_similar_items(
            request.query,
            items,
            top_k=request.top_k,
            threshold=request.threshold,
        )
        return {"query": request.query, "total_matches": len(results), "matches": results}
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/clusters")
def cluster_items(request: ClusterRequest):
    """Group semantically similar historical OE rows; does not merge source rows."""
    try:
        items = process_historical_oe(_to_dicts(request.items))["items"]
        texts = [
            item.get("normalized_description", "")
            for item in items
        ]
        model = get_embedding_model()
        vectors = model.encode(texts, normalize_embeddings=True).tolist()
        labels = cluster_embeddings(
            vectors, eps=request.eps, min_samples=request.min_samples
        )
        groups = group_by_cluster(items, labels)
        return {"total_items": len(items), "total_clusters": len(groups), "clusters": groups}
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
