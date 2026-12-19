"""Embeddings. Local by default (no API key); swap here for a hosted model in a deployment."""

from functools import lru_cache

from backend.config import get_settings

DIM = 384


@lru_cache
def _model():
    from fastembed import TextEmbedding  # imported lazily: loading the model takes a few seconds
    return TextEmbedding(get_settings().embed_model)


def embed(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in _model().embed(texts)]


def embed_query(text: str) -> list[float]:
    return next(iter(_model().query_embed(text))).tolist()
