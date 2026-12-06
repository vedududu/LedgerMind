"""Turn text into embeddings: lists of 384 numbers that capture its meaning (model: bge-small-en-v1.5)."""

from functools import cache

MODEL_NAME = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@cache
def get_model():
    """Load the model once (a few seconds), then reuse it."""
    from sentence_transformers import SentenceTransformer  # slow import, so only when really needed
    return SentenceTransformer(MODEL_NAME)


def embed_texts(texts):
    """Turn a list of texts into a list of embeddings (384 numbers each, length 1)."""
    return get_model().encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()


def embed_query(question):
    """Turn one question into an embedding, with the prefix this model expects for questions."""
    return embed_texts([QUERY_PREFIX + question])[0]