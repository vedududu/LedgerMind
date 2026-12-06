"""The policy search index: ChromaDB (search by meaning) + BM25 (search by keywords).

Build it:  python -m src.docs_agent.index
"""

import re
import time
from functools import cache
from pathlib import Path

import chromadb
from chromadb.errors import NotFoundError
from rank_bm25 import BM25Okapi

from src.docs_agent.chunker import load_chunks
from src.docs_agent.embedder import embed_query, embed_texts

CHROMA_DIR = Path(__file__).resolve().parents[2] / "data" / "chroma"
COLLECTION = "policies"
STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "of", "to", "in", "on", "at", "by",
    "for", "with", "as", "is", "are", "was", "were", "be", "been", "it", "its",
    "this", "that", "these", "those", "i", "you", "we", "they", "he", "she", "my",
    "your", "our", "what", "which", "who", "how", "why", "when", "where", "do",
    "does", "did", "can", "could", "should", "would", "will", "there", "here",
    "so", "than", "then", "about", "into", "me", "us", "them",
}


def get_collection(path=CHROMA_DIR):
    """Open the policies collection in ChromaDB (created empty the first time)."""
    client = chromadb.PersistentClient(path=str(path))
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def build_index(chunks, path=CHROMA_DIR):
    """Throw away the old index, then store every chunk with its embedding."""
    client = chromadb.PersistentClient(path=str(path))
    try:
        client.delete_collection(COLLECTION)
    except NotFoundError:
        pass  # first build: nothing to throw away
    collection = get_collection(path)
    texts = [c["text"] for c in chunks]
    collection.add(
        ids=[c["id"] for c in chunks],
        documents=texts,
        embeddings=embed_texts(texts),
        metadatas=[{"source": c["source"], "title": c["title"], "section": c["section"]} for c in chunks],
    )
    keyword_index.cache_clear()  # the keyword index must be rebuilt from the new chunks
    return collection.count()


def vector_search(question, k=20, path=CHROMA_DIR):
    """Find the k chunks closest in MEANING to the question (similarity: 1 = same meaning)."""
    result = get_collection(path).query(query_embeddings=[embed_query(question)], n_results=k)
    hits = []
    for chunk_id, text, meta, distance in zip(
        result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
    ):
        hits.append({**meta, "id": chunk_id, "text": text, "similarity": round(1 - distance, 4)})
    return hits


def tokenize(text):
    """Split text into lowercase words for keyword search, dropping filler words."""
    return [w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS]


@cache
def keyword_index(path=CHROMA_DIR):
    """Build the BM25 keyword index from the chunks stored in ChromaDB, once."""
    data = get_collection(path).get(include=["documents", "metadatas"])
    return {
        "bm25": BM25Okapi([tokenize(text) for text in data["documents"]]),
        "ids": data["ids"],
        "texts": data["documents"],
        "metadatas": data["metadatas"],
    }


def keyword_search(question, k=20, path=CHROMA_DIR):
    """Find the k chunks whose WORDS best match the question (BM25 score: 0 = no shared words)."""
    index = keyword_index(path)
    scores = index["bm25"].get_scores(tokenize(question))
    best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
    return [
        {**index["metadatas"][i], "id": index["ids"][i], "text": index["texts"][i], "score": round(float(scores[i]), 4)}
        for i in best
    ]


if __name__ == "__main__":
    start = time.perf_counter()
    stored = build_index(load_chunks())
    print(f"Stored {stored} chunks in {CHROMA_DIR} ({time.perf_counter() - start:.1f} s)")
    for question in ["How long do I have to dispute a card payment?", "Can a 15-year-old get a card?"]:
        print(f"\nQ: {question}")
        print("  By meaning (vector search):")
        for hit in vector_search(question, k=3):
            print(f"    {hit['similarity']:.3f}  {hit['title']} > {hit['section']}")
        print("  By keywords (BM25):")
        for hit in keyword_search(question, k=3):
            print(f"    {hit['score']:6.2f}  {hit['title']} > {hit['section']}")