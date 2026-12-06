"""Hybrid search over the policies: meaning + keywords, merged with RRF, reranked, then the "I don't know" gate.

Try it:  python -m src.docs_agent.search "How long do I have to dispute a card payment?"
"""

import sys
from functools import cache

from src.docs_agent.index import CHROMA_DIR, keyword_search, vector_search

RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
RRF_K = 60        # standard RRF constant: stops the very top ranks from counting too much
CANDIDATES = 20   # how many chunks each search method hands over
TOP_N = 5         # how many chunks survive the reranker
GATE = -5.49      # chosen on the PRACTICE set in step 0.7 (27/28 right decisions; tie -> lower gate)

def rrf_fuse(result_lists, rrf_k=RRF_K):
    """Merge ranked lists into one: each list gives a chunk 1 / (rrf_k + its rank) points."""
    scores = {}
    chunks = {}
    for results in result_lists:
        for rank, hit in enumerate(results, start=1):
            chunk_id = hit["id"]
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (rrf_k + rank)
            chunks[chunk_id] = {**chunks.get(chunk_id, {}), **hit}
    ranked = sorted(scores, key=lambda chunk_id: scores[chunk_id], reverse=True)
    return [{**chunks[chunk_id], "rrf_score": round(scores[chunk_id], 5)} for chunk_id in ranked]


def hybrid_search(question, candidates=CANDIDATES, path=CHROMA_DIR):
    """Search by meaning and by words, then merge both lists with RRF."""
    by_meaning = vector_search(question, k=candidates, path=path)
    by_words = keyword_search(question, k=candidates, path=path)
    return rrf_fuse([by_meaning, by_words])[:candidates]


@cache
def get_reranker():
    """Load the reranker model once (a few seconds), then reuse it."""
    from sentence_transformers import CrossEncoder  # slow import, so only when really needed
    return CrossEncoder(RERANK_MODEL)


def rerank(question, chunks, top_n=TOP_N):
    """Read each chunk TOGETHER with the question, score the pair, and keep the best top_n."""
    if not chunks:
        return []
    scores = get_reranker().predict([(question, chunk["text"]) for chunk in chunks])
    scored = [{**chunk, "rerank_score": round(float(score), 3)} for chunk, score in zip(chunks, scores)]
    scored.sort(key=lambda chunk: chunk["rerank_score"], reverse=True)
    return scored[:top_n]


def search_policies(question, top_n=TOP_N, gate=GATE, path=CHROMA_DIR):
    """The whole search: hybrid shortlist -> rerank -> gate. found is False when even the best chunk is too weak."""
    chunks = rerank(question, hybrid_search(question, path=path), top_n)
    best_score = chunks[0]["rerank_score"] if chunks else None
    return {
        "question": question,
        "found": best_score is not None and best_score >= gate,
        "best_score": best_score,
        "chunks": chunks,
    }


if __name__ == "__main__":
    questions = sys.argv[1:] or [
        "How long do I have to dispute a card payment?",
        "Can a 15-year-old get a card?",
        "What is the interest rate on a gold card?",
    ]
    for question in questions:
        result = search_policies(question)
        verdict = "FOUND" if result["found"] else "NOT FOUND (below the gate: the agent will say it does not know)"
        print(f"\nQ: {question}")
        print(f"   best score {result['best_score']} vs gate {GATE} -> {verdict}")
        for chunk in result["chunks"]:
            print(f"   {chunk['rerank_score']:7.2f}  {chunk['title']} > {chunk['section']}")