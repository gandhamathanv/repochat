"""Local ONNX embeddings via fastembed (no torch, no API cost).

The model is loaded lazily on first use (thread-safe) from ``settings.model_cache_dir``; the
declared dimension is checked against ``settings.embedding_dim`` when the embedder is built,
so a model/DB mismatch fails at startup, not mid-ingest. jina-embeddings-v2-base-code needs no
query/passage prefixes, but we still call ``query_embed``/``passage_embed`` so models that do
(e.g. BGE, E5) work by config change alone."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import TYPE_CHECKING

from fastembed import TextEmbedding

from app.retrieval.interfaces import Embedder, Vector, embedders

if TYPE_CHECKING:
    from app.container import Container


class EmbeddingDimensionError(ValueError):
    def __init__(self, model: str, model_dim: int, configured: int) -> None:
        super().__init__(
            f"embedding model {model!r} produces {model_dim}-dim vectors but EMBEDDING_DIM="
            f"{configured}; change EMBEDDING_DIM (and recreate the database) or the model"
        )


def declared_dim(model_name: str) -> int | None:
    """Dimension fastembed advertises for ``model_name`` (None for unknown/custom models)."""
    for desc in TextEmbedding.list_supported_models():
        if str(desc.get("model", "")).lower() == model_name.lower():
            dim = desc.get("dim")
            return int(dim) if dim is not None else None
    return None


class FastEmbedEmbedder:
    def __init__(
        self, model_name: str, cache_dir: str, dim: int, batch_size: int, max_chars: int = 2000
    ) -> None:
        self._max_chars = max_chars
        self._model_name = model_name
        self._cache_dir = cache_dir
        self._dim = dim
        self._batch_size = batch_size
        self._model: TextEmbedding | None = None
        self._lock = threading.Lock()

    @property
    def dim(self) -> int:
        return self._dim

    def _get_model(self) -> TextEmbedding:
        with self._lock:
            if self._model is None:
                self._model = TextEmbedding(model_name=self._model_name, cache_dir=self._cache_dir)
            return self._model

    def _check(self, vector: Vector) -> Vector:
        if len(vector) != self._dim:
            raise EmbeddingDimensionError(self._model_name, len(vector), self._dim)
        return vector

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        if not texts:
            return []
        model = self._get_model()
        inputs = [t[: self._max_chars] for t in texts]
        vectors = model.passage_embed(inputs, batch_size=self._batch_size)
        return [self._check([float(x) for x in v]) for v in vectors]

    def embed_query(self, text: str) -> Vector:
        model = self._get_model()
        vector = next(iter(model.query_embed(text[: self._max_chars])))
        return self._check([float(x) for x in vector])


@embedders.register("fastembed")
def build(container: Container) -> Embedder:
    s = container.settings
    model_dim = declared_dim(s.embedding_model)
    if model_dim is not None and model_dim != s.embedding_dim:
        raise EmbeddingDimensionError(s.embedding_model, model_dim, s.embedding_dim)
    return FastEmbedEmbedder(
        s.embedding_model,
        s.model_cache_dir,
        s.embedding_dim,
        s.embedding_batch_size,
        s.embedding_max_chars,
    )
