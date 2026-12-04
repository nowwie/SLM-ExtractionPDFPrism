import os
from functools import lru_cache


@lru_cache(maxsize=1)
def get_embedding_model():
    """Load model only when semantic search/clustering is first requested."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers belum terpasang. "
            "Jalankan: pip install sentence-transformers"
        ) from exc

    model_name = os.getenv(
        "OE_EMBEDDING_MODEL",
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    )
    return SentenceTransformer(model_name)
