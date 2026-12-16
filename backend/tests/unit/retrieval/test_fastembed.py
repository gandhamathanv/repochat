import pytest

from app.retrieval.embedders.fastembed import (
    EmbeddingDimensionError,
    FastEmbedEmbedder,
    declared_dim,
)


def test_declared_dim_known_model() -> None:
    assert declared_dim("jinaai/jina-embeddings-v2-base-code") == 768


def test_declared_dim_unknown_model_is_none() -> None:
    assert declared_dim("nobody/not-a-model") is None


def test_embedder_empty_documents_does_not_load_model() -> None:
    embedder = FastEmbedEmbedder("nobody/not-a-model", "/nonexistent", 768, 4)
    assert embedder.embed_documents([]) == []
    assert embedder.dim == 768


def test_dimension_error_message_names_both_dims() -> None:
    assert "384" in str(EmbeddingDimensionError("m", 384, 768))


@pytest.mark.eval
def test_real_model_embeds_query_with_configured_dim(tmp_path: object) -> None:
    embedder = FastEmbedEmbedder("jinaai/jina-embeddings-v2-base-code", str(tmp_path), 768, 4)
    assert len(embedder.embed_query("def add(a, b): return a + b")) == 768


class _RecordingModel:
    def __init__(self) -> None:
        self.passages: list[str] = []
        self.queries: list[str] = []

    def passage_embed(self, texts: list[str], batch_size: int) -> list[list[float]]:
        self.passages.extend(texts)
        return [[0.0] * 4 for _ in texts]

    def query_embed(self, text: str) -> list[list[float]]:
        self.queries.append(text)
        return [[0.0] * 4]


def test_embedder_truncates_inputs_to_max_chars() -> None:
    embedder = FastEmbedEmbedder("m", "/nonexistent", 4, 2, max_chars=5)
    model = _RecordingModel()
    embedder._model = model  # type: ignore[assignment]

    embedder.embed_documents(["abcdefgh", "xy"])
    embedder.embed_query("123456789")

    assert model.passages == ["abcde", "xy"]
    assert model.queries == ["12345"]
